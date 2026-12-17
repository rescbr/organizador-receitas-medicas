"""Gera as receitas sintéticas de teste e o gabarito testes/esperado.json.

Onde se encaixa: é a etapa de preparação de dados do Trabalho Orientado (organizador de receitas).
Lê testes/casos.json, desenha cada caso com src.midia.gerar_receita em dados/exemplos/receitas/ e
une o esperado dos 12 sintéticos (casos.json) com o dos 2 reais (testes/reais.json) em esperado.json.
Não chama nenhum modelo: só prepara arquivos. Idempotente: rodar de novo gera os mesmos arquivos.

Como rodar, a partir da raiz do projeto:
    python testes/gerar_casos.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw  # noqa: E402

from src.midia import _fonte, gerar_receita  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
PASTA_TESTES = RAIZ / "testes"
PASTA_RECEITAS = RAIZ / "dados" / "exemplos" / "receitas"
ARQUIVO_CASOS = PASTA_TESTES / "casos.json"
ARQUIVO_REAIS = PASTA_TESTES / "reais.json"
ARQUIVO_ESPERADO = PASTA_TESTES / "esperado.json"
CAMPOS_MED = ["nome", "dose", "intervalo", "intervalo_horas", "duracao", "duracao_dias",
              "observacoes", "para_revisao", "motivo_revisao"]


def carregar(arquivo):
    """Lê um JSON UTF-8 e devolve o objeto."""
    return json.loads(arquivo.read_text(encoding="utf-8"))


def rasurar_texto(img, linhas, escala, linha, texto):
    """Cobre com o bloco cinza só a parte `texto` de uma linha (rasura parcial, ex.: só a dose).

    `linha` é o índice em `linhas`; `texto` precisa aparecer uma única vez nela. Devolve a imagem.
    """
    if linhas[linha].count(texto) != 1:
        raise ValueError(f"{texto!r} aparece {linhas[linha].count(texto)} vezes na linha {linha}")
    f = _fonte(24 * escala)
    d = ImageDraw.Draw(img)
    x = 36 * escala
    y = (30 + linha * 46) * escala
    antes = linhas[linha].split(texto)[0]
    x0 = x + d.textlength(antes, font=f)
    x1 = x0 + d.textlength(texto, font=f)
    d.rectangle((x0 - 2, (y - 4 * escala), (x1 + 2), (y + 30 * escala)), fill="#8a8a8a")
    return img


def desenhar_caso(caso):
    """Desenha um caso sintético e grava em dados/exemplos/receitas/<arquivo>. Devolve o caminho.

    rasuradas = linhas inteiras cobertas (parâmetro do gerar_receita).
    rasuras_parciais = [{"linha": i, "texto": "50 mg"}] cobre só um trecho da linha.
    escala fracionária (ex.: 0.8) não é aceita pelo gerar_receita (Image.new exige inteiro),
    então a receita é desenhada em escala 1 e reduzida com reamostragem, simulando resolução menor.
    """
    caminho = PASTA_RECEITAS / caso["arquivo"]
    escala = caso.get("escala", 1)
    img, _ = gerar_receita(caso["linhas"], None, rasuradas=tuple(caso.get("rasuradas", ())))
    for rasura in caso.get("rasuras_parciais", []):
        img = rasurar_texto(img, caso["linhas"], 1, rasura["linha"], rasura["texto"])
    if escala != 1:
        img = img.resize((round(img.width * escala), round(img.height * escala)), Image.LANCZOS)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    img.save(caminho)
    return caminho


def validar(caso):
    """Confere a forma de um caso (ids únicos, campos do esperado). Levanta ValueError se algo faltar."""
    esp = caso["esperado"]
    problemas = []
    if set(esp) != {"data", "medicamentos", "para_revisao"}:
        problemas.append("esperado precisa ter exatamente data, medicamentos e para_revisao")
    for m in esp["medicamentos"]:
        if list(m) != CAMPOS_MED:
            problemas.append(f"medicamento com campos errados: {list(m)}")
        if m["para_revisao"] != bool(m["motivo_revisao"]):
            problemas.append(f"{m['nome']}: para_revisao e motivo_revisao precisam ir juntos")
    if esp["para_revisao"] != any(m["para_revisao"] for m in esp["medicamentos"]):
        problemas.append("para_revisao geral precisa ser o OU dos medicamentos")
    if problemas:
        raise ValueError(f"caso {caso['id']}: " + "; ".join(problemas))


def main():
    """Gera os PNGs e esperado.json e imprime um resumo. Devolve 0."""
    casos = carregar(ARQUIVO_CASOS)["casos"]
    reais = carregar(ARQUIVO_REAIS)["casos"]
    ids = [c["id"] for c in casos + reais]
    if len(set(ids)) != len(ids):
        raise ValueError("ids repetidos")
    for real in reais:
        if not (PASTA_RECEITAS / real["arquivo"]).exists():
            raise FileNotFoundError(real["arquivo"])
        validar(real)

    gerados = []
    for caso in casos:
        validar(caso)
        gerados.append(desenhar_caso(caso).name)

    esperado = [{"id": c["id"], "nome": c["nome"], "arquivo": c["arquivo"], "origem": c.get("origem", "sintetico"),
                 "esperado": c["esperado"]}
                for c in casos + reais]
    esperado.sort(key=lambda c: c["id"])
    ARQUIVO_ESPERADO.write_text(json.dumps(esperado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    n_med = sum(len(c["esperado"]["medicamentos"]) for c in esperado)
    n_rev = sum(c["esperado"]["para_revisao"] for c in esperado)
    print(f"Casos no gabarito: {len(esperado)} ({len(casos)} sintéticos, {len(reais)} reais)")
    print(f"Arquivos gerados: {len(gerados)} em {PASTA_RECEITAS.relative_to(RAIZ)}/")
    print(f"Medicamentos esperados: {n_med}; receitas para revisão: {n_rev}")
    print(f"Gabarito gravado em {ARQUIVO_ESPERADO.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
