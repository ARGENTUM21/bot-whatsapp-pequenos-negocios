"""Motor de atendimento para pequenos negócios (demonstração/estudo).

Este módulo contém apenas a lógica da conversa: detecção de intenções por
palavras-chave, menu, catálogo, agendamento com validação simples de
disponibilidade, fallback para atendente humano e estado por cliente.

Ele NÃO se comunica com o WhatsApp nem com nenhuma rede. Quem recebe e
envia mensagens é um *adaptador* (veja ``adaptador_simulado.py``): numa
integração real, o adaptador seria ligado à WhatsApp Business Platform
(API oficial) ou a um provedor autorizado, e chamaria
``MotorAtendimento.processar(cliente_id, texto)`` a cada mensagem recebida.

Somente biblioteca padrão do Python.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

# Horários de início oferecidos para agendamento (pausa de almoço às 12h).
HORARIOS_ATENDIMENTO = (
    "09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00", "17:00",
)

DIAS_SEMANA = (
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
)

# Depois de quantas mensagens não entendidas seguidas o bot transfere
# a conversa para um atendente humano.
LIMITE_DESCONHECIDAS = 2


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para comparar palavras-chave."""
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return sem_acento.lower().strip()


def formatar_preco(valor: float) -> str:
    """Formata no padrão brasileiro: 1234.5 -> 'R$ 1.234,50'."""
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


@dataclass(frozen=True)
class ItemCatalogo:
    """Um produto ou serviço do catálogo."""

    nome: str
    preco: float
    descricao: str = ""
    agendavel: bool = True
    duracao_min: int | None = None


@dataclass(frozen=True)
class ConfiguracaoNegocio:
    """Dados do negócio atendido pelo bot (troque pelos dados reais)."""

    nome: str
    horario_funcionamento: str
    endereco: str
    info_entrega: str
    catalogo: tuple[ItemCatalogo, ...] = field(default_factory=tuple)

    @property
    def servicos_agendaveis(self) -> list[ItemCatalogo]:
        return [item for item in self.catalogo if item.agendavel]


def configuracao_exemplo() -> ConfiguracaoNegocio:
    """Negócio fictício usado na demonstração e nos testes."""
    return ConfiguracaoNegocio(
        nome="Studio Exemplo",
        horario_funcionamento="segunda a sábado, das 9h às 18h (fechado aos domingos)",
        endereco="Rua das Flores, 123 – Centro (endereço fictício de exemplo)",
        info_entrega=(
            "Entregamos produtos na cidade em até 1 dia útil. "
            "Taxa de entrega: R$ 8,00 (grátis em compras a partir de R$ 80,00)."
        ),
        catalogo=(
            ItemCatalogo("Corte de cabelo", 45.00, "Corte masculino ou feminino",
                         duracao_min=40),
            ItemCatalogo("Barba", 35.00, "Barba desenhada com toalha quente",
                         duracao_min=30),
            ItemCatalogo("Corte + barba", 70.00, "Combo corte e barba",
                         duracao_min=60),
            ItemCatalogo("Manicure", 40.00, "Unhas das mãos, esmaltação simples",
                         duracao_min=45),
            ItemCatalogo("Pomada modeladora", 29.90, "Produto para finalizar o cabelo",
                         agendavel=False),
        ),
    )


# ---------------------------------------------------------------------------
# Detecção de intenção por palavras-chave
# ---------------------------------------------------------------------------

_PALAVRAS_CHAVE: tuple[tuple[str, tuple[str, ...]], ...] = (
    # A ordem importa: intenções mais específicas vêm primeiro.
    ("humano", ("atendente", "humano", "falar com alguem", "falar com uma pessoa",
                "pessoa de verdade", "suporte")),
    ("agendamento", ("agendar", "agendamento", "marcar", "reservar", "reserva",
                     "quero um horario", "horarios disponiveis")),
    ("entrega", ("entrega", "entregam", "delivery", "frete")),
    ("endereco", ("endereco", "onde fica", "localizacao", "como chegar")),
    ("preco", ("preco", "precos", "valor", "valores", "custa", "catalogo",
               "produtos", "servicos", "tabela")),
    ("horario", ("horario", "horarios", "funcionamento", "que horas",
                 "abre", "abrem", "fecha", "fecham", "aberto", "abertos")),
    ("menu", ("menu", "opcoes", "inicio")),
    ("saudacao", ("oi", "ola", "bom dia", "boa tarde", "boa noite", "e ai")),
)


def detectar_intencao(texto: str) -> str:
    """Classifica a mensagem numa intenção conhecida ou ``desconhecida``.

    É um roteador de regras simples (sem IA): procura palavras-chave no
    texto normalizado (sem acentos, minúsculas).
    """
    normalizado = normalizar(texto)
    for intencao, palavras in _PALAVRAS_CHAVE:
        for palavra in palavras:
            if re.search(rf"\b{re.escape(palavra)}\b", normalizado):
                return intencao
    return "desconhecida"


# ---------------------------------------------------------------------------
# Armazenamento de estado e agendamentos (memória ou SQLite)
# ---------------------------------------------------------------------------

class ArmazenamentoMemoria:
    """Guarda estado por cliente e agendamentos num ``dict``/lista."""

    def __init__(self) -> None:
        self._estados: dict[str, dict] = {}
        self._agendamentos: list[dict] = []

    def obter_estado(self, cliente_id: str) -> dict | None:
        estado = self._estados.get(cliente_id)
        return copy.deepcopy(estado) if estado is not None else None

    def salvar_estado(self, cliente_id: str, estado: dict) -> None:
        self._estados[cliente_id] = copy.deepcopy(estado)

    def listar_agendamentos(self) -> list[dict]:
        return copy.deepcopy(self._agendamentos)

    def adicionar_agendamento(self, agendamento: dict) -> None:
        self._agendamentos.append(copy.deepcopy(agendamento))


class ArmazenamentoSQLite:
    """Mesma interface do armazenamento em memória, persistindo em SQLite.

    Útil para o estado da conversa e os agendamentos sobreviverem a
    reinícios do processo. Usa apenas ``sqlite3`` da biblioteca padrão.
    """

    def __init__(self, caminho: str | Path) -> None:
        self._conexao = sqlite3.connect(str(caminho), check_same_thread=False)
        self._conexao.execute(
            "CREATE TABLE IF NOT EXISTS estados ("
            " cliente_id TEXT PRIMARY KEY, dados TEXT NOT NULL)"
        )
        self._conexao.execute(
            "CREATE TABLE IF NOT EXISTS agendamentos ("
            " codigo TEXT PRIMARY KEY, cliente_id TEXT NOT NULL,"
            " servico TEXT NOT NULL, data TEXT NOT NULL, horario TEXT NOT NULL)"
        )
        self._conexao.commit()

    def obter_estado(self, cliente_id: str) -> dict | None:
        linha = self._conexao.execute(
            "SELECT dados FROM estados WHERE cliente_id = ?", (cliente_id,)
        ).fetchone()
        return json.loads(linha[0]) if linha else None

    def salvar_estado(self, cliente_id: str, estado: dict) -> None:
        self._conexao.execute(
            "INSERT INTO estados (cliente_id, dados) VALUES (?, ?) "
            "ON CONFLICT(cliente_id) DO UPDATE SET dados = excluded.dados",
            (cliente_id, json.dumps(estado, ensure_ascii=False)),
        )
        self._conexao.commit()

    def listar_agendamentos(self) -> list[dict]:
        linhas = self._conexao.execute(
            "SELECT codigo, cliente_id, servico, data, horario "
            "FROM agendamentos ORDER BY data, horario"
        ).fetchall()
        return [
            {"codigo": c, "cliente_id": cl, "servico": s, "data": d, "horario": h}
            for c, cl, s, d, h in linhas
        ]

    def adicionar_agendamento(self, agendamento: dict) -> None:
        self._conexao.execute(
            "INSERT INTO agendamentos (codigo, cliente_id, servico, data, horario) "
            "VALUES (?, ?, ?, ?, ?)",
            (agendamento["codigo"], agendamento["cliente_id"],
             agendamento["servico"], agendamento["data"], agendamento["horario"]),
        )
        self._conexao.commit()

    def fechar(self) -> None:
        self._conexao.close()


# ---------------------------------------------------------------------------
# Motor de atendimento
# ---------------------------------------------------------------------------

def _estado_novo() -> dict:
    return {"etapa": "menu", "agendamento": {}, "desconhecidas": 0}


class MotorAtendimento:
    """Lógica da conversa, independente de canal (console, API, etc.).

    ``hoje`` pode ser injetado (data fixa) para testes e para a demo
    determinística; por padrão usa a data atual a cada mensagem.
    """

    def __init__(
        self,
        configuracao: ConfiguracaoNegocio | None = None,
        armazenamento=None,
        hoje: date | None = None,
    ) -> None:
        self.configuracao = configuracao or configuracao_exemplo()
        self.armazenamento = armazenamento or ArmazenamentoMemoria()
        self._hoje_fixo = hoje

    def hoje(self) -> date:
        return self._hoje_fixo or date.today()

    # -- ponto de entrada ---------------------------------------------------

    def processar(self, cliente_id: str, mensagem: str) -> str:
        """Recebe uma mensagem de um cliente e devolve a resposta do bot."""
        texto = (mensagem or "").strip()
        estado = self.armazenamento.obter_estado(cliente_id) or _estado_novo()
        if not texto:
            return "Não recebi nenhum texto. Pode escrever sua dúvida ou digitar *menu*."
        resposta = self._processar(cliente_id, texto, estado)
        self.armazenamento.salvar_estado(cliente_id, estado)
        return resposta

    def _processar(self, cliente_id: str, texto: str, estado: dict) -> str:
        normalizado = normalizar(texto)
        etapa = estado["etapa"]

        # Escape global: cancelar um fluxo em andamento.
        if normalizado == "cancelar" and etapa not in ("menu", "aguardando_humano"):
            estado.update(_estado_novo())
            return "Tudo bem, cancelei o que estávamos fazendo.\n\n" + self._menu()

        # Já transferido para humano: só volta ao bot se pedir o menu.
        if etapa == "aguardando_humano":
            if normalizado in ("menu", "voltar", "bot"):
                estado.update(_estado_novo())
                return "Voltei! Como posso ajudar?\n\n" + self._menu()
            return (
                "Você está na fila para falar com um atendente humano. "
                "Assim que alguém estiver livre, continua por aqui. "
                "Se preferir voltar ao atendimento automático, digite *menu*."
            )

        # Fluxo de agendamento em andamento: a mensagem é a resposta da etapa.
        if etapa in ("aguardando_servico", "aguardando_dia",
                     "aguardando_horario", "aguardando_confirmacao"):
            if detectar_intencao(texto) == "humano":
                return self._transferir_humano(estado)
            if normalizado == "menu":
                estado.update(_estado_novo())
                return "Agendamento interrompido.\n\n" + self._menu()
            manipuladores = {
                "aguardando_servico": self._etapa_servico,
                "aguardando_dia": self._etapa_dia,
                "aguardando_horario": self._etapa_horario,
                "aguardando_confirmacao": self._etapa_confirmacao,
            }
            return manipuladores[etapa](cliente_id, texto, estado)

        # Fora de fluxo: opções numéricas do menu.
        if texto in ("1", "2", "3", "4", "5"):
            estado["desconhecidas"] = 0
            return {
                "1": lambda: self._catalogo(),
                "2": lambda: self._iniciar_agendamento(estado),
                "3": lambda: self._horario_e_endereco(),
                "4": lambda: self.configuracao.info_entrega,
                "5": lambda: self._transferir_humano(estado),
            }[texto]()

        intencao = detectar_intencao(texto)
        if intencao != "desconhecida":
            estado["desconhecidas"] = 0

        if intencao == "humano":
            return self._transferir_humano(estado)
        if intencao == "agendamento":
            return self._iniciar_agendamento(estado)
        if intencao == "entrega":
            return self.configuracao.info_entrega
        if intencao == "endereco":
            return f"Estamos em: {self.configuracao.endereco}."
        if intencao == "preco":
            item = self._item_mencionado(texto)
            if item is not None:
                return f"{item.nome}: {formatar_preco(item.preco)}."
            return self._catalogo()
        if intencao == "horario":
            return self._horario_e_endereco()
        if intencao == "menu":
            return self._menu()
        if intencao == "saudacao":
            return (
                f"Olá! Bem-vindo(a) ao {self.configuracao.nome}. "
                "Como posso ajudar?\n\n" + self._menu()
            )

        # Fallback: não entendeu. Depois de algumas tentativas, transfere.
        estado["desconhecidas"] += 1
        if estado["desconhecidas"] >= LIMITE_DESCONHECIDAS:
            return (
                "Não consegui entender suas últimas mensagens, então vou "
                "transferir você para um atendente humano.\n"
                + self._transferir_humano(estado)
            )
        return (
            "Desculpe, não entendi. Você pode perguntar sobre horário, "
            "endereço, preços ou entrega — ou escolher uma opção:\n\n"
            + self._menu()
        )

    # -- respostas fixas ------------------------------------------------------

    def _menu(self) -> str:
        return (
            "Digite o número da opção ou escreva sua dúvida:\n"
            "1 – Catálogo e preços\n"
            "2 – Agendar um serviço\n"
            "3 – Horário e endereço\n"
            "4 – Entrega\n"
            "5 – Falar com atendente"
        )

    def _horario_e_endereco(self) -> str:
        return (
            f"Funcionamos {self.configuracao.horario_funcionamento}.\n"
            f"Endereço: {self.configuracao.endereco}."
        )

    def _catalogo(self) -> str:
        linhas = [f"Catálogo do {self.configuracao.nome}:"]
        servicos = self.configuracao.servicos_agendaveis
        produtos = [i for i in self.configuracao.catalogo if not i.agendavel]
        if servicos:
            linhas.append("\nServiços (agendáveis):")
            for item in servicos:
                duracao = f" · {item.duracao_min} min" if item.duracao_min else ""
                linhas.append(f"• {item.nome} — {formatar_preco(item.preco)}{duracao}")
        if produtos:
            linhas.append("\nProdutos:")
            for item in produtos:
                linhas.append(f"• {item.nome} — {formatar_preco(item.preco)}")
        linhas.append("\nPara agendar, digite *2* ou escreva \"quero agendar\".")
        return "\n".join(linhas)

    def _item_mencionado(self, texto: str) -> ItemCatalogo | None:
        """Item do catálogo citado na mensagem (nome mais longo primeiro)."""
        normalizado = normalizar(texto)
        itens = sorted(self.configuracao.catalogo,
                       key=lambda i: len(i.nome), reverse=True)
        for item in itens:
            if normalizar(item.nome) in normalizado:
                return item
        return None

    def _transferir_humano(self, estado: dict) -> str:
        estado["etapa"] = "aguardando_humano"
        estado["agendamento"] = {}
        estado["desconhecidas"] = 0
        return (
            "Certo! Vou transferir você para um atendente humano. "
            "Aguarde um instante, por favor. "
            "(Nesta demonstração não há atendente de verdade; "
            "digite *menu* para voltar ao bot.)"
        )

    # -- fluxo de agendamento -------------------------------------------------

    def _iniciar_agendamento(self, estado: dict) -> str:
        estado["etapa"] = "aguardando_servico"
        estado["agendamento"] = {}
        linhas = ["Vamos agendar! Qual serviço você quer? Digite o número:"]
        for numero, item in enumerate(self.configuracao.servicos_agendaveis, 1):
            linhas.append(f"{numero} – {item.nome} ({formatar_preco(item.preco)})")
        linhas.append("(Digite *cancelar* para desistir.)")
        return "\n".join(linhas)

    def _etapa_servico(self, cliente_id: str, texto: str, estado: dict) -> str:
        servicos = self.configuracao.servicos_agendaveis
        escolhido = None
        if texto.isdigit() and 1 <= int(texto) <= len(servicos):
            escolhido = servicos[int(texto) - 1]
        else:
            item = self._item_mencionado(texto)
            if item is not None and item.agendavel:
                escolhido = item
        if escolhido is None:
            return (
                "Não reconheci esse serviço. Digite o número de uma das opções:\n"
                + "\n".join(
                    f"{n} – {item.nome} ({formatar_preco(item.preco)})"
                    for n, item in enumerate(servicos, 1)
                )
            )
        estado["agendamento"]["servico"] = escolhido.nome
        estado["etapa"] = "aguardando_dia"
        return (
            f"{escolhido.nome}, anotado. Para qual dia? "
            "Digite no formato DD/MM/AAAA (ou \"hoje\" / \"amanhã\")."
        )

    def _interpretar_data(self, texto: str) -> date | None:
        normalizado = normalizar(texto)
        if normalizado == "hoje":
            return self.hoje()
        if normalizado == "amanha":
            return self.hoje() + timedelta(days=1)
        casamento = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto.strip())
        if casamento:
            dia, mes, ano = (int(parte) for parte in casamento.groups())
        else:
            casamento = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto.strip())
            if not casamento:
                return None
            ano, mes, dia = (int(parte) for parte in casamento.groups())
        try:
            return date(ano, mes, dia)
        except ValueError:
            return None

    def _etapa_dia(self, cliente_id: str, texto: str, estado: dict) -> str:
        dia = self._interpretar_data(texto)
        if dia is None:
            return ("Não entendi a data. Digite no formato DD/MM/AAAA, "
                    "por exemplo 21/12/2026 (ou \"amanhã\").")
        if dia < self.hoje():
            return "Essa data já passou. Escolha um dia a partir de hoje, por favor."
        if dia.weekday() == 6:  # domingo
            return "Aos domingos estamos fechados. Escolha outro dia, por favor."
        disponiveis = self.horarios_disponiveis(dia)
        if not disponiveis:
            return (f"No dia {dia.strftime('%d/%m/%Y')} não há mais horários livres. "
                    "Escolha outro dia, por favor.")
        estado["agendamento"]["data"] = dia.isoformat()
        estado["etapa"] = "aguardando_horario"
        return (
            f"Dia {dia.strftime('%d/%m/%Y')} ({DIAS_SEMANA[dia.weekday()]}). "
            "Horários livres: " + ", ".join(disponiveis) + ". Qual você prefere?"
        )

    def _interpretar_horario(self, texto: str) -> str | None:
        casamento = re.fullmatch(r"(\d{1,2})(?:[:h](\d{2})?)?h?", texto.strip().lower())
        if not casamento:
            return None
        hora = int(casamento.group(1))
        minuto = int(casamento.group(2) or 0)
        if hora > 23 or minuto > 59:
            return None
        return f"{hora:02d}:{minuto:02d}"

    def _etapa_horario(self, cliente_id: str, texto: str, estado: dict) -> str:
        dia = date.fromisoformat(estado["agendamento"]["data"])
        disponiveis = self.horarios_disponiveis(dia)
        horario = self._interpretar_horario(texto)
        if horario is None or horario not in HORARIOS_ATENDIMENTO:
            return ("Horário inválido. Escolha um dos horários livres: "
                    + ", ".join(disponiveis) + ".")
        if horario not in disponiveis:
            return (f"O horário das {horario} já está ocupado nesse dia. "
                    "Horários livres: " + ", ".join(disponiveis) + ".")
        estado["agendamento"]["horario"] = horario
        estado["etapa"] = "aguardando_confirmacao"
        agendamento = estado["agendamento"]
        return (
            "Confira o agendamento:\n"
            f"• Serviço: {agendamento['servico']}\n"
            f"• Dia: {dia.strftime('%d/%m/%Y')} ({DIAS_SEMANA[dia.weekday()]})\n"
            f"• Horário: {horario}\n"
            "Posso confirmar? Responda *sim* ou *não*."
        )

    def _etapa_confirmacao(self, cliente_id: str, texto: str, estado: dict) -> str:
        normalizado = normalizar(texto)
        if normalizado in ("nao", "n"):
            estado.update(_estado_novo())
            return "Agendamento cancelado, sem problema.\n\n" + self._menu()
        if normalizado not in ("sim", "s", "confirmar", "ok", "confirmo"):
            return "Responda *sim* para confirmar ou *não* para cancelar, por favor."

        agendamento = estado["agendamento"]
        dia = date.fromisoformat(agendamento["data"])
        # Revalida na confirmação: outro cliente pode ter ocupado o horário
        # enquanto este confirmava.
        if agendamento["horario"] not in self.horarios_disponiveis(dia):
            estado["etapa"] = "aguardando_horario"
            disponiveis = self.horarios_disponiveis(dia)
            if not disponiveis:
                estado["etapa"] = "aguardando_dia"
                return ("Poxa, esse horário acabou de ser ocupado e não há outros "
                        "livres nesse dia. Escolha outro dia, por favor.")
            return ("Poxa, esse horário acabou de ser ocupado. "
                    "Horários livres: " + ", ".join(disponiveis) + ". Qual prefere?")

        codigo = self._gerar_codigo(cliente_id, agendamento)
        registro = {
            "codigo": codigo,
            "cliente_id": cliente_id,
            "servico": agendamento["servico"],
            "data": agendamento["data"],
            "horario": agendamento["horario"],
        }
        self.armazenamento.adicionar_agendamento(registro)
        estado.update(_estado_novo())
        return (
            "Agendamento confirmado! ✅\n"
            f"• Código: {codigo}\n"
            f"• Serviço: {registro['servico']}\n"
            f"• Dia: {dia.strftime('%d/%m/%Y')} ({DIAS_SEMANA[dia.weekday()]}) "
            f"às {registro['horario']}\n"
            f"• Local: {self.configuracao.endereco}\n"
            "Guarde o código e chegue com 5 minutos de antecedência. "
            "Até lá!"
        )

    # -- disponibilidade e código ---------------------------------------------

    def horarios_disponiveis(self, dia: date) -> list[str]:
        """Horários do dia ainda sem agendamento (agenda única, simples)."""
        ocupados = {
            agendamento["horario"]
            for agendamento in self.armazenamento.listar_agendamentos()
            if agendamento["data"] == dia.isoformat()
        }
        return [h for h in HORARIOS_ATENDIMENTO if h not in ocupados]

    @staticmethod
    def _gerar_codigo(cliente_id: str, agendamento: dict) -> str:
        """Código curto e determinístico a partir dos dados do agendamento."""
        base = "|".join((cliente_id, agendamento["servico"],
                         agendamento["data"], agendamento["horario"]))
        return "AGD-" + hashlib.sha256(base.encode("utf-8")).hexdigest()[:6].upper()
