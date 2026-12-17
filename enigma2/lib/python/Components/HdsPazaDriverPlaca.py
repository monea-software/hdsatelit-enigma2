# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPazaDriverPlaca.py: driverul placii HiSilicon blocat (decodorul nu mai lucreaza deloc), vazut dupa pornirea unui canal,
# si repornirea intreaga a receptorului, o singura data, cu o fraza pe ecran in limba meniului.
#
# DE CE (NVR0612A, din AS535, 05.12.2026, Novaler 4K PRO d7293ccd): dupa o oprire brusca a curentului, procesul driverului
# placii (cel care are decodoarele de sunet libHA.AUDIO.* in maps: exe "/dev/exe (deleted)" pe Novaler, ZGEMMA H8/H9, PULSe;
# /usr/bin/libreader pe SF8008 si celelalte cu libreader) a stat la 0 tic de procesor cu canalul pornit, desi pe PID-ul de
# sunet veneau ~130 kbit/s: niciun sunet pe niciun canal, niciun zap reusit, ore in sir. Repornirea interfetei nu reporneste
# acel proces; numai repornirea receptorului (dupa ea: 18 tic / 5 s cu un radio, sunet). Omul nu stie ca asta trebuie facut.
#
# MASURATOAREA (masurat pe 06.12: sanatos H8.2H Plus cu un canal DVB FTA 119-123 tic / 5 s, SF8008 cu IPTV 34-37, Novaler
# ~43 (AS519); blocat 0): dupa pornirea unui canal, la PRIMA_MASURA_S si la A_DOUA_MASURA_S cate o fereastra de FEREASTRA_S
# secunde: ticurile procesului driverului (utime + stime din /proc/<pid>/stat). Driverul e "blocat" numai cand AMBELE ferestre
# dau 0 si, la fiecare masura, canalul e acelasi si e un canal DVB adevarat (nu flux, nu fisier), cu tunerul blocat pe semnal,
# necriptat (sIsCrypted 0: un canal codat fara descifrare poate lasa decodorul fara lucru), cu PID de imagine sau de sunet,
# fara timeshift (pauza opreste decodorul) si in afara standby-ului. Orice alta stare opreste seria fara hotarare.
# Al treilea pas, numai dupa doua masuri cu 0: un filtru PES spre demuxul canalului (DMX_OUT_TAP, ca in AS535) pe PID-ul
# de sunet (altfel de imagine), citit dupa DATE_S: sub DATE_MINIM octeti canalul nu emite (decodorul n-are ce face), deci
# nu e un driver blocat si nu se face nimic.
#
# CE SE FACE (aceleasi paze ca la repornirea pentru film din Components/HdsMemorieDriver.py, hotarareFilm): receptorul treaz,
# pornit de cel putin UPTIME_MINIM_S, ceasul potrivit, fara inregistrari acum sau in urmatoarele 30 de minute, fara intrebare
# de repornire pe ecran, fara lucrari; o actualizare care asteapta deja repornirea receptorului (SEMN_DRIVER_NOU) o lasa pe
# ea. PAZA IMPOTRIVA REPORNIRILOR IN LANT: aceeasi stare pe memoria interna ca celelalte reporniri de aici (CALE_NOAPTE din
# HdsMemorieDriver, motivul MOTIV_DRIVER): cel mult o data pe pornire a receptorului si cel putin PAUZA_S (6 ore) de la ultima
# repornire facuta de aici, oricare a fost. Cu pazele trecute: TEXT_REPORNESTE pe ecran ARATARE_S secunde, apoi
# TryQuitMainloop 2 (Repornire receptor). Daca o paza o opreste (a doua oara in 6 ore: repornirea n-a ajutat; o inregistrare):
# TEXT_DE_MANA pe ecran, o data pe pornirea interfetei, si randul in jurnalul paznicului. Nicio bucla: dupa repornire, alta
# blocare in mai putin de 6 ore da numai mesajul.
#
# Placile care nu sunt HiSilicon (Broadcom, Dreambox): nimic (_hisilicon din HdsMemorieDriver). Fara procesul driverului
# (nicio biblioteca libHA.AUDIO in maps): nimic.
#
# Partea de sus nu importa enigma: probele de pe PC (teste/test_nvr0612a_driver_blocat_080.py) o folosesc direct.

import json
import os
import time

PRIMA_MASURA_S = 12          # dupa evStart: canalul are timp sa se acordeze si sa porneasca decodorul
A_DOUA_MASURA_S = 30
FEREASTRA_S = 5              # cat tine o masura (doua citiri ale ticurilor)
UPTIME_MINIM_S = 60          # nicio repornire mai devreme de atat de la pornirea receptorului
ARATARE_S = 8                # cat sta fraza pe ecran inainte de repornire
MESAJ_DE_MANA_S = 30
SEMN_DECODOR = b"libHA.AUDIO."
MAPS_MAX_OCTETI = 1048576
DATE_S = 2                   # cat sta deschis filtrul PES al confirmarii
DATE_MINIM = 2000            # sub atatia octeti in DATE_S pe PID: canal fara emisie (sunetul MPEG de 128 kbit/s da ~32000)
DEMUX = "/dev/dvb/adapter0/demux%d"
DMX_SET_PES_FILTER = 0x40146F2C    # _IOW('o', 44, struct dmx_pes_filter_params)
DMX_SET_BUFFER_SIZE = 0x6F2D       # _IO('o', 45)
TAMPON_DATE = 1 << 20

FAPTA_REPORNESTE = "reporneste"
FAPTA_MESAJ = "mesaj"
FAPTA_NIMIC = "nimic"

def N_(text):
	return text


TEXT_REPORNESTE = N_("Sunetul și imaginea nu pornesc: decodorul plăcii s-a blocat. Receptorul se repornește acum, o singură dată, ca să-l pornească din nou.")
TEXT_DE_MANA = N_("Sunetul și imaginea nu pornesc: decodorul plăcii s-a blocat. Repornește receptorul (sau scoate-l din priză 10 secunde) ca să pornească din nou.")


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _log(text):
	print("[HdsPazaDriverPlaca] %s" % text)


def _md():
	"""Components/HdsMemorieDriver (pazele, starea repornirilor, jurnalul paznicului); pe PC fisierul de langa."""
	try:
		from Components import HdsMemorieDriver
		return HdsMemorieDriver
	except ImportError:
		import importlib.util
		spec = importlib.util.spec_from_file_location("HdsMemorieDriver", os.path.join(os.path.dirname(
			os.path.abspath(__file__)), "HdsMemorieDriver.py"))
		m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(m)
		return m


# ---------------------------------------------------------------- procesul driverului si ticurile lui

def gasestePid(rad="/"):
	"""PID-ul procesului driverului: primul proces cu o biblioteca libHA.AUDIO.* in maps, sau None."""
	proc = os.path.join(rad, "proc")
	try:
		pids = sorted((p for p in os.listdir(proc) if p.isdigit()), key=int)
	except OSError:
		return None
	for p in pids:
		try:
			with open(os.path.join(proc, p, "maps"), "rb") as f:
				if SEMN_DECODOR in f.read(MAPS_MAX_OCTETI):
					return int(p)
		except (IOError, OSError):
			continue
	return None


def ticuri(pid, rad="/"):
	"""utime + stime ale procesului (/proc/<pid>/stat, campurile 14 si 15), sau None (procesul nu mai e)."""
	try:
		with open(os.path.join(rad, "proc", str(pid), "stat"), "rb") as f:
			text = f.read(4096).decode("latin-1")
		# numele procesului (campul 2) poate avea spatii: campurile se numara dupa ultima paranteza
		rest = text[text.rindex(")") + 2:].split()
		return int(rest[11]) + int(rest[12])
	except (IOError, OSError, ValueError, IndexError):
		return None


def deschidePid(demux, pid):
	"""Filtrul PES spre iesire (DMX_OUT_TAP, ca eDVBPESReader si Components/HdsAnalizaFlux) pe PID-ul dat, fara blocare."""
	import fcntl
	import struct
	fd = os.open(DEMUX % int(demux), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
	try:
		try:
			fcntl.ioctl(fd, DMX_SET_BUFFER_SIZE, TAMPON_DATE)
		except (IOError, OSError):
			pass
		# pid, intrarea frontend (0), iesirea tap (1), DMX_PES_OTHER (20), DMX_IMMEDIATE_START (4)
		fcntl.ioctl(fd, DMX_SET_PES_FILTER, struct.pack("=H2xIIII", int(pid), 0, 1, 20, 4))
	except Exception:
		os.close(fd)
		raise
	return fd


def citestePid(fd, maxim=64):
	"""Octetii adunati de filtru (citit fara blocare, cel mult `maxim` bucati), apoi filtrul inchis. Un tampon depasit
	(EOVERFLOW) inseamna ca au venit date: se socoteste plin."""
	import errno
	n = 0
	try:
		for _i in range(maxim):
			try:
				b = os.read(fd, 65536)
			except OSError as e:
				if getattr(e, "errno", None) == getattr(errno, "EOVERFLOW", 75):
					n += TAMPON_DATE
					continue
				break
			if not b:
				break
			n += len(b)
	finally:
		try:
			os.close(fd)
		except OSError:
			pass
	return n


# ---------------------------------------------------------------- starea canalului si hotararea

def stareBuna(s):
	"""s: dictionarul starii de acum (vezi stareServiciu). -> (True, "") cand masura are inteles, altfel (False, motivul)."""
	if not s:
		return False, "fara canal"
	if s.get("standby"):
		return False, "standby"
	if not s.get("dvb"):
		return False, "nu e canal DVB"
	if s.get("timeshift"):
		return False, "timeshift"
	if s.get("criptat"):
		return False, "canal criptat"
	if not s.get("tuner_blocat"):
		return False, "tunerul nu e blocat pe semnal"
	if (s.get("pid_video") or -1) <= 0 and (s.get("pid_sunet") or -1) <= 0:
		return False, "fara PID de imagine sau de sunet"
	return True, ""


def hotarare(md, standby, local, acum, ultima, boot, uptime_s, inregistrari, urmatoarea, intrebare, lucrari, driver_nou):
	"""Ce se face pentru driverul blocat, fara efecte. md = HdsMemorieDriver (constantele pazelor).
	-> (FAPTA_REPORNESTE | FAPTA_MESAJ | FAPTA_NIMIC, motivul scurt)."""
	if standby:
		return FAPTA_NIMIC, "receptorul e in standby"
	if driver_nou:
		return FAPTA_NIMIC, "o actualizare asteapta deja repornirea receptorului"
	if uptime_s is None or uptime_s < UPTIME_MINIM_S:
		return FAPTA_NIMIC, "pornit de prea putin timp"
	ultima = ultima or {}
	if ultima.get("boot") and ultima.get("boot") == boot:
		return FAPTA_MESAJ, "o data pe pornire"
	try:
		ora = float(ultima.get("ora") or 0)
	except (TypeError, ValueError):
		ora = 0
	if local.tm_year < 2024:
		# ceasul nepotrivit (fara internet dupa oprirea brusca): pauza nu se poate socoti, deci numai mesajul
		return FAPTA_MESAJ, "ceasul nu e potrivit"
	if ora > 0 and acum - ora < md.PAUZA_S:
		return FAPTA_MESAJ, "alta repornire de curand"
	if inregistrari is None or inregistrari != 0:
		return FAPTA_MESAJ, "inregistrare in curs"
	if urmatoarea and urmatoarea > 0 and urmatoarea - acum < md.INREGISTRARE_CURAND_S:
		return FAPTA_MESAJ, "inregistrare in urmatoarele 30 de minute"
	if intrebare:
		return FAPTA_NIMIC, "intrebare de repornire pe ecran"
	if lucrari:
		return FAPTA_MESAJ, "lucrare in curs: %s" % ", ".join(lucrari)
	return FAPTA_REPORNESTE, ""


class Paza(object):
	"""Seria de masuri dupa pornirea unui canal si fapta. Toate dependentele se pot da (probele de pe PC):
	stare() -> dictionarul canalului de acum (cheia "ref" il deosebeste); programeaza(secunde, functie); pid() -> PID-ul
	driverului sau None; tic(pid) -> ticurile sau None; receptor() -> {"inregistrari", "urmatoarea", "intrebare_pe_tv",
	"lucrari_nume"}; arata(text, secunde); reporneste()."""

	def _sigur(self, functie):
		"""Lucrarea data lui programeaza: o exceptie (starea canalului, /proc, demuxul) se scrie in jurnal si opreste seria,
		nu ajunge in bucla enigma2 (ca la RefacereFilm.cere)."""
		def lucrare():
			try:
				functie()
			except Exception as e:
				self.motiv = "eroare: %r" % (e,)
				_log("seria oprita: %r" % (e,))
		return lucrare

	def _programeaza(self, secunde, functie):
		self.programeaza(secunde, self._sigur(functie))

	def __init__(self, stare, programeaza, pid=None, tic=None, receptor=None, arata=None, reporneste=None, md=None,
			ceas_perete=None, uptime_=None, boot=None, lucrari=None, cale_noapte=None, jurnal=None, driver_nou=None,
			deschide_pid=None, citeste_pid=None):
		self.md = md or _md()
		self.deschidePid = deschide_pid or deschidePid
		self.citestePid = citeste_pid or citestePid
		self.stare = stare
		self.programeaza = programeaza
		self.pid = pid or gasestePid
		self.tic = tic or ticuri
		self.receptor = receptor or (lambda: {})
		self.arata = arata or (lambda text, secunde: None)
		self.reporneste = reporneste or (lambda: None)
		self.ceasPerete = ceas_perete or time.time
		self.uptime = uptime_ or self.md.uptime
		self.boot = boot or self.md.bootId
		self.lucrari = lucrari or self.md.lucrariImagine
		self.caleNoapte = cale_noapte
		self.jurnal = jurnal or self.md.scrieJurnal
		self.driverNou = driver_nou or self.md._driverNou
		self.generatie = 0
		self.ceruta = False      # repornirea ceruta: nimic mai mult pana la iesire
		self.mesajSpus = False   # TEXT_DE_MANA o data pe pornirea interfetei
		self.sanatosSpus = False
		self.motiv = ""

	# serie: evStart -> masura 1 (PRIMA_MASURA_S .. +FEREASTRA_S) -> masura 2 (A_DOUA_MASURA_S .. +FEREASTRA_S) -> hotarare
	def canalPornit(self):
		self.generatie += 1
		g = self.generatie
		self._programeaza(PRIMA_MASURA_S, lambda: self._incepe(g, 1, None))

	def canalOprit(self):
		self.generatie += 1

	def _stareaAcum(self, ref):
		s = self.stare() or {}
		ok, motiv = stareBuna(s)
		if ok and ref is not None and s.get("ref") != ref:
			ok, motiv = False, "alt canal"
		return ok, motiv, s

	def _incepe(self, g, n, ref):
		if g != self.generatie or self.ceruta:
			return
		ok, motiv, s = self._stareaAcum(ref)
		if not ok:
			self.motiv = motiv
			return
		pid = self.pid()
		if pid is None:
			self.motiv = "fara procesul driverului"
			return
		t0 = self.tic(pid)
		if t0 is None:
			return
		ref = s.get("ref")
		self._programeaza(FEREASTRA_S, lambda: self._termina(g, n, ref, pid, t0))

	def _termina(self, g, n, ref, pid, t0):
		if g != self.generatie or self.ceruta:
			return
		ok, motiv, s = self._stareaAcum(ref)
		if not ok:
			self.motiv = motiv
			return
		t1 = self.tic(pid)
		if t1 is None:
			return
		if t1 - t0 > 0:
			self.motiv = "driverul lucreaza (%d tic in %d s)" % (t1 - t0, FEREASTRA_S)
			if not self.sanatosSpus:
				# o data pe pornirea interfetei, ca in jurnal sa se vada ca paza merge si cat lucreaza driverul
				self.sanatosSpus = True
				_log("%s, pid %d, canalul %s" % (self.motiv, pid, ref))
			return
		_log("masura %d: driverul (pid %d) 0 tic in %d s cu canalul pornit (%s)" % (n, pid, FEREASTRA_S, ref))
		if n == 1:
			self._programeaza(max(0, A_DOUA_MASURA_S - PRIMA_MASURA_S - FEREASTRA_S), lambda: self._incepe(g, 2, ref))
			return
		self._confirmaDate(g, ref, pid, s)

	def _confirmaDate(self, g, ref, pid, s):
		"""Al treilea pas: datele chiar vin pe PID-ul canalului (un canal fara emisie pe un transponder bun lasa si el
		decodorul fara lucru, dar nu e un driver blocat): un filtru PES spre demuxul canalului, citit dupa DATE_S."""
		pid_date = s.get("pid_sunet") if (s.get("pid_sunet") or -1) > 0 else s.get("pid_video")
		demux = s.get("demux")
		if demux is None or (pid_date or -1) <= 0:
			self.motiv = "demuxul canalului nu se stie"
			_log("fara confirmarea datelor (%s): nimic" % self.motiv)
			return
		try:
			fd = self.deschidePid(demux, pid_date)
		except Exception as e:
			self.motiv = "filtrul PES: %r" % (e,)
			_log("fara confirmarea datelor (%s): nimic" % self.motiv)
			return

		def gata():
			octeti = self.citestePid(fd)
			if g != self.generatie or self.ceruta:
				return
			ok, motiv, _s = self._stareaAcum(ref)
			if not ok:
				self.motiv = motiv
				return
			if octeti < DATE_MINIM:
				self.motiv = "PID-ul %d fara date (%d octeti in %d s): canal fara emisie, nu driver blocat" % (pid_date, octeti, DATE_S)
				_log(self.motiv)
				return
			_log("PID-ul %d: %d octeti in %d s, decodorul tot 0 tic" % (pid_date, octeti, DATE_S))
			self._blocat(ref, pid)
		self._programeaza(DATE_S, gata)

	def _blocat(self, ref, pid):
		md = self.md
		acum = self.ceasPerete()
		local = time.localtime(acum)
		r = self.receptor() or {}
		lucrari = list(r.get("lucrari_nume") or []) + list(self.lucrari() or [])
		try:
			standby = bool(self.stare().get("standby"))
		except Exception:
			standby = False
		fapta, motiv = hotarare(md, standby, local, acum, md.citesteNoaptea(self.caleNoapte), self.boot(), self.uptime(),
			r.get("inregistrari", -1), r.get("urmatoarea", 0), r.get("intrebare_pe_tv", False), lucrari, self.driverNou())
		self.motiv = motiv
		rand = "driverul placii blocat (pid %d, 0 tic in doua masuri de %d s, canalul %s)" % (pid, FEREASTRA_S, ref)
		if fapta == FAPTA_NIMIC:
			_log("%s; nimic: %s" % (rand, motiv))
			return fapta
		if fapta == FAPTA_MESAJ:
			if not self.mesajSpus:
				self.mesajSpus = True
				self.jurnal("%s; nu repornesc: %s" % (rand, motiv))
				self.arata(_(TEXT_DE_MANA), MESAJ_DE_MANA_S)
			_log("%s; numai mesajul: %s" % (rand, motiv))
			return fapta
		if md.proba(None).get("uscat"):
			self.jurnal("PROBA uscata: %s; nu repornesc" % rand)
			return FAPTA_NIMIC
		boot = self.boot()
		if not md.scrieNoaptea({"zi": time.strftime("%Y-%m-%d", local), "ora": int(acum), "standby": 0, "liber_kb": -1,
				"prag_kb": -1, "boot": boot, "motiv": md.MOTIV_DRIVER}, self.caleNoapte):
			# fara semn pe disc s-ar putea reporni in lant: numai mesajul
			self.mesajSpus = True
			self.arata(_(TEXT_DE_MANA), MESAJ_DE_MANA_S)
			return FAPTA_MESAJ
		self.ceruta = True
		self.jurnal("%s; repornesc receptorul" % rand)
		_log("%s; repornesc receptorul" % rand)
		self.arata(_(TEXT_REPORNESTE), ARATARE_S + 5)
		self._programeaza(ARATARE_S, self.reporneste)
		return fapta


# ---------------------------------------------------------------- legatura cu enigma2

def _stareServiciu():
	"""Starea canalului de acum, din NavigationInstance (firul enigma2)."""
	import NavigationInstance
	from enigma import eServiceReference, iServiceInformation
	from Screens import Standby
	s = {"standby": Standby.inStandby is not None}
	nav = NavigationInstance.instance
	if nav is None:
		return s
	ref = nav.getCurrentlyPlayingServiceReference()
	service = nav.getCurrentService()
	if ref is None or service is None:
		return s
	s["ref"] = ref.toString()
	s["dvb"] = ref.type == eServiceReference.idDVB and not ref.getPath() and not (ref.flags & eServiceReference.isGroup)
	info = service.info()
	if info is not None:
		s["criptat"] = info.getInfo(iServiceInformation.sIsCrypted) == 1
		s["pid_video"] = info.getInfo(iServiceInformation.sVideoPID)
		s["pid_sunet"] = info.getInfo(iServiceInformation.sAudioPID)
	try:
		st = service.stream()
		d = st.getStreamingData() if st is not None else None
		if d and d.get("demux") is not None and int(d.get("demux")) >= 0:
			s["demux"] = int(d.get("demux"))
	except Exception:
		pass
	try:
		ts = service.timeshift()
		s["timeshift"] = bool(ts is not None and ts.isTimeshiftActive())
	except Exception:
		s["timeshift"] = False
	try:
		fe = service.frontendInfo()
		d = fe.getFrontendStatus() if fe is not None else None
	except Exception:
		d = None
	if d:
		stare = str(d.get("tuner_state") or "").upper()
		s["tuner_blocat"] = stare == "LOCKED" or (stare not in ("FAILED", "LOSTLOCK", "TUNING") and bool(d.get("tuner_locked")))
	return s


def _receptor():
	from Screens.InfoBar import InfoBar
	sesiune = InfoBar.instance and InfoBar.instance.session
	if sesiune is None:
		return {"inregistrari": -1}
	return _md()._stareReceptorSesiune(sesiune)


def _arata(text, secunde):
	from Tools import Notifications
	from Screens.MessageBox import MessageBox
	Notifications.RemovePopup(id="HdsPazaDriverPlaca")
	Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=secunde, id="HdsPazaDriverPlaca")


def _reporneste():
	from Tools import Notifications
	from Screens import Standby
	Notifications.AddNotification(Standby.TryQuitMainloop, _md().COD_RECEPTOR)


_paza = [None]
_pidCache = [None]


def _pidDriver():
	"""PID-ul tinut minte cat procesul exista inca (acelasi nume); altfel cautat din nou."""
	p = _pidCache[0]
	if p is not None and ticuri(p) is not None:
		return p
	_pidCache[0] = gasestePid()
	return _pidCache[0]


def porneste():
	"""Din HdsMemorieDriver.porneste (HdsPaznic.porneste, mytest.py): numai pe placile HiSilicon, ascultatorul canalelor."""
	md = _md()
	if not md._hisilicon() or _paza[0] is not None:
		return
	try:
		import NavigationInstance
		from enigma import iPlayableService
		nav = NavigationInstance.instance
		if nav is None:
			return
		paza = Paza(_stareServiciu, md.programeaza, pid=_pidDriver, receptor=_receptor, arata=_arata, reporneste=_reporneste,
			md=md)
		pornit = iPlayableService.evStart
		oprit = getattr(iPlayableService, "evEnd", None)

		def eveniment(ev):
			try:
				if ev == pornit:
					paza.canalPornit()
				elif ev == oprit:
					paza.canalOprit()
			except Exception as e:
				_log("evenimentul %r: %r" % (ev, e))
		nav.event.append(eveniment)
		_paza[0] = (paza, eveniment)
		_log("pornita")
	except Exception as e:
		_log("nu porneste: %r" % (e,))
