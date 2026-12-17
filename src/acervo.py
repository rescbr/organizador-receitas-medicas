"""RAG sobre o acervo de receitas (Trabalho Orientado): uma receita = um documento = um trecho.

Onde cada função se encaixa: é o equivalente de src/rag.py (indexar_pasta, responder_stream) para o acervo.
As receitas são imagens e a ingestão (src/ingestao.py) só lê PDF, então o que se indexa é o texto canônico
de cada receita já extraída (src/receitas.py: texto_canonico), montado a partir de testes/esperado.json.
A busca e os trechos são os do Encontro 4 (src/indice.py, src/rag.py); o prompt de resposta
(prompts/rag_resposta_receitas_v1.md) é o rag_resposta_v1.md com outro papel e as mesmas regras de citação. Toda chamada ao modelo passa por src/cliente.py.

    indice = indexar_acervo()                     # cria uma vez; depois só reabre
    info = {}
    for pedaco in responder_acervo("Qual receita tem Losartana?", info=info):
        print(pedaco, end="")
    print(info["fontes"])                         # documento e página de cada trecho citável
"""
import json

from src.config import RAIZ
from src.embeddings import nome_modelo
from src.ingestao import Trecho
from src.prompts import carregar
from src.receitas import texto_canonico

NOME_INDICE = "receitas"
ARQUIVO_ESPERADO = RAIZ / "testes" / "esperado.json"
PROMPT_RESPOSTA = "rag_resposta_receitas_v1"   # rag_resposta_v1 continua disponível pelo parâmetro prompt
MODOS = ("lexica", "semantica", "hibrida")
_NAO_ENCONTREI = "Não encontrei essa informação nos documentos."


# ---------------------------------------------------------------- acervo e indexação
def _receita(d):
    """Converte o `esperado` de um caso em Receita. Devolve (Receita, avisos)."""
    from src.esquemas import Medicamento, Receita
    avisos = []
    dados = {k: v for k, v in d.items() if k in Receita.model_fields}
    meds = []
    for m in dados.get("medicamentos", []):
        m = {k: v for k, v in m.items() if k in Medicamento.model_fields}
        if not m.get("nome"):                     # linha ilegível: o esquema exige nome, o gabarito usa null
            m["nome"] = f"medicamento ilegível ({m.get('motivo_revisao') or 'ilegível'})"
            m["para_revisao"] = True
            avisos.append("medicamento sem nome virou 'medicamento ilegível'")
        meds.append(m)
    dados["medicamentos"] = meds
    return Receita(**dados), avisos


def carregar_acervo(arquivo=ARQUIVO_ESPERADO):
    """Lê testes/esperado.json. Devolve [(caso, Receita), ...], um por receita do acervo."""
    casos = json.loads(open(arquivo, encoding="utf-8").read())
    return [(c, _receita(c["esperado"])[0]) for c in casos]


def trechos_do_acervo(arquivo=ARQUIVO_ESPERADO, mostrar=False):
    """Um Trecho por receita: texto canônico, documento = nome do arquivo, página 1."""
    trechos = []
    for caso, receita in carregar_acervo(arquivo):
        _, avisos = _receita(caso["esperado"])
        if avisos and mostrar:
            print(f"  aviso em {caso['arquivo']}: {'; '.join(avisos)}")
        extras = {k: caso[k] for k in ("id", "nome", "origem") if k in caso}
        trechos.append(Trecho(caso["arquivo"], texto_canonico(receita, caso["arquivo"]), caso["arquivo"], 1,
                              "texto", None, extras))
    return trechos


def _indice_atualizado(indice, trechos):
    """True se o índice já tem exatamente estes trechos (pelos ids)."""
    guardados = indice.colecao.get(ids=[t.id for t in trechos])["ids"] if trechos else []
    return len(indice) == len(trechos) == len(guardados)


def indexar_acervo(reindexar=False, mostrar=False):
    """Constrói (ou reabre, se já estiver em dia) o índice 'receitas' em dados/indice/. Devolve o Indice.

    Idempotente: chamar de novo não recalcula embeddings. Se o acervo mudou (outros arquivos), reindexa só o que falta.
    """
    from src.indice import Indice
    indice = Indice(NOME_INDICE)
    trechos = trechos_do_acervo(mostrar=mostrar)
    if _indice_atualizado(indice, trechos) and not reindexar:
        if mostrar:
            print(f"Índice '{NOME_INDICE}' já existe com {len(indice)} receitas (use reindexar=True para refazer).")
        return indice
    if reindexar:
        indice.limpar()
    n = indice.adicionar(trechos)
    if mostrar:
        print(f"Índice '{NOME_INDICE}': {n} receitas gravadas ({sum(len(t.texto) for t in trechos)} caracteres).")
    return indice


def apagar_acervo():
    """Remove a coleção 'receitas' do Chroma (para o teste rodar do zero)."""
    from src.indice import Indice
    Indice(NOME_INDICE).limpar()


# ---------------------------------------------------------------- resposta
def fontes_de(resultados):
    """Fontes legíveis dos trechos recuperados: [{'numero': 1, 'documento': ..., 'pagina': ..., 'nota': ...}, ...]."""
    return [{"numero": i, "documento": t.documento, "pagina": t.pagina, "nota": round(float(nota), 4)}
            for i, (t, nota) in enumerate(resultados, 1)]


def responder_acervo(pergunta, modo="hibrida", k=4, historico=None, info=None, prompt=PROMPT_RESPOSTA):
    """Gerador de streaming (padrão de src/rag.py: responder_stream) com base nas receitas indexadas.

    prompt: nome do prompt de resposta em prompts/; o padrão é prompts/rag_resposta_receitas_v1.md (mesmas regras
    de citação e a mesma proteção contra injeção de rag_resposta_v1.md, com o papel de organizador de receitas).
    Busca no índice 'receitas', monta o contexto com citações [n] e responde por src/cliente.py. Se o índice estiver vazio, devolve a mensagem
    "não encontrei" do projeto. info recebe fontes (documento e página), modo, k, resultados e, ao final,
    modelo, tokens, latência e custo.
    """
    from src.cliente import chamar_modelo_stream
    from src.rag import NAO_ENCONTREI, montar_contexto

    indice = indexar_acervo()
    resultados = indice.buscar(pergunta, k=k, modo=modo)
    info = info if info is not None else {}
    info.update(fontes=fontes_de(resultados), modo=modo, k=k, resultados=resultados)
    if not resultados:
        info.update(provedor=None, modelo=None, tok_entrada=0, tok_saida=0, latencia=0.0, ttft=0.0, custo=0.0,
                    texto=NAO_ENCONTREI)
        yield NAO_ENCONTREI
        return
    contexto, _, _ = montar_contexto(resultados)
    sistema, usuario = carregar(prompt)
    pedido = usuario.replace("{contexto}", contexto).replace("{pergunta}", pergunta)
    yield from chamar_modelo_stream(pedido, sistema=sistema, historico=historico, info=info,
                                    etiqueta=f"acervo-{modo}")
