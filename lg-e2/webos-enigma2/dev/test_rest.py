# SPDX-License-Identifier: GPL-2.0-only
"""test_rest.py BRIDGE: a page that leaves, the rest, and another page that comes back (Linux)."""
import socket
import subprocess
import sys
import time

b = subprocess.Popen([sys.argv[1], "rest", "demo"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
port = int(b.stdout.readline().split()[1])


def page():
    w = socket.create_connection(("127.0.0.1", port))
    w.sendall(b"GET / HTTP/1.1\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n")
    w.settimeout(.4)
    d = b""
    try:
        while True:
            x = w.recv(1 << 20)
            if not x:
                break
            d += x
    except socket.timeout:
        pass
    d, text, pictures = d.split(b"\r\n\r\n", 1)[1], [], []
    while d:
        n, h = d[1] & 127, 2
        if n >= 126:
            h = 4 if n == 126 else 10
            n = int.from_bytes(d[2:h], "big")
        (text if d[0] & 15 == 1 else pictures).append(d[h:h + n].decode() if d[0] & 15 == 1 else n)
        d = d[h + n:]
    return w, text, pictures


rss = lambda: int([l for l in open("/proc/%d/status" % b.pid) if l.startswith("VmRSS")][0].split()[1])
plugin = socket.socket(socket.AF_UNIX)
plugin.connect("\0rest.redare")
plugin.settimeout(1)
w, text, pictures = page()
print("first page", text, pictures)
plugin.sendall(b"SESSION\nINTERFACE 1\n")
time.sleep(.1)
w.close()
time.sleep(.1)
before = rss()
b.stdin.write(b"rest\n")
b.stdin.flush()
print("told to Enigma2", plugin.recv(100), "| memory of the bridge", before, "->", (time.sleep(.2), rss())[1], "kB")
b.stdin.write(b"rest\n")
b.stdin.flush()
t = time.time()
w, text2, pictures2 = page()
print("page that comes back", text2, pictures2, "| told", plugin.recv(100))
assert text2 == ["B 0", "P INTERFACE 0"] and pictures2 and pictures2[0] == pictures[0], "the interface must be there at once"
b.stdin.write(b"rest\n")        # a page is there: nothing happens
b.stdin.flush()
try:
    print("NOT OK", plugin.recv(100))
except socket.timeout:
    print("with a page there is no rest: ok")
b.stdin.close()
print("the end", b.wait(9))
