"""Prática 9 · Avaliar o RAG: a busca acha a página certa? A resposta é correta e fiel? (Encontro 4, bloco 4.4)

O conjunto de teste está em dados/manuais/perguntas.json: 24 perguntas de quatro tipos (literal, paráfrase,
tabela e figura), cada uma com o documento e a página onde está a resposta.

Parte 1 (sem custo de API): acerto@k e MRR de cada modo de busca, por tipo de pergunta.
Parte 2 (opcional, --juiz N): N respostas geradas e avaliadas por um modelo juiz (correta, fiel e citou).

Como rodar, a partir da pasta raiz do projeto:
    python praticas/p9_avaliar.py
    python praticas/p9_avaliar.py --tamanho 300          # outro tamanho de chunk (cria outro índice)
    python praticas/p9_avaliar.py --juiz 8               # mais 8 respostas avaliadas pelo juiz
    python praticas/p9_avaliar.py --pasta dados/meus_documentos   # os seus PDFs, com o seu perguntas.json
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.avaliacao_rag import avaliar_busca, carregar_perguntas, julgar, resumir  # noqa: E402
from src.config import PASTA_LOGS  # noqa: E402
from src.rag import indexar_pasta, responder  # noqa: E402

LINHA = "-" * 78


def parte1(indice, perguntas, k, sufixo):
    print(f"\n{LINHA}\n1. Recuperação: acerto@k e MRR por modo de busca e tipo de pergunta\n{LINHA}")
    tabela = avaliar_busca(indice, perguntas, k=k)
    resumo = resumir(tabela)
    print(resumo.to_string(index=False))
    PASTA_LOGS.mkdir(exist_ok=True)
    tabela.to_csv(PASTA_LOGS / f"avaliacao_busca{sufixo}.csv", index=False)
    print(f"\nDetalhe por pergunta em logs/avaliacao_busca{sufixo}.csv. Perguntas que nenhum modo achou entre os {k}:")
    falhas = tabela.groupby("id")["posicao"].apply(lambda s: s.isna().all())
    for i in falhas[falhas].index:
        p = next(x for x in perguntas if x["id"] == i)
        print(f"  [{p['tipo']}] {p['pergunta']}")
    print("\nComo ler: acerto@1 é a fração de perguntas em que o PRIMEIRO trecho já era da página certa;")
    print("acerto@5, entre os cinco primeiros. MRR resume a posição: 1 = sempre em primeiro, 0,5 = em média em segundo.")
    return resumo


def parte2(indice, perguntas, n, modo, k):
    print(f"\n{LINHA}\n2. Geração: {n} respostas avaliadas por um modelo juiz (busca {modo}, k={k})\n{LINHA}")
    escolhidas = []
    for tipo in ("literal", "parafrase", "tabela", "figura"):            # equilibra os tipos
        escolhidas += [p for p in perguntas if p["tipo"] == tipo][: max(1, n // 4)]
    linhas = []
    for p in escolhidas[:n]:
        r = responder(p["pergunta"], indice, k=k, modo=modo)
        v = julgar(p["pergunta"], p["resposta"], r)
        linhas.append({"id": p["id"], "tipo": p["tipo"], "correta": v.correta, "fiel": v.fiel, "citou": v.citou,
                       "resposta": r.texto.strip()[:120], "juiz": v.justificativa})
        print(f"  [{p['tipo']:<9}] correta={v.correta!s:<5} fiel={v.fiel!s:<5} citou={v.citou!s:<5} {p['pergunta'][:50]}")
        time.sleep(1)
    import pandas as pd
    df = pd.DataFrame(linhas)
    df.to_csv(PASTA_LOGS / "avaliacao_respostas.csv", index=False)
    print(f"\nCorretas: {df.correta.mean():.0%}   fiéis aos trechos: {df.fiel.mean():.0%}   com citação: {df.citou.mean():.0%}")
    print("Detalhe em logs/avaliacao_respostas.csv. Leia as justificativas: o juiz também erra, e a amostra é pequena.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasta", default="dados/manuais")
    ap.add_argument("--tamanho", type=int, default=800, help="tamanho do chunk em caracteres")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--juiz", type=int, default=0, help="quantas respostas gerar e avaliar com o juiz")
    ap.add_argument("--modo", default="hibrida", choices=["lexica", "semantica", "hibrida"])
    ap.add_argument("--indice", help="nome do índice (padrão: manuais, ou meus para outra pasta)")
    args = ap.parse_args()
    base = args.indice or ("manuais" if Path(args.pasta) == Path("dados/manuais") else "meus")
    nome = base if args.tamanho == 800 else f"{base}_t{args.tamanho}"
    indice, _ = indexar_pasta(args.pasta, nome=nome, tamanho=args.tamanho, sobreposicao=min(150, args.tamanho // 5))
    perguntas = carregar_perguntas(Path(args.pasta) / "perguntas.json")
    parte1(indice, perguntas, args.k, "" if args.tamanho == 800 else f"_t{args.tamanho}")
    if args.juiz:
        parte2(indice, perguntas, args.juiz, args.modo, min(args.k, 4))


if __name__ == "__main__":
    main()
