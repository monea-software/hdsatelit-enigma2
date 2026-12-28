# SPDX-License-Identifier: GPL-2.0-only
"""test_bridge.py BRIDGE FILE.ts [fast]: gives the packets of a file to the bridge as ecran.so does, plays the part of the page and of the player, and
writes what comes out in out-FILE.ts, to be compared with ffprobe. Linux only (abstract sockets)."""
import base64
import os
import socket
import struct
import subprocess
import sys
import threading
import time

bridge, path, fast = sys.argv[1], sys.argv[2], "fast" in sys.argv
name = "test.%d" % os.getpid()
p = subprocess.Popen([bridge, name], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
port = int(p.stdout.readline().split()[1])


def split(path):
    """{pid: [PES]} of a transport stream, with the stream types"""
    b, out, types, cur = open(path, "rb").read(), [], {}, {}
    for i in range(0, len(b) - 187, 188):
        t = b[i:i + 188]
        pid, start, a = (t[1] & 31) << 8 | t[2], t[1] & 64, t[3] >> 4 & 3
        d = t[4 + (t[4] + 1 if a & 2 else 0):] if a & 1 else b""
        if pid == 0x1000 and start:
            s = d[1:]
            n = ((s[1] & 15) << 8 | s[2]) + 3 - 4
            k = 12 + ((s[10] & 15) << 8 | s[11])
            while k < n:
                types[(s[k + 1] & 31) << 8 | s[k + 2]] = s[k]
                k += 5 + ((s[k + 3] & 15) << 8 | s[k + 4])
        elif pid in types:
            if start:
                if cur.get(pid):
                    out.append((pid, cur[pid]))
                cur[pid] = b""
            if pid in cur:
                cur[pid] += d
    out += list(cur.items())
    return out, types


pes, types = split(path)
KIND = {0x1b: (0, 1), 0x24: (0, 2), 0x02: (0, 3), 0x03: (1, 1), 0x0f: (1, 3), 0x81: (1, 5), 0x87: (1, 6), 0x10: (0, 4)}
if "avi" in sys.argv:           # MPEG-4 as GStreamer finds it in an avi: only a whole picture has a time, and that is its place in the file
    for n_, (pid, b) in enumerate(pes):
        if KIND[types[pid]] == (0, 4):
            at, h = b.find(b"\0\0\1\xb6"), b[8]
            if b[at + 4] >> 6:
                b = b[:7] + b"\0\0" + b[9 + h:]
            elif b[7] >> 6 == 3:
                b = b[:7] + b"\x80\5" + bytes([b[14] & 15 | 32]) + b[15:19] + b[9 + h:]
            pes[n_] = (pid, b)
ws = socket.create_connection(("127.0.0.1", port))
ws.sendall(b"GET / HTTP/1.1\r\nSec-WebSocket-Key: " + base64.b64encode(os.urandom(16)) + b"\r\n\r\n")
buf, lines = b"", []


def page():
    global buf
    while True:
        d = ws.recv(65536)
        if not d:
            return
        buf += d
        if b"\r\n\r\n" in buf[:200]:
            buf = buf.split(b"\r\n\r\n", 1)[1]
        while len(buf) > 2 and len(buf) >= 2 + (buf[1] & 127):
            n = buf[1] & 127
            lines.append((time.time(), buf[2:2 + n].decode("latin1")))
            buf = buf[2 + n:]


threading.Thread(target=page, daemon=True).start()
socks = {}
screen = socket.socket(socket.AF_UNIX)
screen.connect("\0" + name)


def begin():
    """a new connection for each half, as after a jump in a film; the picture first, the sound a moment later"""
    for pid, t in sorted(types.items(), key=lambda x: KIND[x[1]][0]):
        k, codec = KIND[t]
        s = socket.socket(socket.AF_UNIX)
        s.connect("\0" + name + ".es")
        s.sendall(struct.pack("<8i", 40, k, codec, 0, 0, 0, 0, 0))
        if pid in socks:
            socks[pid].close()
        socks[pid] = s
        if "jump" in sys.argv and k == 0:       # the first pictures come before the sound is opened again
            for p_, b_ in [x for x in pes if x[0] == pid][:20]:
                s.sendall(b_)
        time.sleep(.03)


begin()
got = bytearray()


ended = []


def player():
    seen = 0
    while True:
        while len([x for _t, x in lines if x[:2] == "T " and x[2] != "-"]) <= seen:
            time.sleep(.01)
        seen = len([x for _t, x in lines if x[:2] == "T " and x[2] != "-"])
        got.clear()
        play()
        ended.append(time.time())


def play():
    n = [x for _t, x in lines if x[:2] == "T " and x[2] != "-"][-1].split()[1]
    s = socket.create_connection(("127.0.0.1", port))
    s.sendall(("GET /es/%s.ts HTTP/1.1\r\n\r\n" % n).encode())
    while True:
        d = s.recv(1 << 18)
        if not d:
            return
        got.extend(d)


th = threading.Thread(target=player, daemon=True)
th.start()
if "jump" in sys.argv:
    for pid, b in pes[:600]:
        socks[pid].sendall(b)
    time.sleep(1)
    print("before the jump", len(got), "bytes")
    begin()
    seen_ = set()
    vid = [x for x in types if KIND[types[x]][0] == 0][0]
    skip = 20
    pes = [x for i, x in enumerate(pes) if not (x[0] == vid and sum(1 for y in pes[:i] if y[0] == vid) < skip)] if len(pes) < 9000 else pes
t0, first = time.time(), None
when = lambda b: ((b[9] >> 1 & 7) << 30 | b[10] << 22 | (b[11] & 254) << 14 | b[12] << 7 | b[13] >> 1) / 90000 if b[7] & 128 else None
if "pcm" in sys.argv:           # the sound as samples, 44100 a second, as GStreamer decodes it; a tone of 440
    import math
    apid = [x for x in types if KIND[types[x]][0] == 1][0]
    KIND = {**KIND, types[apid]: (1, 7)}
    socks[apid].close()
    s = socket.socket(socket.AF_UNIX)
    s.connect("\0" + name + ".es")
    s.sendall(struct.pack("<8i", 40, 1, 7, 0, 0, 0, 0, 0))
    socks[apid] = s
    new = [x for x in pes if x[0] != apid]
    for i in range(400):
        t = int(126000 + i * 1024 / 44100 * 90000)
        d = b"".join(struct.pack("<hh", *[int(8000 * math.sin(2 * math.pi * 440 * (i * 1024 + j) / 44100))] * 2) for j in range(1024))
        h = struct.pack(">I", len(d)) + struct.pack("<HHIIHHH", 1, 2, 44100, 176400, 4, 16, 0)
        l = 8 + len(h) + len(d)
        new.append((apid, b"\0\0\1\xc0" + struct.pack(">H", l) + b"\x81\x80\5" + bytes([0x21 | (t >> 29 & 14), t >> 22 & 255, 1 | (t >> 14 & 254), t >> 7 & 255, 1 | (t << 1 & 254)]) + h + d))
    pes = sorted(new, key=lambda x: when(x[1]) or 0)
sent = {}
for pid, b in pes:
    w = when(b)
    if first is None and w:
        first = w
    if not fast and w:
        time.sleep(max(0, w - first - .4 - (time.time() - t0)))
        if time.time() - t0 > 8:
            break
    k = KIND[types[pid]][0]
    if k == 0:          # a broadcast tells no length for the picture
        b = b[:4] + b"\0\0" + b[6:]
    socks[pid].sendall(b)
    sent[k] = sent.get(k, 0) + 1
if "end" in sys.argv:           # what the sinks of GStreamer ask for at the end of a film
    screen.sendall(struct.pack("<8i", 30, 0, 82, 1, 0, 0, 0, 0) + struct.pack("<8i", 30, 1, 71, 1, 0, 0, 0, 0))
time.sleep(1.5)
print("the player's connection ended:", bool(ended))
out = os.path.join(os.path.dirname(os.path.abspath(path)), "out-" + ("-".join([x for x in sys.argv[3:]] + [""])) + os.path.basename(path))
if b"matroska" in bytes(got[:600]):
    out = out[:-3] + ".mkv"
open(out, "wb").write(bytes(got).split(b"\r\n\r\n", 1)[1])
print("sent", sent, "lines", [x for _t, x in lines])
p.stdin.close()
print("bridge ended", p.wait(3))
