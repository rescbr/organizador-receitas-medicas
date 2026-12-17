"""Prática 7 · Buscar por significado: embeddings, BM25 e a base vetorial Chroma (Encontro 4, blocos 4.1 e 4.2).

O que você vai ver:
1. busca "na unha": cada trecho vira um vetor, a pergunta também, e a similaridade de cosseno ordena;
2. léxica (BM25) contra semântica (embeddings) contra híbrida, em perguntas literais e em paráfrases;
3. o mesmo índice guardado no Chroma, com filtro por metadados (só um documento).

Roda no seu computador: o modelo de embeddings local é baixado na primeira vez (cerca de 220 MB)
e nenhum documento sai da sua máquina. Não usa chave de API (a não ser com EMBEDDINGS=gemini no .env).

Como rodar, a partir da pasta raiz do projeto:
    python praticas/p7_busca.py
    python praticas/p7_busca.py --pergunta "como limpo o filtro do ar?"
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.avaliacao_rag import posicao_do_acerto  # noqa: E402
from src.embeddings import embed_consulta, embed_textos, nome_modelo, similaridade  # noqa: E402
from src.indice import Indice, palavras  # noqa: E402
from src.ingestao import ler_pasta  # noqa: E402

PASTA = Path("dados/manuais")
LINHA = "-" * 78
PERGUNTAS = {p["id"]: p for p in json.loads((PASTA / "perguntas.json").read_text(encoding="utf-8"))}
COMPARAR = [5, 4, 11, 13, 9, 14]          # 2 literais, 4 paráfrases (ids de dados/manuais/perguntas.json)


def parte1_na_unha(trechos, perguntas_livres):
    print(f"\n{LINHA}\n1. Busca na unha: vetores e similaridade de cosseno\n{LINHA}")
    print(f"Modelo de embeddings: {nome_modelo()}")
    inicio = time.time()
    matriz = embed_textos([t.texto for t in trechos])
    print(f"{len(trechos)} trechos viraram uma matriz {matriz.shape[0]} x {matriz.shape[1]} em {time.time() - inicio:.1f} s")
    print(f"Os 6 primeiros números do vetor do trecho 1: {[round(float(x), 3) for x in matriz[0, :6]]}")
    for pergunta in perguntas_livres:
        notas = similaridade(embed_consulta(pergunta), matriz)
        print(f"\nPergunta: {pergunta}")
        for i in notas.argsort()[::-1][:3]:
            print(f"  {notas[i]:.3f}  {trechos[i].fonte():<42} {trechos[i].texto[:70]!r}")
    print("\nA similaridade vai de -1 a 1; o que importa é a ORDEM: os maiores valores são os trechos mais parecidos.")


def parte2_comparar(indice):
    print(f"\n{LINHA}\n2. Léxica, semântica e híbrida: quem acha a página certa?\n{LINHA}")
    print("Posição do primeiro trecho certo entre os 5 primeiros (1 = acertou de primeira; - = não achou)\n")
    print(f"{'tipo':<10} {'pergunta':<58} {'léxica':>7} {'semânt.':>8} {'híbrida':>8}")
    for i in COMPARAR:
        p = PERGUNTAS[i]
        pos = [posicao_do_acerto(indice.buscar(p["pergunta"], k=5, modo=m), p) for m in ("lexica", "semantica", "hibrida")]
        print(f"{p['tipo']:<10} {p['pergunta'][:57]:<58} " + " ".join(f"{(x or '-'):>7}" for x in pos))
    print("\nPor que o BM25 acerta ou erra? Ele só enxerga palavras em comum entre a pergunta e o trecho:")
    certos = {t.id: t for t in indice.todos()}
    for i in (13, 9):
        p = PERGUNTAS[i]
        candidatos = [t for t in certos.values() if posicao_do_acerto([(t, 0)], p) and t.tipo == "texto"]
        alvo = max(candidatos, key=lambda t: len(set(palavras(p["pergunta"])) & set(palavras(t.texto))))
        comuns = sorted(set(palavras(p["pergunta"])) & set(palavras(alvo.texto)))
        print(f"  \"{p['pergunta']}\"\n     palavras em comum com o trecho certo ({alvo.fonte()}): {comuns or 'nenhuma'}")
    print("A busca semântica compara o significado do texto inteiro: \"rodando em círculos\" fica perto de")
    print("\"girando no mesmo lugar\" mesmo sem palavras em comum. Em códigos e números exatos (E6, R-32),")
    print("o BM25 costuma ser mais confiável. A híbrida combina as duas listas.")


def parte3_chroma(indice):
    print(f"\n{LINHA}\n3. O índice no Chroma: persistência e filtro por metadados\n{LINHA}")
    print(f"Coleção '{indice.nome}' com {len(indice)} trechos, salva em dados/indice/chroma/ (rode de novo: não reindexa).")
    pergunta = "como limpar o filtro?"
    r = indice.colecao.query(query_embeddings=embed_consulta(pergunta).tolist(), n_results=2,
                             where={"documento": "manual_robo_faxina.pdf"})
    print(f"\nPergunta: {pergunta}   filtro: só o manual do robô")
    for id_, m in zip(r["ids"][0], r["metadatas"][0]):
        print(f"  {id_:<34} {m['documento']}, p. {m['pagina']} ({m['tipo']})")
    print("\nSem o filtro, o filtro do ar-condicionado também apareceria. Filtros por metadados (documento, data,")
    print("cliente, permissão de acesso) são como um WHERE do SQL antes da busca por similaridade.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pergunta", action="append", help="pergunta livre para a parte 1 (pode repetir)")
    args = ap.parse_args()
    trechos = [t for t in ler_pasta(PASTA, com_figuras=False) if t.texto]
    indice = Indice("pratica7")
    if len(indice) == 0:
        print(f"Indexando {len(trechos)} trechos no Chroma (só na primeira vez)...")
        indice.adicionar(trechos)
    parte1_na_unha(trechos, args.pergunta or ["Meu café está saindo frio e demorando; o que pode ser?",
                                              "posso pagar com pix?"])
    parte2_comparar(indice)
    parte3_chroma(indice)


if __name__ == "__main__":
    main()
