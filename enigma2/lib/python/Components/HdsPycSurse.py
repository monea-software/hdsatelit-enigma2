# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Surse pentru bytecode extern: numai provenienta si versiunea pachetului instalat.

Nu instaleaza pachete si nu executa arhivele. Citeste numai fisiere .py din ele.
Reteaua este folosita exclusiv de lucratorul HdsPycCompat, niciodata la import.
"""
import hashlib
import gzip
import io
import os
import re
import tarfile
import zipfile
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

MAX_ARHIVA = 24 * 1024 * 1024
MAX_SURSA = 2 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024


def strofe(cale):
    try:
        with open(cale, encoding="utf-8", errors="replace") as f:
            text = f.read(16 * 1024 * 1024)
    except OSError:
        return []
    return strofeText(text)


def strofeText(text):
    rezultat, curent, ultim = [], {}, None
    for rand in (text + "\n\n").splitlines():
        if not rand.strip():
            if curent:
                rezultat.append(curent)
            curent, ultim = {}, None
        elif rand[:1].isspace() and ultim:
            curent[ultim] += "\n" + rand.strip()
        elif ":" in rand:
            cheie, valoare = rand.split(":", 1)
            ultim = cheie.lower()
            curent[ultim] = valoare.strip()
    return rezultat


def descarca(url):
    u = urlsplit(url)
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password:
        raise ValueError("source URL")
    with urlopen(Request(url, headers={"User-Agent": "hdsatelit-pyc/1"}), timeout=8) as f:
        date = f.read(MAX_ARHIVA + 1)
    if len(date) > MAX_ARHIVA:
        raise ValueError("source archive too large")
    return date


def _membri(date, nivel=0):
    """Fara extractall, legaturi, dispozitive, cai absolute sau traversari."""
    if nivel > 2:
        raise ValueError("nested source package")
    if date.startswith(b"!<arch>\n"):
        poz = 8
        while poz + 60 <= len(date):
            cap = date[poz:poz + 60]
            marime = int(cap[48:58])
            if marime < 0 or poz + 60 + marime > len(date) or cap[58:60] != b"`\n":
                raise ValueError("invalid ipk")
            nume = cap[:16].decode("ascii").strip().rstrip("/")
            if nume.startswith("data.tar"):
                yield from _membri(date[poz + 60:poz + 60 + marime], nivel + 1)
                return
            poz += 60 + marime + marime % 2
        return
    if zipfile.is_zipfile(io.BytesIO(date)):
        with zipfile.ZipFile(io.BytesIO(date)) as z:
            for m in z.infolist()[:4096]:
                if m.filename.endswith(".py") and m.file_size <= MAX_SURSA and not (m.external_attr >> 16) & 0o170000 == 0o120000:
                    yield m.filename, z.read(m)
    else:
        with tarfile.open(fileobj=io.BytesIO(date), mode="r:*") as t:
            for n, m in enumerate(t):
                if n >= 4096 or m.offset_data + m.size > MAX_TOTAL * 2:
                    raise ValueError("too many source files")
                if m.isfile() and m.name.lstrip("./").startswith("data.tar") and "/" not in m.name.lstrip("./") and m.size <= MAX_ARHIVA:
                    f = t.extractfile(m)
                    if f:
                        with f:
                            yield from _membri(f.read(MAX_ARHIVA + 1), nivel + 1)
                if m.isfile() and m.name.endswith(".py") and m.size <= MAX_SURSA:
                    f = t.extractfile(m)
                    if f:
                        with f:
                            yield m.name, f.read(MAX_SURSA + 1)


def surseArhiva(date, plugin, necesare):
    """Potrivire unica dupa calea relativa a modulului, nu dupa basename."""
    gasite, ambigue, total = {}, set(), 0
    for nume, continut in _membri(date):
        parti = nume.replace("\\", "/").split("/")
        if nume.startswith(("/", "\\")) or ".." in parti or any(":" in p for p in parti):
            continue
        total += len(continut)
        if total > MAX_TOTAL:
            raise ValueError("expanded source archive too large")
        cale = "/".join(p for p in parti if p not in ("", "."))
        for rel in necesare:
            # Pachet instalabil sau checkout cu pluginul in radacina/src.
            in_radacina = "/" in cale and cale.split("/", 1)[1] == rel and cale.split("/", 1)[0].lower() not in ("docs", "tests", "examples")
            if cale in (rel, plugin + "/" + rel, "src/" + rel) or in_radacina or cale.endswith(("/" + plugin + "/" + rel, "/src/" + rel)):
                if rel in gasite and gasite[rel] != continut:
                    ambigue.add(rel)
                gasite[rel] = continut
    return {r: c for r, c in gasite.items() if r not in ambigue}


def _lista(cale, baza):
    locale = strofe(cale)
    if locale:
        return locale
    # Listele opkg pot lipsi dupa curatarea cache-ului. Nu pornim opkg update
    # si nu luam zavorul gestionarului doar ca sa cautam sursa unui plugin.
    for nume in ("Packages.gz", "Packages"):
        try:
            date = descarca(urljoin(baza.rstrip("/") + "/", nume))
            if nume.endswith(".gz"):
                with gzip.GzipFile(fileobj=io.BytesIO(date)) as f:
                    date = f.read(MAX_TOTAL + 1)
            if len(date) > MAX_TOTAL:
                raise ValueError("source package index too large")
            return strofeText(date.decode("utf-8", "replace"))
        except Exception:
            continue
    return []


def candidati(dosar, radacina=""):
    """Pachetul proprietar din .list, versiunea instalata, apoi acelasi feed.

    -src/-source se aleg numai cu Version identic. Un checkout public este
    fixat de Source-Revision, sau de tag-ul explicit al versiunii; niciodata HEAD.
    """
    from Components import HdsPachete as P
    conf = P.citeste_configurarea(radacina or "/")
    cale = lambda p: os.path.join(radacina, p.lstrip("/")) if radacina else p
    tinta = os.path.realpath(dosar)
    proprietari = []
    try:
        liste = sorted(os.listdir(cale(conf.info_dir)))
    except OSError:
        return []
    for nume in liste:
        if not nume.endswith(".list"):
            continue
        try:
            with open(os.path.join(cale(conf.info_dir), nume), encoding="utf-8") as f:
                apartine = any(os.path.realpath(cale(r.strip())).startswith(tinta + os.sep) for r in f)
        except OSError:
            continue
        if apartine:
            proprietari.append(nume[:-5])
    instalate = {s.get("package"): s for s in strofe(cale(conf.status_file))}
    rezultat = []
    for nume in proprietari:
        instalat = instalate.get(nume, {})
        versiune = instalat.get("version")
        if not versiune:
            continue
        metadate = [instalat]
        for feed, baza in conf.surse:
            lista = _lista(os.path.join(cale(conf.lists_dir), feed), baza)
            originale = [s for s in lista if s.get("package") == nume and s.get("version") == versiune]
            if not originale:
                continue
            # Daca statusul numeste sursa, nu folosim alta provenienta.
            if instalat.get("source-feed") and instalat["source-feed"] != feed:
                continue
            metadate.extend(originale)
            for s in originale:
                arhiva = re.search(r"(?:^|\n)Source archive:\s*([A-Za-z0-9][A-Za-z0-9._+~-]*\.(?:tar\.(?:gz|xz|bz2)|tgz|zip))", s.get("description", ""))
                if arhiva:
                    rezultat.append((urljoin(baza.rstrip("/") + "/", urljoin(s.get("filename", ""), arhiva[1])), "", ""))
            for s in lista:
                if s.get("package") in (nume + "-src", nume + "-source") and s.get("version") == versiune and s.get("filename"):
                    rezultat.append((urljoin(baza.rstrip("/") + "/", s["filename"]), s.get("sha256sum", ""), "sha256"))
        for s in metadate:
            repo = s.get("source-repository", s.get("homepage", s.get("source", "")))
            repo = repo.rstrip("/").removesuffix(".git")
            m = re.fullmatch(r"https://(github\.com|gitlab\.com)/([\w.-]+(?:/[\w.-]+)+)", repo)
            if not m:
                continue
            rev = s.get("source-revision", "")
            if rev and re.fullmatch(r"[0-9a-fA-F]{40}", rev):
                refs = [rev]
            else:
                v = versiune.split(":")[-1]
                v = re.sub(r"-r\d+$", "", v)
                refs = ["refs/tags/" + v, "refs/tags/v" + v] if re.fullmatch(r"[0-9][\w.+~-]{0,90}", v) else []
            for ref in refs:
                if m[1] == "github.com":
                    if m[2].count("/") != 1:
                        continue
                    url = "https://codeload.github.com/%s/tar.gz/%s" % (m[2], ref)
                else:
                    url = "https://gitlab.com/api/v4/projects/%s/repository/archive.tar.gz?sha=%s" % (quote(m[2], safe=""), quote(ref, safe=""))
                rezultat.append((url, "", ""))
    return list(dict.fromkeys(rezultat))[:8]


def recupereaza(dosar, necesare, radacina=""):
    rezultat = {}
    for url, suma, algoritm in candidati(dosar, radacina):
        try:
            date = descarca(url)
            if suma and hashlib.new(algoritm, date).hexdigest().lower() != suma.lower():
                raise ValueError("source checksum")
            rezultat.update(surseArhiva(date, os.path.basename(dosar), set(necesare) - set(rezultat)))
        except Exception as exc:
            # URL-urile pot purta jetoane; jurnalul nu le afiseaza.
            print("[HdsPycCompat] source: %s" % type(exc).__name__)
        if set(necesare) <= set(rezultat):
            break
    return rezultat
