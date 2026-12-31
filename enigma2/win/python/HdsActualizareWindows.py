# -*- coding: utf-8 -*-
# HD Satelit Windows: actualizarea singura a programului si „Versiunile programului” (WIN1112B, 11.12.2026; scris de noi).
#
# Plan: WIN1112A/ACTUALIZARE-SERVER.md. Hotararea coordonatorului (16:12): in loc de Multiboot, „Versiunile programului” cu
# intoarcerea la versiunea de dinainte; actualizarea pastreaza versiunea veche pana merge cea noua.
#
# Asezarea pe disc (langa HDSatelit.exe):
#   versiuni/<versiune>/{bin, python, lib, usr}   fiecare versiune intreaga (codul programului)
#   versiuni/curent.txt      versiunea care porneste
#   versiuni/precedent.txt   versiunea de dinainte (la care se poate reveni)
#   versiuni/incercare.txt   versiunea noua aflata la prima pornire: daca programul cade cat e aici, lansatorul revine singur la precedent
#   radacina/                datele omului (setari, liste, pluginuri, inregistrari): NU se schimba la actualizare
# Lansatorul (win/launcher/hdsatelit.c) alege versiunea din curent.txt si leaga radacina/usr de versiunea aleasa.
#
# Serverul (nepublicat): <URL>/versiune.json  {"versiune": "0.8.2", "pachet": "HDSatelit-0.8.2-Windows-x64-versiune.zip", "sha256": "...", "note": {"ro": "..", "en": ".."}}
# URL implicit https://stb.hdsatelit.com/windows ; HDS_ACTUALIZARE_URL il schimba (proba locala pe 127.0.0.1).
import hashlib
import json
import os
import shutil
import urllib.request
import zipfile

URL_IMPLICIT = "https://stb.hdsatelit.com/windows"


def _radacina_program():
    # dosarul cu HDSatelit.exe (lansatorul pune HDS_PROGRAM); in teste HDS_PROGRAM poate arata spre un dosar de proba
    return os.environ.get("HDS_PROGRAM") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _dosar_versiuni():
    d = os.path.join(_radacina_program(), "versiuni")
    os.makedirs(d, exist_ok=True)
    return d


def _citeste(nume):
    try:
        with open(os.path.join(_dosar_versiuni(), nume), "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _scrie(nume, text):
    cale = os.path.join(_dosar_versiuni(), nume)
    if text:
        tmp = cale + ".nou"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, cale)
    elif os.path.exists(cale):
        os.remove(cale)


def versiune_curenta():
    return _citeste("curent.txt") or os.environ.get("HDS_VERSIUNE", "")


def versiuni_instalate():
    d = _dosar_versiuni()
    return sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n, "bin", "enigma2.exe")))


def _cheie(v):
    return tuple(int(p) if p.isdigit() else 0 for p in v.replace("-", ".").split("."))


def _deschide(adresa, timeout):
    # The program asks under its own name: the site refuses the default name of Python (403).
    nume = "HDSatelit-Windows/%s" % (versiune_curenta() or "0")
    return urllib.request.urlopen(urllib.request.Request(adresa, headers={"User-Agent": nume}), timeout=timeout)


def lansatorul_nou():
    """The update from the menu replaces only versiuni/<version>; HDSatelit.exe, next to it, stayed the one of the first installation for ever. Since 0.8.2.2 every version
    carries its launcher (versiuni/<version>/lansator/HDSatelit.exe) and puts it in place here, at the start of the program: a file that runs cannot be written, but it can be
    renamed. The new one is used from the next start. Nothing happens in a folder that cannot be written (installed for all users). True = replaced."""
    prog = _radacina_program()
    vechi, nou = os.path.join(prog, "HDSatelit.exe"), os.path.join(prog, "versiuni", versiune_curenta() or "-", "lansator", "HDSatelit.exe")
    try:
        if not os.path.isfile(nou) or not os.path.isfile(vechi):
            return False
        with open(nou, "rb") as a, open(vechi, "rb") as b:
            date, la_fel = a.read(), False
            la_fel = date == b.read()
        if la_fel:
            if os.path.exists(vechi + ".vechi"):
                os.remove(vechi + ".vechi")     # the one put aside at the start before; it no longer runs
            return False
        dat_la_o_parte, tmp = vechi + ".vechi", vechi + ".nou"
        with open(tmp, "wb") as f:
            f.write(date)
        if os.path.exists(dat_la_o_parte):
            os.remove(dat_la_o_parte)
        os.rename(vechi, dat_la_o_parte)
        try:
            os.rename(tmp, vechi)
        except OSError:
            os.rename(dat_la_o_parte, vechi)
            raise
        return True
    except OSError:
        return False


def verifica(url=None, timeout=15):
    """The new version (dict) when the server has a newer one, None when it has not. Raises when the server does not answer, or answers
    something else: the screen says so, instead of "You have the newest version"."""
    url = (url or os.environ.get("HDS_ACTUALIZARE_URL") or URL_IMPLICIT).rstrip("/")
    with _deschide(url + "/versiune.json", timeout) as r:
        info = json.loads(r.read().decode("utf-8"))
    if not isinstance(info, dict) or not info.get("versiune"):
        raise ValueError("versiune.json")
    if _cheie(info["versiune"]) <= _cheie(versiune_curenta() or "0"):
        return None
    info["_url"] = url
    return info


def descarca(info, progres=None):
    """Descarca pachetul versiunii noi in versiuni/.descarcat si verifica suma sha256. Intoarce calea sau ridica ValueError."""
    tmp = os.path.join(_dosar_versiuni(), ".descarcat")
    os.makedirs(tmp, exist_ok=True)
    cale = os.path.join(tmp, os.path.basename(info["pachet"]))
    h = hashlib.sha256()
    with _deschide(info["_url"] + "/" + info["pachet"], 30) as r, open(cale, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        facut = 0
        while True:
            bloc = r.read(1 << 20)
            if not bloc:
                break
            f.write(bloc)
            h.update(bloc)
            facut += len(bloc)
            if progres:
                progres(facut, total)
    if info.get("sha256") and h.hexdigest().lower() != info["sha256"].lower():
        os.remove(cale)
        raise ValueError("suma pachetului nu se potriveste")
    return cale


def instaleaza(info, cale_pachet):
    """Pune versiunea noua in versiuni/<versiune>, o face curenta pe incercare si o pastreaza pe cea veche ca precedent.
    Lansatorul revine singur la precedent daca programul nou cade la prima pornire."""
    ver = info["versiune"]
    dest = os.path.join(_dosar_versiuni(), ver)
    nou = dest + ".nou"
    if os.path.isdir(nou):
        shutil.rmtree(nou)
    with zipfile.ZipFile(cale_pachet) as z:
        z.extractall(nou)
    if not os.path.isfile(os.path.join(nou, "bin", "enigma2.exe")):
        shutil.rmtree(nou, ignore_errors=True)
        raise ValueError("pachetul nu contine programul")
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.replace(nou, dest)
    veche = versiune_curenta()
    if veche and veche != ver:
        _scrie("precedent.txt", veche)
    _scrie("curent.txt", ver)
    _scrie("incercare.txt", ver)
    try:
        os.remove(cale_pachet)
    except OSError:
        pass
    return ver


def revino():
    """Intoarcerea la versiunea de dinainte (se aplica la urmatoarea pornire). Intoarce versiunea sau None."""
    prec = _citeste("precedent.txt")
    cur = versiune_curenta()
    if not prec or prec not in versiuni_instalate():
        return None
    _scrie("precedent.txt", cur)
    _scrie("curent.txt", prec)
    _scrie("incercare.txt", "")
    return prec


def alege(ver):
    """Alege o versiune instalata (la urmatoarea pornire); pe cea de acum o tine ca precedent."""
    if ver not in versiuni_instalate():
        return False
    cur = versiune_curenta()
    if cur and cur != ver:
        _scrie("precedent.txt", cur)
    _scrie("curent.txt", ver)
    _scrie("incercare.txt", "")
    return True
