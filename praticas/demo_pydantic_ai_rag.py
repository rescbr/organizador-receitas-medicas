"""Demonstração · RAG como ferramenta de um agente, com Pydantic AI (Encontro 4; continua a prévia do Encontro 3).

No RAG "clássico" (src/rag.py), o programa SEMPRE busca antes de perguntar ao modelo. Num agente, a busca
vira uma ferramenta: o modelo DECIDE quando buscar, com que termos e quantas vezes. Útil quando a
pergunta tem várias partes ("compare a garantia do robô e da cafeteira") ou quando nem toda mensagem
precisa de documentos ("obrigado!").

A saída é um objeto Pydantic validado, com a resposta e as fontes em campos separados: a interface
mostra as fontes sem precisar caçar números entre colchetes no texto.

Instalação (opcional, não está no requirements.txt):
    pip install "pydantic-ai-slim[openai]"
Como rodar, a partir da pasta raiz do projeto (depois da Prática 8, que cria o índice 'manuais'):
    python praticas/demo_pydantic_ai_rag.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic import BaseModel, Field  # noqa: E402
from pydantic_ai import Agent  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402

from src.config import PROVEDOR, PROVEDORES, ler_chave  # noqa: E402
from src.indice import Indice  # noqa: E402


class RespostaComFontes(BaseModel):
    resposta: str = Field(description="resposta curta, em português, baseada só nos trechos encontrados")
    fontes: list[str] = Field(description="documento e página de cada trecho usado, como 'manual.pdf, p. 2'")
    encontrou: bool = Field(description="false se os documentos não trazem a resposta")


cfg = PROVEDORES[PROVEDOR]
modelo = OpenAIChatModel(cfg["modelo"], provider=OpenAIProvider(base_url=cfg["base_url"], api_key=ler_chave(cfg["chave"])))
indice = Indice("manuais")

agente = Agent(
    modelo,
    output_type=RespostaComFontes,
    instructions=("Você é o suporte da Vortina. Para responder sobre produtos, garantia ou atendimento, use a "
                  "ferramenta buscar_documentos, quantas vezes precisar (uma por assunto). Responda só com o que "
                  "os trechos dizem; se não estiver neles, marque encontrou=false."),
    retries=2,
)


@agente.tool_plain
def buscar_documentos(consulta: str, k: int = 4) -> list[str]:
    """Busca nos manuais, no catálogo, na FAQ e na política de garantia da Vortina. Devolve trechos com a fonte."""
    print(f"   (o agente buscou: {consulta!r})")
    return [f"({t.fonte()}) {t.texto[:700]}" for t, _ in indice.buscar(consulta, k=k, modo="hibrida")]


if __name__ == "__main__":
    if len(indice) == 0:
        sys.exit("O índice 'manuais' está vazio. Rode antes: python praticas/p8_rag.py")
    for pergunta in ["Compare a garantia total do robô Faxina R3 e da cafeteira Aroma CA-200.",
                     "Obrigado pela ajuda!"]:
        print("\nPergunta:", pergunta)
        r = agente.run_sync(pergunta)
        print(r.output.model_dump_json(indent=2))
        print(f"Chamadas ao modelo: {r.usage.requests}, tokens de entrada: {r.usage.input_tokens}")
