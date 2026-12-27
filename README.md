# Bot de atendimento para pequenos negócios (demonstração)

![Bot para Pequenos Negócios](docs/capa.svg)

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) [![testes](https://github.com/ARGENTUM21/bot-whatsapp-pequenos-negocios/actions/workflows/testes.yml/badge.svg)](https://github.com/ARGENTUM21/bot-whatsapp-pequenos-negocios/actions/workflows/testes.yml) ![licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green) ![testes](https://img.shields.io/badge/testes-30%20testes-brightgreen)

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
> API: o adaptador de console e o webhook local estilo Cloud API ocupam
> exatamente o lugar onde o adaptador real (webhook + envio pela API
> oficial) entraria — falta só o envio de verdade, com credenciais reais.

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

## Demo de agendamento via webhook (simulado)

Além do console, há um webhook local (`webhook.py`, só `http.server` da
biblioteca padrão) que recebe payloads no **formato da WhatsApp Cloud
API** (`entry[].changes[].value.messages[]`), extrai cliente e texto,
chama o mesmo `motor.processar(...)` e devolve as respostas no formato de
mensagem de texto da Cloud API. O script `demo_agendamento.py` exercita o
fluxo inteiro sem você precisar subir servidor nem montar payload na mão:

```bash
python demo_agendamento.py   # confirmação + lembrete + handoff, simulados
python webhook.py            # webhook em http://127.0.0.1:8000/webhook
```

A demo sobe o webhook numa porta livre e envia, como payloads estilo
Cloud API de um cliente fictício: `Oi` → `Quero agendar` → serviço → dia
(próximo dia aberto) → `10:00` → `sim`, até a **confirmação** com código
`AGD-XXXXXX`. Em seguida monta o **lembrete** da véspera a partir do
agendamento salvo (`gerar_lembretes(motor)` pega por padrão os
agendamentos de amanhã) e fecha com o **handoff humano** ("Quero falar
com um atendente"). Trecho real da saída:

```text
Cliente: sim
Bot: Agendamento confirmado! ✅
• Código: AGD-0C1E2D
• Serviço: Corte de cabelo
• Dia: 28/12/2026 (segunda-feira) às 10:00
...

=== Lembrete (como seria enviado na véspera) ===
Lembrete ⏰ Você tem Corte de cabelo no Studio Exemplo dia 28/12/2026
(segunda-feira) às 10:00. Código: AGD-0C1E2D. ...
```

Com o servidor de pé, dá para testar na mão (payload resumido; o formato
completo está em `payload_simulado()` no `webhook.py`):

```bash
curl -s -X POST http://127.0.0.1:8000/webhook -H 'Content-Type: application/json' -d '{
  "object": "whatsapp_business_account",
  "entry": [{"changes": [{"field": "messages", "value": {
    "messaging_product": "whatsapp",
    "messages": [{"from": "5500000000000", "type": "text",
                  "text": {"body": "quero agendar"}}]
  }}]}]
}'
# -> {"respostas": [{"messaging_product": "whatsapp", "to": "5500000000000",
#      "type": "text", "text": {"body": "Vamos agendar! ..."}}]}
```

O que continua simulado, sem maquiagem:

- **Nada é enviado ao WhatsApp.** Na Cloud API de verdade, o webhook
  responderia `200` e o envio seria um `POST` separado à Graph API com
  token de acesso; aqui as respostas voltam no JSON da resposta HTTP para
  a demo/testes inspecionarem. O lembrete idem: é só montado — um
  agendador (cron) + envio pela API oficial (com modelo aprovado fora da
  janela de 24h) seriam o passo real.
- **Sem credenciais reais.** A verificação `GET /webhook`
  (`hub.mode`/`hub.verify_token`/`hub.challenge`, como a Meta faz) usa
  `WHATSAPP_VERIFY_TOKEN` ou o padrão fictício `token-demo-local`. Se
  `WHATSAPP_APP_SECRET` estiver definido, o `POST` exige assinatura
  `X-Hub-Signature-256` válida; sem ele, o servidor escuta só em
  `127.0.0.1` — não exponha a porta.
- Mensagens de status (entregue/lido) e tipos não-texto são ignorados;
  resposta interativa (botão/lista) entra pelo título/id. JSON inválido
  recebe `400`, corpo grande demais `413`, rota errada `404`.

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
| `webhook.py` | Adaptador HTTP local estilo WhatsApp Cloud API: verificação `GET`, recepção de payloads, respostas em formato Cloud API e montagem do lembrete da véspera. Não envia nada de verdade. |
| `demo_agendamento.py` | Demo simulada completa pelo webhook: agendamento com confirmação, lembrete e handoff humano. |
| `bot.py` | CLI (`--demo`, `--cliente`, `--banco`). |
| `test_bot.py` / `test_webhook.py` | Testes do motor/adaptador/CLI e do webhook/lembrete/demo. |

**Onde a integração real entraria:** o `webhook.py` já ocupa o lugar do
adaptador de verdade sem tocar no motor — falta só a última milha:
enviar as respostas (e o lembrete, via cron) pela API oficial com token
de acesso, respeitando janela de 24h e modelos de mensagem aprovados.
Isso exige conta/número comerciais verificados e não faz parte desta
demonstração.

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
  horários e sem cancelamento pelo cliente depois de confirmado. O
  lembrete da véspera é só montado (`gerar_lembretes`); não há agendador
  nem envio real.
- **Dados fictícios** de exemplo; sem pagamentos, sem cadastro de cliente,
  sem autenticação.
- O código de confirmação é um resumo curto dos dados do agendamento,
  suficiente para a demonstração — não é um mecanismo de segurança.

## Testes

```bash
pytest -q
```

30 testes cobrindo: detecção de intenções (incluindo acentos/caixa),
menu e catálogo com preços, preço de item específico, agendamento válido
com código, conflito de horário entre clientes, data inválida/passada/
domingo, horário e serviço inválidos, cancelamento no meio do fluxo,
fallback explícito e após mensagens não entendidas, isolamento de estado
entre clientes, persistência em SQLite, fluxo completo simulado pelo
adaptador, o `--demo` da CLI e, no webhook, extração de payload Cloud API
(texto, interativo, status ignorado), confirmação + lembrete + handoff
via payload, lembrete padrão da véspera, demo de agendamento,
verificação `GET`, JSON inválido e assinatura `X-Hub-Signature-256`.

## Licença

MIT — veja [LICENSE](LICENSE). Copyright (c) 2026 Gianlucas Santos.
