"""Índice vetorial e busca (Encontro 4, blocos 4.1 e 4.2).

Três jeitos de buscar os trechos mais relevantes para uma pergunta:
- "lexica":    BM25, conta palavras em comum (bom para códigos, nomes e números exatos, como "E6" ou "R-32");
- "semantica": embeddings + similaridade de cosseno, guardados no Chroma (bom para paráfrases);
- "hibrida":   as duas listas combinadas pela fusão de rankings recíproca (RRF).

O Chroma é uma base de dados vetorial que roda dentro do seu programa e salva tudo em dados/indice/chroma/.
Alternativas com a mesma ideia: FAISS (biblioteca, só o índice), pgvector (extensão do PostgreSQL) e serviços
gerenciados (Pinecone, Qdrant Cloud).
"""
import json
import re
import unicodedata
from pathlib import Path

from src.config import PASTA_DADOS
from src.embeddings import embed_consulta, embed_textos, nome_modelo
from src.ingestao import Trecho

PASTA_INDICE = PASTA_DADOS / "indice"
PARADAS = set("a o as os de da do das dos e é em no na nos nas um uma uns umas para por com que se ao à às "
              "como qual quais quando onde meu minha seu sua isso esse essa este esta ou mais pode posso "
              "devo fazer faço está estão ser foi tem há quanto quantos quantas".split())


def palavras(texto):
    """Tokenização simples para o BM25: minúsculas, sem acentos, sem palavras muito comuns."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return [p for p in re.findall(r"[a-z0-9]+(?:[-,][a-z0-9]+)*", texto) if p not in PARADAS]


def _para_metadados(t):
    return {"documento": t.documento, "pagina": t.pagina, "tipo": t.tipo, "imagem": t.imagem or "",
            "extras": json.dumps(t.extras, ensure_ascii=False)}


def _de_metadados(id_, texto, m):
    return Trecho(id_, texto, m["documento"], int(m["pagina"]), m["tipo"], m["imagem"] or None,
                  json.loads(m.get("extras") or "{}"))


class Indice:
    """Uma coleção de trechos com busca léxica, semântica e híbrida.

    Uso:
        indice = Indice("manuais")
        indice.adicionar(trechos)
        for trecho, nota in indice.buscar("o que significa E6?", k=4):
            print(nota, trecho.fonte())
    """

    def __init__(self, nome="manuais", pasta=PASTA_INDICE / "chroma"):
        try:
            import chromadb
        except ImportError as erro:
            raise RuntimeError("Instale o Chroma: pip install chromadb") from erro
        self.nome = nome
        self.cliente = chromadb.PersistentClient(path=str(pasta))
        self.colecao = self.cliente.get_or_create_collection(
            nome, metadata={"hnsw:space": "cosine", "modelo_embeddings": nome_modelo()})
        modelo = (self.colecao.metadata or {}).get("modelo_embeddings")
        if modelo and modelo != nome_modelo():
            raise RuntimeError(f"O índice '{nome}' foi criado com o modelo {modelo}, mas agora o projeto usa "
                               f"{nome_modelo()}. Documentos e perguntas precisam do mesmo modelo: apague a pasta "
                               f"{pasta} (ou use Indice.limpar()) e indexe de novo.")
        self._bm25 = None

    def __len__(self):
        return self.colecao.count()

    def limpar(self):
        """Apaga a coleção inteira e cria de novo, vazia."""
        self.cliente.delete_collection(self.nome)
        self.colecao = self.cliente.get_or_create_collection(
            self.nome, metadata={"hnsw:space": "cosine", "modelo_embeddings": nome_modelo()})
        self._bm25 = None

    def adicionar(self, trechos, lote=64):
        """Calcula os embeddings e grava os trechos (sobrescreve os que já tinham o mesmo id)."""
        trechos = [t for t in trechos if t.texto.strip()]          # figura sem descrição não tem o que indexar
        for i in range(0, len(trechos), lote):
            parte = trechos[i:i + lote]
            vetores = embed_textos([t.texto for t in parte])
            self.colecao.upsert(ids=[t.id for t in parte], documents=[t.texto for t in parte],
                                embeddings=vetores.tolist(), metadatas=[_para_metadados(t) for t in parte])
        self._bm25 = None
        return len(trechos)

    def todos(self):
        """Todos os trechos guardados (para o BM25 e para inspeção)."""
        dados = self.colecao.get(include=["documents", "metadatas"])
        return [_de_metadados(i, d, m) for i, d, m in zip(dados["ids"], dados["documents"], dados["metadatas"])]

    # ---------------------------------------------------------------- três buscas
    def buscar_semantica(self, pergunta, k=4):
        if len(self) == 0:
            return []
        r = self.colecao.query(query_embeddings=embed_consulta(pergunta).tolist(), n_results=min(k, len(self)),
                               include=["documents", "metadatas", "distances"])
        return [(_de_metadados(i, d, m), 1 - dist)                      # distância de cosseno -> similaridade
                for i, d, m, dist in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0])]

    def buscar_lexica(self, pergunta, k=4):
        if self._bm25 is None:
            from rank_bm25 import BM25Okapi
            self._trechos = self.todos()
            self._bm25 = BM25Okapi([palavras(t.texto) for t in self._trechos]) if self._trechos else None
        if self._bm25 is None:
            return []
        notas = self._bm25.get_scores(palavras(pergunta))
        ordem = sorted(range(len(notas)), key=lambda i: -notas[i])[:k]
        return [(self._trechos[i], float(notas[i])) for i in ordem]

    def buscar(self, pergunta, k=4, modo="hibrida", candidatos=20):
        """Devolve os k trechos mais relevantes como [(Trecho, nota), ...].

        modo: "lexica", "semantica" ou "hibrida". Na híbrida, cada lista contribui com 1 / (60 + posição)
        para a nota de cada trecho (RRF): quem aparece bem nas duas sobe.
        """
        if modo == "lexica":
            return self.buscar_lexica(pergunta, k)
        if modo == "semantica":
            return self.buscar_semantica(pergunta, k)
        notas, por_id = {}, {}
        for lista in (self.buscar_lexica(pergunta, candidatos), self.buscar_semantica(pergunta, candidatos)):
            for pos, (t, _) in enumerate(lista):
                notas[t.id] = notas.get(t.id, 0) + 1 / (60 + pos + 1)
                por_id[t.id] = t
        melhores = sorted(notas, key=lambda i: -notas[i])[:k]
        return [(por_id[i], notas[i]) for i in melhores]


def salvar_trechos(trechos, arquivo):
    """Guarda trechos em JSON (útil para inspecionar o que foi indexado)."""
    Path(arquivo).parent.mkdir(parents=True, exist_ok=True)
    Path(arquivo).write_text(json.dumps([t.__dict__ for t in trechos], ensure_ascii=False, indent=1), encoding="utf-8")
