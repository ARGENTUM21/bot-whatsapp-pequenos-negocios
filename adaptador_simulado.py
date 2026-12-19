"""Adaptador simulado de console (demonstração/estudo).

O motor de atendimento (``motor.py``) não sabe de onde as mensagens vêm.
Este adaptador simula, no terminal, o papel que um adaptador real teria:

1. receber a mensagem do cliente;
2. chamar ``motor.processar(cliente_id, texto)``;
3. entregar a resposta de volta ao cliente.

Numa integração de verdade, o passo 1 seria um webhook da WhatsApp
Business Platform (API oficial) ou de um provedor autorizado, e o passo 3
seria uma chamada à API oficial para enviar a resposta ao número do
cliente. Nada disso acontece aqui: não há rede, número de telefone nem
conta de WhatsApp envolvidos — é só uma simulação local para demonstrar e
testar a lógica da conversa.

Somente biblioteca padrão do Python.
"""

from __future__ import annotations

from datetime import timedelta

from motor import MotorAtendimento


class AdaptadorSimuladoConsole:
    """Simula o canal de mensagens no console, usando o motor de atendimento."""

    def __init__(
        self,
        motor: MotorAtendimento | None = None,
        cliente_id: str = "cliente-demo",
    ) -> None:
        self.motor = motor or MotorAtendimento()
        self.cliente_id = cliente_id

    def processar_mensagem_recebida(self, cliente_id: str, texto: str) -> str:
        """Ponto onde um adaptador real ligaria o canal ao motor.

        Um webhook real chamaria este método com o identificador do cliente
        (por exemplo, o número de telefone) e o texto recebido, e depois
        enviaria o retorno pela API oficial. Aqui, quem chama é o console.
        """
        return self.motor.processar(cliente_id, texto)

    def conversar(
        self, mensagens: list[str], cliente_id: str | None = None
    ) -> list[tuple[str, str]]:
        """Roda uma conversa roteirizada e devolve a transcrição.

        Retorna uma lista de ``("cliente", texto)`` / ``("bot", resposta)``,
        o que facilita testar o fluxo completo sem terminal.
        """
        cliente = cliente_id or self.cliente_id
        transcricao: list[tuple[str, str]] = []
        for mensagem in mensagens:
            transcricao.append(("cliente", mensagem))
            resposta = self.processar_mensagem_recebida(cliente, mensagem)
            transcricao.append(("bot", resposta))
        return transcricao

    def mensagens_da_demo(self) -> list[str]:
        """Roteiro da demonstração, com uma data futura válida (não domingo)."""
        dia = self.motor.hoje() + timedelta(days=1)
        while dia.weekday() == 6:  # domingo: fechado
            dia += timedelta(days=1)
        return [
            "Oi",
            "Qual o horário de funcionamento?",
            "Quais os preços?",
            "Quero agendar",
            "1",
            dia.strftime("%d/%m/%Y"),
            "10:00",
            "sim",
            "Vocês fazem entrega?",
            "Quero falar com um atendente",
        ]

    def executar_demo(self) -> list[tuple[str, str]]:
        """Imprime a conversa roteirizada da demo e devolve a transcrição."""
        transcricao = self.conversar(self.mensagens_da_demo())
        print("=== Demonstração simulada (sem WhatsApp de verdade) ===\n")
        for autor, texto in transcricao:
            rotulo = "Cliente" if autor == "cliente" else "Bot"
            print(f"{rotulo}: {texto}\n")
        return transcricao

    def executar_interativo(self) -> None:
        """Conversa interativa no terminal, como se fosse o cliente."""
        print("=== Simulação interativa (digite 'sair' para encerrar) ===\n")
        print(f"Bot: {self.processar_mensagem_recebida(self.cliente_id, 'oi')}\n")
        while True:
            try:
                mensagem = input("Você: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nAté logo!")
                return
            if mensagem.lower() in ("sair", "quit", "exit"):
                print("Bot: Até logo! Obrigado pelo contato.")
                return
            if not mensagem:
                continue
            resposta = self.processar_mensagem_recebida(self.cliente_id, mensagem)
            print(f"\nBot: {resposta}\n")
