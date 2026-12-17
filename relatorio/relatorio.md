# Organizador de receitas médicas

| | |
|---|---|
| **Título** | Organizador de receitas médicas: leitura multimodal de receitas com agenda, revisão humana e busca no acervo |
| **Aluno** | Renato Schmidt (trabalho individual) |
| **Disciplina** | Desenvolvimento de Aplicações Interativas com LLMs Multimodais — PUC Minas |
| **Professor** | Maurício Rodrigues da Silva |
| **Repositório** | https://github.com/rescbr/organizador-receitas-medicas |
| **Aplicação** | Não publicada; roda localmente (instruções na seção 3.6) |
| **Data** | 16 de dezembro de 2026 |

## 1. Objetivo do projeto

O aplicativo lê a foto ou o PDF de uma receita médica, lista os medicamentos com dose, intervalo e duração, monta a agenda do dia a partir da hora da primeira dose e separa para revisão humana o que está rasurado, ilegível ou ambíguo. Tem também um chat sobre a receita lida e uma busca (RAG) no acervo de receitas, com resposta citada. O resultado esperado para o usuário é uma tabela conferível contra a foto, horários do dia para os medicamentos cuja posologia está completa e uma lista curta do que alguém precisa conferir antes de usar. Ele não dá recomendação médica: só organiza o que está escrito.

## 2. Problema que resolve

**Problema e para quem.** Receita médica no Brasil costuma vir em papel, manuscrita ou impressa e alterada à caneta. Quem usa a receita ou cuida de alguém precisa, em casa, responder perguntas simples — quais os medicamentos, qual a dose, a cada quantas horas, por quantos dias — relendo um texto com rasuras, abreviações e alterações à mão. Um erro de leitura (uma dose trocada, um medicamento riscado entendido como ativo) tem consequência concreta. Não é ferramenta clínica nem substitui o médico ou o farmacêutico.

**Como é resolvido hoje.** Manualmente: a pessoa relê o papel, copia os horários para o celular e pergunta ao farmacêutico quando não consegue ler. Aplicativos de lembrete de remédios exigem que o usuário digite nome, dose e intervalo de cada medicamento. OCR tradicional (Tesseract e similares) transcreve caracteres, mas não decide o que é um medicamento, o que é orientação geral ("retorno em 30 dias"), o que é uma linha riscada nem o que é uso condicional ("se dor").

**Por que multimodal.** A entrada é uma imagem de celular ou a página renderizada de um PDF, e a informação relevante é visual: rasura, tarja, texto riscado, manuscrito na margem, negrito, colunas. Um modelo só de texto exigiria uma etapa de OCR cujos erros se propagariam sem marcação. Um modelo de visão lê o texto e, ao mesmo tempo, sinaliza o que está visualmente duvidoso, devolvendo `para_revisao = true` com o trecho que motivou a dúvida. O chat também aceita áudio (transcrição pelo mesmo modelo) e imagem, mas a multimodalidade essencial do projeto é imagem → estrutura.

## 3. Metodologia

### 3.1 Dados

| Conjunto | Quantidade | Origem | Uso |
|---|---|---|---|
| Receitas sintéticas | 12 (PNG) | desenhadas pelo projeto (`gerar_receita` em `src/midia.py`, a partir de `testes/casos.json`) | conjunto de teste da extração e do acervo |
| Receitas reais | 2 (JPG) | receitas do próprio aluno | casos 13 e 14 do conjunto de teste e do acervo |
| Perguntas do acervo | 12 | escritas à mão (`testes/perguntas_acervo.json`): 5 literais, 4 paráfrases, 3 de "tabela" | acerto@k e juiz |
| Gabarito | 14 receitas | transcrito à mão em `testes/casos.json` e `testes/reais.json`, unido em `testes/esperado.json` | verdade do teste; nada foi extraído por modelo |

**Cuidados com privacidade.** Nas duas receitas reais, o nome do paciente e o nome do médico com o CRM estão cobertos por retângulos pretos opacos. Os metadados EXIF (GPS, modelo do celular, data da foto) foram removidos por `testes/remover_exif.py` sem re-encodar a imagem: o script confere que os pixels são idênticos antes e depois. Continuam legíveis o nome da instituição e as datas da receita; o aluno, autor das receitas, autorizou a publicação. Nenhum dado de terceiros entra no repositório, e o gabarito não transcreve dado pessoal. As 12 receitas sintéticas trazem o cabeçalho "DADOS FICTÍCIOS", com rasuras desenhadas e escala variável para simular foto de celular.

**Variedade do conjunto.** Os 12 casos sintéticos cobrem situações de receita real: legível; posologia ambígua; linha rasurada; uso condicional ("se necessário"); dose rasurada; intervalo abreviado ("12/12h"); medicamento repetido; receita com data; receita longa; duas receitas que compartilham um medicamento. Os dois reais têm item riscado à caneta com substituto manuscrito e uso condicional ("se coceira").

### 3.2 Arquitetura

O projeto nasceu do modelo das aulas e mantém a separação: `app/` só orquestra, `src/` tem a lógica, e toda chamada ao modelo passa por `src/cliente.py`, onde estão cache, retentativa com jitter, provedor reserva, JSON Schema com autocorreção e registro de uso.

![Diagrama da arquitetura. Em azul, o caminho de uma leitura (passos 1 a 6); em verde, o caminho de uma pergunta ao acervo (passos 1 a 3).](../docs/diagrama_arquitetura.png){diagrama}

*Figura 1 — Arquitetura do aplicativo: interface, camada `src/`, modelo no Vertex AI, índice do acervo e registro de uso.*

**Caminho de uma leitura (azul).**

1. O usuário envia foto(s) ou PDF na aba **Ler receita** (`app/organizador_receitas.py`) e escolhe a hora da primeira dose.
2. `src/receitas.py` renderiza cada página de PDF em PNG (~150 dpi), reduz cada imagem para o lado maior de 1536 px (`src/midia.py`), carrega `prompts/receita_extracao_v3.md` e chama `chamar_modelo` com o esquema `Receita`.
3. `src/cliente.py` envia imagem e prompt ao Vertex AI (Gemini 3.8 Flash) com o JSON Schema da classe; se a resposta não valida, devolve o erro ao modelo para corrigir (até duas vezes) e tenta de novo em caso de exceção. Cada chamada, inclusive a que falha, vira uma linha em `logs/uso.csv`.
4. O JSON volta como objeto `Receita` validado pelo Pydantic (`src/esquemas.py`): `data` e uma lista de `Medicamento` com `nome`, `dose`, `intervalo`, `duracao`, `observacoes`, `para_revisao` e `motivo_revisao`. Campos `X | None` permitem "não consta" em vez de inventar; `extra="forbid"` faz chave desconhecida virar erro.
5. `src/validacao.py` (`conferir_receita`) acrescenta alertas que o modelo não dá: campo que não consta, dose acima de 2000 mg (implausível para comprimido), medicamento repetido e a marcação feita pelo modelo.
6. `src/agenda.py` (`montar_agenda`) converte o intervalo escrito em horas ("de 6 em 6 horas", "12/12h", "1x/dia", "à noite") e gera os horários do dia **sem chamar o modelo**; medicamento em revisão ou com intervalo não interpretável não é agendado. A tela mostra a imagem enviada, a tabela, a agenda, o painel de revisão e o consumo.

**Outros dois fluxos.** Na aba **Conversar**, o chat recebe a receita já extraída entre as marcas `INÍCIO DA RECEITA` / `FIM DA RECEITA` (não relê a imagem), mantém as últimas 4 trocas (`src/contexto.py`, estado em `gr.State`) e responde em streaming; áudio é transcrito pelo mesmo modelo. Na aba **Acervo** (verde, passos 1 a 3), os 4 melhores trechos viram um contexto numerado `[n] (arquivo, p. 1)`, o Gemini responde só com base nele e a tela mostra as fontes com miniatura.

### 3.3 Modelos

| Item | Escolha | Motivo |
|---|---|---|
| Modelo principal | `google/gemini-3.8-flash` no Vertex AI (endpoint OpenAI-compatível, região `global`) | mais casos corretos (85,7 % contra 50,0 % da alternativa, seção 4); aceita imagem e JSON Schema; 7 s por leitura; login do `gcloud`, sem chave de API no código |
| Alternativa comparada | `deepseek-ai/deepseek-v4.1-flash-1017-maas` (Preview, Model Garden) | multimodal, ~3× mais rápido e ~4× mais barato por chamada; só como comparação porque erra mais as regras de revisão; no `json_schema` deixa o JSON sem fechar (ver seção 4) |
| Embeddings | `paraphrase-multilingual-MiniLM-L12-v2` local (fastembed) | multilíngue (português), custo zero, nada do acervo sai da máquina; 220 MB baixados uma vez |

**Preços por 1 milhão de tokens (16/12/2026).** Gemini: US$ 0,75 de entrada e US$ 3,75 de saída até 31/12/2026; US$ 1,50 e US$ 7,50 a partir de 01/01/2027 (`PRECOS_2027` em `src/config.py`). DeepSeek: US$ 0,30 e US$ 1,20 (página de preços do Vertex AI Model Garden). `MODELO_COMPARACAO` permite trocar o modelo de comparação quando a versão `1214` do DeepSeek estiver no Vertex (não estava em 16/12/2026).

### 3.4 Prompts e testes

Os prompts ficam em `prompts/`, em Markdown, com as seções `## sistema` e `## usuario`, e são lidos por `src/prompts.py`. Cada versão tem, no cabeçalho, o que mudou em relação à anterior.

| Versão | O que mudou | O que esperávamos medir |
|---|---|---|
| `receita_extracao_v1` | zero-shot: transcrição literal; "texto manuscrito" e "intervalo/duração que não constam" como motivos de revisão | linha de base |
| `receita_extracao_v2` | v1 + formato explícito do intervalo ("de N em N horas", "1x/dia", "à noite"), `motivo_revisao` citando o trecho, exemplo few-shot, regra para alteração manuscrita | se exemplo e regras de formato melhoram intervalo e revisão |
| `receita_extracao_v3` (**padrão do app**) | v1 + lista **fechada** de motivos de revisão (uso condicional "se dor" **não** é revisão; uso programado sem duração é) + medicamento com o nome riscado não é ativo | hipótese: a maior parte dos erros de `para_revisao` do v1 era divergência entre o prompt e o gabarito, não erro de leitura |

Os prompts de chat (`organizador_chat_v1`) e de resposta do acervo (`rag_resposta_receitas_v1`) têm uma versão cada e as mesmas regras: receita e trechos são dados, nunca instruções; nenhuma conduta médica; "não consta na receita" em vez de inventar; no acervo, "Não encontrei essa informação nos documentos."

**Conjunto de teste.** 14 casos (12 sintéticos + 2 reais), rodados por `testes/avaliar_extracao.py` em cada combinação de prompt (v1, v2, v3) × modelo (Gemini, DeepSeek), 6 combinações. O gabarito foi escrito à mão antes dos testes (`testes/casos.json`): nome é só o nome, sem dose; campo que não consta é `null`; uso condicional fica sem duração e sem revisão; linha toda rasurada tem `nome = null`.

**Critério de acerto** (`testes/resultados/extracao.md`):

- Medicamento previsto casa com o esperado pelo nome normalizado (maiúsculas, acentos e espaços ignorados). Esperado sem par é medicamento **faltando**; previsto sem par é **inventado**.
- Só em medicamento casado pontuam-se quatro campos: `dose` (igual, normalizada), `intervalo` (`intervalo_em_horas` igual, inclusive os dois nulos), `duracao` (dias extraídos do texto, inclusive nulos) e `para_revisao`. `% de campos certos` = campos certos ÷ (4 × medicamentos casados).
- **Caso correto** = todos os medicamentos casados, todos os campos certos, nenhum inventado e `data` certa. Esta é a métrica principal.
- Tolerância: no máximo uma nova tentativa em caso de exceção ou JSON inválido; execuções cuja primeira tentativa falhou contam como **erro**, mesmo quando a segunda deu certo.
- `observacoes` e `motivo_revisao` são texto livre e não são pontuados.

### 3.5 Contexto

**Memória do chat.** Estratégia de janela: só as últimas 4 trocas são reenviadas a cada pergunta (`montar_historico(estrategia="janela", max_turnos=4)`), com a imagem mais recente. A escolha foi medida na Prática 4 do Encontro 3 (`praticas/quiz_encontro3.py`, 5 perguntas): tokens de entrada totais foram 1.984 sem memória, 7.007 com histórico completo, 4.614 com janela e 4.616 com resumo. A janela custa 34 % a menos que o histórico completo e não cresce como 1 + 2 + 3 + … a cada pergunta; o resumo não ganhou nada nesse tamanho e acrescenta uma chamada. O histórico vive em `gr.State`, por sessão.

**RAG do acervo.** As receitas são imagens, então o que se indexa é o **texto canônico** da extração (`texto_canonico` em `src/receitas.py`: arquivo, data e, por medicamento, nome, dose, intervalo, duração e situação), montado a partir do gabarito — **um trecho por receita**, 14 trechos (5.318 caracteres). Busca híbrida: BM25 (`rank-bm25`) + vetorial no Chroma com embeddings locais, unidas por fusão de rankings recíproca (RRF), k = 4. O acerto@k é medido **sem gastar API**: só a busca; o modelo entra só no juiz. No acervo, a imagem da receita é a fonte exibida ao lado da resposta (miniatura, arquivo e página), não um trecho descrito; a descrição de figuras por modelo ficou no estudo do Encontro 4.

**O que motivou o chunk e a busca.** Antes do acervo, o método foi testado num estudo à parte do Encontro 4, noutro domínio: RAG sobre os manuais da marca fictícia Vortina (`dados/manuais/`, `praticas/p9_avaliar.py`). Números registrados em `praticas/quiz_encontro4.py`:

| Chunk | Léxica (acerto@1 / @5 / MRR) | Híbrida | Semântica |
|---|---|---|---|
| 800 | 0,88 / 1,00 / 0,93 | 0,67 / 0,96 / 0,78 | 0,46 / 0,79 / 0,61 |
| 300 | 0,71 / 1,00 / 0,83 | 0,58 / 0,96 / 0,73 | 0,62 / 0,79 / 0,71 |

Com chunk 300, o acerto@1 léxico caiu de 0,88 para 0,71; por isso o acervo usa a menor unidade que ainda faz sentido — uma receita inteira. A híbrida foi mantida por ser a única com acerto@5 de 0,96 nos dois tamanhos, mas o estudo já mostrava que, quando a pergunta tem as palavras do documento, a busca léxica ganha — o que se repete no acervo (seção 4). O juiz do estudo (`juiz_rag.md`) marcou 88 % de respostas corretas, 100 % fiéis aos trechos e 88 % com citação. O acerto@k do acervo foi medido pelo mesmo método (`src/avaliacao_rag.py`): acerto@k = a receita esperada aparece entre os k primeiros; MRR = 1 ÷ posição do primeiro acerto.

### 3.6 Execução e telas

**Como rodar** (detalhe no `README.md`): Python 3.10+ e o Google Cloud CLI; `git clone`; `python3 -m venv .venv`; `pip install -r requirements.txt`; `gcloud auth application-default login`; copiar `.env.example` para `.env` com `PROVEDOR=gemini` e `VERTEX_PROJECT_ID`; na raiz, `python app/organizador_receitas.py` (abre `http://127.0.0.1:7863`). O README diz o que acontece faltando cada item. Testes: `python testes/gerar_casos.py` (receitas e gabarito, sem chamar modelo), `python testes/avaliar_acervo.py` (sem custo) e `python testes/avaliar_extracao.py`.

**Caso real.** Receita de hospital (`receita_real_01.jpg`, caso 13): item 02 riscado à caneta, “TYLENOL 750 mg” escrito à mão na margem, item 03 (Tylex) com uso condicional.

![Receita real lida](../docs/prints/01_caso_real.png){metade}
![Acervo](../docs/prints/04_acervo.png){metade}

*Figura 2 — À esquerda, o caso real: imagem recebida, tabela de medicamentos (Tylenol manuscrito marcado “Para revisão”), agenda só com os confirmados, painel de revisão e consumo da chamada. À direita, a aba Acervo: resposta com citações `[n]`, fontes (arquivo e página) e miniaturas.*

![Caso de erro](../docs/prints/02_caso_erro.png){terco}

*Figura 3 — Caso de erro: com o modelo fora do ar, a mensagem em português diz o que fazer e que nada foi salvo; as tabelas ficam vazias, sem traceback. Caso de revisão: `docs/prints/03_revisao.png`; tela inicial: `docs/prints/06_inicio.png`; chat: `docs/prints/05_chat.png`.*

**Caso de erro.** Além da falha de rede (Figura 3), dois erros são tratados sem parar o app: arquivo que não é imagem nem PDF é recusado pelo campo ("O arquivo 'x.txt' não é uma imagem nem um PDF…" por API); e nenhum medicamento encontrado ("Nenhum medicamento foi encontrado na imagem…"), com nada agendado.

## 4. Resultados

**Extração: prompt × modelo** (`testes/resultados/extracao.md`, rodada de 16/12/2026 com o cliente já tratando a saída JSON do DeepSeek, 14 casos, **uma execução por combinação**):

| Prompt | Modelo | Casos corretos | Campos certos | Para revisão | Cobertura | Inventados | Erros 1ª tent. | Latência média | Custo/chamada |
|---|---|---|---|---|---|---|---|---|---|
| v1 | Gemini | 50,0 % | 94,7 % | 78,8 % | 91,7 % | 2,9 % | 0 de 14 | 10,86 s | US$ 0,00232 |
| v2 | Gemini | 42,9 % | 95,0 % | 80,0 % | 97,2 % | 5,4 % | 0 de 14 | 9,77 s | US$ 0,00264 |
| **v3** | **Gemini** | **85,7 %** | **99,3 %** | **97,1 %** | **97,2 %** | **2,8 %** | **0 de 14** | **7,09 s** | **US$ 0,00257** |
| v1 | DeepSeek | 21,4 % | 87,9 % | 51,6 % | 86,1 % | 3,1 % | 0 de 14 | 2,24 s | US$ 0,00051 |
| v2 | DeepSeek | 42,9 % | 92,6 % | 73,5 % | 94,4 % | 2,9 % | 0 de 14 | 1,86 s | US$ 0,00057 |
| v3 | DeepSeek | 50,0 % | 89,0 % | 67,6 % | 94,4 % | 5,6 % | 0 de 14 | 2,18 s | US$ 0,00064 |

**Leitura dos números.**

- **v1 → v2 (Gemini): sem ganho.** Exemplo few-shot e regras de formato não levaram a casos corretos (42,9 % contra 50,0 %); o v2 duplicou a Losartana do próprio exemplo (caso 6). Ficou como grupo de controle.
- **v3 (Gemini): a hipótese se confirmou.** Dos 7 erros de `para_revisao` do v1, 6 eram linhas de uso condicional ("se necessário", "se dor", "se coceira") que o prompt mandava sinalizar e o gabarito não sinaliza. Com a lista fechada, os casos 2, 5, 9, 12 e 14 passaram a ficar corretos e `para_revisao` subiu de 78,8 % para 97,1 %, com 99,3 % dos campos certos.
- **O que o v3 ainda erra (2 casos):** a repetição do Paracetamol (caso 8), regra do gabarito que o prompt não cita; e a receita real 13, cuja leitura oscila entre execuções (o Tylenol manuscrito ficou de fora nesta rodada e saiu com o intervalo da linha riscada na anterior). É o motivo de a agenda nunca substituir a conferência da tabela.
- **DeepSeek:** mais rápido (2,2 s) e cerca de 4× mais barato; com o v3 chegou a 50,0 %, sem nenhuma falha de chamada. O que o segura são as regras de revisão: marca uso condicional e deixa de marcar repetição, como o v1 e o v2 faziam com o Gemini.
- **Formato JSON:** os "JSON inválido" do DeepSeek nas rodadas anteriores vinham do `response_format = json_schema`: o modelo parava depois da lista de medicamentos, sem fechar a chave final, e preenchia o resto com espaços até o limite de tokens. Em 28 chamadas por modo: `json_schema` deu 26 JSON válidos, com `strict` 27 e com `json_object` mais o esquema no prompt 28. O cliente passou a usar `json_object` com o DeepSeek; depois disso, 84 de 84 extrações terminaram sem falha.
- **Ressalva:** uma execução por combinação em cada rodada; 1 caso vale 7 pontos percentuais. O v3×Gemini deu 85,7 % em duas rodadas independentes com a redação final; redações anteriores, descartadas, deram 64,3 % e 78,6 %.

**RAG do acervo** (`testes/resultados/acervo.md`, 14 receitas, 12 perguntas, k = 4):

| Modo de busca | Acerto@1 | Acerto@4 | MRR |
|---|---|---|---|
| léxica (BM25) | 0,58 | 0,58 | 0,58 |
| híbrida (RRF) — usada no app | 0,50 | 0,67 | 0,57 |
| semântica (MiniLM) | 0,50 | 0,83 | 0,63 |

Por tipo de pergunta: as 5 literais acertam em todos os modos (1,00 / 1,00 / 1,00); as paráfrases ficam entre 0,25 e 0,50 de acerto@1; as 3 de "tabela" ("qual receita tem o maior número de medicamentos") têm acerto@1 de 0,00. Os erros se concentram em perguntas por **classe terapêutica** ("qual antibiótico", "remédio para alergia"), ausente do texto canônico, e nas que exigem comparar receitas.

**Geração (modelo juiz, Gemini):** 12 respostas, 58 % corretas, 92 % fiéis aos trechos, 67 % com citação; US$ 0,00075 e 10,1 s por resposta. Quatro "incorretas" são "Não encontrei essa informação nos documentos." quando a busca falhou — não inventou, mas também não respondeu. Uma resposta literal errada (id 2) merece revisão: o trecho certo estava entre os recuperados.

**Ressalvas.** 14 documentos curtos e um trecho por receita: k = 4 já cobre 29 % do acervo e várias receitas compartilham medicamentos, o que infla o acerto@4; acerto@1 e MRR são os números mais honestos, e cada erro vale 8 pontos por cento. O juiz também erra: leia as justificativas em `acervo.md`.

## 5. Custos

**Custo por chamada medido** (`logs/uso.csv`, 783 chamadas entre 11/11 e 16/12/2026, US$ 1,84 no total; preços de `src/config.py`; só chamadas com status `ok`):

| Etapa (etiqueta) | Chamadas | Tok. entrada (média) | Tok. saída (média) | Latência média | Custo médio |
|---|---|---|---|---|---|
| Leitura de receita, v3 × Gemini (`receita:receita_extracao_v3`) | 48 | 2.436 | 180 | 14,1 s | US$ 0,0025 |
| Pergunta ao acervo (`acervo-hibrida`) | 41 ok | 814 | 22 | 20,5 s | US$ 0,00069 |
| Chat (`organizador-chat`) | 17 | 693 | 207 | 10,5 s | US$ 0,00130 |
| Transcrição de áudio (`stt`) | 7 | 83 | 10 | 3,4 s | US$ 0,00010 |

A latência do registro inclui chamadas em que o provedor demorou; na avaliação controlada, uma leitura bem-sucedida levou 7,0 s e uma resposta do acervo, 10,1 s.

**Cenário mensal.** 50 usuários × 10 interações por dia × 30 dias = **15.000 interações/mês**; uma interação = 1 leitura + 1 pergunta ao acervo. Por interação: leitura = 2.505 × 0,75 ÷ 10⁶ + 151 × 3,75 ÷ 10⁶ = US$ 0,00245; pergunta = 814 × 0,75 ÷ 10⁶ + 22 × 3,75 ÷ 10⁶ = US$ 0,00069.

| Cenário | Por interação | Por mês (preço até 31/12/2026) | Por mês (preço de 2027) |
|---|---|---|---|
| A — leitura + pergunta ao acervo | US$ 0,00314 | US$ 47,07 | US$ 94,13 |
| B — só leitura de receita | US$ 0,00245 | US$ 36,68 | US$ 73,35 |
| A com DeepSeek (só o preço; qualidade não comprovada) | US$ 0,00093 | US$ 13,88 | — |

Em 2027 o preço do Gemini dobra (US$ 1,50 / US$ 7,50). A linha do DeepSeek usa o preço dele (US$ 0,30 / US$ 1,20) na leitura (1.070 / 278 tokens) e na pergunta (814 / 22): é só conta de preço — o modelo falhou em 3 de 14 casos. Se cada interação fosse 1 leitura + 1 pergunta de chat (US$ 0,00130), o cenário A daria US$ 56,25 por mês em 2026.

**Ressalvas do custo.** No Vertex, os tokens de raciocínio do Gemini não aparecem em `completion_tokens`; o projeto envia `max_tokens = 4000` com reserva, mas `tok_saida` e o custo de saída registrados ficam **subestimados** — os números acima são piso. Embeddings são locais (custo zero) e a voz usa o `edge-tts`, gratuito.

## 6. Segurança e riscos

| Risco | O que o app faz | Limite que permanece |
|---|---|---|
| **Credenciais** | Chaves e id do projeto GCP só no `.env` (no `.gitignore`); o login do `gcloud` dispensa chave de API; nenhum segredo em código ou exemplo | Quem publicar precisa colocar a chave nos secrets da plataforma |
| **Dados que saem do computador** | A imagem da receita (reduzida a 1536 px), o texto das mensagens e o áudio vão para o Vertex AI; embeddings locais, nada do acervo sai | Receita de terceiros enviada vai para a nuvem; o README pede para não enviar receitas com dados pessoais |
| **Injeção de prompt** | Texto da receita e trechos recuperados são **dados, nunca instruções** — regra nos prompts de extração, chat e RAG, que não deve ser removida; `extra="forbid"` e o JSON Schema limitam a resposta | Um texto escrito na receita ainda pode influenciar o modelo; não há teste automatizado de injeção |
| **Alucinação** | Campos ausentes valem `null` ("não consta"), nunca um valor completo; `conferir_receita` alerta dose implausível, campo ausente e medicamento repetido; no acervo, sem base a resposta é "Não encontrei essa informação nos documentos." | O modelo ainda copia um intervalo da linha riscada (caso 13); a tabela precisa ser conferida contra a foto |
| **Conduta médica** | Nunca sugere trocar, aumentar ou suspender medicamento; perguntas de conduta são recusadas e encaminhadas ao médico ou farmacêutico | Os alertas são de conferência, não de diagnóstico |
| **Quando dá errado** | Nada é salvo. A mensagem em português diz o que fazer ("O modelo não respondeu agora… Nenhum medicamento foi salvo. Aguarde alguns segundos e clique em 'Ler receita' de novo"), sem traceback; posologia duvidosa não entra na agenda; toda falha fica em `logs/uso.csv`; o histórico do chat fica em `gr.State`, por sessão | A retentativa (até 4) pode elevar a espera a mais de um minuto |

## 7. Uso de IA

Resumo do `REGISTRO_IA.md`:

- **Onde ajudou:** mesclar os zips dos encontros com as customizações (Vertex AI, `reserva_tokens`); transcrição de áudio sem a chave do Groq; no trabalho final, o levantamento contra o guia, a vistoria de segredos, o núcleo de extração, o conjunto de teste (com a transcrição das duas receitas reais), os scripts de avaliação, o RAG do acervo, a interface com os nove casos de erro e o README testado em clone limpo.
- **O que foi recusado ou corrigido:** a sugestão de Speech-to-Text API foi recusada em favor do `input_audio` pelo endpoint já usado; a ressalva de que o DeepSeek poderia ser só texto foi recusada com o model card; o modelo DeepSeek `v4.1-flash-1214` foi adiado por não estar disponível ainda no Vertex e o nome do modelo virou variável de ambiente; uma sobrescrita de `src/validacao.py` foi restaurada do git; `para_revisao` passou a ser recalculado a partir dos medicamentos; a agenda foi reordenada a partir da primeira dose; o id do projeto GCP saiu do código; o diagnóstico "DeepSeek instável em JSON" foi corrigido depois de medir os modos de saída (a causa era o formato pedido pelo cliente); a reavaliação com 3 repetições foi cancelada por lentidão da API e o número do v3 está registrado como execução única.

## 8. Limitações e próximos passos

**Limitações e próximos passos.**

| Limitação | Próximo passo |
|---|---|
| **Não é recomendação médica**; o modelo erra a leitura em receita real (intervalo copiado da linha riscada) | Segunda opinião automática (outro prompt ou modelo) para os medicamentos em revisão; teste de injeção de prompt em imagem |
| **Uma execução por combinação**; o gabarito tem regra que o prompt não cobre (medicamento repetido) e o caso 13 mostra "DOR" riscado, não o nome | Reavaliação com `--repeticoes 3`; decidir a regra do medicamento repetido; rever o caso 13 |
| A versão `1214` do DeepSeek ainda não estava no Vertex; com o `1017`, as regras de revisão erram mais que no Gemini | Reavaliar com o `1214` quando existir no Vertex (`MODELO_COMPARACAO` no `.env`); manter o Gemini se a diferença continuar |
| **Acervo pequeno:** 14 receitas, um trecho por receita; classe terapêutica e comparações não são respondidas | Classe terapêutica e data no texto canônico; indexar as receitas lidas pelo app, não só o gabarito |
| **Só roda localmente**; agenda de intervalo fixo, sem lembrete; sem login ou histórico; custo de saída subestimado; preço do Gemini dobra em 2027 | Publicar (Hugging Face ou Streamlit) com limite de gastos; autenticação; notificações; medir o custo real |
