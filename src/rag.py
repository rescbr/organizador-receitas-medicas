"""RAG multimodal: buscar trechos e figuras, montar o contexto e responder com citações (Encontro 4, bloco 4.3).

O caminho de uma pergunta:
    pergunta ──► src/indice.py  buscar()         ──► k trechos (texto, tabela ou figura) com documento e página
             ──► montar_contexto()                ──► "[1] (manual.pdf, p. 2) texto..." + imagens das figuras
             ──► src/cliente.py chamar_modelo()  ──► resposta com citações [1], [2]
             ──► fontes, para a interface mostrar de onde veio cada informação

Figuras entram no índice de dois jeitos:
- descrição em texto, feita pelo modelo de visão na indexação (descrever_figuras): funciona com qualquer
  modelo de embeddings e com perguntas em português; custa uma chamada por figura, uma vez só;
- vetor CLIP da própria imagem (buscar_figuras_clip): sem custo de API, mas o CLIP entende melhor inglês.
Na resposta, a imagem da figura recuperada vai junto para o modelo, que confere o detalhe visual.
"""
import hashlib
import json
from dataclasses import dataclass, field

from src.cliente import chamar_modelo, chamar_modelo_stream
from src.config import PASTA_DADOS
from src.midia import mensagem
from src.prompts import carregar

ARQUIVO_DESCRICOES = PASTA_DADOS / "indice" / "descricoes_figuras.json"
NAO_ENCONTREI = "Não encontrei essa informação nos documentos."


@dataclass
class RespostaRAG:
    texto: str
    resultados: list                         # [(Trecho, nota), ...] na ordem em que foram numerados
    resposta: object = None                  # Resposta do cliente (tokens, custo, latência), quando houver
    extras: dict = field(default_factory=dict)

    def fontes(self):
        """Lista legível das fontes: ['[1] manual_ar_brisa.pdf, p. 2', ...]."""
        return [f"[{i}] {t.fonte()}" for i, (t, _) in enumerate(self.resultados, 1)]


# ---------------------------------------------------------------- indexação de figuras
def _hash(caminho):
    return hashlib.sha256(open(caminho, "rb").read()).hexdigest()[:16]


def descrever_figuras(trechos, mostrar=True):
    """Preenche o texto dos trechos de figura com uma descrição feita pelo modelo de visão.

    As descrições ficam guardadas em dados/indice/descricoes_figuras.json, pela impressão digital da imagem:
    reindexar não paga de novo pelas mesmas figuras.
    """
    guardadas = json.loads(ARQUIVO_DESCRICOES.read_text(encoding="utf-8")) if ARQUIVO_DESCRICOES.exists() else {}
    sistema, usuario = carregar("descrever_figura")
    novas = 0
    for t in trechos:
        if t.tipo != "figura" or t.texto:
            continue
        chave = _hash(t.imagem)
        if chave not in guardadas:
            pedido = (usuario.replace("{documento}", t.documento).replace("{pagina}", str(t.pagina))
                      .replace("{legenda}", f"Legenda: {t.extras.get('legenda')}" if t.extras.get("legenda") else ""))
            r = chamar_modelo(mensagem(pedido, [t.imagem]), sistema=sistema, max_tokens=300, etiqueta="rag-figura")
            guardadas[chave] = r.conteudo.strip()
            novas += 1
            if mostrar:
                print(f"  descrita: {t.fonte()} ({r.tok_entrada} tokens de entrada)")
        legenda = t.extras.get("legenda") or "Figura"
        t.texto = f"{legenda}\nDescrição da figura: {guardadas[chave]}"
    ARQUIVO_DESCRICOES.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_DESCRICOES.write_text(json.dumps(guardadas, ensure_ascii=False, indent=1), encoding="utf-8")
    return novas


def buscar_figuras_clip(pergunta, trechos_figura, k=2, traduzir=True):
    """Busca figuras pela própria imagem, com o CLIP: a pergunta vira uma descrição em inglês e é comparada
    com os vetores das imagens. Devolve [(Trecho, similaridade), ...] e a consulta usada."""
    from src.embeddings import embed_imagens, embed_texto_clip, similaridade
    consulta = pergunta
    if traduzir:
        sistema, usuario = carregar("traduzir_consulta")
        consulta = chamar_modelo(usuario.replace("{pergunta}", pergunta), sistema=sistema, max_tokens=40,
                                 etiqueta="rag-clip").conteudo.strip().strip('"')
    figuras = [t for t in trechos_figura if t.tipo == "figura"]
    notas = similaridade(embed_texto_clip([consulta]), embed_imagens([t.imagem for t in figuras]))
    ordem = sorted(range(len(figuras)), key=lambda i: -notas[i])[:k]
    return [(figuras[i], float(notas[i])) for i in ordem], consulta


def indexar_pasta(pasta, nome="manuais", descrever=True, reindexar=False, tamanho=800, sobreposicao=150, mostrar=True):
    """Lê os PDFs da pasta, descreve as figuras (opcional) e grava tudo no índice. Devolve (Indice, trechos).

    Se o índice já tem trechos e reindexar=False, só abre o índice: indexar custa tempo (e, com figuras,
    chamadas ao modelo), então é feito uma vez e reaproveitado.
    """
    from src.indice import Indice
    from src.ingestao import ler_pasta
    indice = Indice(nome)
    trechos = ler_pasta(pasta, tamanho=tamanho, sobreposicao=sobreposicao)
    if len(indice) and not reindexar:
        if mostrar:
            print(f"Índice '{nome}' já existe com {len(indice)} trechos (use reindexar=True para refazer).")
        return indice, trechos
    if reindexar:
        indice.limpar()
    if descrever:
        if mostrar:
            print("Descrevendo as figuras com o modelo de visão (uma vez; depois fica guardado)...")
        descrever_figuras(trechos, mostrar)
    n = indice.adicionar(trechos)
    if mostrar:
        sem = sum(1 for t in trechos if t.tipo == "figura" and not t.texto)
        print(f"Índice '{nome}': {n} trechos gravados" + (f" ({sem} figuras sem descrição ficaram de fora)" if sem else ""))
    return indice, trechos


# ---------------------------------------------------------------- resposta
def montar_contexto(resultados, max_caracteres=1500):
    """Numera os trechos e junta as imagens das figuras. Devolve (texto do contexto, lista de imagens, rótulos)."""
    blocos, imagens, rotulos = [], [], []
    for i, (t, _) in enumerate(resultados, 1):
        blocos.append(f"[{i}] ({t.fonte()})\n{t.texto[:max_caracteres]}")
        if t.tipo == "figura" and t.imagem:
            imagens.append(t.imagem)
            rotulos.append(f"Imagem do trecho [{i}]")
    return "\n\n".join(blocos), imagens, rotulos


def preparar(pergunta, indice, k=4, modo="hibrida", com_imagens=True, prompt="rag_resposta_v1"):
    """Busca e monta a mensagem. Devolve (sistema, conteúdo para o modelo, resultados)."""
    resultados = indice.buscar(pergunta, k=k, modo=modo)
    contexto, imagens, rotulos = montar_contexto(resultados)
    sistema, usuario = carregar(prompt)
    pedido = usuario.replace("{contexto}", contexto or "(nenhum trecho encontrado)").replace("{pergunta}", pergunta)
    conteudo = mensagem(pedido, imagens, rotulos, lado_max=768) if (com_imagens and imagens) else pedido
    return sistema, conteudo, resultados


def responder(pergunta, indice, k=4, modo="hibrida", com_imagens=True, historico=None, max_tokens=400,
              prompt="rag_resposta_v1"):
    """Responde a pergunta com base nos documentos indexados. Devolve um RespostaRAG."""
    sistema, conteudo, resultados = preparar(pergunta, indice, k, modo, com_imagens, prompt)
    r = chamar_modelo(conteudo, sistema=sistema, historico=historico, max_tokens=max_tokens, etiqueta=f"rag-{modo}")
    return RespostaRAG(r.conteudo, resultados, r)


def responder_stream(pergunta, indice, k=4, modo="hibrida", com_imagens=True, historico=None, info=None,
                     prompt="rag_resposta_v1"):
    """Igual a responder, mas devolve (gerador de pedaços, resultados): para a interface mostrar enquanto escreve."""
    sistema, conteudo, resultados = preparar(pergunta, indice, k, modo, com_imagens, prompt)
    gerador = chamar_modelo_stream(conteudo, sistema=sistema, historico=historico, info=info, etiqueta=f"rag-{modo}")
    return gerador, resultados
