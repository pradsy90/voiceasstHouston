import config  # must be first: loads .env before the keys are read
import multiprocessing
import random
import re
import string
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

import recognizevoice

BASE_DIR = config.BASE_DIR
CHATLOG_DIR = BASE_DIR / "chatlogs"


def write_transcript(path, text):
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return True
    except Exception as e:
        print(f"💥 Error writing transcript: {e}")
        return False


def ensure_streamlit_credentials():
    """Create an empty-email credentials file so Streamlit skips its first-run email prompt."""
    cred = Path.home() / ".streamlit" / "credentials.toml"
    if not cred.exists():
        cred.parent.mkdir(parents=True, exist_ok=True)
        cred.write_text('[general]\nemail = ""\n')


def stop_streamlit(pid):
    if not pid:
        return
    try:
        psutil.Process(pid).terminate()
        print(f"💀 Streamlit (PID {pid}) terminated.")
    except psutil.NoSuchProcess:
        pass
    except Exception as e:
        print(f"⚠️ Error during Streamlit cleanup: {e}")


# 🧠 MAIN ENTRY POINT - Starts all subprocesses
def launchjulie(glblvrbllist, glblvrbldict):
    print("📦 Inside Launch Julie")
    glblvrbldict['Process1'] = 'Launch Julie Process 1 Started'
    glblvrbldict['Process2'] = 'Chat Transcription Window not yet started'
    glblvrbldict['Process3'] = 'Voice Recognition Assistant not yet started'
    glblvrbldict['Process4'] = 'Avatar Window not yet started'

    # 🔥 Launch Avatar Server (Process 4)
    print("🎭 Launching Avatar Face Server")
    from avatarserver import launch_avatar_with_shared_dict
    p4 = multiprocessing.Process(target=launch_avatar_with_shared_dict, args=(glblvrbldict,))
    p4.start()
    glblvrbldict['Process4'] = f'Avatar launched (PID {p4.pid})'
    glblvrbldict['AvatarPID'] = p4.pid
    time.sleep(0.75)

    # 🎙️ Start Voice Assistant (Process 3)
    print("🎤 Opening Voice Assistant")
    glblvrbldict['Process3'] = 'Voice Assistant Starting...'
    p3 = multiprocessing.Process(target=callrecognize, args=(glblvrbllist, glblvrbldict))
    p3.start()

    # Wait for the recognize process to define Filename
    wait_count = 0
    while 'Filename' not in glblvrbldict:
        time.sleep(0.5)
        wait_count += 1
        if wait_count > 30:
            print("❌ Timeout waiting for Filename from callrecognize()")
            p3.terminate()
            p4.terminate()
            return

    CHATLOG_DIR.mkdir(exist_ok=True)
    transcript_path = str(CHATLOG_DIR / f"{glblvrbldict['Filename']}.txt")
    glblvrbldict['chattranscriptfile'] = transcript_path
    print(f"📄 Chat Transcript Path: {transcript_path}")

    if write_transcript(transcript_path, 'Start of Transcript\n'):
        print(f"✅ Transcript file created at: {transcript_path}")
    glblvrbldict['Process2'] = 'Chat Transcription File Initialized'

    # 🖥️ Launch Chat UI (Streamlit)
    print("🧠 Opening Chat Assistant UI")
    p2 = multiprocessing.Process(target=basicchatwindowfull, args=(glblvrbllist, glblvrbldict))
    p2.start()
    glblvrbldict['Process2'] = f'Chat Assistant Window Started (PID {p2.pid})'

    # 📜 Keep the transcript file current: check every second, write when it changes
    last_written = None
    seconds = 0
    while True:
        time.sleep(1)
        seconds += 1
        if seconds % 15 == 0:
            glblvrbldict['Process1'] = f"Process 1 running for {seconds} seconds"

        text = glblvrbldict.get('transcript', '')
        if text != last_written and write_transcript(transcript_path, text):
            last_written = text

        if glblvrbldict.get('Shutdown'):
            glblvrbldict['Process1'] = 'Shutdown signal received'
            break

    # 🧹 Wait for clean shutdown
    p2.join()
    print("✅ Chat Assistant Process Done")
    p3.join()
    print("✅ Voice Assistant Process Done")

    # Final write so the last answer and closing lines are never missed
    write_transcript(transcript_path, glblvrbldict.get('transcript', ''))
    time.sleep(3)  # let the Streamlit window show the final text

    stop_streamlit(glblvrbldict.get('StreamlitPID'))

    # Ask the avatar server to exit; it finishes any speech in progress first
    send_avatar_command("shutdown")
    p4.join(timeout=60)
    if p4.is_alive():
        print("Avatar didn’t stop in time; terminating…")
        p4.terminate()
    print("✅ Avatar Face Process Done")


# 🪟 Launch Chat UI
def basicchatwindowfull(glblvrbllist, glblvrbldict):
    transcript_file = glblvrbldict.get('chattranscriptfile', '')
    if not transcript_file:
        print("❌ No transcript file found in shared dictionary.")
        return

    ensure_streamlit_credentials()
    script_path = str(BASE_DIR / "basicchatwindow.py")

    cmd = [
        sys.executable, "-m", "streamlit", "run", script_path,
        "--server.port=8501",
        "--global.developmentMode=false",
        "--",
        f"--transcriptfile={transcript_file}",
    ]

    print("📋 COPY THIS IF NEEDED:\n" + " ".join(f'"{c}"' if ' ' in c else c for c in cmd) + "\n")

    proc = subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    glblvrbldict['StreamlitPID'] = proc.pid
    glblvrbldict['Process2'] = f'Streamlit launched (PID {proc.pid})'
    print(f"🚀 Streamlit running on PID {proc.pid}")


# 🧠 Trigger Voice Recognition
def callrecognize(glblvrbllist, glblvrbldict):
    transn_code = generate_code()
    filename = datetime.now().strftime("%Y%m%d-%H%M%S")

    glblvrbldict['TransnCode'] = transn_code
    glblvrbldict['Filename'] = filename
    glblvrbldict['Process3'] = 'Voice Recognition Assistant Booted'

    glblvrbldict['question'] = ''
    glblvrbldict['answer'] = ''
    glblvrbldict['transcript'] = f"Transcript ID {transn_code}\n"

    glblvrbllist.append('')
    glblvrbllist.append('')

    recg = recognizevoice.recognizevoice(glblvrbllist, glblvrbldict)
    recg.recog_kywrd(glblvrbllist, glblvrbldict)


# 🎲 Random Transaction Code
def generate_code():
    while True:
        code = ['T']
        code += [random.choice(string.ascii_letters) for _ in range(2)]
        code += [random.choice(string.digits) for _ in range(2)]
        code += [random.choice(string.ascii_letters)]
        code += [random.choice(string.digits) for _ in range(2)]
        code += [random.choice(string.ascii_letters)]
        code += [random.choice(string.digits)]

        code_str = ''.join(code)
        if re.match(r'^T[A-Za-z]{2}\d{2}[A-Za-z]\d{2}[A-Za-z]\d$', code_str):
            return code_str


def send_avatar_command(cmd: str):
    import asyncio
    import websockets

    async def _send():
        try:
            async with websockets.connect("ws://localhost:8766") as ws:
                await ws.send(cmd)
        except Exception as e:
            print(f"Avatar shutdown send failed: {e}")
    asyncio.run(_send())


# 🧨 MAIN ENTRY POINT
if __name__ == '__main__':
    manager = multiprocessing.Manager()
    glblvrbllist = manager.list()
    glblvrbldict = manager.dict()
    glblvrbldict['ProcessMain'] = "Running"

    p1 = multiprocessing.Process(target=launchjulie, args=(glblvrbllist, glblvrbldict))
    p1.start()

    elapsed = 0
    while p1.is_alive():
        p1.join(timeout=20)
        elapsed += 20
        glblvrbldict['ProcessMain'] = f"Running for {elapsed} seconds"
        print("🔄 Process Main: " + glblvrbldict['ProcessMain'])
        for proc_key in ['Process1', 'Process2', 'Process3', 'Process4']:
            print(f"📌 {proc_key}: {glblvrbldict.get(proc_key, 'Not started')}")
