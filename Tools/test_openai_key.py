"""Can an OpenAI key run Frank's Decisions? Run it on the PC that uses the key (a key can be limited to some IP addresses).

python Tools/test_openai_key.py [<key file>]        (default Saved/OpenAIKey.txt; any Python 3, Unreal's own included)

1. One decision asked directly: shows the permission, allowed-model and IP address errors in plain text.
2. A Live session started as Frank's (MRLabLiveSession.cpp) that hears 12 s of synthetic speech: counts its decisions.
Never prints the key. Costs about one cent.
"""
import base64
import collections
import http.client
import json
import os
import pathlib
import re
import ssl
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST = "api.openai.com"
LIVE_MODEL = "gpt-live-1.1"
DECISION_MODEL = "gpt-6-luna"  # answers the triggers of a Live session (decision.event, field model)
SPEECH = ("Hello! Are you the guy who runs this wall? I just got accepted into the master's program here. I'm so happy! "
          "How many cameras track people in this room?")


def clean(text):
    return re.sub(r"sk-[^\s\"']+", "sk-(hidden)", str(text))


def ask_directly(key):
    body = {"model": DECISION_MODEL, "input": "I just got accepted into the master's program. I'm so happy!",
            "questions": [{"type": "predicate", "name": "good_news", "instructions": "Is this good news?"}]}
    connection = http.client.HTTPSConnection(HOST, timeout=30)
    connection.request("POST", "/v1/decisions", json.dumps(body),
                       {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    response = connection.getresponse()
    text = response.read().decode("utf-8", "replace")
    print(f"1. Direct decision ({DECISION_MODEL}): HTTP {response.status}", "OK" if response.status == 200 else clean(text)[:600])
    return response.status == 200


class WebSocket:
    """The few parts of a WebSocket client this test needs."""

    def __init__(self, key, path):
        self.socket = ssl.create_default_context().wrap_socket(socket.create_connection((HOST, 443), 30), server_hostname=HOST)
        self.lock = threading.Lock()
        self.socket.sendall((f"GET {path} HTTP/1.1\r\nHost: {HOST}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                             f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n"
                             f"Authorization: Bearer {key}\r\n\r\n").encode())
        self.file = self.socket.makefile("rb")
        status = self.file.readline().decode().strip()
        length = 0
        while (line := self.file.readline().decode().strip()):
            if line.lower().startswith("content-length:"):
                length = int(line.split(":")[1])
        if " 101 " not in status + " ":
            raise ConnectionError(status + " " + self.file.read(length).decode("utf-8", "replace"))

    def send(self, data, opcode=1):
        payload = data if isinstance(data, bytes) else json.dumps(data).encode()
        size = len(payload)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | size]) if size < 126 else
                                         struct.pack("!BH", 0xFE, size) if size < 65536 else struct.pack("!BQ", 0xFF, size))
        mask = os.urandom(4)
        repeated = (mask * (size // 4 + 1))[:size]
        masked = (int.from_bytes(payload, "big") ^ int.from_bytes(repeated, "big")).to_bytes(size, "big")
        with self.lock:
            self.socket.sendall(head + mask + masked)

    def messages(self):
        message = b""
        while len(head := self.file.read(2)) == 2:
            size = head[1] & 0x7F
            if size > 125:
                size = int.from_bytes(self.file.read(2 if size == 126 else 8), "big")
            payload = self.file.read(size)
            opcode = head[0] & 0x0F
            if opcode == 8:
                return
            if opcode == 9:
                self.send(payload, 10)
            elif opcode < 3:
                message += payload
                if head[0] & 0x80:
                    yield json.loads(message)
                    message = b""


def speech():
    """The test sentences as 24 kHz mono 16 bit audio, spoken by Windows."""
    path = pathlib.Path(tempfile.gettempdir()) / "test_openai_key.wav"
    script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(24000, 'Sixteen', 'Mono'); "
              f"$s.SetOutputToWaveFile('{path}', $f); $s.Speak('{SPEECH.replace(chr(39), chr(39) * 2)}'); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
    with wave.open(str(path)) as audio:
        data = audio.readframes(audio.getnframes())
    path.unlink()
    return data


def run_session(key):
    config = json.loads((ROOT / "Config/MRLabDecisions.json").read_text(encoding="utf-8"))
    audio = speech()
    counts = collections.Counter()
    errors = collections.Counter()
    try:
        live = WebSocket(key, "/v1/live/sessions")
    except ConnectionError as refused:
        print("2. Live session: refused,", clean(refused)[:600])
        return False
    live.send({"type": "session.start", "session": {
        "model": LIVE_MODEL, "instructions": "You are Frank, a lab technician. Answer in one short sentence.",
        "audio": {"format": {"type": "audio/pcm", "rate": 24000}, "output": {"voice": "ash"}},
        "triggers": config["triggers"]}})

    def speak():
        for index, text in enumerate(config["items"]):
            live.send({"type": "decision.item.create", "event_id": f"decision_item_{index}",
                       "item": {"type": "message", "role": "developer", "content": text}})
        step = 4800  # 0.1 s
        for index in range(len(audio) // step + 50):  # then 5 s of silence, for his answer
            live.send({"type": "session.input_audio.append",
                       "audio": base64.b64encode(audio[index * step:(index + 1) * step].ljust(step, b"\0")).decode()})
            time.sleep(0.1)
        live.send({"type": "session.close"})

    for event in live.messages():
        counts[event["type"]] += 1
        if event["type"] == "session.started":
            threading.Thread(target=speak, daemon=True).start()
        elif event["type"] == "decision.event":
            counts[event["event"]["type"]] += 1
        elif event["type"] == "error":
            error = event["error"]
            errors[f"{error.get('code')}: " + re.sub(r"trg_\w+", "trg_*", clean(error.get("message")))] += 1
            if not counts["session.started"]:
                break
        elif event["type"] == "session.closed":
            break
    done = counts["decision.completed"]
    failed = sum(n for text, n in errors.items() if text.startswith("decision_failed"))
    print(f"2. Live session ({LIVE_MODEL}): started {counts['session.started'] > 0}, words heard "
          f"{counts['session.input_transcript.delta']}, decisions done {done}, failed {failed}")
    for text, n in errors.most_common():
        print(f"   error x{n}: {text}")
    return done > 0 and failed == 0


if __name__ == "__main__":
    key_file = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Saved/OpenAIKey.txt"
    print("Key file:", key_file.name)
    secret = key_file.read_text(encoding="utf-8-sig").strip()
    direct = ask_directly(secret)
    session = run_session(secret)
    print("RESULT:", "Frank's decisions work with this key on this PC." if session else
          "direct decisions work, but not inside Frank's session." if direct else "decisions do not work; the reason is in line 1.")
