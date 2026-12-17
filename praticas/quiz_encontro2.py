"""Entrega do Encontro 2: identificação, tema do Trabalho Orientado, quiz e justificativa da Prática 3.

Preencha os campos abaixo e rode:
    python praticas/quiz_encontro2.py
As perguntas estão em praticas/QUIZ.md.
"""

ALUNO = "Renato Schmidt"            # seu nome completo
MATRICULA = "256124"        # opcional

# Trabalho Orientado: comece a pensar no tema. Uma ou duas frases bastam por enquanto.
TEMA_TRABALHO = "Organizador de receitas médicas: aplicação que lê fotos de receitas médicas (dados fictícios, sem dados pessoais), extrai medicamentos, doses e horários em JSON validado e monta um calendário de horários, mandando casos duvidosos para revisão humana."

RESPOSTAS = {
    1: "b",   # a, b, c ou d
    2: "c",
    3: "a",
    4: "b",
    5: "d",
    6: "a",
    7: "c",
    8: "b",
}

# Prática 3: qual variante você escolheria para produção, e por quê? (acurácia e tokens)
JUSTIFICATIVA_P3 = ("Escolheria a variante A (zero-shot): na minha execução as três variantes acertaram "
                    "100%% dos campos (9/9 em emitente, data e total), e a A custa 1717 tokens de entrada "
                    "por chamada, quase igual à C (1684) e 40%% menos que a B (2858), que dobra o custo "
                    "sem ganho de acurácia. A C (Set-of-Mark) fica de reserva para imagens mais difíceis, "
                    "onde apontar regiões numeradas deve ajudar o modelo a localizar os campos.")


if __name__ == "__main__":
    faltando = [q for q, r in RESPOSTAS.items() if str(r).strip().lower() not in ("a", "b", "c", "d")]
    print("Aluno:", ALUNO or "NOME NÃO PREENCHIDO")
    print("Tema do Trabalho Orientado:", TEMA_TRABALHO or "AINDA NÃO DEFINIDO: comece a pensar nele")
    print("Respostas:", {q: str(r).strip().lower() for q, r in RESPOSTAS.items()})
    print("Justificativa da Prática 3:", "preenchida" if JUSTIFICATIVA_P3.strip() else "FALTANDO")
    if faltando:
        print("Atenção, perguntas sem resposta válida:", faltando)
    elif ALUNO and JUSTIFICATIVA_P3.strip():
        print("Entrega completa. Envie o link do seu repositório (ou o .zip, sem o arquivo .env) pelo portal.")
