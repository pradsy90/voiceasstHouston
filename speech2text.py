import config  # loads .env first
import threading
import time

import azure.cognitiveservices.speech as speechsdk

PAUSE_END_SECONDS = 2.5      # silence after your last word that ends the question
MAX_WAIT_FOR_SPEECH = 6.0    # give up if nothing is said after the ding
MAX_QUESTION_SECONDS = 45.0  # hard cap on one question
SEGMENT_SILENCE_MS = "2000"  # Azure splits phrases after 2 s of silence (we join them)


def from_mic(on_ready=None):
    """Listen for one question. on_ready (optional) is called once the microphone is open."""
    speech_config = speechsdk.SpeechConfig(
        subscription=config.require("SPEECH_KEY"),
        region=config.require("SPEECH_REGION"),
    )
    speech_config.speech_recognition_language = "en-US"
    try:
        speech_config.set_property(
            speechsdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, SEGMENT_SILENCE_MS
        )
    except Exception as e:
        print(f"(segmentation timeout not set: {e})")

    recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config)

    parts = []
    state = {"last_speech": None}
    done = threading.Event()

    def on_recognizing(evt):
        state["last_speech"] = time.monotonic()

    def on_recognized(evt):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech and evt.result.text.strip():
            parts.append(evt.result.text.strip())
            if state["last_speech"] is None:
                state["last_speech"] = time.monotonic()

    def on_canceled(evt):
        d = evt.cancellation_details
        print(f"❌ Speech recognition canceled: {d.reason} | {d.error_details}")
        done.set()

    recognizer.recognizing.connect(on_recognizing)
    recognizer.recognized.connect(on_recognized)
    recognizer.canceled.connect(on_canceled)
    recognizer.session_stopped.connect(lambda evt: done.set())

    print("Speak into your microphone.")
    recognizer.start_continuous_recognition()
    if on_ready:
        try:
            on_ready()
        except Exception as e:
            print(f"(on_ready failed: {e})")
    started = time.monotonic()

    while not done.is_set():
        time.sleep(0.1)
        now = time.monotonic()
        last = state["last_speech"]
        if last is None:
            if now - started > MAX_WAIT_FOR_SPEECH:
                break
        elif now - last >= PAUSE_END_SECONDS:
            break
        if now - started > MAX_QUESTION_SECONDS:
            break

    recognizer.stop_continuous_recognition()

    text = " ".join(parts).strip()
    print(text if text else "No speech recognized.")
    return text


if __name__ == "__main__":
    print("Result:", from_mic())