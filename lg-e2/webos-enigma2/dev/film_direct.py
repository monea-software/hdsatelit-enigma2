# SPDX-License-Identifier: GPL-2.0-only
"""film_direct.py BRIDGE PES.ts FILM.mp4 WEB STEPS PORT: a film that the page plays by its address, with Enigma2 as its master, without a television (Linux; the page in a browser:
http://127.0.0.1:PORT/). PES.ts: MPEG-4 with sound, what Enigma2 would send; FILM.mp4: a film as long, with two sounds, which the browser can play. Here is what Enigma2 does:
plays, pauses, goes on, jumps, takes another sound, reaches the end; and what must come back: the clock of the page.
With "refuse" at the end the file is not given, so the page must ask for the stream; the first packet must not be lost."""
import http.server
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time

bridge, ts, film, web, steps, port = sys.argv[1:6] + [int(sys.argv[6])]
refuse, NAME = "refuse" in sys.argv, "film.%d" % os.getpid()
b = subprocess.Popen([bridge, NAME], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
ws = int(b.stdout.readline().split()[1])
said, page = [], []


def err():
    for l in b.stderr:
        said.append(l.decode(errors="replace").strip())
        if said[-1].startswith("[page]"):
            page.append(said[-1][7:])


threading.Thread(target=err, daemon=True).start()
STUB = """<script>
window.PalmServiceBridge=function(){this.call=function(u){var t=this;if(/\\/start$/.test(u))setTimeout(function(){t.onservicecallback(JSON.stringify({returnValue:true,mute:true,ws:%d}))},50)}};
window.close=function(){};</script>""" % ws


class Page(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/film":
            if refuse:
                self.send_response(415)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            z, m = os.path.getsize(film), re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            a = int(m[1]) if m else 0
            e = min(int(m[2]) if m and m[2] else z - 1, z - 1)
            self.send_response(206 if m else 200)
            for k, v in (("Content-Type", "video/mp4"), ("Accept-Ranges", "bytes"), ("Content-Length", str(e - a + 1))) + ((("Content-Range", "bytes %d-%d/%d" % (a, e, z)),) if m else ()):
                self.send_header(k, v)
            self.end_headers()
            try:
                with open(film, "rb") as f:
                    f.seek(a)
                    self.wfile.write(f.read(e - a + 1))
            except OSError:
                pass
            return
        f = {"/": web + "/index.html", "/app.js": web + "/app.js", "/steps.js": steps}.get(p)
        d = open(f, "rb").read() if f else b""
        if p == "/":
            d = d.replace(b"<meta charset", STUB.encode() + b"<meta charset", 1)
        self.send_response(200 if f else 404)
        self.send_header("Content-Type", "text/html" if p == "/" else "text/javascript")
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)

    def log_message(self, *a):
        pass


threading.Thread(target=http.server.ThreadingHTTPServer(("0.0.0.0", port), Page).serve_forever, daemon=True).start()


def split(path):
    d, out, types, cur = open(path, "rb").read(), [], {}, {}
    for i in range(0, len(d) - 187, 188):
        t = d[i:i + 188]
        pid, start, a = (t[1] & 31) << 8 | t[2], t[1] & 64, t[3] >> 4 & 3
        x = t[4 + (t[4] + 1 if a & 2 else 0):] if a & 1 else b""
        if pid == 0x1000 and start:
            s = x[1:]
            n, k = ((s[1] & 15) << 8 | s[2]) - 1, 12 + ((s[10] & 15) << 8 | s[11])
            while k < n:
                types[(s[k + 1] & 31) << 8 | s[k + 2]] = s[k]
                k += 5 + ((s[k + 3] & 15) << 8 | s[k + 4])
        elif pid in types:
            if start:
                if cur.get(pid):
                    out.append((pid, cur[pid]))
                cur[pid] = b""
            if pid in cur:
                cur[pid] += x
    return out + list(cur.items()), types


def moved(p, back):
    """the times of a transport stream begin at 1.4 s, those of a film at 0"""
    n = p[8]
    if not p[7] & 0x80:
        return p, None
    q, times = bytearray(p), []
    for at in (9, 14) if p[7] & 0x40 else (9,):
        v = ((p[at] >> 1 & 7) << 30 | p[at + 1] << 22 | (p[at + 2] & 254) << 14 | p[at + 3] << 7 | p[at + 4] >> 1) - back
        v = max(v, 0)
        times.append(v)
        q[at:at + 5] = bytes([p[at] & 0xf0 | v >> 29 & 14 | 1, v >> 22 & 255, v >> 14 & 254 | 1, v >> 7 & 255, v << 1 & 254 | 1])
    return bytes(q), times[-1] / 90000


raw, types = split(ts)
vid = [p for p, t in types.items() if t == 0x10][0]
first = [x for x in raw if x[0] == vid][0][1]
back = (first[9] >> 1 & 7) << 30 | first[10] << 22 | (first[11] & 254) << 14 | first[12] << 7 | first[13] >> 1
pes = {0: [], 1: []}
for pid, d in raw:
    d, t = moved(d, back)
    pes[0 if pid == vid else 1].append((t, d))
whole = [i for i, (t, d) in enumerate(pes[0]) if d.find(b"\0\0\1\xb6") >= 0 and not d[d.find(b"\0\0\1\xb6") + 4] >> 6]
CODEC = {0: 4, 1: {0x81: 5, 0x03: 1, 0x0f: 3}[[t for p, t in types.items() if p != vid][0]]}


def link(suffix):
    s = socket.socket(socket.AF_UNIX)
    s.connect("\0" + NAME + suffix)
    return s


screen, plugin = link(""), link(".redare")
clock, ended, sent = [], [], {0: 0, 1: 0}


def hears():
    while True:
        m = screen.recv(32, socket.MSG_WAITALL)
        if len(m) < 32:
            return
        v = struct.unpack("<8i", m)
        if v[0] == 21 and v[1] == 0:
            clock.append((time.time(), (v[3] << 32 | v[2] & 0xffffffff) / 90000, v[4]))


threading.Thread(target=hears, daemon=True).start()
socks = {}


def feed(at):
    """the decoder of Enigma2 opened anew at this place: from the last whole picture, as after a jump"""
    k = max(i for i in whole if pes[0][i][0] <= at)
    begin = pes[0][k][0]
    for h, start in ((0, k), (1, min(i for i, x in enumerate(pes[1]) if x[0] >= begin))):
        if h in socks:
            socks[h].close()
        s = socks[h] = link(".es")
        s.sendall(struct.pack("<8i", 40, h, CODEC[h], 0, 0, 0, 0, 0))

        def run(s=s, h=h, start=start):
            try:
                for t, d in pes[h][start:]:
                    s.sendall(d)
                    sent[h] = t or sent[h]
                screen.sendall(struct.pack("<8i", 30, h, 71 if h else 82, 0, 0, 0, 0, 0))
                if s.recv(1) == b"":
                    return
                ended.append(h)
            except OSError:
                pass
        threading.Thread(target=run, daemon=True).start()
        time.sleep(.03)
    return begin


def wait(what, f, seconds=12):
    t = time.time()
    while time.time() - t < seconds:
        if f():
            return round(time.time() - t, 2)
        time.sleep(.02)
    print("NOT OK", what, "| last clock", clock[-1:], "| page", page[-4:])
    done(1)


def done(code):
    for l in said[-40:] if code else []:
        print("   ", l[:170])
    b.kill()
    os._exit(code)


now = lambda: clock[-1][1] if clock else -1
driver = lambda k, nr: screen.sendall(struct.pack("<8i", 30, k, nr, 0, 0, 0, 0, 0))
print("page at http://127.0.0.1:%d/ , bridge at %d" % (port, ws), flush=True)
wait("the page", lambda: any("page ready" in x for x in page), 60)
plugin.sendall(("KIND film http://127.0.0.1:%d/film\nTRACK 1\n" % port).encode())
feed(0)
if refuse:
    wait("the stream after the refusal", lambda: any("STREAM" in x for x in page))
    print([x for x in page if "FILM" in x or "STREAM" in x or "failed" in x], [x for x in said if x.startswith("[film]")])
    done(0)
print("begins after", wait("the beginning", lambda: len(clock) > 3 and now() > 1), "s, clock %.2f, sent up to %.1f s" % (now(), sent[0]))
time.sleep(2)
held = sent[0] - now()
driver(0, 23)
wait("the pause", lambda: clock[-1][2] == 0)
a = now()
time.sleep(1.5)
print("pause: moved %.3f s in 1.5 s; Enigma2 is %.1f s ahead" % (now() - a, held))
driver(0, 24)
wait("goes on", lambda: clock[-1][2] == 1 and now() > a + .5)
for to in (43, 12):
    begin, n = feed(to), len(clock)
    print("jump to %d (whole picture at %.2f): clock there after" % (to, begin), wait("the jump", lambda: len(clock) > n + 1 and begin - .1 <= now() < begin + 3), "s: %.2f" % now())
    time.sleep(1)
driver(0, 23)
time.sleep(.5)
begin, n = feed(30), len(clock)
wait("a jump in a pause", lambda: len(clock) > n and begin - .1 <= now() < begin + 1)
a = now()
time.sleep(1)
print("jump in a pause: at %.2f, moved %.3f s" % (a, now() - a))
driver(0, 24)
begin, n = feed(56), len(clock)
wait("near the end", lambda: len(clock) > n + 1 and begin - .1 <= now())
print("the end, told to both halves after", wait("the end", lambda: sorted(set(ended)) == [0, 1], 25), "s, clock %.2f" % now())
print([x for x in page if "FILM" in x or "SOUND" in x or "END" in x or "failed" in x])
done(0)
