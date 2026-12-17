"""Preparação de mídia: imagem para data URL, mensagens com várias imagens, recorte, marcas e cupons de exemplo.

Encontro 2, blocos 2.1 (envio de imagens) e 2.4 (prompt visual, recorte e zoom).
Trabalho Orientado (Encontro 3): gerar_receita desenha receitas médicas fictícias, no mesmo formato de gerar_cupom.
"""
import base64
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def imagem_para_data_url(imagem, lado_max=1024, qualidade=85):
    """Recebe um caminho ou uma imagem PIL; reduz o lado maior para lado_max e devolve uma data URL JPEG em base64."""
    img = imagem if isinstance(imagem, Image.Image) else Image.open(imagem)
    img = img.convert("RGB")
    img.thumbnail((lado_max, lado_max))          # mantém a proporção; só reduz
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=qualidade)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def parte_imagem(imagem, lado_max=1024):
    return {"type": "image_url", "image_url": {"url": imagem_para_data_url(imagem, lado_max)}}


def parte_texto(texto):
    return {"type": "text", "text": texto}


def mensagem(texto, imagens=(), rotulos=None, lado_max=1024):
    """Monta o conteúdo multimodal com as imagens ANTES do texto e, se houver rótulos, um rótulo antes de cada imagem."""
    partes = []
    for i, img in enumerate(imagens):
        if rotulos:
            partes.append(parte_texto(f"{rotulos[i]}:"))
        partes.append(parte_imagem(img, lado_max))
    partes.append(parte_texto(texto))
    return partes


def recortar(imagem, caixa):
    """Recorta a região (x0, y0, x1, y1) da imagem original, em resolução cheia (recorte e zoom)."""
    img = imagem if isinstance(imagem, Image.Image) else Image.open(imagem)
    return img.crop(caixa)


def _fonte(tamanho, negrito=False):
    # Nomes que o sistema resolve pelo nome e, em seguida, caminhos comuns (macOS, Linux) com acentos do português:
    # a fonte padrão do Pillow não tem acentos (eles aparecem como quadradinhos nas imagens geradas).
    nomes = ["DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf", "arialbd.ttf" if negrito else "arial.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if negrito else "/System/Library/Fonts/Supplemental/Arial.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if negrito else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for nome in nomes:
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=tamanho)
    except TypeError:
        return ImageFont.load_default()


def marcar(imagem, caixas, cor="#E0362C"):
    """Prompt visual (Set-of-Mark): desenha caixas numeradas sobre a imagem. caixas = [(x0, y0, x1, y1), ...]."""
    img = (imagem if isinstance(imagem, Image.Image) else Image.open(imagem)).convert("RGB").copy()
    d = ImageDraw.Draw(img)
    f = _fonte(28, negrito=True)
    for n, (x0, y0, x1, y1) in enumerate(caixas, 1):
        d.rectangle((x0, y0, x1, y1), outline=cor, width=4)
        d.ellipse((x1 + 10, y0 - 4, x1 + 58, y0 + 44), fill=cor)
        d.text((x1 + 34, y0 + 20), str(n), fill="white", font=f, anchor="mm")
    return img


def gerar_cupom(emitente, data, itens, caminho=None, escala=1):
    """Desenha um cupom fiscal fictício e devolve (imagem, caixas de emitente, data e total, gabarito).

    itens = [("X-SALADA", 24.90), ...]. escala > 1 simula uma digitalização em alta resolução.
    Útil para testar o pipeline sem dados pessoais.
    """
    f, fb = _fonte(26 * escala), _fonte(26 * escala, negrito=True)
    linhas = [(emitente, fb), ("Rua das Flores, 100", f), ("CNPJ 00.000.000/0001-00", f), ("", f), (f"{data}  12:41", f), ("", f)]
    for desc, v in itens:
        linhas.append((f"1 {desc[:16]:<16} {v:>8.2f}".replace(".", ","), f))
    total = round(sum(v for _, v in itens), 2)
    linhas += [("", f), (f"TOTAL R$ {total:>12.2f}".replace(".", ","), fb)]
    img = Image.new("RGB", (600 * escala, (70 + 56 * len(linhas)) * escala), "white")
    d = ImageDraw.Draw(img)
    for i, (t, fonte) in enumerate(linhas):
        d.text((36 * escala, (34 + i * 56) * escala), t, fill="black", font=fonte)
    def caixa(i):
        return (26 * escala, (26 + i * 56) * escala, 520 * escala, (72 + i * 56) * escala)
    caixas = [caixa(0), caixa(4), caixa(len(linhas) - 1)]
    gabarito = {"emitente": emitente, "data": data, "valor_total": total}
    if caminho:
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        img.save(caminho)
    return img, caixas, gabarito


def gerar_receita(linhas, caminho=None, rasuradas=(), escala=1):
    """Desenha uma receita médica fictícia e devolve (imagem, caminho).

    linhas = ["RECEITA MÉDICA", "1. Losartana 50 mg ...", ...]; a primeira linha sai em negrito.
    rasuradas = índices (a partir de 0) das linhas cobertas por um bloco cinza, simulando rasura ou queima.
    Nenhum dado real entra aqui: serve para testar o assistente sem dados pessoais.
    """
    f, fb = _fonte(int(24 * escala)), _fonte(int(28 * escala), negrito=True)
    fontes = [fb if i == 0 else f for i in range(len(linhas))]
    largura = max(760 * escala, max(ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox((0, 0), t, font=fo)[2]
                                    for t, fo in zip(linhas, fontes)) + 72 * escala)   # cabe a linha mais longa
    img = Image.new("RGB", (int(largura), int((80 + 46 * len(linhas)) * escala)), "white")
    d = ImageDraw.Draw(img)
    for i, t in enumerate(linhas):
        d.text((36 * escala, (30 + i * 46) * escala), t, fill="black", font=fontes[i])
    for i in rasuradas:
        y = (26 + i * 46) * escala
        d.rectangle((30 * escala, y, largura - 30 * escala, y + 34 * escala), fill="#8a8a8a")
    if caminho:
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        img.save(caminho)
    return img, caminho
