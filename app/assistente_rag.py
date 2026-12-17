"""Assistente com RAG multimodal: perguntas sobre documentos, com fontes e figuras na tela (Encontro 4).

O que este assistente faz:
- responde com base nos documentos indexados, citando os trechos [1], [2];
- mostra as fontes (documento e página) e as figuras recuperadas ao lado da resposta;
- deixa escolher o modo de busca (léxica, semântica ou híbrida) e quantos trechos enviar (k);
- indexa os SEUS PDFs (aba "Meus documentos"), no índice 'meus', para o Trabalho Orientado.

A interface só orquestra: busca, contexto e resposta estão em src/rag.py.

Como rodar, a partir da pasta raiz do projeto (o índice 'manuais' é criado na primeira vez):
    python app/assistente_rag.py
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gradio as gr  # noqa: E402

from src.config import PASTA_DADOS  # noqa: E402
from src.contexto import ler_historico_gradio, montar_historico  # noqa: E402
from src.indice import Indice  # noqa: E402
from src.rag import indexar_pasta, responder_stream  # noqa: E402

PASTA_MEUS = PASTA_DADOS / "meus_documentos"
INDICES = {}                    # índices abertos (são só leitura durante a conversa: podem ser compartilhados)


def abrir(nome):
    """Abre o índice pedido; o de exemplo ('manuais') é criado na primeira vez."""
    if nome not in INDICES:
        if nome == "manuais":
            INDICES[nome], _ = indexar_pasta(PASTA_DADOS / "manuais", nome="manuais")
        else:
            INDICES[nome] = Indice(nome)
    return INDICES[nome]


def painel_fontes(resultados, info):
    linhas = [f"**[{i}]** {t.fonte()}  \n<small>{t.texto[:160].replace(chr(10), ' ')}...</small>"
              for i, (t, _) in enumerate(resultados, 1)]
    rodape = (f"\n\n<small>{info.get('tok_entrada', '?')} tokens de entrada · primeiro pedaço em "
              f"{info.get('ttft', 0):.1f} s · US$ {info.get('custo', 0):.5f}</small>") if info else ""
    return "\n\n".join(linhas) + rodape


def responder(mensagem, history, indice_nome, modo, k):
    """Chamada pelo Gradio a cada pergunta. Cada 'yield' atualiza: resposta, painel de fontes e galeria de figuras."""
    pergunta = (mensagem or "").strip()
    if not pergunta:
        raise gr.Error("Escreva uma pergunta.", title="Erro")
    indice = abrir(indice_nome)
    if len(indice) == 0:
        raise gr.Error(f"O índice '{indice_nome}' está vazio. Envie PDFs na aba 'Meus documentos'.", title="Índice vazio")
    # Memória curta: as 2 últimas trocas vão para o modelo. A BUSCA usa só a pergunta atual
    # (perguntas como "e no robô?" precisariam ser reescritas antes de buscar: veja os slides).
    historico = montar_historico(ler_historico_gradio(history), estrategia="janela", max_turnos=2)
    info = {}
    try:
        gerador, resultados = responder_stream(pergunta, indice, k=int(k), modo=modo, historico=historico, info=info)
        figuras = [(t.imagem, t.fonte()) for t, _ in resultados if t.tipo == "figura" and t.imagem]
        resposta = ""
        for pedaco in gerador:
            resposta += pedaco
            yield resposta, painel_fontes(resultados, None), figuras
    except RuntimeError as erro:
        raise gr.Error(f"O modelo não respondeu agora. {erro}", title="Erro")
    yield resposta, painel_fontes(resultados, info), figuras


def indexar_meus(arquivos, descrever, progresso=gr.Progress()):
    """Copia os PDFs enviados para dados/meus_documentos/ e reindexa o índice 'meus'."""
    if not arquivos:
        raise gr.Error("Envie pelo menos um PDF.", title="Erro")
    PASTA_MEUS.mkdir(parents=True, exist_ok=True)
    for a in arquivos:
        shutil.copy(a, PASTA_MEUS / Path(a).name)
    progresso(0.2, desc="Lendo e indexando (as figuras levam mais tempo)...")
    INDICES["meus"], trechos = indexar_pasta(PASTA_MEUS, nome="meus", descrever=descrever, reindexar=True, mostrar=False)
    tipos = {tp: sum(1 for t in trechos if t.tipo == tp) for tp in ("texto", "tabela", "figura")}
    return (f"Índice **meus**: {len(INDICES['meus'])} trechos de {len(list(PASTA_MEUS.glob('*.pdf')))} PDFs "
            f"({tipos['texto']} de texto, {tipos['tabela']} tabelas, {tipos['figura']} figuras"
            f"{'' if descrever else ', sem descrição'}). Escolha o índice 'meus' na aba Conversa.")


with gr.Blocks(title="Assistente com RAG") as demo:
    gr.Markdown("## Assistente com RAG multimodal\nPerguntas sobre documentos, com as fontes e as figuras ao lado. "
                "Os manuais de exemplo são da Vortina, uma marca fictícia.")
    with gr.Tab("Conversa"):
        with gr.Row():
            with gr.Column(scale=3):
                fontes = gr.Markdown(render=False)
                galeria = gr.Gallery(label="Figuras recuperadas", columns=2, height=260, object_fit="contain", render=False)
                gr.ChatInterface(
                    responder,
                    additional_inputs=[gr.Dropdown(["manuais", "meus"], value="manuais", label="Índice", render=False),
                                       gr.Radio(["lexica", "semantica", "hibrida"], value="hibrida", label="Busca", render=False),
                                       gr.Slider(1, 8, value=4, step=1, label="Trechos enviados (k)", render=False)],
                    additional_inputs_accordion=gr.Accordion("Configurações da busca", open=False, render=False),
                    additional_outputs=[fontes, galeria],
                    examples=[["O que significa o código E6 no ar-condicionado?"],
                              ["A luz laranja da cafeteira está piscando. O que isso quer dizer?"],
                              ["O aspirador fica rodando em círculos sem sair do lugar, o que faço?"],
                              ["Qual é o preço da cafeteira Aroma CA-200?"]],
                    api_name="perguntar",
                )
            with gr.Column(scale=2):
                gr.Markdown("### Fontes")
                fontes.render()
                galeria.render()
    with gr.Tab("Meus documentos"):
        gr.Markdown("Envie os PDFs do seu Trabalho Orientado (sem dados pessoais). Com a descrição de figuras "
                    "ligada, cada figura custa uma chamada ao modelo de visão.")
        arquivos = gr.File(file_types=[".pdf"], file_count="multiple", label="PDFs")
        descrever = gr.Checkbox(True, label="Descrever as figuras com o modelo de visão")
        botao = gr.Button("Indexar", variant="primary")
        status = gr.Markdown()
        botao.click(indexar_meus, [arquivos, descrever], status, api_name="indexar")


if __name__ == "__main__":
    demo.launch(theme=gr.themes.Soft(primary_hue="cyan"), allowed_paths=[str(PASTA_DADOS / "indice" / "figuras")])
