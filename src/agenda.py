"""Agenda do dia a partir de uma receita (Trabalho Orientado).

Onde cada função se encaixa:
- intervalo_em_horas: texto do intervalo escrito na receita -> número de horas (ou None);
- montar_agenda: Receita -> lista de Horario ordenada por hora, sem nenhuma chamada ao modelo.
"""
import re
import unicodedata
from dataclasses import dataclass
from datetime import time, timedelta

from src.esquemas import Receita

DIA = timedelta(hours=24)

_PAR = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:/|em|a|ao)\s*(\d+(?:[.,]\d+)?)\s*(?:h\b|horas?\b)", re.I)
_UNICO = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:h\b|hr\b|horas?\b)", re.I)
_VEZES = re.compile(r"(\d+)\s*(?:x|vezes?|tomadas?)\s*(?:/|por|ao?|em)\s*dia", re.I)
_AO_DIA = re.compile(r"\d+\s*(?:cp|comp\w*|c[aá]ps\w*)\s*(?:ao|por|em|de|a)\s*dia", re.I)
_MOMENTO = re.compile(r"noite|manh[ãa]|tarde|jejum", re.I)


def _normalizar(texto):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", texto)).strip().lower()


def _inteiro(valor):
    try:
        horas = float(valor.replace(".", "").replace(",", ".")) if "," in valor else float(valor)
    except ValueError:
        return None
    horas = round(horas)
    return horas if 1 <= horas <= 48 else None


def intervalo_em_horas(texto: str | None) -> int | None:
    """Interpreta o intervalo escrito na receita e devolve as horas inteiras, ou None se não interpretável.

    Aceita "de 6 em 6 horas", "12/12 horas", "6h", "8 em 8 horas", "1x/dia" (= 24 h), "à noite" (= 24 h)
    e "até de 6 em 6 horas se dor" (= 6 h). O primeiro número de horas encontrado prevalece.
    """
    if not texto:
        return None
    t = _normalizar(texto)
    achado = _VEZES.search(t) or _AO_DIA.search(t)
    if achado:
        vezes = 1 if _AO_DIA.match(achado.group(0)) else int(achado.group(1))
        return round(24 / vezes) if 0 < vezes <= 24 and 24 % vezes == 0 else None
    achado = _PAR.search(t) or _UNICO.search(t)
    if achado:
        return _inteiro(achado.group(1))
    if _MOMENTO.search(t):
        return 24
    return None


@dataclass
class Horario:
    hora: time
    medicamento: str
    dose: str | None
    dia: int = 0       # 0 = dia da primeira dose; 1 = dia seguinte (horário depois de meia-noite)


def montar_agenda(receita: Receita, primeira_dose: time = time(8, 0)) -> list[Horario]:
    """Monta os horários do dia para os medicamentos com intervalo interpretável; devolve a lista ordenada por hora.

    Medicamento sem intervalo ou marcado para revisão não entra: agendar uma posologia duvidosa seria inseguro.
    Os horários saem de primeira_dose em intervalos fixos, até completar 24 h, sem chamar o modelo,
    em ordem cronológica a partir da primeira dose.
    """
    inicio = timedelta(hours=primeira_dose.hour, minutes=primeira_dose.minute)
    horarios = []
    for m in receita.medicamentos:
        if m.para_revisao:
            continue
        horas = intervalo_em_horas(m.intervalo)
        if not horas:
            continue
        decorrido = timedelta(0)
        while decorrido < DIA:
            total = inicio + decorrido                       # pode passar de meia-noite: vira o dia seguinte
            minutos, dia = total.seconds // 60, total.days
            horarios.append(Horario(time(minutos // 60, minutos % 60), m.nome, m.dose, dia))
            decorrido += timedelta(hours=horas)
    inicio_min = inicio.seconds // 60
    # ordem cronológica a partir da primeira dose: 08, 14, 20, 02 (dia seguinte)
    return sorted(horarios, key=lambda h: ((h.hora.hour * 60 + h.hora.minute - inicio_min) % 1440, h.medicamento))
