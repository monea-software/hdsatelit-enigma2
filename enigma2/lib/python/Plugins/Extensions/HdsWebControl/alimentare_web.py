# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# alimentare_web.py: grupul Meniu > Standby si repornire in interfata web (HdsWebControl), pagina /power.
#
# Orice ecran sau setare de pe receptor are pereche in interfata web. Pe televizor grupul are sase intrari (data/menu.xml):
#   Oprire programata (sleep, Screens/SleepTimerEdit.py), Standby (standby, Screens/Standby.Standby), Reporneste
#   interfata (restart_enigma, TryQuitMainloop 3), Reporneste receptorul (restart, TryQuitMainloop 2), Reporneste
#   in alta imagine (return_to_flash, Screens/HdsPornireMultipla.py, cu SystemInfo["HdsMultiboot"]:
#   bootoptions sau kexec instalat; altfel cardul lipseste ca si intrarea) si Oprire completa (deep_standby,
#   TryQuitMainloop 1).
#   Aici: un card pentru fiecare, cu aceleasi setari si actiuni, plus starea receptorului. Meniul web trimite
#   ?f=somn|standby|interfata|receptor|flash|oprire, iar pagina aduce cardul acela primul.
#
# O SINGURA LOGICA: Components/HdsAlimentare.py (ecranul opririi programate o foloseste si el) si, pentru cardul flash
# (imaginile instalate in celelalte locuri si alegerea uneia), Components/HdsPornireMultipla.py, ca ecranul.
#
# Standby-ul, repornirile si oprirea se fac in doi pasi (meniu_comun_web: intrebarea, apoi un cod de unica folosinta),
# numai din browserul conectat (nu cu ?token=). Apoi se deschide pe televizor acelasi ecran ca din meniu, dupa 1,5 s, ca
# raspunsul sa plece inainte. TryQuitMainloop intreaba si pe televizor cand o inregistrare e in curs sau incepe curand
# sau cand lucreaza ceva in fundal: pagina o spune in intrebare si in raspuns. meniu_web.NEDESCHISE ramane: butonul
# "Deschide pe televizor" din /menu nu opreste receptorul fara confirmare; calea cu confirmare e pagina aceasta.
#
# Rute (poarta comuna a HdsJsonResource; ce schimba ceva cere, cu cookie, POST, aceeasi origine si antetul CSRF):
#   GET  /api/power                                   starea receptorului, oprirea programata, cardurile
#   POST /api/power-sleep?fapta=porneste&minute=<n>&actiune=shutdown|standby&intreaba=0|1
#                                                          ca OK pe ecran cu Enable timer (actiunea si intrebarea
#                                                          sunt optionale: lipsa = valoarea de acum)
#   POST /api/power-sleep?fapta=opreste                ca OK pe ecran cu Disable timer
#   POST /api/power-auto?minute=0|60|120|180|240|360|480&fel=standby|shutdown
#                                                          0.7.7 (OSD, LinuxSat 164182): oprirea automata dupa atatea
#                                                          minute fara nicio tasta, aleasa o data (Components/
#                                                          HdsOprireAutomata.py), ca randurile ei din ecranul Sleep Timer;
#                                                          fiecare argument e optional, o valoare straina nu schimba nimic
#   POST /api/power-execute?ce=standby|interfata|receptor|flash|oprire&pas=intreaba   intrebarea si codul
#   POST /api/power-execute?ce=...&cod=<cod>                fapta: ecranul de pe televizor peste 1,5 s
#   POST /api/power-execute?ce=...&pas=renunta              codul nu mai e bun
#   GET  /api/startup-multiple                             imaginile din memorie, de pe card, stick sau HDD, aceleasi randuri
#                                                          ca pe televizor (cardul flash; monteaza partitii, deci pe un fir,
#                                                          si nu in starea de la 10 s)
#   POST /api/power-execute?ce=flash&loc=<N>&pas=intreaba / &cod=<cod>   alegerea imaginii din locul N (cifre; Recovery
#                                                          kexec e locul 0, din STARTUP_RECOVERY): STARTUP scris
#                                                          (HdsPornireMultipla.reporneste), apoi TryQuitMainloop 2
#   POST /api/startup-multiple-setare?ascunde_fara_disc=0|1  setarea "Ascunde locurile fara disc" (GALBEN in ecran, AS561):
#                                                          locurile de pe discuri care nu sunt puse nu mai apar (Nu din fabrica)
#   GET  /api/startup-multiple-kexec                       Vu+ 4K fara pornire multipla: se poate instala Kexec, de ce nu
#                                                          (instalabil = kexecStare aratat, ca HdsKexecInstalabil: KXH)
#                                                          si comenzile de mai jos refuza fara aratat (acelasi motiv)
#   POST /api/startup-multiple-kexec-execute  ce=pachet         pe un fir: pachetul kexec-multiboot-<masina> din feedul extern
#                                        ce=instaleaza     verificarile si scrierea (HdsPornireMultipla.kexecInstaleaza),
#                                                          apoi TryQuitMainloop 2 (cardul kexec, ca ecranul HdsKexecInstalare)
#   GET  /power[?f=...]                                pagina
#
# FIRUL: pe firul enigma2 si scurt (cateva atribute, o cautare in ghidul TV), in afara de lista imaginilor, citita pe un
# fir separat. Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC dau modulul lor (A), sesiunea, config,
# SystemInfo si Standby.

DUPA_MS = 1500
CONFIRMARE = "alimentare"
CHEI_SOMN = ("fapta", "minute", "actiune", "intreaba", "durata")
CHEI_AUTO = ("minute", "fel")
CHEI_FA = ("ce", "pas", "cod", "loc")
CHEI_FARA_DISC = ("ascunde_fara_disc",)
CACHE_IMAGINI_S = 15
TIMP_FIR_IMAGINI_S = 60
# ?f= din meniul web -> cardul paginii (aceleasi chei ca HdsAlimentare.ACTIUNI, plus somn)
CARDURI = ("somn", "standby", "interfata", "receptor", "flash", "stick", "kexec", "oprire")
# entryID-urile din data/menu.xml, pentru drumul de pe televizor al fiecarui card
INTRARI = {"somn": "sleep", "standby": "standby", "interfata": "restart_enigma", "receptor": "restart",
	"flash": "return_to_flash", "stick": "stick_multiboot", "kexec": "kexec_multiboot", "oprire": "deep_standby"}
TIMP_FIR_KEXEC_S = 600
CHEI_KEXEC = ("ce",)
# Imagini pe stick (ZGEMMA H8, Components/HdsPornireStick.py, MB1 27.11.2026), cardul "stick":
#   GET  /api/startup-stick                                locurile (memoria interna + linuxrootfsN), discurile, arhivele
#                                                          .zip de pe stick si lucrarea in curs (pe un fir: monteaza)
#   POST /api/startup-stick-execute  ce=porneste|o_data&loc=<flash|N>   alegerea si repornirea (mesaj pe televizor inainte)
#                               ce=sterge&loc=N                    stergerea locului (pe un fir)
#                               ce=instaleaza&sursa=feed|zip|adresa[&cale=..][&adresa=..]&setari=1|0   (pe un fir)
#                               ce=pregateste&disc=sdX             sterge stickul (intrebarea o pune pagina)
CHEI_STICK = ("ce", "loc", "sursa", "cale", "adresa", "setari", "disc", "activat", "identitate", "intentia")
_citireStick = [False]


def _ps(PS=None):
	if PS is not None:
		return PS
	from Components import HdsPornireStick
	return HdsPornireStick.modulPentruModel()


def stick(PS=None, SystemInfo=None, pregatire=False):
	"""Pentru GET /api/startup-stick: aceleasi randuri ca ecranul Imagini pe stick, plus arhivele de pe stick."""
	SI = _si(SystemInfo, porneste=False)
	if not SI.get("HdsPornireStick"):
		return {"result": False, "message": _t("Imaginea nu are altă memorie din care să pornească, deci intrarea nu e nici pe televizor.")}
	PS = _ps(PS)
	# Some board modules forward unknown attributes to the NAND backend.
	inventory = vars(PS).get("descopera" if pregatire else "inventarWeb", PS.locuri)
	rez = PS.publice(inventory())
	rez["zipuri"] = PS.zipuri() if rez.get("stick") or rez.get("bootoptions") else []
	return rez


def _anuntaPeTelevizor(text):
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, 5, "HdsPornireStick")
	except Exception as e:
		print("[alimentare_web] stick: %r" % (e,))


def stickFa(argumente, sesiune=None, PS=None, Standby=None, fabrica_ceas=None, SystemInfo=None):
	"""POST /api/startup-stick-execute: ca tastele ecranului Imagini pe stick."""
	SI = _si(SystemInfo, porneste=False)
	if not SI.get("HdsPornireStick"):
		return {"result": False, "message": _t("Acțiune necunoscută.")}
	PS = _ps(PS)
	ce, loc = argumente.get("ce", ""), argumente.get("loc", "")
	extra = {"uuid": argumente.get("uuid", "")} if getattr(PS, "USB_O_DATA", False) else {}
	if ce == "activare" and callable(getattr(PS, "seteaza", None)):
		try:
			return {"result": True, "activat": PS.seteaza(argumente.get("activat", ""))}
		except ValueError:
			return {"result": False, "message": _t("Valoare necunoscută.")}
	if ce in ("porneste", "o_data"):
		if "inventarWeb" in vars(PS):
			if argumente.get("intentia") != ce or not argumente.get("identitate"):
				return {"result": False, "message": _t(PS.NEGASIT)}
			extra["identitate"] = argumente["identitate"]
		if sesiune is None:
			return {"result": False, "message": _faraSesiune()}
		if getattr(_standby(Standby), "inTryQuitMainloop", False):
			return {"result": False, "message": _t("Pe televizor așteaptă deja o întrebare de oprire sau de repornire. "
				"Răspunde acolo.")}
		acum = PS.pornitAcum()["loc"] == loc
		ok, text = PS.reporneste(sesiune, loc, ce == "o_data", dupa_ms=DUPA_MS + 1500, fabrica_ceas=fabrica_ceas,
			Standby=Standby, **extra)
		if ok and not acum:
			_anuntaPeTelevizor(text)
		return {"result": ok, "message": text, "reporneste": bool(ok and not acum)}
	if ce == "sterge":
		ok, text = PS.pornesteLucrare("sterge", lambda: PS.stergeLoc(loc, **extra))
	elif ce == "instaleaza":
		sursa = {"fel": argumente.get("sursa", ""), "cale": argumente.get("cale", ""), "adresa": argumente.get("adresa", "")}
		setari = argumente.get("setari", "1") != "0"
		sursa.update(extra)
		if getattr(PS, "BOOTOPTIONS", False):
			sursa.update(intentia=argumente.get("intentia", ""), tinta={
				"loc": loc, "disc": argumente.get("disc", ""), "identitate": argumente.get("identitate", "")})
		ok, text = PS.pornesteLucrare("instaleaza", lambda: PS.instaleaza(sursa, loc, setari))
	elif ce == "pregateste":
		disc = argumente.get("disc", "")
		ok, text = PS.pornesteLucrare("pregateste", lambda: PS.pregatesteStick(disc))
	else:
		return {"result": False, "message": _t("Acțiune necunoscută.")}
	return {"result": ok, "message": text, "lucrare": PS.stareLucrare()}


def _mc():
	from . import meniu_comun_web
	return meniu_comun_web


def _t(text):
	return _mc()._t(text)


def _a(A=None):
	if A is not None:
		return A
	from Components import HdsAlimentare
	return HdsAlimentare


def _pm(PM=None):
	if PM is not None:
		return PM
	from Components import HdsPornireMultipla
	return HdsPornireMultipla


def _o(O=None):
	if O is not None:
		return O
	from Components import HdsOprireAutomata
	return HdsOprireAutomata


_imagini = {}
_alegeriConfirmate = {}
_citireImagini = [False]
_asteptariPornire = []


def _dupaPornire(resursa, request, lucru, SystemInfo=None, fabrica_ceas=None):
	"""Continue once after the shared read, on the UI thread, without renewing it."""
	SI = _si(SystemInfo)
	if not SI.get("HdsMultibootCitire"):
		return lucru(dict(SI))
	import time
	try:
		from twisted.web.server import NOT_DONE_YET
	except ImportError:
		NOT_DONE_YET = 1
	if fabrica_ceas is None:
		from enigma import eTimer as fabrica_ceas
	stare = {"ceas": fabrica_ceas(), "gata": False}
	_asteptariPornire.append(stare)
	limita = time.monotonic() + TIMP_FIR_IMAGINI_S

	def opreste():
		stare["gata"] = True
		stare["ceas"].stop()
		if stare in _asteptariPornire:
			_asteptariPornire.remove(stare)

	def plecat(eroare):
		opreste()
		return None

	def verifica():
		if stare["gata"]:
			return
		if getattr(request, "_disconnected", False):
			opreste()
			return
		try:
			SI = _si(SystemInfo, porneste=False)
			if SI.get("HdsMultibootCitire"):
				if time.monotonic() < limita:
					return
				opreste()
				corp = resursa._eroare(request, _t("A durat prea mult."), 504)
			else:
				opreste()
				corp = lucru(dict(SI))
		except Exception:
			opreste()
			corp = resursa._eroare(request, _t("Nu am putut verifica pornirea multiplă. Nu se poate alege altă imagine acum."), 500)
		if corp != NOT_DONE_YET:
			request.write(corp)
			request.finish()

	try:
		stare["ceas"].callback.append(verifica)
	except AttributeError:
		stare["legatura"] = stare["ceas"].timeout.connect(verifica)
	request.notifyFinish().addErrback(plecat)
	if not stare["gata"]:
		stare["ceas"].start(100, False)
	return NOT_DONE_YET


def _faraMultiboot(SI=None):
	if SI is not None and SI.get("HdsMultibootCitire"):
		return _t("Verific disponibilitatea pornirii multiple...")
	if SI is not None and SI.get("HdsMultibootEroare"):
		return _t("Nu am putut verifica pornirea multiplă. Nu se poate alege altă imagine acum.")
	return _t("Imaginea nu are altă memorie din care să pornească, deci intrarea nu e nici pe televizor.")


def _semnDiscuri(PM):
	"""Discurile puse acum (se pune sau se scoate unul = lista tinuta minte nu mai e buna)."""
	semn = getattr(PM, "semnLista", None) or getattr(PM, "semnDiscuri", None)
	return semn() if semn is not None else None


def _dinCache(PM):
	"""Lista tinuta minte, cat e proaspata si discurile sunt aceleasi; None altfel."""
	import time
	if not _imagini.get("stare") or time.time() - _imagini.get("cand", 0) > CACHE_IMAGINI_S:
		return None
	if _imagini.get("semn") != _semnDiscuri(PM):
		return None
	rez = {"result": True}
	rez.update(_imagini["stare"])
	return rez


def imagini(PM=None, SystemInfo=None, proaspat=False):
	"""Pentru GET /api/startup-multiple: imaginile instalate (randurile ca pe receptor) si nota."""
	SI = _si(SystemInfo)
	if SI.get("HdsMultibootCitire"):
		return {"result": True, "in_curs": True, "locuri": [], "randuri": [], "nota": _faraMultiboot(SI)}
	if not SI.get("HdsMultiboot"):
		return {"result": False, "message": _faraMultiboot(SI)}
	import time
	PM = _pm(PM)
	rez = None if proaspat else _dinCache(PM)
	if rez is not None:
		return _cuFaraDisc(rez, PM)
	semn = _semnDiscuri(PM)
	stare = PM.locuri()
	_imagini["stare"] = PM.publice(stare)
	if not callable(getattr(PM, "semnDiscuri", None)):
		_imagini["stare"]["compatibilitate"] = _t("Ecranul și componenta pornirii multiple nu au aceeași versiune. Lista se poate citi, dar schimbarea discurilor nu se urmărește automat.")
	_imagini["asteptate"] = {l["loc"]: (l.get("date"), l["imagine"]) for l in stare["locuri"]}
	if stare.get("incarcator"):
		# BLD5 web: the bootloader row (STARTUP_RECOVERY of the maker), the bytes read now are checked again when written
		_imagini["asteptate"][stare["incarcator"]["loc"]] = stare["incarcator"].get("date")
	_imagini["cand"] = time.time()
	_imagini["semn"] = semn
	rez = {"result": True}
	rez.update(_imagini["stare"])
	return _cuFaraDisc(rez, PM)


def _cuFaraDisc(rez, PM):
	"""AS561/RPA0612A: setarea "Ascunde locurile fara disc" in raspunsul listei (cand componenta o are)."""
	f = getattr(PM, "ascundeFaraDisc", None)
	if callable(f):
		rez["ascunde_fara_disc"] = bool(f())
	return rez


def faraDisc(argumente, PM=None, SystemInfo=None):
	"""POST /api/startup-multiple-setare: ascunde_fara_disc=1 ascunde locurile de pe discurile care nu sunt puse, 0 le arata
	din nou (ca GALBEN in ecranul Reporneste in alta imagine). Lista tinuta minte se uita, deci urmatoarea citire e noua."""
	SI = _si(SystemInfo)
	if not SI.get("HdsMultiboot"):
		return {"result": False, "message": _faraMultiboot(SI)}
	PM = _pm(PM)
	if not callable(getattr(PM, "schimbaAscundeFaraDisc", None)):
		return {"result": False, "message": _t("Ecranul și componenta pornirii multiple nu au aceeași versiune. Lista se poate citi, dar schimbarea discurilor nu se urmărește automat.")}
	valoare = (argumente or {}).get("ascunde_fara_disc")
	if valoare not in ("0", "1"):
		return {"result": False, "message": _t(N_("Unknown value."))}
	nou = PM.schimbaAscundeFaraDisc(valoare == "1")
	_imagini.clear()
	return {"result": True, "ascunde_fara_disc": bool(nou),
		"message": _t(PM.BUTON_ASCUNDE_FARA_DISC) + ": " + (_t("Da") if nou else _t("Nu"))}


def imaginiLaIntrebare(PM, SI):
	"""Lista pentru intrebarea de dinainte de alegere: cea citita pe fir de pagina, cat timp o avem (alegerea verifica din
	nou locul ales, deci o lista mai veche nu poate porni nimic gresit); o citire pe loc numai cand nu e deloc."""
	if _imagini.get("stare"):
		rez = {"result": True}
		rez.update(_imagini["stare"])
		return rez
	return imagini(PM, SI, proaspat=True)


def _faImagine(argumente, PM, sesiune, SI, Standby, job_manager, fabrica_ceas, A, rezultat=None):
	"""Cardul flash: alegerea imaginii din locul `loc`, in doi pasi, apoi repornirea in ea."""
	MC = _mc()
	loc = argumente.get("loc", "")
	incarcator = loc == getattr(_pm(PM), "LOC_INCARCATOR", None)
	ba = isinstance(loc, str) and loc.startswith("ba:") and 3 < len(loc) <= 203
	if not incarcator and not ba and not (0 < len(loc) <= 200 and loc.isascii() and loc.isdigit()):
		return {"result": False, "message": _t("Acțiune necunoscută.")}
	tinta = "flash:" + loc
	pas = argumente.get("pas", "")
	if pas == "renunta":
		MC.uita(CONFIRMARE, tinta)
		_alegeriConfirmate.pop(loc, None)
		return {"result": True, "message": _t("Nu s-a făcut nimic.")}
	if SI.get("HdsMultibootCitire") or not SI.get("HdsMultiboot"):
		return {"result": False, "message": _faraMultiboot(SI)}
	if sesiune is None:
		return {"result": False, "message": _faraSesiune()}
	if getattr(_standby(Standby), "inTryQuitMainloop", False):
		MC.uita(CONFIRMARE, tinta)
		return {"result": False, "message": _t("Pe televizor așteaptă deja o întrebare de oprire sau de repornire. "
			"Răspunde acolo.")}
	PM = _pm(PM)
	if pas == "intreaba" and incarcator:
		# BLD5 web: one start in the maker's bootloader, the same question as on the TV
		stare = imaginiLaIntrebare(PM, SI)
		if not stare.get("incarcator"):
			return {"result": False, "message": _t(PM.FARA_INCARCATOR)}
		r = A.stareReceptor(sesiune, Standby=_standby(Standby), job_manager=job_manager)
		rez = MC.raspunsIntrebare(CONFIRMARE, tinta, _t(PM.INTREBARE_INCARCATOR), _t(PM.BUTON),
			[x for x in _detalii("flash", r)])
		if len(_alegeriConfirmate) >= 64:
			_alegeriConfirmate.clear()
		_alegeriConfirmate[loc] = (rez["confirmare"]["cod"], _imagini.get("asteptate", {}).get(loc))
		return rez
	if pas == "intreaba":
		stare = imaginiLaIntrebare(PM, SI)
		gasit = [l for l in stare.get("locuri", []) if l["loc"] == loc]
		if not gasit:
			return {"result": False, "message": _t(PM.NEGASIT)}
		if ba:
			if not gasit[0].get("pregatire"):
				return {"result": False, "message": gasit[0].get("refuz") or _t(PM.BA_FORMA)}
			rez = MC.raspunsIntrebare(CONFIRMARE, tinta, _t(PM.BA_INTREBARE) % gasit[0]["imagine"],
				_t(PM.BA_BUTON), [])
			if len(_alegeriConfirmate) >= 64:
				_alegeriConfirmate.clear()
			_alegeriConfirmate[loc] = (rez["confirmare"]["cod"], _imagini.get("asteptate", {}).get(loc))
			return rez
		if gasit[0]["acum"]:
			if gasit[0].get('pastreaza'):
				ok, text = PM.reporneste(sesiune, loc, asteptat=_imagini.get('asteptate', {}).get(loc))
				_imagini.clear()
				return {'result': bool(ok), 'message': text, 'reporneste': False}
			return {"result": False, "message": _t(PM.DEJA)}
		if not gasit[0]["alegere"]:
			return {"result": False, "message": gasit[0].get("refuz") or _t(PM.REFUZ) % loc}
		r = A.stareReceptor(sesiune, Standby=_standby(Standby), job_manager=job_manager)
		# MBT0412A: aceeasi intrebare ca pe televizor, cu AVERTISMENT_DISCURI cand sunt mai multe discuri puse
		text = PM.intrebare(gasit[0], _t) if hasattr(PM, "intrebare") else _t(PM.INTREBARE) % gasit[0]["imagine"]
		rez = MC.raspunsIntrebare(CONFIRMARE, tinta, text, _t(PM.BUTON),
			[x for x in _detalii("flash", r)])
		if len(_alegeriConfirmate) >= 64:
			_alegeriConfirmate.clear()
		_alegeriConfirmate[loc] = (rez["confirmare"]["cod"], _imagini.get("asteptate", {}).get(loc))
		return rez
	if not MC.verifica(CONFIRMARE, tinta, argumente.get("cod", "")):
		return MC.codGresit()
	confirmata = _alegeriConfirmate.pop(loc, None)
	if not confirmata or confirmata[0] != argumente.get("cod", "") or confirmata[1] is None:
		return MC.codGresit()
	if ba:
		def raspunsBa(ok, text):
			_imagini.clear()
			return {"result": bool(ok), "ce": "flash", "message": text, "reporneste": False}
		if rezultat is not None:
			ok, text = PM.baPregatesteFundal(loc, asteptat=confirmata[1],
				rezultat=lambda bun, mesaj: rezultat(raspunsBa(bun, mesaj)))
			return None if ok else raspunsBa(False, text)
		ok, text = PM.baPregateste(loc, asteptat=confirmata[1])
		return raspunsBa(ok, text)
	intreaba = A.vaIntreba(sesiune)
	if incarcator:
		# the write runs on a thread; a later failure (STARTUP_ONCE not written) shows on the TV like from the screen
		ok, text = PM.pornesteIncarcator(sesiune, dupa_ms=DUPA_MS, fabrica_ceas=fabrica_ceas, Standby=Standby,
			asteptat=confirmata[1], rezultat=_dupaIncarcator)
		_imagini.clear()
		if not ok:
			return {"result": False, "message": text}
		return {"result": True, "ce": "flash", "intreaba": bool(intreaba),
			"message": _dupa("flash", True) if intreaba else _t(PM.GATA_INCARCATOR)}
	if rezultat is not None and hasattr(PM, "repornesteFundal"):
		def gata(ok, text):
			_imagini.clear()
			rezultat({"result": True, "ce": "flash", "intreaba": bool(intreaba),
				"message": _dupa("flash", intreaba, text)} if ok else {"result": False, "message": text})
		ok, text = PM.repornesteFundal(sesiune, loc, dupa_ms=DUPA_MS, fabrica_ceas=fabrica_ceas,
			Standby=Standby, asteptat=confirmata[1], rezultat=gata)
		return None if ok else {"result": False, "message": text}
	ok, text = PM.reporneste(sesiune, loc, dupa_ms=DUPA_MS, fabrica_ceas=fabrica_ceas,
		Standby=Standby, asteptat=confirmata[1])
	_imagini.clear()
	if not ok:
		return {"result": False, "message": text}
	return {"result": True, "ce": "flash", "intreaba": bool(intreaba), "message": _dupa("flash", intreaba, text)}


def _dupaIncarcator(ok, text):
	"""Result of the bootloader start asked from the web (only failures come back): written in the log and on the TV."""
	if ok:
		return
	print("[alimentare_web] incarcator: %s" % text)
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_ERROR, 10, "HdsIncarcator")
	except Exception as e:
		print("[alimentare_web] incarcator: %r" % (e,))


def _si(SystemInfo=None, porneste=True):
	if SystemInfo is not None:
		return SystemInfo
	from importlib import import_module
	capacitate = import_module("Components.SystemInfo")
	reciteste = getattr(capacitate, "recitestePornireMultipla", None)
	if reciteste is not None:
		reciteste(porneste)
	SystemInfo = capacitate.SystemInfo
	return SystemInfo


def _standby(Standby=None):
	if Standby is not None:
		return Standby
	from Screens import Standby
	return Standby


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config
	return config


def _faraSesiune():
	return _t("Interfața web nu are încă legătura cu ecranul receptorului. Așteaptă pornirea completă a receptorului, "
		"apoi încearcă din nou.")


def _cardVizibil(ce, SI):
	if ce == "flash":
		return bool(SI.get("HdsMultiboot"))
	if ce == "kexec":
		return bool(SI.get("HdsKexecInstalabil"))
	if ce == "stick":
		return bool(SI.get("HdsPornireStick"))
	return True


_descarcareKexec = [False]


def _kexecRefuz(PM, st):
	"""De ce nu se arata (si nu se face) instalarea Kexec: motivul garzilor, altfel KEXEC_EROARE (poarta KXH: fara
	pachetul masinii si fara semnul testerului). Acelasi text in GET si in comanda directa."""
	return _t(st["motiv"] or PM.KEXEC_EROARE)


def kexec(PM=None, SystemInfo=None):
	"""Pentru GET /api/startup-multiple-kexec: se poate instala pornirea multipla Kexec (si de ce nu)."""
	if PM is None:
		SI = _si(SystemInfo)
		if SI.get("HdsMultibootCitire") or SI.get("HdsMultibootEroare"):
			return {"result": False, "in_curs": bool(SI.get("HdsMultibootCitire")), "message": _faraMultiboot(SI)}
	PM = _pm(PM)
	st = PM.kexecStare()
	return {"result": True, "instalabil": st["aratat"] and (st["instalabil"] or st.get("actualizare",False)), "dezinstalabil": st.get("dezinstalabil",False), "scoate_intrebare": _t(PM.KEXEC_SCOATE_INTREBARE), "scoate_buton": _t(PM.KEXEC_SCOATE), "masina": st["masina"], "fisiere": st["fisiere"],
		"motiv": "" if st["aratat"] else _kexecRefuz(PM, st),
		"despre": _t(PM.KEXEC_ACT_DESPRE if st.get('actualizare') else PM.KEXEC_DESPRE),
		"intrebare": _t(PM.KEXEC_ACT_INTREBARE if st.get('actualizare') else PM.KEXEC_INTREBARE),
		"buton": _t(PM.KEXEC_ACTUALIZARE if st.get('actualizare') else getattr(PM, 'KEXEC_BUTON', 'Instalează'))}


def kexecPachet(PM=None, ruleaza=None, SystemInfo=None):
	"""Pe un fir: aduce pachetul masinii din feedul extern, daca nu e deja (opkg poate dura)."""
	if PM is None:
		SI = _si(SystemInfo)
		if SI.get("HdsMultibootCitire") or SI.get("HdsMultibootEroare"):
			return {"result": False, "message": _faraMultiboot(SI)}
	PM = _pm(PM)
	st = PM.kexecStare()
	if not st["aratat"]:   # poarta KXH: comanda directa fara pachet si fara semn nu descarca nimic
		return {"result": False, "message": _kexecRefuz(PM, st)}
	if not st["fisiere"]:
		if ruleaza is None:
			import subprocess

			def ruleaza(comanda):
				return subprocess.call(comanda, shell=True)
		ruleaza(PM.kexecComandaPachet(st["masina"]))
		if not PM.kexecStare()["fisiere"]:
			return {"result": False, "message": _t(PM.KEXEC_FARA_MANIFEST if st.get('actualizare') else PM.KEXEC_FARA_PACHET)}
	return {"result": True, "fisiere": True, "message": _t(PM.KEXEC_SCRIU)}


def kexecActualizare(PM=None):
	PM = _pm(PM)
	st = PM.kexecStare()
	if not st.get('actualizare') or not st['aratat']:
		return {'result': False, 'message': _kexecRefuz(PM, st)}
	ok, text = PM.kexecActualizeaza()
	return {'result': bool(ok), 'message': text}


def kexecInstaleaza(sesiune, PM=None, Standby=None, fabrica_ceas=None, A=None, SystemInfo=None):
	"""Pe firul enigma2: verificarile si scrierea (o secunda sau doua), apoi repornirea dupa DUPA_MS."""
	if PM is None:
		SI = _si(SystemInfo)
		if SI.get("HdsMultibootCitire") or SI.get("HdsMultibootEroare"):
			return {"result": False, "message": _faraMultiboot(SI)}
	PM = _pm(PM)
	if sesiune is None:
		return {"result": False, "message": _faraSesiune()}
	st = PM.kexecStare()
	if not st["aratat"]:   # poarta KXH, ca in kexecPachet: nimic scris
		return {"result": False, "message": _kexecRefuz(PM, st)}
	ok, text = PM.kexecInstaleaza()
	if not ok:
		return {"result": False, "message": text}
	S = _standby(Standby)

	def acum():
		sesiune.open(S.TryQuitMainloop, 2)

	_a(A).programeaza(acum, DUPA_MS, fabrica_ceas, nume="kexec")
	return {"result": True, "message": text}


def kexecDezinstaleaza(PM=None):
    PM=_pm(PM)
    if not PM.kexecDezinstalabil():
        return {"result":False,"message":_t(PM.KEXEC_SCOATE_REFUZ)}
    ok,text=PM.kexecDezinstaleaza()
    return {"result":ok,"message":text}


def stareAuto(O=None, config=None, SystemInfo=None):
	"""Oprirea automata (0.7.7, OSD) pentru starea paginii; None cand modulul lipseste."""
	try:
		return _o(O).stare(_config(config), _si(SystemInfo))
	except Exception as eroare:
		_mc().jurnal("alimentare: oprirea automata: %r" % eroare)
		return None


def textOprire(argumente=None, config=None, configfile=None):
	config = _config(config)
	if argumente is not None:
		valoare = argumente.get('valoare')
		if valoare not in ('0', '1'):
			return {'result': False, 'message': _t(N_('Unknown value.'))}
		from Components import HdsStandbyTv
		HdsStandbyTv.initConfig()
		e = config.hds_standby.text_oprire_pana_iesire
		e.value = valoare == '1'
		e.save()
		if configfile is None:
			from Components.config import configfile
		configfile.save()
	try:
		valoare = bool(config.hds_standby.text_oprire_pana_iesire.value)
	except AttributeError:
		valoare = False
	return {'result': True, 'valoare': valoare}


def stare(A=None, sesiune=None, config=None, SystemInfo=None, Standby=None, job_manager=None, O=None):
	"""Pentru GET /api/power."""
	A = _a(A)
	SI = _si(SystemInfo)
	S = _standby(Standby)
	config = _config(config)
	receptor = A.stareReceptor(sesiune, Standby=S, job_manager=job_manager)
	s = None
	nav = getattr(sesiune, "nav", None)
	if nav is not None:
		s = A.stareSomn(nav, config)
		s["text_actiune"] = A.textActiune(s["actiune"], SI)
		try:
			s["minute_canal"] = A.minuteCanal(nav)
		except Exception as eroare:
			_mc().jurnal("alimentare: timpul canalului: %r" % eroare)
			s["minute_canal"] = None
	minim, maxim = A.limiteMinute(config)
	return {
		"result": True,
		"sesiune": sesiune is not None,
		"text_oprire": textOprire(config=config)['valoare'],
		"pornire_in_curs": bool(SI.get("HdsMultibootCitire")),
		"pornire_eroare": _faraMultiboot(SI) if SI.get("HdsMultibootEroare") else "",
		"receptor": receptor,
		"somn": s,
		"actiuni_somn": A.alegeriActiune(config, SI),
		"minute_min": minim,
		"minute_max": maxim,
		"durate_uzuale": list(A.DURATE_UZUALE),
		"carduri": [{"ce": c, "vizibil": _cardVizibil(c, SI)} for c in CARDURI],
		"auto": stareAuto(O, config, SI),
	}


def auto(argumente, O=None, A=None, sesiune=None, config=None, SystemInfo=None, Standby=None, job_manager=None,
		configfile=None):
	"""POST /api/power-auto: ca randurile opririi automate din ecranul Sleep Timer (salvate pe loc). O valoare
	straina nu schimba nimic."""
	O = _o(O)
	minute = argumente.get("minute")
	fel = argumente.get("fel")
	if minute is None and fel is None:
		mesaj, rezultat = _t("Se alege cu minute= sau fel=."), False
	else:
		try:
			O.seteaza(minute, fel, _config(config), configfile)
			mesaj, rezultat = O.descriere(_config(config), _si(SystemInfo)), True
		except ValueError as eroare:
			mesaj, rezultat = str(eroare), False
	rez = stare(A, sesiune, config, SystemInfo, Standby, job_manager, O)
	rez.update(result=rezultat, message=mesaj)
	return rez


def somn(argumente, A=None, sesiune=None, config=None, SystemInfo=None, Standby=None, job_manager=None,
		configfile=None):
	"""POST /api/power-sleep: ca OK pe ecranul opririi programate. O valoare straina nu schimba nimic."""
	A = _a(A)
	config = _config(config)

	def cu_stare(rezultat, mesaj):
		rez = stare(A, sesiune, config, SystemInfo, Standby, job_manager)
		rez.update(result=rezultat, message=mesaj)
		return rez

	fapta = argumente.get("fapta", "")
	if fapta not in ("porneste", "opreste"):
		return cu_stare(False, _t("Se alege cu fapta=porneste sau fapta=opreste."))
	nav = getattr(sesiune, "nav", None)
	if nav is None:
		return {"result": False, "message": _faraSesiune()}
	if fapta == "opreste":
		A.opreste(nav)
		return cu_stare(True, _t("The sleep timer has been disabled."))
	c = A.initConfig(config)
	minim, maxim = A.limiteMinute(config)
	durata = argumente.get("durata", "")
	if durata not in ("", "emisiune"):
		return cu_stare(False, _t("Durata aleasă nu este disponibilă."))
	if durata == "emisiune":
		try:
			minute = A.minuteCanal(nav)
		except Exception:
			minute = None
		if minute is None:
			return cu_stare(False, _t("Nu se poate afla sfârșitul emisiunii sau al filmului. Alege o durată."))
	else:
		minute = A.minuteValide(argumente.get("minute", ""), config)
	if minute is None or minute < minim or minute > maxim:
		return cu_stare(False, _t("Minutele se scriu ca număr întreg, de la %d la %d.") % (minim, maxim))
	actiune = argumente.get("actiune")
	if actiune is not None:
		gasita = [v for v in c.action.choices if str(v) == actiune]
		if not gasita:
			return cu_stare(False, _t("Acțiunea aleasă nu e una dintre cele de pe televizor."))
		actiune = gasita[0]
	intreaba = argumente.get("intreaba")
	if intreaba is not None and intreaba not in ("0", "1"):
		return cu_stare(False, _t("Se alege cu intreaba=1 sau intreaba=0."))
	# ca tastele verde si galben ale ecranului (valoarea pusa -> notificatorii), apoi ca OK (save, temporizatorul)
	if actiune is not None and c.action.value != actiune:
		c.action.value = actiune
	if intreaba is not None and bool(c.ask.value) != (intreaba == "1"):
		c.ask.value = intreaba == "1"
	A.porneste(nav, minute, config)
	_mc().salveazaSetari(configfile)
	return cu_stare(True, _t("The sleep timer has been activated."))


def _intrebare(ce):
	"""Intrebarea de pe televizor (TryQuitMainloop) pentru fiecare actiune; standby-ul nu are una pe televizor."""
	if ce == "dupa-inregistrare":
		return _t("Oprește la sfârșitul înregistrării")
	if ce == "anuleaza-dupa-inregistrare":
		return _t("Anulează oprirea după înregistrare")
	if ce == "standby":
		return _t("Pui receptorul în standby acum?")
	if ce == "oprire":
		return _t("Really shutdown now?")
	if ce == "receptor":
		return _t("Really reboot now?")
	return _t("Really restart now?")


def _buton(ce):
	if ce in ("dupa-inregistrare", "anuleaza-dupa-inregistrare"):
		return _t("Yes")
	if ce == "standby":
		return _t("Da, pune în standby")
	if ce == "oprire":
		# alt text decat la oprirea swap-ului (disc_web): in unele limbi verbul difera (es apagar, it spegni)
		return _t("Da, oprește receptorul")
	return _t("Da, repornește")


def _detalii(ce, r):
	"""Ce trebuie stiut inainte de Da: inregistrarile, lucrarile, intrebarea care urmeaza pe televizor."""
	d = []
	if r.get("inregistrari"):
		d.append(_t("Înregistrări în curs: %d.") % r["inregistrari"])
	if r.get("curand"):
		d.append(_t("O înregistrare începe în mai puțin de 6 minute."))
	if r.get("lucrari"):
		d.append(_t("Lucrări în fundal: %d.") % r["lucrari"])
	if ce == "standby":
		if r.get("inregistrari") or r.get("curand"):
			d.append(_t("Înregistrările continuă și în standby."))
		return d
	if r.get("va_intreba"):
		d.append(_t("Pe televizor apare apoi aceeași întrebare: se face numai după ce răspunzi Da acolo sau, la o "
			"înregistrare, singur, după ce se termină."))
		if r.get("standby"):
			d.append(_t("Receptorul e în standby, deci întrebarea de pe televizor nu se vede până nu îl pornești."))
	if ce == "oprire":
		d.append(_t("Receptorul se pornește din nou din butonul de pornire al telecomenzii."))
	elif ce in ("interfata", "receptor"):
		d.append(_t("Pagina se reîncarcă singură când receptorul răspunde din nou."))
	return d


def _dupa(ce, intreaba, imagine=""):
	if intreaba:
		return _t("Pe televizor se cere o confirmare: o înregistrare e în curs sau începe curând, sau lucrează ceva în "
			"fundal. Se face numai dacă răspunzi Da acolo.")
	if ce == "standby":
		return _t("Receptorul trece în standby.")
	if ce == "interfata":
		return _t("Interfața se repornește. Pagina se reîncarcă singură în câteva secunde.")
	if ce == "receptor":
		return _t("Receptorul se repornește. Pagina se reîncarcă singură când răspunde din nou.")
	if ce == "flash":
		return _t("Receptorul repornește în imaginea %s. Interfața web de aici răspunde din nou când pornești înapoi "
			"imaginea HD Satelit.") % imagine
	return _t("Receptorul se oprește.")


def fa(argumente, A=None, sesiune=None, SystemInfo=None, Standby=None, job_manager=None, fabrica_ceas=None, PM=None,
		rezultat=None):
	"""POST /api/power-execute: standby, repornirile si oprirea, in doi pasi. Refuzul pentru ?token= il da resursa."""
	A = _a(A)
	SI = _si(SystemInfo)
	MC = _mc()
	ce = argumente.get("ce", "")
	if ce == "flash":
		return _faImagine(argumente, PM, sesiune, SI, Standby, job_manager, fabrica_ceas, A, rezultat)
	if ce not in A.CHEI + ("dupa-inregistrare", "anuleaza-dupa-inregistrare"):
		return {"result": False, "message": _t("Acțiune necunoscută.")}
	pas = argumente.get("pas", "")
	if pas == "renunta":
		MC.uita(CONFIRMARE, ce)
		return {"result": True, "message": _t("Nu s-a făcut nimic.")}
	if sesiune is None:
		return {"result": False, "message": _faraSesiune()}
	S = _standby(Standby)
	if ce == "standby" and S.inStandby is not None:
		MC.uita(CONFIRMARE, ce)
		return {"result": False, "message": _t("Receptorul este deja în standby.")}
	if ce != "standby" and getattr(S, "inTryQuitMainloop", False):
		MC.uita(CONFIRMARE, ce)
		return {"result": False, "message": _t("Pe televizor așteaptă deja o întrebare de oprire sau de repornire. "
			"Răspunde acolo.")}
	if pas == "intreaba":
		r = A.stareReceptor(sesiune, Standby=S, job_manager=job_manager)
		return MC.raspunsIntrebare(CONFIRMARE, ce, _intrebare(ce), _buton(ce), _detalii(ce, r))
	if not MC.verifica(CONFIRMARE, ce, argumente.get("cod", "")):
		return MC.codGresit()
	if ce == "dupa-inregistrare":
		bun = A.opresteDupaInregistrare(sesiune, Standby=S, fabrica_ceas=fabrica_ceas)
		return {"result": bun, "ce": ce, "message": _t("Oprește la sfârșitul înregistrării") if bun else _t("Nicio înregistrare în curs.")}
	if ce == "anuleaza-dupa-inregistrare":
		A.anuleazaOprireaDupaInregistrare()
		return {"result": True, "ce": ce, "message": _t("Anulează oprirea după înregistrare")}
	intreaba = ce != "standby" and A.vaIntreba(sesiune)
	A.deschide(sesiune, ce, dupa_ms=DUPA_MS, Standby=Standby, fabrica_ceas=fabrica_ceas)
	return {"result": True, "ce": ce, "intreaba": bool(intreaba), "message": _dupa(ce, intreaba)}


def rute(baza, resource, A=None, sesiune=None, config=None, SystemInfo=None, Standby=None, job_manager=None,
		fabrica_ceas=None, configfile=None, PM=None):
	"""({nume: resursa de sub /api}, {nume: resursa paginii}). `baza` e HdsJsonResource din plugin.py; `sesiune` e o
	functie care intoarce sesiunea enigma2 (implicit cea tinuta de plugin.py)."""
	MC = _mc()

	def _ses():
		try:
			return sesiune() if sesiune is not None else MC.sesiune()
		except Exception:
			return None

	class StareResource(baza):
		"""GET /api/power: numai citire."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(A, _ses(), config, SystemInfo, Standby, job_manager))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SomnResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				arg = MC.argumente(request, CHEI_SOMN, 16)
				return self._raspunde(request, somn(arg, A, _ses(), config, SystemInfo, Standby, job_manager,
					configfile))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class AutoResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				arg = MC.argumente(request, CHEI_AUTO, 16)
				return self._raspunde(request, auto(arg, None, A, _ses(), config, SystemInfo, Standby, job_manager,
					configfile))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class TextOprireResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				arg = MC.argumente(request, ('valoare',), 1)
				return self._raspunde(request, textOprire(arg, config, configfile))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class FaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			refuz = MC.numaiBrowser(request)
			if refuz:
				return self._eroare(request, refuz, 403)
			try:
				arg = MC.argumente(request, CHEI_FA, 40)
				if arg.get("ce") == "flash" and arg.get("pas") != "renunta":
					def continua(SI):
						from twisted.web.server import NOT_DONE_YET
						plecat = [False]
						if hasattr(request, "notifyFinish"):
							request.notifyFinish().addErrback(lambda _e: plecat.__setitem__(0, True))
						def gata(rez):
							if not plecat[0] and not getattr(request, "finished", False):
								request.write(self._raspunde(request, rez))
								request.finish()
						rez = fa(arg, A, _ses(), SI, Standby, job_manager, fabrica_ceas, PM, rezultat=gata)
						return NOT_DONE_YET if rez is None else self._raspunde(request, rez)
					return _dupaPornire(self, request, continua, SystemInfo, fabrica_ceas)
				return self._raspunde(request, fa(arg, A, _ses(), SystemInfo, Standby, job_manager, fabrica_ceas, PM))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # cu ?token= refuzat; din browser poarta cere POST

	class ImaginiResource(baza):
		"""GET /api/startup-multiple: numai citire, pe un fir separat (monteaza partitii numai pentru citit, pentru o clipa).
		Cat merge o citire, o alta cerere primeste "in_curs" si pagina intreaba din nou."""

		def render_GET(self, request):
			try:
				SI = dict(_si(SystemInfo))
				if SI.get("HdsMultibootCitire") or not SI.get("HdsMultiboot"):
					return self._raspunde(request, imagini(PM, SI))
				# setarea "Ascunde locurile fara disc" se defineste aici, pe firul enigma2, nu pe firul citirii (AS561)
				setare = getattr(_pm(PM), "setareAscundeFaraDisc", None)
				if callable(setare):
					try:
						setare()
					except Exception as e:
						print("[alimentare_web] setarea locurilor fara disc: %r" % (e,))
				if _citireImagini[0]:
					return self._raspunde(request, {"result": True, "in_curs": True, "locuri": [], "randuri": [],
						"nota": _t(_pm(PM).CAUT)})
				return MC.peFir(request, lambda: imagini(PM, SI), _citireImagini, TIMP_FIR_IMAGINI_S,
					fabrica_ceas)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class FaraDiscResource(baza):
		"""POST /api/startup-multiple-setare?ascunde_fara_disc=0|1 (AS561, RPA0612A)."""
		schimbaCeva = True

		def render_POST(self, request):
			try:
				arg = MC.argumente(request, CHEI_FARA_DISC, 1)
				return self._raspunde(request, faraDisc(arg, PM, SystemInfo))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class KexecResource(baza):
		"""GET /api/startup-multiple-kexec: numai citire."""

		def render_GET(self, request):
			try:
				SI = dict(_si(SystemInfo))
				return MC.peFir(request, lambda: kexec(PM, SI), [False], TIMP_FIR_IMAGINI_S, fabrica_ceas)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class KexecFaResource(baza):
		"""POST ce=pachet (pe un fir) sau ce=instaleaza (pe firul enigma2), numai din browser."""
		schimbaCeva = True

		def render_POST(self, request):
			refuz = MC.numaiBrowser(request)
			if refuz:
				return self._eroare(request, refuz, 403)
			try:
				ce = MC.argumente(request, CHEI_KEXEC, 16).get("ce", "")
				if ce == "pachet":
					return _dupaPornire(self, request, lambda SI: MC.peFir(request, lambda: kexecPachet(PM,
						SystemInfo=SI), _descarcareKexec, TIMP_FIR_KEXEC_S, fabrica_ceas), SystemInfo, fabrica_ceas)
				if ce == "dezinstaleaza":
					return _dupaPornire(self,request,lambda SI: MC.peFir(request,lambda: kexecDezinstaleaza(PM),_descarcareKexec,TIMP_FIR_KEXEC_S,fabrica_ceas),SystemInfo,fabrica_ceas)
				if ce == "instaleaza":
					def scrie(SI):
						if _pm(PM).kexecStare().get('actualizare'):
							return MC.peFir(request, lambda: kexecActualizare(PM), _descarcareKexec,
								TIMP_FIR_KEXEC_S, fabrica_ceas)
						return self._raspunde(request, kexecInstaleaza(_ses(), PM, Standby, fabrica_ceas, A, SI))
					return _dupaPornire(self, request, scrie, SystemInfo, fabrica_ceas)
				return self._eroare(request, _t("Eroare pe receptor: %s") % ce, 400)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # cu ?token= refuzat; din browser poarta cere POST

	class StickResource(baza):
		"""GET /api/startup-stick: numai citire, pe un fir (monteaza partitiile stickului)."""

		def render_GET(self, request):
			try:
				SI = dict(_si(SystemInfo, porneste=False))
				if _citireStick[0]:
					return self._raspunde(request, {"result": True, "in_curs": True, "locuri": [], "randuri": []})
				return MC.peFir(request, lambda: stick(None, SI), _citireStick, TIMP_FIR_IMAGINI_S, fabrica_ceas)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class StickFaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				arg = MC.argumente(request, CHEI_STICK, 400)
				if arg.get("ce") == "descopera":
					SI = dict(_si(SystemInfo, porneste=False))
					if _citireStick[0]:
						return self._raspunde(request, {"result": True, "in_curs": True})
					return MC.peFir(request, lambda: stick(None, SI, True), _citireStick, TIMP_FIR_IMAGINI_S, fabrica_ceas)
				return self._raspunde(request, stickFa(arg, _ses(), None, Standby, fabrica_ceas, SystemInfo))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			ps = _ps()
			if getattr(ps, "BOOTOPTIONS", False) or "descopera" in vars(ps):
				return self._eroare(request, _t("Acțiune necunoscută."), 405)
			return self.render_POST(request)

	class PaginaResource(resource.Resource):
		"""GET /power: pagina Standby si repornire."""
		isLeaf = True

		def render_GET(self, request):
			return MC.pagina(request, pagina_text)

	api = {
		b"power": StareResource(),
		b"power-sleep": SomnResource(),
		b"power-auto": AutoResource(),
		b"power-shutdown-text": TextOprireResource(),
		b"power-execute": FaResource(),
		b"startup-multiple": ImaginiResource(),
		b"startup-multiple-setare": FaraDiscResource(),
		b"startup-multiple-kexec": KexecResource(),
		b"startup-multiple-kexec-execute": KexecFaResource(),
		b"startup-stick": StickResource(),
		b"startup-stick-execute": StickFaResource(),
	}
	return api, {b"power": PaginaResource()}


def pagina_text(stil, config_pagina):
	MC = _mc()
	inlocuiri = {"__DRUM_MENIU__": MC.drumHtml("standby_restart_list")}
	inlocuiri["__SCURT_TV__"] = scurtTv()
	for card, intrare in INTRARI.items():
		inlocuiri["__DRUM_%s__" % card.upper()] = MC.drumHtml(intrare)
	return MC.sablon(_traducePagina(PAGINA), stil, config_pagina, inlocuiri)


def scurtTv():
	try:
		from Components.config import config
		if config.usage.hds_standby_scurt.value:
			from html import escape
			return '<p><a href="/settings?id=hds_standby_tv">%s</a></p>' % escape(_t('Standby și televizorul'))
	except (ImportError, AttributeError):
		pass
	return ''


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Standby și repornire</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  .rand input[type=number]{width:100%;}
</style>
</head>
<body>
<main>
<h1>Standby și repornire</h1>
__SCURT_TV__
<p class="mesaj" id="incarcare">Se citește starea...</p>
<div id="continut" class="ascuns">
  <section class="card" id="cardStare">
	<label><input type="checkbox" id="textOprire"> Keep the shutdown message until the interface exits</label>
    <h2>Receptorul acum</h2>
    <div class="status-linie"><span>Starea</span><span id="stStare">-</span></div>
    <div class="status-linie"><span>Înregistrări în curs</span><span id="stInregistrari">-</span></div>
    <div class="status-linie"><span>Următoarea înregistrare</span><span id="stUrmatoarea">-</span></div>
    <div class="status-linie"><span>Lucrări în fundal</span><span id="stLucrari">-</span></div>
    <div class="status-linie"><span>Oprire programată</span><span id="stSomn">-</span></div>
  </section>
  <p class="mesaj" id="mesaj" role="status" aria-live="polite"></p>
  <div id="confirmare" class="card ascuns"></div>
  <div id="carduri">
    <section class="card" id="card-somn">
      <h2>Oprire programată</h2>
      <div class="status-linie"><span>Starea temporizatorului</span><span id="somnStare">-</span></div>
      <div class="butoane">
        <button type="button" data-minute="30">30 minute</button>
        <button type="button" data-minute="60">60 minute</button>
        <button type="button" data-minute="90">90 minute</button>
        <button type="button" id="somnCanal">Până la sfârșitul emisiunii (+2 min)</button>
      </div>
      <p class="nota" id="somnCanalNota"></p>
      <div class="rand">
        <label for="minute">Durată proprie (minute)</label>
        <input type="number" id="minute" min="1" step="1" inputmode="numeric">
      </div>
      <div class="rand">
        <label for="actiune">Acțiunea temporizatorului de oprire</label>
        <select id="actiune"></select>
      </div>
      <div class="rand">
        <label for="intreaba">Întreabă înainte de oprire</label>
        <select id="intreaba"><option value="1">Da</option><option value="0">Nu</option></select>
      </div>
      <div class="butoane">
        <button type="button" class="principal" id="somnPorneste">Activează durata proprie</button>
        <button type="button" id="somnOpreste">Dezactivare temporizator</button>
      </div>
      <p class="nota" id="somnNota">Duratele se activează direct, cu tipul opririi și întrebarea alese în pagină. Până la sfârșitul emisiunii folosește timpul emisiunii sau al filmului de acum, plus două minute. Ultima durată activată rămâne propunerea de data viitoare. Pe televizor: __DRUM_SOMN__.</p>
      <div class="status-linie"><span>Oprire automată</span><span id="autoStare">-</span></div>
      <div class="rand">
        <label for="autoMinute">Oprire automată fără taste</label>
        <select id="autoMinute"></select>
      </div>
      <div class="rand" id="autoFelRand">
        <label for="autoFel">Felul opririi automate</label>
        <select id="autoFel"></select>
      </div>
      <p class="nota">Aleasă o singură dată: după atâta timp fără nicio tastă, receptorul trece singur în standby sau se oprește. Înainte apare pe televizor o numărătoare de 60 de secunde; orice tastă o oprește. Nu se oprește cât se înregistrează sau se instalează ceva. Din standby, oprirea completă se face fără întrebare. Se salvează pe loc.</p>
    </section>
    <section class="card" id="card-standby">
      <h2>Standby</h2>
      <p class="nota">Ecranul se stinge și canalul se oprește; înregistrările continuă. Receptorul se pornește din telecomandă. Pe televizor: __DRUM_STANDBY__.</p>
      <div class="butoane"><button type="button" data-fa="standby">Standby</button></div>
    </section>
    <section class="card" id="card-interfata">
      <h2>Repornește interfața</h2>
      <p class="nota">Repornește numai programul receptorului (interfața); canalul revine după câteva secunde. Pe televizor: __DRUM_INTERFATA__.</p>
      <div class="butoane"><button type="button" class="rosu" data-fa="interfata">Repornește interfața</button></div>
    </section>
    <section class="card" id="card-receptor">
      <h2>Repornește receptorul</h2>
      <p class="nota">Repornește tot receptorul; durează mai mult decât repornirea interfeței. Pe televizor: __DRUM_RECEPTOR__.</p>
      <div class="butoane"><button type="button" class="rosu" data-fa="receptor">Repornește receptorul</button></div>
    </section>
    <section class="card ascuns" id="card-flash">
      <h2 id="imaginiTitlu">Repornește în altă imagine</h2>
      <p class="nota" id="imaginiNota">Caut imaginile instalate...</p>
      <div class="rand ascuns" id="imaginiFiltru"><label for="imaginiCauta">Caută după nume sau numărul locului</label><input id="imaginiCauta" type="search"></div>
      <div id="imaginiLista"></div>
      <div class="rand ascuns" id="imaginiFaraDiscRand">
        <label for="imaginiFaraDisc">Ascunde locurile fără disc</label>
        <select id="imaginiFaraDisc"><option value="0">Nu</option><option value="1">Da</option></select>
      </div>
      <p class="nota" id="imaginiRepornire">Receptorul repornește în imaginea aleasă, din memoria lui sau de pe card ori stick. Pe receptor: __DRUM_FLASH__.</p>
    </section>
    <section class="card ascuns" id="card-stick">
      <h2>Imagini pe stick</h2>
      <p class="nota" id="stickNota">Caut imaginile de pe stick...</p>
      <div class="rand ascuns" id="stickFiltru"><label for="stickCauta">Caută după nume sau numărul locului</label><input id="stickCauta" type="search"></div>
      <div id="stickLista"></div>
      <p class="nota" id="stickLucrare" role="status" aria-live="polite"></p>
      <div id="stickInstalare" class="ascuns">
        <div class="rand ascuns" id="stickTintaRand"><label for="stickTinta">Slotul extern și dispozitivul</label><select id="stickTinta"></select></div>
        <div class="rand">
          <label for="stickSursa">Pune o imagine într-un loc liber</label>
          <select id="stickSursa"><option value="feed">Din feedul HD Satelit</option><option value="zip">Dintr-o arhivă de pe stick</option><option value="adresa">De la o adresă de pe internet</option></select>
        </div>
        <div class="rand ascuns" id="stickZipRand"><label for="stickZip">Arhiva</label><select id="stickZip"></select></div>
        <div class="rand ascuns" id="stickAdresaRand"><label for="stickAdresa">Adresa arhivei .zip</label><input type="text" id="stickAdresa"></div>
        <div class="rand">
          <label for="stickSetari">Setările</label>
          <select id="stickSetari"><option value="1">Cu setările mele (canale, rețea, Wi-Fi, chei, pluginuri)</option><option value="0">Curată, fără setările mele</option></select>
        </div>
        <div class="butoane"><button type="button" class="principal" id="stickPune">Pune imaginea</button></div>
      </div>
      <div class="rand" id="stickPregatireRand">
        <label for="stickDisc">Pregătește stickul (șterge tot de pe el)</label>
        <select id="stickDisc"></select>
      </div>
      <div class="butoane"><button type="button" class="rosu" id="stickPregateste">Pregătește stickul</button></div>
      <p class="nota" id="stickMod">Setarea ca implicită repornește receptorul în imaginea aleasă. Dacă o pornești o singură dată, apoi revine imaginea implicită. Pe receptor: __DRUM_STICK__.</p>
    </section>
    <section class="card ascuns" id="card-kexec">
      <h2>Pornire multiplă Vu+ (Kexec)</h2>
      <p class="nota" id="kexecNota">Se citește starea...</p>
      <div class="butoane"><button type="button" class="rosu ascuns" id="kexecInstaleaza">Instalează</button><button type="button" class="rosu ascuns" id="kexecDezinstaleaza"></button></div>
      <p class="nota">Pe televizor: __DRUM_KEXEC__.</p>
    </section>
    <section class="card" id="card-oprire">
      <h2>Oprire completă</h2>
      <p class="nota">Receptorul se oprește de tot și se pornește din nou din butonul de pornire al telecomenzii. Pe televizor: __DRUM_OPRIRE__.</p>
      <div class="butoane"><button type="button" class="rosu" data-fa="oprire">Oprire completă</button></div>
      <p class="nota" id="oprireDupaStare"></p>
      <div class="butoane"><button type="button" id="oprireDupa" data-fa="dupa-inregistrare">Oprește la sfârșitul înregistrării</button><button type="button" id="oprireDupaAnuleaza" data-fa="anuleaza-dupa-inregistrare">Anulează oprirea după înregistrare</button></div>
    </section>
  </div>
  <p class="nota">Aceleași setări sunt pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>__SCRIPT_COMUN__
var D = null, minuteAtinse = false, asteapta = false;
function ora(t){
  if(!t){ return ""; }
  return new Date(t * 1000).toLocaleString("ro-RO", {weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"});
}
function scrie(id, text){ $(id).textContent = text; }
function textSomn(s){
  if(!s){ return "-"; }
  if(!s.activ){ return "Dezactivat"; }
  return "Activat: " + s.text_actiune + " peste " + s.minute + " min" + (s.ora ? " (" + ora(s.ora) + ")" : "");
}
function arata(d){
  D = d;
	$("textOprire").checked = !!d.text_oprire;
  var r = d.receptor || {};
  scrie("stStare", r.standby ? "În standby" : "Pornit");
  scrie("stInregistrari", String(r.inregistrari || 0));
  $("oprireDupa").disabled = !r.inregistrari || !!r.oprire_dupa_inregistrare;
  $("oprireDupaAnuleaza").disabled = !r.oprire_dupa_inregistrare;
  scrie("oprireDupaStare", r.oprire_dupa_inregistrare ? "Oprește la sfârșitul înregistrării" : "");
  scrie("stUrmatoarea", r.urmatoarea ? ora(r.urmatoarea) : "Niciuna");
  scrie("stLucrari", String(r.lucrari || 0));
  scrie("stSomn", d.somn ? textSomn(d.somn) : "-");
  arataAuto(d.auto);
  var s = d.somn;
  ["somnPorneste", "somnOpreste", "minute", "actiune", "intreaba"].forEach(function(id){ $(id).disabled = !s; });
  Array.prototype.forEach.call(document.querySelectorAll("button[data-minute]"), function(b){ b.disabled = !s; });
  $("minute").min = String(d.minute_min || 1);
  $("minute").max = String(d.minute_max || 9999);
  if(s){
    scrie("somnStare", s.activ ? "Activat" : "Dezactivat");
    if(document.activeElement !== $("actiune")){
      var a = $("actiune"); a.textContent = "";
      (d.actiuni_somn || []).forEach(function(x){ var o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; a.appendChild(o); });
      a.value = s.actiune;
    }
    if(document.activeElement !== $("intreaba")){ $("intreaba").value = s.intreaba ? "1" : "0"; }
    if(!minuteAtinse && document.activeElement !== $("minute")){ $("minute").value = String(s.activ ? s.minute : s.minute_propuse); }
    $("somnCanal").disabled = s.minute_canal === null || s.minute_canal === undefined;
    scrie("somnCanalNota", $("somnCanal").disabled ? "Nu se poate afla sfârșitul emisiunii sau al filmului. Alege o durată." : "");
  } else {
    scrie("somnStare", "Se poate pune după pornirea completă a receptorului.");
    $("somnCanal").disabled = true;
  }
  (d.carduri || []).forEach(function(c){ var e = $("card-" + c.ce); if(e){ e.classList.toggle("ascuns", !c.vizibil); } });
  if(!imaginiCitite && !$("card-flash").classList.contains("ascuns")){ citesteImagini(); }
  if(!kexecCitit && !$("card-kexec").classList.contains("ascuns")){ citesteKexec(); }
  if(!stickCitit && !$("card-stick").classList.contains("ascuns")){ citesteStick(); }
  var b = document.querySelector("button[data-fa=standby]"); if(b){ b.disabled = !!r.standby; }
}
$("textOprire").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("valoare", this.checked ? "1" : "0");
  cerere("/api/power-shutdown-text", "POST", q).then(function(d){
    if(d.result){ $("textOprire").checked = !!d.valoare; }
    else { mesaj(d.message || "The setting could not be saved.", true); citeste(); }
  }).catch(function(){ mesaj("The setting could not be saved.", true); citeste(); });
});
function umple(id, alegeri, valoare){
  var e = $(id);
  if(document.activeElement === e){ return; }
  e.textContent = "";
  (alegeri || []).forEach(function(x){ var o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; e.appendChild(o); });
  e.value = String(valoare);
}
function arataAuto(a){
  ["autoMinute", "autoFel"].forEach(function(id){ $(id).disabled = !a; });
  if(!a){ scrie("autoStare", "-"); return; }
  scrie("autoStare", a.text);
  umple("autoMinute", a.alegeri_minute, a.minute);
  umple("autoFel", a.alegeri_fel, a.fel);
  $("autoFelRand").classList.toggle("ascuns", !a.minute);
}
function auto(nume){
  var q = new URLSearchParams(); q.set(nume, $(nume === "minute" ? "autoMinute" : "autoFel").value);
  mesaj("Se trimite...");
  cerere("/api/power-auto", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.receptor){ arata(d); }
  }).catch(nimicNuRaspunde);
}
var imaginiCitite = false;
var imaginiTitluInitial = $("imaginiTitlu").textContent;
function filtruImagini(id, rows){
  var input = $(id+"Cauta"), list = $(id+"Lista");
  var items = list.querySelectorAll(".status-linie");
  $(id+"Filtru").classList.toggle("ascuns", rows.length < 2);
  if(rows.length < 2){ input.value = ""; }
  input.oninput = function(){
    var q = input.value.trim().toLowerCase();
    var exact = rows.some(function(x){ return String(x.loc) === q; });
    rows.forEach(function(x,i){
      var match = exact ? String(x.loc) === q : (x.imagine || "").toLowerCase().indexOf(q) >= 0;
      items[i].classList.toggle("ascuns", !match);
    });
  };
  input.oninput();
}
function citesteImagini(){
  imaginiCitite = true;
  cerere("/api/startup-multiple").then(function(d){
    var l = $("imaginiLista"); l.textContent = "";
    var ba = d.schema === "barryallen";
    $("imaginiTitlu").textContent = ba ? d.titlu : imaginiTitluInitial;
    $("imaginiRepornire").classList.toggle("ascuns", ba);
    $("imaginiNota").textContent = d.result ? d.nota : (d.message || "");
    if(d.result && d.compatibilitate){ $("imaginiNota").textContent = d.compatibilitate + " " + $("imaginiNota").textContent; }
    // o citire e deja in curs: mai intreb peste o clipa; cu mai multe discuri puse, lista se reface la urmatoarea citire a paginii
    if(d.in_curs){ setTimeout(citesteImagini, 1500); return; }
    if(d.mai_multe_discuri || ba){ imaginiCitite = false; }
    // AS561: "Ascunde locurile fara disc", ca GALBEN pe televizor (numai cand componenta o are)
    if(d.result && typeof d.ascunde_fara_disc === "boolean"){
      $("imaginiFaraDisc").value = d.ascunde_fara_disc ? "1" : "0";
      $("imaginiFaraDiscRand").classList.remove("ascuns");
    }
    (d.locuri || []).forEach(function(x, i){
      var r = document.createElement("div"); r.className = "status-linie";
      var s = document.createElement("span"); s.textContent = (d.randuri || [])[i] || x.imagine; r.appendChild(s);
      if(x.alegere || x.pastreaza || x.pregatire){
        var b = document.createElement("button"); b.type = "button"; b.className = "rosu"; b.textContent = x.buton || (x.pastreaza ? "Keep this image selected" : "Pornește");
        b.addEventListener("click", function(){ faImagine(x.loc); }); r.appendChild(b);
      }
      l.appendChild(r);
    });
    filtruImagini("imagini", d.locuri || []);
    if(d.incarcator){
      // BLD5: one start in the maker's bootloader, as the last row on the TV
      var ri = document.createElement("div"); ri.className = "status-linie";
      var si = document.createElement("span"); si.textContent = d.incarcator.rand; ri.appendChild(si);
      var bi = document.createElement("button"); bi.type = "button"; bi.className = "rosu"; bi.textContent = "Pornește";
      bi.addEventListener("click", function(){ faImagine(d.incarcator.loc); }); ri.appendChild(bi);
      l.appendChild(ri);
    }
  }).catch(function(){ $("imaginiNota").textContent = "Receptorul nu a putut citi starea."; });
}
function faraDisc(){
  var q = new URLSearchParams(); q.set("ascunde_fara_disc", $("imaginiFaraDisc").value);
  $("imaginiFaraDisc").disabled = true;
  cerere("/api/startup-multiple-setare", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.result){ citesteImagini(); }
  }).catch(nimicNuRaspunde).finally(function(){ $("imaginiFaraDisc").disabled = false; });
}
var kexecCitit = false, kexecIntrebare = "", kexecScoateIntrebare = "";
function citesteKexec(){
  kexecCitit = true;
  cerere("/api/startup-multiple-kexec").then(function(d){
    scrie("kexecNota", d.result ? (d.instalabil ? d.despre : d.motiv) : (d.message || ""));
    if(d.in_curs){ setTimeout(citesteKexec, 500); return; }
    kexecIntrebare = d.intrebare || "";
    if(d.buton){ $("kexecInstaleaza").textContent=d.buton; }
    kexecScoateIntrebare=d.scoate_intrebare||"";
    $("kexecDezinstaleaza").textContent=d.scoate_buton||"";
    $("kexecDezinstaleaza").classList.toggle("ascuns",!(d.result && d.dezinstalabil));
    $("kexecInstaleaza").classList.toggle("ascuns", !(d.result && d.instalabil));
  }).catch(function(){ scrie("kexecNota", "Receptorul nu a putut citi starea."); });
}
function instaleazaKexec(){
  if(!window.confirm(kexecIntrebare)){ return; }
  $("kexecInstaleaza").disabled = true;
  scrie("kexecNota", "Descarc fișierele pornirii multiple...");
  var q = new URLSearchParams(); q.set("ce", "pachet");
  cerere("/api/startup-multiple-kexec-execute", "POST", q).then(function(d){
    if(!d.result){ throw d; }
    scrie("kexecNota", d.message);
    var q2 = new URLSearchParams(); q2.set("ce", "instaleaza");
    return cerere("/api/startup-multiple-kexec-execute", "POST", q2);
  }).then(function(d){
    if(!d.result){ throw d; }
    scrie("kexecNota", d.message); asteaptaRevenirea();
  }).catch(function(d){
    $("kexecInstaleaza").disabled = false;
    scrie("kexecNota", (d && d.message) || "Receptorul nu a putut citi starea.");
  });
}
$("kexecInstaleaza").addEventListener("click", instaleazaKexec);
$("kexecDezinstaleaza").addEventListener("click",function(){
  if(!window.confirm(kexecScoateIntrebare)){return;}
  this.disabled=true;var q=new URLSearchParams();q.set("ce","dezinstaleaza");
  cerere("/api/startup-multiple-kexec-execute","POST",q).then(function(d){scrie("kexecNota",d.message||"");if(d.result){$("kexecDezinstaleaza").classList.add("ascuns");}}).catch(function(){scrie("kexecNota","Receptorul nu a putut citi starea.");}).finally(function(){$("kexecDezinstaleaza").disabled=false;});
});
var stickCitit = false, stickDiscuri = [];
function butonStick(r, text, clasa, cb){
  var b = document.createElement("button"); b.type = "button"; b.className = clasa; b.textContent = text;
  b.addEventListener("click", cb); r.appendChild(b);
}
var stickTinte = [], stickBootoptions = false, stickUUID = "";
function confirmaStick(x, once){
  var action = once ? "o_data" : "porneste";
  var question = once ? x.odata : x.intrebare;
  if(!question || !window.confirm(question)){ return; }
  faStick(action, x.loc, {intentia:action, identitate:x.identitate});
}
function citesteStick(){
  stickCitit = true;
  var request = new URLSearchParams(); request.set("ce", "descopera");
  cerere("/api/startup-stick-execute", "POST", request).then(function(d){
    if(d.in_curs){ setTimeout(citesteStick, 1500); return; }
    var l = $("stickLista"); l.textContent = "";
    scrie("stickNota", d.result ? d.nota : (d.message || ""));
    var lu = d.lucrare || {};
    scrie("stickLucrare", lu.text && (lu.lucreaza || lu.gata) ? lu.text : "");
    stickUUID=d.uuid || "";
    $("stickMod").classList.toggle("ascuns", !!d.o_data_numai);
    if(d.o_data_numai){
      var activare = document.createElement("label"); activare.textContent = (d.optiune || "Permite pornirea de pe stick") + " ";
      var alegere = document.createElement("select");
      [["nu","Nu"],["da","Da"]].forEach(function(x){var o=document.createElement("option");o.value=x[0];o.textContent=x[1];alegere.appendChild(o);});
      alegere.value=d.activat?"da":"nu";
      alegere.addEventListener("change",function(){faStick("activare","",{activat:alegere.value});});
      activare.appendChild(alegere); l.appendChild(activare);
    }
    (d.locuri || []).forEach(function(x, i){
      var r = document.createElement("div"); r.className = "status-linie";
      var s = document.createElement("span"); s.textContent = (d.randuri || [])[i] || x.imagine; r.appendChild(s);
      var bs = document.createElement("span");
      if((x.porneste || (x.acum && !x.implicit && d.stick)) && !d.o_data_numai){ butonStick(bs, "Setează ca implicită", "rosu", function(){ confirmaStick(x, false); }); }
      if(x.porneste){ butonStick(bs, "Pornește o singură dată", "", function(){ confirmaStick(x, true); }); }
      if(x.sterge){ butonStick(bs, "Șterge locul", "", function(){ faStick("sterge", x.loc); }); }
      r.appendChild(bs); l.appendChild(r);
    });
    filtruImagini("stick", d.locuri || []);
    stickBootoptions = !!d.bootoptions; stickTinte = d.tinte || [];
    $("stickInstalare").classList.toggle("ascuns", !d.stick && !stickBootoptions);
    $("stickTintaRand").classList.toggle("ascuns", !stickBootoptions);
    var st = $("stickTinta"); st.textContent = "";
    var vide = document.createElement("option"); vide.value = ""; vide.textContent = "Alege explicit slotul extern și dispozitivul pentru instalare."; st.appendChild(vide);
    stickTinte.forEach(function(x, i){var o=document.createElement("option");o.value=String(i);o.textContent=x.nume;st.appendChild(o);});
    Array.from($("stickSursa").options).forEach(function(o){o.disabled=stickBootoptions && o.value!=="zip";});
    if(stickBootoptions){$("stickSursa").value="zip";$("stickSetari").value="0";}
    if(d.o_data_numai){
      $("stickSetari").value="0";
      if((d.zipuri||[]).length && $("stickSursa").value==="feed"){ $("stickSursa").value="zip"; }
    }
    $("stickSetari").disabled=stickBootoptions || !!d.o_data_numai;
    sursaStick();
    var z = $("stickZip"); z.textContent = "";
    (d.zipuri || []).forEach(function(x){ var o = document.createElement("option"); o.value = x.cale; o.textContent = x.nume + " (" + x.marime + ")"; z.appendChild(o); });
    var di = $("stickDisc"); di.textContent = "";
    stickDiscuri = d.discuri || [];
    stickDiscuri.forEach(function(x){ var o = document.createElement("option"); o.value = x.disc; o.textContent = x.disc + " " + x.nume + " (" + x.marime + ")"; di.appendChild(o); });
    $("stickPregatireRand").classList.toggle("ascuns", !stickDiscuri.length);
    $("stickPregateste").classList.toggle("ascuns", !stickDiscuri.length);
    $("stickPregateste").disabled = !d.pe_flash;
    if(lu.lucreaza){ setTimeout(citesteStick, 2000); }
  }).catch(function(){ scrie("stickNota", "Receptorul nu a putut citi starea."); });
}
function faStick(ce, loc, extra){
  if(stickUUID){ extra=Object.assign({},extra,{uuid:stickUUID}); }
  var q = new URLSearchParams(); q.set("ce", ce); if(loc){ q.set("loc", loc); }
  Object.keys(extra || {}).forEach(function(k){ q.set(k, extra[k]); });
  mesaj("Se trimite...");
  cerere("/api/startup-stick-execute", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.result && d.reporneste){ asteaptaRevenirea(); return; }
    setTimeout(citesteStick, 800);
  }).catch(nimicNuRaspunde);
}
function sursaStick(){
  var s = $("stickSursa").value;
  $("stickZipRand").classList.toggle("ascuns", s !== "zip");
  $("stickAdresaRand").classList.toggle("ascuns", s !== "adresa");
}
$("stickSursa").addEventListener("change", sursaStick);
$("stickAdresa").value = "https://";
$("stickPune").addEventListener("click", function(){
  if(stickBootoptions){
    var i=$("stickTinta").value, t=i!=="" ? stickTinte[Number(i)] : null;
    if(!t){mesaj("Alege explicit slotul extern și dispozitivul pentru instalare.",true);return;}
    faStick("instaleaza",t.loc,{sursa:"zip",cale:$("stickZip").value||"",setari:"0",disc:t.disc,identitate:t.identitate,intentia:"instalare-slot-extern"});
    return;
  }
  faStick("instaleaza", "", {uuid:stickUUID, sursa: $("stickSursa").value, cale: $("stickZip").value || "", adresa: $("stickAdresa").value.trim(), setari: $("stickSetari").value});
});
$("stickPregateste").addEventListener("click", function(){
  var d = $("stickDisc").value; if(!d){ return; }
  var t = $("stickDisc").options[$("stickDisc").selectedIndex].textContent;
  if(!window.confirm("Șterg TOT de pe stickul " + t + " și îl pregătesc pentru mai multe imagini? Ce e pe el se pierde.")){ return; }
  faStick("pregateste", "", {disc: d});
});
function faImagine(loc){
  var q = new URLSearchParams(); q.set("ce", "flash"); q.set("loc", loc);
  cuConfirmare("/api/power-execute", q, function(d){
    if(d.result && d.reporneste === false){ citesteImagini(); citeste(); }
    else if(d.result && d.intreaba){ setTimeout(citeste, 3000); }
    else if(d.result){ asteapta = true; }
  });
}
function citeste(){
  return cerere("/api/power").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi starea."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
    if(d.pornire_eroare){ mesaj(d.pornire_eroare, true); }
    if(d.pornire_in_curs){ setTimeout(function(){ if(!asteapta){ citeste(); } }, 500); }
  }).catch(function(){ if(!asteapta){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; } });
}
function somn(fapta, minute, durata){
  var q = new URLSearchParams(); q.set("fapta", fapta);
  if(fapta === "porneste"){
    if(durata){ q.set("durata", durata); }
    else { q.set("minute", minute === undefined || minute === null ? $("minute").value.trim() : String(minute)); }
    q.set("actiune", $("actiune").value); q.set("intreaba", $("intreaba").value);
  }
  mesaj("Se trimite...");
  cerere("/api/power-sleep", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.result){ minuteAtinse = false; }
    if(d.receptor){ arata(d); }
  }).catch(nimicNuRaspunde);
}
function asteaptaRevenirea(){
  // interfata se opreste la 1,5 s dupa raspuns; dupa ce nu mai raspunde si raspunde iar, pagina se reincarca
  asteapta = true;
  var cazut = false, pornit = Date.now();
  function incearca(){
    fetch(adresa("/api/power"), {cache: "no-store", credentials: "same-origin"}).then(function(r){
      if(cazut || Date.now() - pornit > 90000){ location.reload(); return; }
      setTimeout(incearca, 3000);
    }).catch(function(){ cazut = true; setTimeout(incearca, 3000); });
  }
  setTimeout(incearca, 4000);
}
function fa(ce){
  var q = new URLSearchParams(); q.set("ce", ce);
  cuConfirmare("/api/power-execute", q, function(d){
    if(!d.result){ return; }
    if(d.ce === "dupa-inregistrare" || d.ce === "anuleaza-dupa-inregistrare"){ citeste(); return; }
    if((d.ce === "interfata" || d.ce === "receptor") && !d.intreaba){ asteaptaRevenirea(); }
    else if(d.ce === "standby" || d.intreaba){ setTimeout(citeste, 3000); }
  });
}
$("minute").addEventListener("input", function(){ minuteAtinse = true; });
$("somnPorneste").addEventListener("click", function(){ somn("porneste"); });
$("somnOpreste").addEventListener("click", function(){ somn("opreste"); });
$("somnCanal").addEventListener("click", function(){ somn("porneste", null, "emisiune"); });
$("imaginiFaraDisc").addEventListener("change", faraDisc);
$("autoMinute").addEventListener("change", function(){ auto("minute"); });
$("autoFel").addEventListener("change", function(){ auto("fel"); });
Array.prototype.forEach.call(document.querySelectorAll("button[data-minute]"), function(b){
  b.addEventListener("click", function(){ somn("porneste", b.getAttribute("data-minute")); });
});
Array.prototype.forEach.call(document.querySelectorAll("button[data-fa]"), function(b){
  b.addEventListener("click", function(){ fa(b.getAttribute("data-fa")); });
});
(function(){
  var f = new URLSearchParams(location.search).get("f");
  var card = f && /^[a-z]{3,12}$/.test(f) ? $("card-" + f) : null;
  if(card){ $("carduri").insertBefore(card, $("carduri").firstChild); }
  citeste().then(function(){ if(card && !card.classList.contains("ascuns")){ card.scrollIntoView({block: "start"}); } });
})();
setInterval(function(){ if(!asteapta){ citeste(); } }, 10000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- traducerea paginilor
# Textele sabloanelor de mai sus, traduse la cerere in limba receptorului (traducere_pagini.py). Un text
# nou sau schimbat in sablon se scrie si aici (proba textelor paginilor web il cere).
def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la folosire."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Slotul extern și dispozitivul"),
		N_("Ascunde locurile fără disc"),
		N_("Keep the shutdown message until the interface exits"),
		N_("Keep this image selected"),
		N_("Standby și repornire"),
		N_("Se citește starea..."),
		N_("Receptorul acum"),
		N_("Starea"),
		N_("Înregistrări în curs"),
		N_("Următoarea înregistrare"),
		N_("Lucrări în fundal"),
		N_("Oprire programată"),
		N_("Starea temporizatorului"),
		N_("Durată proprie (minute)"),
		N_("Acțiunea temporizatorului de oprire"),
		N_("Întreabă înainte de oprire"),
		N_("Da"),
		N_("Nu"),
		N_("Activează durata proprie"),
		N_("Dezactivare temporizator"),
		N_("30 minute"),
		N_("60 minute"),
		N_("90 minute"),
		N_("Până la sfârșitul emisiunii (+2 min)"),
		N_("Duratele se activează direct, cu tipul opririi și întrebarea alese în pagină. Până la sfârșitul emisiunii "
			"folosește timpul emisiunii sau al filmului de acum, plus două minute. Ultima durată activată rămâne "
			"propunerea de data viitoare. Pe televizor: __DRUM_SOMN__."),
		N_("Standby"),
		N_("Ecranul se stinge și canalul se oprește; înregistrările continuă. Receptorul se pornește din "
			"telecomandă. Pe televizor: __DRUM_STANDBY__."),
		N_("Repornește interfața"),
		N_("Repornește numai programul receptorului (interfața); canalul revine după câteva secunde. Pe "
			"televizor: __DRUM_INTERFATA__."),
		N_("Repornește receptorul"),
		N_("Repornește tot receptorul; durează mai mult decât repornirea interfeței. Pe televizor: "
			"__DRUM_RECEPTOR__."),
		N_("Repornește în altă imagine"),
		N_("Caut imaginile instalate..."),
		N_("Receptorul repornește în imaginea aleasă, din memoria lui sau de pe card ori stick. Pe receptor: __DRUM_FLASH__."),
		N_("Oprire completă"),
		N_("Receptorul se oprește de tot și se pornește din nou din butonul de pornire al telecomenzii. Pe "
			"televizor: __DRUM_OPRIRE__."),
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__."),
		N_("Pornire multiplă Vu+ (Kexec)"),
		N_("Se citește starea..."),
		N_("Instalează"),
		N_("Pe televizor: __DRUM_KEXEC__."),
		N_("Oprire automată"),
		N_("Oprire automată fără taste"),
		N_("Felul opririi automate"),
		N_("Aleasă o singură dată: după atâta timp fără nicio tastă, receptorul trece singur în standby sau se "
			"oprește. Înainte apare pe televizor o numărătoare de 60 de secunde; orice tastă o oprește. Nu se oprește "
			"cât se înregistrează sau se instalează ceva. Din standby, oprirea completă se face fără întrebare. Se "
			"salvează pe loc."),
		N_("Imagini pe stick"),
		N_("Caut imaginile de pe stick..."),
		N_("Caută după nume sau numărul locului"),
		N_("Pune o imagine într-un loc liber"),
		N_("Din feedul HD Satelit"),
		N_("Dintr-o arhivă de pe stick"),
		N_("De la o adresă de pe internet"),
		N_("Arhiva"),
		N_("Adresa arhivei .zip"),
		N_("Setările"),
		N_("Cu setările mele (canale, rețea, Wi-Fi, chei, pluginuri)"),
		N_("Curată, fără setările mele"),
		N_("Pune imaginea"),
		N_("Pregătește stickul (șterge tot de pe el)"),
		N_("Pregătește stickul"),
		N_("Setarea ca implicită repornește receptorul în imaginea aleasă. Dacă o pornești o singură dată, apoi revine imaginea implicită. Pe receptor: __DRUM_STICK__."),
	),
	"js": (
		N_("Permite pornirea de pe stick"),
		N_("Da"),
		N_("Nu"),
		N_("The setting could not be saved."),
		N_("Dezactivat"),
		N_("Oprește la sfârșitul înregistrării"),
		N_("Anulează oprirea după înregistrare"),
		N_("Activat:"),
		N_("peste"),
		N_("În standby"),
		N_("Pornit"),
		N_("Niciuna"),
		N_("Activat"),
		N_("Se poate pune după pornirea completă a receptorului."),
		N_("Receptorul nu a putut citi starea."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Nu se poate afla sfârșitul emisiunii sau al filmului. Alege o durată."),
		N_("Pornește"),
		N_("Descarc fișierele pornirii multiple..."),
		N_("Setează ca implicită"),
		N_("Pornește o singură dată"),
		N_("Șterge locul"),
		N_("Șterg TOT de pe stickul"),
		N_("Alege explicit slotul extern și dispozitivul pentru instalare."),
		N_("și îl pregătesc pentru mai multe imagini? Ce e pe el se pierde."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Sablonul in limba receptorului; fara pachetul HdsWebControl (probele de pe PC), sablonul ca atare."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- sfarsitul traducerii paginilor
