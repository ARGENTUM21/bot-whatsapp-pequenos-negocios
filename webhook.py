"""Webhook local no estilo da WhatsApp Cloud API (demonstração/estudo).

Recebe, via ``http.server`` da biblioteca padrão, payloads no formato que a
WhatsApp Cloud API enviaria a um webhook (``entry[].changes[].value``
``.messages[]``), extrai ``(cliente_id, texto)``, chama
``MotorAtendimento.processar`` — reusando todo o fluxo de agendamento,
confirmação e handoff humano do ``motor.py`` — e devolve as respostas no
formato de mensagem de texto da Cloud API.

Diferenças para uma integração real, de propósito:

- **Nenhuma mensagem é enviada de verdade.** Na Cloud API, o webhook
  responderia ``200`` e o envio seria um ``POST`` separado à Graph API com
  token de acesso. Aqui as respostas voltam no corpo da resposta HTTP
  (``{"respostas": [...]}``) para a demo e os testes inspecionarem.
- **Sem credenciais reais.** O token de verificação do ``GET /webhook``
  vem de ``WHATSAPP_VERIFY_TOKEN`` (padrão fictício ``token-demo-local``).
  Se ``WHATSAPP_APP_SECRET`` estiver definido, o ``POST`` exige a assinatura
  ``X-Hub-Signature-256`` válida, como a Meta faz; sem ele, rode só em
  ``localhost`` (o padrão) e não exponha a porta.

Uso:
    python webhook.py                 # http://127.0.0.1:8000/webhook
    python demo_agendamento.py        # demo simulada completa, sem servidor manual

Somente biblioteca padrão do Python.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from motor import DIAS_SEMANA, MotorAtendimento

# Token fictício só para a verificação local do webhook funcionar sem
# nenhuma credencial de verdade. Numa integração real, defina
# WHATSAPP_VERIFY_TOKEN (e WHATSAPP_APP_SECRET) no ambiente.
TOKEN_VERIFICACAO_PADRAO = "token-demo-local"

# Teto do corpo do POST: payload de mensagem é pequeno; o resto é abuso/erro.
TAMANHO_MAXIMO_CORPO = 1_000_000


def payload_simulado(cliente_id: str, texto: str) -> dict:
    """Payload de mensagem recebida no formato da Cloud API (fictício).

    Serve para a demo e os testes montarem o que a Meta enviaria ao webhook,
    sem número, conta nem token reais.
    """
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "0",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {
                        "display_phone_number": "5500000000000",
                        "phone_number_id": "0",
                    },
                    "messages": [{
                        "from": cliente_id,
                        "id": "wamid.demo",
                        "timestamp": "0",
                        "type": "text",
                        "text": {"body": texto},
                    }],
                },
            }],
        }],
    }


def extrair_mensagens(payload: dict) -> list[tuple[str, str]]:
    """Extrai ``(cliente_id, texto)`` das mensagens de um payload Cloud API.

    Aceita texto e resposta interativa (botão/lista, pelo título ou id).
    Ignora o resto — em especial ``statuses`` (entregue/lido), que a Cloud
    API manda pelo mesmo webhook e não são mensagens do cliente.
    """
    mensagens: list[tuple[str, str]] = []
    for entrada in payload.get("entry") or []:
        if not isinstance(entrada, dict):
            continue
        for mudanca in entrada.get("changes") or []:
            if not isinstance(mudanca, dict):
                continue
            valor = mudanca.get("value") or {}
            if not isinstance(valor, dict):
                continue
            for mensagem in valor.get("messages") or []:
                if not isinstance(mensagem, dict):
                    continue
                cliente_id = str(mensagem.get("from") or "").strip()
                tipo = mensagem.get("type")
                if tipo == "text":
                    texto = (mensagem.get("text") or {}).get("body")
                elif tipo == "interactive":
                    interativo = mensagem.get("interactive") or {}
                    resposta = (interativo.get("button_reply")
                                or interativo.get("list_reply") or {})
                    texto = resposta.get("title") or resposta.get("id")
                else:
                    continue
                if cliente_id and isinstance(texto, str) and texto.strip():
                    mensagens.append((cliente_id, texto.strip()))
    return mensagens


def montar_resposta(cliente_id: str, texto: str) -> dict:
    """Mensagem de texto no formato de envio da Cloud API (não é enviada)."""
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": cliente_id,
        "type": "text",
        "text": {"preview_url": False, "body": texto},
    }


def processar_payload(payload: dict, motor: MotorAtendimento) -> list[dict]:
    """Liga o payload ao motor: uma resposta por mensagem recebida."""
    return [
        montar_resposta(cliente_id, motor.processar(cliente_id, texto))
        for cliente_id, texto in extrair_mensagens(payload)
    ]


def gerar_lembretes(
    motor: MotorAtendimento, dia: date | None = None
) -> list[dict]:
    """Lembretes (formato Cloud API) dos agendamentos de ``dia``.

    Por padrão, os de amanhã — ou seja, o lembrete da véspera. Numa
    integração real, um agendador (cron) chamaria isto uma vez por dia e
    enviaria cada item pela API oficial (fora da janela de 24h, com modelo
    de mensagem aprovado). Aqui só monta as mensagens; nada é enviado.
    """
    dia = dia or motor.hoje() + timedelta(days=1)
    lembretes = []
    for agendamento in motor.armazenamento.listar_agendamentos():
        if agendamento["data"] != dia.isoformat():
            continue
        texto = (
            f"Lembrete ⏰ Você tem {agendamento['servico']} no "
            f"{motor.configuracao.nome} dia {dia.strftime('%d/%m/%Y')} "
            f"({DIAS_SEMANA[dia.weekday()]}) às {agendamento['horario']}. "
            f"Código: {agendamento['codigo']}. "
            f"Endereço: {motor.configuracao.endereco}. "
            "Se precisar remarcar, responda por aqui ou peça um atendente."
        )
        lembretes.append(montar_resposta(agendamento["cliente_id"], texto))
    return lembretes


class ServidorWebhook(HTTPServer):
    """HTTPServer carregando o motor e os segredos (fictícios) da demo.

    Um pedido por vez, de propósito: o estado da conversa no motor é um
    ``dict`` simples, sem trava para acesso concorrente.
    """

    def __init__(self, endereco, motor, token_verificacao, segredo_app):
        super().__init__(endereco, ManipuladorWebhook)
        self.motor = motor
        self.token_verificacao = token_verificacao
        self.segredo_app = segredo_app


def criar_servidor(
    host: str = "127.0.0.1",
    porta: int = 8000,
    motor: MotorAtendimento | None = None,
    token_verificacao: str | None = None,
    segredo_app: str | None = None,
) -> ServidorWebhook:
    """Cria o servidor do webhook (``porta=0`` escolhe uma porta livre)."""
    if token_verificacao is None:
        token_verificacao = os.environ.get(
            "WHATSAPP_VERIFY_TOKEN", TOKEN_VERIFICACAO_PADRAO
        )
    if segredo_app is None:
        segredo_app = os.environ.get("WHATSAPP_APP_SECRET") or None
    return ServidorWebhook(
        (host, porta), motor or MotorAtendimento(),
        token_verificacao, segredo_app,
    )


class ManipuladorWebhook(BaseHTTPRequestHandler):
    """``GET /webhook`` verifica; ``POST /webhook`` recebe mensagens."""

    server: ServidorWebhook

    def do_GET(self) -> None:
        rota = urlparse(self.path)
        if rota.path != "/webhook":
            return self._responder_json(404, {"erro": "rota não encontrada"})
        parametros = parse_qs(rota.query)
        modo = (parametros.get("hub.mode") or [""])[0]
        token = (parametros.get("hub.verify_token") or [""])[0]
        desafio = (parametros.get("hub.challenge") or [""])[0]
        # Verificação que a Meta faz ao cadastrar o webhook: devolve o
        # hub.challenge se o token conferir.
        if modo == "subscribe" and desafio and hmac.compare_digest(
            token, self.server.token_verificacao
        ):
            return self._responder(200, desafio.encode(), "text/plain")
        return self._responder_json(403, {"erro": "verificação recusada"})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/webhook":
            return self._responder_json(404, {"erro": "rota não encontrada"})
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            tamanho = 0
        if tamanho <= 0 or tamanho > TAMANHO_MAXIMO_CORPO:
            return self._responder_json(413, {"erro": "corpo inválido"})
        corpo = self.rfile.read(tamanho)
        if self.server.segredo_app and not self._assinatura_valida(corpo):
            return self._responder_json(403, {"erro": "assinatura inválida"})
        try:
            payload = json.loads(corpo)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self._responder_json(400, {"erro": "JSON inválido"})
        if not isinstance(payload, dict):
            return self._responder_json(400, {"erro": "payload deve ser um objeto"})
        respostas = processar_payload(payload, self.server.motor)
        return self._responder_json(200, {"respostas": respostas})

    def _assinatura_valida(self, corpo: bytes) -> bool:
        esperada = "sha256=" + hmac.new(
            self.server.segredo_app.encode(), corpo, hashlib.sha256
        ).hexdigest()
        recebida = self.headers.get("X-Hub-Signature-256") or ""
        return hmac.compare_digest(recebida, esperada)

    def _responder_json(self, status: int, dados: dict) -> None:
        self._responder(
            status, json.dumps(dados, ensure_ascii=False).encode(),
            "application/json",
        )

    def _responder(self, status: int, corpo: bytes, tipo: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, formato, *args) -> None:
        pass  # demo/testes silenciosos; sem log de acesso


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Webhook local estilo WhatsApp Cloud API (demonstração: "
            "nenhuma mensagem real é enviada ou recebida)."
        )
    )
    parser.add_argument("--host", default="127.0.0.1",
                        help="endereço de escuta (padrão: 127.0.0.1, só local)")
    parser.add_argument("--porta", type=int, default=8000,
                        help="porta de escuta (padrão: 8000)")
    args = parser.parse_args(argv)

    servidor = criar_servidor(host=args.host, porta=args.porta)
    print(f"Webhook de demonstração em http://{args.host}:{args.porta}/webhook")
    print("Payloads estilo Cloud API entram; as respostas voltam no JSON.")
    print("Nada é enviado ao WhatsApp de verdade. Ctrl+C para encerrar.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
