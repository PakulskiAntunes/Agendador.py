# Agendador RPA — Orquestrador Anti-Sobreposição

Centraliza o agendamento e a execução dos robôs RPA, garantindo que nenhum robô seja iniciado em sobreposição com outro da mesma sequência. Inclui retentativas automáticas, alertas por e-mail com screenshot e interface gráfica para controle manual.

## Funcionalidades

- Agendamento de sequências de robôs em horários pré-definidos
- Controle de concorrência via `RLock` — nenhum robô roda duas vezes ao mesmo tempo
- Retentativas automáticas (até 2 tentativas, intervalo de 3 minutos)
- Timeout de 1 hora por robô com encerramento forçado do processo
- Alerta por e-mail com screenshot em caso de falha após todas as tentativas
- Suspensão automática nos fins de semana e reconfiguração na segunda-feira
- Interface gráfica (Tkinter) com painel de logs em tempo real

## Pré-requisitos

- Python 3.10+
- Windows (obrigatório — usa `subprocess.CREATE_NO_WINDOW` e caminhos Win32)
- Acesso ao módulo local `email365` configurado com conta Microsoft 365

## Instalação

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt`:
```
schedule>=1.2
pyautogui>=0.9
Pillow>=10.0
python-dotenv>=1.0
```

## Configuração

```bash
cp .env.example .env
```

Edite o `.env` com os caminhos reais do seu ambiente. O arquivo `.env` está no `.gitignore` e **nunca deve ser commitado**.

## Execução

```bash
python agendador.py
```

A janela abre com status **PARADO**. Clique em **▶️ INICIAR** para ativar o agendador.

## Agenda padrão (dias úteis)

| Horário | Sequência | Observação |
|---|---|---|
| 06:15 | Vivo → Assobens | Abertura |
| 10:50 | Jeep | |
| 11:00 | Mercedes → MercedesPg → Mecasul | Acesso com restrições ativas |
| 11:20 | Toyota | |
| 11:40 | Potencial_Chassi | |
| 12:05 | Mercedes → Mecasul | |
| 12:10 | Jeep | |
| 12:30 | Toyota | |
| 13:50 | JeepPg | |
| 15:30 | Jeep | |
| 19:20 | Assobens | |
| 08:30 / 11:50 / 16:30 | Bradesco → Banrisul → Itaú | **Desativado** |

## Variáveis de ambiente

| Variável | Descrição |
|---|---|
| `AGENDADOR_PYTHON_EXE` | Caminho do interpretador Python do venv |
| `AGENDADOR_PASTA_PRINTS` | Pasta para salvar screenshots de erro |
| `AGENDADOR_ICONE_PATH` | Caminho do ícone da janela (opcional) |
| `AGENDADOR_EMAIL_DESTINO` | E-mail(s) de alerta, separados por vírgula |
| `AGENDADOR_ROBO_*` | Caminho do script de cada robô |

Consulte `.env.example` para a lista completa.

## Segurança

- Todos os caminhos e e-mails ficam exclusivamente no `.env` (nunca no código)
- Usar conta de serviço com privilégio mínimo — nunca conta de administrador de domínio
- A pasta de screenshots pode conter dados sensíveis da tela; restringir acesso ao usuário de serviço
- Verificar se o módulo `email365` utiliza TLS/STARTTLS no envio
