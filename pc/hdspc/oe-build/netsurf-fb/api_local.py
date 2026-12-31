# -*- coding: utf-8 -*-
# api_local.py: ruleaza PE receptor (python3), cheama interfata web locala (127.0.0.1) cu jetonul citit din
# /etc/enigma2/settings, fara sa-l tipareasca; pentru probele navigatorului mic (NSF0512A, 05.12.2026), pe receptoarele
# fara curl. Folosire: python3 api_local.py GET /api/tv-apps | POST /api/tv-apps-open id=navigator-mic |
#                     taste 108 108 352 ... (cu pauza intre ele: --pauza 0.4)
import sys
import time
import urllib.parse
import urllib.request


def jeton():
	with open("/etc/enigma2/settings", encoding="utf-8", errors="replace") as f:
		for r in f:
			if r.startswith("config.plugins.hdswebcontrol.token="):
				return r.split("=", 1)[1].strip()
	return ""


def cere(metoda, cale, date=None):
	sep = "&" if "?" in cale else "?"
	url = "http://127.0.0.1" + cale + sep + "token=" + urllib.parse.quote(jeton())
	corp = urllib.parse.urlencode(date).encode() if date is not None else None
	r = urllib.request.Request(url, data=corp, method=metoda)
	with urllib.request.urlopen(r, timeout=15) as raspuns:
		return raspuns.read().decode("utf-8", "replace")


def main(a):
	if a[0] == "taste":
		pauza = 0.4
		if "--pauza" in a:
			i = a.index("--pauza")
			pauza = float(a[i + 1])
			a = a[:i] + a[i + 2:]
		for k in a[1:]:
			lung = k.startswith("L")
			cod = k[1:] if lung else k
			print(k, cere("GET", "/api/remotecontrol?command=%s%s" % (cod, "&type=long" if lung else ""))[:60].replace("\n", " "))
			time.sleep(pauza)
		return
	metoda, cale = a[0], a[1]
	date = dict(x.split("=", 1) for x in a[2:]) if len(a) > 2 else None
	print(cere(metoda, cale, date)[:4000])


main(sys.argv[1:])
