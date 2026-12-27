"""Testes pytest do webhook estilo Cloud API, do lembrete e da demo.

Rodar com:  pytest -q
Somente biblioteca padrão (o servidor sobe numa porta livre, em localhost).
"""

import hashlib
import hmac
import json
import re
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import date

import pytest

from demo_agendamento import executar_demo
from motor import MotorAtendimento
from webhook import (
    criar_servidor,
    extrair_mensagens,
    gerar_lembretes,
    montar_resposta,
    payload_simulado,
    processar_payload,
)

# Sábado fixo, como em test_bot.py: 21/12/2026 é segunda-feira (aberto).
HOJE = date(2026, 12, 19)
DIA_AGENDAMENTO = date(2026, 12, 21)
CLIENTE = "5500000000000"  # fictício


def novo_motor() -> MotorAtendimento:
    return MotorAtendimento(hoje=HOJE)


def conversar(motor, *textos):
    """Envia textos como payloads Cloud API e devolve os corpos das respostas."""
    return [
        processar_payload(payload_simulado(CLIENTE, texto), motor)[0]["text"]["body"]
        for texto in textos
    ]


def agendar(motor):
    return conversar(
        motor, "Quero agendar", "1", "21/12/2026", "10:00", "sim"
    )[-1]


@contextmanager
def servidor_rodando(**kwargs):
    kwargs.setdefault("motor", novo_motor())
    servidor = criar_servidor(porta=0, **kwargs)
    fio = threading.Thread(target=servidor.serve_forever, daemon=True)
    fio.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_address[1]}"
    finally:
        servidor.shutdown()
        servidor.server_close()
        fio.join(timeout=5)


def pedir(url, dados=None, cabecalhos=None):
    """GET (sem dados) ou POST JSON; devolve (status, corpo em texto)."""
    pedido = urllib.request.Request(
        url,
        data=dados,
        headers={"Content-Type": "application/json", **(cabecalhos or {})},
        method="POST" if dados is not None else "GET",
    )
    try:
        with urllib.request.urlopen(pedido, timeout=5) as resposta:
            return resposta.status, resposta.read().decode()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode()


# -- extração e formato -------------------------------------------------------


def test_extrair_mensagens_texto_interativo_e_ignora_status():
    payload = payload_simulado(CLIENTE, "oi")
    valor = payload["entry"][0]["changes"][0]["value"]
    valor["messages"].append({
        "from": CLIENTE, "id": "wamid.demo2", "type": "interactive",
        "interactive": {"type": "button_reply",
                        "button_reply": {"id": "sim", "title": "Sim"}},
    })
    valor["messages"].append({"from": CLIENTE, "type": "image", "image": {}})
    valor["statuses"] = [{"id": "wamid.x", "status": "read"}]
    assert extrair_mensagens(payload) == [(CLIENTE, "oi"), (CLIENTE, "Sim")]
    assert extrair_mensagens({}) == []
    assert extrair_mensagens({"entry": [{"changes": [{"value": {
        "statuses": [{"status": "delivered"}]}}]}]}) == []


def test_montar_resposta_formato_cloud_api():
    assert montar_resposta(CLIENTE, "olá") == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": CLIENTE,
        "type": "text",
        "text": {"preview_url": False, "body": "olá"},
    }


# -- fluxo completo: confirmação, lembrete e handoff --------------------------


def test_agendamento_confirmacao_lembrete_e_handoff_via_payload():
    motor = novo_motor()
    confirmacao = agendar(motor)
    assert "Agendamento confirmado" in confirmacao
    codigo = re.search(r"AGD-[0-9A-F]{6}", confirmacao).group()

    lembretes = gerar_lembretes(motor, DIA_AGENDAMENTO)
    assert len(lembretes) == 1
    assert lembretes[0]["to"] == CLIENTE
    corpo = lembretes[0]["text"]["body"]
    assert "Lembrete" in corpo
    assert "Corte de cabelo" in corpo
    assert "21/12/2026 (segunda-feira) às 10:00" in corpo
    assert codigo in corpo

    respostas = conversar(motor, "Quero falar com um atendente")
    assert "atendente humano" in respostas[0]


def test_lembrete_padrao_e_o_da_vespera_e_vazio_sem_agendamento():
    motor = novo_motor()
    assert gerar_lembretes(motor) == []
    agendar(motor)  # segunda 21/12; "hoje" é sábado 19/12
    assert gerar_lembretes(motor) == []  # amanhã é domingo: nada agendado
    # Na véspera (domingo), o padrão já encontra o agendamento de segunda.
    motor_vespera = MotorAtendimento(
        armazenamento=motor.armazenamento, hoje=date(2026, 12, 20)
    )
    assert len(gerar_lembretes(motor_vespera)) == 1


def test_demo_agendamento_completa():
    transcricao = "\n".join(executar_demo(novo_motor()))
    assert "Agendamento confirmado" in transcricao
    assert re.search(r"AGD-[0-9A-F]{6}", transcricao)
    assert "21/12/2026" in transcricao
    assert "Lembrete" in transcricao
    assert "atendente humano" in transcricao


# -- HTTP: verificação, POST, erros e assinatura ------------------------------


def test_http_verificacao_do_webhook():
    with servidor_rodando(token_verificacao="token-teste") as base:
        status, corpo = pedir(
            f"{base}/webhook?hub.mode=subscribe"
            "&hub.verify_token=token-teste&hub.challenge=12345"
        )
        assert (status, corpo) == (200, "12345")
        status, _ = pedir(
            f"{base}/webhook?hub.mode=subscribe"
            "&hub.verify_token=errado&hub.challenge=12345"
        )
        assert status == 403
        assert pedir(f"{base}/outra-rota")[0] == 404


def test_http_post_processa_payload_e_rejeita_json_invalido():
    with servidor_rodando() as base:
        corpo = json.dumps(payload_simulado(CLIENTE, "oi")).encode()
        status, texto = pedir(f"{base}/webhook", dados=corpo)
        assert status == 200
        respostas = json.loads(texto)["respostas"]
        assert respostas[0]["to"] == CLIENTE
        assert "Catálogo e preços" in respostas[0]["text"]["body"]

        assert pedir(f"{base}/webhook", dados=b"nao-e-json")[0] == 400
        assert pedir(f"{base}/webhook", dados=b"[1, 2]")[0] == 400
        # Status de entrega/leitura: 200 sem resposta (não é mensagem).
        status, texto = pedir(f"{base}/webhook", dados=json.dumps(
            {"entry": [{"changes": [{"value": {
                "statuses": [{"status": "read"}]}}]}]}
        ).encode())
        assert (status, json.loads(texto)) == (200, {"respostas": []})


def test_http_assinatura_quando_segredo_definido():
    corpo = json.dumps(payload_simulado(CLIENTE, "oi")).encode()
    assinatura = "sha256=" + hmac.new(
        b"segredo-teste", corpo, hashlib.sha256
    ).hexdigest()
    with servidor_rodando(segredo_app="segredo-teste") as base:
        assert pedir(f"{base}/webhook", dados=corpo)[0] == 403
        status, _ = pedir(
            f"{base}/webhook", dados=corpo,
            cabecalhos={"X-Hub-Signature-256": assinatura},
        )
        assert status == 200


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
