"""Embeddings: texto e imagens viram vetores (Encontro 4, bloco 4.1).

Dois caminhos para texto, escolhidos pela variável EMBEDDINGS no .env:
- "local" (padrão): modelo multilíngue que roda no seu computador, com a biblioteca fastembed (ONNX, sem PyTorch).
   Gratuito, sem limite de uso e sem enviar os documentos para fora. Baixa cerca de 220 MB na primeira vez.
- "gemini": API de embeddings do Gemini (precisa de GEMINI_API_KEY). Melhor qualidade, mas cada documento
   indexado sai do computador e conta no limite de uso do plano gratuito.

Para imagens (busca de figuras por texto, como no CLIP do Encontro 1): clip-ViT-B-32, também local.
O CLIP foi treinado em inglês: perguntas em português funcionam mal, por isso traduzimos a consulta (src/rag.py).

Regra de ouro: documentos e perguntas precisam passar pelo MESMO modelo. Trocar o modelo exige reindexar tudo.
"""
import os

import numpy as np

from src.config import RAIZ

MODELO_LOCAL = os.getenv("MODELO_EMBEDDINGS", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
MODELO_GEMINI = "gemini-embedding-001"
CLIP_IMAGEM = "Qdrant/clip-ViT-B-32-vision"
CLIP_TEXTO = "Qdrant/clip-ViT-B-32-text"
PASTA_MODELOS = RAIZ / ".modelos"           # cache dos modelos baixados (fica fora do Git)

_carregados = {}


def backend():
    """Qual caminho de embeddings está em uso: 'local' ou 'gemini'."""
    return os.getenv("EMBEDDINGS", "local").lower()


def nome_modelo():
    return MODELO_GEMINI if backend() == "gemini" else MODELO_LOCAL


def _modelo_local(nome, tipo="texto"):
    """Carrega (uma vez só) um modelo do fastembed. Na primeira vez, baixa os arquivos do Hugging Face."""
    if nome not in _carregados:
        try:
            from fastembed import ImageEmbedding, TextEmbedding
        except ImportError as erro:
            raise RuntimeError("Instale o fastembed: pip install fastembed") from erro
        classe = ImageEmbedding if tipo == "imagem" else TextEmbedding
        print(f"Carregando o modelo de embeddings {nome} (na primeira vez, baixa os arquivos)...")
        _carregados[nome] = classe(model_name=nome, cache_dir=str(PASTA_MODELOS))
    return _carregados[nome]


def _normalizar(m):
    """Deixa cada vetor com comprimento 1: assim, o produto escalar é a similaridade de cosseno."""
    m = np.asarray(m, dtype=np.float32)
    return m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)


def embed_textos(textos, lote=32):
    """Transforma uma lista de textos numa matriz (n_textos x dimensão), com vetores normalizados."""
    textos = list(textos)
    if not textos:
        return np.zeros((0, 1), dtype=np.float32)
    if backend() == "gemini":
        from src.cliente import embeddings_api
        vetores = []
        for i in range(0, len(textos), lote):
            vetores += embeddings_api(textos[i:i + lote], MODELO_GEMINI, provedor="gemini")
        return _normalizar(vetores)
    return _normalizar(list(_modelo_local(MODELO_LOCAL).embed(textos, batch_size=lote)))


def embed_consulta(texto):
    """Vetor de uma pergunta (1 x dimensão)."""
    return embed_textos([texto])


def embed_imagens(caminhos):
    """Vetores CLIP de imagens (n x 512). Use com embed_texto_clip para buscar figuras por texto."""
    return _normalizar(list(_modelo_local(CLIP_IMAGEM, "imagem").embed([str(c) for c in caminhos])))


def embed_texto_clip(textos):
    """Vetores CLIP de textos (de preferência em inglês), no mesmo espaço das imagens."""
    return _normalizar(list(_modelo_local(CLIP_TEXTO).embed(list(textos))))


def similaridade(consulta, matriz):
    """Similaridade de cosseno entre um vetor (1 x d) e cada linha da matriz (n x d). Vetores já normalizados."""
    return (matriz @ consulta.reshape(-1)).astype(float)
