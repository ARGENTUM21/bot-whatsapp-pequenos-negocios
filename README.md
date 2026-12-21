# Bot de atendimento para pequenos negócios (demonstração)

![Bot para Pequenos Negócios](docs/capa.svg)

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) [![testes](https://github.com/ARGENTUM21/bot-whatsapp-pequenos-negocios/actions/workflows/testes.yml/badge.svg)](https://github.com/ARGENTUM21/bot-whatsapp-pequenos-negocios/actions/workflows/testes.yml) ![licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green) ![testes](https://img.shields.io/badge/testes-22%20testes-brightgreen)

Motor de atendimento em Python para um pequeno negócio fictício ("Studio
Exemplo"): menu de opções, respostas automáticas por palavra-chave,
catálogo com preços, agendamento com validação de disponibilidade e
código de confirmação, e transferência para atendente humano quando o bot
não resolve. A conversa é simulada no console.

> **Honestidade primeiro:** isto é uma **demonstração/estudo local**. Não é
> uma integração oficial com o WhatsApp, não envia nem recebe mensagens
> reais e não usa nenhum número de telefone. Uma integração de verdade
> exige a **WhatsApp Business Platform (API oficial da Meta)** ou um
> provedor autorizado, com número comercial, conta verificada, regras de
> janela de atendimento e modelos de mensagem aprovados. O que este
> projeto mostra é a **lógica da conversa** pronta para ser ligada a essa
> API: o adaptador simulado de console ocupa exatamente o lugar onde o
> adaptador real (webhook + envio pela API oficial) entraria.

Sou desenvolvedor Python (ADS, Estácio), de Aracaju/SE, focado em
automação de processos, APIs e IA aplicada. GitHub:
[@ARGENTUM21](https://github.com/ARGENTUM21).

## Como rodar

Sem dependências — só a biblioteca padrão do Python 3.10+:

```bash
python bot.py --demo     # conversa roteirizada de demonstração
python bot.py            # simulação interativa: você faz o papel do cliente
python bot.py --banco atendimentos.db   # persiste estado e agenda em SQLite
python bot.py --help
```

Na simulação interativa, digite como um cliente escreveria ("qual o
horário?", "quanto custa a barba?", "quero agendar") ou use os números do
menu. Digite `sair` para encerrar.

## Exemplo real da demonstração

Saída de `python bot.py --demo` (a data do agendamento é calculada como o
próximo dia útil, então varia conforme o dia em que você rodar):

```text
=== Demonstração simulada (sem WhatsApp de verdade) ===

Cliente: Oi

Bot: Olá! Bem-vindo(a) ao Studio Exemplo. Como posso ajudar?

Digite o número da opção ou escreva sua dúvida:
1 – Catálogo e preços
2 – Agendar um serviço
3 – Horário e endereço
4 – Entrega
5 – Falar com atendente

Cliente: Qual o horário de funcionamento?

Bot: Funcionamos segunda a sábado, das 9h às 18h (fechado aos domingos).
Endereço: Rua das Flores, 123 – Centro (endereço fictício de exemplo).

Cliente: Quais os preços?

Bot: Catálogo do Studio Exemplo:

Serviços (agendáveis):
• Corte de cabelo — R$ 45,00 · 40 min
• Barba — R$ 35,00 · 30 min
• Corte + barba — R$ 70,00 · 60 min
• Manicure — R$ 40,00 · 45 min

Produtos:
• Pomada modeladora — R$ 29,90

Para agendar, digite *2* ou escreva "quero agendar".

Cliente: Quero agendar

Bot: Vamos agendar! Qual serviço você quer? Digite o número:
1 – Corte de cabelo (R$ 45,00)
2 – Barba (R$ 35,00)
3 – Corte + barba (R$ 70,00)
4 – Manicure (R$ 40,00)
(Digite *cancelar* para desistir.)

Cliente: 1

Bot: Corte de cabelo, anotado. Para qual dia? Digite no formato DD/MM/AAAA (ou "hoje" / "amanhã").

Cliente: 21/12/2026

Bot: Dia 21/12/2026 (segunda-feira). Horários livres: 09:00, 10:00, 11:00, 13:00, 14:00, 15:00, 16:00, 17:00. Qual você prefere?

Cliente: 10:00

Bot: Confira o agendamento:
• Serviço: Corte de cabelo
• Dia: 21/12/2026 (segunda-feira)
• Horário: 10:00
Posso confirmar? Responda *sim* ou *não*.

Cliente: sim

Bot: Agendamento confirmado! ✅
• Código: AGD-67D538
• Serviço: Corte de cabelo
• Dia: 21/12/2026 (segunda-feira) às 10:00
• Local: Rua das Flores, 123 – Centro (endereço fictício de exemplo)
Guarde o código e chegue com 5 minutos de antecedência. Até lá!

Cliente: Vocês fazem entrega?

Bot: Entregamos produtos na cidade em até 1 dia útil. Taxa de entrega: R$ 8,00 (grátis em compras a partir de R$ 80,00).

Cliente: Quero falar com um atendente

Bot: Certo! Vou transferir você para um atendente humano. Aguarde um instante, por favor. (Nesta demonstração não há atendente de verdade; digite *menu* para voltar ao bot.)
```

## O que o motor faz

- **Menu de opções** (1–5) e **respostas automáticas por
  palavra-chave/intenção**: horário de funcionamento, endereço, preço
  (do catálogo inteiro ou de um item citado, ex.: "quanto custa a
  barba?"), entrega, agendamento e atendente humano. A detecção ignora
  acentos e maiúsculas ("QUAL O ENDEREÇO?" funciona).
- **Catálogo** de serviços agendáveis e produtos, com preços formatados
  em real (R$ 45,00) e duração dos serviços.
- **Agendamento guiado**: escolher serviço (número ou nome) → dia
  (`DD/MM/AAAA`, "hoje" ou "amanhã") → horário entre os livres →
  confirmação com **código** (`AGD-XXXXXX`). Valida data passada, domingo
  (fechado), horário fora da grade e **conflito** com agendamento já
  existente — inclusive revalidando na hora de confirmar. `cancelar`
  interrompe o fluxo a qualquer momento.
- **Fallback para humano**: pedido explícito ("quero falar com um
  atendente", opção 5) ou após 2 mensagens seguidas não entendidas. Na
  "fila", o cliente pode digitar `menu` para voltar ao bot.
- **Estado por cliente**: cada cliente tem sua etapa da conversa isolada
  (um pode estar agendando enquanto outro só consulta preços), guardado
  em memória (`dict`) ou persistido em **SQLite** (`--banco`), junto com
  os agendamentos.

## Arquitetura: motor × adaptador

```text
cliente ──► adaptador ──► motor.processar(cliente_id, texto) ──► resposta
              │                                                    │
              └──────────────── entrega a resposta ◄───────────────┘
```

| Arquivo | Papel |
|---|---|
| `motor.py` | Lógica pura e testável da conversa: intenções, menu, catálogo, agendamento, fallback, estado por cliente (memória ou SQLite). Não faz rede nem imprime nada. |
| `adaptador_simulado.py` | Adaptador de console: recebe a "mensagem", chama o motor e mostra a resposta. Tem a conversa roteirizada (`--demo`) e o modo interativo. |
| `bot.py` | CLI (`--demo`, `--cliente`, `--banco`). |
| `test_bot.py` | Testes `unittest` do motor, do adaptador e da CLI. |

**Onde a integração real entraria:** um adaptador de verdade substituiria
o de console sem tocar no motor — o webhook da WhatsApp Business
Platform (ou do provedor) chamaria `motor.processar(numero_do_cliente,
texto_recebido)` e enviaria o retorno pela API oficial. O método
`AdaptadorSimuladoConsole.processar_mensagem_recebida` marca esse ponto
de ligação. Tokens, verificação de webhook, janela de 24h e modelos de
mensagem seriam responsabilidade desse adaptador real, que não faz parte
desta demonstração.

## Adaptando para um negócio real

Os dados do negócio ficam em `configuracao_exemplo()` no `motor.py`
(nome, horário, endereço, entrega e catálogo). Para outro negócio, monte
um `ConfiguracaoNegocio` com os dados dele e passe ao motor:

```python
from motor import ConfiguracaoNegocio, ItemCatalogo, MotorAtendimento

config = ConfiguracaoNegocio(
    nome="Minha Loja",
    horario_funcionamento="segunda a sexta, das 8h às 17h",
    endereco="Av. Central, 500 – Centro",
    info_entrega="Entregamos em até 2 dias úteis, taxa de R$ 10,00.",
    catalogo=(
        ItemCatalogo("Consulta", 120.00, duracao_min=30),
        ItemCatalogo("Produto X", 59.90, agendavel=False),
    ),
)
motor = MotorAtendimento(config)
print(motor.processar("cliente-1", "oi"))
```

## Limitações (de propósito, é um estudo)

- **Não é WhatsApp de verdade**: sem API oficial/provedor, nada é enviado
  ou recebido; a "transferência para humano" é simulada.
- **Intenções por palavras-chave**, sem IA/NLP: frases fora do vocabulário
  previsto caem no fallback. É simples, previsível e fácil de testar —
  mas não "entende" linguagem livre.
- **Agenda única e simples**: um agendamento por horário, grade fixa de
  horários, sem profissionais diferentes, sem duração ocupando vários
  horários, sem lembretes nem cancelamento pelo cliente depois de
  confirmado.
- **Dados fictícios** de exemplo; sem pagamentos, sem cadastro de cliente,
  sem autenticação.
- O código de confirmação é um resumo curto dos dados do agendamento,
  suficiente para a demonstração — não é um mecanismo de segurança.

## Testes

```bash
python -m unittest discover -v
```

22 testes cobrindo: detecção de intenções (incluindo acentos/caixa),
menu e catálogo com preços, preço de item específico, agendamento válido
com código, conflito de horário entre clientes, data inválida/passada/
domingo, horário e serviço inválidos, cancelamento no meio do fluxo,
fallback explícito e após mensagens não entendidas, isolamento de estado
entre clientes, persistência em SQLite, fluxo completo simulado pelo
adaptador e o `--demo` da CLI.

## Licença

MIT — veja [LICENSE](LICENSE). Copyright (c) 2026 Gianlucas Santos.
