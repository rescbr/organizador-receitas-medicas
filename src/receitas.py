"""Extração de receitas médicas a partir de foto ou PDF (Trabalho Orientado).

Onde cada função se encaixa:
- extrair_receita: foto(s) da receita -> objeto Receita validado (única função do módulo que chama o modelo,
  sempre por src/cliente.py);
- paginas_pdf: receita em PDF -> imagens PNG, para alimentar extrair_receita;
- texto_canonico: Receita -> texto estável e legível, que vai para o índice de busca (src/indice.py).
"""
from pathlib import Path

import pymupdf

from src import uso
from src.cliente import chamar_modelo
from src.config import PASTA_DADOS
from src.esquemas import Receita
from src.midia import mensagem
from src.prompts import carregar

LADO_MAX = 1536     # lado maior da imagem enviada: foto de celular precisa de mais resolução que um cupom
MAX_TOKENS = 4000   # sobra para o raciocínio do provedor contar no limite sem cortar o JSON


def extrair_receita(imagens, prompt="receita_extracao_v3", modelo=None, info=None) -> Receita:
    """Extrai os medicamentos de uma lista de imagens (caminhos PNG/JPG) e devolve um Receita.

    prompt: nome do prompt em prompts/ (sem .md). modelo: None usa o padrão do provedor.
    info: dicionário opcional; recebe modelo, tok_entrada, tok_saida, latencia_s e custo_usd da chamada.
    """
    sistema, usuario = carregar(prompt)
    r = chamar_modelo(mensagem(usuario, imagens, lado_max=LADO_MAX), esquema=Receita, sistema=sistema,
                      max_tokens=MAX_TOKENS, modelo=modelo, etiqueta=f"receita:{prompt}")
    receita = r.conteudo
    # campo derivado: vale o que foi marcado em cada medicamento (o modelo às vezes diverge nos dois lugares)
    receita.para_revisao = any(m.para_revisao for m in receita.medicamentos)
    if info is not None:
        info.update(modelo=r.modelo, tok_entrada=r.tok_entrada, tok_saida=r.tok_saida, latencia_s=r.latencia,
                    custo_usd=uso.custo(r.provedor, r.tok_entrada, r.tok_saida, r.modelo))
    return receita


def paginas_pdf(caminho, pasta=None) -> list[Path]:
    """Renderiza cada página do PDF em PNG (~150 dpi) e devolve os caminhos, na ordem das páginas.

    pasta: onde salvar; por padrão dados/saidas/<nome_do_pdf>/ (pasta ignorada pelo Git).
    """
    caminho = Path(caminho)
    pasta = Path(pasta) if pasta else PASTA_DADOS / "saidas" / caminho.stem
    pasta.mkdir(parents=True, exist_ok=True)
    for antiga in pasta.glob("pagina_*.png"):        # remove páginas de uma execução anterior
        antiga.unlink()
    saidas = []
    with pymupdf.open(caminho) as doc:
        for i, pagina in enumerate(doc, start=1):
            destino = pasta / f"pagina_{i:02d}.png"
            pagina.get_pixmap(dpi=150).save(destino)
            saidas.append(destino)
    return saidas


def texto_canonico(receita: Receita, arquivo: str | None = None) -> str:
    """Texto estável e legível da receita (para indexar por busca).

    arquivo: nome do arquivo de origem; se informado, o texto começa com "Receita do arquivo X".
    """
    linhas = [f"Receita do arquivo {arquivo}"] if arquivo else []
    linhas.append("Data: " + (receita.data or "não consta"))
    for m in receita.medicamentos:
        linhas.append("")
        linhas.append(f"Medicamento: {m.nome}")
        linhas.append("  Dose: " + (m.dose or "não consta"))
        linhas.append("  Intervalo: " + (m.intervalo or "não consta"))
        linhas.append("  Duração: " + (m.duracao or "não consta"))
        if m.observacoes:
            linhas.append(f"  Observações: {m.observacoes}")
        linhas.append("  Situação: " + (f"para revisão: {m.motivo_revisao}" if m.para_revisao else "confirmado"))
    return "\n".join(linhas) + "\n"
