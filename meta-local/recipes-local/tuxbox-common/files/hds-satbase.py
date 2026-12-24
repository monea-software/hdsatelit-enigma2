# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Verifica sursa SatBase inghetata si reface sigiliul dupa corecturile RF proprii."""
import hashlib
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

SIGN = "Suma listei (SHA-256 a textului de după acest comentariu): "


def read(path):
    raw = Path(path).read_text(encoding="utf-8")
    if len(raw) > 2 * 1024 * 1024 or "-->\n" not in raw:
        raise ValueError("lista incompleta")
    header, body = raw.split("-->\n", 1)
    if "Lista de sateliți: SatBase (satbase.hdsatelit.com)" not in header:
        raise ValueError("sursa listei nu este SatBase")
    root = ET.fromstring(raw)
    if len(root.findall("sat")) < 150 or len(root.findall(".//transponder")) < 2500:
        raise ValueError("lista SatBase este prea mica")
    return header, body


def validate(path, version, checksum):
    header, body = read(path)
    marker = re.search(r"versiunea (\d{4})\.(\d{2})\.(\d{2})\.(\d{4})", header)
    if marker is None or "".join(marker.groups()) != version:
        raise ValueError("versiunea listei nu corespunde retetei")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if digest != checksum or SIGN + digest not in header:
        raise ValueError("sigiliul sursei SatBase nu corespunde")


def seal(path):
    header, body = read(path)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    header, count = re.subn(re.escape(SIGN) + r"[a-f0-9]{64}", SIGN + digest, header)
    if count != 1:
        raise ValueError("sigiliu lipsa sau duplicat")
    Path(path).write_text(header + "-->\n" + body, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    try:
        if sys.argv[1] == "validate":
            validate(*sys.argv[2:])
        elif sys.argv[1] == "seal":
            seal(sys.argv[2])
        else:
            raise ValueError("operatie necunoscuta")
    except (OSError, ValueError, ET.ParseError) as error:
        raise SystemExit("SatBase: " + str(error))
