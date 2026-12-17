"""Converte relatorio/relatorio.md em relatorio/relatorio.html e docs/relatorio.pdf.

Onde se encaixa: é só documentação do Trabalho Orientado; o app não importa este arquivo. Rode na raiz:
    python relatorio/gerar_pdf.py
Conversor Markdown próprio e mínimo (sem dependência nova): títulos, parágrafos, listas, tabelas,
negrito/itálico/código, imagens (com {diagrama} = 50 %, {metade} = 46 % e {terco} = 38 % da largura) e blocos
de citação. Imagens em linhas seguidas ficam lado a lado; a linha em itálico logo abaixo é a legenda.
O PDF sai do Chrome headless (A4, sem cabeçalho) e a contagem de páginas usa o PyMuPDF.
"""
import html
import re
import subprocess
import sys
from pathlib import Path

import pymupdf

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "relatorio"
MARKDOWN = PASTA / "relatorio.md"
HTML = PASTA / "relatorio.html"
PDF = RAIZ / "docs" / "relatorio.pdf"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PAGINAS_MIN, PAGINAS_MAX = 5, 8

LARGURA_IMAGEM = {"metade": "46%", "terco": "38%", "diagrama": "50%"}

CSS = """
@page { size: A4; margin: 1.8cm 1.9cm 1.8cm 1.9cm; }
body { font-family: Helvetica, Arial, "Segoe UI", sans-serif; font-size: 10.5pt; line-height: 1.3;
       color: #111; margin: 0; text-align: left; }
h1 { font-size: 20pt; margin: 0 0 10pt; }
h2, h3 { page-break-after: avoid; }
h2 { font-size: 14pt; margin: 9pt 0 4pt; border-bottom: 1px solid #bbb; padding-bottom: 2pt; }
h3 { font-size: 12pt; margin: 8pt 0 3pt; }
p { margin: 0 0 4pt; }
ul, ol { margin: 0 0 5pt 0; padding-left: 16pt; }
li { margin: 0 0 1pt; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 5pt; font-size: 9pt; }
th, td { border: 1px solid #999; padding: 2pt 4pt; vertical-align: top; text-align: left; }
th { background: #eef1f5; }
caption { caption-side: bottom; font-size: 9pt; color: #333; margin-top: 2pt; }
code { font-family: Menlo, Consolas, monospace; font-size: 9pt; background: #f3f3f3; padding: 0 2pt; }
blockquote { margin: 4pt 0 8pt 10pt; padding-left: 8pt; border-left: 3px solid #bbb; color: #222; }
figure { margin: 4pt 0 6pt; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; height: auto; border: 1px solid #ccc; display: inline-block; vertical-align: top; margin: 0 3pt; }
figcaption { font-size: 9pt; color: #222; margin-top: 3pt; text-align: left; }
.capa td:first-child { width: 22%; background: #eef1f5; font-weight: bold; }
.capa { font-size: 10.5pt; }
.capa td { border: none; border-bottom: 1px solid #ddd; padding: 3pt 4pt; }
"""

_IMG = re.compile(r'^!\[(.*?)\]\((.*?)\)(?:\{(\w+)\})?\s*$')


def _inline(texto: str) -> str:
    """Marcação inline: código, negrito, itálico e link (o link vira o endereço entre parênteses)."""
    partes = re.split(r"(`[^`]+`)", texto)
    saida = []
    for parte in partes:
        if parte.startswith("`") and parte.endswith("`") and len(parte) > 1:
            saida.append(f"<code>{html.escape(parte[1:-1])}</code>")
            continue
        parte = html.escape(parte)
        parte = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", parte)
        parte = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", parte)
        parte = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", parte)
        saida.append(parte)
    return "".join(saida)


def _celulas(linha: str) -> list[str]:
    """Devolve as células de uma linha de tabela, sem as barras das pontas."""
    return [c.strip() for c in linha.strip().strip("|").split("|")]


def _tabela(linhas: list[str]) -> str:
    cab = _celulas(linhas[0])
    corpo = [_celulas(l) for l in linhas[2:]]
    n = len(cab)
    out = ["<table>"]
    if n == 2 and cab == ["", ""]:                      # tabela de identificação
        out = ["<table class=\"capa\">"]
        for a, b in corpo:
            out.append(f"<tr><td>{_inline(a)}</td><td>{_inline(b)}</td></tr>")
        return "".join(out) + "</table>"
    out.append("<thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cab) + "</tr></thead><tbody>")
    for lin in corpo:
        lin = lin + [""] * (n - len(lin))
        out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in lin[:n]) + "</tr>")
    return "".join(out) + "</tbody></table>"


def _lista(linhas: list[str], ordenada: bool) -> str:
    tag = "ol" if ordenada else "ul"
    itens = [re.sub(r"^(?:\d+\.|-)\s+", "", l) for l in linhas]
    return f"<{tag}>" + "".join(f"<li>{_inline(i)}</li>" for i in itens) + f"</{tag}>"


def _imagens(linhas: list[str], proxima: str) -> str:
    """Figura com uma ou mais imagens lado a lado; a linha em itálico seguinto é a legenda."""
    itens = []
    for l in linhas:
        m = _IMG.match(l)
        alt, caminho, tamanho = m.group(1), m.group(2), m.group(3)
        src = html.escape(str((PASTA / caminho).resolve().as_uri()))
        largura = LARGURA_IMAGEM.get(tamanho or "", "100%")
        itens.append(f'<img src="{src}" alt="{html.escape(alt)}" style="width: {largura}">')
    legenda = ""
    if proxima is not None and re.match(r"^\*[^*].*\*$", proxima):
        legenda = f"<figcaption>{_inline(proxima.strip()[1:-1])}</figcaption>"
    return "<figure>" + "".join(itens) + legenda + "</figure>"


def markdown_para_html(md: str) -> str:
    """Converte o Markdown do relatório em HTML. Devolve o corpo (sem <html>)."""
    linhas = md.splitlines()
    out, i, n = [], 0, len(linhas)
    while i < n:
        l = linhas[i]
        if not l.strip():
            i += 1
        elif l.startswith("# "):
            out.append(f"<h1>{_inline(l[2:])}</h1>"); i += 1
        elif l.startswith("## "):
            out.append(f"<h2>{_inline(l[3:])}</h2>"); i += 1
        elif l.startswith("### "):
            out.append(f"<h3>{_inline(l[4:])}</h3>"); i += 1
        elif l.startswith("|"):
            bloco = []
            while i < n and linhas[i].startswith("|"):
                bloco.append(linhas[i]); i += 1
            out.append(_tabela(bloco))
        elif _IMG.match(l):
            bloco = []
            while i < n and _IMG.match(linhas[i]):
                bloco.append(linhas[i]); i += 1
            proxima = linhas[i] if i < n else None
            out.append(_imagens(bloco, proxima))
        elif l.startswith("> "):
            bloco = []
            while i < n and linhas[i].startswith("> "):
                bloco.append(linhas[i][2:]); i += 1
            out.append("<blockquote><p>" + _inline(" ".join(bloco)) + "</p></blockquote>")
        elif re.match(r"^\d+\.\s", l):
            bloco = []
            while i < n and re.match(r"^\d+\.\s", linhas[i]):
                bloco.append(linhas[i]); i += 1
            out.append(_lista(bloco, True))
        elif l.startswith("- "):
            bloco = []
            while i < n and linhas[i].startswith("- "):
                bloco.append(linhas[i]); i += 1
            out.append(_lista(bloco, False))
        elif re.match(r"^\*[^*].*\*$", l):             # legenda órfã (sem imagem antes)
            out.append(f"<p class=\"legenda\">{_inline(l.strip()[1:-1])}</p>"); i += 1
        else:
            bloco = []
            while i < n and linhas[i].strip() and not re.match(r"^(#|\||!\[|> |\d+\. |- )", linhas[i]) \
                    and not re.match(r"^\*[^*].*\*$", linhas[i]):
                bloco.append(linhas[i]); i += 1
            out.append("<p>" + _inline(" ".join(bloco)) + "</p>")
    return "\n".join(out)


def gerar_html() -> None:
    """Lê o Markdown, converte e grava relatorio.html com o CSS de página A4."""
    corpo = markdown_para_html(MARKDOWN.read_text(encoding="utf-8"))
    HTML.write_text(f"<!doctype html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
                    f"<title>Relatório técnico — Organizador de receitas médicas</title>"
                    f"<style>{CSS}</style></head><body>\n{corpo}\n</body></html>", encoding="utf-8")
    print(f"HTML: {HTML}")


def gerar_pdf() -> int:
    """Gera docs/relatorio.pdf com o Chrome headless e devolve o número de páginas."""
    PDF.parent.mkdir(exist_ok=True)
    if PDF.exists():
        PDF.unlink()
    r = subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={PDF}", HTML.resolve().as_uri()],
                       capture_output=True, text=True)
    if not PDF.exists():
        sys.exit(f"Chrome não gerou o PDF.\n{r.stderr[-800:]}")
    with pymupdf.open(PDF) as doc:
        paginas = doc.page_count
    print(f"PDF: {PDF} — {paginas} página(s)")
    return paginas


if __name__ == "__main__":
    gerar_html()
    total = gerar_pdf()
    if total < PAGINAS_MIN or total > PAGINAS_MAX:
        print(f"ATENÇÃO: fora da faixa de {PAGINAS_MIN} a {PAGINAS_MAX} páginas; ajuste o Markdown.")
