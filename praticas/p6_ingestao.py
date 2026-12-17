"""Prática 6 · Do PDF aos trechos: texto, tabelas, figuras e o tamanho do chunk (Encontro 4, bloco 4.1).

O que você vai ver:
1. um manual vira trechos de três tipos (texto, tabela e figura), cada um com documento e página;
2. o mesmo texto dividido com três tamanhos de chunk: poucos pedaços grandes ou muitos pedaços pequenos;
3. a sobreposição: a frase que cai na fronteira entre dois pedaços;
4. o ponto cego: a figura entra no índice com texto vazio. O que está só nos pixels, a busca não acha.

Não chama nenhuma API: roda sem chave e sem custo.

Como rodar, a partir da pasta raiz do projeto:
    python praticas/p6_ingestao.py
    python praticas/p6_ingestao.py --arquivo dados/manuais/manual_ar_brisa.pdf
    python praticas/p6_ingestao.py dados/manuais/manual_ar_brisa.pdf               # sem --arquivo também funciona
    python praticas/p6_ingestao.py --arquivo dados/meus_documentos/seu_arquivo.pdf    # o seu domínio
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestao import dividir, ler_pdf  # noqa: E402

LINHA = "-" * 78


def parte1_trechos(arquivo):
    print(f"\n{LINHA}\n1. O manual vira trechos: {arquivo.name}\n{LINHA}")
    trechos = ler_pdf(arquivo)
    print("Trechos por tipo:", dict(Counter(t.tipo for t in trechos)))
    for tipo in ("texto", "tabela", "figura"):
        exemplo = next((t for t in trechos if t.tipo == tipo), None)
        if exemplo is None:
            continue
        print(f"\nExemplo de trecho de {tipo}: id={exemplo.id}  fonte={exemplo.fonte()}")
        if tipo == "figura":
            print(f"  imagem salva em: {exemplo.imagem}")
            print(f"  legenda encontrada no texto da página: {exemplo.extras.get('legenda') or '(nenhuma)'}")
            print(f"  texto do trecho: {exemplo.texto!r}   <- vazio: ninguém leu a figura ainda")
        else:
            print("  " + exemplo.texto[:420].replace("\n", "\n  ") + ("..." if len(exemplo.texto) > 420 else ""))
    return trechos


def parte2_tamanhos(trechos):
    print(f"\n{LINHA}\n2. O mesmo texto com três tamanhos de chunk\n{LINHA}")
    texto = " ".join(t.texto for t in trechos if t.tipo == "texto")
    print(f"Texto total do manual: {len(texto)} caracteres (cerca de {len(texto) // 4} tokens)\n")
    print(f"{'tamanho':>8} {'sobreposição':>13} {'pedaços':>8} {'média (caracteres)':>20}")
    for tamanho, sobre in ((300, 50), (800, 150), (2000, 200)):
        pedacos = dividir(texto, tamanho, sobre)
        media = sum(len(p) for p in pedacos) / max(len(pedacos), 1)
        print(f"{tamanho:>8} {sobre:>13} {len(pedacos):>8} {media:>20.0f}")
    print("\nPedaços pequenos: busca mais precisa, mas cada um traz pouco contexto (uma instrução pode ficar pela metade).")
    print("Pedaços grandes: mais contexto, mas misturam assuntos e diluem o vetor; e cada um custa mais tokens na resposta.")


def parte3_sobreposicao(trechos):
    print(f"\n{LINHA}\n3. A sobreposição: o que fica na fronteira\n{LINHA}")
    texto = " ".join(t.texto for t in trechos if t.tipo == "texto")
    sem = dividir(texto, 300, 0)
    com = dividir(texto, 300, 80)
    print("Sem sobreposição, fim do pedaço 1 e começo do pedaço 2:")
    print(f"  ...{sem[0][-90:]}\n  {sem[1][:90]}...")
    print("Com 80 caracteres de sobreposição, o começo do pedaço 2 repete o fim do pedaço 1:")
    print(f"  {com[1][:150]}...")


def parte4_ponto_cego(trechos):
    print(f"\n{LINHA}\n4. O ponto cego: o que está só na figura\n{LINHA}")
    figuras = [t for t in trechos if t.tipo == "figura"]
    if not figuras:
        print("Este PDF não tem figuras. Experimente com dados/manuais/manual_cafeteira_aroma.pdf.")
        return
    for t in figuras:
        print(f"  {t.fonte():<45} texto indexável: {len(t.texto)} caracteres  ->  {t.imagem}")
    print("\nAbra uma das imagens acima. Tudo que está desenhado nela (cores das luzes, botões, valores do gráfico)")
    print("não aparece no texto do PDF: a busca não tem como achar. Na Prática 8, o modelo de visão descreve as")
    print("figuras e a descrição entra no índice.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("caminho", nargs="?", help="PDF a analisar (o mesmo que --arquivo)")
    ap.add_argument("--arquivo", default="dados/manuais/manual_cafeteira_aroma.pdf")
    args = ap.parse_args()
    arquivo = Path(args.caminho or args.arquivo)
    if not arquivo.exists() and arquivo.is_absolute():
        relativo = Path(str(arquivo).lstrip("/\\"))       # "/dados/..." aponta para a raiz do disco
        if relativo.exists():
            print(f"Aviso: usando {relativo} (caminho relativo à pasta do projeto, sem a barra inicial).")
            arquivo = relativo
    if not arquivo.exists():
        sys.exit(f"Arquivo não encontrado: {arquivo}\n"
                 "Rode a partir da raiz do projeto e use um caminho relativo, sem barra no início, por exemplo:\n"
                 "    python praticas/p6_ingestao.py --arquivo dados/manuais/manual_ar_brisa.pdf")
    trechos = parte1_trechos(arquivo)
    parte2_tamanhos(trechos)
    parte3_sobreposicao(trechos)
    parte4_ponto_cego(trechos)


if __name__ == "__main__":
    main()
