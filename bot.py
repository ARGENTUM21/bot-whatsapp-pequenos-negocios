"""CLI da demonstração do bot de atendimento para pequenos negócios.

Uso:
    python bot.py            # simulação interativa no console
    python bot.py --demo     # conversa roteirizada de demonstração
    python bot.py --banco atendimentos.db   # persiste estado/agenda em SQLite

Isto é uma demonstração/estudo local: não é uma integração oficial com o
WhatsApp e nenhuma mensagem real é enviada ou recebida. Veja o README.

Somente biblioteca padrão do Python.
"""

from __future__ import annotations

import argparse

from adaptador_simulado import AdaptadorSimuladoConsole
from motor import ArmazenamentoMemoria, ArmazenamentoSQLite, MotorAtendimento


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Bot de atendimento para pequenos negócios (demonstração local, "
            "sem integração real com o WhatsApp)."
        )
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="roda uma conversa roteirizada de demonstração e encerra",
    )
    parser.add_argument(
        "--cliente",
        default="cliente-console",
        help="identificador do cliente simulado (padrão: cliente-console)",
    )
    parser.add_argument(
        "--banco",
        metavar="ARQUIVO.db",
        help="arquivo SQLite para persistir estado e agendamentos "
             "(padrão: apenas em memória)",
    )
    args = parser.parse_args(argv)

    if args.demo:
        # A demo sempre começa do zero, para o roteiro ser reproduzível.
        AdaptadorSimuladoConsole(MotorAtendimento()).executar_demo()
        return 0

    armazenamento = (
        ArmazenamentoSQLite(args.banco) if args.banco else ArmazenamentoMemoria()
    )
    motor = MotorAtendimento(armazenamento=armazenamento)
    AdaptadorSimuladoConsole(motor, cliente_id=args.cliente).executar_interativo()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
