"""Testes do motor de atendimento e do adaptador simulado.

Rodar com:  python -m unittest discover -v
Somente biblioteca padrão.
"""

import io
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

import bot
from adaptador_simulado import AdaptadorSimuladoConsole
from motor import (
    ArmazenamentoSQLite,
    MotorAtendimento,
    detectar_intencao,
    formatar_preco,
)

# Sábado fixo: o agendamento válido cai na segunda-feira 21/12/2026 e
# 20/12/2026 é domingo (fechado).
HOJE = date(2026, 12, 19)
DIA_VALIDO = "21/12/2026"


def novo_motor(**kwargs) -> MotorAtendimento:
    kwargs.setdefault("hoje", HOJE)
    return MotorAtendimento(**kwargs)


def agendar(motor, cliente, servico="1", dia=DIA_VALIDO, horario="10:00"):
    """Percorre o fluxo completo de agendamento e devolve a confirmação."""
    motor.processar(cliente, "quero agendar")
    motor.processar(cliente, servico)
    motor.processar(cliente, dia)
    motor.processar(cliente, horario)
    return motor.processar(cliente, "sim")


class TestIntencoes(unittest.TestCase):
    def test_intencoes_principais(self):
        casos = {
            "Qual o horário de funcionamento?": "horario",
            "Que horas vocês abrem?": "horario",
            "Onde fica? Qual o endereço?": "endereco",
            "Quanto custa o corte?": "preco",
            "Me manda o catálogo": "preco",
            "Vocês fazem entrega?": "entrega",
            "Quero agendar um corte": "agendamento",
            "Quero marcar para amanhã": "agendamento",
            "Quero falar com um atendente": "humano",
            "Oi, tudo bem?": "saudacao",
            "menu": "menu",
            "blablabla xyz": "desconhecida",
        }
        for mensagem, esperada in casos.items():
            with self.subTest(mensagem=mensagem):
                self.assertEqual(detectar_intencao(mensagem), esperada)

    def test_ignora_acentos_e_caixa(self):
        self.assertEqual(detectar_intencao("QUAL O ENDEREÇO?"), "endereco")
        self.assertEqual(detectar_intencao("voces fazem ENTREGA"), "entrega")

    def test_respostas_automaticas(self):
        motor = novo_motor()
        self.assertIn("segunda a sábado", motor.processar("c1", "qual o horário?"))
        self.assertIn("Rua das Flores", motor.processar("c1", "qual o endereço?"))
        self.assertIn("Taxa de entrega", motor.processar("c1", "fazem entrega?"))


class TestMenuECatalogo(unittest.TestCase):
    def test_saudacao_mostra_menu(self):
        resposta = novo_motor().processar("c1", "oi")
        for opcao in ("1 – Catálogo", "2 – Agendar", "5 – Falar com atendente"):
            self.assertIn(opcao, resposta)

    def test_opcoes_numericas_do_menu(self):
        motor = novo_motor()
        self.assertIn("Catálogo", motor.processar("c1", "1"))
        self.assertIn("segunda a sábado", motor.processar("c1", "3"))
        self.assertIn("Entregamos", motor.processar("c1", "4"))
        self.assertIn("Vamos agendar", motor.processar("c2", "2"))
        self.assertIn("atendente humano", motor.processar("c3", "5"))

    def test_catalogo_com_precos(self):
        resposta = novo_motor().processar("c1", "quais os preços?")
        self.assertIn("Corte de cabelo — R$ 45,00", resposta)
        self.assertIn("Corte + barba — R$ 70,00", resposta)
        self.assertIn("Pomada modeladora — R$ 29,90", resposta)

    def test_preco_de_item_especifico(self):
        motor = novo_motor()
        self.assertEqual(
            motor.processar("c1", "quanto custa a barba?"), "Barba: R$ 35,00."
        )
        # Nome mais longo vence: "corte + barba" não é só "barba".
        self.assertEqual(
            motor.processar("c1", "qual o valor do corte + barba?"),
            "Corte + barba: R$ 70,00.",
        )

    def test_formatar_preco(self):
        self.assertEqual(formatar_preco(45), "R$ 45,00")
        self.assertEqual(formatar_preco(1234.5), "R$ 1.234,50")


class TestAgendamento(unittest.TestCase):
    def test_agendamento_valido_gera_codigo(self):
        motor = novo_motor()
        confirmacao = agendar(motor, "c1")
        self.assertIn("Agendamento confirmado", confirmacao)
        self.assertRegex(confirmacao, r"AGD-[0-9A-F]{6}")
        self.assertIn("21/12/2026 (segunda-feira) às 10:00", confirmacao)
        agendamentos = motor.armazenamento.listar_agendamentos()
        self.assertEqual(len(agendamentos), 1)
        self.assertEqual(agendamentos[0]["servico"], "Corte de cabelo")

    def test_escolha_de_servico_por_nome_e_data_relativa(self):
        motor = novo_motor()
        motor.processar("c1", "quero agendar")
        resposta = motor.processar("c1", "manicure")
        self.assertIn("Manicure, anotado", resposta)
        resposta = motor.processar("c1", "amanhã")  # domingo: fechado
        self.assertIn("domingos estamos fechados", resposta)

    def test_conflito_de_horario(self):
        motor = novo_motor()
        agendar(motor, "c1", horario="10:00")
        motor.processar("c2", "quero agendar")
        motor.processar("c2", "2")
        resposta = motor.processar("c2", DIA_VALIDO)
        self.assertNotIn("10:00", resposta)  # ocupado não é oferecido
        resposta = motor.processar("c2", "10:00")
        self.assertIn("já está ocupado", resposta)
        # Consegue concluir em outro horário livre.
        motor.processar("c2", "11:00")
        confirmacao = motor.processar("c2", "sim")
        self.assertIn("Agendamento confirmado", confirmacao)
        self.assertEqual(len(motor.armazenamento.listar_agendamentos()), 2)

    def test_data_invalida_passada_e_domingo(self):
        motor = novo_motor()
        motor.processar("c1", "quero agendar")
        motor.processar("c1", "1")
        self.assertIn("Não entendi a data", motor.processar("c1", "semana que vem"))
        self.assertIn("já passou", motor.processar("c1", "18/12/2026"))
        self.assertIn("domingos estamos fechados",
                      motor.processar("c1", "20/12/2026"))
        # Continua no fluxo e aceita uma data válida em seguida.
        self.assertIn("Horários livres", motor.processar("c1", DIA_VALIDO))

    def test_horario_invalido_e_servico_invalido(self):
        motor = novo_motor()
        motor.processar("c1", "quero agendar")
        self.assertIn("Não reconheci esse serviço", motor.processar("c1", "9"))
        motor.processar("c1", "1")
        motor.processar("c1", DIA_VALIDO)
        self.assertIn("Horário inválido", motor.processar("c1", "12:00"))  # almoço
        self.assertIn("Horário inválido", motor.processar("c1", "dez horas"))

    def test_cancelar_no_meio_do_fluxo(self):
        motor = novo_motor()
        motor.processar("c1", "quero agendar")
        motor.processar("c1", "1")
        resposta = motor.processar("c1", "cancelar")
        self.assertIn("cancelei", resposta)
        self.assertEqual(motor.armazenamento.listar_agendamentos(), [])

    def test_recusar_confirmacao(self):
        motor = novo_motor()
        motor.processar("c1", "quero agendar")
        motor.processar("c1", "1")
        motor.processar("c1", DIA_VALIDO)
        motor.processar("c1", "10:00")
        resposta = motor.processar("c1", "não")
        self.assertIn("cancelado", resposta)
        self.assertEqual(motor.armazenamento.listar_agendamentos(), [])


class TestFallbackHumano(unittest.TestCase):
    def test_pedido_explicito_de_atendente(self):
        motor = novo_motor()
        resposta = motor.processar("c1", "quero falar com um atendente")
        self.assertIn("transferir você para um atendente humano", resposta)
        # Na fila, mensagens seguintes recebem o aviso de espera.
        self.assertIn("fila", motor.processar("c1", "alguém aí?"))
        # E dá para voltar ao bot.
        self.assertIn("Voltei", motor.processar("c1", "menu"))

    def test_fallback_apos_mensagens_nao_entendidas(self):
        motor = novo_motor()
        primeira = motor.processar("c1", "asdf qwer")
        self.assertIn("não entendi", primeira)
        segunda = motor.processar("c1", "zxcv asdf")
        self.assertIn("atendente humano", segunda)

    def test_mensagem_conhecida_zera_contador(self):
        motor = novo_motor()
        motor.processar("c1", "asdf qwer")            # 1 desconhecida
        motor.processar("c1", "qual o endereço?")     # conhecida: zera
        resposta = motor.processar("c1", "asdf qwer")  # volta a ser a 1ª
        self.assertIn("não entendi", resposta)
        self.assertNotIn("transferir", resposta)


class TestEstadoPorCliente(unittest.TestCase):
    def test_clientes_nao_se_misturam(self):
        motor = novo_motor()
        motor.processar("c1", "quero agendar")   # c1 entra no fluxo
        resposta_c2 = motor.processar("c2", "oi")  # c2 continua no menu
        self.assertIn("Catálogo e preços", resposta_c2)
        resposta_c1 = motor.processar("c1", "1")  # c1 escolhe o serviço
        self.assertIn("Para qual dia?", resposta_c1)

    def test_persistencia_sqlite(self):
        with tempfile.TemporaryDirectory() as pasta:
            banco = Path(pasta) / "atendimentos.db"
            motor = novo_motor(armazenamento=ArmazenamentoSQLite(banco))
            confirmacao = agendar(motor, "c1")
            codigo = re.search(r"AGD-[0-9A-F]{6}", confirmacao).group()
            motor.armazenamento.fechar()

            # Nova instância, mesmo arquivo: agendamento continua lá e
            # o horário segue ocupado para outro cliente.
            motor2 = novo_motor(armazenamento=ArmazenamentoSQLite(banco))
            agendamentos = motor2.armazenamento.listar_agendamentos()
            self.assertEqual([a["codigo"] for a in agendamentos], [codigo])
            self.assertNotIn(
                "10:00", motor2.horarios_disponiveis(date(2026, 12, 21))
            )
            motor2.armazenamento.fechar()


class TestFluxoCompletoSimulado(unittest.TestCase):
    def test_conversa_roteirizada_via_adaptador(self):
        adaptador = AdaptadorSimuladoConsole(novo_motor())
        transcricao = adaptador.conversar([
            "Oi",
            "Qual o horário de funcionamento?",
            "Quais os preços?",
            "Quero agendar",
            "1",
            DIA_VALIDO,
            "10:00",
            "sim",
            "Vocês fazem entrega?",
            "Quero falar com um atendente",
        ])
        respostas = [texto for autor, texto in transcricao if autor == "bot"]
        self.assertEqual(len(respostas), 10)
        self.assertIn("Catálogo e preços", respostas[0])
        self.assertIn("segunda a sábado", respostas[1])
        self.assertIn("R$ 45,00", respostas[2])
        self.assertRegex(respostas[7],
                         r"(?s)Agendamento confirmado.*AGD-[0-9A-F]{6}")
        self.assertIn("Taxa de entrega", respostas[8])
        self.assertIn("atendente humano", respostas[9])

    def test_demo_da_cli(self):
        saida = io.StringIO()
        with redirect_stdout(saida):
            codigo_saida = bot.main(["--demo"])
        texto = saida.getvalue()
        self.assertEqual(codigo_saida, 0)
        self.assertIn("Demonstração simulada", texto)
        self.assertRegex(texto, r"AGD-[0-9A-F]{6}")


if __name__ == "__main__":
    unittest.main()
