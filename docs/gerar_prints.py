"""Gera os prints do docs/prints/ para o relatório (Trabalho Orientado).

Sobe o app em app/organizador_receitas.py na porta 7863 (sem bloquear), abre o Chromium headless do Playwright
(1440 px de largura, página inteira), percorre as telas como um usuário e salva:

    06_inicio.png       tela inicial (aba "Ler receita" vazia)
    01_caso_real.png    receita_real_01: Tylenol em revisão, agenda e painel de revisão
    05_chat.png         aba "Conversar" com uma pergunta respondida sobre a receita lida
    03_revisao.png      receita de dose rasurada: painel de revisão
    02_caso_erro.png    API simulada fora do ar (a função de extração é trocada só neste processo): mensagem de erro
    04_acervo.png       aba "Acervo" com resposta, citações e fontes

Como rodar, a partir da pasta raiz do projeto (gasta poucas chamadas ao modelo):
    python docs/gerar_prints.py
"""
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from playwright.sync_api import sync_playwright  # noqa: E402

PASTA_PRINTS = RAIZ / "docs" / "prints"
RECEITAS = RAIZ / "dados" / "exemplos" / "receitas"
PORTA = 7863
ENDERECO = f"http://127.0.0.1:{PORTA}"          # endereço do app neste processo
LARGURA, ALTURA = 1440, 900
TEMPO_ESPERA = 150_000       # ms: uma leitura pode levar dezenas de segundos


def abrir_tela(pagina, nome):
    """Clica na aba pelo texto do botão de aba."""
    pagina.get_by_role("tab").filter(has_text=nome).first.click()


def enviar_arquivo(pagina, caminho):
    """Recarrega a página (campo de upload limpo) e põe o arquivo no campo da aba "Ler receita".

    O campo aceita vários arquivos e o navegador soma os envios; recarregar garante uma receita por leitura.
    Por isso a conversa (que usa a receita lida na sessão) é fotografada antes das outras leituras."""
    pagina.goto(ENDERECO, wait_until="load", timeout=60_000)
    pagina.wait_for_timeout(1500)
    pagina.locator('input[type="file"]').first.set_input_files(str(caminho))
    pagina.wait_for_timeout(1000)                    # deixa o upload terminar antes de clicar em "Ler receita"


def ler_e_esperar(pagina, texto):
    """Clica em 'Ler receita' e espera o status conter o texto pedido (sucesso ou erro)."""
    pagina.get_by_role("button", name="Ler receita", exact=True).click()
    try:
        pagina.get_by_text(texto, exact=False).first.wait_for(timeout=TEMPO_ESPERA)
    except Exception:
        print("  texto esperado não apareceu. Página:\n" + pagina.locator("body").inner_text()[:1500])
        raise
    # deixa a tabela terminar de desenhar e a miniatura da receita carregar no painel "Arquivo recebido"
    pagina.wait_for_function("() => [...document.images].some(i => i.naturalWidth > 300)", timeout=TEMPO_ESPERA)
    pagina.wait_for_timeout(1500)


def printar(pagina, nome):
    """Salva o print da página inteira e informa o caminho."""
    destino = PASTA_PRINTS / nome
    pagina.screenshot(path=str(destino), full_page=True)
    print(f"  print: {destino.relative_to(RAIZ)}")


def main():
    PASTA_PRINTS.mkdir(parents=True, exist_ok=True)
    app = importar_app()
    demo = app.demo
    demo.launch(server_name="127.0.0.1", server_port=PORTA, prevent_thread_lock=True, quiet=True,
                allowed_paths=[str(app.PASTA_DADOS / "exemplos"), str(app.PASTA_DADOS / "saidas")])
    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch()
            pagina = navegador.new_page(viewport={"width": LARGURA, "height": ALTURA}, device_scale_factor=1)
            pagina.goto(ENDERECO, wait_until="load", timeout=60_000)
            pagina.wait_for_timeout(1500)

            print("1. Tela inicial")
            printar(pagina, "06_inicio.png")

            print("2. Caso real: receita_real_01")
            enviar_arquivo(pagina, RECEITAS / "receita_real_01.jpg")
            ler_e_esperar(pagina, "Receita lida")
            pagina.get_by_text("Consumo desta leitura").click()       # abre o painel de consumo
            pagina.wait_for_timeout(500)
            printar(pagina, "01_caso_real.png")

            print("3. Conversa sobre a receita lida (mesma sessão do navegador)")
            abrir_tela(pagina, "Conversar")
            caixa = pagina.get_by_placeholder("Pergunte sobre a receita lida, por texto ou pelo microfone")
            caixa.fill("O que ficou para revisão humana e por quê?")
            caixa.press("Enter")
            pagina.get_by_text("mensagens reenviadas").first.wait_for(timeout=TEMPO_ESPERA)
            pagina.wait_for_timeout(1500)
            printar(pagina, "05_chat.png")

            print("4. Caso de revisão: dose rasurada")
            abrir_tela(pagina, "Ler receita")
            enviar_arquivo(pagina, RECEITAS / "receita_dose_rasurada.png")
            ler_e_esperar(pagina, "Receita lida")
            printar(pagina, "03_revisao.png")

            print("5. Caso de erro: API fora do ar (simulada neste processo, sem chamada)")
            original = app.extrair_receita
            app.extrair_receita = _fora_do_ar
            try:
                enviar_arquivo(pagina, RECEITAS / "receita_real_02.jpg")
                ler_e_esperar(pagina, "O modelo não respondeu agora")
                printar(pagina, "02_caso_erro.png")
            finally:
                app.extrair_receita = original
            time.sleep(1)

            print("6. Acervo")
            abrir_tela(pagina, "Acervo")
            pergunta = pagina.get_by_placeholder("Ex.: Qual receita tem um medicamento escrito à mão?")
            pergunta.fill("Qual receita tem um medicamento escrito à mão?")
            pergunta.press("Enter")
            pagina.get_by_text("página 1").first.wait_for(timeout=TEMPO_ESPERA)
            pagina.wait_for_timeout(1500)
            printar(pagina, "04_acervo.png")
            navegador.close()
    finally:
        demo.close()


def _fora_do_ar(*args, **kwargs):
    """Substitui a extração para simular a API fora do ar: mesma exceção que src/cliente.py levantaria."""
    raise RuntimeError("Nenhum provedor respondeu. Último erro: Connection error.")


def importar_app():
    """Importa o módulo do app (a interface é criada na importação, como nos outros apps do projeto)."""
    import importlib
    return importlib.import_module("app.organizador_receitas")


if __name__ == "__main__":
    main()
