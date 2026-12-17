"""Configuração do projeto: provedores, modelos e leitura das chaves.

Nunca escreva uma chave de API neste arquivo. As chaves ficam no arquivo .env
(que não vai para o GitHub) ou, no Colab, nos Secrets.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]      # pasta raiz do projeto
load_dotenv(RAIZ / ".env")                      # lê o .env, se existir

# Provedor principal; os outros com chave cadastrada viram reserva
PROVEDOR = os.getenv("PROVEDOR", "groq")

# Todos aceitam o formato da API de chat da OpenAI: muda o endereço, o modelo e a chave.
# Os nomes de modelos mudam com frequência; se der "model not found", confira a documentação.

# Vertex AI (Trabalho Orientado): o id do projeto GCP vem do .env (VERTEX_PROJECT_ID), nunca do código.
# Sem ele, o endpoint do Gemini fica inválido: o README explica como obter o id.
PROJETO_VERTEX = os.getenv("VERTEX_PROJECT_ID", "")

# Modelo de comparação do Trabalho Orientado (mesmo endpoint do Vertex, aceita texto e imagem).
# Troque aqui para comparar com outra versão e rode de novo testes/avaliar_extracao.py.
MODELO_COMPARACAO = os.getenv("MODELO_COMPARACAO", "deepseek-v4.1-flash-1017-maas")

# Saída estruturada: modelos (pelo nome enviado ao provedor) que começam em json_object, com o esquema escrito no
# prompt, em vez de json_schema. Medido em 16/12/2026 no Vertex: no json_schema o DeepSeek V4.1 Flash às vezes não
# fecha o objeto e preenche com espaços até o limite de tokens (finish_reason 'length'); em 28 chamadas com
# json_object isso não aconteceu. Trocar exige rodar de novo testes/avaliar_extracao.py.
FORMATO_JSON_OBJECT = ("deepseek-ai/",)

# Teto de tokens de saída por modelo (nome enviado ao provedor): o DeepSeek não gasta tokens de raciocínio e um
# JSON de receita fica em ~700; como uma resposta travada é preenchida com espaços até o limite, o teto baixo
# torna a falha mais rápida e mais barata. Os modelos sem cotação aqui usam o limite da chamada mais a reserva.
LIMITE_SAIDA_MODELO = {"deepseek-ai/": 1500}

PROVEDORES = {
    "groq": {"base_url": "https://api.groq.com/openai/v1", "chave": "GROQ_API_KEY",
             "modelo": "qwen/qwen3.8-27b", "max_imagens": 3, "stt": "whisper-large-v3-turbo"},
    # Customização deste projeto: Gemini pelo Vertex AI (endpoint OpenAI-compatível, modelo com prefixo google/).
    # A autenticação é o token do gcloud (ver _token_vertex), não uma chave de API.
    "gemini": {"base_url": f"https://aiplatform.googleapis.com/v1/projects/{PROJETO_VERTEX}/locations/global/endpoints/openapi",
               "chave": "GEMINI_API_KEY",
               "modelo": "google/gemini-3.8-flash", "max_imagens": 10,
               "stt": "gemini-multimodal",   # transcrição: áudio inline no próprio Gemini (sem chave do Groq)
               # No Vertex, os tokens de raciocínio do modelo contam dentro do max_tokens e cortam a resposta
               # visível (finish_reason=length). Esta reserva é somada ao limite pedido por cada chamada.
               "reserva_tokens": 2000},
    "openai": {"base_url": None, "chave": "OPENAI_API_KEY",
               "modelo": "gpt-4o-mini", "max_imagens": 10, "stt": "gpt-4o-mini-transcribe"},
}

# Preços de referência em US$ por milhão de tokens (entrada, saída), plano pago, nov. 2026.
# Confira a página de preços do provedor antes de usar em uma estimativa real.
PRECOS = {"groq": (0.80, 4.00), "gemini": (0.75, 3.75), "openai": (0.15, 0.60)}

# Model card do Gemini 3.8 Flash: 0,75 / 3,75 valem só até 31/12/2026; a partir de 01/01/2027 passa a 1,50 / 7,50.
# PRECOS continua com o valor vigente; use PRECOS_2027 nas estimativas para 2027 em diante.
PRECOS_2027 = {"gemini": (1.50, 7.50)}

# Embeddings (Encontro 4): preço por milhão de tokens de entrada. Modelos locais custam zero.
# A chave é o nome do modelo exatamente como vai na chamada e em logs/uso.csv.
# DeepSeek V4.1 Flash (modelo de comparação do Trabalho Orientado): US$ 0,30 (entrada) / 1,20 (saída) por 1M tokens.
# Fonte: https://cloud.google.com/model-garden/partner-models/pricing (DeepSeek-V4.1-Flash-1017), consultada em
# 16/12/2026; o mesmo valor aparece no catálogo terceiro providers.dev. O sufixo deepseek-ai/ é o publicador
# exigido pelo endpoint do Vertex (src/cliente.py, _nome_modelo).
PRECOS_MODELO = {"gemini-embedding-001": (0.15, 0.0),
                 "deepseek-ai/deepseek-v4.1-flash-1017-maas": (0.30, 1.20),
                 "deepseek-v4.1-flash-1017-maas": (0.30, 1.20)}

# Transcrição de áudio (Encontro 3): US$ por hora de áudio. O Groq cobra no mínimo 10 s por pedido.
PRECOS_AUDIO = {"groq": 0.04, "openai": 0.18}

# Síntese de fala (Encontro 3): voz em português do serviço gratuito usado no protótipo (edge-tts)
VOZ = os.getenv("VOZ", "pt-BR-FranciscaNeural")

PASTA_LOGS = RAIZ / "logs"
PASTA_DADOS = RAIZ / "dados"
PASTA_PROMPTS = RAIZ / "prompts"


def ler_chave(nome):
    """Lê a chave do .env (ou das variáveis de ambiente) e, no Colab, dos Secrets. Nunca imprime a chave."""
    if nome == "GEMINI_API_KEY":          # endpoint Vertex: usa a conta do gcloud (ADC), não uma chave de API
        try:
            return _token_vertex()
        except Exception:
            pass                          # sem gcloud/ADC (ex.: Colab): usa a chave do .env
    valor = os.getenv(nome)
    if valor:
        return valor
    try:                                        # plano B: rodando no Colab
        from google.colab import userdata
        return userdata.get(nome)
    except Exception:
        return None


_TOKEN = {"cred": None}


def _token_vertex():
    """Devolve um token OAuth da conta logada no gcloud (Application Default Credentials).

    O Vertex AI não aceita chave de API no cabeçalho Authorization; exige um token
    temporário (expira em ~1 h, renovado automaticamente enquanto o processo roda).
    """
    if _TOKEN["cred"] is None:
        import google.auth
        import google.auth.transport.requests
        cred, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        _TOKEN["cred"] = cred
    cred = _TOKEN["cred"]
    if not cred.valid:
        import google.auth.transport.requests
        cred.refresh(google.auth.transport.requests.Request())
    return cred.token


def chaves_disponiveis():
    """Devolve os provedores que têm chave cadastrada, sem mostrar as chaves."""
    return [p for p, cfg in PROVEDORES.items() if ler_chave(cfg["chave"])]
