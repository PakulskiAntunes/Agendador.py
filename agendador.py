import schedule
import time
import subprocess
from PIL import Image
from tkinter import PhotoImage
from email365 import enviar_email
from datetime import datetime, date
import os
import traceback
import pyautogui as p
import tkinter as tk
from tkinter import scrolledtext
import threading
import sys
from threading import RLock
import queue
from dotenv import load_dotenv

load_dotenv()

# ==============================
# CONFIGURAÇÕES — carregadas via .env
# ==============================

PASTA_PRINTS = os.environ.get("AGENDADOR_PASTA_PRINTS", r"C:\RPA\prints")
os.makedirs(PASTA_PRINTS, exist_ok=True)

PYTHON_EXE = os.environ["AGENDADOR_PYTHON_EXE"]
ICONE_PATH = os.environ.get("AGENDADOR_ICONE_PATH", "")

EMAIL_DESTINO = [e.strip() for e in os.environ["AGENDADOR_EMAIL_DESTINO"].split(",")]

ROBOS = {
    "Vivo":             os.environ["AGENDADOR_ROBO_VIVO"],
    "JeepPg":           os.environ["AGENDADOR_ROBO_JEEPPG"],
    "Banrisul":         os.environ["AGENDADOR_ROBO_BANRISUL"],
    "Bradesco":         os.environ["AGENDADOR_ROBO_BRADESCO"],
    "Itau":             os.environ["AGENDADOR_ROBO_ITAU"],
    "Mercedes":         os.environ["AGENDADOR_ROBO_MERCEDES"],
    "MercedesPg":       os.environ["AGENDADOR_ROBO_MERCEDESPG"],
    "Mecasul":          os.environ["AGENDADOR_ROBO_MECASUL"],
    "Jeep":             os.environ["AGENDADOR_ROBO_JEEP"],
    "Assobens":         os.environ["AGENDADOR_ROBO_ASSOBENS"],
    "Toyota":           os.environ["AGENDADOR_ROBO_TOYOTA"],
    "Potencial_Chassi": os.environ["AGENDADOR_ROBO_POTENCIAL_CHASSI"],
}

# ==============================
# VARIÁVEIS GLOBAIS
# ==============================

logs = []
log_box = None
status_label = None
PARAR_AGENDADOR = threading.Event()
DATA_ATUAL = date.today()
thread_agendador = None

robo_lock = RLock()
executando = {}
fila_espera = queue.Queue()


# ==============================
# FUNÇÕES DE APOIO
# ==============================

def atualizar_log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    log_msg = f"{ts} - {msg}\n"
    logs.append(log_msg.strip())

    if log_box:
        log_box.config(state=tk.NORMAL)
        log_box.insert(tk.END, log_msg)
        log_box.yview(tk.END)
        log_box.config(state=tk.DISABLED)
    else:
        print(log_msg.strip())


def esta_executando(nome):
    return executando.get(nome, False)


def marcar_executando(nome, estado=True):
    executando[nome] = estado


def tirar_print(prefixo: str = "erro") -> str:
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    caminho = os.path.join(PASTA_PRINTS, f"{prefixo}_{ts}.png")
    try:
        img = p.screenshot()
        img.save(caminho)
        atualizar_log(f"[Screenshot] Print salvo: {os.path.basename(caminho)}")
        return caminho
    except Exception as e:
        atualizar_log(f"[Screenshot] Falha: {e}")
        return None


def enviar_alerta_erro(robot_nome: str, excecao: Exception, caminho_print: str = None):
    try:
        ts = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        erro_detalhado = traceback.format_exc()

        body = f"""
        <html>
        <body>
        <p><b>🚨 Erro na execução do robô:</b> {robot_nome}</p>
        <p><b>Data/Hora:</b> {ts}</p>
        <p><b>Tipo:</b> {type(excecao).__name__}</p>
        <p><b>Mensagem:</b> {str(excecao)}</p>
        <br>
        <p><b>Detalhes técnicos:</b></p>
        <pre style="background:#f5f5f5;padding:10px;font-size:11px;">{erro_detalhado}</pre>
        <br>
        <p>Favor verificar o problema no sistema RPA.</p>
        </body>
        </html>
        """
        enviar_email(
            body=body,
            to=EMAIL_DESTINO,
            subject=f'❌ ERRO RPA - {robot_nome}',
            anexos=[caminho_print] if caminho_print and os.path.exists(caminho_print) else None
        )
        atualizar_log(f"[Email] ✅ Alerta enviado ({robot_nome})")

    except Exception as e:
        atualizar_log(f"[Email] 🚨 FALHA CRÍTICA: {e}")


# ==============================
# EXECUÇÃO DOS ROBÔS (ANTI-SOBREPOSIÇÃO)
# ==============================

def executar_um_robo(nome: str, script_path: str):
    with robo_lock:
        if esta_executando(nome):
            atualizar_log(f"⏳ {nome} já executando. Pulando...")
            return True
        marcar_executando(nome)
        atualizar_log(f"🚀 Iniciando [{nome}]...")

    processo = None
    try:
        processo = subprocess.Popen(
            [PYTHON_EXE, script_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        )

        stdout, stderr = processo.communicate(timeout=3600)

        if processo.returncode == 0:
            if stdout.strip():
                atualizar_log(f"[{nome}] Saída: {stdout.strip()[:200]}...")
            atualizar_log(f"✅ [{nome}] CONCLUÍDO")
            return True
        else:
            atualizar_log(f"❌ [{nome}] FALHOU (código {processo.returncode})")
            if stderr:
                atualizar_log(f"Erro: {stderr.strip()[:300]}...")
            return tirar_print(f"erro_{nome}")

    except subprocess.TimeoutExpired:
        atualizar_log(f"⏰ [{nome}] TIMEOUT (1h). Finalizando...")
        if processo:
            processo.kill()
        return tirar_print(f"timeout_{nome}")
    except Exception as e:
        atualizar_log(f"🚨 [{nome}] EXCEÇÃO: {e}")
        return tirar_print(f"erro_geral_{nome}")
    finally:
        marcar_executando(nome, False)


def executar_com_retentativas(nome: str, script_path: str, max_tentativas=2):
    ultimo_print = None

    for tentativa in range(1, max_tentativas + 1):
        tentativas_ocupado = 0
        while esta_executando(nome) and tentativas_ocupado < 6:
            atualizar_log(f"⏳ [{nome}] ocupado. Aguardando... ({tentativas_ocupado + 1}/6)")
            time.sleep(60)
            tentativas_ocupado += 1

        if tentativas_ocupado >= 6:
            atualizar_log(f"❌ [{nome}] ocupado por muito tempo. Pulando.")
            return False

        atualizar_log(f"🔄 Tentativa {tentativa}/{max_tentativas} - [{nome}]")
        resultado = executar_um_robo(nome, script_path)

        if resultado is True:
            atualizar_log(f"🎉 [{nome}] SUCESSO na tentativa {tentativa}")
            return True
        else:
            ultimo_print = resultado
            if tentativa < max_tentativas:
                atualizar_log(f"⚠️ [{nome}] falhou. Próxima em 3min...")
                time.sleep(180)

    atualizar_log(f"💥 [{nome}] FALHOU após {max_tentativas} tentativas")
    enviar_alerta_erro(nome, Exception(f"Falhou após {max_tentativas} tentativas"), ultimo_print)
    return False


def executar_sequencia_threaded(robos_sequenciais):
    def sequencia_ordenada():
        for nome, script in robos_sequenciais:
            while esta_executando(nome):
                atualizar_log(f"⏳ Sequência aguardando [{nome}]...")
                time.sleep(30)

            atualizar_log(f"🔗 Sequência → [{nome}]")
            sucesso = executar_com_retentativas(nome, script)

            if sucesso:
                atualizar_log(f"✅ Sequência → [{nome}] OK")
                time.sleep(45)
            else:
                atualizar_log(f"❌ Sequência → [{nome}] FALHOU")

        atualizar_log("🏁 Sequência FINALIZADA")

    threading.Thread(target=sequencia_ordenada, daemon=True).start()


# ==============================
# AGENDAMENTO
# ==============================

def configurar_agenda():
    schedule.clear()

    schedule.every().day.at("06:15").do(executar_sequencia_threaded, [
        ("Vivo",     ROBOS["Vivo"]),
        ("Assobens", ROBOS["Assobens"]),
    ])

    # PARADO: acesso com restrições ativas no momento
    schedule.every().day.at("11:00").do(executar_sequencia_threaded, [
        ("Mercedes",   ROBOS["Mercedes"]),
        ("MercedesPg", ROBOS["MercedesPg"]),
        ("Mecasul",    ROBOS["Mecasul"]),
    ])

    schedule.every().day.at("13:50").do(executar_sequencia_threaded, [
        ("JeepPg", ROBOS["JeepPg"]),
    ])

    schedule.every().day.at("10:50").do(executar_sequencia_threaded, [
        ("Jeep", ROBOS["Jeep"]),
    ])

    schedule.every().day.at("12:05").do(executar_sequencia_threaded, [
        ("Mercedes", ROBOS["Mercedes"]),
        ("Mecasul",  ROBOS["Mecasul"]),
    ])

    schedule.every().day.at("12:10").do(executar_sequencia_threaded, [
        ("Jeep", ROBOS["Jeep"]),
    ])

    schedule.every().day.at("11:20").do(executar_sequencia_threaded, [
        ("Toyota", ROBOS["Toyota"]),
    ])

    schedule.every().day.at("11:40").do(executar_sequencia_threaded, [
        ("Potencial_Chassi", ROBOS["Potencial_Chassi"]),
    ])

    schedule.every().day.at("12:30").do(executar_sequencia_threaded, [
        ("Toyota", ROBOS["Toyota"]),
    ])

    schedule.every().day.at("15:30").do(executar_sequencia_threaded, [
        ("Jeep", ROBOS["Jeep"]),
    ])

    schedule.every().day.at("19:20").do(executar_sequencia_threaded, [
        ("Assobens", ROBOS["Assobens"]),
    ])

    # Bancários — desativado
    # horarios_bancarios = ["08:30", "11:50", "16:30"]
    # for horario in horarios_bancarios:
    #     schedule.every().day.at(horario).do(executar_sequencia_threaded, [
    #         ("Bradesco", ROBOS["Bradesco"]),
    #         ("Banrisul", ROBOS["Banrisul"]),
    #         ("Itau",     ROBOS["Itau"]),
    #     ])

    atualizar_log("✅ Agenda configurada")


# ==============================
# LOOP PRINCIPAL (SEG–SEX)
# ==============================

def loop_schedule():
    global DATA_ATUAL
    atualizar_log("🔄 Loop principal iniciado")
    ultimo_dia_util = date.today()

    try:
        while not PARAR_AGENDADOR.is_set():
            hoje = datetime.today().weekday()

            if hoje >= 5:
                if ultimo_dia_util is not None:
                    schedule.clear()
                    atualizar_log("📆 Fim de semana. Agenda limpa.")
                    ultimo_dia_util = None
                time.sleep(60)
                continue

            if ultimo_dia_util is None:
                atualizar_log("📅 Retorno ao dia útil. Reconfigurando agenda...")
                configurar_agenda()

            ultimo_dia_util = date.today()
            schedule.run_pending()
            time.sleep(10)

            if date.today() != DATA_ATUAL:
                DATA_ATUAL = date.today()
                atualizar_log("📅 Novo dia detectado. Reconfigurando...")
                configurar_agenda()

    except KeyboardInterrupt:
        atualizar_log("⏹️ Interrompido pelo usuário")
    except Exception as e:
        atualizar_log(f"🚨 LOOP CRÍTICO: {e}")
        caminho_print = tirar_print("erro_loop_critico")
        enviar_alerta_erro("AGENDADOR_CRITICO", e, caminho_print)
    finally:
        atualizar_log("🏁 Loop principal finalizado")


# ==============================
# CONTROLE
# ==============================

def iniciar():
    global thread_agendador
    if status_label:
        status_label.config(text="🟢 RODANDO", bg="#28a745", fg="white")
    configurar_agenda()
    PARAR_AGENDADOR.clear()
    thread_agendador = threading.Thread(target=loop_schedule, daemon=True)
    thread_agendador.start()
    atualizar_log("🎬 AGENDADOR INICIADO")


def pausar():
    if status_label:
        status_label.config(text="🟡 PAUSADO", bg="#ffc107", fg="black")
    PARAR_AGENDADOR.set()
    schedule.clear()
    atualizar_log("⏸️ AGENDADOR PAUSADO")


def fechar():
    atualizar_log("🔚 Finalizando agendador...")
    PARAR_AGENDADOR.set()
    if thread_agendador and thread_agendador.is_alive():
        thread_agendador.join(timeout=2)
    root.quit()
    root.destroy()


# ==============================
# INTERFACE GRÁFICA
# ==============================

def configurar_gui():
    global root, log_box, status_label

    root = tk.Tk()
    root.title("🚀 Agendador RPA (Anti-Sobreposição)")
    root.geometry("600x500")
    root.resizable(True, True)

    try:
        if ICONE_PATH and os.path.exists(ICONE_PATH):
            icone = PhotoImage(file=ICONE_PATH)
            root.iconphoto(False, icone)
    except Exception:
        atualizar_log("⚠️ Ícone não encontrado")

    frame_top = tk.Frame(root, bg="#f8f9fa")
    frame_top.pack(fill="x", padx=10, pady=10)

    status_label = tk.Label(
        frame_top,
        text="🔴 PARADO",
        bg="#dc3545",
        fg="white",
        font=("Segoe UI", 14, "bold"),
        width=15,
        height=2,
        relief="raised",
        bd=2
    )
    status_label.pack(side="left")

    tk.Label(
        frame_top,
        text="Status: Aguardando comando",
        bg="#f8f9fa",
        font=("Segoe UI", 10)
    ).pack(side="right")

    frame_btns = tk.Frame(root)
    frame_btns.pack(pady=10)

    for texto, cmd, bg, fg in [
        ("▶️ INICIAR", iniciar,  "#28a745", "white"),
        ("⏸️ PAUSAR",  pausar,   "#ffc107", "black"),
        ("❌ FECHAR",  fechar,   "#dc3545", "white"),
    ]:
        tk.Button(
            frame_btns, text=texto, width=12, height=2, command=cmd,
            bg=bg, fg=fg, font=("Segoe UI", 11, "bold"), relief="raised", bd=3
        ).pack(side="left", padx=5)

    frame_logs = tk.LabelFrame(root, text="📋 Logs de Execução", font=("Segoe UI", 10, "bold"))
    frame_logs.pack(fill="both", expand=True, padx=10, pady=10)

    log_box = scrolledtext.ScrolledText(
        frame_logs,
        wrap=tk.WORD,
        width=70,
        height=20,
        state=tk.DISABLED,
        font=("Consolas", 9)
    )
    log_box.pack(fill="both", expand=True, padx=5, pady=5)

    root.protocol("WM_DELETE_WINDOW", fechar)
    root.mainloop()


# ==============================
# MAIN
# ==============================

if __name__ == "__main__":
    try:
        configurar_gui()
    except KeyError as e:
        print(f"❌ Variável de ambiente não definida: {e}. Configure o arquivo .env.")
        sys.exit(1)
