"""Avaliação da extração de receitas (Trabalho Orientado): prompt {v1, v2, v3} × modelo {padrão, comparação}.

Onde cada função se encaixa:
- normalizar_nome / normalizar_dose / dias: põem previsto e esperado em uma forma comparável;
- casar: liga cada medicamento previsto a um esperado pelo nome (empates repetidos: a ordem que acerta mais campos);
- medir_caso / agregar: aplicam o critério de acerto e geram as métricas de um caso e de uma combinação;
- executar: chama extrair_receita (sempre por src/receitas.py -> src/cliente.py), sem cache e com 1 nova tentativa;
- relatorio: grava testes/resultados/extracao.md e imprime o resumo.

Uso (a partir da raiz):
    python testes/avaliar_extracao.py [--casos 1,5,13] [--prompts v1,v2,v3] [--modelos padrao,comparacao]
                                      [--repeticoes 1] [--reusar] [--sem-chamar]
--reusar aproveita as execuções cuja última tentativa deu certo, já gravadas em testes/resultados/previsoes/*.json,
e repete só as que falharam (para não gastar de novo depois de um erro de cota). Atenção: a execução repetida
substitui a que falhou no relatório; sem --reusar tudo é chamado de novo (relatório idempotente).
--sem-chamar só reescreve o relatório a partir das previsões já gravadas (inclusive as que falharam).
"""
import argparse
import itertools
import json
import re
import statistics
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from pydantic import ValidationError                       # noqa: E402

from src import cliente, uso                              # noqa: E402
from src.agenda import intervalo_em_horas                 # noqa: E402
from src.config import MODELO_COMPARACAO, PROVEDORES      # noqa: E402
from src.receitas import extrair_receita                  # noqa: E402

PASTA_EXEMPLOS = RAIZ / "dados" / "exemplos" / "receitas"
ARQUIVO_ESPERADO = RAIZ / "testes" / "esperado.json"
PASTA_RESULTADOS = RAIZ / "testes" / "resultados"
ARQUIVO_RELATORIO = PASTA_RESULTADOS / "extracao.md"
PASTA_PREVISOES = PASTA_RESULTADOS / "previsoes"

# --prompts aceita qualquer "v<N>" que tenha arquivo prompts/receita_extracao_v<N>.md
PROMPTS = {p.stem.removeprefix("receita_extracao_"): p.stem
           for p in sorted((RAIZ / "prompts").glob("receita_extracao_v*.md"))}
MODELOS = {"padrao": None, "comparacao": MODELO_COMPARACAO}
CAMPOS = ("dose", "intervalo", "duracao", "para_revisao")
NOVAS_TENTATIVAS = 1          # tolerância: no máximo 1 nova tentativa por execução
ROTULO = {"dose": "dose", "intervalo": "intervalo", "duracao": "duração", "para_revisao": "revisão"}

# Observações escritas à mão depois de ler as previsões (chave = "prompt/modelo pedido").
# Atenção: são da rodada de 16/12/2026 com o cliente já tratando o JSON do DeepSeek; ao rodar de novo, confira.
OBSERVACOES_MANUAIS: dict[str, list[str]] = {
    "v1/padrao": [
        "Hipótese confirmada: a maior parte dos erros de `para_revisao` são linhas de uso condicional marcadas para "
        "revisão (casos 2, 5, 9, 12 e 14: Dipirona/Cetirizina/Fexofenadina 'se necessário', 'se dor', 'se coceira'). O "
        "prompt v1 manda sinalizar 'intervalo/duração que não constam' e o gabarito não sinaliza uso condicional: é "
        "divergência de regra, não de leitura (o `motivo_revisao` vem vazio).",
        "Erros que são do modelo ou de outra regra do gabarito: não sinaliza a repetição do Paracetamol (caso 8; regra "
        "que nenhum prompt cita), lista o 'Lisador DIP' como medicamento ativo (caso 13) e, nesta rodada, deixou "
        "Cetirizina, Sulfato ferroso e Simvastatina de fora na receita longa (caso 12).",
        "Sobre o caso 13: na foto, o que está riscado à caneta é a palavra 'DOR' no fim da posologia do item 02, não o "
        "nome do medicamento; o gabarito lê isso como substituição pelo 'TYLENOL 750 mg' escrito à mão.",
    ],
    "v1/comparacao": [
        "Marca quase tudo para revisão citando o FORMATO da posologia ('1 cp 1x/dia', 'à noite', '8/8h'), o que o "
        "gabarito não sinaliza; `para_revisao` com 51,6%.",
        "No caso 7 devolveu só 1 dos 4 medicamentos (faltaram Enalapril, Atorvastatina e Ibuprofeno) e no caso 13 "
        "listou o 'Lisador DIP' como ativo e deixou o Tylenol manuscrito de fora.",
        "Nesta rodada nenhuma falha de JSON (nas rodadas anteriores, com `json_schema`, havia): ver a observação geral "
        "sobre o formato de saída do DeepSeek.",
    ],
    "v2/padrao": [
        "Mesmo perfil do v1: os erros de `para_revisao` são uso condicional (casos 2, 5, 9, 12 e 14); o formato "
        "'de N em N horas' não muda o critério. Lista o 'Lisador DIP' como ativo (13).",
        "Erros de leitura nesta rodada: deixou a Dipirona 'se necessário' de fora (caso 2) e, de novo, duplicou "
        "'Losartana potássica' no caso 6 (o exemplo do prompt tem esse medicamento).",
    ],
    "v2/comparacao": [
        "Sem falha dura e sem falha de JSON nesta rodada (com o cliente já em `json_object`).",
        "Erros: marca uso condicional (casos 2, 9, 12, 14), não marca Amoxicilina sem duração (2) nem a repetição do "
        "Paracetamol (8) e, no caso 3, não devolve a linha toda rasurada como medicamento ilegível.",
        "Receita real 13: lista 'Lisador Dip' como ativo, deixa o Tylenol manuscrito de fora e erra a data.",
    ],
    "v3/padrao": [
        "A regra de revisão fechada resolveu o que era regra: os casos 2, 5, 9, 12 e 14 passaram a ficar corretos e "
        "`para_revisao` subiu para 97,1%. Cobertura 97,2%.",
        "O que ainda erra: a repetição do Paracetamol (caso 8, regra do gabarito que o v3 não cita) e, no caso 13 "
        "desta rodada, deixou o Tylenol manuscrito de fora e listou o 'Lisador DIP' como ativo.",
        "O v3 com Gemini deu 85,7% de casos corretos em duas rodadas independentes (com a redação final); as duas "
        "redações anteriores, descartadas, deram 64,3% e 78,6%.",
    ],
    "v3/comparacao": [
        "50,0% de casos, sem nenhuma falha dura nem de JSON (antes do tratamento do cliente eram 3 casos sem previsão). "
        "Cobertura 94,4%.",
        "Os erros são de regra de revisão (casos 2, 4, 8, 12 e 14), dose no caso 6 e vários campos na receita real 13.",
        "Com a redação intermediária do v3 ('uso programado, com dias fixos, sem duração escrita') o DeepSeek marcou "
        "para revisão justamente as linhas COM duração; a frase foi reescrita e isso parou.",
    ],
}
# Observação geral sobre a execução (cache, formato de saída, provedor reserva etc.).
OBSERVACOES_GERAIS: list[str] = [
    "Cache: `src/cliente.py` guarda as respostas em `CACHE` (em memória) e `extrair_receita` não expõe o parâmetro "
    "`usar_cache`; por isso o avaliador esvazia `cliente.CACHE` antes de cada chamada e confere que `latencia_s > 0`. "
    "Todas as latências, tokens e custos por chamada são de chamadas reais.",
    "Hipótese testada (v3): a maior parte dos erros de `para_revisao` do v1 não é do modelo, é divergência entre o "
    "prompt ('sinalizar intervalo/duração que não constam') e o gabarito (uso condicional fica sem duração e sem "
    "revisão). Nos erros do v1×padrao e v2×padrao, 6 de 7 eram linhas 'se necessário' / 'se dor' / 'se coceira'.",
    "Formato de saída do DeepSeek (investigado em 16/12/2026): com `json_schema`, o DeepSeek V4.1 Flash às vezes "
    "parava depois do ']' dos medicamentos, sem fechar a chave final, e preenchia o resto com espaços até o limite de "
    "tokens (`finish_reason = length`). O cliente devolvia a resposta ao modelo e ele repetia o travamento: eram os "
    "'JSON inválido' das rodadas anteriores. Medição sem correção, 28 chamadas por modo: `json_schema` 26 válidos, "
    "`json_schema` com `strict` 27 (e um objeto sem a lista de medicamentos), `json_object` com o esquema no prompt 28. "
    "O cliente passou a usar `json_object` com o DeepSeek, teto de 1500 tokens, repetir a pergunta quando o JSON não "
    "fecha e fechar as chaves que faltam. Depois disso, 84 de 84 extrações com o DeepSeek terminaram sem falha.",
    "Erros que são do modelo, não da regra: medicamento riscado listado como ativo ('Lisador DIP', caso 13, em v1 e "
    "v2 com os dois modelos e em v3 com o Gemini nesta rodada), linha deixada de fora (caso 12 no v1×padrao, caso 7 "
    "no v1×comparacao) e medicamento duplicado a partir do exemplo do prompt (caso 6, v2×padrao).",
    "Regras do gabarito que nenhum prompt do teste cobre: medicamento repetido na receita vai para revisão (caso 8). "
    "O v3 lista os motivos de revisão como fechados ('apenas'), então o caso 8 erra por construção; não foi acrescentada "
    "para manter o v3 com uma mudança testável.",
    "Decisão do critério: nome comparado sem acentos e espaços, mas literal. 'Tylex' -> 'Tyllex', 'Tylenol' -> "
    "'Tylenol 750 mg' e 'Losartana 50 mg' contam como medicamento faltando + inventado (não houve fuzzy).",
    "Decisão do critério: o esperado sem nome (linha rasurada ilegível, caso 3) casa com um previsto marcado para "
    "revisão que sobrou; se o modelo não devolve a linha rasurada, o Omeprazol marcado pode ser casado com ela e "
    "perder dose, intervalo e duração.",
    "Uma execução por combinação: diferença de 1 caso (7 pontos percentuais) está dentro do ruído. Rodadas anteriores "
    "(16/12/2026) deram para v2×padrao 50,0% e 42,9%, para v2×comparacao 42,9% e, antes do tratamento do JSON, "
    "7,1% e 42,9% para v1×comparacao e v2×comparacao.",
]

RECOMENDACAO_NOTA = """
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
"""


# ---------------------------------------------------------------------------
# Normalização e critério de acerto
# ---------------------------------------------------------------------------
def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c))


def normalizar_nome(nome):
    """Nome comparável: sem acentos, minúsculas e sem espaços (None continua None)."""
    return re.sub(r"\s+", "", _sem_acento(nome).lower()) if nome else None


def normalizar_dose(dose):
    """Dose comparável: minúsculas, sem espaços, vírgula vira ponto (None continua None)."""
    if dose is None:
        return None
    return re.sub(r"\s+", "", _sem_acento(dose)).lower().replace(",", ".")


_UNIDADE = {"dia": 1, "dias": 1, "mes": 30, "meses": 30, "semana": 7, "semanas": 7}
_DURACAO = re.compile(r"(\d+)\s*(dias?|mes(?:es)?|semanas?)")


def dias(texto):
    """Número de dias de uma duração escrita ("até 10 dias" -> 10, "por 1 mês" -> 30); None se não houver."""
    achado = _DURACAO.search(_sem_acento(texto).lower()) if texto else None
    return int(achado.group(1)) * _UNIDADE[achado.group(2)] if achado else None


def acertos_campos(prev, esp):
    """Devolve {campo: bool} de um medicamento casado (prev e esp são dicionários)."""
    return {"dose": normalizar_dose(prev.get("dose")) == normalizar_dose(esp.get("dose")),
            "intervalo": intervalo_em_horas(prev.get("intervalo")) == esp.get("intervalo_horas"),
            "duracao": dias(prev.get("duracao")) == esp.get("duracao_dias"),
            "para_revisao": bool(prev.get("para_revisao")) == bool(esp.get("para_revisao"))}


def _melhor_ordem(esperados, previstos):
    """Ordem dos previstos que acerta mais campos (força bruta só quando o grupo é pequeno; senão gananciosa)."""
    pontos = [[sum(acertos_campos(p, e).values()) for p in previstos] for e in esperados]
    m = len(previstos)
    if len(esperados) <= 6 and m <= 6:
        melhor, melhor_p = None, -1
        for ordem in itertools.permutations(range(m), len(esperados)):
            p = sum(pontos[i][j] for i, j in enumerate(ordem))
            if p > melhor_p:
                melhor, melhor_p = ordem, p
        return list(melhor)
    return list(range(len(esperados)))


def casar(previstos, esperados):
    """Casa previstos com esperados pelo nome normalizado; devolve (pares, faltando, inventados).

    Esperado sem nome (linha rasurada ilegível) casa com um previsto marcado para revisão que sobrou.
    """
    usados, pares, faltando = set(), [], []
    sem_nome = [p for p in previstos if p.get("para_revisao")]
    for esp in esperados:
        chave = normalizar_nome(esp.get("nome"))
        grupo = sem_nome if chave is None else [p for p in previstos if normalizar_nome(p.get("nome")) == chave]
        grupo = [p for p in grupo if id(p) not in usados]
        if grupo:
            p = grupo[0]
            usados.add(id(p))
            pares.append((p, esp))
        else:
            faltando.append(esp.get("nome") or "<ilegível>")
    # nomes repetidos (ex.: dois Paracetamol): escolhe a ordem que acerta mais campos
    for chave in {normalizar_nome(e.get("nome")) for e, _ in pares} - {None}:
        par = [(p, e) for p, e in pares if normalizar_nome(e.get("nome")) == chave]
        if len(par) > 1:
            ordem = _melhor_ordem([e for _, e in par], [p for p, _ in par])
            novos = [(par[j][0], par[i][1]) for i, j in enumerate(ordem)]
            for velho, novo in zip(par, novos):
                pares[pares.index(velho)] = novo
    inventados = [p.get("nome") or "?" for p in previstos if id(p) not in usados]
    return pares, faltando, inventados


def medir_caso(receita, esperado):
    """Aplica o critério de acerto a um caso; devolve um dicionário com contadores e a lista do que errou."""
    previstos = receita["medicamentos"] if receita else []
    pares, faltando, inventados = casar(previstos, esperado["medicamentos"])
    campos = {c: 0 for c in CAMPOS}
    errados = []
    for p, e in pares:
        a = acertos_campos(p, e)
        for c in CAMPOS:
            campos[c] += a[c]
        errados += [c for c in CAMPOS if not a[c]]
    data_certa = (receita is not None) and (receita.get("data") or None) == (esperado.get("data") or None)
    corretos = len(pares) == len(esperado["medicamentos"]) and not inventados and not errados and data_certa
    etiquetas = [ROTULO[c] for c in CAMPOS if c in errados]
    etiquetas += [f"faltou {n}" for n in faltando] + [f"inventou {n}" for n in inventados]
    if not data_certa:
        etiquetas.append("data")
    return {"casados": len(pares), "campos": campos, "faltando": faltando, "inventados": inventados,
            "data_certa": data_certa, "correto": corretos, "erros": etiquetas,
            "n_campos_errados": len(errados)}


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def agregar(medicoes):
    """Métricas de uma combinação a partir das medições dos casos (média micro por medicamento)."""
    certos = {c: sum(m["campos"][c] for m in medicoes) for c in CAMPOS}
    n_casados = sum(m["casados"] for m in medicoes)
    n_esperados = sum(m["casados"] + len(m["faltando"]) for m in medicoes)
    n_previstos = sum(m["casados"] + len(m["inventados"]) for m in medicoes)
    inventados = sum(len(m["inventados"]) for m in medicoes)
    return {"n": len(medicoes),
            "campos_pct": pct(sum(certos.values()), 4 * n_casados) if n_casados else 0.0,
            "por_campo": {c: pct(certos[c], n_casados) for c in CAMPOS},
            "cobertura_pct": pct(n_casados, n_esperados),
            "inventados_pct": pct(inventados, n_previstos),
            "casos_pct": pct(sum(m["correto"] for m in medicoes), len(medicoes))}


# ---------------------------------------------------------------------------
# Execução das chamadas
# ---------------------------------------------------------------------------
def classificar_erro(erro):
    """Categoria curta da falha de uma execução, para o relatório."""
    if isinstance(erro, ValidationError):
        return "fora do esquema (JSON inválido ou campos fora do schema, mesmo após as correções do cliente)"
    if isinstance(erro, json.JSONDecodeError):
        return "JSON inválido (JSONDecodeError mesmo após as correções do cliente)"
    texto = f"{type(erro).__name__}: {erro}"
    for cod, nome in (("429", "cota/limite (HTTP 429)"), ("500", "erro do servidor (HTTP 500)"),
                      ("502", "erro do servidor (HTTP 502)"), ("503", "erro do servidor (HTTP 503)"),
                      ("504", "erro do servidor (HTTP 504)"), ("400", "requisição recusada (HTTP 400)")):
        if f"erro {cod}" in texto or f"Error code: {cod}" in texto:
            return nome
    if "JSON inválido" in texto:
        return "JSON inválido"
    if "timed out" in texto.lower():
        return "tempo esgotado (timeout)"
    return "exceção"


def executar(caso, prompt, modelo_pedido, etiqueta):
    """Roda uma execução de caso × prompt × modelo (sem cache) e devolve o registro dela.

    O cache de src/cliente.py (CACHE, em memória) é esvaziado antes de cada chamada: latência, tokens e custo
    vêm sempre de uma chamada real. uso.registrar é envolvido só para anotar o provedor e somar o custo de todas
    as requisições (retentativas e correções inclusive); o registro original em logs/uso.csv continua acontecendo.
    """
    registro = {"caso": caso["id"], "prompt": prompt, "modelo_pedido": modelo_pedido, "execucoes": []}
    original = uso.registrar
    for _ in range(1 + NOVAS_TENTATIVAS):
        requisicoes = []

        def registrar(provedor, modelo, tok_entrada, tok_saida, latencia, status="ok", etiqueta="", segundos_audio=None):
            requisicoes.append({"provedor": provedor, "modelo": modelo, "tok_entrada": tok_entrada,
                                "tok_saida": tok_saida, "latencia_s": latencia, "status": status,
                                "custo_usd": uso.custo(provedor, tok_entrada, tok_saida, modelo)})
            return original(provedor, modelo, tok_entrada, tok_saida, latencia, status=status, etiqueta=etiqueta,
                            segundos_audio=segundos_audio)

        uso.registrar = registrar
        cliente.CACHE.clear()
        info, erro, falha, receita = {}, None, None, None
        try:
            receita = extrair_receita([PASTA_EXEMPLOS / caso["arquivo"]], prompt=PROMPTS[prompt],
                                      modelo=MODELOS[modelo_pedido], info=info)
            assert info and info.get("latencia_s", 0) > 0, "resposta veio do cache"
        except Exception as e:                      # noqa: BLE001: toda falha entra na conta de erros
            receita, erro, falha = None, f"{type(e).__name__}: {e}", e
        finally:
            uso.registrar = original
        cliente.CACHE.clear()
        tentativa = {"info": info, "provedor": (requisicoes[-1]["provedor"] if requisicoes else None),
                     "custo_total_usd": sum(r["custo_usd"] for r in requisicoes),
                     "n_requisicoes": len(requisicoes),
                     "erros_requisicao": [r["status"] for r in requisicoes if r["status"] != "ok"]}
        if erro is None:
            tentativa["receita"] = receita.model_dump()
        else:
            tentativa["erro"] = erro
            tentativa["categoria_erro"] = classificar_erro(falha)
        registro["execucoes"].append(tentativa)
        if erro is None:
            break
        print(f"  !! {etiqueta}: {tentativa['categoria_erro']} -> nova tentativa", flush=True)
    return registro


def rotular(registro):
    """Garante a categoria do erro também em tentativas gravadas por uma versão anterior deste script."""
    for t in registro["execucoes"]:
        if "erro" in t and "JSONDecodeError" in t["erro"]:
            t["categoria_erro"] = "JSON inválido (JSONDecodeError mesmo após as correções do cliente)"


def carregar_salvo(caso, prompt, modelo_pedido, sem_chamar=False):
    """Lê uma execução bem-sucedida já gravada, se existir e se não for de outra composição de casos."""
    arq = PASTA_PREVISOES / f"caso_{caso['id']:02d}_{prompt}_{modelo_pedido}.json"
    if arq.exists():
        dados = json.loads(arq.read_text(encoding="utf-8"))
        if dados.get("execucoes") and ("receita" in dados["execucoes"][-1] or sem_chamar):
            return dados                      # última tentativa deu certo: as falhas anteriores ficam registradas
    return None


def p95(valores):
    """Percentil 95 com interpolação linear; None com lista vazia."""
    if not valores:
        return None
    v = sorted(valores)
    k = 0.95 * (len(v) - 1)
    return v[int(k)] + (v[min(int(k) + 1, len(v) - 1)] - v[int(k)]) * (k - int(k))


def _num(x, casas=1, suf=""):
    return "-" if x is None else f"{x:.{casas}f}".replace(".", ",") + suf


# ---------------------------------------------------------------------------
# Relatório
# ---------------------------------------------------------------------------
CRITERIO = """## Critério de acerto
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
"""


def observacoes_automaticas(resultados):
    """Frases de padrão de erro por combinação, geradas das previsões (o que errou e de que jeito)."""
    frases = []
    for chave, regs in resultados.items():
        padroes = {}
        for r in regs:
            for e in r["execucoes"]:
                if "receita" not in e:
                    continue
                esp = r["esperado"]["medicamentos"]
                pares, faltando, inventados = casar(e["receita"]["medicamentos"], esp)
                for p, x in pares:
                    for campo, rotulo in (("dose", "dose"), ("intervalo", "intervalo"), ("duracao", "duração")):
                        if not acertos_campos(p, x)[campo]:
                            tem_prev, tem_esp = p.get(campo) is not None, x.get(campo if campo != "duracao" else "duracao") is not None
                            tipo = "omitido" if tem_esp and not tem_prev else "inventado" if tem_prev and not tem_esp else "com valor trocado"
                            padroes[f"{rotulo} {tipo}"] = padroes.get(f"{rotulo} {tipo}", 0) + 1
                    if not acertos_campos(p, x)["para_revisao"]:
                        tipo = "marcou revisão em linha limpa" if p.get("para_revisao") else "não marcou revisão onde devia"
                        padroes[tipo] = padroes.get(tipo, 0) + 1
                if faltando:
                    padroes["medicamento faltando"] = padroes.get("medicamento faltando", 0) + len(faltando)
                if inventados:
                    padroes["medicamento inventado"] = padroes.get("medicamento inventado", 0) + len(inventados)
        erros = [e for r in regs for e in r["execucoes"] if "erro" in e]
        if erros:
            padroes["falhas de chamada"] = len(erros)
        frases.append(f"- **{chave}:** " + ("; ".join(f"{k} ({v})" for k, v in sorted(padroes.items(), key=lambda i: -i[1]))
                                        or "nenhum erro"))
    return frases


def montar_relatorio(linhas, resultados, por_caso, ep, custo_total, recomendacao):
    """Gera o texto de testes/resultados/extracao.md."""
    t = [f"# Avaliação da extração de receitas — prompt × modelo", "",
         f"Gerado em {datetime.now():%d/%m/%Y %H:%M} por `testes/avaliar_extracao.py` "
         f"(casos {sorted({c['id'] for c in por_caso})}, "
         f"{len(linhas)} combinações, {sum(len(r['execucoes']) for l in linhas for r in resultados[l['chave']])} tentativas).", "",
         "## Modelos e endpoint", "",
         "| Rótulo | Modelo (nome exato devolvido) | Provedor | Endpoint |", "|---|---|---|---|"]
    for l in linhas:
        t.append(f"| {l['prompt']} × {l['modelo_pedido']} | `{l['modelo']}` | {l['provedor']} | `{ep}` |")
    t += ["", CRITERIO]
    cols = ["Casos corretos", "Campos certos", "Dose", "Intervalo", "Duração", "Para revisão", "Cobertura", "Inventados",
            "Erros 1ª tent.", "Latência média", "Latência p95", "Tok. entrada", "Tok. saída", "Custo/chamada"]
    saida = ["| Prompt | Modelo pedido | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 2)]
    for l in linhas:
        vals = [_num(l["m"]["casos_pct"], suf=" %"), _num(l["m"]["campos_pct"], suf=" %"),
                _num(l["m"]["por_campo"]["dose"], suf=" %"), _num(l["m"]["por_campo"]["intervalo"], suf=" %"),
                _num(l["m"]["por_campo"]["duracao"], suf=" %"), _num(l["m"]["por_campo"]["para_revisao"], suf=" %"),
                _num(l["m"]["cobertura_pct"], suf=" %"), _num(l["m"]["inventados_pct"], suf=" %"),
                f"{l['erros_1']} de {l['n_exec']} ({_num(l['erros_1_pct'], suf=' %')})",
                _num(l["lat_media"], 2, " s"), _num(l["lat_p95"], 2, " s"),
                _num(l["tok_in"], 0), _num(l["tok_out"], 0), "US$ " + _num(l["custo"], 5)]
        saida.append("| " + " | ".join([l["prompt"], l["modelo_pedido"]] + vals) + " |")
    t += ["## Resultados por combinação", "", *saida, "",
          "Latência, tokens e custo por chamada vêm de `info` (requisição final de cada execução, medida pelo "
          "`src/cliente.py`; não inclui o tempo de retentativas e correções). O custo total abaixo soma todas as "
          "requisições, inclusive as que falharam e as correções do cliente.", "",
          "## Resultados por caso", "",
          "| # | Caso | Origem | " + " | ".join(f"{l['prompt']} × {l['modelo_pedido']}" for l in linhas) + " |",
          "|---|---|---|" + "---|" * len(linhas)]
    for c in por_caso:
        cells = [c["celulas"][l["chave"]] for l in linhas]
        t.append(f"| {c['id']} | {c['nome']} ({c['arquivo']}) | {c['origem']} | " + " | ".join(cells) + " |")
    t += ["",           "✓ = caso inteiramente correto; ✗ = veio o que errou (faltou/inventou = medicamento faltando/inventado; "
          "data = data da receita errada; dose, intervalo, duração, revisão = campo errado em medicamento casado). "
          "'(recuperado na 2ª tentativa)' = a 1ª falhou e a 2ª devolveu a previsão pontuada.", "",
          "## Observações", ""]
    t += [f"- {o}" for o in OBSERVACOES_GERAIS] + observacoes_automaticas(resultados)
    for l in linhas:
        for o in OBSERVACOES_MANUAIS.get(l["chave"], []):
            t.append(f"- **{l['chave']}:** {o}")
    if OBSERVACOES_MANUAIS:
        t.append("")
    obs_erros = []
    for l in linhas:
        for msg, n in l["msgs_erro"].items():
            obs_erros.append(f"- `{l['modelo']}` ({l['chave']}): {n}x — {msg}")
    if obs_erros:
        t += ["", "Mensagens de erro observadas:", *obs_erros]
    t += ["", "## Custo total", "",
          f"- {sum(len(r['execucoes']) for l in linhas for r in resultados[l['chave']])} chamadas ao modelo "
          f"({sum(l['n_exec'] for l in linhas)} execuções, com as novas tentativas; "
          f"{sum(t['n_requisicoes'] for l in linhas for r in resultados[l['chave']] for t in r['execucoes'])} "
          f"requisições ao provedor, com retentativas e correções do cliente); custo total: **US$ {_num(custo_total, 5)}**.",
          f"- Por combinação: " + "; ".join(f"{l['chave']} US$ {_num(l['custo_total'], 5)}" for l in linhas) + ".",
          "", "## Recomendação", "", recomendacao, ""]
    return "\n".join(t)


def recomendar(linhas):
    """Ranking pela regra (casos corretos, falhas duras, campos, inventados, custo) + a decisão escrita à mão."""
    ordem = sorted(linhas, key=lambda l: (-l["m"]["casos_pct"], l["falhas"], -l["m"]["campos_pct"],
                                          l["m"]["inventados_pct"], l["custo"]))
    t = ["Ranking pela regra — 1) % de casos corretos; 2) execuções sem previsão (falha dura); 3) % de campos certos; "
         "4) % de inventados; 5) custo por chamada:", ""]
    for i, l in enumerate(ordem, 1):
        t.append(f"{i}. **{l['prompt']} × {l['modelo_pedido']}** (`{l['modelo']}`): {_num(l['m']['casos_pct'])} % de casos, "
                 f"{l['falhas']} falha(s) dura(s) em {l['n_exec']}, {_num(l['m']['campos_pct'])} % dos campos, "
                 f"{_num(l['m']['inventados_pct'])} % de inventados, {_num(l['lat_media'], 1)} s de latência média, "
                 f"US$ {_num(l['custo'], 5)} por chamada, {l['erros_1']} erro(s) na 1ª tentativa.")
    return "\n".join(t) + "\n\n" + RECOMENDACAO_NOTA.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--casos", default="", help="ids separados por vírgula (padrão: todos)")
    ap.add_argument("--prompts", default="v1,v2,v3")
    ap.add_argument("--modelos", default="padrao,comparacao")
    ap.add_argument("--repeticoes", type=int, default=1)
    ap.add_argument("--reusar", action="store_true", help="aproveita execuções bem-sucedidas já gravadas")
    ap.add_argument("--sem-chamar", action="store_true", help="reescreve o relatório sem nenhuma chamada ao modelo")
    args = ap.parse_args()

    casos_todos = json.loads(ARQUIVO_ESPERADO.read_text(encoding="utf-8"))
    ids = {int(x) for x in args.casos.split(",") if x.strip()}
    casos = [c for c in casos_todos if not ids or c["id"] in ids]
    prompts = [p.strip() for p in args.prompts.split(",") if p.strip()]
    modelos = [m.strip() for m in args.modelos.split(",") if m.strip()]
    for p in prompts:
        assert p in PROMPTS, f"prompt desconhecido: {p}"
    for m in modelos:
        assert m in MODELOS, f"modelo desconhecido: {m}"
    PASTA_PREVISOES.mkdir(parents=True, exist_ok=True)

    resultados, linhas = {}, []
    for caso in casos:
        for prompt in prompts:
            for mod in modelos:
                chave = f"{prompt}/{mod}"
                r = resultados.setdefault(chave, [])
                salvo = carregar_salvo(caso, prompt, mod, args.sem_chamar) if (args.reusar or args.sem_chamar) else None
                if salvo:
                    print(f"reutilizando caso {caso['id']} {chave}", flush=True)
                    r.append({**salvo, "esperado": caso["esperado"], "nome": caso["nome"], "arquivo": caso["arquivo"],
                              "origem": caso["origem"]})
                    continue
                print(f"caso {caso['id']:02d} ({caso['nome']}) · {chave} ...", flush=True)
                for _ in range(args.repeticoes):
                    reg = executar(caso, prompt, mod, f"caso {caso['id']} {chave}")
                    rotular(reg)
                    reg.update(esperado=caso["esperado"], nome=caso["nome"], arquivo=caso["arquivo"], origem=caso["origem"])
                    r.append(reg)
                    (PASTA_PREVISOES / f"caso_{caso['id']:02d}_{prompt}_{mod}.json").write_text(
                        json.dumps(reg, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    for chave, regs in resultados.items():
        m = agregar([medir_caso(e.get("receita"), r["esperado"]) for r in regs for e in r["execucoes"][-1:]])
        execs = [t for r in regs for t in r["execucoes"]]          # todas as tentativas (1ª e 2ª)
        ok = [t for t in execs if t.get("info") and "receita" in t]    # tentativas que deram certo
        infos = [t["info"] for t in ok]
        prim = [r["execucoes"][0] for r in regs]                       # 1ª tentativa de cada execução
        erros_1 = sum(1 for e in prim if "erro" in e)
        msgs = {}
        for t in execs:
            if "erro" in t:
                msgs[t["erro"][:400]] = msgs.get(t["erro"][:400], 0) + 1
        linhas.append({
            "chave": chave, "prompt": chave.split("/")[0],
            "falhas": sum(1 for r in regs if "erro" in r["execucoes"][-1]),   # execuções sem previsão
            "modelo_pedido": chave.split("/")[1],
            "modelo": " / ".join(sorted({i["modelo"] for i in infos})),
            "provedor": " / ".join(sorted({t["provedor"] for t in ok})),
            "m": m, "n_exec": len(regs), "erros_1": erros_1, "erros_1_pct": pct(erros_1, len(regs)),
            "lat_media": statistics.fmean([i["latencia_s"] for i in infos]) if infos else None,
            "lat_p95": p95([i["latencia_s"] for i in infos]),
            "tok_in": statistics.fmean([i["tok_entrada"] for i in infos]) if infos else None,
            "tok_out": statistics.fmean([i["tok_saida"] for i in infos]) if infos else None,
            "custo": statistics.fmean([i["custo_usd"] for i in infos]) if infos else 0.0,
            "custo_total": sum(t["custo_total_usd"] for t in execs), "msgs_erro": msgs})
    custo_total = sum(l["custo_total"] for l in linhas)
    # id do projeto GCP não é segredo, mas não precisa aparecer no relatório versionado
    ep = re.sub(r"projects/[^/]+", "projects/<projeto>", PROVEDORES[cliente.ORDEM[0]]["base_url"])

    por_caso = []
    for caso in casos:
        cel = {}
        for l in linhas:
            regs = [r for r in resultados[l["chave"]] if r["caso"] == caso["id"]]
            ult = [r["execucoes"][-1] for r in regs]
            if any("erro" in e for e in ult):
                cel[l["chave"]] = "✗ erro: " + next(e["categoria_erro"] for e in ult if "erro" in e)
                continue
            meds = [medir_caso(e["receita"], r["esperado"]) for e, r in zip(ult, regs)]
            texto = "✓" if meds[-1]["correto"] else "✗ " + ", ".join(meds[-1]["erros"])
            if len(meds) > 1:                      # repetições: quantas acertaram
                texto += f" [{sum(x['correto'] for x in meds)}/{len(meds)} ✓]"
            if any(len(r["execucoes"]) > 1 for r in regs):
                texto += " (recuperado na 2ª tentativa)"
            cel[l["chave"]] = texto
        por_caso.append({"id": caso["id"], "nome": caso["nome"], "arquivo": caso["arquivo"], "origem": caso["origem"],
                         "celulas": cel})

    rec = recomendar(linhas)
    rel = montar_relatorio(linhas, resultados, por_caso, ep, custo_total, rec)
    PASTA_RESULTADOS.mkdir(parents=True, exist_ok=True)
    ARQUIVO_RELATORIO.write_text(rel, encoding="utf-8")
    print("\n" + rel[rel.index("## Resultados por combinação"):rel.index("## Resultados por caso")]
          + f"\nCusto total: US$ {_num(custo_total, 5)}\n\n## Recomendação\n{rec}\n")


if __name__ == "__main__":
    main()
