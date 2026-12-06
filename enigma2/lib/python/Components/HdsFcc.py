# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFcc.py (FCS0412A, 04.12.2026; cererea din asistenta AS444, Vu+ Solo4K): schimbarea rapida a canalului (FCC, Fast
# Channel Change), pornita si oprita din setarea config.usage.hds_fcc, randul „Schimbare rapidă a canalului (FCC)” din
# Setări listă de canale (data/setup.xml, cheia hds_lista_canale; MENU in lista de canale > Setări) si din web
# (/settings?id=hds_lista_canale). Setarea e pusa in Components/HdsListaSetari.py, cu celelalte ale ecranului.
#
# Partea nativa (lib/service/servicefcc.cpp, FCC0312A) acorda un canal in fundal pe un dispozitiv /dev/fccN al driverului
# si il preia la zap fara reacordare (lib/nav/core.cpp, takePrepared). Aici e numai comutatorul si alegerea canalelor de
# pregatit, scrise de noi (ideea comutatorului vine din pluginurile FCC ale altor imagini, codul nu):
# - FCC exista numai daca managerul nativ gaseste noduri /dev/fccN (isAvailable); SystemInfo["FastChannelChange"] vine din
#   aceeasi detectie, deci randul din meniu si din web apare numai pe aceste receptoare. Fara liste de modele;
# - Nu (din fabrica): nimic atins. Nicio scriere in /proc, nicio cerere catre manager, niciun ascultator la zap;
# - Da: /proc/stb/frontend/fbc/fcc = enable (numai cand nodul exista si, daca driverul da fcc_choices, numai o valoare de
#   acolo; fara linie noua), apoi setFCCEnable(1) si SystemInfo["FCCactive"] = True. Trecerea Da -> Nu face invers:
#   intai setFCCEnable(0) (canalul afisat trece pe decodorul obisnuit fara oprire, pregatirile se elibereaza), apoi
#   disable in /proc. Canalul de acum nu se reporneste: pregatirea vecinilor incepe pe loc, iar primul zap pe un vecin
#   pregatit e deja rapid;
# - dupa fiecare zap (evStart / evTunedIn ale canalului principal), dupa ASTEPTARE_MS (zap-urile repezi se aduna intr-unul
#   singur): canalul urmator si cel anterior din lista in care e canalul (cum merg tastele sus/jos: marcajele sar, la
#   capat lista se reia), apoi canalul de dinainte din istoric (tasta 0). Cel mult MAXIM canale si cel mult cate
#   dispozitive are driverul minus unul (unul ramane canalului afisat). Cele care nu mai sunt vecine si cele cazute (stare
#   2) se opresc, cele noi se pregatesc. Numai canale DVB (fara cale, fara grup); radioul il refuza managerul;
# - in standby, cat PiP-ul e deschis si cand ce se reda nu e canalul listei (film, player, alt program) nu se pregateste
#   nimic, iar ce era pregatit se elibereaza;
# - inregistrarile au intaietate in nucleu (eNavigation::recordService elibereaza pregatirile inainte de alocare), deci aici
#   nu se opreste nimic in plus la inregistrare. PiP-ul (Screens/PictureInPicture.py) porneste serviciul direct prin
#   eServiceCenter, nu prin eNavigation, deci cheama el elibereaza() inainte, ca pregatirile sa-i lase tunerele.
# Tot lucrul se face pe un ceas, niciodata in ascultatorul zap-ului; o eroare ramane in jurnal si nu strica zap-ul.
# Fisierul se poate incarca si pe PC (probele): enigma se importa numai in functii; RADACINA muta /proc intr-un dosar fals.

import os

PROC_FCC = "/proc/stb/frontend/fbc/fcc"
RADACINA = ""          # probele de pe PC pun aici o radacina falsa
ASTEPTARE_MS = 400     # de la ultimul eveniment de zap pana la pregatirea vecinilor
MAXIM = 3              # urmatorul, anteriorul, cel de dinainte din istoric
MARCAJ = 64            # eServiceReference.isMarker
DOSAR = 1              # eServiceReference.isDirectory (buchet, dosar)
ASCUNS = 512           # eServiceReference.isInvisible (randul nu se vede in lista)

_stare = {"activ": False, "sesiune": None, "ceas": None, "lucreaza": False, "legat": False}


def _jurnal(text):
	print("[HdsFcc] %s" % text)


def manager():
	"""Managerul nativ, numai pe un receptor cu FCC (noduri /dev/fccN); None altfel, si pe o imagine fara partea nativa."""
	try:
		from enigma import eFCCServiceManager
		m = eFCCServiceManager.getInstance()
		return m if m is not None and m.isAvailable() else None
	except Exception:
		return None


def esteActiv():
	return _stare["activ"]


def scrieProc(activ):
	"""enable / disable in /proc/stb/frontend/fbc/fcc. -> True scris, False refuzat sau cazut, None fara nod."""
	cale = RADACINA + PROC_FCC
	if not os.path.exists(cale):
		return None
	valoare = "enable" if activ else "disable"
	try:
		with open(cale + "_choices") as f:
			alegeri = f.read().split()
	except (IOError, OSError):
		alegeri = None
	if alegeri is not None and valoare not in alegeri:
		_jurnal("%s nu e in %s_choices (%s): nu scriu" % (valoare, cale, " ".join(alegeri)))
		return False
	try:
		with open(cale, "w") as f:
			f.write(valoare)
		return True
	except (IOError, OSError) as eroare:
		_jurnal("%s: %s" % (cale, eroare))
		return False


def _systemInfo(activ):
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["FCCactive"] = bool(activ)
	except Exception:
		pass


def aplica(activ):
	"""Porneste sau opreste FCC. -> starea de dupa (False pe un receptor fara FCC, unde nu se atinge nimic)."""
	m = manager()
	if m is None:
		_stare["activ"] = False
		return False
	if activ:
		scrieProc(True)
		m.setFCCEnable(1)
	else:
		m.setFCCEnable(0)
		scrieProc(False)
	_stare["activ"] = bool(activ) and bool(m.isEnable())
	_systemInfo(_stare["activ"])
	_jurnal("pornit (%d dispozitive)" % m.getFCCDeviceCount() if _stare["activ"] else "oprit")
	if _stare["activ"]:
		_leaga()
		programeaza()
	else:
		_dezleaga()
	return _stare["activ"]


def _setareSchimbata(el):
	"""Notificatorul setarii: stanga/dreapta pe televizor, anularea, salvarea din web. Aceeasi valoare = nimic."""
	activ = bool(el.value)
	if activ != _stare["activ"]:
		try:
			aplica(activ)
		except Exception as eroare:
			_jurnal("aplicarea setarii: %r" % (eroare,))


def porneste(session):
	"""Din mytest.py, dupa Navigation. Pe un receptor fara FCC nu leaga nimic. -> True daca s-a legat de setare."""
	_stare["sesiune"] = session
	if manager() is None:
		return False
	from Components.config import config
	if getattr(config.usage, "hds_fcc", None) is None:
		from Components import HdsListaSetari  # noqa: F401  (pune setarea)
	config.usage.hds_fcc.addNotifier(_setareSchimbata, initial_call=True)
	return True


def elibereaza():
	"""Pregatirile cedeaza tunerele (PiP-ul, inainte sa-si porneasca serviciul). Cu FCC oprit nu cere nimic managerului."""
	if not _stare["activ"]:
		return False
	m = manager()
	if m is None:
		return False
	m.cleanupFCCService()
	return True


def _nav():
	s = _stare["sesiune"]
	return getattr(s, "nav", None) if s is not None else None


def _leaga():
	nav = _nav()
	if nav is None or _stare["legat"]:
		return
	nav.event.append(_eveniment)
	_stare["legat"] = True


def _dezleaga():
	nav = _nav()
	if nav is not None and _eveniment in nav.event:
		nav.event.remove(_eveniment)
	_stare["legat"] = False
	if _stare["ceas"] is not None:
		_stare["ceas"].stop()


def _eveniment(ev):
	"""Ascultatorul zap-ului: numai porneste ceasul."""
	try:
		from enigma import iPlayableService
		if ev in (iPlayableService.evStart, iPlayableService.evTunedIn):
			programeaza()
	except Exception as eroare:
		_jurnal("eveniment %r: %r" % (ev, eroare))


def programeaza():
	if not _stare["activ"]:
		return
	ceas = _stare["ceas"]
	if ceas is None:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(actualizeaza)
		_stare["ceas"] = ceas
	ceas.start(ASTEPTARE_MS, True)


def cheie(ref):
	"""Ca eServiceReference::operator< din nucleu: tipul, cele 8 numere si calea; fara nume si fara semne."""
	if ref is None:
		return None
	parti = ref.toString().split(":")
	return (parti[0], ":".join(parti[2:10]), ref.getPath() or "")


def eCanalDvb(ref):
	return ref is not None and ref.valid() and ref.type == 1 and not ref.flags and not ref.getPath()


def _inStandby():
	try:
		import Screens.Standby
		return Screens.Standby.inStandby is not None
	except Exception:
		return False


def _vecin(randuri, i, pas):
	"""Primul rand dupa i in directia pas, cum merg tastele sus/jos: marcajele si dosarele sar, lista se reia la capat."""
	n = len(randuri)
	for k in range(1, n):
		r = randuri[(i + pas * k) % n]
		if r is None or not r.valid() or r.flags & (MARCAJ | DOSAR | ASCUNS):
			continue
		return r
	return None


def canaleDePregatit(session, limita):
	"""Referintele de pregatit, in ordinea folosirii: urmatorul, anteriorul, cel de dinainte din istoric."""
	if limita <= 0 or session is None or _inStandby() or getattr(session, "pipshown", False):
		return []
	from Screens.InfoBar import InfoBar
	ib = InfoBar.instance
	lista = getattr(ib, "servicelist", None) if ib is not None else None
	nav = getattr(session, "nav", None)
	if lista is None or nav is None:
		return []
	# referinta ceruta (grupul, daca e un grup), ca in istoricul listei
	curent = getattr(nav, "getCurrentServiceReferenceOriginal", nav.getCurrentlyPlayingServiceOrGroup)()
	istoric = getattr(lista, "history", None) or []
	poz = getattr(lista, "history_pos", 0)
	if curent is None or not curent.valid() or not (0 <= poz < len(istoric)) or not istoric[poz]:
		return []
	k = cheie(curent)
	if cheie(istoric[poz][-1]) != k:
		return []   # se reda altceva decat canalul listei: film, player, alt program
	candidati = []
	try:
		randuri = list(lista.servicelist.getList() or [])
	except Exception:
		randuri = []
	chei = [cheie(r) for r in randuri]
	if k in chei:
		i = chei.index(k)
		candidati += [_vecin(randuri, i, 1), _vecin(randuri, i, -1)]
	if poz > 0 and istoric[poz - 1]:
		candidati.append(istoric[poz - 1][-1])
	rez, vazute = [], {k}
	for r in candidati:
		if eCanalDvb(r) and cheie(r) not in vazute:
			vazute.add(cheie(r))
			rez.append(r)
	return rez[:limita]


def sincronizeaza(m, dorite):
	"""Opreste ce nu mai e dorit (si ce a cazut), porneste ce lipseste. Canalul afisat (stare 1) nu se atinge."""
	from enigma import eServiceReference
	m.stopFCCService()
	vrute = {}
	for r in dorite:
		vrute.setdefault(cheie(r), r)
	acum = set()
	for text, valoare in list((m.getFCCServiceList() or {}).items()):
		r = eServiceReference(text)
		if valoare[0] == 1:
			continue
		if cheie(r) in vrute:
			acum.add(cheie(r))
		else:
			m.stopFCCService(r)
	for k, r in vrute.items():
		if k not in acum and _stare["activ"]:
			m.playFCCService(r)


def actualizeaza():
	if _stare["lucreaza"] or not _stare["activ"]:
		return
	_stare["lucreaza"] = True
	try:
		m = manager()
		if m is None or not m.isEnable():
			return
		limita = min(MAXIM, int(m.getFCCDeviceCount()) - 1)
		sincronizeaza(m, canaleDePregatit(_stare["sesiune"], limita))
	except Exception as eroare:
		_jurnal("actualizare: %r" % (eroare,))
	finally:
		_stare["lucreaza"] = False
