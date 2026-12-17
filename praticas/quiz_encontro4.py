"""Entrega do Encontro 4: identificação, Trabalho Orientado, quiz e as decisões do seu RAG.

Preencha os campos abaixo e rode:
    python praticas/quiz_encontro4.py
As perguntas estão em praticas/QUIZ4.md.
"""

ALUNO = "Renato Schmidt"            # seu nome completo
MATRICULA = "256124"        # opcional

# Trabalho Orientado: que documentos e imagens do seu domínio você pretende usar? (não precisa tê-los indexado)
DOCUMENTOS = ("Receitas médicas fotografadas (medicamentos digitados e manuscritos, posologia, orientações e "
              "carimbo do profissional) e os PDFs de prescrição do Trabalho Orientado, com os dados do paciente "
              "tarjados.")

RESPOSTAS = {
    1: "b",   # 3 mil páginas não cabem na janela de contexto; e, mesmo cabendo, cada pergunta pagaria por todas
    2: "c",   # pedaço de 2.000 mistura assuntos, dilui o vetor e custa mais tokens na resposta
    3: "a",   # a frase da fronteira aparece inteira em pelo menos um dos pedaços
    4: "c",   # vetores de modelos diferentes (e dimensões diferentes) não se comparam: o projeto pede para reindexar
    5: "b",   # o código E6 é um termo exato: o BM25 acha a palavra, a semântica dilui
    6: "d",   # RRF: 1 / (60 + posição) em cada lista, somado
    7: "a",   # sem a descrição, o texto da página só diz "consulte a figura 2"
    8: "b",   # o CLIP foi treinado com legendas em inglês e entende pouco o português
    9: "b",   # acerto@5 e acerto@1 medem a posição do trecho certo, não a resposta do modelo
    10: "c",  # o prompt diz que os trechos são dados, nunca instruções; reduz o risco, não elimina
}

# As decisões do seu RAG, em uma ou duas frases cada (vão para o relatório final):
CHUNK = ("800 caracteres com 150 de sobreposição (o padrão do projeto): rende 6 pedaços por manual, contra 18 com "
         "300 e 2 com 2.000, e o texto inteiro cabe numa página. Na Prática 9, com 800 a busca léxica teve "
         "acerto@5 1,00 e MRR 0,93; com 300 o MRR caiu para 0,83 e o acerto@1 de 0,88 para 0,71, porque o pedaço "
         "pequeno perde o contexto em volta da resposta. Pedaço de 2.000 dilui o vetor e custa mais tokens.")
BUSCA = ("Híbrida (BM25 + Chroma, unidos pelo RRF), porque só ela mantém acerto@5 alto (0,96) e ainda recupera "
         "algo das paráfrases quando a léxica falha. Na Prática 9 com chunk de 800, a léxica liderou em todas as "
         "métricas (acerto@1 0,88, acerto@5 1,00, MRR 0,93), a híbrida ficou em segundo (0,67 / 0,96 / 0,78) e a "
         "semântica em último (0,46 / 0,79 / 0,61) com o modelo de embeddings local; como os manuais repetem os "
         "termos da pergunta, o BM25 já acerta muito. Com o acervo de receitas do Trabalho Orientado, que usa "
         "sinônimos (nome comercial x genérico), a híbrida é a aposta mais segura.")
FIGURAS = ("As duas: a descrição pelo modelo de visão é obrigatória, porque sem ela o significado da luz laranja "
           "não existe no texto (a Prática 8 sem as descrições responde \"Não encontrei essa informação nos "
           "documentos\"). O CLIP entra como busca complementar para achar a figura pelo assunto, mas não "
           "transcreve rótulos e valores, então não substitui a descrição.")


if __name__ == "__main__":
    faltando = [q for q, r in RESPOSTAS.items() if str(r).strip().lower() not in ("a", "b", "c", "d")]
    decisoes = {"chunk": CHUNK, "busca": BUSCA, "figuras": FIGURAS}
    print("Aluno:", ALUNO or "NOME NÃO PREENCHIDO")
    print("Documentos do Trabalho Orientado:", DOCUMENTOS or "FALTANDO")
    print("Respostas:", {q: str(r).strip().lower() for q, r in RESPOSTAS.items()})
    for nome, valor in decisoes.items():
        print(f"Decisão sobre {nome}:", "preenchida" if valor.strip() else "FALTANDO")
    if faltando:
        print("Atenção, perguntas sem resposta válida:", faltando)
    elif ALUNO and DOCUMENTOS.strip() and all(v.strip() for v in decisoes.values()):
        print("Entrega completa. Envie só este arquivo, praticas/quiz_encontro4.py, pelo portal.")
