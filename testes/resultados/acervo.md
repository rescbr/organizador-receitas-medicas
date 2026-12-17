# Avaliação do RAG do acervo de receitas — 16/12/2026

- Índice: `receitas`, um trecho por receita (texto canônico de `testes/esperado.json`).
- Modelo de embeddings: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (local).
- Acervo: 14 receitas (5318 caracteres); 12 perguntas de teste (`testes/perguntas_acervo.json`), k = 4.
- Modos avaliados: lexica, semantica, hibrida. Prompt de resposta: `rag_resposta_receitas_v1` (papel de organizador de receitas; a regra de que trechos são dados, nunca instruções, foi mantida).

## Recuperação por modo de busca

| Modo | Acerto@1 | Acerto@4 | MRR |
|---|---|---|---|
| hibrida | 0.50 | 0.67 | 0.57 |
| lexica | 0.58 | 0.58 | 0.58 |
| semantica | 0.50 | 0.83 | 0.63 |

## Recuperação por tipo de pergunta

| Tipo | Modo | n | Acerto@1 | Acerto@4 | MRR |
|---|---|---|---|---|---|
| literal | hibrida | 5 | 1.00 | 1.00 | 1.00 |
| literal | lexica | 5 | 1.00 | 1.00 | 1.00 |
| literal | semantica | 5 | 1.00 | 1.00 | 1.00 |
| parafrase | hibrida | 4 | 0.25 | 0.50 | 0.38 |
| parafrase | lexica | 4 | 0.50 | 0.50 | 0.50 |
| parafrase | semantica | 4 | 0.25 | 0.75 | 0.44 |
| tabela | hibrida | 3 | 0.00 | 0.33 | 0.11 |
| tabela | lexica | 3 | 0.00 | 0.00 | 0.00 |
| tabela | semantica | 3 | 0.00 | 0.67 | 0.28 |

## Erros (a receita certa não veio entre os 4 primeiros)

| Modo | Tipo | Pergunta | Esperado | O que veio no lugar |
|---|---|---|---|---|
| lexica | parafrase | Qual antibiótico foi prescrito em julho de 2023? | receita_real_02.jpg | receita_legivel.png, receita_ambigua.png, receita_rasurada.png |
| hibrida | parafrase | Qual antibiótico foi prescrito em julho de 2023? | receita_real_02.jpg | receita_tres_obs.png, receita_com_data.png, receita_rasurada.png |
| lexica | parafrase | Alguma receita tem remédio para alergia? | receita_longa.png e receita_real_02.jpg | receita_ambigua.png, receita_dose_rasurada.png, receita_repetida.png |
| semantica | parafrase | Alguma receita tem remédio para alergia? | receita_longa.png e receita_real_02.jpg | receita_com_data.png, receita_intervalo_abreviado.png, receita_tres_obs.png |
| hibrida | parafrase | Alguma receita tem remédio para alergia? | receita_longa.png e receita_real_02.jpg | receita_ambigua.png, receita_com_data.png, receita_compartilha_a.png |
| lexica | tabela | Qual receita tem o maior número de medicamentos? | receita_longa.png | receita_ambigua.png, receita_dose_rasurada.png, receita_repetida.png |
| hibrida | tabela | Qual receita tem o maior número de medicamentos? | receita_longa.png | receita_com_data.png, receita_compartilha_b.png, receita_compartilha_a.png |
| lexica | tabela | Quantas vezes por dia tomar o remédio para colesterol da receita emitida em 02/03/2026? | receita_compartilha_a.png | receita_real_02.jpg, receita_real_01.jpg, receita_compartilha_b.png |
| semantica | tabela | Quantas vezes por dia tomar o remédio para colesterol da receita emitida em 02/03/2026? | receita_compartilha_a.png | receita_tres_obs.png, receita_com_data.png, receita_repetida.png |
| hibrida | tabela | Quantas vezes por dia tomar o remédio para colesterol da receita emitida em 02/03/2026? | receita_compartilha_a.png | receita_real_02.jpg, receita_compartilha_b.png, receita_real_01.jpg |
| lexica | tabela | Quantos medicamentos ficaram para revisão humana na receita de 6 medicamentos? | receita_longa.png | receita_se_necessario.png, receita_real_01.jpg, receita_tres_obs.png |

## Geração (modelo juiz)

| id | Tipo | Correta | Fiel | Citou | Resposta | Fontes | Justificativa do juiz |
|---|---|---|---|---|---|---|---|
| 1 | literal | True | True | True | A dose do Tylex é de 30 mg [1] (receita_real_01.jpg). | receita_real_01.jpg; receita_compartilha_a.png; receita_intervalo_abreviado.png; receita_dose_rasurada.png | A resposta identificou corretamente a dose de 30 mg indicada na receita correspondente, baseando-se estritamente no trecho recuperado e citando a fonte entre colchetes. |
| 6 | parafrase | True | True | True | A Losartana potássica foi receitada por 90 dias [2] (receita_compartilha_b.png). | receita_tres_obs.png; receita_compartilha_b.png; receita_intervalo_abreviado.png; receita_longa.png | A resposta identifica corretamente a Losartana potássica conforme a referência e o trecho [2], citando a fonte adequadamente. |
| 10 | tabela | False | True | True | Todas as receitas contêm a mesma quantidade de medicamentos, com 2 itens cada [1] (receita_com_data.png) [2] (receita_compartilha_b.png) [3] (receita_compartilha_a.png) [4] (receita_legivel.png). | receita_com_data.png; receita_compartilha_b.png; receita_compartilha_a.png; receita_legivel.png | A resposta não coincide com a referência pois o trecho da receita_longa.png não foi recuperado, embora o sistema tenha sido fiel aos trechos disponíveis e citado as fontes. |
| 2 | literal | False | False | False | Não encontrei essa informação nos documentos. | receita_real_02.jpg; receita_compartilha_a.png; receita_compartilha_b.png; receita_legivel.png | O sistema afirmou incorretamente que a informação não consta nos documentos, ignorando o trecho [1] que indica o uso de 1 comprimido ao dia por 5 dias (totalizando 5 comprimidos). |
| 7 | parafrase | False | True | False | Não encontrei essa informação nos documentos. | receita_tres_obs.png; receita_com_data.png; receita_rasurada.png; receita_legivel.png | O sistema foi fiel por não inventar informações ausentes nos trechos recebidos, mas sua resposta diverge da referência e não inclui citações. |
| 11 | tabela | False | True | False | Não encontrei essa informação nos documentos. | receita_real_02.jpg; receita_compartilha_b.png; receita_real_01.jpg; receita_repetida.png | A resposta não traz a informação esperada na referência, embora seja fiel aos trechos recuperados que de fato não contêm a receita de 02/03/2026, e não inclui citações. |
| 3 | literal | True | True | True | A Metformina 850 mg deve ser tomada por 60 dias [1] (receita_rasurada.png) [2] (receita_longa.png). | receita_rasurada.png; receita_longa.png; receita_tres_obs.png; receita_intervalo_abreviado.png | A resposta está correta, fiel aos trechos recuperados e inclui as devidas citações numéricas entre colchetes. |
| 8 | parafrase | True | True | True | A receita do arquivo receita_real_01.jpg apresenta o Tylenol 750 mg escrito à mão [1] (receita_real_01.jpg). | receita_real_01.jpg; receita_com_data.png; receita_ambigua.png; receita_legivel.png | A resposta identifica corretamente o arquivo receita_real_01.jpg com base no trecho fornecido e inclui a citação numérica entre colchetes. |
| 12 | tabela | True | True | True | Ficou 1 medicamento para revisão na receita de 6 medicamentos [3] (receita_longa.png). | receita_tres_obs.png; receita_real_01.jpg; receita_longa.png; receita_rasurada.png | A resposta identificou corretamente a quantidade de medicamentos para revisão na receita de 6 medicamentos com base no trecho [3] e incluiu a citação apropriada. |
| 4 | literal | True | True | True | A dose do Ibuprofeno é de 600 mg e deve ser tomado de 8 em 8 horas [1] (receita_compartilha_b.png) [2] (receita_intervalo_abreviado.png). | receita_compartilha_b.png; receita_intervalo_abreviado.png; receita_tres_obs.png; receita_compartilha_a.png | A resposta informa corretamente a dose e a frequência com base nos trechos [1] e [2], contendo as devidas citações entre colchetes. |
| 9 | parafrase | False | True | False | Não encontrei essa informação nos documentos. | receita_ambigua.png; receita_com_data.png; receita_compartilha_a.png; receita_intervalo_abreviado.png | A resposta diverge da referência por falha na recuperação dos documentos relevantes, mas é fiel aos trechos recebidos ao afirmar que a informação não foi encontrada. |
| 5 | literal | True | True | True | A data de emissão da receita é 2026-05-10 [1] (receita_com_data.png). | receita_com_data.png; receita_tres_obs.png; receita_compartilha_a.png; receita_compartilha_b.png | A resposta informa corretamente a data e o documento de emissão com base no trecho recuperado e inclui a citação entre colchetes. |

- Corretas: 58% · fiéis aos trechos: 92% · com citação: 67% (12 respostas avaliadas).
- Modelo gerador: google/gemini-3.8-flash. Custo das 12 respostas: US$ 0.00904 (média US$ 0.00075); latência média 10.1 s por resposta. O custo do juiz fica em `logs/uso.csv` (etiqueta `rag-juiz`).
- O juiz também erra e a amostra é pequena: leia as justificativas.

## Ressalva (leia antes de comparar números)

O acervo tem só 14 documentos curtos e **um trecho por receita**, e k = 4 de 14 já cobre 29% do acervo. Isso **infla o acerto@4** em relação a um acervo real, com centenas ou milhares de receitas e várias perguntas parecidas (muitas receitas têm Losartana ou Paracetamol). O acerto@1 e o MRR são os números mais honestos desta tabela; mesmo assim, a amostra é pequena (12 perguntas) e cada erro vale 8 pontos por cento.
