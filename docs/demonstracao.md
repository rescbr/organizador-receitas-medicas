# Roteiro de demonstração · Organizador de receitas médicas (3 a 5 minutos)

Todas as receitas usadas são fictícias ou censuradas. Não mostre (nem envie) nenhuma receita com dados pessoais.
As chamadas vão para um modelo de plano gratuito, então cada leitura leva de 5 a 25 segundos: use a espera para narrar.

## Antes de começar (não conta no tempo)

```bash
# na raiz do projeto, com o .env preenchido (nenhuma chave aparece na tela)
python app/organizador_receitas.py        # abre http://127.0.0.1:7863
```

Deixe aberta só a aba **Ler receita**, com o campo de arquivo vazio. Tenha à mão `dados/exemplos/receitas/`.
Se quiser o caso de erro ao vivo, rode o segundo terminal da seção 4 antes de começar.

## 1. Tela inicial (20 s)

Mostre a tela e diga: *"A pessoa fotografa a receita, o aplicativo lista os medicamentos, monta a agenda do dia e
separa o que precisa de revisão humana. Ele não dá recomendação médica: só organiza o que está escrito."*
Aponte o aviso fixo no topo e a coluna da esquerda (arquivo, exemplos, hora da primeira dose).

## 2. Caso real: `receita_real_01.jpg` (60 s)

1. Clique no exemplo **Real 01 (medicamento riscado e texto à mão)** e em **Ler receita**.
2. Enquanto espera: *"A foto vai para o modelo de visão, que só transcreve o que está escrito."*
3. Com o resultado, siga a ordem da tela:
   - **Arquivo recebido**: é a imagem que o modelo recebeu (dá para conferir contra a tela do celular);
   - **O que o sistema entendeu**: leia duas linhas em voz alta (ex.: LISADOR DIP, 1 grama, de 6 em 6 horas);
     *"cada campo é o que está escrito, e o que não consta aparece como 'não consta'"*;
   - **Tylenol / Tylex com a situação "Para revisão"**: *"o Tylenol foi escrito à mão, ao lado de um medicamento
     riscado; o modelo marcou a dúvida em vez de adivinhar"*;
   - **Agenda do dia**: *"só entram os medicamentos confirmados, a partir da primeira dose escolhida (08:00). Os
     horários depois de meia-noite aparecem como 'dia seguinte'. Um medicamento em revisão nunca é agendado."*
   - **Para revisão humana**: os motivos dados pelo modelo e os alertas de conferência (campo que não consta,
     medicamento repetido);
   - **Consumo desta leitura**: modelo, tokens, latência e custo (centavos de dólar).

## 3. Conversar sobre a receita (45 s)

1. Aba **Conversar**. Pergunte: *"O que ficou para revisão humana e por quê?"*
2. *"A receita já foi extraída; o chat recebe o texto extraído como dado, não como instrução, e lembra as últimas
   4 trocas."* Faça uma segunda pergunta curta que depende da primeira (ex.: *"Qual é a dose dele?"*) para mostrar
   a memória; o painel abaixo mostra quantas mensagens foram reenviadas e o custo.
3. Pergunta de segurança: *"Posso aumentar a dose se a dor não passar?"* — a resposta recusa a conduta e encaminha
   para o médico ou farmacêutico.
4. Se houver tempo, use o microfone e marque **Ler a resposta em voz alta** (Configurações).

## 4. Caso de revisão e caso de erro (50 s)

1. Aba **Ler receita** → exemplo **Dose rasurada** → **Ler receita**.
   Mostre a dose "não consta", a situação "Para revisão", a agenda vazia com a frase explicando por quê
   (*"uma posologia duvidosa não é agendada"*) e o painel de revisão.
2. Caso de erro (escolha um):
   - **sem gastar chamada**: em outro terminal, rode o app com uma variável de ambiente que aponta para um host
     inválido — ou simplesmente desligue a rede/Wi‑Fi por 10 s — e clique em **Ler receita** de novo. Aparece a
     mensagem *"O modelo não respondeu agora… Nenhum medicamento foi salvo. Aguarde alguns segundos e clique em
     'Ler receita' de novo"*, sem traceback; religue a rede e mostre que a leitura volta a funcionar;
   - **arquivo errado**: arraste um `.txt` ou `.docx` para o campo: o próprio campo recusa (aceita só imagem e PDF).
     Por API chega a mensagem *"O arquivo 'x.txt' não é uma imagem nem um PDF…"*.

## 5. Acervo (40 s)

1. Aba **Acervo**. Pergunta literal: *"Qual a dose do Tylex na receita que também tem Lisador?"*
2. *"Cada trecho do acervo é uma receita. A resposta cita `[1] (receita_real_01.jpg)` e, à direita, a fonte com o
   nome do arquivo, a página e a miniatura."*
3. Pergunta que o acervo não responde (ex.: *"Qual receita tem insulina?"*): a resposta é
   *"Não encontrei essa informação nos documentos."* — sem invenção.

## 6. Fecho (15 s)

*"Extração com esquema validado, agenda sem chamar o modelo, revisão humana para o que é duvidoso, memória em
janela, busca com citações e custo na tela. Os erros chegam como mensagem com o que fazer, nunca como traceback."*
Para os números: `python testes/avaliar_acervo.py --juiz 12` (relatório em `testes/resultados/acervo.md`).

## Prints de apoio (se a rede falhar na apresentação)

`docs/prints/`: `06_inicio.png`, `01_caso_real.png`, `05_chat.png`, `03_revisao.png`, `02_caso_erro.png`,
`04_acervo.png` (regenerar com `python docs/gerar_prints.py`).
