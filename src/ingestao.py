"""Ingestão de documentos para o RAG (Encontro 4, bloco 4.1): PDF vira trechos com texto, tabelas e figuras.

O caminho de um PDF até o índice:
    PDF ──► páginas ──► texto de cada página  ──► dividir() ──► trechos de texto
                   ├──► tabelas (em Markdown) ──────────────► um trecho por tabela
                   └──► figuras (PNG)         ──► descrição pelo modelo (src/rag.py) ──► trecho de figura

Cada trecho guarda de onde veio (documento e página): é isso que permite citar a fonte na resposta.
Usa o PyMuPDF (pip install pymupdf).
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from src.config import PASTA_DADOS, RAIZ

PASTA_FIGURAS = PASTA_DADOS / "indice" / "figuras"
MIN_LADO_FIGURA = 150          # imagens menores que isso (ícones, logotipos) são ignoradas


@dataclass
class Trecho:
    """Um pedaço indexável de um documento, com a origem para a citação."""
    id: str
    texto: str
    documento: str
    pagina: int
    tipo: str = "texto"                   # texto, tabela ou figura
    imagem: str | None = None             # caminho do PNG, quando o trecho é uma figura
    extras: dict = field(default_factory=dict)

    def fonte(self):
        """Rótulo curto da origem, usado nas citações: 'manual_ar_brisa.pdf, p. 2 (figura)'."""
        sufixo = "" if self.tipo == "texto" else f" ({self.tipo})"
        return f"{self.documento}, p. {self.pagina}{sufixo}"


def _abrir(caminho):
    try:
        import pymupdf
    except ImportError as erro:
        raise RuntimeError("Para ler PDFs, instale o PyMuPDF: pip install pymupdf") from erro
    return pymupdf.open(str(caminho))


def _limpar(texto):
    """Junta as linhas quebradas pelo PDF e reduz espaços repetidos, mantendo as quebras de parágrafo."""
    texto = re.sub(r"-\n(\w)", r"\1", texto)                 # palavra hifenizada no fim da linha
    paragrafos = [" ".join(p.split()) for p in re.split(r"\n\s*\n", texto)]
    return "\n\n".join(p for p in paragrafos if p)


def dividir(texto, tamanho=800, sobreposicao=150):
    """Divide um texto em pedaços de até `tamanho` caracteres, com `sobreposicao` caracteres repetidos entre vizinhos.

    Tenta cortar em fim de frase, para não partir uma instrução no meio. A sobreposição garante que uma
    frase que caiu na fronteira apareça inteira em pelo menos um dos dois pedaços.
    """
    texto = " ".join(texto.split())
    if len(texto) <= tamanho:
        return [texto] if texto else []
    pedacos, inicio = [], 0
    while inicio < len(texto):
        fim = min(inicio + tamanho, len(texto))
        if fim < len(texto):
            corte = max(texto.rfind(". ", inicio, fim), texto.rfind("? ", inicio, fim), texto.rfind(": ", inicio, fim))
            if corte > inicio + tamanho // 2:              # só corta na frase se não encurtar demais o pedaço
                fim = corte + 1
        pedacos.append(texto[inicio:fim].strip())
        if fim >= len(texto):
            break
        proximo = fim - sobreposicao if sobreposicao else fim
        espaco = texto.find(" ", proximo, fim)             # começa a sobreposição numa palavra inteira
        inicio = max(espaco + 1 if (sobreposicao and espaco != -1) else proximo, inicio + 1)
    return pedacos


def ler_pdf(caminho, tamanho=800, sobreposicao=150, com_tabelas=True, com_figuras=True):
    """Lê um PDF e devolve a lista de Trechos: texto dividido por página, tabelas e figuras.

    As figuras são salvas como PNG em dados/indice/figuras/ e entram com texto vazio:
    a descrição é preenchida depois por src/rag.py (descrever_figuras), que chama o modelo de visão.
    """
    caminho = Path(caminho)
    doc = _abrir(caminho)
    trechos = []
    for n, pagina in enumerate(doc, 1):
        base = f"{caminho.stem}-p{n}"
        bruto = pagina.get_text()
        texto = _limpar(bruto)
        for i, pedaco in enumerate(dividir(texto, tamanho, sobreposicao)):
            trechos.append(Trecho(f"{base}-t{i}", pedaco, caminho.name, n, "texto"))
        if com_tabelas:
            try:
                tabelas = pagina.find_tables().tables
            except Exception:                              # versões antigas do PyMuPDF não têm find_tables
                tabelas = []
            for i, tab in enumerate(tabelas):
                md = tab.to_markdown().replace("<br>", " ").strip()
                trechos.append(Trecho(f"{base}-tab{i}", f"Tabela da página {n}:\n{md}", caminho.name, n, "tabela"))
        if com_figuras:
            PASTA_FIGURAS.mkdir(parents=True, exist_ok=True)
            for i, info in enumerate(pagina.get_images(full=True)):
                largura, altura = info[2], info[3]
                if min(largura, altura) < MIN_LADO_FIGURA:
                    continue
                destino = PASTA_FIGURAS / f"{base}-fig{i}.png"
                if not destino.exists():
                    import pymupdf
                    pix = pymupdf.Pixmap(doc, info[0])
                    if pix.n - pix.alpha >= 4:                 # CMYK: converte para RGB antes de salvar
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    pix.save(str(destino))
                legenda = _legenda(bruto, i)
                imagem = os.path.relpath(destino, RAIZ)          # caminho relativo à raiz do projeto
                trechos.append(Trecho(f"{base}-fig{i}", "", caminho.name, n, "figura", imagem, {"legenda": legenda}))
    return trechos


def _legenda(texto_pagina, indice):
    """Procura no texto da página uma linha 'Figura N: ...' para acompanhar a figura (pode não existir)."""
    legendas = [x.strip() for x in re.findall(r"(Figura \d+[:.][^\n]*)", texto_pagina)]
    return legendas[indice] if indice < len(legendas) else ""


def ler_pasta(pasta, **opcoes):
    """Lê todos os PDFs de uma pasta. Devolve a lista de Trechos de todos os documentos."""
    trechos = []
    for pdf in sorted(Path(pasta).glob("*.pdf")):
        trechos += ler_pdf(pdf, **opcoes)
    return trechos
