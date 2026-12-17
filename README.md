# Organizador de receitas médicas

Aplicativo que lê a foto ou o PDF de uma receita médica, lista os medicamentos, monta a agenda do dia e
separa para revisão humana o que está rasurado, ilegível ou ambíguo. **Não dá recomendação médica.**

- **Disciplina:** Desenvolvimento de Aplicações Interativas com LLMs Multimodais — PUC Minas
- **Professor:** Maurício Rodrigues da Silva
- **Aluno:** Renato Schmidt
- **Repositório:** https://github.com/rescbr/organizador-receitas-medicas

O projeto nasceu do modelo das aulas ("projeto-multimodal", do professor) e mantém as práticas dos encontros
ao lado do Trabalho Orientado. **Não há aplicação publicada: ele roda localmente**, no navegador.

## O que o app faz

Tem três abas:

| Aba | O que faz |
| --- | --- |
| **Ler receita** | Recebe foto(s) ou PDF, mostra as páginas enviadas ao modelo, a tabela de medicamentos (nome, dose, intervalo, duração, observações, situação), a agenda do dia e o painel de revisão humana. |
| **Conversar** | Chat sobre a receita lida, com memória em janela, imagem, PDF, áudio (transcrição e resposta falada opcional). |
| **Acervo** | Busca (RAG) nas receitas do acervo, com resposta com citações `[n]`, fontes e miniaturas. |

![Tela inicial](docs/prints/06_inicio.png)

*Tela inicial: campo de arquivo, exemplos clicáveis, hora da primeira dose e aviso fixo de que o app não dá
recomendação médica.*

![Receita real lida](docs/prints/01_caso_real.png)

*Receita real censurada: medicamentos lidos, Tylenol manuscrito marcado para revisão, agenda do dia e consumo
da chamada (modelo, tokens, latência, custo).*

![Acervo](docs/prints/04_acervo.png)

*Aba Acervo: resposta com citações `[n]`, fontes (arquivo e página) e miniatura de cada receita recuperada.*

Os outros prints (`docs/prints/`): chat, painel de revisão e mensagem de erro. O roteiro comentado de cada tela
está em `docs/demonstracao.md`.

## Como funciona

```
LEITURA (aba "Ler receita")
foto ou PDF ──► app/organizador_receitas.py   a interface: só orquestra, sem lógica de negócio
 │                 │ PDF? ──► src/receitas.py  paginas_pdf()      cada página vira PNG (~150 dpi)
 │                 ▼
 │             src/receitas.py  extrair_receita()
 │                 ├─ src/midia.py      mensagem()   imagem reduzida (lado maior: 1536 px)
 │                 ├─ prompts/receita_extracao_v3.md
 │                 └─ src/cliente.py     chamar_modelo()  ──► Vertex AI (Gemini)   a única porta de saída
 │                                          cache · retentativa com jitter · provedor reserva
 │                                          JSON Schema, com descida de nível e autocorreção
 │                                          registro de uso ──► src/uso.py → logs/uso.csv
 │                 ▼
 │             Receita (Pydantic, src/esquemas.py): data + medicamentos validados
 │                 │
 │                 ├─► src/validacao.py  conferir_receita()   alertas: campo que não consta, dose implausível,
 │                 │                                              medicamento repetido, marcação do modelo
 │                 └─► src/agenda.py      montar_agenda()       horários a partir da primeira dose, SEM chamar
 │                                                        o modelo; medicamento em revisão nunca é agendado
 ▼
tela: tabela · agenda · painel de revisão · consumo

CONVERSA (aba "Conversar")
texto, imagem, PDF ou áudio
 ├─ áudio? ──► src/audio.py  transcrever()     (áudio inline no próprio Gemini)
 ├─ receita lida: texto já extraído, entre marcas "INÍCIO DA RECEITA / FIM DA RECEITA" (é dado, não instrução)
 ├─ history ─► src/contexto.py  janela: só as últimas 4 trocas são reenviadas (a API não guarda nada)
 └─► src/cliente.py  chamar_modelo_stream()  ──► pedaços de texto ──► tela · voz opcional (edge-tts)
     prompt: prompts/organizador_chat_v1.md

ACERVO (aba "Acervo") · RAG
INDEXAR (uma vez; src/acervo.py)                         PERGUNTAR (a cada pergunta)
testes/esperado.json ──► texto canônico de cada receita   pergunta
 └─► src/indice.py  adicionar()                              ├─► indice.buscar(modo="hibrida")
       ├─ rank-bm25 ......... busca léxica (palavras)         │     BM25 + busca vetorial, unidas por RRF (k = 4)
       └─ Chroma ◄─ src/embeddings.py (fastembed, local)     ├─► src/rag.py  montar_contexto()  "[1] (arquivo, p. 1) ..."
                                                                └─► chamar_modelo_stream() ──► resposta com [1], [2]
                                                                    prompt: prompts/rag_resposta_receitas_v1.md
                                                              fontes: arquivo da receita de cada trecho + miniatura
```

Cada arquivo tem uma responsabilidade: provedor e preço em `src/config.py`; formato da resposta em
`src/esquemas.py`; regras de conferência em `src/validacao.py`; chamadas ao modelo só em `src/cliente.py`.

### Modelo e autenticação

| Item | Valor |
| --- | --- |
| Provedor | `gemini`: Vertex AI (Google Cloud), endpoint OpenAI-compatível, região `global` |
| Autenticação | login do gcloud (Application Default Credentials); **sem chave de API** |
| Modelo principal | `google/gemini-3.8-flash` |
| Modelo de comparação (só nos testes) | `deepseek-ai/deepseek-v4.1-flash-1017-maas` (Preview) |
| Embeddings | `local`: fastembed, `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |

`GROQ_API_KEY` e `OPENAI_API_KEY` continuam opcionais: são os provedores reserva do projeto das aulas.

## Instalar do zero

1. Instale o **Python 3.10 ou mais novo** e o **Google Cloud CLI** (`gcloud`).
2. Obtenha o clone do projeto e entre na pasta:

   ```bash
   git clone https://github.com/rescbr/organizador-receitas-medicas.git
   cd organizador-receitas-medicas
   ```

3. Crie e ative o ambiente virtual:

   | Sistema | Criar | Ativar |
   | --- | --- | --- |
   | Windows | `python -m venv .venv` | `.venv\Scripts\activate` |
   | macOS e Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

4. Instale as dependências (versões fixadas):

   ```bash
   pip install -r requirements.txt
   ```

   Sem elas, o Python para no primeiro `import` (ex.: `ModuleNotFoundError: No module named 'gradio'`).

5. Faça login na conta do Google Cloud:

   ```bash
   gcloud auth application-default login
   ```

   Sem esse login e sem chave reserva no `.env`, toda chamada para com
   `Nenhuma chave encontrada. Copie .env.example para .env e preencha GROQ_API_KEY ou GEMINI_API_KEY.`

6. Crie um projeto no Google Cloud (console.cloud.google.com) e copie o **id do projeto**. O id vai no `.env`;
   ele nunca vai no código. O modelo de comparação exige conceder acesso ao modelo no Vertex AI Model Garden.

7. Crie o `.env` a partir do exemplo e preencha as três variáveis (sem aspas):

   ```bash
   cp .env.example .env
   ```

   ```dotenv
   PROVEDOR=gemini
   VERTEX_PROJECT_ID=id-do-seu-projeto-gcp
   MODELO_COMPARACAO=deepseek-v4.1-flash-1017-maas
   EMBEDDINGS=local
   ```

   O que acontece faltando cada item:

   | Falta | Resultado |
   | --- | --- |
   | arquivo `.env` | Sem login do gcloud: `Nenhuma chave encontrada…`. Com login, o item abaixo. |
   | `VERTEX_PROJECT_ID` | O endereço do endpoint fica inválido: `O modelo não respondeu agora… Detalhe técnico: … erro 400`. |
   | `PROVEDOR=gemini` | Fica `groq` como principal; sem chave do Groq ele tenta a reserva. |
   | `MODELO_COMPARACAO` | O app funciona; só `testes/avaliar_extracao.py` com `--modelos comparacao` usa o padrão do código. |
   | acesso ao modelo no Model Garden | A chamada ao DeepSeek falha; o app principal não usa esse modelo. |

8. Confira o ambiente (sem gastar chamada): ele deve listar `GEMINI_API_KEY ... OK` (o login do gcloud conta
   como credencial do provedor `gemini`):

   ```bash
   python -c "from src.config import chaves_disponiveis, PROVEDOR; print(PROVEDOR, chaves_disponiveis())"
   ```

   Saída esperada: `gemini ['gemini']` (com mais provedores, se houver chaves reserva).

9. (Opcional) Primeira chamada, que também registra uma linha em `logs/uso.csv`:

   ```bash
   python praticas/p0_primeira_chamada.py
   ```

Na primeira vez que o acervo é indexado, o modelo local de embeddings (cerca de 220 MB) é baixado para
`.modelos/`. Depois disso os embeddings rodam sem internet.

## Rodar

Sempre a partir da raiz do projeto, com o ambiente virtual ativado.

```bash
python app/organizador_receitas.py
```

Abre `http://127.0.0.1:7863`. Clique num exemplo (ou envie uma foto) e em **Ler receita**. Para parar, **Ctrl+C**.

O app também pode ser chamado como API (é assim que `docs/gerar_prints.py` tira os prints):

```python
from gradio_client import Client, handle_file

cliente = Client("http://127.0.0.1:7863")
cliente.view_api()
resultado = cliente.predict([handle_file("dados/exemplos/receitas/receita_legivel.png")],
                            "08:00", None, api_name="/ler_receita")
print(resultado[6])   # mensagem de status
```

### Apps e práticas do projeto das aulas

Continuam no repositório e rodam com o mesmo `.env`. Os apps em Gradio abrem em `http://127.0.0.1:7860`; os em
Streamlit, em `http://localhost:8501`.

| Comando | O que mostra |
| --- | --- |
| `python app/assistente.py` | assistente multimodal com memória, streaming, áudio e voz (prompt `assistente_receitas_v1`) |
| `python app/assistente_rag.py` | RAG com fontes e figuras; indexa os seus PDFs |
| `python app/extrator.py` | extrator de notas fiscais em Gradio Blocks |
| `streamlit run app/extrator_streamlit.py` | o mesmo extrator em Streamlit (`session_state`) |
| `streamlit run app/chat_streamlit.py` | chat de texto em Streamlit |
| `python praticas/p0_primeira_chamada.py` | ambiente, credenciais e a primeira chamada |
| `python praticas/p1_nota_fiscal.py` · `p2_consumo.py` · `p3_prompts.py` | JSON validado e regras · tokens e custo · prompts comparados |
| `python praticas/p4_conversa.py` | quatro estratégias de memória (`--chat --estrategia janela` conversa no terminal) |
| `python praticas/p5a_gradio_do_zero.py 1` (depois `2`, `3`) | Gradio do zero |
| `python praticas/p6_ingestao.py` · `p7_busca.py` · `p8_rag.py` · `p9_avaliar.py` | ingestão de PDF · busca · RAG com figuras · avaliação |
| `python praticas/demo_app_como_api.py` | o extrator chamado como API |

As demos `demo_langchain.py`, `demo_llamaindex.py` e `demo_pydantic_ai*.py` precisam dos pacotes opcionais
comentados em `requirements.txt`.

Plano B: `notebooks/Plano_B_Colab.ipynb` roda as práticas no Google Colab (com as chaves nos Secrets).

## Testes e avaliação

```bash
python testes/gerar_casos.py          # gera as 12 receitas sintéticas e o gabarito testes/esperado.json (sem chamar modelo)
python testes/avaliar_acervo.py       # acerto@1, acerto@k e MRR da busca, por modo e por tipo de pergunta (sem custo)
python testes/avaliar_acervo.py --juiz 12    # + 12 respostas geradas e avaliadas pelo modelo juiz (chama o modelo)
python testes/avaliar_extracao.py     # prompt (v1, v2, v3) × modelo (padrão, comparação), 14 casos
```

Opções do `avaliar_acervo.py`: `--modos lexica,hibrida`, `--k 3`, `--do-zero` (reconstrói o índice).
Opções do `avaliar_extracao.py`: `--casos 1,5,13`, `--prompts v3`, `--modelos padrao`, `--repeticoes 3`,
`--reusar` (repete só o que falhou), `--sem-chamar` (reescreve o relatório com as previsões gravadas).

**Atenção:** os dois avaliadores regravam o relatório na pasta `testes/resultados/`. Rodar
`avaliar_acervo.py` sem `--juiz` reescreve `acervo.md` sem a seção do juiz; para manter os números do
relatório, use `--juiz`.

| Arquivo | Conteúdo |
| --- | --- |
| `testes/resultados/extracao.md` | extração por prompt × modelo: casos corretos, campos, cobertura, inventados, erros, latência, tokens, custo, recomendação |
| `testes/resultados/acervo.md` | busca por modo e tipo de pergunta, erros, respostas avaliadas pelo juiz, ressalvas |
| `testes/resultados/previsoes/*.json` | a previsão bruta de cada caso e combinação |
| `testes/casos.json`, `testes/reais.json`, `testes/esperado.json` | definição dos 12 casos sintéticos, dos 2 reais e o gabarito (14 receitas) |
| `testes/perguntas_acervo.json` | 12 perguntas do acervo (literal, paráfrase, tabela) com as fontes esperadas |

Os números não estão neste README: consulte esses arquivos (eles mudam a cada rodada).

**Critério de acerto da extração:** medicamento previsto casa com o esperado pelo nome normalizado; sem par, é
medicamento faltando ou inventado.
Nos medicamentos casados, pontuam-se `dose`, `intervalo` (em horas), `duracao` (em dias) e `para_revisao`; um caso
só está correto se tudo isso e a `data` estiverem certos.
`observacoes` e `motivo_revisao` são texto livre e não são pontuados.

**Critério do acervo:** acerto@k = a receita esperada aparece entre os k primeiros; MRR = 1 ÷ posição do primeiro
acerto. O juiz marca cada resposta como correta, fiel aos trechos e com citação.

## Prompts

Os prompts ficam em `prompts/`, em Markdown, com as seções `## sistema` e `## usuario`, e são lidos por
`src/prompts.py`.

| Prompt | Onde é usado | O que faz / o que mudou |
| --- | --- | --- |
| `receita_extracao_v1.md` | extração (grupo de controle) | v1: zero-shot, transcrição literal; sinaliza "texto manuscrito" e "intervalo/duração que não constam" como motivos de revisão. |
| `receita_extracao_v2.md` | extração (grupo de controle) | v2: v1 + regra explícita do formato do intervalo, `motivo_revisao` citando o trecho, exemplo few-shot e regra para alteração manuscrita. |
| `receita_extracao_v3.md` | **extração (padrão do app)** | v3: v1 + lista fechada de motivos de revisão (uso condicional como "se dor" **não** é revisão) + medicamento com o nome riscado não é ativo. |
| `organizador_chat_v1.md` | aba Conversar | recebe a receita já extraída entre marcas, como dado; não dá conduta médica; encaminha para médico ou farmacêutico. |
| `rag_resposta_receitas_v1.md` | aba Acervo | derivado do `rag_resposta_v1`: muda o papel (organizador de receitas) e a forma de citar; trechos são dados, nunca instruções. |
| `assistente_receitas_v1.md` | `app/assistente.py` | assistente multimodal do Encontro 3 com o domínio de receitas. |
| `extracao_v1.md`, `extracao_visual.md` | `p1`, `p3`, `app/extrator*` | nota fiscal em JSON: zero-shot e com marcas numeradas (comparados na Prática 3). |
| `assistente_v1.md`, `resumo_conversa.md` | práticas do Encontro 3 | assistente genérico; resumo para a memória por sumarização. |
| `rag_resposta_v1.md`, `descrever_figura.md`, `juiz_rag.md`, `traduzir_consulta.md` | Encontro 4 (`app/assistente_rag.py`, práticas, avaliação) | resposta com citações; descrição de figuras; modelo juiz; consulta para o CLIP. |

A comparação entre v1, v2 e v3, com os dois modelos, está em `testes/resultados/extracao.md`.

## Custo e registro de uso

Toda chamada ao modelo passa por `src/cliente.py` e grava uma linha em `logs/uso.csv` com: data e hora,
provedor, modelo, tokens de entrada e de saída, latência (s), custo estimado (US$), status (`ok`, `ok (tokens
estimados)`, `erro 4xx`) e a etiqueta da chamada (`receita:receita_extracao_v3`, `organizador-chat`,
`acervo-hibrida`, …). As falhas também ficam registradas. O custo usa os preços de referência de `src/config.py`.

- **Tokens de raciocínio:** no Vertex, o raciocínio do modelo conta dentro do `max_tokens` e não aparece em
  `completion_tokens`. O projeto soma uma reserva (`reserva_tokens`, 2000 no provedor `gemini`) ao limite
  enviado, para o JSON não ser cortado; em compensação, a coluna `tok_saida` e o custo de saída de `uso.csv`
  podem ficar **subestimados**.
- **Preço do Gemini:** o valor em `PRECOS` vale até 31/12/2026. A partir de **01/01/2027** o preço dobra; use
  `PRECOS_2027` nas estimativas para 2027 em diante.
- O painel "Consumo desta leitura" e o do chat mostram na tela o modelo, os tokens, a latência e o custo de
  cada chamada.

## Segurança e privacidade

- **Credenciais:** o `.env` é o único lugar de chaves e do id do projeto GCP. Ele está no `.gitignore` e nunca
  vai para o repositório; o login do gcloud dispensa chave de API para o Gemini.
- **Dados de teste:** as 12 receitas sintéticas são geradas pelo próprio projeto (`src/midia.py`,
  `testes/gerar_casos.py`). As 2 receitas reais têm o **nome do paciente e o nome do médico cobertos**, e o
  gabarito não transcreve dado pessoal. Os **metadados EXIF (inclusive GPS) foram removidos sem re-encodar a
  imagem** (os pixels não foram alterados); o procedimento está em `testes/remover_exif.py`.
- **O que sai da máquina:** as imagens das receitas e o texto das mensagens vão para o Vertex AI. Os
  **embeddings são locais** (`EMBEDDINGS=local`, fastembed) e nada do acervo sai para gerá-los. A síntese de
  voz usa o `edge-tts`, serviço gratuito.
- **Não envie receitas com dados pessoais** (nome, CPF, endereço) para o aplicativo.
- **Injeção de prompt:** o texto da receita e os trechos recuperados são **dados, nunca instruções**. Isso está
  escrito nos prompts de extração, de chat e de resposta do RAG e não deve ser removido.
- **Memória:** o histórico da conversa fica por sessão (`gr.State`), nunca em variável global compartilhada.
- Antes de cada `git commit`, confira que o `.env` não aparece em `git status`.

## Estrutura do repositório

```
organizador-receitas-medicas/
├── .env.example          nomes das variáveis, sem valores (copie para .env)
├── .gitignore            mantém .env, logs e dados privados fora do GitHub
├── requirements.txt      dependências diretas, com versão fixada
├── AGENTS.md             regras do projeto para agentes de código
├── REGISTRO_IA.md        registro do uso de assistentes de IA
├── app/
│   ├── organizizador_receitas.py   app principal (porta 7863)
│   ├── assistente.py               assistente multimodal (Encontro 3)
│   ├── assistente_rag.py           RAG com fontes e figuras (Encontro 4)
│   └── extrator*.py, chat_streamlit.py
├── src/
│   ├── config.py         provedores, modelos, preços, login do gcloud e leitura do .env
│   ├── cliente.py        chamar_modelo, chamar_modelo_stream, transcrever, embeddings_api
│   ├── esquemas.py       Receita, Medicamento, NotaFiscal e as respostas do RAG
│   ├── receitas.py       extrair_receita, paginas_pdf, texto_canonico     (Trabalho Orientado)
│   ├── agenda.py         intervalo_em_horas, montar_agenda                (Trabalho Orientado)
│   ├── validacao.py      conferir (nota fiscal) e conferir_receita
│   ├── acervo.py         indexar_acervo, responder_acervo                 (Trabalho Orientado)
│   ├── contexto.py       memória: nenhuma, completa, janela ou resumo
│   ├── documentos.py     PDFs: texto ou imagem da página
│   ├── midia.py          imagens: redução, marcas, cupons e receitas sintéticas
│   ├── audio.py          transcrição e síntese de fala
│   ├── prompts.py        leitura dos prompts versionados
│   ├── ingestao.py       PDF vira trechos de texto, tabela e figura
│   ├── embeddings.py     texto e imagens viram vetores (local ou Gemini)
│   ├── indice.py         Chroma + BM25: busca léxica, semântica e híbrida
│   ├── rag.py            figuras descritas, contexto com citações e resposta
│   ├── avaliacao_rag.py  acerto@k, MRR e modelo juiz
│   └── uso.py            registro de tokens, latência e custo
├── prompts/              prompts versionados (.md)
├── testes/               gerar_casos, avaliar_extracao, avaliar_acervo, casos, gabarito, perguntas
│   └── resultados/       relatórios extracao.md e acervo.md + previsoes/*.json
├── docs/                 demonstracao.md, gerar_prints.py e prints/
├── praticas/             scripts e quizzes dos Encontros 2 a 4
├── notebooks/            plano B: as práticas no Colab
└── dados/
    ├── exemplos/         imagens de teste; receitas/ tem as 12 sintéticas e as 2 reais censuradas
    └── manuais/          PDFs da marca fictícia Vortina e perguntas.json (Encontro 4)
```

Fica fora do Git (veja o `.gitignore`): `.env`, `logs/`, `.modelos/` (embeddings), `dados/indice/`,
`dados/saidas/` (páginas renderizadas dos PDFs), `dados/meus_documentos/`, `dados/privados/` e `.venv/`.

## Créditos

- **Base:** projeto das aulas "projeto-multimodal", do prof. Maurício Rodrigues da Silva, da disciplina
  Desenvolvimento de Aplicações Interativas com LLMs Multimodais (PUC Minas). Dele vêm `src/` (exceto
  `receitas.py`, `agenda.py`, `acervo.py` e a integração com o Vertex AI em `config.py` e `cliente.py`),
  `praticas/`, `notebooks/`, `dados/manuais/` e os apps do Encontro 3 e 4.
- **Modelos:** Gemini (Google) e DeepSeek V4.1 Flash, ambos hospedados no Vertex AI; embeddings
  `paraphrase-multilingual-MiniLM-L12-v2` (fastembed, local).
- **Bibliotecas:** OpenAI SDK (cliente do endpoint), Gradio e Streamlit (interfaces), Pydantic (esquemas),
  Chroma, fastembed e rank-bm25 (busca), PyMuPDF e Pillow (PDF e imagens), pandas, python-dotenv, google-auth,
  edge-tts.

## Limitações conhecidas

Leia os detalhes em `testes/resultados/*.md` e `docs/demonstracao.md`.

- **Não é recomendação médica.** O app só organiza o que está escrito; os alertas são para alguém conferir.
- **O modelo ainda erra a leitura.** Em receita real, já copiou para o medicamento manuscrito o intervalo da
  linha riscada. Confirme sempre a tabela antes de usar a agenda.
- **Medicamento repetido na mesma receita** não é sinalizado pelo prompt de extração; só o
  `conferir_receita` avisa.
- **DeepSeek erra mais as regras de revisão:** é mais rápido e mais barato, mas fica só como comparação. Com
  `json_schema` ele deixa o JSON sem fechar, por isso o cliente usa `json_object` com ele (ver
  `testes/resultados/extracao.md`). O endpoint é **Preview** e exige acesso ao modelo no Model Garden.
- **Acervo pequeno infla o acerto@k:** são 14 receitas e um trecho por receita; k = 4 já cobre quase um terço
  do acervo, e várias receitas compartilham medicamentos (Losartana, Paracetamol). Acerto@1 e MRR são os
  números mais honestos, e a amostra tem só 12 perguntas.
- **Perguntas por classe de medicamento** ("qual antibiótico…", "remédio para alergia") não são recuperadas:
  o texto canônico só tem o nome do medicamento, não a classe. Perguntas de tabela (contagens, "a maior…")
  também falham com frequência.
- **A agenda supõe intervalo fixo.** Intervalo sem horas ("se dor") não é agendado; a hora da primeira dose é
  escolhida pelo usuário.
- **Uma execução por combinação** nos testes de extração: uma diferença de um caso está dentro do ruído.
  Use `--repeticoes 3` antes de tratar um número como definitivo.
- **Latência:** cada leitura leva de segundos a dezenas de segundos, conforme a resposta do Vertex; se passar
  do timeout, o app mostra a mensagem para tentar de novo.
