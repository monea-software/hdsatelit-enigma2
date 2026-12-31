"""Corecteaza numai declaratia ASCII falsa a cataloagelor UTF-8 din sursa fixata."""
from pathlib import Path
import re
import sys


def normalizeaza(radacina):
    schimbate = 0
    for p in sorted(Path(radacina).rglob("*.po")):
        date = p.read_bytes()
        date.decode("utf-8")  # Nu se ghiceste si nu se transcoda o codare necunoscuta.
        m = re.search(rb'^"Content-Type: text/plain; charset=([^\\"]+)\\n"\r?$', date, re.M)
        if m is None or m.group(1) not in (b"ASCII", b"UTF-8"):
            raise ValueError("declaratie de codare necunoscuta: " + str(p))
        if m.group(1) == b"ASCII":
            p.write_bytes(date[:m.start(1)] + b"UTF-8" + date[m.end(1):])
            schimbate += 1
    return schimbate


if __name__ == "__main__":
    print("tvManager: %d declaratii de codare corectate" % normalizeaza(sys.argv[1]))
