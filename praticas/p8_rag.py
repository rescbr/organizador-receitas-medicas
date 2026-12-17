"""Prática 8 · RAG multimodal: perguntas sobre os manuais, com figuras e citações (Encontro 4, bloco 4.3).

O que você vai ver:
1. a indexação completa: texto, tabelas e figuras descritas pelo modelo de visão (6 chamadas, uma vez só);
2. respostas com citações [1], [2] para perguntas literais, paráfrases, figuras e uma pergunta fora dos documentos;
3. a mesma pergunta de figura num índice SEM as descrições: o que muda;
4. (opcional, --clip) a busca de figuras pela própria imagem, com o CLIP do Encontro 1.

Como rodar, a partir da pasta raiz do projeto:
    python praticas/p8_rag.py
    python praticas/p8_rag.py --chat                  # perguntas livres, com a resposta em streaming
    python praticas/p8_rag.py --clip                  # inclui a parte 4
    python praticas/p8_rag.py --pasta dados/meus_documentos --indice meus --chat     # os seus documentos
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.rag import NAO_ENCONTREI, buscar_figuras_clip, indexar_pasta, responder, responder_stream  # noqa: E402
from src.uso import custo  # noqa: E402

LINHA = "-" * 78
ROTEIRO = [
    ("literal", "O que significa o código E6 no ar-condicionado?"),
    ("paráfrase", "O split está pingando dentro do quarto, por quê?"),
    ("figura", "A luz laranja da cafeteira está piscando. O que isso quer dizer?"),
    ("fora dos documentos", "Qual é o preço da cafeteira Aroma CA-200?"),
]


def mostrar(r, inicio):
    gasto = custo(r.resposta.provedor, r.resposta.tok_entrada, r.resposta.tok_saida)
    print(f"Resposta: {r.texto.strip()}")
    print("Fontes:   " + "\n          ".join(r.fontes()))
    print(f"({r.resposta.tok_entrada} tokens de entrada, {r.resposta.tok_saida} de saída, US$ {gasto:.5f}, "
          f"{time.time() - inicio:.1f} s{', do cache' if r.resposta.do_cache else ''})")


def parte2_roteiro(indice, k, modo):
    print(f"\n{LINHA}\n2. Perguntas com citações (busca {modo}, k={k})\n{LINHA}")
    for tipo, pergunta in ROTEIRO:
        print(f"\n[{tipo}] {pergunta}")
        inicio = time.time()
        mostrar(responder(pergunta, indice, k=k, modo=modo), inicio)
        time.sleep(1)                                  # respeito ao limite de requisições por minuto do plano gratuito
    print(f"\nNa pergunta fora dos documentos, o esperado é: \"{NAO_ENCONTREI}\" (o prompt proíbe completar")
    print("com conhecimento próprio). Se o modelo inventou um preço, o prompt precisa ser reforçado.")


def parte3_sem_figuras(pasta, k, modo):
    print(f"\n{LINHA}\n3. A mesma pergunta de figura num índice sem as descrições\n{LINHA}")
    indice_cego, _ = indexar_pasta(pasta, nome="manuais_sem_figuras", descrever=False)
    pergunta = ROTEIRO[2][1]
    print(f"\n{pergunta}")
    inicio = time.time()
    mostrar(responder(pergunta, indice_cego, k=k, modo=modo), inicio)
    print("\nSem a descrição, a figura nem entra no índice: a busca traz o texto da página (que só diz \"consulte a")
    print("figura 2\") e o modelo não tem como saber o que a luz laranja significa.")


def parte4_clip(trechos):
    print(f"\n{LINHA}\n4. Buscar a figura pela imagem, com o CLIP\n{LINHA}")
    for pergunta in ("A luz laranja da cafeteira está piscando. O que isso quer dizer?",
                     "Quantos kWh por mês o ar gasta ajustado em 24 graus?"):
        achadas, consulta = buscar_figuras_clip(pergunta, trechos, k=2)
        print(f"\n{pergunta}\n  consulta enviada ao CLIP: {consulta!r}")
        for t, nota in achadas:
            print(f"  {nota:.3f}  {t.fonte()}  {t.imagem}")
    print("\nO CLIP compara a consulta com a imagem inteira: acha bem gráficos e fotos pelo assunto, mas não lê os")
    print("detalhes escritos dentro da figura. Por isso a descrição em texto costuma ganhar em documentos técnicos.")


def modo_chat(indice, k, modo):
    print(f"\nConversa com os documentos (busca {modo}, k={k}). Digite 'sair' para terminar.")
    while True:
        pergunta = input("\nVocê: ").strip()
        if pergunta.lower() in ("sair", "exit", "quit", ""):
            break
        info = {}
        gerador, resultados = responder_stream(pergunta, indice, k=k, modo=modo, info=info)
        print("Assistente: ", end="", flush=True)
        for pedaco in gerador:
            print(pedaco, end="", flush=True)
        print("\nFontes: " + "; ".join(f"[{i}] {t.fonte()}" for i, (t, _) in enumerate(resultados, 1)))
        print(f"(primeiro pedaço em {info.get('ttft', 0):.1f} s, US$ {info.get('custo', 0):.5f})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasta", default="dados/manuais")
    ap.add_argument("--indice", default="manuais")
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--modo", default="hibrida", choices=["lexica", "semantica", "hibrida"])
    ap.add_argument("--reindexar", action="store_true")
    ap.add_argument("--chat", action="store_true")
    ap.add_argument("--clip", action="store_true")
    args = ap.parse_args()

    print(f"{LINHA}\n1. Indexação: texto, tabelas e figuras descritas\n{LINHA}")
    indice, trechos = indexar_pasta(args.pasta, nome=args.indice, reindexar=args.reindexar)
    exemplo = next((t for t in trechos if t.tipo == "figura" and t.texto), None)
    if exemplo:
        print(f"\nExemplo de figura descrita ({exemplo.fonte()}):\n  {exemplo.texto[:400]}...")
    if args.chat:
        modo_chat(indice, args.k, args.modo)
        return
    parte2_roteiro(indice, args.k, args.modo)
    parte3_sem_figuras(args.pasta, args.k, args.modo)
    if args.clip:
        parte4_clip(trechos)


if __name__ == "__main__":
    main()
