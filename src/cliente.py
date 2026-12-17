"""Cliente de LLM: a única porta de saída para os provedores (Encontros 2 e 3).

Reúne o que uma chamada em produção precisa:
- retentativa só para erros temporários, com backoff exponencial e jitter;
- respeito ao cabeçalho retry-after;
- timeout em toda chamada;
- provedor reserva;
- cache de respostas;
- saída estruturada (JSON Schema a partir de uma classe Pydantic), com descida de nível se o provedor recusar;
- registro de uso (tokens, latência e custo) em logs/uso.csv.

Encontro 3 acrescenta:
- historico: as mensagens anteriores da conversa (a API não guarda nada entre chamadas);
- chamar_modelo_stream: a resposta chega em pedaços, para a interface mostrar enquanto o modelo escreve;
- transcrever: áudio para texto (Whisper), pelo mesmo cliente.
"""
import hashlib
import json
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI
from pydantic import ValidationError

from src import uso
from src.config import FORMATO_JSON_OBJECT, LIMITE_SAIDA_MODELO, PROVEDOR, PROVEDORES, ler_chave

REPETIR = {408, 429, 500, 502, 503, 504}        # erros temporários: vale tentar de novo
CACHE = {}

# Um cliente por provedor com chave cadastrada; ORDEM = principal primeiro, depois as reservas
clientes = {nome: OpenAI(api_key=ler_chave(cfg["chave"]), base_url=cfg["base_url"])
            for nome, cfg in PROVEDORES.items() if ler_chave(cfg["chave"])}
ORDEM = [PROVEDOR] + [p for p in clientes if p != PROVEDOR] if PROVEDOR in clientes else list(clientes)


@dataclass
class Resposta:
    conteudo: object          # texto ou objeto Pydantic
    tok_entrada: int
    tok_saida: int
    provedor: str
    modelo: str
    latencia: float
    do_cache: bool = False
    bruto: str = ""            # texto exatamente como o modelo devolveu, antes da validação


def _codigo(erro):
    return getattr(erro, "status_code", None)


def _retry_after(erro):
    """Segundos indicados pelo provedor no cabeçalho retry-after, se houver."""
    try:
        return float(erro.response.headers.get("retry-after"))
    except Exception:
        return None


def _espera(erro, tentativa, base=1.0):
    """retry-after tem prioridade; senão, sorteio entre 0 e base × 2^tentativa (full jitter)."""
    ra = _retry_after(erro)
    return ra if ra is not None else random.uniform(0, base * 2 ** tentativa)


def _fechar_json(texto):
    """Tenta fechar um JSON que o modelo deixou aberto (ex.: parou depois de um ']' e encheu o resto de espaços).

    Devolve o texto com as chaves e colchetes que faltavam, ou None se o corte ficou no meio de um valor.
    """
    t = (texto or "").rstrip()
    if not t or t[-1] in "{[,:":
        return None
    abertos, dentro, escapando = [], False, False
    for ch in t:
        if dentro:
            if escapando:
                escapando = False
            elif ch == "\\":
                escapando = True
            elif ch == '"':
                dentro = False
        elif ch == '"':
            dentro = True
        elif ch in "{[":
            abertos.append(ch)
        elif ch in "}]":
            if abertos:
                abertos.pop()
    return t + "".join({"{": "}", "[": "]"}[c] for c in reversed(abertos)) if abertos else None


def _extrair_json(texto):
    """Lê JSON mesmo quando o modelo o envolve em texto ou em blocos de código."""
    try:
        return json.loads(texto)
    except Exception:
        achado = re.search(r"\{.*\}", texto or "", re.S)
        if not achado:
            raise
        try:
            return json.loads(achado.group(0))
        except ValueError:
            fechado = _fechar_json(achado.group(0))
            if fechado is None:
                raise
            return json.loads(fechado)


def _formatos(esquema, modelo=""):
    """Níveis de saída estruturada, do mais forte ao mais fraco (slide 'Três níveis de garantia').

    Modelo cujo nome começa por um dos prefixos de FORMATO_JSON_OBJECT (config.py) entra logo no json_object,
    com o esquema escrito no prompt. Motivo medido em 16/12/2026 no Vertex: no json_schema, o DeepSeek V4.1
    Flash às vezes não fecha o objeto e preenche o resto com espaços até o limite de tokens (finish_reason
    'length', 6000 tokens para um JSON de ~200); no json_object isso não ocorreu em 28 de 28 chamadas.
    """
    if esquema is None:
        return [None]
    com_esquema = {"type": "json_schema", "json_schema": {"name": esquema.__name__, "schema": esquema.model_json_schema()}}
    niveis = [com_esquema, {"type": "json_object"}, None]
    if modelo.startswith(FORMATO_JSON_OBJECT):
        niveis[0], niveis[1] = niveis[1], niveis[0]
    return niveis


def _resumo_erros(erro):
    """Erros de validação em poucas linhas, no formato campo: mensagem (vão de volta para o modelo)."""
    if isinstance(erro, ValidationError):
        return "; ".join(f"{'.'.join(str(x) for x in e['loc']) or 'raiz'}: {e['msg']}" for e in erro.errors()[:8])
    return f"JSON inválido ({erro})"


def _com_esquema(mensagens, esquema):
    """Nos níveis 2 e 3 o provedor não recebe o JSON Schema: então o esquema vai escrito no prompt.

    Sem isso, o modelo só "adivinha" as chaves pelo texto do pedido e pode devolver valores de exemplo
    (como "data": "data-nota-fiscal") ou listas vazias. No nível 2 (json_object), alguns provedores
    também exigem a palavra JSON nas mensagens.
    """
    regra = ("Responda somente com um objeto JSON válido, sem texto antes ou depois, que siga este JSON Schema "
             "(use os valores lidos no documento, nunca textos de exemplo; null quando não encontrar):\n"
             + json.dumps(esquema.model_json_schema(), ensure_ascii=False))
    if mensagens and mensagens[0]["role"] == "system":
        return [{"role": "system", "content": mensagens[0]["content"] + "\n\n" + regra}] + mensagens[1:]
    return [{"role": "system", "content": regra}] + mensagens


def _mensagens(conteudo, sistema=None, historico=None):
    """Monta a lista enviada à API: sistema, depois o histórico da conversa, depois a pergunta nova."""
    return (([{"role": "system", "content": sistema}] if sistema else [])
            + list(historico or [])
            + [{"role": "user", "content": conteudo}])


def _nome_modelo(prov, modelo):
    """Nome do modelo enviado ao provedor: o padrão do provedor ou, quando informado, um modelo de comparação.

    No endpoint OpenAI-compatível do Vertex o modelo de comparação precisa do prefixo do publicador
    (ex.: 'deepseek-ai/deepseek-v4.1-flash-1017-maas'); sem ele a chamada devolve 400 "Malformed publisher model".
    """
    if not modelo:
        return PROVEDORES[prov]["modelo"]
    if prov == "gemini" and modelo.startswith("deepseek-"):
        return "deepseek-ai/" + modelo
    return modelo


def chamar_modelo(conteudo, esquema=None, sistema=None, historico=None, max_tokens=600, tentativas=4,
                  usar_cache=True, etiqueta="", timeout=60, max_correcoes=2, modelo=None):
    """Envia uma mensagem (texto ou lista com texto e imagens) e devolve um objeto Resposta.

    conteudo:  texto, ou lista de partes {"type": "text"|"image_url", ...}
    esquema:   classe Pydantic; se informada, a resposta volta como objeto validado
    sistema:   instruções fixas da aplicação (mensagem de sistema)
    historico: mensagens anteriores [{"role": "user"|"assistant", "content": ...}], já recortadas
               pela estratégia de memória (src/contexto.py)
    max_correcoes: quantas vezes devolver ao modelo uma resposta fora do esquema, pedindo a correção
    modelo:   nome de um modelo de comparação (ex.: MODELO_COMPARACAO do Trabalho Orientado); None usa o
              modelo padrão do provedor principal. Um modelo informado só é chamado no provedor principal,
              porque as reservas normalmente não o oferecem.
    """
    if not clientes:
        raise RuntimeError("Nenhuma chave encontrada. Copie .env.example para .env e preencha GROQ_API_KEY ou GEMINI_API_KEY.")
    mensagens = _mensagens(conteudo, sistema, historico)

    # 1. Cache: mesmo pedido -> mesma impressão digital (hash) -> resposta guardada
    chave_cache = hashlib.sha256(json.dumps([mensagens, esquema.__name__ if esquema else None, modelo]).encode()).hexdigest()
    if usar_cache and chave_cache in CACHE:
        r = CACHE[chave_cache]
        return Resposta(r.conteudo, r.tok_entrada, r.tok_saida, r.provedor, r.modelo, 0.0, do_cache=True, bruto=r.bruto)

    ultimo_erro = None
    for prov in (ORDEM[:1] if modelo else ORDEM):              # 2. principal, depois reservas
        nome_modelo = _nome_modelo(prov, modelo)
        formatos = _formatos(esquema, nome_modelo)
        # nível inicial: json_schema quando o modelo o aceita bem; senão o primeiro nível disponível
        nivel = next((i for i, f in enumerate(formatos) if f and f["type"] == "json_schema"), 0)
        correcoes = 0
        repeticoes_sintaxe = 0
        t = 0
        while t < tentativas:                                  # 3. tentativas para erros temporários
            # só o json_schema entrega o esquema ao provedor; nos outros níveis ele vai escrito no prompt
            com_esquema_no_prompt = esquema is not None and not (formatos[nivel] or {}).get("type") == "json_schema"
            msgs = _com_esquema(mensagens, esquema) if com_esquema_no_prompt else mensagens
            args = dict(model=nome_modelo, messages=msgs, max_tokens=_limite(prov, max_tokens, nome_modelo), timeout=timeout)
            if formatos[nivel] is not None:
                args["response_format"] = formatos[nivel]
            inicio = time.time()
            try:
                r = clientes[prov].chat.completions.create(**args)
            except Exception as erro:
                ultimo_erro = erro
                cod = _codigo(erro)
                if cod == 400 and esquema is not None and nivel < len(formatos) - 1:
                    nivel += 1                                 # 4. provedor recusou o formato: desce um nível
                    print(f"[{prov}] formato não aceito; tentando nível de saída {nivel + 1}")
                    continue
                if cod in REPETIR and t < tentativas - 1:
                    espera = _espera(erro, t)
                    print(f"[{prov}] erro {cod}; nova tentativa em {espera:.1f} s")
                    uso.registrar(prov, nome_modelo, 0, 0, time.time() - inicio, status=f"erro {cod}", etiqueta=etiqueta)
                    time.sleep(espera)
                    t += 1
                    continue
                print(f"[{prov}] erro {cod or type(erro).__name__}: passando para o próximo provedor")
                uso.registrar(prov, nome_modelo, 0, 0, time.time() - inicio, status=f"erro {cod}", etiqueta=etiqueta)
                break
            latencia = time.time() - inicio
            texto = r.choices[0].message.content
            tok_in, tok_out = r.usage.prompt_tokens, r.usage.completion_tokens
            uso.registrar(prov, nome_modelo, tok_in, tok_out, latencia, etiqueta=etiqueta)   # 5. registro de uso
            try:
                saida = esquema.model_validate(_extrair_json(texto)) if esquema else texto   # 6. validação Pydantic
            except (ValidationError, ValueError) as erro:
                # 7a. JSON que não fechou: não vale devolver ao modelo a própria resposta (ele costuma repetir o
                #     travamento); repete a mesma pergunta, até 2 vezes.
                if not isinstance(erro, ValidationError) and repeticoes_sintaxe < max_correcoes:
                    repeticoes_sintaxe += 1
                    print(f"[{prov}] JSON interrompido; repetindo a mesma pergunta ({repeticoes_sintaxe}/{max_correcoes})")
                    continue
                # 7b. Autocorreção: devolve ao modelo a própria resposta e os erros, e pede o JSON corrigido.
                #    É o que frameworks como o Pydantic AI fazem com retries (Encontro 4).
                if correcoes >= max_correcoes:
                    raise
                correcoes += 1
                print(f"[{prov}] resposta fora do esquema; pedindo correção ({correcoes}/{max_correcoes})")
                mensagens = mensagens + [
                    {"role": "assistant", "content": (texto or "").strip()},
                    {"role": "user", "content": "A resposta acima não segue o esquema. Erros: " + _resumo_erros(erro)
                     + "\nResponda de novo, somente com o objeto JSON corrigido, usando exatamente as chaves do esquema "
                       "e os valores lidos no documento."}]
                continue
            resp = Resposta(saida, tok_in, tok_out, prov, nome_modelo, latencia, bruto=texto)
            CACHE[chave_cache] = resp
            return resp
    raise RuntimeError(f"Nenhum provedor respondeu. Último erro: {ultimo_erro}")


# ---------------------------------------------------------------------------
# Encontro 3 · streaming: a resposta chega em pedaços
# ---------------------------------------------------------------------------

def _uso_do_pedaco(pedaco):
    """Tokens informados no último pedaço do stream. OpenAI e Gemini usam 'usage'; o Groq também usa 'x_groq.usage'."""
    u = getattr(pedaco, "usage", None)
    if u is None:
        extra = getattr(pedaco, "x_groq", None)
        u = extra.get("usage") if isinstance(extra, dict) else getattr(extra, "usage", None)
    if u is None:
        return None
    ler = (lambda k: u.get(k)) if isinstance(u, dict) else (lambda k: getattr(u, k, None))
    return ler("prompt_tokens"), ler("completion_tokens")


def _limite(prov, max_tokens, modelo=""):
    """Limite real de saída enviado ao provedor: o pedido da chamada mais a reserva de raciocínio do provedor.

    Quando o modelo tem teto próprio em LIMITE_SAIDA_MODELO (config.py), vale o menor dos dois.
    """
    limite = max_tokens + PROVEDORES[prov].get("reserva_tokens", 0)
    for prefixo, teto in LIMITE_SAIDA_MODELO.items():
        if modelo.startswith(prefixo):
            limite = min(limite, teto)
    return limite


def chamar_modelo_stream(conteudo, sistema=None, historico=None, max_tokens=800, tentativas=3,
                         etiqueta="", timeout=60, info=None):
    """Igual a chamar_modelo, mas devolve um gerador: cada 'yield' é um pedaço novo do texto.

    Uso:
        for pedaco in chamar_modelo_stream("Explique streaming"):
            print(pedaco, end="", flush=True)

    info: dicionário opcional; ao final recebe provedor, modelo, tokens, latência e tempo até o primeiro pedaço.
    Retentativa e troca de provedor só acontecem ANTES do primeiro pedaço: depois que o texto começou
    a aparecer na tela, recomeçar em outro provedor confundiria o usuário.
    """
    if not clientes:
        raise RuntimeError("Nenhuma chave encontrada. Copie .env.example para .env e preencha GROQ_API_KEY ou GEMINI_API_KEY.")
    mensagens = _mensagens(conteudo, sistema, historico)
    info = info if info is not None else {}
    ultimo_erro = None
    for prov in ORDEM:
        modelo = PROVEDORES[prov]["modelo"]
        pedir_uso = True                                       # stream_options: pede os tokens no último pedaço
        t = 0
        while t < tentativas:
            args = dict(model=modelo, messages=mensagens, max_tokens=_limite(prov, max_tokens), timeout=timeout, stream=True)
            if pedir_uso:
                args["stream_options"] = {"include_usage": True}
            inicio = time.time()
            try:
                stream = clientes[prov].chat.completions.create(**args)
            except Exception as erro:
                ultimo_erro = erro
                cod = _codigo(erro)
                if cod == 400 and pedir_uso:
                    pedir_uso = False                          # provedor não aceita stream_options: tenta sem
                    continue
                if cod in REPETIR and t < tentativas - 1:
                    espera = _espera(erro, t)
                    print(f"[{prov}] erro {cod}; nova tentativa em {espera:.1f} s")
                    time.sleep(espera)
                    t += 1
                    continue
                print(f"[{prov}] erro {cod or type(erro).__name__}: passando para o próximo provedor")
                uso.registrar(prov, modelo, 0, 0, time.time() - inicio, status=f"erro {cod}", etiqueta=etiqueta)
                break

            texto, primeiro, tokens = "", None, None
            for pedaco in stream:
                if pedaco.choices:
                    delta = pedaco.choices[0].delta.content or ""
                    if delta:
                        if primeiro is None:
                            primeiro = time.time() - inicio    # TTFT: tempo até o primeiro pedaço
                        texto += delta
                        yield delta
                tokens = _uso_do_pedaco(pedaco) or tokens
            latencia = time.time() - inicio
            status = "ok"
            if not tokens or tokens[0] is None:                # sem contagem do provedor: estimativa grosseira
                tokens = (_estimar(mensagens), max(1, len(texto) // 4))
                status = "ok (tokens estimados)"
            uso.registrar(prov, modelo, tokens[0], tokens[1], latencia, status=status, etiqueta=etiqueta)
            info.update(provedor=prov, modelo=modelo, tok_entrada=tokens[0], tok_saida=tokens[1],
                        latencia=latencia, ttft=primeiro or latencia, custo=uso.custo(prov, *tokens), texto=texto)
            return
    raise RuntimeError(f"Nenhum provedor respondeu. Último erro: {ultimo_erro}")


def _estimar(mensagens):
    """Estimativa grosseira de tokens de entrada: cerca de 4 caracteres por token e 258 por imagem."""
    from src.contexto import estimar_tokens
    return estimar_tokens(mensagens)


# ---------------------------------------------------------------------------
# Encontro 3 · áudio para texto (reconhecimento de fala)
# ---------------------------------------------------------------------------

def transcrever(caminho, idioma="pt", etiqueta="stt", timeout=120):
    """Transcreve um arquivo de áudio (mp3, wav, m4a, ogg, webm...) e devolve o texto.

    Usa o primeiro provedor da ORDEM que tenha modelo de transcrição (no config, campo 'stt').
    Com um modelo Whisper (Groq/OpenAI), o endpoint é outro (/audio/transcriptions) e o arquivo vai como
    upload. Com stt = "gemini-multimodal" (customização deste projeto: Gemini pelo Vertex AI, sem chave do
    Groq), o áudio vai inline na mensagem e o próprio modelo devolve a transcrição.
    """
    candidatos = [p for p in ORDEM if PROVEDORES[p].get("stt")]
    if not candidatos:
        raise RuntimeError("Transcrição precisa do Gemini (Vertex AI) ou de uma chave do Groq/OpenAI no .env.")
    ultimo_erro = None
    for prov in candidatos:
        modelo = PROVEDORES[prov]["stt"]
        inicio = time.time()
        try:
            if modelo == "gemini-multimodal":
                texto, tokens = _transcrever_multimodal(prov, caminho, idioma, timeout)
            else:
                with open(caminho, "rb") as f:
                    r = clientes[prov].audio.transcriptions.create(model=modelo, file=(Path(caminho).name, f.read()),
                                                                   language=idioma, timeout=timeout)
                texto = getattr(r, "text", None) or (r if isinstance(r, str) else "")
                tokens = (0, 0)                 # Whisper: cobrado por tempo de áudio, não por token
        except Exception as erro:
            ultimo_erro = erro
            print(f"[{prov}] transcrição falhou: {_codigo(erro) or type(erro).__name__}")
            uso.registrar(prov, modelo, 0, 0, time.time() - inicio, status=f"erro {_codigo(erro)}", etiqueta=etiqueta)
            continue
        uso.registrar(prov, PROVEDORES[prov]["modelo"] if modelo == "gemini-multimodal" else modelo,
                      *tokens, time.time() - inicio, etiqueta=etiqueta,
                      segundos_audio=None if tokens[0] else _duracao(caminho))
        return texto.strip()
    raise RuntimeError(f"Não foi possível transcrever o áudio. Último erro: {ultimo_erro}")


_TIPOS_AUDIO = {".wav": "audio/wav", ".mp3": "audio/mp3", ".aiff": "audio/aiff", ".aac": "audio/aac",
                ".ogg": "audio/ogg", ".oga": "audio/ogg", ".flac": "audio/flac", ".webm": "audio/webm"}


def _transcrever_multimodal(prov, caminho, idioma, timeout):
    """Transcreve enviando o áudio inline para o modelo multimodal do provedor; devolve (texto, tokens entrada/saída).

    É a mesma porta de saída das outras chamadas (clientes[prov]), só muda a parte da mensagem:
    {"type": "input_audio"} com o arquivo em base64. O custo é por token, informado pelo provedor.
    """
    import base64
    tipo = _TIPOS_AUDIO.get(Path(caminho).suffix.lower(), "audio/wav")
    with open(caminho, "rb") as f:
        dados = base64.b64encode(f.read()).decode()
    r = clientes[prov].chat.completions.create(
        model=PROVEDORES[prov]["modelo"], timeout=timeout, max_tokens=_limite(prov, 1000),
        messages=[{"role": "system", "content": "Transcreva literalmente a fala deste áudio, no idioma original "
                                                 f"({idioma}). Devolva só o texto transcrito, sem comentários."},
                  {"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": dados, "format": tipo}}]}])
    tokens = (r.usage.prompt_tokens, r.usage.completion_tokens) if r.usage else (0, 0)
    return r.choices[0].message.content or "", tokens


def _duracao(caminho):
    """Duração do áudio em segundos, quando dá para ler sem bibliotecas extras (WAV); senão None."""
    try:
        import wave
        with wave.open(str(caminho)) as w:
            return w.getnframes() / w.getframerate()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Encontro 4 · embeddings por API (o caminho "gemini" de src/embeddings.py)
# ---------------------------------------------------------------------------

def embeddings_api(textos, modelo, provedor="gemini", tentativas=4, etiqueta="embeddings", timeout=60):
    """Pede ao provedor os vetores de uma lista de textos (endpoint /embeddings). Devolve uma lista de listas.

    Mesmo cliente, mesma retentativa com backoff, mesmo registro de uso: embeddings também custam tokens
    e também batem no limite de requisições do plano gratuito.
    """
    if provedor not in clientes:
        raise RuntimeError(f"Embeddings por API precisam da chave do provedor '{provedor}' no .env. "
                           "Ou use EMBEDDINGS=local, que roda no seu computador.")
    for t in range(tentativas):
        inicio = time.time()
        try:
            r = clientes[provedor].embeddings.create(model=modelo, input=list(textos), timeout=timeout)
        except Exception as erro:
            cod = _codigo(erro)
            if cod in REPETIR and t < tentativas - 1:
                espera = _espera(erro, t)
                print(f"[{provedor}] embeddings: erro {cod}; nova tentativa em {espera:.1f} s")
                time.sleep(espera)
                continue
            uso.registrar(provedor, modelo, 0, 0, time.time() - inicio, status=f"erro {cod}", etiqueta=etiqueta)
            raise
        tokens = getattr(getattr(r, "usage", None), "prompt_tokens", None) or sum(len(x) // 4 for x in textos)
        uso.registrar(provedor, modelo, tokens, 0, time.time() - inicio, etiqueta=etiqueta)
        return [d.embedding for d in r.data]
