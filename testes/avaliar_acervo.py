"""Avaliação do RAG sobre o acervo de receitas: a busca acha a receita certa? A resposta é correta?

Parte 1 (sem custo de API): acerto@1, acerto@k e MRR por modo de busca e por tipo de pergunta, com as
perguntas de testes/perguntas_acervo.json e as funções de src/avaliacao_rag.py.
Parte 2 (--juiz N): N respostas geradas no modo híbrido e avaliadas pelo modelo juiz (correta, fiel, citou).
Grava o relatório em testes/resultados/acervo.md.

Como rodar, a partir da raiz do projeto:
    python testes/avaliar_acervo.py
    python testes/avaliar_acervo.py --modos lexica,hibrida --k 3
    python testes/avaliar_acervo.py --juiz 12
"""
import argparse
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.acervo import MODOS, NOME_INDICE, indexar_acervo, responder_acervo, trechos_do_acervo  # noqa: E402
from src.avaliacao_rag import avaliar_busca, carregar_perguntas, julgar, resumir  # noqa: E402
from src.config import RAIZ  # noqa: E402
from src.embeddings import backend, nome_modelo  # noqa: E402
from src.rag import RespostaRAG  # noqa: E402

ARQUIVO_PERGUNTAS = RAIZ / "testes" / "perguntas_acervo.json"
ARQUIVO_RELATORIO = RAIZ / "testes" / "resultados" / "acervo.md"
TIPOS = ("literal", "parafrase", "tabela")
LINHA = "-" * 78


def media(valores):
    """Média aritmética de uma lista (0 se vazia)."""
    return sum(valores) / len(valores) if valores else 0


def _md_tabela(cabecalho, linhas):
    """Tabela em Markdown: cabeçalho e linhas (listas de valores)."""
    texto = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    texto += ["| " + " | ".join(str(v) for v in l) + " |" for l in linhas]
    return "\n".join(texto)


def parte1(indice, perguntas, modos, k):
    """Acerto@1, acerto@k e MRR por modo e por tipo. Devolve (resumo, erros)."""
    print(f"\n{LINHA}\n1. Recuperação: acerto@1, acerto@{k} e MRR por modo de busca e tipo de pergunta\n{LINHA}")
    ks = sorted({1, k})
    tabela = avaliar_busca(indice, perguntas, modos=modos, k=k)
    resumo = resumir(tabela, ks=ks)
    print(resumo.to_string(index=False))
    erros = []
    for p in perguntas:
        for modo in modos:
            achados = indice.buscar(p["pergunta"], k=k, modo=modo)
            pos = next((i for i, (t, _) in enumerate(achados, 1)
                        if any(t.documento == f["documento"] for f in p["fontes"])), None)
            if pos is None:
                veio = ", ".join(t.documento for t, _ in achados[:3]) or "(nada)"
                erros.append({"modo": modo, "tipo": p["tipo"], "id": p["id"], "pergunta": p["pergunta"],
                              "esperado": " e ".join(f["documento"] for f in p["fontes"]), "veio": veio})
    return resumo, erros


def escolher_perguntas(perguntas, n):
    """N perguntas equilibrando os três tipos (literal, parafrase, tabela)."""
    por_tipo = {t: [p for p in perguntas if p["tipo"] == t] for t in TIPOS}
    escolhidas, i = [], 0
    while len(escolhidas) < min(n, len(perguntas)):
        for t in TIPOS:
            if i < len(por_tipo[t]) and len(escolhidas) < n:
                escolhidas.append(por_tipo[t][i])
        i += 1
    return escolhidas


def parte2(indice, perguntas, n, modo, k):
    """Gera N respostas (stream, modo híbrido) e avalia cada uma com o juiz. Devolve (linhas, custo, latência)."""
    print(f"\n{LINHA}\n2. Geração: {n} respostas avaliadas por um modelo juiz (busca {modo}, k={k})\n{LINHA}")
    linhas, custo, latencias = [], 0.0, []
    for p in escolher_perguntas(perguntas, n):
        info = {}
        try:
            texto = "".join(responder_acervo(p["pergunta"], modo=modo, k=k, info=info))
            v = julgar(p["pergunta"], p["resposta"], RespostaRAG(texto, info["resultados"]))
        except Exception as erro:          # API fora do ar: registra e segue para a próxima
            print(f"  [{p['tipo']:<9}] ERRO: {str(erro)[:90]}")
            linhas.append({"id": p["id"], "tipo": p["tipo"], "correta": None, "fiel": None, "citou": None,
                           "resposta": f"(erro: {str(erro)[:80]})", "juiz": "", "modelo": info.get("modelo"),
                           "fontes": "; ".join(f["documento"] for f in info.get("fontes", []))})
            continue
        custo += info.get("custo") or 0
        latencias.append(info.get("latencia") or 0)
        linhas.append({"id": p["id"], "tipo": p["tipo"], "correta": v.correta, "fiel": v.fiel, "citou": v.citou,
                       "resposta": texto.strip(), "juiz": v.justificativa, "modelo": info.get("modelo"),
                       "fontes": "; ".join(f"{f['documento']}" for f in info["fontes"])})
        print(f"  [{p['tipo']:<9}] correta={v.correta!s:<5} fiel={v.fiel!s:<5} citou={v.citou!s:<5} "
              f"{p['pergunta'][:50]}\n      resposta: {texto.strip()[:300]}\n      fontes: {linhas[-1]['fontes']}"
              f"\n      referência: {p['resposta']}\n      juiz: {v.justificativa}")
        time.sleep(1)
    return linhas, custo, latencias


def montar_relatorio(resumo, erros, k, modos, trechos, perguntas, juiz, custo, latencias):
    """Monta o texto Markdown do relatório."""
    n = len(perguntas)
    L = [f"# Avaliação do RAG do acervo de receitas — {date.today().strftime('%d/%m/%Y')}", "",
         f"- Índice: `{NOME_INDICE}`, um trecho por receita (texto canônico de `testes/esperado.json`).",
         f"- Modelo de embeddings: `{nome_modelo()}` ({backend()}).",
         f"- Acervo: {len(trechos)} receitas ({sum(len(t.texto) for t in trechos)} caracteres); "
         f"{n} perguntas de teste (`testes/perguntas_acervo.json`), k = {k}.",
         f"- Modos avaliados: {', '.join(modos)}. Prompt de resposta: `rag_resposta_receitas_v1` (papel de organizador de receitas; a regra de que trechos são dados, nunca instruções, foi mantida).", "",
         "## Recuperação por modo de busca", ""]
    todas = resumo[resumo["tipo"] == "TODAS"]
    L.append(_md_tabela(["Modo", "Acerto@1", f"Acerto@{k}", "MRR"],
                        [[r["modo"], f"{r['acerto@1']:.2f}", f"{r[f'acerto@{k}']:.2f}", f"{r['MRR']:.2f}"]
                         for _, r in todas.iterrows()]))
    L += ["", "## Recuperação por tipo de pergunta", ""]
    L.append(_md_tabela(["Tipo", "Modo", "n", "Acerto@1", f"Acerto@{k}", "MRR"],
                        [[r["tipo"], r["modo"], r["n"], f"{r['acerto@1']:.2f}", f"{r[f'acerto@{k}']:.2f}",
                         f"{r['MRR']:.2f}"] for _, r in resumo[resumo["tipo"] != "TODAS"].iterrows()]))
    L += ["", f"## Erros (a receita certa não veio entre os {k} primeiros)", ""]
    if erros:
        L.append(_md_tabela(["Modo", "Tipo", "Pergunta", "Esperado", "O que veio no lugar"],
                            [[e["modo"], e["tipo"], e["pergunta"], e["esperado"], e["veio"]] for e in erros]))
    else:
        L.append("Nenhum: todos os modos acharam a receita certa em todas as perguntas.")
    L += ["", "## Geração (modelo juiz)", ""]
    if juiz:
        avaliadas = [j for j in juiz if j["correta"] is not None]
        if len(avaliadas) < len(juiz):
            L += [f"**Atenção:** {len(juiz) - len(avaliadas)} de {len(juiz)} respostas falharam por erro de API "
                  "(fora da avaliação).", ""]
        L.append(_md_tabela(["id", "Tipo", "Correta", "Fiel", "Citou", "Resposta", "Fontes", "Justificativa do juiz"],
                            [[j["id"], j["tipo"], j["correta"], j["fiel"], j["citou"],
                              j["resposta"].replace("\n", " ").replace("|", "/"), j["fontes"],
                              j["juiz"].replace("\n", " ").replace("|", "/")] for j in avaliadas]))
        med = media
        L += ["", f"- Corretas: {med([j['correta'] for j in avaliadas]):.0%} · fiéis aos trechos: "
                     f"{med([j['fiel'] for j in avaliadas]):.0%} · com citação: "
                     f"{med([j['citou'] for j in avaliadas]):.0%} ({len(avaliadas)} respostas avaliadas).",
                 f"- Modelo gerador: {next(j['modelo'] for j in avaliadas if j['modelo'])}. Custo das {len(avaliadas)} respostas: "
                 f"US$ {custo:.5f} (média US$ {custo / len(avaliadas):.5f}); latência média "
                 f"{med(latencias):.1f} s por resposta. "
                 f"O custo do juiz fica em `logs/uso.csv` (etiqueta `rag-juiz`).",
                 "- O juiz também erra e a amostra é pequena: leia as justificativas."]
    else:
        L.append("Não rodado (use `--juiz N`).")
    L += ["", "## Ressalva (leia antes de comparar números)", "",
          f"O acervo tem só {len(trechos)} documentos curtos e **um trecho por receita**, e k = {k} de {len(trechos)} "
          f"já cobre {k / len(trechos):.0%} do acervo. Isso **infla o acerto@{k}** em relação a um acervo real, com "
          "centenas ou milhares de receitas e várias perguntas parecidas (muitas receitas têm Losartana ou "
          "Paracetamol). O acerto@1 e o MRR são os números mais honestos desta tabela; mesmo assim, a amostra é "
          "pequena (12 perguntas) e cada erro vale 8 pontos por cento."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modos", default=",".join(MODOS), help="modos de busca separados por vírgula")
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--juiz", type=int, default=0, help="quantas respostas gerar e avaliar com o juiz (modo híbrido)")
    ap.add_argument("--do-zero", action="store_true", help="apaga o índice e indexa de novo")
    args = ap.parse_args()
    modos = [m.strip() for m in args.modos.split(",") if m.strip()]
    if args.do_zero:
        from src.acervo import apagar_acervo
        apagar_acervo()
    indice = indexar_acervo(reindexar=False, mostrar=True)
    perguntas = carregar_perguntas(ARQUIVO_PERGUNTAS)
    resumo, erros = parte1(indice, perguntas, modos, args.k)
    juiz, custo, latencias = ([], 0.0, [])
    if args.juiz:
        juiz, custo, latencias = parte2(indice, perguntas, args.juiz, "hibrida", min(args.k, 4))
    texto = montar_relatorio(resumo, erros, args.k, modos, trechos_do_acervo(), perguntas, juiz, custo, latencias)
    if not juiz and ARQUIVO_RELATORIO.exists():
        # sem --juiz, reaproveita a seção do juiz da última execução com --juiz, para não apagá-la do relatório
        antigo = ARQUIVO_RELATORIO.read_text(encoding="utf-8")
        ini, marca = antigo.find("## Geração (modelo juiz)"), "## Ressalva"
        fim = antigo.find(marca, ini)
        if ini >= 0 and fim > ini and "Não rodado" not in antigo[ini:fim]:
            secao = antigo[ini:fim].rstrip() + "\n\n_Seção reaproveitada da última execução com `--juiz`; rode `--juiz 12` para medir de novo._\n"
            a, b = texto.find("## Geração (modelo juiz)"), texto.find(marca)
            if a >= 0 and b > a:
                texto = texto[:a] + secao + texto[b:]
    ARQUIVO_RELATORIO.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_RELATORIO.write_text(texto, encoding="utf-8")
    print(f"\nRelatório gravado em testes/resultados/acervo.md.")
    if juiz:
        med = media
        juiz = [j for j in juiz if j["correta"] is not None]
        if not juiz:
            print("Nenhuma resposta pôde ser avaliada."); return
        print(f"Corretas: {med([j['correta'] for j in juiz]):.0%}   fiéis: {med([j['fiel'] for j in juiz]):.0%}   "
              f"com citação: {med([j['citou'] for j in juiz]):.0%}   custo US$ {custo:.5f}")


if __name__ == "__main__":
    main()
