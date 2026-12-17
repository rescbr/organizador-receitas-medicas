"""Entrega do Encontro 3: identificação, Trabalho Orientado, quiz e reflexão sobre a interface.

Preencha os campos abaixo e rode:
    python praticas/quiz_encontro3.py
As perguntas estão em praticas/QUIZ3.md.
"""

ALUNO = "Renato Schmidt"            # seu nome completo
MATRICULA = "256124"        # opcional

# Trabalho Orientado: o tema (pode ter mudado desde o Encontro 2) e a interface que você imagina.
TEMA_TRABALHO = ("Organizador de receitas médicas: aplicação que lê fotos de receitas médicas (dados fictícios, "
                 "sem dados pessoais), extrai medicamentos, doses e horários e monta um calendário de horários, "
                 "mandando casos duvidosos (rasuras, intervalo ou duração que não constam) para revisão humana.")
INTERFACE = ("A pessoa envia a foto da receita pelo celular (ou em PDF) e conversa em linguagem natural; "
             "vê de volta a lista de medicamentos com dose, intervalo e duração, o calendário de horários do dia "
             "e os trechos marcados para revisão humana, com o custo da resposta no painel de consumo.")

RESPOSTAS = {
    1: "b",   # a API não tem memória: o histórico (e a imagem) precisam ser reenviados a cada chamada
    2: "c",   # cada pergunta reenvia todas as anteriores: o total enviado cresce como 1 + 2 + 3 + ...
    3: "a",   # o resumo só guarda o que foi dito; a data nunca tinha sido citada na conversa
    4: "a",   # Interface gera a tela a partir de uma função; Blocks monta o layout e liga vários eventos
    5: "d",   # o histórico é guardado pelo próprio componente do Gradio, na sessão do navegador
    6: "c",   # a função usa yield a cada pedaço, devolvendo o texto acumulado
    7: "b",   # mostrar o que o sistema entendeu (transcrição, imagem enviada) calibra a confiança
    8: "a",   # variável global é compartilhada por todos os usuários conectados
    9: "b",   # o script inteiro roda de novo a cada clique; o valor precisa ficar em st.session_state
    10: "c",  # no Gradio, todo evento com api_name vira um endpoint pronto
    11: "b",  # o Agent devolve a saída validada e devolve o erro ao modelo pedindo a correção
}

# Prática 4: qual estratégia de memória você usaria no seu Trabalho Orientado, e por quê? (custo e o que precisa ser lembrado)
ESTRATEGIA_MEMORIA = (
    "Janela (as últimas 4 trocas, mantendo a imagem da receita do turno mais recente). No meu projeto a conversa "
    "é curta: a pessoa envia uma receita e faz de 1 a 3 perguntas sobre ela (lista dos medicamentos, horários do dia, "
    "o que precisa de revisão), e o que precisa ser lembrado é o conteúdo da receita atual, não a conversa inteira. "
    "Na Prática 4 (5 perguntas, janela de 2 trocas) os tokens de entrada totais foram: nenhuma 1984, completa 7007, "
    "janela 4614 e resumo 4616. A completa custa 52% a mais que a janela e cresce como 1 + 2 + 3 + ... a cada pergunta, "
    "sem ganho para uma conversa curta. A resumo empata em tokens, mas gastou 1 chamada extra para resumir e, ainda "
    "assim, perdeu a data da compra (o resumo só guarda o que já foi dito). A nenhuma é a mais barata, mas no teste do "
    "assistente a pergunta 'e se dividirmos por dois?' ficou sem contexto (341 tokens de entrada contra 1543 da janela, "
    "que reenviou 2 mensagens e lembrou o total). Para o meu domínio, perder o contexto da receita faria o assistente "
    "inventar horários, então a janela é o melhor equilíbrio entre custo e o que precisa ser lembrado."
)

if __name__ == "__main__":
    faltando = [q for q, r in RESPOSTAS.items() if str(r).strip().lower() not in ("a", "b", "c", "d")]
    print("Aluno:", ALUNO or "NOME NÃO PREENCHIDO")
    print("Tema do Trabalho Orientado:", TEMA_TRABALHO or "AINDA NÃO DEFINIDO")
    print("Interface imaginada:", INTERFACE or "FALTANDO")
    print("Respostas:", {q: str(r).strip().lower() for q, r in RESPOSTAS.items()})
    print("Estratégia de memória:", "preenchida" if ESTRATEGIA_MEMORIA.strip() else "FALTANDO")
    if faltando:
        print("Atenção, perguntas sem resposta válida:", faltando)
    elif ALUNO and INTERFACE.strip() and ESTRATEGIA_MEMORIA.strip():
        print("Entrega completa. Envie o link do seu repositório (ou o .zip, sem .env e sem .venv) pelo portal.")
