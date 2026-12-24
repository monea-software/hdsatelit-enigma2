# -*- coding: utf-8 -*-
# WIN1112C: operatiile asistentei (HdsAsistentaBroker) si jurnalele pe Windows. Rulare (radacina virtuala W: pornita, ex. de proba_iptv.sh):
#   py -3.12 teste/test_win1112c_asistenta.py [W:\]
# Ruleaza fiecare operatie citire din catalog intr-un context de proba si arata care dau text. NU deschide nicio sesiune de asistenta pe retea.
import os
import sys

RAD = sys.argv[1] if len(sys.argv) > 1 else "W:\\"
os.chdir(RAD)
PY = os.path.join(RAD, "usr", "lib", "enigma2", "python")
sys.path.insert(0, PY)
os.environ.setdefault("HDS_PROGRAM", os.path.dirname(RAD))
try:
    import HdsWindowsCompat  # noqa: F401
except Exception as e:  # noqa
    print("HdsWindowsCompat:", type(e).__name__, e)
from Components import HdsAsistentaBroker as B  # noqa: E402

ok = True
rez = {}
for op, args in (("info", []), ("procese", []), ("retea", []), ("jurnale", []), ("setari", []), ("dmesg", []), ("memorie", []), ("tunere", [])):
    f = B.TABEL.get(op)
    if f is None:
        print("%-10s lipseste din tabel" % op)
        continue
    try:
        r = f({"nivel": "complet"}, args)
        t = (r.text or "") if hasattr(r, "text") else str(r)
        rez[op] = len(t.strip())
        print("%-10s cod=%s text=%d octeti: %s" % (op, getattr(r, "cod_iesire", "?"), rez[op], t.strip().splitlines()[0][:90] if t.strip() else "(gol)"))
    except Exception as e:  # noqa
        print("%-10s EROARE %s: %s" % (op, type(e).__name__, str(e)[:100]))
        rez[op] = -1
print("operatii cu text:", sorted(k for k, v in rez.items() if v > 0))
print("operatii goale sau cazute:", sorted(k for k, v in rez.items() if v <= 0))
