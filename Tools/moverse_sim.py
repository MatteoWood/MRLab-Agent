r"""Fake Moverse tracking stream, for testing without a person tracked (laptop, or the LED wall PC over remote desktop).

Sends the UDP/JSON packets that the Moverse Live Link plugin reads: subject Actor0 with the
25 moverserig_* bones, standing upright and facing the wall, with the head following a loop.
NDC_Basic then prints the head position instead of INVALID and moves the eye cameras with it.

Usage:
    python Tools/moverse_sim.py          (a visitor walking round and round: 2 m in front of the middle of the wall,
                                          to the right, back to 6 m, to the left, again; Ctrl+C to stop)
    python Tools/moverse_sim.py stand 3  (stand 3 m in front of the middle of the wall, small sway)
    python Tools/moverse_sim.py stand 3 120  (the same, 120 cm to the right seen facing the wall)
    python Tools/moverse_sim.py across 3 (walk 1.5 m to each side and back at 3 m, 12 s per round)
    python Tools/moverse_sim.py visit    (absent 10 s, approach from 6 m to 2.5 m in 15 s, stand 60 s,
                                          walk across in 10 s, leave to 7 m in 10 s, then gone)
    ... --lab                            (on the LED wall PC, with any of the above)

On the LED wall PC, with the engine's Python, after "Stop tracking" on the hub (two heads at once make the view jump):
    "C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\moverse_sim.py stand 2 --lab
There the plugin listens only on the address in the Moverse preset, which is one of that PC's own addresses: --lab
sends to all of them (found here, so no address is written in this public repo). It only sends packets: nothing
in Unreal or the project changes, and 0.5 s after Ctrl+C Unreal treats the head as lost, as when the hub stops.

Unreal must load the Moverse plugin: start the editor with -EnablePlugins=MoversePlugin
(nDisplay Launch passes it already). On the laptop the plugin was rebuilt to listen on all local
addresses when it cannot open the lab address from the preset; see CLAUDE.md.

Coordinates below are the tracking coordinates NDC_Basic prints, in cm: X towards the wall,
Y to the right (seen facing the wall), Z height above the floor. The middle of the wall surface
is at X=309, Y=16.
"""
import json
import math
import socket
import time

# --- Default path: a visitor walking round and round (edit these) ---
NEAR, FAR = 2.0, 6.0           # metres in front of the wall at the nearest and farthest point
SIDE = 150.0                   # cm to each side of the middle of the wall at the widest point
HEIGHT = 165.0                 # head height in cm
SPEED = 80.0                   # cm/s, a slow walk
RATE = 60                      # frames per second (Moverse runs at 50 or 60)
PORT = 54321                   # port from the Moverse preset

SUBJECT = "Actor0"

# Moverse rig (from /Game/Actor0/asset): name, parent index, location relative to the parent.
# Rig axes: X to the person's left, Y down, Z forward. Bone rotations are identity in this pose.
BONES = [
    ("moverserig_Pivot", -1, (0.0, 0.0, 0.0)),
    ("moverserig_Pelvis", 0, (-0.2328, -95.3471, 2.9980)),
    ("moverserig_LeftHip", 1, (5.9682, 8.3540, -1.6647)),
    ("moverserig_LeftKnee", 2, (4.1132, 37.6328, 0.8016)),
    ("moverserig_LeftAnkle", 3, (-1.5142, 41.6523, -3.8239)),
    ("moverserig_LeftFoot", 4, (3.8980, 5.9398, 12.1897)),
    ("moverserig_RightHip", 1, (-6.1412, 9.1789, -1.2318)),
    ("moverserig_RightKnee", 6, (-4.1145, 37.4555, -0.4463)),
    ("moverserig_RightAnkle", 7, (1.9105, 40.9963, -3.5354)),
    ("moverserig_RightFoot", 8, (-3.4666, 6.0737, 13.0106)),
    ("moverserig_Spine1", 1, (0.4320, -12.7213, -4.0101)),
    ("moverserig_Spine2", 10, (0.5017, -14.2736, 2.7621)),
    ("moverserig_Spine3", 11, (-0.2279, -5.8120, 0.3739)),
    ("moverserig_Neck", 12, (-1.3269, -21.4987, -3.6790)),
    ("moverserig_Head", 13, (1.0031, -8.8843, 5.0896)),
    ("moverserig_LeftCollar", 12, (7.2478, -11.5423, -2.0013)),
    ("moverserig_LeftShoulder", 15, (12.4563, -4.4473, -2.0196)),
    ("moverserig_LeftElbow", 16, (25.0649, 1.4353, -2.3049)),
    ("moverserig_LeftWrist", 17, (26.1919, -1.2614, -0.6985)),
    ("moverserig_LeftHand", 18, (8.6448, 1.0644, -1.5423)),
    ("moverserig_RightCollar", 12, (-8.3918, -11.3703, -2.5034)),
    ("moverserig_RightShoulder", 20, (-11.4825, -4.5847, -0.9397)),
    ("moverserig_RightElbow", 21, (-25.5946, 1.2095, -3.1986)),
    ("moverserig_RightWrist", 22, (-26.4602, -0.5962, -0.5802)),
    ("moverserig_RightHand", 23, (-8.8685, 0.8668, -0.9961)),
]
HEAD = 14

# The plugin turns the root rotation by +90 degrees about X; sending the inverse keeps the body
# upright in rig axes, which is what the lab data shows (head about 158 cm above the floor).
ROOT_ROTATION = [-math.sqrt(0.5), 0.0, 0.0, math.sqrt(0.5)]
IDENTITY = [0.0, 0.0, 0.0, 1.0]
ONE = [1.0, 1.0, 1.0]


def head_offset():
    """Head location relative to the root bone, in rig axes."""
    x = y = z = 0.0
    i = HEAD
    while i > 0:
        dx, dy, dz = BONES[i][2]
        x, y, z = x + dx, y + dy, z + dz
        i = BONES[i][1]
    return x, y, z


def head_path(t):
    """Head position in tracking coordinates at time t (seconds): an ellipse from NEAR in front of the middle of the
    wall to the right, to FAR, to the left and back, forever, with a small bob per step."""
    depth, side = 50.0 * (FAR - NEAR), SIDE  # half axes in cm
    perimeter = math.pi * (3.0 * (depth + side) - math.sqrt((3.0 * depth + side) * (depth + 3.0 * side)))
    a = 2.0 * math.pi * t * SPEED / perimeter
    return (WALL_X - 50.0 * (NEAR + FAR) + depth * math.cos(a),
            16.0 + side * math.sin(a),
            HEIGHT + 1.5 * math.sin(2.0 * math.pi * 1.8 * t))


WALL_X = 309.0  # tracking X of the wall surface; d metres in front of it is X = WALL_X - 100 d


def stand_path(d, side=0.0):
    def path(t):
        return (WALL_X - 100.0 * d + 1.5 * math.sin(0.7 * t), 16.0 + side + 2.0 * math.sin(0.43 * t), 165.0 + 0.8 * math.sin(1.1 * t))
    return path


def across_path(d):
    def path(t):
        return (WALL_X - 100.0 * d, 16.0 + 150.0 * math.sin(2.0 * math.pi * t / 12.0), 165.0)
    return path


def visit_path(t):
    """Arrive, stand, walk across, leave; None while absent."""
    lerp = lambda a, b, u: a + (b - a) * max(0.0, min(1.0, u))
    if t < 10.0:
        return None
    if t < 25.0:
        u = (t - 10.0) / 15.0
        return (lerp(WALL_X - 600.0, WALL_X - 250.0, u), lerp(80.0, 16.0, u), 165.0)
    if t < 85.0:
        return stand_path(2.5)(t)
    if t < 95.0:
        return (WALL_X - 250.0, lerp(16.0, -150.0, (t - 85.0) / 10.0), 165.0)
    if t < 105.0:
        u = (t - 95.0) / 10.0
        return (lerp(WALL_X - 250.0, WALL_X - 700.0, u), -150.0, 165.0)
    return "end"


def subject_packet():
    bones = [{"Name": name, "Parent": parent} for name, parent, _ in BONES]
    return json.dumps({SUBJECT: [{"Type": "CharacterSubject"}] + bones}, separators=(",", ":")).encode()


def frame_packet(head, offset):
    # NDC_Basic maps the head's rig location (x, y, z) to tracking (z, -x, -y); this is the inverse.
    hx, hy, hz = head
    root = [round(-hy - offset[0], 4), round(-hz - offset[1], 4), round(hx - offset[2], 4)]
    bones = [{"Location": root, "Rotation": ROOT_ROTATION, "Scale": ONE}]
    bones += [{"Location": list(loc), "Rotation": IDENTITY, "Scale": ONE} for _, _, loc in BONES[1:]]
    return json.dumps({SUBJECT: [{"Type": "CharacterAnimation"}] + bones}, separators=(",", ":")).encode()


def own_addresses():
    """This PC's IPv4 addresses, without loopback (the lab plugin listens on one of them)."""
    infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    return sorted({info[4][0] for info in infos if not info[4][0].startswith("127.")})


def main():
    import sys
    args = [arg for arg in sys.argv[1:] if arg != "--lab"]
    # The laptop's rebuilt plugin listens on all addresses: loopback is enough (more would arrive twice).
    targets = [(address, PORT) for address in own_addresses()] if "--lab" in sys.argv[1:] else [("127.0.0.1", PORT)]
    mode = args[0] if args else "loop"
    if mode == "stand" and len(args) > 2:
        path = stand_path(float(args[1]), float(args[2]))  # stand <m> <cm to the right, seen facing the wall>
    else:
        path = {"loop": head_path, "visit": visit_path}.get(mode) or (stand_path if mode == "stand" else across_path)(float(args[1]))
    if not targets:
        sys.exit("This PC has no network address besides loopback.")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    offset = head_offset()
    subject = subject_packet()
    print(f"Sending fake Moverse data to port {PORT} of {len(targets)} address(es) of this PC at {RATE} Hz, {mode}. "
          f"Ctrl+C to stop.")
    start = next_frame = time.perf_counter()
    frame = 0
    try:
        while True:
            t = time.perf_counter() - start
            head = path(t)
            if head == "end":
                print(" Gone.")
                return
            if head is None:
                frame += 1
                next_frame += 1.0 / RATE
                time.sleep(max(0.0, next_frame - time.perf_counter()))
                continue
            if frame % RATE == 0:
                # Sent every second, so Unreal can start or restart at any time.
                for target in targets:
                    sock.sendto(subject, target)
                print(f"\rt={t:7.1f} s  head X={head[0]:.3f} Y={head[1]:.3f} Z={head[2]:.3f}   ", end="", flush=True)
            packet = frame_packet(head, offset)
            for target in targets:
                sock.sendto(packet, target)
            frame += 1
            next_frame += 1.0 / RATE
            time.sleep(max(0.0, next_frame - time.perf_counter()))
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
