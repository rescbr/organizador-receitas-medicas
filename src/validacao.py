"""Regras de negócio: a terceira camada de validação (Encontro 2, bloco 2.1).

O esquema garante o formato; estas regras conferem se os valores fazem sentido juntos.
Uma nota com qualquer problema vai para revisão humana.
"""
from datetime import datetime
import re
import unicodedata

from src.esquemas import Medicamento, NotaFiscal, Receita

LIMITE_REVISAO = 5000.00     # acima deste valor, alguém confere mesmo que tudo pareça certo
TOLERANCIA = 0.05            # diferença aceitável entre o total e a soma dos itens (arredondamentos)


def conferir(nota: NotaFiscal) -> list[str]:
    """Devolve a lista de problemas encontrados; lista vazia = a nota pode seguir automaticamente."""
    problemas = []
    if not nota.emitente:
        problemas.append("emitente não encontrado")
    if nota.valor_total is None:
        problemas.append("total não encontrado")
    try:
        data = datetime.strptime(nota.data or "", "%d/%m/%Y")
        if data > datetime.now():
            problemas.append("data no futuro")
    except ValueError:
        problemas.append("data ausente ou inválida")
    valores = [i.valor for i in nota.itens if i.valor is not None]
    if nota.valor_total is not None and valores:
        # O total pode vir com desconto: soma dos itens - desconto deve bater com o total.
        esperado = sum(valores) - (nota.desconto or 0.0)
        if abs(esperado - nota.valor_total) > TOLERANCIA:
            problemas.append(f"total ({nota.valor_total:.2f}) diferente da soma dos itens menos o desconto "
                             f"({esperado:.2f})")
    if nota.valor_total is not None and nota.valor_total > LIMITE_REVISAO:
        problemas.append("valor alto: revisar")
    return problemas

# ---------------------------------------------------------------------------
# Trabalho Orientado · receitas médicas: alertas de conferência, nunca conduta médica
# ---------------------------------------------------------------------------

DOSE_MAX_MG = 2000.0        # acima disto, a dose de um comprimido é improvável: alguém confere


def _chave(nome):
    """Nome em minúsculas, sem acentos e com espaços únicos, para reconhecer medicamento repetido."""
    texto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", texto).strip()


def _dose_em_mg(dose):
    """Número de mg escrito na dose, ou None quando a dose não está em mg."""
    achado = re.search(r"([\d.,]+)\s*mg\b", dose or "", re.I)
    if not achado:
        return None
    try:
        return float(achado.group(1).replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _alertas_do_medicamento(m: Medicamento) -> list[str]:
    """Alertas de um medicamento, cada um repetindo o nome para a lista ficar legível sozinha."""
    alertas = []
    if m.intervalo is None or not m.intervalo.strip():
        alertas.append(f"{m.nome}: intervalo não consta na receita")
    if m.duracao is None or not m.duracao.strip():
        alertas.append(f"{m.nome}: duração não consta na receita")
    if m.dose is None or not m.dose.strip():
        alertas.append(f"{m.nome}: dose não consta na receita")
    else:
        mg = _dose_em_mg(m.dose)
        if mg is not None and (mg <= 0 or mg > DOSE_MAX_MG):
            alertas.append(f"{m.nome}: dose de {mg:g} mg fora da faixa plausível para comprimido; conferir")
    if m.para_revisao:
        motivo = f" ({m.motivo_revisao})" if m.motivo_revisao else ""
        alertas.append(f"{m.nome}: marcado para revisão pelo modelo{motivo}")
    return alertas


def conferir_receita(receita: Receita) -> list[str]:
    """Devolve os alertas de conferência da receita, em português; lista vazia = nada a conferir.

    Os alertas são só para alguém conferir: não são conduta médica.
    """
    if not receita.medicamentos:
        return ["nenhum medicamento encontrado na receita"]
    alertas = []
    for m in receita.medicamentos:
        alertas.extend(_alertas_do_medicamento(m))
    nomes = [_chave(m.nome) for m in receita.medicamentos]
    for nome in dict.fromkeys(nomes):
        vezes = nomes.count(nome)
        if vezes > 1:
            alertas.append(f"{nome}: medicamento repetido {vezes} vezes na mesma receita")
    return alertas
