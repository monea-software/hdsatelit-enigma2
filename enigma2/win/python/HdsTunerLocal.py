# -*- coding: utf-8 -*-
# HD Satelit Windows (WIN1112C): serverul HDS-TR LOCAL pentru tunerele DVB ale calculatorului (BDA). Pornit de lansator (pythonw, ascuns) cand hdsbda.dll
# gaseste cel putin o placa; vorbeste pe 127.0.0.1 acelasi protocol ca pluginul de receptor, deci enigma2 (stratul dvbfals din program) vede placa ca pe un
# tuner de receptor. Imperecherea cu PIN nu are rost pe acelasi calculator: cheia se face aici, o singura data, in radacina programului.
# Variabile puse de lansator: HDS_RADACINA, HDS_TUNER_DIR (dosarul „tuner” al versiunii: pc/bda, pc/proba, receptor/...), HDS_TUNER_PORT, HDS_DLL_DIR.
import os
import sys

# pythonw porneste fara sitecustomize: modulele .pyd (binascii, ssl, ...) isi gasesc DLL-urile numai din dosarele adaugate aici
_d = os.environ.get("HDS_DLL_DIR")
if _d and hasattr(os, "add_dll_directory") and os.path.isdir(_d):
    os.add_dll_directory(_d)

import json  # noqa: E402
import secrets  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402


def pregateste(radacina):
    d = os.path.join(radacina, "etc", "enigma2")
    os.makedirs(d, exist_ok=True)
    cheie_f, clienti_f = os.path.join(d, "hdstunerlocal-cheie.json"), os.path.join(d, "hdstunerlocal-clienti.json")
    if not (os.path.exists(cheie_f) and os.path.exists(clienti_f)):
        cid, ch = secrets.token_hex(16), secrets.token_hex(32)
        with open(cheie_f, "w") as f:
            json.dump({"client_id": cid, "cheie": ch, "nume_client": "HD Satelit Windows", "server_id": ""}, f)
        with open(clienti_f, "w") as f:
            json.dump({cid: {"nume": "HD Satelit Windows", "cheie": ch, "adaugat": int(time.time()), "ultimul_ip": "127.0.0.1"}}, f)
    return cheie_f, clienti_f


def main():
    radacina = os.environ.get("HDS_RADACINA") or os.path.join(os.environ.get("HDS_PROGRAM", "."), "radacina")
    tdir = os.environ.get("HDS_TUNER_DIR") or os.path.join(os.environ.get("HDS_PROGRAM", "."), "tuner")
    port = int(os.environ.get("HDS_TUNER_PORT", "39816"))
    _cheie, clienti = pregateste(radacina)
    if sys.stdout is None or sys.stderr is None:      # pythonw: fara consola; jurnalul serverului merge intr-un fisier
        os.makedirs(os.path.join(radacina, "tmp"), exist_ok=True)
        _o = open(os.path.join(radacina, "tmp", "hdstunerlocal.out"), "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stdout or _o
        sys.stderr = sys.stderr or _o
    for c in (os.path.join(tdir, "pc", "bda"), os.path.join(tdir, "pc", "proba")):
        if c not in sys.path:
            sys.path.insert(0, c)
    os.environ.setdefault("HDS_BDA_DLL", os.path.join(os.environ.get("HDS_DLL_DIR", ""), "hdsbda.dll"))
    pg = os.path.join(radacina, "tmp", "hdstunerlocal.ok")
    try:
        os.remove(pg)
    except OSError:
        pass

    def gata():
        time.sleep(1.5)
        os.makedirs(os.path.dirname(pg), exist_ok=True)
        with open(pg, "w") as f:
            f.write(str(port))
    threading.Thread(target=gata, daemon=True).start()
    import server_local as SL
    sys.argv = ["server_local", "--bda", "--port", str(port), "--clienti", clienti]
    SL.main()


if __name__ == "__main__":
    # pythonw nu are consola: orice cadere se scrie in radacina/tmp/hdstunerlocal.log (lansatorul nu mai asteapta si programul porneste fara tunere locale)
    try:
        main()
    except BaseException:  # noqa
        import traceback
        try:
            _r = os.environ.get("HDS_RADACINA") or "."
            os.makedirs(os.path.join(_r, "tmp"), exist_ok=True)
            with open(os.path.join(_r, "tmp", "hdstunerlocal.log"), "a", encoding="utf-8") as _f:
                _f.write(traceback.format_exc() + "\n")
        except Exception:
            pass
        raise
