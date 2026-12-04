# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsOrdineAcces.py (0.8.0, CAS1, cererea lui Eduard 28.11.2026 12:25, dupa asistenta AS270): ordinea sistemelor de acces
# invatata pe canal, pentru modulele din familia OSCam (OSCam, OSCam-emu, NCam: fisierul <x>.dvbapi din dosarul modulului ales).
#
# DE CE. Un canal poate avea mai multe sisteme de acces (CAID-uri) in acelasi timp (simulcrypt: bTV Comedy pe 13E are 0604,
# 06E1, 09BD, 1EC0, 1878). Modulul alege ordinea dupa <x>.dvbapi: in sursa OSCam (module-dvbapi.c, dvbapi_resort_ecmpids)
# primul rand „P:” care se potriveste unui CAID al canalului ii da acestuia cea mai mare greutate si opreste restul
# prioritatilor: celelalte CAID-uri raman la „runda fara prioritate”, iar memoria pe canal a modulului (oscam.ccache, ce a
# mers ultima oara) nu mai conteaza deloc. Un CAID care nu raspunde costa doua asteptari de clienttimeout (5 s din fabrica)
# pentru fiecare PID ECM al lui, abia apoi vine urmatorul. Asa, un rand general „P: 0604” pus de om sau venit cu un pachet
# de pe forumuri a lasat la AS270 (28.11) canalele VIVACOM fara imagine; cu un „P: 09BD” deasupra au mers pe loc.
#
# CE FACE. Dupa fiecare zap pe un canal DVB cu cel putin doua CAID-uri, cat timp setarea e pornita
# (config.misc.hds_acces_ordine, Da din fabrica), se uita FEREASTRA_S secunde la evenimentele serviciului (Components/HdsSoftCsa.serviciu:
# numai CAID-ul si furnizorul, nimic despre cititor sau cuvintele de control). Numai cand un rand P: AL OMULUI (in afara
# blocului nostru) se potriveste canalului si pune intai un CAID U care nu da nimic (cuvantul vine pe un CAID fara rand P:,
# deci din runda fara prioritate a modulului, sau nu vine deloc), in blocul nostru intra „I: U:000000:SID”
# (canalul il ocoleste numai pe U; fara el niciun rand P: nu se mai potriveste canalului, deci modulul se poarta acolo ca fara
# reguli: memoria lui pe canal si greutatea cititorilor pornesc direct pe CAID-ul bun):
#   - a venit cuvant de control pe alt CAID: randul I: se scrie, fara repornire (lucreaza de la urmatoarea pornire a modulului);
#   - n-a venit nimic: randul I: se scrie si modulul se reporneste o data, numai daca nu e nicio inregistrare, niciun flux
#     spre alt aparat si niciun PiP; dupa repornire o fereastra noua pe acelasi canal;
#   - un rand al nostru dupa care nu mai vine nimic iese, cu aceeasi repornire pazita (sa nu devina el piedica; modulul il tine
#     din memorie pana la repornire), iar ocolirea fara folos nu se
#     mai incearca pe acelasi canal NEINCERCAT_S secunde; randul al carui rand P: al omului a disparut iese si el.
# Un refuz sau timeout proaspat al contului local poate cere aceeasi ocolire si fara
# un rand P: al utilizatorului. Fara aceasta dovada, modulul isi tine singur memoria.
# Imaginea dovedita pe serviciul curent exclude o hotarare negativa cand modulul nu anunta ECM.
# Fara eveniment video, doua citiri PTS confirma progresul inainte de a trata lipsa ECM ca esec.
#
# BLOCUL NOSTRU sta in capul fisierului, intre MARCA_INCEPUT si MARCA_SFARSIT (modulul ignora comentariile, iar randul de sus
# castiga, deci al nostru e intaiul pentru canalul lui; un I: de sus scoate CAID-ul inainte ca randurile P: sa-l vada). Randurile omului nu se schimba si nu se sterg niciodata; cu setarea
# pe Nu, blocul iese din fisier la prima ocazie (la schimbarea setarii). Un rand pe canal (formatul modulului primeste un
# singur SID pe rand), cel mult RANDURI_MAXIM, cele vechi ies primele. Scrierea dintr-o bucata (fisier nou, os.replace).
# Modulul citeste <x>.dvbapi numai la pornire, deci un rand nou lucreaza de la urmatoarea pornire a modulului; pana atunci
# canalul merge pe CAID-ul la care modulul a ajuns singur.
#
# Ce nu stim din Python: furnizorul (PROVID) fiecarui PID ECM; un rand al omului cu furnizor e luat drept potrivit cand CAID-ul
# se potriveste. Starea invatata: FISIER_STARE (json), pentru pagina setarii si pentru probe.
#
# Partea de sus nu importa nimic din enigma2 (probele de pe PC: teste/test_cas1_acces_optim_080.py).

import io
import json
import os
import re
import threading
import time

DOSAR_STARE = "/etc/enigma2"
FISIER_STARE = "hds-ordine-acces.json"
FEREASTRA_S = 20.0          # cat asteptam cuvantul de control dupa zap (caderea singura a modulului: 2 x 5 s pe PID)
VERIFICARE_MS = 1000
RANDURI_MAXIM = 300
NEINCERCAT_S = 24 * 3600    # un CAID ocolit fara folos nu se mai ocoleste pe acelasi canal o zi
REPORNIRE_CANAL_S = 1800    # cel mult o repornire a modulului pe canal in 30 de minute
REPORNIRE_ORICE_S = 300     # si cel mult una la 5 minute, oricare ar fi canalul
DVBAPI_MAXIM = 512 * 1024
MARCA_INCEPUT = "# HD Satelit: ordinea invatata pe canal (inceput). Randurile de aici le scrie receptorul; ale tale raman mai jos."
MARCA_SFARSIT = "# HD Satelit: ordinea invatata pe canal (sfarsit)"
SEMNE_FAMILIE = (".server", ".user", ".dvbapi")

_RAND = re.compile(r"^\s*([A-Za-z])\s*:\s*[0-9A-Fa-f]{1,4}")


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect."""
	return text


TEXT_NIMIC = N_("Încă niciun canal: receptorul învață singur când o regulă din fișierul modulului pune întâi un sistem care nu răspunde.")
TEXT_CATE = N_("Canale cu ordinea învățată: %d (sisteme ocolite pe canalul lor: %d).")
TEXT_OPRIT = N_("Oprită: modulul folosește numai regulile tale din fișierul lui.")


def _jurnal(text):
	print("[HdsOrdineAcces] %s" % text)


# ------------------------------------------------------------------ fisierul <x>.dvbapi
def citesteRand(rand):
	"""Un rand P: / I: -> {'fel', 'caid', 'provid', 'srvid', 'forta'}; None pentru comentarii, randuri goale si alte feluri.
	Ca modulul: '#' sau '/' la inceput = comentariu, '@' = ':', SID gol sau '0' = orice canal, SID cu '=' (nume din srvid) =
	necunoscut pentru noi (-1). La P:, un al doilea cuvant „1” = forta (modulul nu mai incearca altceva)."""
	t = rand.strip()
	if not t or t[0] in "#/":
		return None
	t = t.split("#", 1)[0].split("/", 1)[0].replace("@", ":")
	m = _RAND.match(t)
	if not m:
		return None
	fel = m.group(1).lower()
	if fel not in ("p", "i"):
		return None
	cuvinte = t.split(":", 1)[1].split()
	campuri = cuvinte[0].split(":") if cuvinte else []
	try:
		caid = int(campuri[0], 16)
		provid = int(campuri[1], 16) if len(campuri) > 1 and campuri[1] else 0
	except (ValueError, IndexError):
		return None
	s = campuri[2] if len(campuri) > 2 else ""
	if s.startswith("="):
		srvid = -1
	else:
		try:
			srvid = int(s, 16) if s else 0
		except ValueError:
			srvid = -1
	forta = fel == "p" and len(cuvinte) > 1 and cuvinte[1][:1] == "1"
	return {"fel": fel, "caid": caid, "provid": provid, "srvid": srvid, "forta": forta}


def imparte(text):
	"""text -> (randurile omului, randurile blocului nostru), fiecare lista de texte, fara marcaje."""
	om, noi = [], []
	in_bloc = False
	for r in text.splitlines():
		s = r.strip()
		if s == MARCA_INCEPUT:
			in_bloc = True
			continue
		if s == MARCA_SFARSIT:
			in_bloc = False
			continue
		(noi if in_bloc else om).append(r)
	return om, noi


def reguliOm(text):
	return [x for x in (citesteRand(r) for r in imparte(text)[0]) if x]


def _sePotriveste(regula, caid, srvid):
	return regula["caid"] == caid and (regula["srvid"] == 0 or regula["srvid"] == srvid)


def primulDupaOm(reguli, caids, srvid):
	"""CAID-ul pe care regulile omului il pun intai pe canal (primul rand P: care se potriveste unui CAID al canalului, sarind
	CAID-urile ocolite de un rand I: de deasupra), plus daca e fortat: (caid, forta) sau (None, False)."""
	ocolite = set()
	for r in reguli:
		for c in caids:
			if c in ocolite or not _sePotriveste(r, c, srvid):
				continue
			if r["fel"] == "i":
				ocolite.add(c)
				continue
			return c, r["forta"]
	return None, False


def ocolite(e):
	"""CAID-urile ocolite de o intrare (I: pe canal); intrarile vechi cu un singur „caid” merg si ele."""
	if not e:
		return []
	if isinstance(e.get("ocolite"), list):
		return [int(c) for c in e["ocolite"]]
	return [int(e["caid"])] if "caid" in e else []


LAMEDB = "/etc/enigma2/lamedb"
_catalog = {"semn": None, "servicii": {}}


def serviciiPeSid(cale=LAMEDB):
	"""SID -> serviciile intregi din lista locala, formatele 4 si 5, citite pe fir.
	O lista absenta sau incompleta nu dovedeste niciodata ca SID-ul este unic."""
	try:
		st = os.stat(cale)
		semn = (cale, st.st_mtime_ns, st.st_size)
		if semn == _catalog["semn"]:
			return _catalog["servicii"]
		if st.st_size > 32 * 1024 * 1024:
			return {}
		with io.open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		return {}
	rez = {}
	if text.startswith("eDVB services /5/"):
		randuri = [r[2:].split(",", 1)[0] for r in text.splitlines() if r.startswith("s:")]
	elif "\nservices\n" in text and "\nend\n" in text.split("\nservices\n", 1)[1]:
		randuri = text.split("\nservices\n", 1)[1].split("\nend", 1)[0].splitlines()[::3]
	else:
		return {}
	for rand in randuri:
		try:
			sid, _ns, tsid, onid = [int(x, 16) for x in rand.split(":")[:4]]
		except (ValueError, TypeError):
			return {}
		rez.setdefault(sid, set()).add(cheie(sid, tsid, onid))
	_catalog.update({"semn": semn, "servicii": rez})
	return rez


def numaiServiciiUnice(invatate, catalog):
	"""OSCam/NCam nu pot scrie TSID/ONID in regula I:; nu largim o regula la alt serviciu."""
	return {k: e for k, e in invatate.items() if catalog.get(e.get("srvid")) == {k}}


def _identitate(e, k):
	try:
		sid, tsid, onid = [int(x, 16) for x in k.split(":")]
		e.update({"srvid": sid, "tsid": tsid, "onid": onid})
	except (ValueError, TypeError):
		pass


def randuriBloc(invatate):
	"""{cheie: intrare} -> randurile I: ale blocului, cele mai noi intai (un SID pe rand, cum cere modulul)."""
	rez = []
	for _k, e in sorted(invatate.items(), key=lambda kv: -kv[1].get("t", 0)):
		for c in ocolite(e):
			rez.append("I: %04X:000000:%04X" % (c & 0xFFFF, e["srvid"] & 0xFFFF))
	return rez


def faraBloc(text):
	"""Textul omului, octet cu octet (cu sfarsiturile lui de rand), fara blocul nostru."""
	rez = []
	in_bloc = False
	for r in text.splitlines(True):
		s = r.strip()
		if s == MARCA_INCEPUT:
			in_bloc = True
			continue
		if in_bloc:
			if s == MARCA_SFARSIT:
				in_bloc = False
			continue
		rez.append(r)
	return "".join(rez)


def textNou(text, invatate):
	"""Fisierul cu blocul nostru pus din nou in cap (sau scos, cand nu e nimic invatat); textul omului neatins."""
	om = faraBloc(text)
	bloc = randuriBloc(invatate)
	if not bloc:
		return om
	sf = "\r\n" if "\r\n" in om else "\n"
	return sf.join([MARCA_INCEPUT] + bloc + [MARCA_SFARSIT]) + sf + om


def _citeste(cale):
	# newline="": sfarsiturile de rand ale omului (CRLF de pe Windows) raman cum sunt
	with io.open(cale, "r", encoding="utf-8", errors="replace", newline="") as f:
		return f.read(DVBAPI_MAXIM)


def scrieFisier(cale, invatate):
	"""Pune blocul in `cale` (numai un fisier care exista: fara fisier, modulul n-are reguli ale omului). True daca s-a schimbat."""
	if not os.path.isfile(cale) or os.path.islink(cale) or os.path.getsize(cale) > DVBAPI_MAXIM:
		return False
	vechi = _citeste(cale)
	nou = textNou(vechi, invatate)
	if nou == vechi:
		return False
	tmp = cale + ".hds-nou"
	with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
		f.write(nou)
	try:
		os.chmod(tmp, os.stat(cale).st_mode & 0o7777)
	except OSError:
		pass
	os.replace(tmp, cale)
	return True


def fisierDvbapi(dosar, modul=None):
	"""<dosar>/<x>.dvbapi al modulului (familia OSCam, ca Components/HdsSrvid.prefix_familie), sau None."""
	try:
		from Components import HdsSrvid
		x = HdsSrvid.prefix_familie(dosar, modul)
	except ImportError:
		x = _prefix(dosar, modul)
	if not x:
		return None
	return os.path.join(dosar, x + ".dvbapi")


def _prefix(dosar, modul=None):
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return None
	cand = [n[:-5] for n in nume if n.endswith(".conf") and len(n) > 5 and any((n[:-5] + s) in nume for s in SEMNE_FAMILIE)]
	if modul:
		p = [x for x in cand if modul.lower().startswith(x.lower())]
		if p:
			return max(p, key=len)
	return cand[0] if len(cand) == 1 else None


# ------------------------------------------------------------------ hotararea (fara enigma2)
def cheie(srvid, tsid, onid):
	return "%04x:%04x:%04x" % (srvid & 0xFFFF, tsid & 0xFFFF, onid & 0xFFFF)


def hotarare(invatate, incercate, k, caids, srvid, reguli, raspuns, acum):
	"""Ce facem dupa fereastra unui zap. `raspuns` = CAID-ul care a dat cuvant de control (sau None). Schimba `invatate` si
	`incercate` pe loc; intoarce (schimbat, reporneste, motiv).
	Randul nostru e mereu „I: U:000000:SID” (U = CAID-ul pus intai de un rand P: al omului si care pe canal nu a dat nimic):
	fara U, niciun rand P: nu se mai potriveste canalului, deci modulul se poarta pe canal ca fara reguli, cu memoria lui pe
	canal (oscam.ccache) si greutatea cititorilor; „P: X” in locul lui ar fi lasat U in runda prioritara si ar fi sarit intre
	CAID-urile echivalente (proba pe ZGEMMA, HD+ cu sase CAID-uri)."""
	caids = [c for c in caids if c > 0]
	if len(set(caids)) < 2:
		return False, False, "un_singur_caid"
	e = invatate.get(k)
	if e is not None:
		_identitate(e, k)
	ale_noastre = [{"fel": "i", "caid": c, "provid": 0, "srvid": srvid, "forta": False} for c in ocolite(e)]
	u, _forta = primulDupaOm(ale_noastre + list(reguli), caids, srvid)
	if raspuns is not None and raspuns in caids:
		are_rand = any(r["fel"] == "p" and _sePotriveste(r, raspuns, srvid) for r in reguli)
		if u is not None and u != raspuns and not are_rand:
			# cuvantul a venit pe un CAID fara rand P: (runda fara prioritate a modulului), deci U, pus intai, nu a dat
			# nimic: U se ocoleste pe canal. Cu request_mode 1 CAID-urile cu randuri P: se cer deodata, deci un raspuns pe
			# un CAID cu rand P: mai jos nu dovedeste ca U a cazut.
			nou = dict(e or {"srvid": srvid})
			nou["ocolite"] = ocolite(e) + [u]
			nou.pop("caid", None)
			nou["t"] = acum
			_identitate(nou, k)
			invatate[k] = nou
			incercate.pop(k, None)
			_taie(invatate)
			return True, False, "invatat"
		if e is None:
			return False, False, "merge"
		# randul nostru mai e nevoie numai cat un rand P: al omului pune intai un CAID ocolit
		if not any(r["fel"] == "p" and _sePotriveste(r, c, srvid) for r in reguli for c in ocolite(e)):
			del invatate[k]
			return True, False, "scos_nefolositor"
		e["t"] = acum
		return False, False, "la_zi"
	# n-a venit nimic
	if e is not None:
		# randul nostru poate fi chiar piedica: iese din fisier si modulul (care il tine din memorie) se reporneste
		del invatate[k]
		incercate[k] = acum
		return True, True, "scos"
	if u is None or len(set(caids) - set([u])) == 0:
		return False, False, "fara_regula_om"
	if acum - incercate.get(k, -1e12) < NEINCERCAT_S:
		return False, False, "incercat_de_curand"
	invatate[k] = {"ocolite": [u], "srvid": srvid, "t": acum}
	_identitate(invatate[k], k)
	_taie(invatate)
	return True, True, "ocolit"


def _taie(invatate):
	if len(invatate) <= RANDURI_MAXIM:
		return
	for k, _e in sorted(invatate.items(), key=lambda kv: kv[1].get("t", 0))[:len(invatate) - RANDURI_MAXIM]:
		del invatate[k]


def citesteStare(dosar=DOSAR_STARE):
	try:
		with io.open(os.path.join(dosar, FISIER_STARE), "r", encoding="utf-8") as f:
			d = json.load(f)
		inv = d.get("invatate") or {}
		inc = d.get("incercate") or {}
		if isinstance(inv, dict) and isinstance(inc, dict):
			return inv, inc
	except (IOError, OSError, ValueError, AttributeError):
		pass
	return {}, {}


def scrieStare(invatate, incercate, dosar=DOSAR_STARE):
	cale = os.path.join(dosar, FISIER_STARE)
	tmp = cale + ".hds-nou"
	with io.open(tmp, "w", encoding="utf-8") as f:
		f.write(json.dumps({"invatate": invatate, "incercate": incercate}, sort_keys=True))
	os.replace(tmp, cale)


def liniiStare(traducere=None, dosar=DOSAR_STARE, pornita=None):
	"""Randurile pentru ecranul setarii si pagina ei web (hdsStare)."""
	t = traducere or (lambda x: x)
	if pornita is None:
		try:
			from Components.config import config
			pornita = config.misc.hds_acces_ordine.value
		except Exception:
			pornita = True
	if not pornita:
		return [t(TEXT_OPRIT)]
	inv, _inc = citesteStare(dosar)
	if not inv:
		return [t(TEXT_NIMIC)]
	return [t(TEXT_CATE) % (len(inv), sum(len(ocolite(e)) for e in inv.values()))]


# ------------------------------------------------------------------ pe receptor
def dosareAlese():
	"""[(<x>.dvbapi, sufixul modulului, felul)] ale modulelor alese care ruleaza, cu fisierul existent. Pe un fir."""
	from Components import HdsModuleAcces as H
	sistem = H.SistemCuMemorie(H.SistemAcces())
	stari = H.feluri_de_aratat(sistem)
	alese = {}
	for st in stari:
		e = st.ales_emulator()
		if e is not None and e.pids:
			alese[(st.fel, e.sufix)] = True
	rez = []
	for d in H.dosare_configurare(sistem, stari):
		if (d.get("fel"), d.get("sufix")) in alese and d.get("exista") and d.get("dosar"):
			f = fisierDvbapi(sistem.cale(d["dosar"].rstrip("/") or "/"), d["sufix"])
			if f and os.path.isfile(f) and f not in [x for x, _s, _f in rez]:
				rez.append((f, d["sufix"], d["fel"]))
	return rez


class _S(object):
	nav = None
	sesiune = None
	ceas = None
	zap = None              # {'ref', 'k', 'srvid', 'caids', 't', 'gata'}
	lacat = threading.Lock()
	ultimaRepornire = -1e12
	reporniri = {}
	deRepornit = None       # (fel, sufix, cheie serviciu) cerut de fir, facut pe firul enigma2
	inLucru = 0             # cate fire hotarasc acum (ceasul nu se opreste pana nu termina toate; PRF0312A T2-1: numar)
	deInvatat = None        # raspunsul este cunoscut; scrierea asteapta prima imagine
	ceasLucru = None


def _pornita():
	try:
		from Components.config import config
		return bool(config.misc.hds_acces_ordine.value)
	except Exception:
		return False


def _info():
	from enigma import iServiceInformation
	s = _S.nav.getCurrentService() if _S.nav else None
	info = s and s.info()
	if not info:
		return None
	ref = _S.nav.getCurrentlyPlayingServiceReference()
	if ref is None or ref.getPath() or ref.type != 1:
		return None
	caids = info.getInfoObject(iServiceInformation.sCAIDs) or []
	try:
		caids = [int(c) & 0xFFFF for c in caids]
	except (TypeError, ValueError):
		return None
	sid = info.getInfo(iServiceInformation.sSID)
	tsid = info.getInfo(iServiceInformation.sTSID)
	onid = info.getInfo(iServiceInformation.sONID)
	if sid is None or sid < 0:
		return None
	return ref.toString(), sid, tsid if tsid > 0 else 0, onid if onid > 0 else 0, caids


def _eveniment(ev):
	try:
		from enigma import iPlayableService as I
		if ev == I.evStart:
			_S.deInvatat = None
			if _S.ceasLucru is not None:
				_S.ceasLucru.stop()
			_S.zap = {"t": time.time(), "mono": time.monotonic(), "gata": False, "caids": None}
		elif ev == I.evUpdatedInfo and _S.zap is not None and not _S.zap["gata"] and _S.zap["caids"] is None:
			if not _pornita():
				return
			x = _info()
			if x is None:
				return
			ref, sid, tsid, onid, caids = x
			if len(set(caids)) < 2:
				return
			_S.zap.update({"ref": ref, "srvid": sid, "k": cheie(sid, tsid, onid), "caids": caids})
			if _S.ceas is not None:
				_S.ceas.start(VERIFICARE_MS, False)
		elif (_S.zap is not None and (not _S.zap["gata"] or _S.deInvatat is not None) and ev in tuple(
			getattr(I, name, None) for name in ("evVideoSizeChanged", "evVideoProgressiveChanged",
				"evVideoFramerateChanged", "evVideoGammaChanged"))):
			ref = _S.nav.getCurrentlyPlayingServiceReference() if _S.nav else None
			if ref is not None and ref.type == 1 and not ref.getPath():
				_S.zap["imagine_ref"] = ref.toString()
		elif ev in (I.evEnd, I.evStopped):
			_S.deInvatat = None
			if _S.ceasLucru is not None:
				_S.ceasLucru.stop()
			if _S.zap is not None:
				_S.zap["gata"] = True
	except Exception as e:
		_jurnal("evenimentul %s: %r" % (ev, e))


def _accesSchimbat():
	if _S.zap is not None and not _S.zap.get("gata") and getattr(_S, "ceasEveniment", None) is not None:
		_S.ceasEveniment.start(0, True)


def _imagineDovedita(z):
	"""True cu imagine, None cat confirmam PTS, False fara progres video."""
	if z.get("imagine_ref") == z.get("ref"):
		return True
	try:
		from enigma import iServiceInformation
		s = _S.nav.getCurrentService() if _S.nav else None
		info = s and s.info()
		pts = info.getInfo(iServiceInformation.sUser + 40) if info else -1
	except (AttributeError, TypeError, RuntimeError):
		return False
	if pts < 0:
		return False
	acum = time.monotonic()
	vechi = z.get("proba_pts")
	if vechi is None:
		z["proba_pts"] = (pts, acum)
		return None
	if pts != vechi[0]:
		return True
	return False if acum - vechi[1] >= 1.0 else None


def _laCeas():
	"""O data pe secunda, numai in fereastra unui zap pe un canal cu mai multe CAID-uri."""
	z = _S.zap
	if not _pornita():
		_S.deRepornit = None
		if z is not None: z["gata"] = True
		if _S.ceas is not None: _S.ceas.stop()
		return
	if _S.deRepornit is not None:
		cerere, _S.deRepornit = _S.deRepornit, None
		if z is not None and z.get("k") == cerere[2] and _reporneste(*cerere[:2]) and z.get("caids") is not None:
			# fereastra din nou pe acelasi canal: dupa repornire se vede daca ocolirea a adus imaginea
			_S.zap = z = dict(z, t=time.time() + 2.0, mono=time.monotonic() + 2.0, gata=False)
	if z is None or z["gata"] or z.get("caids") is None:
		if not _S.inLucru and _S.deRepornit is None and _S.ceas is not None:
			_S.ceas.stop()
		return
	try:
		from Components import HdsSoftCsa
		d = HdsSoftCsa.serviciu(z["ref"])
	except Exception:
		d = {}
	raspuns = None
	elapsed = time.monotonic() - z.get("mono", time.monotonic())
	try:
		identity = cheie(d["sid"], d["tsid"], d["onid"]) == z["k"]
	except (KeyError, TypeError):
		identity = False
	if (identity and d.get("conexiune") and d.get("caid") in z["caids"]
			and 0 <= d.get("ecm_varsta_ms", -1) <= elapsed * 1000 + 50):
		raspuns = d["caid"]
	if raspuns is None:
		try:
			from Components import HdsDiagnosticAcces as D
			negativ = D.stare(z['ref'])
		except ImportError:
			negativ = {}
		if (negativ.get('rezultat') in ('timeout', 'notfound') and negativ.get('caid') in z['caids']
				and negativ.get('t', 0) >= z['t']):
			z['esec_caid'] = negativ['caid']
		# Pastram fereastra existenta: un CAID cerut in paralel poate inca raspunde.
		if elapsed < FEREASTRA_S:
			return
	if not identity or not d.get("conexiune"):
		z["gata"] = True
		return
	if raspuns is None:
		try:
			ref = _S.nav.getCurrentlyPlayingServiceReference()
			if ref is None or ref.toString() != z["ref"]:
				z["gata"] = True
				return
		except AttributeError:
			pass
		imagine = _imagineDovedita(z)
		if imagine is None:
			return
		if imagine:
			z["gata"] = True
			return
	z["gata"] = True
	_pePeFir(dict(z), raspuns)


def _pePeFir(z, raspuns):
	# O regula invatata dintr-un raspuns bun se aplica la urmatoarea pornire a
	# modulului. Descoperirea fisierelor si scrierea ei nu tin de prima imagine.
	# Lipsa raspunsului ramane pe calea de recuperare de la termenul existent.
	if raspuns is not None and _S.ceasLucru is not None:
		_S.deInvatat = (z, raspuns)
		_S.ceasLucru.start(250, True)
		return
	_pornesteLucru(z, raspuns)


def _invataDupaImagine():
	cerere = _S.deInvatat
	if cerere is None:
		return
	z, raspuns = cerere
	curent = _S.zap
	if not _pornita() or curent is None or curent.get("mono") != z.get("mono") or curent.get("ref") != z.get("ref"):
		_S.deInvatat = None
		return
	acum = time.monotonic()
	# Evenimentul video este deja livrat de serviciu. Nu adaugam citiri PTS
	# repetate in prima secunda a zapului pentru o scriere care poate astepta.
	if curent.get("imagine_ref") == curent.get("ref"):
		if "imagine_confirmata" not in curent:
			curent["imagine_confirmata"] = acum
		if acum - curent["imagine_confirmata"] >= 1.0:
			_S.deInvatat = None
			_pornesteLucru(z, raspuns)
			return
	if acum - z.get("mono", acum) >= FEREASTRA_S:
		_S.deInvatat = None
		_pornesteLucru(z, raspuns)
		return
	_S.ceasLucru.start(250, True)


def _pornesteLucru(z, raspuns):
	def lucru():
		# PRF0312A (03.12.2026): pe .129 firul hds-ordine-acces lua 10-27 % din procesor (si lacatul Python) chiar dupa primul
		# zap, cat se facea primul ecran si inainte de API. Invatarea dintr-un raspuns bun (numai scrieri) asteapta poarta
		# pornirii; calea de recuperare (niciun raspuns, canal negru) merge pe loc, ca inainte.
		if raspuns is not None:
			try:
				from Components import HdsDateFundal
				HdsDateFundal.asteaptaPornirea()
			except Exception:
				pass
		with _S.lacat:
			try:
				_lucreaza(z, raspuns)
			except Exception as e:
				_jurnal("hotararea: %r" % (e,))
			finally:
				_S.inLucru = max(0, _S.inLucru - 1)
	_S.inLucru += 1
	try:
		t = threading.Thread(target=lucru, name="hds-ordine-acces")
		t.daemon = True
		t.start()
	except Exception as e:
		_S.inLucru = max(0, _S.inLucru - 1)
		_jurnal("firul: %r" % (e,))


LEGATURI_MODULE = ("/etc/init.d/softcam", "/etc/init.d/cardserver")
FISIERE_TINUTE_S = 600.0
_fisiere = {"semn": None, "t": -1e12, "val": []}


def _semnModule():
	rez = []
	for c in LEGATURI_MODULE:
		try:
			rez.append(os.readlink(c))
		except OSError:
			rez.append("")
	return tuple(rez)


def fisiereTinute(acum=None, citeste=None):
	"""dosareAlese() tinut minte cat nu se schimba alegerea modulului (legaturile din /etc/init.d) si cel mult
	FISIERE_TINUTE_S: citirea modulelor face sute de apeluri in /proc, deci nu se face la fiecare zap."""
	acum = time.time() if acum is None else acum
	semn = _semnModule()
	if (_fisiere["semn"] == semn and 0 <= acum - _fisiere["t"] < FISIERE_TINUTE_S
			and all(os.path.isfile(f) for f, _s, _fel in _fisiere["val"])):
		return _fisiere["val"]
	val = (citeste or dosareAlese)()
	_fisiere.update({"semn": semn, "t": acum, "val": val})
	return val


TACUTE = ("merge", "fara_regula_om", "un_singur_caid")


def _lucreaza(z, raspuns):
	fisiere = fisiereTinute()
	if not fisiere:
		return
	cale, sufix, fel = fisiere[0]
	reguli = reguliOm(_citeste(cale))
	# Un refuz proaspat al canalului este suficient si fara o prioritate importata.
	# Se ocoleste doar acel CAID, prin acelasi bloc reversibil si aceleasi protectii.
	if z.get('esec_caid') in z['caids'] and primulDupaOm(reguli, z['caids'], z['srvid'])[0] is None:
		reguli = reguli + [{'fel': 'p', 'caid': z['esec_caid'], 'provid': 0,
			'srvid': z['srvid'], 'forta': False}]
	invatate, incercate = citesteStare()
	catalog = serviciiPeSid()
	sigure = numaiServiciiUnice(invatate, catalog)
	if catalog.get(z["srvid"]) != {z["k"]}:
		for f, _s, _fel in fisiere:
			scrieFisier(f, sigure)
		return
	if z["k"] not in invatate and not any(r["fel"] == "p" and _sePotriveste(r, c, z["srvid"]) for r in reguli for c in z["caids"]):
		return
	acum = time.time()
	schimbat, reporneste, motiv = hotarare(invatate, incercate, z["k"], z["caids"], z["srvid"], reguli, raspuns, acum)
	if motiv not in TACUTE:
		_jurnal("canal %s, %d sisteme, raspuns %s: %s" % (z["k"], len(z["caids"]),
			"%04X" % raspuns if raspuns is not None else "niciunul", motiv))
	if not schimbat:
		if motiv == "la_zi":
			scrieStare(invatate, incercate)
		return
	if not _pornita():
		return
	scrieStare(invatate, incercate)
	for f, _s, _fel in fisiere:
		try:
			if scrieFisier(f, numaiServiciiUnice(invatate, catalog)):
				_jurnal("%s: %d randuri invatate" % (f, len(invatate)))
		except (IOError, OSError) as e:
			_jurnal("%s: %r" % (f, e))
	if reporneste and _poateReporni(z["k"], acum):
		_S.ultimaRepornire = acum
		_S.reporniri[z["k"]] = acum
		_S.deRepornit = (fel, sufix, z["k"])


def _poateReporni(k, acum):
	if acum - _S.ultimaRepornire < REPORNIRE_ORICE_S or acum - _S.reporniri.get(k, -1e12) < REPORNIRE_CANAL_S:
		return False
	try:
		if _S.nav is not None and _S.nav.getRecordings():
			return False
	except Exception:
		return False
	if _S.sesiune is not None and getattr(_S.sesiune, "pipshown", False):
		return False
	return not _fluxuri()


def _fluxuri():
	"""Clientii serverului de fluxuri (8001): ei nu apar in getRecordings() (lib/nav/core.cpp numara numai inregistrarile
	pornite prin navigatie), iar repornirea modulului le-ar taia imaginea. La o citire cazuta: da (nu repornim)."""
	try:
		import enigma
		srv = getattr(enigma, "eStreamServer", None)
		if srv is None:
			return False
		return bool(srv.getInstance().getConnectedClients())
	except Exception:
		return True


def _reporneste(fel, sufix):
	"""Pe firul enigma2: modulul ales, repornit prin aceeasi cale ca ecranul modulelor (HdsModuleAcces.Operatie)."""
	try:
		from Components import HdsModuleAcces as H
		if H.in_curs():
			return False
		if (_S.nav is not None and _S.nav.getRecordings()) or _fluxuri():
			return False
		op = H.Operatie("reporneste", fel=fel, sufix=sufix,
			la_final=lambda r: _jurnal("repornit %s: %s" % (sufix, (r or {}).get("motiv"))))
		op.porneste()
		_jurnal("repornesc %s (randul invatat lucreaza de la pornirea modulului)" % sufix)
		return True
	except Exception as e:
		_jurnal("repornirea: %r" % (e,))
		return False


def setareSchimbata(_el=None):
	"""Setarea pusa pe Nu: blocul nostru iese din fisiere (randurile omului raman); pe Da, blocul revine din starea tinuta."""
	_S.deInvatat = None
	if _S.ceasLucru is not None:
		_S.ceasLucru.stop()
	_fisiere["t"] = -1e12
	def lucru():
		with _S.lacat:
			try:
				inv = citesteStare()[0] if _pornita() else {}
				for f, _s, _fel in fisiereTinute():
					scrieFisier(f, numaiServiciiUnice(inv, serviciiPeSid()))
			except Exception as e:
				_jurnal("setarea: %r" % (e,))
	try:
		t = threading.Thread(target=lucru, name="hds-ordine-acces-setare")
		t.daemon = True
		t.start()
	except Exception as e:
		_jurnal("firul setarii: %r" % (e,))


def porneste(session):
	"""Din pornirea interfetei (Components/HdsModuleLipsa.porneste): legatura la evenimentele serviciului."""
	_S.sesiune = session
	_S.nav = getattr(session, "nav", None)
	if _S.nav is None:
		return
	try:
		import sys
		from Components import HdsDiagnosticAcces
		HdsDiagnosticAcces.porneste(session, sys.modules[__name__])
	except Exception as e:
		_jurnal('diagnosticul accesului: %s' % type(e).__name__)
	try:
		from enigma import eTimer
		_S.ceas = eTimer()
		_S.ceas.callback.append(_laCeas)
		_S.ceasLucru = eTimer()
		_S.ceasLucru.callback.append(_invataDupaImagine)
	except Exception as e:
		_jurnal("ceasul: %r" % (e,))
		return
	_S.nav.event.append(_eveniment)
	try:
		from enigma import eHdsAccesEvents
		_S.evenimente = eHdsAccesEvents.getInstance()
		_S.ceasEveniment = eTimer()
		_S.ceasEveniment.callback.append(_laCeas)
		_S.evenimente.changed.get().append(_accesSchimbat)
	except (ImportError, AttributeError):
		pass
	setareSchimbata()
