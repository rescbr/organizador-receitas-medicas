"""Esquemas Pydantic: o contrato da resposta do modelo (Encontro 2, bloco 2.1).

Cada classe vira um JSON Schema com Classe.model_json_schema() e é enviada ao provedor.
Na volta, Classe.model_validate(...) confere os campos e os tipos.
Campos "X | None" permitem que o modelo diga "não encontrei" (null), em vez de inventar.
"""
import re

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


# Nomes alternativos aceitos na leitura (validation_alias). Sem o JSON Schema (níveis 2 e 3 do cliente), o modelo
# às vezes escolhe outro nome de chave, como "items" ou "preco". Sem os aliases, o Pydantic ignoraria a chave
# desconhecida e a lista de itens viria vazia, sem nenhum erro. O nome principal continua sendo o primeiro.
class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")   # chave desconhecida = erro de validação (nada some em silêncio)

    descricao: str = Field(description="descrição do produto, como aparece no cupom",
                           validation_alias=AliasChoices("descricao", "descrição", "produto", "nome"))
    valor: float | None = Field(description="valor total da linha do item em reais, número com ponto decimal",
                                validation_alias=AliasChoices("valor", "preco", "preço", "valor_item", "total"))


class NotaFiscal(BaseModel):
    # extra="forbid": se o modelo inventar uma chave (ex.: "itens_com_valor"), a validação falha e o cliente
    # devolve o erro ao modelo pedindo a correção (src/cliente.py), em vez de aceitar a nota sem itens.
    model_config = ConfigDict(extra="forbid")

    emitente: str | None = Field(description="nome do estabelecimento, como aparece no topo")
    data: str | None = Field(description="data da compra no formato DD/MM/AAAA, sem a hora")
    valor_total: float | None = Field(description="valor total em reais, número com ponto decimal")
    desconto: float | None = Field(default=None,
                                   description="valor do desconto em reais, se o cupom tiver uma linha de desconto "
                                               "(não é a diferença que você calcular; só copie se estiver escrito)",
                                   validation_alias=AliasChoices("desconto", "valor_desconto", "descontos"))
    itens: list[Item] = Field(default_factory=list, description="todos os itens comprados, na ordem do cupom",
                              validation_alias=AliasChoices("itens", "items", "produtos"))

    @field_validator("data", mode="before")
    @classmethod
    def normalizar_data(cls, valor):
        """Aceita a data em formatos comuns e devolve sempre DD/MM/AAAA.

        Modelos às vezes devolvem a data com a hora ("06/01/2022 12:12:39"), no formato ISO ("2022-01-06")
        ou com outro separador ("06.01.2022"). O validador do Pydantic corrige o formato antes da validação;
        o conteúdo (se a data existe e faz sentido) continua sendo conferido em src/validacao.py.
        """
        if valor is None:
            return None
        texto = str(valor).strip()
        br = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", texto)
        iso = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto)
        if iso:
            ano, mes, dia = iso.groups()
        elif br:
            dia, mes, ano = br.groups()
            if len(ano) == 2:
                ano = "20" + ano
        else:
            return None   # nada parecido com uma data (ex.: "data-nota-fiscal"): vira null e vai para revisão humana
        return f"{int(dia):02d}/{int(mes):02d}/{ano}"


# ---------------------------------------------------------------------------
# Trabalho Orientado · organizador de receitas médicas (src/receitas.py, src/agenda.py)
# ---------------------------------------------------------------------------

class Medicamento(BaseModel):
    model_config = ConfigDict(extra="forbid")   # chave desconhecida = erro de validação (nada some em silêncio)

    nome: str = Field(description="nome do medicamento como está escrito na receita")
    dose: str | None = Field(description="dose como está escrito, ex. '10 mg'; null se não consta")
    intervalo: str | None = Field(description="intervalo como está escrito, ex. 'de 6 em 6 horas'; null se não consta")
    duracao: str | None = Field(description="duração como está escrito, ex. '10 dias'; null se não consta")
    observacoes: str = Field(default="", description="o restante da linha: via, 'se dor', 'após refeição'...")
    para_revisao: bool = Field(default=False, description="True quando há rasura, trecho ilegível ou ambiguidade")
    motivo_revisao: str = Field(default="",
                                description="quando para_revisao for True: o trecho exato da imagem que motivou a dúvida")


class Receita(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: str | None = Field(description="data da receita no formato ISO AAAA-MM-DD; null se não constar")
    medicamentos: list[Medicamento] = Field(default_factory=list,
                                             description="todos os medicamentos, na ordem em que aparecem na receita")
    para_revisao: bool = Field(description="True se algum medicamento está para revisão")

    @field_validator("data", mode="before")
    @classmethod
    def normalizar_data(cls, valor):
        """Aceita a data como escrita (DD/MM/AAAA, com hora etc.) e devolve ISO AAAA-MM-DD, ou None."""
        if valor is None:
            return None
        iso = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(valor))
        br = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", str(valor))
        if iso:
            ano, mes, dia = iso.groups()
        elif br:
            dia, mes, ano = br.groups()
            ano = "20" + ano if len(ano) == 2 else ano
        else:
            return None
        return f"{int(ano):04d}-{int(mes):02d}-{int(dia):02d}"


# ---------------------------------------------------------------------------
# Encontro 4 · avaliação do RAG com um modelo como juiz
# ---------------------------------------------------------------------------

class AvaliacaoResposta(BaseModel):
    """Veredito do juiz sobre uma resposta do RAG (src/avaliacao_rag.py)."""
    correta: bool = Field(description="A resposta diz o mesmo que a referência")
    fiel: bool = Field(description="Tudo que a resposta afirma está apoiado nos trechos recuperados")
    citou: bool = Field(description="A resposta cita os trechos com números entre colchetes")
    justificativa: str = Field(description="Uma frase explicando o veredito")
