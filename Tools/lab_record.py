r"""Lab recorder for Frank's problems on the wall: voice breaks and lag, the view following too slowly, picture freezes.

Run it in an administrator Command Prompt BEFORE nDisplay Launch, with the engine's Python:
    cd /d "<project folder>"
    "C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\lab_record.py

At once: packet capture of the hub's head packets (UDP 54321) and of the OpenAI voice stream (TCP 443) with pktmon
(administrator only), GPU state every 1 s (nvidia-smi), CPU per process every 1 s (typeperf).
When the node shows frames (+10 s), through the node's JSON events port (as Tools/node_console.py): an Unreal Insights
trace, a CSV profile, Frank's behaviour trace (voice waiting in his buffer, held, mic level; SETNOPEC so his
construction script does not run again) and every audio underrun in the log.
Enter marks a problem (optional letter first: a voice, f freeze/jump, l lag; text after it is a note). q + Enter stops,
also after 15 min. Everything ends up in Saved/LabRecord/<date_time>/.

    ... Tools\lab_record.py --perf
Frame rate test instead (no administrator needed): in the running node each rendering setting of PERF_STEPS in turn
for 20 s, then a screenshot, then back to its value (nothing is saved). The trace gives the graphics card's time per
setting (analysed on the laptop); the window prints the frame rate per setting. GPU use per program (editor, TightVNC)
is logged throughout.
"""
import ctypes
import json
import msvcrt
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SAVED = PROJECT / "Saved"
NODE_LOG = SAVED / "Logs" / "Node_0.log"
PORT = 41003  # ClusterEventsJson of NDC_Basic's primary node
MAX_MINUTES = 15
KINDS = {"a": "voice", "f": "freeze", "l": "lag"}
FRAME = re.compile(r"^\[(\d{4}\.\d\d\.\d\d-\d\d\.\d\d\.\d\d):(\d{3})\]\[\s*(\d+)\]")
ECHO = re.compile(r"Trace|Csv|bTraceBehavior|Behaviour trace|Unrecognized|LogAudioMixerDebug|LogRenderTimes|Underrun|Cmd:")
COUNTERS = [r"\Processor Information(_Total)\% Processor Time",
            r"\Processor Information(_Total)\% Processor Performance",
            r"\Memory\Available MBytes",
            r"\Process(*)\% Processor Time",
            r"\GPU Engine(*)\Utilization Percentage"]  # per process (pid in the name, see processes.csv)
GPU_FIELDS = ("timestamp,utilization.gpu,clocks.gr,clocks.mem,memory.used,memory.total,power.draw,temperature.gpu,"
              "pstate,clocks_event_reasons.active")
INTRO = """
MRLab lab recorder. Output: {out}

Before the test:
  1. Hub (tracking PC): "Record tracking data", then "Start tracking".
  2. Now nDisplay Launch (NDC_Basic, Node_0). Recording starts by itself 10 s after the node shows frames.
Test, about 10 minutes:
  - walk around for 2 min without talking
  - stand still for 1 min
  - ask Frank for long answers for 4 min, standing and walking
  - five quick head stops (GUIDE.md section 8; phone slow motion if you can)
At every problem press Enter at once. A letter before Enter is optional: a = voice break, f = freeze/jump, l = lag,
and text after the letter is a note ("a stutter mid word" + Enter).
q + Enter stops (do it before closing the node). Auto stop after {max} min.
"""
PERF_INTRO = """
MRLab frame rate test. Output: {out}

  1. Hub: tracking on. Stand still about 2 m in front of Frank, in the middle, and stay there (the pictures
     must show the same view). Do not talk to him. Editor and TightVNC as you normally have them.
  2. Now nDisplay Launch (NDC_Basic, Node_0). The test starts by itself 10 s after the node shows frames and
     takes about 5 minutes; the window says which setting runs. Ctrl+C stops it early.
"""
# (name, console commands): each step alone, from the node's own settings, for PERF_SETTLE + PERF_MEASURE s.
# Lab trace 2026-12-12 (editor in the background): each frame the RHI thread translates the frame (7.5 ms), then
# nDisplay's ethernet sync waits for the graphics card to finish it (9.2 ms) before Present, so graphics card work
# lengthens the frame directly. Biggest GPU costs (CSV): lights 2.7 ms, TSR 1.7, shadow depths 1.3, hair 2,
# Lumen 1.1, depth of field 0.45. Occlusion queries make the render thread wait for the RHI thread (0.25 ms gained).
PERF_STEPS = [
    ("baseline", []),
    ("occlusion_off", ["r.AllowOcclusionQueries 0"]),
    ("tsr_history_100", ["r.TSR.History.ScreenPercentage 100"]),
    ("taa", ["r.AntiAliasingMethod 2"]),
    ("lumen_probes_32", ["r.Lumen.ScreenProbeGather.DownsampleFactor 32"]),
    ("lumen_octahedron_6", ["r.Lumen.ScreenProbeGather.TracingOctahedronResolution 6"]),
    ("vsm_bias_1", ["r.Shadow.Virtual.ResolutionLodBiasDirectional 1"]),
    ("dof_off", ["r.DepthOfFieldQuality 0"]),
    ("screen_90", ["r.ScreenPercentage 90"]),
    ("lumen_gi_off", ["r.DynamicGlobalIlluminationMethod 0"]),
    ("combined", ["r.AllowOcclusionQueries 0", "r.TSR.History.ScreenPercentage 100",
                  "r.Lumen.ScreenProbeGather.DownsampleFactor 32", "r.DepthOfFieldQuality 0"]),
    ("baseline_end", []),
]
PERF_SETTLE = 4    # s for temporal effects (TSR, Lumen) to settle after a change
PERF_MEASURE = 16  # s measured
VALUE = re.compile(r"^\[[^\]]*\]\[[^\]]*\](\S+) = \"([^\"]*)\"")  # the node's answer to a bare console variable


def node(command):
    """Runs a console command in the nDisplay node. False if no node answers."""
    data = json.dumps({"bIsSystemEvent": "true", "Category": "nDisplay", "Type": "control", "Name": "console exec",
                       "Parameters": {"ExecString": command, "Executor": ""}}).encode()
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=3) as sock:
            sock.sendall(struct.pack("I", len(data)) + data)
        return True
    except OSError:
        return False


def run(args, quiet=False):
    """Runs a program to the end. Prints its output when it fails, unless quiet. Returns True on success."""
    try:
        result = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"  ! {args[0]}: {error}")
        return False
    if result.returncode and not quiet:
        print(f"  ! {' '.join(args[:3])} failed ({result.returncode}): {(result.stdout + result.stderr).strip()[:400]}")
    return result.returncode == 0


def gpu_log(path, done):
    """GPU state once a second (nvidia-smi's own loop buffers its file and loses it when stopped)."""
    with open(path, "w", encoding="utf-8") as gpu:
        gpu.write(GPU_FIELDS + "\n")
        while not done.is_set():
            try:
                result = subprocess.run(["nvidia-smi", f"--query-gpu={GPU_FIELDS}", "--format=csv,noheader"],
                                        capture_output=True, text=True, errors="replace", timeout=10)
                gpu.write(result.stdout)
                gpu.flush()
            except (OSError, subprocess.TimeoutExpired) as error:
                gpu.write(f"# {error}\n")
                return
            done.wait(1)


def start_program(args, name):
    try:
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        print(f"  ! {name} not started: {error}")
        return None


class NodeLog:
    """Follows Saved/Logs/Node_0.log as it grows; starts over when nDisplay Launch makes a new one."""

    def __init__(self, start):
        self.start = start
        self.file_id, self.offset = self.identity()
        self.rest = b""
        self.last_frame = None
        self.frames = []  # UTC seconds of each frame line written after the start
        self.underruns = 0

    @staticmethod
    def identity():
        try:
            info = NODE_LOG.stat()
            return info.st_ino, info.st_size
        except OSError:
            return None, 0

    def read(self):
        file_id, size = self.identity()
        if file_id != self.file_id or size < self.offset:
            self.file_id, self.offset, self.rest = file_id, 0, b""
        if file_id is None or size == self.offset:
            return []
        try:
            with open(NODE_LOG, "rb") as log:
                log.seek(self.offset)
                data = log.read(size - self.offset)
        except OSError:
            return []
        self.offset += len(data)
        parts = (self.rest + data).split(b"\n")
        self.rest = parts.pop()
        lines = []
        for raw in parts:
            line = raw.decode("utf-8", "replace").rstrip("\r")
            match = FRAME.match(line)
            if (match and "LogBlueprintUserMessages" in line and ("X=" in line or "INVALID" in line)
                    and match.group(3) != self.last_frame):
                self.last_frame = match.group(3)
                when = datetime.strptime(match.group(1), "%Y.%m.%d-%H.%M.%S").replace(tzinfo=timezone.utc)
                seconds = when.timestamp() + int(match.group(2)) / 1000.0
                if seconds >= self.start:
                    self.frames.append(seconds)
            if "Underrun" in line:
                self.underruns += 1
            lines.append(line)
        return lines


def clock(seconds):
    return datetime.fromtimestamp(seconds).strftime("%H:%M:%S.%f")[:-3]


def perf_sweep(out, log, trace_name):
    """Runs PERF_STEPS in the node: settings read first, each step applied, measured, pictured and undone."""
    for command in ["CsvProfile Start", "Trace.Stop", f"Trace.File {trace_name} default,counters",
                    "Trace.Bookmark PerfStart"]:
        node(command)
        time.sleep(0.3)
    names = sorted({command.split()[0] for _, commands in PERF_STEPS for command in commands})
    for name in names:
        node(name)  # a bare name: the node logs its value
        time.sleep(0.2)
    time.sleep(2)
    values = {}
    for line in log.read():
        match = VALUE.match(line)
        if match and match.group(1) in names:
            values[match.group(1)] = match.group(2)
    print("Settings before the test: " + ", ".join(f"{name}={values.get(name, '?')}" for name in names))
    with open(out / "perf_steps.csv", "w", encoding="utf-8") as steps:
        steps.write("step,start_unix,end_unix,frames_per_s,median_frame_ms,p90_frame_ms,commands\n")
        for number, (step, commands) in enumerate(PERF_STEPS, 1):
            print(f"[{number}/{len(PERF_STEPS)}] {step} {' '.join(commands)} ...", end="", flush=True)
            for command in commands:
                node(command)
                time.sleep(0.1)
            time.sleep(PERF_SETTLE)
            node(f"Trace.Bookmark Perf_{step}")
            begin = time.time()
            time.sleep(PERF_MEASURE)
            end = time.time()
            node("shot")
            log.read()
            frames = sorted(t for t in log.frames if begin <= t <= end)
            times = sorted((b - a) * 1000 for a, b in zip(frames, frames[1:]))
            rate = len(frames) / (end - begin)
            median = times[len(times) // 2] if times else 0.0
            p90 = times[int(len(times) * 0.9)] if times else 0.0
            steps.write(f"{step},{begin:.3f},{end:.3f},{rate:.1f},{median:.1f},{p90:.1f},\"{'; '.join(commands)}\"\n")
            steps.flush()
            print(f" {rate:.1f} frames/s (frame median {median:.1f} ms, p90 {p90:.1f} ms)")
            time.sleep(1)  # the screenshot is taken with this step's setting
            for command in commands:
                name = command.split()[0]
                if name in values:
                    node(f"{name} {values[name]}")
                else:
                    print(f"  ! {name}: its value before the test is unknown, it stays changed until the node closes")
                time.sleep(0.1)


def start_system_log(out):
    """CPU and GPU use per program from now on (typeperf expands Process(*) once, at its start)."""
    try:
        result = subprocess.run(["tasklist", "/fo", "csv"], capture_output=True, text=True, errors="replace", timeout=30)
        (out / "processes.csv").write_text(result.stdout, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"  ! tasklist: {error}")
    program = start_program(["typeperf", *COUNTERS, "-si", "1", "-o", str(out / "system.csv"), "-f", "CSV", "-y"],
                            "typeperf")
    time.sleep(2)
    if program and program.poll() is not None:
        print(f"  ! typeperf stopped at once (exit {program.returncode}).")
    return program


def main():
    perf = "--perf" in sys.argv[1:]
    start = time.time()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out = SAVED / "LabRecord" / stamp
    out.mkdir(parents=True, exist_ok=True)
    trace_name = f"LabRecord_{stamp}.utrace"
    admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
    print(PERF_INTRO.format(out=out) if perf else INTRO.format(out=out, max=MAX_MINUTES))
    print(f"Free disk space: {shutil.disk_usage(SAVED).free / 1e9:.1f} GB")
    if not admin and not perf:
        print("NOT an administrator Command Prompt: the packet capture (tracking and voice timing) is skipped.\n"
              "To include it: q + Enter, open Command Prompt with 'Run as administrator', start again.")

    with open(out / "info.txt", "w", encoding="utf-8") as info:
        info.write(f"start local {datetime.now().isoformat()}  UTC {datetime.now(timezone.utc).isoformat()}\n"
                   f"administrator {admin}\nproject {PROJECT}\n")
        for args in (["powercfg", "/getactivescheme"], ["nvidia-smi", "-q"]):
            try:
                result = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=60)
                info.write(f"\n=== {' '.join(args)}\n{result.stdout}{result.stderr}")
            except (OSError, subprocess.TimeoutExpired) as error:
                info.write(f"\n=== {' '.join(args)}\n{error}\n")

    capture = False
    if admin and not perf:
        run(["pktmon", "stop"], quiet=True)
        run(["pktmon", "filter", "remove"], quiet=True)
        capture = (run(["pktmon", "filter", "add", "HubTracking", "-t", "UDP", "-p", "54321"])
                   and run(["pktmon", "filter", "add", "VoiceStream", "-t", "TCP", "-p", "443"])
                   and run(["pktmon", "start", "--capture", "--comp", "nics", "--pkt-size", "0",
                            "-f", str(out / "packets.etl"), "-s", "2048"]))
        print("Packet capture running." if capture else "  ! Packet capture not running.")
    gpu_done = threading.Event()
    threading.Thread(target=gpu_log, args=(out / "gpu.csv", gpu_done), daemon=True).start()
    programs = {}  # typeperf, started with the node so that its process is in the per-program columns

    log = NodeLog(start)
    marks = open(out / "marks.csv", "w", encoding="utf-8")
    marks.write("mark,utc,local,seconds_since_recording_start,kind,note\n")
    count = 0
    typed = ""
    recording_at = None  # when the node commands went out
    echo_until = 0.0
    next_status = 0.0
    last_wait_note = 0.0
    print("\nWaiting for the nDisplay node (start nDisplay Launch now) ...")
    try:
        while True:
            now = time.time()
            for line in log.read():
                if now < echo_until and ECHO.search(line):
                    print("  node:", line[:200])

            if recording_at is None and log.frames:
                if now - log.frames[0] >= 10:
                    programs["typeperf"] = start_system_log(out)
                    if perf:
                        recording_at = time.time()
                        perf_sweep(out, log, trace_name)
                        break
                    commands = ["log LogAudioMixerDebug Log", "au.MinLogTimeBetweenUnderrunWarnings 0",
                                "au.LogRenderTimes 1", "SETNOPEC MRLabBehaviorComponent bTraceBehavior True",
                                "r.GPUCsvStatsEnabled 1", "CsvProfile Start", "Trace.Stop",
                                f"Trace.File {trace_name} default,counters,loadtime", "Trace.Bookmark RecordStart"]
                    for attempt in range(30):
                        if node(commands[0]):
                            break
                        time.sleep(1)
                    else:
                        print("  ! The node does not answer on its events port: nothing switched on in it.")
                    for command in commands[1:]:
                        time.sleep(0.3)
                        if not node(command):
                            print(f"  ! not sent: {command}")
                    recording_at = time.time()
                    echo_until = recording_at + 6
                    next_status = recording_at + 60
                    print(f"\nRECORDING since {clock(recording_at)}. Test Frank now; Enter at every problem.")
            elif recording_at is None and now - last_wait_note > 30:
                if last_wait_note:
                    print("  ... still waiting for the node's frames in Saved/Logs/Node_0.log")
                last_wait_note = now

            if recording_at is not None and now >= next_status:
                minute = [t for t in log.frames if t >= now - 60]
                gaps = [b - a for a, b in zip(minute, minute[1:])]
                trace = SAVED / "Profiling" / trace_name
                size = trace.stat().st_size / 1e6 if trace.exists() else 0
                print(f"[{(now - recording_at) / 60:.0f} min] {len(minute) / 60:.1f} frames/s, longest frame "
                      f"{max(gaps, default=0) * 1000:.0f} ms, underrun log lines {log.underruns}, trace {size:.0f} MB, "
                      f"marks {count}")
                next_status += 60
                if shutil.disk_usage(SAVED).free < 2e9:
                    print("Less than 2 GB free on the disk: stopping.")
                    break
            if recording_at is not None and now - recording_at > MAX_MINUTES * 60:
                print(f"{MAX_MINUTES} minutes reached: stopping.")
                break

            stop = False
            while msvcrt.kbhit():
                char = msvcrt.getwch()
                if char in ("\x00", "\xe0"):
                    msvcrt.getwch()  # arrow and function keys
                elif char == "\x03":
                    raise KeyboardInterrupt
                elif char == "\b":
                    if typed:
                        typed = typed[:-1]
                        print("\b \b", end="", flush=True)
                elif char in "\r\n":
                    pressed = time.time()
                    print()
                    text = typed.strip()
                    typed = ""
                    if text.lower() == "q":
                        stop = True
                        break
                    count += 1
                    kind = KINDS.get(text[:1].lower(), "?") if text else "?"
                    note = text[1:].strip() if kind != "?" else text
                    since = f"{pressed - recording_at:.3f}" if recording_at else ""
                    utc = datetime.fromtimestamp(pressed, timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                    marks.write(f"{count},{utc},{clock(pressed)},{since},{kind},\"{note.replace(chr(34), chr(39))}\"\n")
                    marks.flush()
                    if recording_at:
                        node(f"Trace.Bookmark Mark{count}_{kind}")
                    print(f"  mark {count} ({kind}) at {clock(pressed)}")
                else:
                    typed += char
                    print(char, end="", flush=True)
            if stop:
                break
            time.sleep(0.05)
    except KeyboardInterrupt:
        print("\nStopped with Ctrl+C.")
    finally:
        marks.close()
        print("\nStopping ...")
        if recording_at is not None:
            for command in ["Trace.Bookmark RecordStop", "CsvProfile Stop", "Trace.Stop",
                            "SETNOPEC MRLabBehaviorComponent bTraceBehavior False", "au.LogRenderTimes 0"]:
                if not node(command):
                    print(f"  ! not sent (node closed?): {command}")
                time.sleep(0.3)
        gpu_done.set()
        for program in programs.values():
            if program and program.poll() is None:
                program.terminate()
                try:
                    program.wait(5)
                except subprocess.TimeoutExpired:
                    program.kill()
        if capture:
            run(["pktmon", "stop"])
            print("Converting the packet capture ...")
            run(["pktmon", "etl2pcap", str(out / "packets.etl"), "-o", str(out / "packets.pcapng")])
            run(["pktmon", "filter", "remove"])
        collect(out, start, trace_name, recording_at is not None)


def collect(out, start, trace_name, recorded):
    """Moves or copies the node's files of this run into the output folder."""
    if recorded:
        trace = SAVED / "Profiling" / trace_name
        csv_dir = SAVED / "Profiling" / "CSV"
        deadline = time.time() + 20
        last_size = -1
        while time.time() < deadline:  # the trace closes and the CSV profile is written a moment after the stop
            size = trace.stat().st_size if trace.exists() else -1
            csvs = [p for p in csv_dir.glob("*.csv") if p.stat().st_mtime >= start] if csv_dir.exists() else []
            if size == last_size and size >= 0 and csvs:
                break
            last_size = size
            time.sleep(2)
        if trace.exists():
            try:
                shutil.move(str(trace), str(out / trace_name))
            except OSError:
                shutil.copy2(trace, out / trace_name)
        else:
            print(f"  ! no trace file {trace}")
        csvs = [p for p in csv_dir.glob("*.csv") if p.stat().st_mtime >= start] if csv_dir.exists() else []
        for path in csvs:
            shutil.copy2(path, out / path.name)
        if not csvs:
            print("  ! no CSV profile found")
    time.sleep(1)
    if NODE_LOG.exists():
        shutil.copy2(NODE_LOG, out / "Node_0.log")
    for path in (SAVED / "Screenshots").rglob("*.png") if (SAVED / "Screenshots").exists() else []:
        if path.stat().st_mtime >= start:
            shutil.copy2(path, out / path.name)
    behaviour = [p for p in (SAVED / "Recordings").glob("*-behavior.jsonl") if p.stat().st_mtime >= start]
    for path in behaviour:
        shutil.copy2(path, out / path.name)
    if recorded and not behaviour and not (out / "perf_steps.csv").exists():
        print("  ! no behaviour trace found (Frank's voice buffer level is missing)")
    total = sum(p.stat().st_size for p in out.iterdir() if p.is_file())
    print(f"\nDone. Folder: {out}  ({total / 1e6:.0f} MB)")
    for path in sorted(out.iterdir()):
        print(f"  {path.name}  {path.stat().st_size / 1e6:.1f} MB")
    print("Copy this folder to the USB stick, with the hub's tracking recording of the same time.")


if __name__ == "__main__":
    main()
