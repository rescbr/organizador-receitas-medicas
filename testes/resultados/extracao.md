# Avaliação da extração de receitas — prompt × modelo

Gerado em 16/12/2026 15:44 por `testes/avaliar_extracao.py` (casos [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14], 6 combinações, 84 tentativas).

## Modelos e endpoint

| Rótulo | Modelo (nome exato devolvido) | Provedor | Endpoint |
|---|---|---|---|
| v1 × padrao | `google/gemini-3.8-flash` | gemini | `https://aiplatform.googleapis.com/v1/projects/<projeto>/locations/global/endpoints/openapi` |
| v1 × comparacao | `deepseek-ai/deepseek-v4.1-flash-1017-maas` | gemini | `https://aiplatform.googleapis.com/v1/projects/<projeto>/locations/global/endpoints/openapi` |
| v2 × padrao | `google/gemini-3.8-flash` | gemini | `https://aiplatform.googleapis.com/v1/projects/<projeto>/locations/global/endpoints/openapi` |
| v2 × comparacao | `deepseek-ai/deepseek-v4.1-flash-1017-maas` | gemini | `https://aiplatform.googleapis.com/v1/projects/<projeto>/locations/global/endpoints/openapi` |
| v3 × padrao | `google/gemini-3.8-flash` | gemini | `https://aiplatform.googleapis.com/v1/projects/<projeto>/locations/global/endpoints/openapi` |
| v3 × comparacao | `deepseek-ai/deepseek-v4.1-flash-1017-maas` | gemini | `https://aiplatform.googleapis.com/v1/projects/<projeto>/locations/global/endpoints/openapi` |

## Critério de acerto
- **Casamento por nome:** medicamento previsto casa com o esperado pelo `nome` normalizado (maiúsculas/minúsculas,
  acentos e espaços ignorados). Esperado sem par = medicamento **faltando**; previsto sem par = medicamento **inventado**.
  Nomes repetidos na mesma receita: a ordem escolhida é a que acerta mais campos.
- **Campos (só em medicamento casado):** `dose` certa se, normalizada (espaços removidos, minúsculas, vírgula -> ponto),
  for igual à esperada; `intervalo` certo se `intervalo_em_horas(previsto) == intervalo_horas` esperado (inclusive os
  dois nulos); `duracao` certa se o número de dias extraído do texto previsto (regex; "até 10 dias" = 10, "por 1 mês" = 30,
  "N semanas" = 7 N) for igual a `duracao_dias` esperado (inclusive os dois nulos); `para_revisao` certo se for igual.
- **Métricas:** % de campos certos = campos certos / (4 x medicamentos casados), soma de todos os casos (média micro);
  % de cobertura = esperados encontrados / esperados; % de inventados = previstos sem par / previstos;
  % de casos corretos = casos com todos os medicamentos casados, todos os campos certos, nenhum inventado e `data` certa;
  % de erros = execuções cuja 1ª tentativa terminou em exceção ou JSON inválido (contadas mesmo quando a 2ª deu certo).
- **Tolerância:** no máximo 1 nova tentativa em caso de exceção/JSON inválido; as métricas usam a melhor tentativa
  (a 1ª que deu certo, ou nada quando ambas falharam: aí todos os medicamentos do caso contam como faltando).
- `observacoes` e `motivo_revisao` não são pontuados (texto livre); `para_revisao` da receita é derivado pelo
  `src/receitas.py` dos medicamentos e não é pontuado separadamente.

## Resultados por combinação

| Prompt | Modelo pedido | Casos corretos | Campos certos | Dose | Intervalo | Duração | Para revisão | Cobertura | Inventados | Erros 1ª tent. | Latência média | Latência p95 | Tok. entrada | Tok. saída | Custo/chamada |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 | padrao | 50,0 % | 94,7 % | 100,0 % | 100,0 % | 100,0 % | 78,8 % | 91,7 % | 2,9 % | 0 de 14 (0,0 %) | 10,86 s | 26,79 s | 2168 | 185 | US$ 0,00232 |
| v1 | comparacao | 21,4 % | 87,9 % | 100,0 % | 100,0 % | 100,0 % | 51,6 % | 86,1 % | 3,1 % | 0 de 14 (0,0 %) | 2,24 s | 4,58 s | 790 | 231 | US$ 0,00051 |
| v2 | padrao | 42,9 % | 95,0 % | 100,0 % | 100,0 % | 100,0 % | 80,0 % | 97,2 % | 5,4 % | 0 de 14 (0,0 %) | 9,77 s | 23,17 s | 2427 | 219 | US$ 0,00264 |
| v2 | comparacao | 42,9 % | 92,6 % | 97,1 % | 100,0 % | 100,0 % | 73,5 % | 94,4 % | 2,9 % | 0 de 14 (0,0 %) | 1,86 s | 3,05 s | 1028 | 217 | US$ 0,00057 |
| v3 | padrao | 85,7 % | 99,3 % | 100,0 % | 100,0 % | 100,0 % | 97,1 % | 97,2 % | 2,8 % | 0 de 14 (0,0 %) | 7,09 s | 13,49 s | 2481 | 189 | US$ 0,00257 |
| v3 | comparacao | 50,0 % | 89,0 % | 94,1 % | 97,1 % | 97,1 % | 67,6 % | 94,4 % | 5,6 % | 0 de 14 (0,0 %) | 2,18 s | 3,79 s | 1128 | 254 | US$ 0,00064 |

Latência, tokens e custo por chamada vêm de `info` (requisição final de cada execução, medida pelo `src/cliente.py`; não inclui o tempo de retentativas e correções). O custo total abaixo soma todas as requisições, inclusive as que falharam e as correções do cliente.

## Resultados por caso

| # | Caso | Origem | v1 × padrao | v1 × comparacao | v2 × padrao | v2 × comparacao | v3 × padrao | v3 × comparacao |
|---|---|---|---|---|---|---|---|---|
| 1 | legivel (receita_legivel.png) | sintetico | ✓ | ✗ revisão | ✓ | ✓ | ✓ | ✓ |
| 2 | ambigua (receita_ambigua.png) | sintetico | ✗ revisão | ✗ revisão | ✗ faltou Dipirona | ✗ revisão | ✓ | ✗ revisão |
| 3 | rasurada (receita_rasurada.png) | sintetico | ✓ | ✗ faltou <ilegível> | ✓ | ✗ faltou <ilegível> | ✓ | ✓ |
| 4 | tres_obs (receita_tres_obs.png) | sintetico | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ revisão |
| 5 | se_necessario (receita_se_necessario.png) | sintetico | ✗ revisão | ✗ revisão | ✗ revisão | ✗ revisão | ✓ | ✓ |
| 6 | dose_rasurada (receita_dose_rasurada.png) | sintetico | ✓ | ✓ | ✗ inventou Losartana potássica | ✓ | ✓ | ✗ dose |
| 7 | intervalo_abreviado (receita_intervalo_abreviado.png) | sintetico | ✓ | ✗ faltou Enalapril, faltou Atorvastatina, faltou Ibuprofeno | ✓ | ✓ | ✓ | ✓ |
| 8 | repetida (receita_repetida.png) | sintetico | ✗ revisão | ✗ revisão | ✗ revisão | ✗ revisão | ✗ revisão | ✗ revisão |
| 9 | com_data (receita_com_data.png) | sintetico | ✗ revisão | ✗ revisão | ✗ revisão | ✗ revisão | ✓ | ✓ |
| 10 | compartilha_a (receita_compartilha_a.png) | sintetico | ✓ | ✗ revisão | ✓ | ✓ | ✓ | ✓ |
| 11 | compartilha_b (receita_compartilha_b.png) | sintetico | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 12 | longa (receita_longa.png) | sintetico | ✗ faltou Cetirizina, faltou Sulfato ferroso, faltou Simvastatina | ✗ revisão | ✗ revisão | ✗ revisão | ✓ | ✗ revisão |
| 13 | real_hospital (receita_real_01.jpg) | real | ✗ revisão, inventou LISADOR DIP | ✗ revisão, faltou Tylenol, inventou LISADOR DIP, data | ✗ revisão, inventou LISADOR DIP | ✗ dose, revisão, faltou Tylenol, inventou LISADOR DIP, data | ✗ faltou Tylenol, inventou LISADOR DIP | ✗ dose, intervalo, duração, faltou Musculare, faltou Tylex, inventou LISADOR DIP, inventou TILEX |
| 14 | real_clinica (receita_real_02.jpg) | real | ✗ revisão | ✗ revisão | ✗ revisão | ✗ revisão | ✓ | ✗ revisão |

✓ = caso inteiramente correto; ✗ = veio o que errou (faltou/inventou = medicamento faltando/inventado; data = data da receita errada; dose, intervalo, duração, revisão = campo errado em medicamento casado). '(recuperado na 2ª tentativa)' = a 1ª falhou e a 2ª devolveu a previsão pontuada.

## Observações

- Cache: `src/cliente.py` guarda as respostas em `CACHE` (em memória) e `extrair_receita` não expõe o parâmetro `usar_cache`; por isso o avaliador esvazia `cliente.CACHE` antes de cada chamada e confere que `latencia_s > 0`. Todas as latências, tokens e custos por chamada são de chamadas reais.
- Hipótese testada (v3): a maior parte dos erros de `para_revisao` do v1 não é do modelo, é divergência entre o prompt ('sinalizar intervalo/duração que não constam') e o gabarito (uso condicional fica sem duração e sem revisão). Nos erros do v1×padrao e v2×padrao, 6 de 7 eram linhas 'se necessário' / 'se dor' / 'se coceira'.
- Formato de saída do DeepSeek (investigado em 16/12/2026): com `json_schema`, o DeepSeek V4.1 Flash às vezes parava depois do ']' dos medicamentos, sem fechar a chave final, e preenchia o resto com espaços até o limite de tokens (`finish_reason = length`). O cliente devolvia a resposta ao modelo e ele repetia o travamento: eram os 'JSON inválido' das rodadas anteriores. Medição sem correção, 28 chamadas por modo: `json_schema` 26 válidos, `json_schema` com `strict` 27 (e um objeto sem a lista de medicamentos), `json_object` com o esquema no prompt 28. O cliente passou a usar `json_object` com o DeepSeek, teto de 1500 tokens, repetir a pergunta quando o JSON não fecha e fechar as chaves que faltam. Depois disso, 84 de 84 extrações com o DeepSeek terminaram sem falha.
- Erros que são do modelo, não da regra: medicamento riscado listado como ativo ('Lisador DIP', caso 13, em v1 e v2 com os dois modelos e em v3 com o Gemini nesta rodada), linha deixada de fora (caso 12 no v1×padrao, caso 7 no v1×comparacao) e medicamento duplicado a partir do exemplo do prompt (caso 6, v2×padrao).
- Regras do gabarito que nenhum prompt do teste cobre: medicamento repetido na receita vai para revisão (caso 8). O v3 lista os motivos de revisão como fechados ('apenas'), então o caso 8 erra por construção; não foi acrescentada para manter o v3 com uma mudança testável.
- Decisão do critério: nome comparado sem acentos e espaços, mas literal. 'Tylex' -> 'Tyllex', 'Tylenol' -> 'Tylenol 750 mg' e 'Losartana 50 mg' contam como medicamento faltando + inventado (não houve fuzzy).
- Decisão do critério: o esperado sem nome (linha rasurada ilegível, caso 3) casa com um previsto marcado para revisão que sobrou; se o modelo não devolve a linha rasurada, o Omeprazol marcado pode ser casado com ela e perder dose, intervalo e duração.
- Uma execução por combinação: diferença de 1 caso (7 pontos percentuais) está dentro do ruído. Rodadas anteriores (16/12/2026) deram para v2×padrao 50,0% e 42,9%, para v2×comparacao 42,9% e, antes do tratamento do JSON, 7,1% e 42,9% para v1×comparacao e v2×comparacao.
- **v1/padrao:** marcou revisão em linha limpa (6); medicamento faltando (3); não marcou revisão onde devia (1); medicamento inventado (1)
- **v1/comparacao:** marcou revisão em linha limpa (15); medicamento faltando (5); medicamento inventado (1)
- **v2/padrao:** marcou revisão em linha limpa (6); medicamento inventado (2); medicamento faltando (1); não marcou revisão onde devia (1)
- **v2/comparacao:** marcou revisão em linha limpa (6); não marcou revisão onde devia (3); medicamento faltando (2); dose omitido (1); medicamento inventado (1)
- **v3/padrao:** não marcou revisão onde devia (1); medicamento faltando (1); medicamento inventado (1)
- **v3/comparacao:** marcou revisão em linha limpa (10); medicamento faltando (2); medicamento inventado (2); dose inventado (1); não marcou revisão onde devia (1); dose com valor trocado (1); intervalo inventado (1); duração inventado (1)
- **v1/padrao:** Hipótese confirmada: a maior parte dos erros de `para_revisao` são linhas de uso condicional marcadas para revisão (casos 2, 5, 9, 12 e 14: Dipirona/Cetirizina/Fexofenadina 'se necessário', 'se dor', 'se coceira'). O prompt v1 manda sinalizar 'intervalo/duração que não constam' e o gabarito não sinaliza uso condicional: é divergência de regra, não de leitura (o `motivo_revisao` vem vazio).
- **v1/padrao:** Erros que são do modelo ou de outra regra do gabarito: não sinaliza a repetição do Paracetamol (caso 8; regra que nenhum prompt cita), lista o 'Lisador DIP' como medicamento ativo (caso 13) e, nesta rodada, deixou Cetirizina, Sulfato ferroso e Simvastatina de fora na receita longa (caso 12).
- **v1/padrao:** Sobre o caso 13: na foto, o que está riscado à caneta é a palavra 'DOR' no fim da posologia do item 02, não o nome do medicamento; o gabarito lê isso como substituição pelo 'TYLENOL 750 mg' escrito à mão.
- **v1/comparacao:** Marca quase tudo para revisão citando o FORMATO da posologia ('1 cp 1x/dia', 'à noite', '8/8h'), o que o gabarito não sinaliza; `para_revisao` com 51,6%.
- **v1/comparacao:** No caso 7 devolveu só 1 dos 4 medicamentos (faltaram Enalapril, Atorvastatina e Ibuprofeno) e no caso 13 listou o 'Lisador DIP' como ativo e deixou o Tylenol manuscrito de fora.
- **v1/comparacao:** Nesta rodada nenhuma falha de JSON (nas rodadas anteriores, com `json_schema`, havia): ver a observação geral sobre o formato de saída do DeepSeek.
- **v2/padrao:** Mesmo perfil do v1: os erros de `para_revisao` são uso condicional (casos 2, 5, 9, 12 e 14); o formato 'de N em N horas' não muda o critério. Lista o 'Lisador DIP' como ativo (13).
- **v2/padrao:** Erros de leitura nesta rodada: deixou a Dipirona 'se necessário' de fora (caso 2) e, de novo, duplicou 'Losartana potássica' no caso 6 (o exemplo do prompt tem esse medicamento).
- **v2/comparacao:** Sem falha dura e sem falha de JSON nesta rodada (com o cliente já em `json_object`).
- **v2/comparacao:** Erros: marca uso condicional (casos 2, 9, 12, 14), não marca Amoxicilina sem duração (2) nem a repetição do Paracetamol (8) e, no caso 3, não devolve a linha toda rasurada como medicamento ilegível.
- **v2/comparacao:** Receita real 13: lista 'Lisador Dip' como ativo, deixa o Tylenol manuscrito de fora e erra a data.
- **v3/padrao:** A regra de revisão fechada resolveu o que era regra: os casos 2, 5, 9, 12 e 14 passaram a ficar corretos e `para_revisao` subiu para 97,1%. Cobertura 97,2%.
- **v3/padrao:** O que ainda erra: a repetição do Paracetamol (caso 8, regra do gabarito que o v3 não cita) e, no caso 13 desta rodada, deixou o Tylenol manuscrito de fora e listou o 'Lisador DIP' como ativo.
- **v3/padrao:** O v3 com Gemini deu 85,7% de casos corretos em duas rodadas independentes (com a redação final); as duas redações anteriores, descartadas, deram 64,3% e 78,6%.
- **v3/comparacao:** 50,0% de casos, sem nenhuma falha dura nem de JSON (antes do tratamento do cliente eram 3 casos sem previsão). Cobertura 94,4%.
- **v3/comparacao:** Os erros são de regra de revisão (casos 2, 4, 8, 12 e 14), dose no caso 6 e vários campos na receita real 13.
- **v3/comparacao:** Com a redação intermediária do v3 ('uso programado, com dias fixos, sem duração escrita') o DeepSeek marcou para revisão justamente as linhas COM duração; a frase foi reescrita e isso parou.


## Custo total

- 84 chamadas ao modelo (84 execuções, com as novas tentativas; 90 requisições ao provedor, com retentativas e correções do cliente); custo total: **US$ 0,14209**.
- Por combinação: v1/padrao US$ 0,03250; v1/comparacao US$ 0,01126; v2/padrao US$ 0,03698; v2/comparacao US$ 0,01217; v3/padrao US$ 0,03596; v3/comparacao US$ 0,01323.

## Recomendação

Ranking pela regra — 1) % de casos corretos; 2) execuções sem previsão (falha dura); 3) % de campos certos; 4) % de inventados; 5) custo por chamada:

1. **v3 × padrao** (`google/gemini-3.8-flash`): 85,7 % de casos, 0 falha(s) dura(s) em 14, 99,3 % dos campos, 2,8 % de inventados, 7,1 s de latência média, US$ 0,00257 por chamada, 0 erro(s) na 1ª tentativa.
2. **v1 × padrao** (`google/gemini-3.8-flash`): 50,0 % de casos, 0 falha(s) dura(s) em 14, 94,7 % dos campos, 2,9 % de inventados, 10,9 s de latência média, US$ 0,00232 por chamada, 0 erro(s) na 1ª tentativa.
3. **v3 × comparacao** (`deepseek-ai/deepseek-v4.1-flash-1017-maas`): 50,0 % de casos, 0 falha(s) dura(s) em 14, 89,0 % dos campos, 5,6 % de inventados, 2,2 s de latência média, US$ 0,00064 por chamada, 0 erro(s) na 1ª tentativa.
4. **v2 × padrao** (`google/gemini-3.8-flash`): 42,9 % de casos, 0 falha(s) dura(s) em 14, 95,0 % dos campos, 5,4 % de inventados, 9,8 s de latência média, US$ 0,00264 por chamada, 0 erro(s) na 1ª tentativa.
5. **v2 × comparacao** (`deepseek-ai/deepseek-v4.1-flash-1017-maas`): 42,9 % de casos, 0 falha(s) dura(s) em 14, 92,6 % dos campos, 2,9 % de inventados, 1,9 s de latência média, US$ 0,00057 por chamada, 0 erro(s) na 1ª tentativa.
6. **v1 × comparacao** (`deepseek-ai/deepseek-v4.1-flash-1017-maas`): 21,4 % de casos, 0 falha(s) dura(s) em 14, 87,9 % dos campos, 3,1 % de inventados, 2,2 s de latência média, US$ 0,00051 por chamada, 0 erro(s) na 1ª tentativa.

**Decisão: `google/gemini-3.8-flash` (padrão do provedor) com o prompt `v3` (`prompts/receita_extracao_v3.md`).**
(números da rodada de 16/12/2026 com o cliente tratando o JSON do DeepSeek; uma execução por combinação)

- Com o Gemini, o `v3` é a melhor combinação em casos corretos (85,7%, contra 50,0% de `v1` e 42,9% de `v2`) e em
  `para_revisao` (97,1%, contra 78,8% e 80,0%), com 99,3% dos campos certos. O ganho veio dos casos de uso
  condicional (2, 5, 9, 12 e 14): o v1/v2 sinalizavam por regra do prompt, não por erro de leitura. O mesmo 85,7%
  saiu em duas rodadas independentes com a redação final.
- Os dois casos que o `v3` ainda erra com o Gemini: a repetição do Paracetamol (caso 8, regra do gabarito que o v3
  não cita) e a leitura da receita real 13. `v1` e `v2` ficam como grupo de controle.
- O DeepSeek (`comparacao`) com o `v3` chega a 50,0% de casos, sem nenhuma falha dura, cerca de 3x mais rápido e
  4x mais barato por chamada. O que o segura são as regras de revisão: marca uso condicional e deixa de marcar
  repetição, como o v1/v2 faziam com o Gemini. Depois do tratamento do JSON no cliente, não é mais um problema de
  formato.
- Próximo passo sugerido: decidir no gabarito/prompt se medicamento repetido é motivo de revisão (caso 8), rever o
  caso 13 (na foto, a palavra riscada é 'DOR', não o nome do medicamento) e testar o DeepSeek `1214` quando existir
  no Vertex (`MODELO_COMPARACAO` no `.env`).
