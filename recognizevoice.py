import config  # must be first: loads .env before the keys are read
import asyncio
import datetime
import json
import time

import azure.cognitiveservices.speech as speechsdk
import websockets

import chat
import speech2text
import texttospeech
from agent import is_tasky, agent_run

try:
    import winsound  # Windows only; the chime is skipped elsewhere
except ImportError:
    winsound = None

BASE_DIR = config.BASE_DIR
MODEL_PATH = BASE_DIR / "models" / "HeyJulie_11222026.table"
SETTINGS_PATH = BASE_DIR / "settings.config"
DING_PATH = BASE_DIR / "ding.wav"
MAX_KEYWORD_FAILURES = 5


def play_ding():
    if winsound is None:
        return
    try:
        winsound.PlaySound(str(DING_PATH), winsound.SND_FILENAME | winsound.SND_ASYNC)
    except Exception as e:
        print(f"Could not play ding: {e}")


class recognizevoice():
    def read_config_file(self, file_path):
        with open(file_path, 'r') as file:
            return json.load(file)

    def __init__(self, glblvrbllist, glblvrbldict):
        self.secdelay = 5
        self.question = glblvrbldict['question']
        self.answer = glblvrbldict['answer']
        self.transcript = glblvrbldict['transcript']

    # Send commands to the avatar WebSocket server (port 8766) and wait for its "done" reply
    def send_to_avatar_server(self, text, wait=True):
        async def inner():
            try:
                async with websockets.connect("ws://localhost:8766") as websocket:
                    await websocket.send(text)
                    if wait:
                        await asyncio.wait_for(websocket.recv(), timeout=180)
            except Exception as e:
                print(f"Could not send to avatar server: {e}")
        asyncio.run(inner())

    def recog_kywrd(self, glblvrbllist, glblvrbldict):
        try:
            texttospeech.convert("Voice Recognition enabled").readout()

            if not MODEL_PATH.exists():
                raise FileNotFoundError(f"Wake-word model not found: {MODEL_PATH}")
            model = speechsdk.KeywordRecognitionModel(str(MODEL_PATH))
            keyword_recognizer = speechsdk.KeywordRecognizer()

            def recognized_cb(evt):
                if evt.result.reason == speechsdk.ResultReason.RecognizedKeyword:
                    print("🎯 Keyword recognized!")

            def canceled_cb(evt):
                print(f"🚫 Canceled: {evt}")

            keyword_recognizer.recognized.connect(recognized_cb)
            keyword_recognizer.canceled.connect(canceled_cb)

            cfg = self.read_config_file(SETTINGS_PATH)
            master = cfg.get('Masters_Name')
            assistant = cfg.get('Assistants_Name')
            prompt = cfg.get('Prompt')
            num_questions = int(cfg.get('NumQuestions', cfg.get('Number_of_Qns', 5)))

            recogctr = 0
            failures = 0
            stopped_early = False
            glblvrbldict["Process3"] = f"🎧 Voice Assistant ready for {num_questions} questions"

            while recogctr < num_questions:
                qnum = recogctr + 1
                try:
                    print(f"\n🔁 [{datetime.datetime.now()}] Listening for keyword (#{qnum})...")
                    result = keyword_recognizer.recognize_once_async(model).get()

                    if result.reason != speechsdk.ResultReason.RecognizedKeyword:
                        failures += 1
                        print(f"⚠️ Keyword NOT recognized ({failures}/{MAX_KEYWORD_FAILURES}). Retrying...")
                        if failures >= MAX_KEYWORD_FAILURES:
                            print("❌ Wake-word listening keeps failing; stopping.")
                            glblvrbldict['Process3'] = "❌ Wake-word listening failed"
                            stopped_early = True
                            break
                        time.sleep(1)
                        continue
                    failures = 0

                    glblvrbldict['Process3'] = f"🎤 Listening to Question #{qnum}"
                    print(f"🎙️ Recording for Q{qnum}...")

                    # The ding now plays once the microphone is open, so you can speak right after it
                    strrecgzd = (speech2text.from_mic(on_ready=play_ding) or "").strip()
                    if not strrecgzd:
                        print("⚠️ Didn't catch a question. Say the wake word again.")
                        continue

                    print(f"📝 Heard: {strrecgzd}")
                    self.question += f"\n{master} : {strrecgzd}"
                    self.transcript += f"\n\n{master} : {strrecgzd}"

                    if is_tasky(strrecgzd):
                        print("🧩 Using agent...")
                        answertoqn = agent_run(strrecgzd, glblvrbldict)
                    else:
                        print("🤖 Asking OpenAI...")
                        answertoqn = chat.return_answer(prompt + " " + strrecgzd + "</Question>")

                    self.answer += f"\n{answertoqn}"
                    self.transcript += f"\n\n{assistant} : {answertoqn}"

                    self.send_to_avatar_server(f"text:Answering question #{qnum}\n{answertoqn}")

                    glblvrbllist.append(strrecgzd)
                    glblvrbldict['question'] = self.question
                    glblvrbldict['answer'] = self.answer
                    glblvrbldict['transcript'] = self.transcript

                    print(f"✅ Finished Q{qnum}")
                    recogctr += 1

                except Exception as e:
                    errmsg = f"💥 Error in loop: {e}"
                    print(errmsg)
                    glblvrbldict['Process3'] = errmsg
                    # Tell the user, and count the question so a persistent error can't loop forever
                    self.send_to_avatar_server("text:Sorry, I ran into a problem with that question.")
                    recogctr += 1
                    continue

            if stopped_early:
                glblvrbldict['transcript'] += "\nStopped early: wake-word listening failed.\nEnd of Transcript."
            else:
                glblvrbldict['Process3'] = "🎉 All questions answered. Ending recognition."
                glblvrbldict['transcript'] += "\nAll Qns answered.\nEnd of Transcript."
            glblvrbldict['Shutdown'] = True

        except Exception as e:
            error_msg = f"❌ Top-level recognition error: {str(e)}"
            glblvrbldict['Process3'] = error_msg
            print(error_msg)
            glblvrbldict['Shutdown'] = True  # lets the launcher exit instead of waiting forever