"""Demonstração · O mesmo RAG em LlamaIndex (Encontro 4, bloco 4.3; apresentado pelo professor).

O LlamaIndex nasceu focado em RAG: com poucas linhas, ele divide, indexa e monta o "motor de perguntas".
O preço é esconder as decisões (tamanho do chunk, prompt, quantos trechos) atrás de valores padrão.

    Nosso projeto                         LlamaIndex
    src/ingestao.py  Trecho               Document / Node
    src/ingestao.py  dividir()            SentenceSplitter
    src/embeddings.py                     Settings.embed_model (aqui, um adaptador para o nosso modelo)
    src/indice.py    Indice               VectorStoreIndex (em memória; aceita Chroma, FAISS, pgvector...)
    src/rag.py       responder()          index.as_query_engine(similarity_top_k=4).query(...)
    RespostaRAG.fontes()                  resposta.source_nodes

Exceção didática à regra do AGENTS.md: o LlamaIndex cria o próprio cliente do modelo (sem a retentativa,
o cache e o registro de uso do projeto).

Instalação (opcional, não está no requirements.txt):
    pip install llama-index-core llama-index-llms-openai-like
Como rodar, a partir da pasta raiz do projeto:
    python praticas/demo_llamaindex.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from llama_index.core import Document, PromptTemplate, Settings, VectorStoreIndex  # noqa: E402
from llama_index.core.embeddings import BaseEmbedding  # noqa: E402
from llama_index.core.node_parser import SentenceSplitter  # noqa: E402
from llama_index.llms.openai_like import OpenAILike  # noqa: E402

from src.config import PROVEDOR, PROVEDORES, ler_chave  # noqa: E402
from src.embeddings import embed_consulta, embed_textos  # noqa: E402
from src.ingestao import ler_pasta  # noqa: E402


class NossoModelo(BaseEmbedding):
    """Adaptador: o LlamaIndex chama estes métodos; nós usamos o modelo de src/embeddings.py."""

    def _get_text_embedding(self, texto):
        return embed_textos([texto])[0].tolist()

    def _get_text_embeddings(self, textos):
        return embed_textos(textos).tolist()

    def _get_query_embedding(self, texto):
        return embed_consulta(texto)[0].tolist()

    async def _aget_query_embedding(self, texto):
        return self._get_query_embedding(texto)


cfg = PROVEDORES[PROVEDOR]
Settings.embed_model = NossoModelo()
Settings.llm = OpenAILike(model=cfg["modelo"], api_base=cfg["base_url"], api_key=ler_chave(cfg["chave"]),
                          is_chat_model=True, max_tokens=400)
Settings.node_parser = SentenceSplitter(chunk_size=200, chunk_overlap=40)   # aqui o tamanho é em tokens, não caracteres

# Documentos: uma página por Document, com metadados
paginas = {}
for t in ler_pasta("dados/manuais", com_figuras=False, com_tabelas=False, tamanho=10_000):
    paginas.setdefault((t.documento, t.pagina), []).append(t.texto)
docs = [Document(text=" ".join(v), metadata={"documento": d, "pagina": p}) for (d, p), v in paginas.items()]

indice = VectorStoreIndex.from_documents(docs)
PROMPT = PromptTemplate("Responda em português, só com base nos trechos abaixo. Se não estiver neles, diga "
                        "\"Não encontrei essa informação nos documentos.\"\n\n{context_str}\n\nPergunta: {query_str}\nResposta: ")
motor = indice.as_query_engine(similarity_top_k=4, text_qa_template=PROMPT)

if __name__ == "__main__":
    for pergunta in ["O que significa o código E6 no ar-condicionado?", "Posso molhar o filtro do robô para lavar?"]:
        r = motor.query(pergunta)
        print("Pergunta:", pergunta)
        print("Fontes:  ", [f"{n.metadata['documento']}, p. {n.metadata['pagina']} ({n.score:.2f})" for n in r.source_nodes])
        print("Resposta:", str(r).strip(), "\n")
