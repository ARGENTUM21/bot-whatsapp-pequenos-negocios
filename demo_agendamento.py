"""Demo simulada de agendamento pelo webhook (confirmação, lembrete, handoff).

Sobe o webhook local (``webhook.py``) numa porta livre, envia payloads no
formato da WhatsApp Cloud API como se fossem mensagens de um cliente e
imprime a conversa inteira:

1. agendamento guiado até a **confirmação** com código;
2. **lembrete** da véspera montado a partir do agendamento salvo;
3. **handoff humano** ("quero falar com um atendente").

É tudo simulado: nenhum número, conta ou token real, nenhuma mensagem sai
da máquina. O fluxo da conversa é o do ``motor.py``, sem duplicação.

Uso:
    python demo_agendamento.py

Somente biblioteca padrão do Python.
"""

from __future__ import annotations

import json
import threading
import urllib.request
from datetime import timedelta

from motor import MotorAtendimento
from webhook import criar_servidor, gerar_lembretes, payload_simulado

# Número fictício do cliente simulado (não é um telefone de verdade).
CLIENTE_DEMO = "5500000000000"


def _proximo_dia_aberto(motor: MotorAtendimento):
    """Amanhã, pulando domingo (fechado) — para a demo sempre agendar."""
    dia = motor.hoje() + timedelta(days=1)
    while dia.weekday() == 6:
        dia += timedelta(days=1)
    return dia


def _enviar(url: str, texto: str) -> str:
    """POSTa um payload estilo Cloud API e devolve o texto da resposta."""
    pedido = urllib.request.Request(
        url,
        data=json.dumps(payload_simulado(CLIENTE_DEMO, texto)).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(pedido, timeout=5) as resposta:
        dados = json.loads(resposta.read())
    return dados["respostas"][0]["text"]["body"]


def executar_demo(motor: MotorAtendimento | None = None) -> list[str]:
    """Roda a demo completa e devolve as linhas da transcrição."""
    motor = motor or MotorAtendimento()
    dia = _proximo_dia_aberto(motor)
    servidor = criar_servidor(porta=0, motor=motor)
    fio = threading.Thread(target=servidor.serve_forever, daemon=True)
    fio.start()
    url = f"http://127.0.0.1:{servidor.server_address[1]}/webhook"
    linhas = ["=== Demo de agendamento via webhook (simulado, sem WhatsApp real) ===", ""]
    try:
        for texto in ("Oi", "Quero agendar", "1",
                      dia.strftime("%d/%m/%Y"), "10:00", "sim"):
            linhas.append(f"Cliente: {texto}")
            linhas.append(f"Bot: {_enviar(url, texto)}")
            linhas.append("")

        linhas.append("=== Lembrete (como seria enviado na véspera) ===")
        lembretes = gerar_lembretes(motor, dia)
        linhas += [item["text"]["body"] for item in lembretes] or ["(nenhum)"]
        linhas.append("")

        linhas.append("=== Handoff humano ===")
        texto = "Quero falar com um atendente"
        linhas.append(f"Cliente: {texto}")
        linhas.append(f"Bot: {_enviar(url, texto)}")
    finally:
        servidor.shutdown()
        servidor.server_close()
        fio.join(timeout=5)
    return linhas


def main() -> int:
    print("\n".join(executar_demo()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
