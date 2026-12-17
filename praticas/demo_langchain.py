"""Demonstração · O mesmo RAG em LangChain (Encontro 4, bloco 4.3; apresentado pelo professor).

Compare com src/rag.py: as peças são as mesmas, com outros nomes.

    Nosso projeto                         LangChain
    src/ingestao.py  dividir()            RecursiveCharacterTextSplitter
    src/ingestao.py  Trecho               Document (page_content + metadata)
    src/embeddings.py embed_textos()      Embeddings (aqui, um adaptador para o nosso modelo)
    src/indice.py    Indice (Chroma)      langchain_chroma.Chroma + as_retriever()
    prompts/rag_resposta_v1.md            ChatPromptTemplate
    src/cliente.py   chamar_modelo()      ChatOpenAI (apontado para o Groq ou o Gemini)
    src/rag.py       responder()          a "chain": retriever | prompt | modelo | parser

Exceção didática à regra do AGENTS.md: aqui o LangChain cria o próprio cliente do modelo. Por isso
esta chamada NÃO passa pela retentativa, pelo cache nem pelo registro de uso do projeto.

Instalação (opcional, não está no requirements.txt):
    pip install langchain-core langchain-text-splitters langchain-chroma langchain-openai
Como rodar, a partir da pasta raiz do projeto:
    python praticas/demo_langchain.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_chroma import Chroma  # noqa: E402
from langchain_core.documents import Document  # noqa: E402
from langchain_core.embeddings import Embeddings  # noqa: E402
from langchain_core.output_parsers import StrOutputParser  # noqa: E402
from langchain_core.prompts import ChatPromptTemplate  # noqa: E402
from langchain_core.runnables import RunnablePassthrough  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from langchain_text_splitters import RecursiveCharacterTextSplitter  # noqa: E402

from src.config import PASTA_DADOS, PROVEDOR, PROVEDORES, ler_chave  # noqa: E402
from src.embeddings import embed_consulta, embed_textos  # noqa: E402
from src.ingestao import ler_pasta  # noqa: E402
from src.prompts import carregar  # noqa: E402


class NossoModelo(Embeddings):
    """Adaptador: o LangChain chama estes dois métodos; nós usamos o modelo de src/embeddings.py."""

    def embed_documents(self, textos):
        return embed_textos(textos).tolist()

    def embed_query(self, texto):
        return embed_consulta(texto)[0].tolist()


# 1. Documentos: o texto de cada página vira um Document com metadados (documento e página)
paginas = {}
for t in ler_pasta("dados/manuais", com_figuras=False, com_tabelas=False, tamanho=10_000):
    paginas.setdefault((t.documento, t.pagina), []).append(t.texto)
docs = [Document(page_content=" ".join(v), metadata={"documento": d, "pagina": p}) for (d, p), v in paginas.items()]

# 2. Divisão em pedaços: tenta cortar em parágrafo, depois em frase, depois em palavra
divisor = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150, separators=["\n\n", "\n", ". ", " "])
pedacos = divisor.split_documents(docs)

# 3. Base vetorial + buscador (retriever)
ids = [f"{d.metadata['documento']}-p{d.metadata['pagina']}-{i}" for i, d in enumerate(pedacos)]   # ids fixos: rodar de novo não duplica
base = Chroma.from_documents(pedacos, NossoModelo(), ids=ids, collection_name="demo_langchain",
                             persist_directory=str(PASTA_DADOS / "indice" / "chroma_langchain"))
buscador = base.as_retriever(search_kwargs={"k": 4})

# 4. Prompt: o mesmo arquivo do projeto, com as variáveis no formato do LangChain
sistema, usuario = carregar("rag_resposta_v1")
prompt = ChatPromptTemplate.from_messages([("system", sistema), ("human", usuario)])

# 5. Modelo: o mesmo provedor do .env, pelo formato compatível com a OpenAI
cfg = PROVEDORES[PROVEDOR]
llm = ChatOpenAI(model=cfg["modelo"], base_url=cfg["base_url"], api_key=ler_chave(cfg["chave"]), max_tokens=400)


def formatar(documentos):
    return "\n\n".join(f"[{i}] ({d.metadata['documento']}, p. {d.metadata['pagina']})\n{d.page_content}"
                       for i, d in enumerate(documentos, 1))


# 6. A chain: a pergunta vai para o buscador (contexto) e passa direto (pergunta); depois prompt, modelo e texto
chain = {"contexto": buscador | formatar, "pergunta": RunnablePassthrough()} | prompt | llm | StrOutputParser()

if __name__ == "__main__":
    print(f"{len(docs)} páginas viraram {len(pedacos)} pedaços no Chroma.\n")
    for pergunta in ["O que significa o código E6 no ar-condicionado?", "Posso molhar o filtro do robô para lavar?"]:
        print("Pergunta:", pergunta)
        print("Fontes:  ", [f"{d.metadata['documento']}, p. {d.metadata['pagina']}" for d in buscador.invoke(pergunta)])
        print("Resposta:", chain.invoke(pergunta), "\n")
