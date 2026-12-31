# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""FWL1312A: despacheteaza data.tar.gz din pachete .ipk intr-un dosar (cum le pune opkg), pentru probe pe PC.
Folosire: py despacheteaza_ipk.py DOSAR_TINTA pachet1.ipk [pachet2.ipk ...]"""
import io
from pathlib import Path
import sys
import tarfile


def membri_ar(date):
    poz = 8
    while poz + 60 <= len(date):
        cap = date[poz:poz + 60]
        nume = cap[:16].decode().strip().rstrip('/')
        marime = int(cap[48:58].decode().strip())
        yield nume, date[poz + 60:poz + 60 + marime]
        poz += 60 + marime + (marime % 2)


def main():
    tinta = Path(sys.argv[1])
    for ipk in sys.argv[2:]:
        for nume, continut in membri_ar(Path(ipk).read_bytes()):
            if nume.startswith('data.tar'):
                with tarfile.open(fileobj=io.BytesIO(continut)) as arhiva:
                    arhiva.extractall(tinta, filter='data')
                print('despachetat', Path(ipk).name)


if __name__ == '__main__':
    main()
