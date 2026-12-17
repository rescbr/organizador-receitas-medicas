"""Avaliação do RAG (Encontro 4, bloco 4.4): a busca acha o trecho certo? A resposta é correta e fiel?

Duas camadas, avaliadas separadamente, porque falham por motivos diferentes:
1. Recuperação (sem chamar modelo de linguagem, barata): para cada pergunta de um conjunto de teste, sabemos
   em que documento e página está a resposta. Medimos:
   - acerto@k (hit@k): a fração de perguntas em que algum dos k primeiros trechos é da página certa;
   - MRR: média de 1 / posição do primeiro trecho certo (1 se veio em primeiro, 0,5 se em segundo, 0 se não veio).
2. Geração (chama um modelo como juiz): a resposta está correta, é fiel aos trechos e cita as fontes?

Se a recuperação erra, nenhum prompt salva a resposta. Por isso a recuperação se avalia primeiro.
"""
import json

from src.cliente import chamar_modelo
from src.esquemas import AvaliacaoResposta
from src.prompts import carregar


def carregar_perguntas(arquivo):
    return json.loads(open(arquivo, encoding="utf-8").read())


def trecho_certo(trecho, pergunta):
    """O trecho vem de uma página que contém a resposta? Nas perguntas de figura, precisa ser a própria figura.

    pergunta["fontes"] lista os lugares válidos: [{"documento": "manual.pdf", "paginas": [2]}, ...]
    (uma resposta pode estar em mais de um documento, como no manual e no catálogo).
    """
    if pergunta["tipo"] == "figura" and trecho.tipo != "figura":
        return False
    return any(trecho.documento == f["documento"] and trecho.pagina in f["paginas"] for f in pergunta["fontes"])


def posicao_do_acerto(resultados, pergunta):
    """Posição (1, 2, 3...) do primeiro trecho certo na lista; None se nenhum for certo."""
    for pos, (t, _) in enumerate(resultados, 1):
        if trecho_certo(t, pergunta):
            return pos
    return None


def avaliar_busca(indice, perguntas, modos=("lexica", "semantica", "hibrida"), k=5):
    """Roda todas as perguntas em cada modo de busca. Devolve uma tabela (pandas) com uma linha por pergunta e modo."""
    import pandas as pd
    linhas = []
    for modo in modos:
        for p in perguntas:
            pos = posicao_do_acerto(indice.buscar(p["pergunta"], k=k, modo=modo), p)
            linhas.append({"modo": modo, "id": p["id"], "tipo": p["tipo"], "pergunta": p["pergunta"], "posicao": pos})
    return pd.DataFrame(linhas)


def resumir(tabela, ks=(1, 3, 5)):
    """Acerto@k e MRR por modo de busca e por tipo de pergunta."""
    import pandas as pd
    linhas = []
    for (modo, tipo), g in list(tabela.groupby(["modo", "tipo"])) + [((m, "TODAS"), g) for m, g in tabela.groupby("modo")]:
        linha = {"modo": modo, "tipo": tipo, "n": len(g)}
        for k in ks:
            linha[f"acerto@{k}"] = round(float((g["posicao"].fillna(99) <= k).mean()), 2)
        linha["MRR"] = round(float((1 / g["posicao"].fillna(float("inf"))).mean()), 2)
        linhas.append(linha)
    return pd.DataFrame(linhas).sort_values(["tipo", "modo"]).reset_index(drop=True)


def julgar(pergunta, referencia, resposta_rag):
    """Pede a um modelo que avalie a resposta: correta, fiel aos trechos e com citações. Devolve AvaliacaoResposta."""
    from src.rag import montar_contexto
    contexto, _, _ = montar_contexto(resposta_rag.resultados)
    sistema, usuario = carregar("juiz_rag")
    pedido = (usuario.replace("{pergunta}", pergunta).replace("{referencia}", referencia)
              .replace("{contexto}", contexto).replace("{resposta}", resposta_rag.texto))
    return chamar_modelo(pedido, esquema=AvaliacaoResposta, sistema=sistema, max_tokens=200, etiqueta="rag-juiz").conteudo
