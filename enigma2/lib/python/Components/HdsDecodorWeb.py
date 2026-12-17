# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsDecodorWeb: decodorul placii dat cu imprumut navigatorului HbbTV, pentru <video> si <audio> HTML5 (video HTML5).

DE CE: filmele aplicatiilor HbbTV 2.0 vin prin elementul <video>. WebKit-ul cu video (stratul oe-build/meta-video, quirk-ul
"hdsdvb" din peticul 0009) le reda prin dvbvideosink si dvbaudiosink, adica pe acelasi decodor ca si canalul. Procesul web
ruleaza ca hdsnav (fara root) si nu poate deschide /dev/dvb/adapter0/video0 si audio0 (root:root 0660); enigma2 ii da dreptul
numai cat tine imprumutul si numai dupa ce a oprit canalul.

PROTOCOLUL (socket UNIX, randuri ASCII de cel mult RAND_MAXIM octeti, terminate cu "\\n"; capatul WebKit: GStreamerHdsDvbDecoder):
  WebKit -> enigma2: "cere"                 decodorul, la crearea primului sink;
                     "fereastra X Y L I"    dreptunghiul elementului, in puncte CSS ale paginii de 1280x720;
                     "gata"                 sink-urile s-au inchis (dispozitivele sunt inchise), imprumutul s-a terminat.
  enigma2 -> WebKit: "ok" (decodorul e al lui) sau "nu <motiv>" (atunci WebKit da MEDIA_ERR_DECODE, fara sa atinga placa).
Un singur client odata; uid-ul lui (SO_PEERCRED) trebuie sa fie cel al lui hdsnav. Legatura inchisa = "gata".

DREPTUL: chgrp hdsnav pe video0 si audio0 cat tine imprumutul (modul ramane 0660), inapoi root la sfarsit. Un descriptor
deja deschis nu se poate lua inapoi, deci la sfarsit (si la iesirea aplicatiei) procesele lui hdsnav care mai tin
dispozitivele deschise primesc SIGKILL (ia_inapoi), dar numai dupa ce au avut TERMEN_ELIBERARE_S sa le inchida singure.

NAV11 (0.8.0, AS262, Vu+ Solo SE): un proces web omorat cat filmul lui e pe decodor nu mai face VIDEO_STOP si nici nu da
sursa inapoi demuxului (cum face enigma2 in eTSMPEGDecoder::finishShowSinglePic); pe Broadcom MIPS canalul pornit dupa el
a dus la un Oops in driver (NEXUS_Playpump_ClosePidChannel) si la repornirea receptorului. De aceea: ia_inapoi asteapta
intai eliberarea curata, iar dupa o oprire fortata cu filmul pe decodor canalul porneste abia cand nu mai tine nimeni
altul decat enigma2 dispozitivele (tinute_de_altii, HdsNavigator/ecrane.py).

MEMORIA ES (numai HiSilicon cu showiframe, lib/dvb/hdspazavideo.h): fara maparea de 34611200 octeti prima scriere in video0
sau audio0 e un Oops al nucleului; atunci raspunsul e "nu memorie" (verificarea o face Components/HdsHbbtvPornire.Mediu cu
HdsMemorieDriver.mapareEs()).

Partea de sus nu importa enigma: se probeaza pe PC (teste/test_hbbtv_video_a_075.py)."""

from __future__ import absolute_import

import errno
import os
import signal
import socket
import struct
import time

DOSAR = "/tmp/hds-decodor"
CALE_SOCKET = DOSAR + "/sock"
DISPOZITIVE = ("/dev/dvb/adapter0/video0", "/dev/dvb/adapter0/audio0")
RAND_MAXIM = 64
ACK_DEADLINE_S = 5.0  # Same deadline as the WebKit decoder loan peer; a late success is no longer usable.
TAMPON_MAXIM = 4 * RAND_MAXIM
CERE, FEREASTRA, GATA, INCHIS = "cere", "fereastra", "gata", "inchis"
OPRIRE_DISPONIBILA = "oprire-disponibila"
# NAV11: cat asteapta ia_inapoi ca procesele ramase cu dispozitivele sa le inchida singure (fara niciun semnal: procesul
# web n-are tratare de SIGTERM, deci orice semnal e la fel de necurat ca SIGKILL), si pasul verificarii. Fara procese
# ramase nu se asteapta deloc (cazul obisnuit: "gata" vine dupa inchiderea dispozitivelor).
TERMEN_ELIBERARE_S = 2.0
PAS_ELIBERARE_S = 0.1
# mediul navigatorului cu decodor (lansator.py, modul HbbTV): quirk-ul, gaura, limita decodarii, filmele fara cache pe disc si
# plafonul tampoanelor Media Source Extensions (receptorul are ~400 MB liberi; WebKit le tine in memorie)
MEDIU_NAVIGATOR = (("WEBKIT_GST_QUIRKS", "hdsdvb"), ("WEBKIT_GST_HOLE_PUNCH_QUIRK", "hdsdvb"),
	("WEBKIT_GST_VIDEO_DECODING_LIMIT", "1920x1080@60"), ("WPE_SHELL_DISABLE_MEDIA_DISK_CACHE", "1"),
	("MSE_MAX_BUFFER_SIZE", "video:30M,audio:4M,text:1M"))
# numai in modul HbbTV, langa cele de sus: filmele DASH date direct in <video src=".mpd">, ca la televizoarele HbbTV 2.0
# (mediatecile HbbTV 2.0: src = manifestul .mpd). WebKit 2.54 le stie numai cu aceasta variabila (GStreamerRegistryScanner, altfel
# MEDIA_ERR_SRC_NOT_SUPPORTED); demuxerul (dashdemux2) e in imagine. HLS (WEBKIT_GST_ENABLE_HLS_SUPPORT) NU: cu segmente
# MPEG-TS filmul se opreste dupa primele cadre pe placa (probat pe Octagon), iar fara el aplicatiile aleg alt drum.
MEDIU_HBBTV_FLUXURI = (("WEBKIT_GST_ENABLE_DASH_SUPPORT", "1"),)


# navigatorul fara imprumut (modul obisnuit, al modulului de acces, HbbTV fara serverul imprumutului), cu WebKit-ul cu
# video: sink-urile placii scoase din registrul GStreamer al procesului (rangul NONE: autoaudiosink si playbin nu le mai
# aleg), ca un sunet sau o imagine decodate pe procesor sa nu ajunga in audio0/video0 fara imprumut (pe HiSilicon, fara
# maparea memoriei ES, prima scriere e un Oops al nucleului)
MEDIU_FARA_PLACA = (("GST_PLUGIN_FEATURE_RANK", "dvbaudiosink:NONE,dvbvideosink:NONE"),)


BIBLIOTECA_WEBKIT = "/usr/lib/libWPEWebKit-2.0.so.1"
SEMN_QUIRK = b"HDS_DECODOR"          # numele variabilei citite de quirk-ul hdsdvb (peticul 0009 al WebKit-ului)
CALE_ENV = "/usr/bin/env"
_cache_video = {}
_in_cautare = set()
_recuperare = None


def recupereazaLaPornire(uid):
	"""Curatarea proceselor ramase si biblioteca mare, pe un singur lucrator."""
	global _recuperare
	if _recuperare is not None:
		return
	cerere = {"gata": False, "eroare": None}
	_recuperare = cerere
	def lucru():
		try:
			ia_inapoi(uid)
			webkit_cu_video()
		except Exception as eroare:
			cerere["eroare"] = type(eroare).__name__
			_jurnal("recuperarea la pornire: %s" % cerere["eroare"])
		finally:
			cerere["gata"] = True
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception as eroare:
		# Nu lansam navigatorul peste o recuperare care nu a putut porni.
		cerere.update(gata=True, eroare=type(eroare).__name__)
		_jurnal("recuperarea la pornire: %s" % cerere["eroare"])


def recuperareGata():
	return _recuperare is None or (_recuperare["gata"] and _recuperare["eroare"] is None)


def _jurnal(text):
	print("[HdsDecodorWeb] %s" % text)


def webkit_cu_video(cale=BIBLIOTECA_WEBKIT, env=CALE_ENV, numai_stiut=False):
	"""True numai cand WebKit-ul instalat are quirk-ul hdsdvb (video HTML5 pe placa) si /usr/bin/env exista. Fara ele
	imprumutul nu porneste deloc, deci imaginile cu WebKit-ul fara video pornesc navigatorul HbbTV ca pana acum. Cautarea
	in biblioteca (~60 MB, citita pe bucati; ~0,9 s pe Viper 4K V20) se face o data pentru fiecare fisier (dispozitiv, inod, marime,
	data), pe un fir separat la pornirea enigma2 (cauta_in_fundal). numai_stiut=True (firul enigma2): fara cautare; cat
	raspunsul nu e stiut inca (cautarea de la pornire nu s-a terminat, sau biblioteca s-a schimbat de atunci) intoarce None,
	NU False: cine porneste navigatorul il trateaza ca pe True (serverul imprumutului si mediul quirk-ului, sau sink-urile
	placii scoase), fiindca pe un WebKit fara video ele nu schimba nimic, iar pe unul cu video lipsa lor ar lasa filmul sa
	scrie in video0/audio0 fara imprumut (navigatorul aplicatiilor e root)."""
	try:
		if not os.path.exists(env):
			return False
		reala = os.path.realpath(cale)
		st = os.stat(reala)
		cheie = (reala, st.st_dev, st.st_ino, st.st_size, int(st.st_mtime))
		if cheie not in _cache_video:
			stiut = _raspunsTmp(cheie)
			if stiut is not None:
				_cache_video.clear()
				_cache_video[cheie] = stiut
		if cheie not in _cache_video and numai_stiut:
			# cautarea de la pornire inca merge, sau alt fisier decat cel cautat atunci (actualizare, montare peste el):
			# cautarea pleaca pe firul ei (o singura data pe fisier), urmatoarea aplicatie are raspunsul
			if cheie not in _in_cautare:
				cauta_in_fundal(cale, env)
			return None
		if cheie not in _cache_video:
			gasit = _cautaInFisier(reala, SEMN_QUIRK)
			_cache_video.clear()
			_cache_video[cheie] = gasit
			_tineMinteTmp(cheie, gasit)
		return _cache_video[cheie]
	except (OSError, ValueError) as e:
		_jurnal("WebKit: %s" % e)
		return False


# PRF0312B (03.12.2026): cautarea se facea cu mmap.find, care tine lacatul global Python pe toata biblioteca (~60 MB, cu
# citirea paginilor de pe disc): pe ZGEMMA H8.2H Plus firul interfetei a stat ~2,6 s in pornirea modulelor (24 de mostre
# ale firului principal, toate la intrarea intr-o functie, asteptand lacatul). Acum fisierul se citeste pe bucati: read lasa
# lacatul cat asteapta discul, find pe o bucata il tine cateva milisecunde. Raspunsul se tine minte si in RAM (/tmp, pierdut
# la repornirea receptorului), pentru acelasi fisier (cale, dispozitiv, inod, marime, data), deci o repornire a interfetei
# nu mai citeste biblioteca deloc. Rezultatul e acelasi ca inainte.
CACHE_VIDEO_TMP = "/tmp/hds-webkit-video"
BUCATA_CAUTARE = 1 << 20


def _cautaInFisier(cale, semn, bucata=BUCATA_CAUTARE):
	"""True cand semn apare in fisier (si peste granita dintre doua bucati)."""
	n = len(semn)
	coada = b""
	with open(cale, "rb") as f:
		while True:
			date = f.read(bucata)
			if not date:
				return False
			if date.find(semn) >= 0 or (coada and (coada + date[:n - 1]).find(semn) >= 0):
				return True
			coada = date[-(n - 1):] if n > 1 else b""


def _cheieText(cheie):
	return "%s %d %d %d %d" % cheie


def _raspunsTmp(cheie, cale=None):
	"""Raspunsul tinut minte in /tmp pentru acelasi fisier, sau None (si pentru un fisier stricat: atunci se cauta iar)."""
	try:
		with open(cale or CACHE_VIDEO_TMP, "rb") as f:
			rand = f.read(4096).decode("utf-8", "surrogateescape").split("\n")
	except (IOError, OSError, ValueError):
		return None
	if len(rand) >= 2 and rand[0] == _cheieText(cheie) and rand[1] in ("0", "1"):
		return rand[1] == "1"
	return None


def _tineMinteTmp(cheie, gasit, cale=None):
	cale = cale or CACHE_VIDEO_TMP
	try:
		with open(cale + ".nou", "wb") as f:
			f.write(("%s\n%d\n" % (_cheieText(cheie), 1 if gasit else 0)).encode("utf-8", "surrogateescape"))
		os.replace(cale + ".nou", cale)
	except (IOError, OSError, TypeError, ValueError):
		try:
			os.remove(cale + ".nou")
		except OSError:
			pass


def cauta_in_fundal(cale=BIBLIOTECA_WEBKIT, env=CALE_ENV):
	"""webkit_cu_video() pe un fir separat (la pornirea enigma2), ca firul enigma2 sa gaseasca raspunsul gata. Cat merge,
	fisierul e in _in_cautare (webkit_cu_video(numai_stiut=True) nu mai porneste alt fir pentru el)."""
	import threading
	try:
		reala = os.path.realpath(cale)
		st = os.stat(reala)
		cheie = (reala, st.st_dev, st.st_ino, st.st_size, int(st.st_mtime))
	except OSError:
		cheie = None

	def cauta():
		try:
			webkit_cu_video(cale, env)
		finally:
			_in_cautare.discard(cheie)
	if cheie is not None:
		_in_cautare.add(cheie)
	t = threading.Thread(target=cauta, name="HdsDecodorWeb")
	t.daemon = True
	t.start()
	return t


def citeste_rand(rand):
	"""Un rand de la WebKit -> (comanda, argumente) sau None (rand gresit: se ignora). argumente: () sau, la fereastra, cele
	4 texte (le verifica HdsHbbtvPornire.fereastra_valida)."""
	if isinstance(rand, bytes):
		if len(rand) > RAND_MAXIM:
			return None
		try:
			rand = rand.decode("ascii")
		except UnicodeError:
			return None
	if not isinstance(rand, str) or len(rand) > RAND_MAXIM:
		return None
	p = rand.strip().split(" ")
	if p == [CERE] or p == [GATA] or p == [OPRIRE_DISPONIBILA]:
		return p[0], ()
	if len(p) == 5 and p[0] == FEREASTRA and all(x for x in p[1:]):
		return FEREASTRA, tuple(p[1:])
	return None


def mediu_navigator(cale_socket, hbbtv=False):
	"""Prefixul "/usr/bin/env VAR=..." al navigatorului cu decodor, sau [] cand calea nu e buna. hbbtv=True (modul HbbTV)
	adauga MEDIU_HBBTV_FLUXURI (DASH in <video src>)."""
	if not isinstance(cale_socket, str) or not cale_socket.startswith("/tmp/") or len(cale_socket) > 100 or \
			any(c in cale_socket for c in " \t\r\n=\"'\\"):
		return []
	mediu = MEDIU_NAVIGATOR + (MEDIU_HBBTV_FLUXURI if hbbtv else ())
	return ["/usr/bin/env", "HDS_DECODOR=" + cale_socket] + ["%s=%s" % kv for kv in mediu]


def mediu_fara_placa():
	"""Prefixul "/usr/bin/env GST_PLUGIN_FEATURE_RANK=..." al navigatorului cu WebKit-ul cu video, dar fara imprumut."""
	return [CALE_ENV] + ["%s=%s" % kv for kv in MEDIU_FARA_PLACA]


def da_drept(da, gid, dispozitive=DISPOZITIVE, chown=None):
	"""da=True: grupul dispozitivelor devine gid (hdsnav); False: inapoi root. -> True daca toate s-au schimbat. La un
	esec cand se da, cele schimbate se pun inapoi (nimic pe jumatate)."""
	chown = chown or os.chown
	facute = []
	for d in dispozitive:
		try:
			chown(d, -1, gid if da else 0)
			facute.append(d)
		except OSError as e:
			_jurnal("grupul %s: %s" % (d, e))
			if da:
				for f in facute:
					try:
						chown(f, -1, 0)
					except OSError:
						pass
				return False
	return len(facute) == len(dispozitive)


ORICE_UID = object()


def procese_cu_dispozitive(uid, dispozitive=DISPOZITIVE, proc="/proc", listdir=None, readlink=None, uid_proces=None,
		exclus=()):
	"""PID-urile proceselor cu uid-ul dat (ORICE_UID: oricare) care tin deschis unul din dispozitive (/proc/<pid>/fd/*),
	fara cele din exclus."""
	listdir = listdir or os.listdir
	readlink = readlink or os.readlink
	uid_proces = uid_proces or (lambda cale: os.stat(cale).st_uid)
	tinte = set(dispozitive)
	rez = []
	try:
		pids = [p for p in listdir(proc) if p.isdigit() and int(p) not in exclus]
	except OSError:
		return rez
	for pid in pids:
		baza = proc + "/" + pid
		try:
			if uid is not ORICE_UID and uid_proces(baza) != uid:
				continue
			for fd in listdir(baza + "/fd"):
				try:
					if readlink(baza + "/fd/" + fd) in tinte:
						rez.append(int(pid))
						break
				except OSError:
					continue
		except OSError:
			continue
	return rez


def tinute_de_altii(dispozitive=DISPOZITIVE, exclus=None, **cautare):
	"""NAV11: PID-urile proceselor (orice utilizator) care tin deschis video0/audio0, fara enigma2 (exclus, implicit
	procesul de acum). Lista goala = decodorul e liber pentru canal."""
	if exclus is None:
		exclus = (os.getpid(),)
	return procese_cu_dispozitive(ORICE_UID, dispozitive, exclus=tuple(exclus), **cautare)


def nume_procese(pids, proc="/proc"):
	"""NAV11: "pid(nume),..." pentru jurnal (numele din /proc/<pid>/comm), ca sa se vada cine tine decodorul."""
	rez = []
	for p in pids:
		try:
			with open("%s/%d/comm" % (proc, p)) as f:
				rez.append("%d(%s)" % (p, f.read().strip()))
		except (IOError, OSError, ValueError):
			rez.append(str(p))
	return ",".join(rez)


def ia_inapoi(uid, dispozitive=DISPOZITIVE, chown=None, omoara=None, termen_s=None, dormi=None, ceas=None, **cautare):
	"""Sfarsitul imprumutului (si iesirea aplicatiei): grupul inapoi root; procesele lui uid care mai tin dispozitivele
	deschise au intai termen_s (TERMEN_ELIBERARE_S) sa le inchida singure (NAV11: fara niciun semnal, ca sink-ul sa
	apuce VIDEO_STOP), iar cele care tot le tin primesc SIGKILL. Fara procese ramase nu se asteapta deloc.
	-> PID-urile oprite cu SIGKILL."""
	omoara = omoara or os.kill
	dormi = dormi or time.sleep
	ceas = ceas or getattr(time, "monotonic", time.time)
	termen_s = TERMEN_ELIBERARE_S if termen_s is None else termen_s
	da_drept(False, 0, dispozitive, chown)
	if uid is None:
		return []
	pids = procese_cu_dispozitive(uid, dispozitive, **cautare)
	if pids and termen_s > 0:
		_jurnal("procesele %s tin decodorul dupa imprumut: astept sa-l inchida singure (%.1f s)" %
			(",".join(str(p) for p in pids), termen_s))
		pana = ceas() + termen_s
		while pids and ceas() < pana:
			dormi(PAS_ELIBERARE_S)
			pids = procese_cu_dispozitive(uid, dispozitive, **cautare)
		if not pids:
			_jurnal("decodorul inchis curat de procesele ramase")
	for p in pids:
		try:
			omoara(p, getattr(signal, "SIGKILL", 9))
			_jurnal("procesul %d tinea decodorul si dupa %.1f s: oprit" % (p, termen_s))
		except OSError as e:
			_jurnal("procesul %d: %s" % (p, e))
	return pids


def uid_client(conexiune):
	"""uid-ul procesului de la celalalt capat (SO_PEERCRED: struct ucred = pid, uid, gid), sau None."""
	try:
		date = conexiune.getsockopt(socket.SOL_SOCKET, getattr(socket, "SO_PEERCRED", 17), struct.calcsize("3i"))
		return struct.unpack("3i", date)[1]
	except (OSError, AttributeError, struct.error):
		return None


class Ascultator(object):
	"""Ce afla enigma2 (Components/HdsHbbtvPornire.Controlor). Metodele sunt chemate pe firul enigma2."""

	def laDecodorCere(self):
		"""-> True (decodorul e dat: canalul oprit, dreptul dat) sau motivul refuzului (un cuvant)."""
		return "nefacut"

	def laDecodorFereastra(self, argumente):
		"""Dreptunghiul elementului (cele 4 texte, inca neverificate)."""

	def laDecodorGata(self):
		"""Imprumutul s-a terminat (gata sau legatura inchisa)."""


class Server(object):
	"""Serverul imprumutului. notificator(fd, functie) -> obiect cu stop() (in enigma2 eSocketNotifier, vezi Mediu);
	uid_permis: uid-ul lui hdsnav; gid_dosar: grupul dosarului si al socketului (hdsnav)."""

	def __init__(self, asculta, notificator, uid_permis, gid_dosar=None, cale=CALE_SOCKET, fabrica=None, uid_peer=None,
			chown=None):
		self.a = asculta
		self.notificator = notificator
		self.uid_permis = uid_permis
		self.gid_dosar = gid_dosar
		self.cale = cale
		self.fabrica = fabrica or (lambda: socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
		self.uid_peer = uid_peer or uid_client
		self.chown = chown              # None: os.chown, luat la chemare (pe PC os.chown nu exista)
		self._s = self._ns = None
		self._c = self._nc = None
		self._buf = b""
		self.imprumutat = False
		self.poate_opri = False
		self._refuz_spus = None         # HBW1: ultimul refuz scris in jurnal (o data pe motiv schimbat)

	def _refuz(self, motiv, text):
		"""HBW1 (AS244, Lanus): refuzurile serverului ("nu ocupat") lasa un rand in jurnal, o data pe motiv schimbat."""
		if getattr(self, "_refuz_spus", None) != motiv:
			self._refuz_spus = motiv
			_jurnal("cerere refuzata (%s): %s" % (motiv, text))

	def porneste(self):
		"""Dosarul (root:hdsnav 0750), socketul (0660) si ascultarea. -> calea socketului sau None."""
		try:
			d = os.path.dirname(self.cale)
			if not os.path.isdir(d):
				os.makedirs(d, 0o750)
			os.chmod(d, 0o750)
			if self.gid_dosar is not None:
				(self.chown or os.chown)(d, 0, self.gid_dosar)
			try:
				os.unlink(self.cale)
			except OSError as e:
				if e.errno != errno.ENOENT:
					raise
			s = self.fabrica()
			s.bind(self.cale)
			os.chmod(self.cale, 0o660)
			if self.gid_dosar is not None:
				(self.chown or os.chown)(self.cale, 0, self.gid_dosar)
			s.listen(1)
			s.setblocking(False)
		except (OSError, socket.error) as e:
			_jurnal("serverul nu porneste: %s" % e)
			return None
		self._s = s
		self._ns = self.notificator(s.fileno(), self._laConectare)
		return self.cale

	def opreste(self):
		self._inchideClientul(anunta=False)
		if self._ns is not None:
			self._ns.stop()
			self._ns = None
		if self._s is not None:
			try:
				self._s.close()
			except (OSError, socket.error):
				pass
			self._s = None
			try:
				os.unlink(self.cale)
			except OSError:
				pass

	def _scrie(self, conexiune, text):
		if conexiune is None:
			return False
		date = (text + "\n").encode("ascii")
		try:
			return conexiune.send(date) == len(date)
		except (OSError, socket.error):
			return False

	def _laConectare(self, *_):
		try:
			c, _adr = self._s.accept()
		except (OSError, socket.error, AttributeError):
			return
		uid = self.uid_peer(c)
		if uid is None or uid != self.uid_permis:
			_jurnal("legatura refuzata (uid %s)" % uid)
			self._scrie(c, "nu utilizator")
			c.close()
			return
		if self._c is not None:
			# YTF0612A: la trecerea de la un film la altul (reclama -> film: alt pipeline, deci "gata" pe legatura veche si
			# imediat o legatura noua cu "cere") ambele pot fi gata in acelasi poll al enigma2, iar notificatoarele se cheama
			# in ordinea descriptorilor (eMainloop: std::map), deci intai socketul de ascultare: legatura noua era refuzata cu
			# "nu ocupat" (filmul primea eroare de decodare) desi cea veche se terminase. Intai se citeste ce a ramas pe ea.
			self.citeste_ramase()
		if self._c is not None:
			self._refuz("ocupat", "alt proces web tine legatura")
			self._scrie(c, "nu ocupat")
			c.close()
			return
		c.setblocking(False)
		self._c, self._buf = c, b""
		self._nc = self.notificator(c.fileno(), self._laDate)

	def _laDate(self, *_):
		"""-> True cand s-a citit ceva (date sau sfarsitul legaturii), False cand nu era nimic de citit."""
		c = self._c
		if c is None:
			return False
		try:
			date = c.recv(256)
		except (OSError, socket.error) as e:
			if getattr(e, "errno", None) in (errno.EAGAIN, errno.EWOULDBLOCK):
				return False
			date = b""
		if not date:
			self._inchideClientul()
			return True
		self._buf += date
		while b"\n" in self._buf and self._c is not None:
			rand, self._buf = self._buf.split(b"\n", 1)
			self._comanda(rand)
		if len(self._buf) > TAMPON_MAXIM:
			_jurnal("rand prea lung: legatura inchisa")
			self._inchideClientul()
		return True

	def citeste_ramase(self, maxim=16):
		"""NAV11: citeste pe loc ce a trimis WebKit si n-a ajuns inca la notificator ("gata", legatura inchisa), ca
		enigma2 sa stie sigur daca filmul mai tine decodorul inainte sa trimita vreun semnal sau sa porneasca canalul.
		-> self.imprumutat dupa citire."""
		for _i in range(maxim):
			if self._c is None or not self._laDate():
				break
		return self.imprumutat

	def cere_oprire(self):
		"""Ask the borrower to stop its pipelines before the launcher exits. Never releases the loan here."""
		self.citeste_ramase()
		if not self.imprumutat or self._c is None or not self.poate_opri:
			return False
		try:
			# The socket is nonblocking; this short command is sent once, before any exit command.
			if self._c.send(b"opreste\n") != 8:
				_jurnal("oprirea decodorului: comanda incompleta")
				return False
		except (OSError, socket.error):
			_jurnal("oprirea decodorului: legatura nu primeste comanda")
			return False
		_jurnal("oprirea curata a filmului ceruta; astept gata")
		return True

	def _comanda(self, rand):
		c = citeste_rand(rand)
		if c is None:
			_jurnal("rand gresit, ignorat")
			return
		cmd, arg = c
		if cmd == CERE:
			if self.imprumutat:
				self._refuz("imprumutat", "decodorul e deja dat pe aceasta legatura")
				self._scrie(self._c, "nu ocupat")
				return
			inceput = time.monotonic()
			r = self.a.laDecodorCere()
			durata = time.monotonic() - inceput
			if durata >= 1.0:
				_jurnal("decoder loan preparation: %d ms" % int(round(durata * 1000)))
			if r is True:
				self.imprumutat = True
				self._refuz_spus = None
				if durata >= ACK_DEADLINE_S:
					_jurnal("decoder loan preparation exceeded the peer deadline; returning the decoder")
					self._inchideClientul()
					return
				if not self._scrie(self._c, "ok"):
					_jurnal("decoder loan acknowledgement was not delivered; closing the loan")
					self._inchideClientul()
			else:
				self._scrie(self._c, "nu %s" % (r if isinstance(r, str) and r.isalpha() else "refuzat"))
		elif cmd == FEREASTRA:
			if self.imprumutat:
				self.a.laDecodorFereastra(arg)
		elif cmd == OPRIRE_DISPONIBILA:
			self.poate_opri = self.imprumutat
		elif cmd == GATA:
			self._inchideClientul()

	def _inchideClientul(self, anunta=True):
		c, self._c = self._c, None
		if self._nc is not None:
			self._nc.stop()
			self._nc = None
		if c is not None:
			try:
				c.close()
			except (OSError, socket.error):
				pass
		era = self.imprumutat
		self.imprumutat = False
		self.poate_opri = False
		self._refuz_spus = None
		self._buf = b""
		if era and anunta:
			self.a.laDecodorGata()
