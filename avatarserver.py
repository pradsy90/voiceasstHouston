import asyncio
import os
import webbrowser

import websockets

from texttospeech import convert

SPEAK_HEADER = False  # True = Jenny also reads "Answering question #N"

connected = set()
glblvrbldict = None  # Injected at launch

shutdown_event = asyncio.Event()
speech_lock = asyncio.Lock()  # one answer spoken at a time
server_avatar = None
server_cmd = None


async def handle_avatar(websocket):
    print("🌐 Avatar connected via WebSocket.")
    connected.add(websocket)
    try:
        async for message in websocket:
            print(f"🦜 Message from browser: {message}")
    except websockets.exceptions.ConnectionClosed:
        print("❌ Browser disconnected.")
    finally:
        connected.discard(websocket)


async def handle_command(websocket):
    global glblvrbldict
    print("⚡ Command client connected.")
    try:
        async for message in websocket:
            print(f"⚡ Command received: {message[:80]}")

            if message == "shutdown":
                print("🛑 Shutdown requested; waiting for speech to finish...")
                async with speech_lock:
                    shutdown_event.set()
                continue

            loop = asyncio.get_running_loop()
            ws = next(iter(connected), None)  # None = no browser open: voice only
            if ws is None:
                print("⚠️ No browser connected; speaking without the avatar.")

            # start / stop (optionally "start|<qnum>")
            command, _, qnum = message.partition("|")
            if command in ("start", "stop"):
                if ws is not None:
                    await ws.send(command)
                if command == "start" and glblvrbldict is not None and qnum:
                    glblvrbldict["Process4"] = f"Avatar answering Question {qnum}"
                continue

            # Everything else is speech: "text:<words>" or plain text
            display = message[len("text:"):] if message.startswith("text:") else message

            # Optionally skip the "Answering question #N" header when speaking
            header, _, body = display.partition("\n")
            if not SPEAK_HEADER and header.startswith("Answering question") and body:
                to_speak = body
            else:
                to_speak = display

            async with speech_lock:
                try:
                    if ws is not None:
                        try:
                            await ws.send("text:" + display)
                        except Exception as e:
                            print(f"Could not send text to browser: {e}")
                    tts = convert(texttoconvert=to_speak, ws=ws, loop=loop)
                    await loop.run_in_executor(None, tts.readout)
                finally:
                    await websocket.send("done")  # always reply, so the voice loop never waits

    except websockets.exceptions.ConnectionClosed:
        print("⚡ Command client disconnected.")


def open_avatar_html():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatar.html")
    url = "file://" + path.replace("\\", "/")
    print(f"🧭 Opening avatar HTML: {url}")
    webbrowser.open(url, new=1)


async def main():
    global server_avatar, server_cmd
    print("🏴‍☠️ Starting server on ws://localhost:8765 and 8766...")
    server_avatar = await websockets.serve(handle_avatar, "localhost", 8765)
    server_cmd = await websockets.serve(handle_command, "localhost", 8766)
    open_avatar_html()
    print("📣 Avatar server ready (Ctrl+C to quit).")

    try:
        await shutdown_event.wait()
    finally:
        print("🧹 Shutting down WebSocket servers…")
        server_avatar.close()
        server_cmd.close()
        await server_avatar.wait_closed()
        await server_cmd.wait_closed()


# Launcher that injects the shared dictionary (used by startjulie.py)
def launch_avatar_with_shared_dict(shared_dict):
    global glblvrbldict
    glblvrbldict = shared_dict
    asyncio.run(main())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n⛵ Server shutting down. Bye, matey!")