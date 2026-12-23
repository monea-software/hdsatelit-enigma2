# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTeletextCopie.py: teletext copies of channels and teletext settings.
#
# The kernel gathers in the background all pages and subpages of the running channel (lib/dvb/hdsteletext.cpp). Here:
#  - tracker: when the carousel is complete (at least 40 s on the channel and each page received twice, i.e.,
#    the carousel has cycled twice; or 75 s with no new page, for large carousels and rare pages), the page copy
#    is written compressed (zlib) to disk if "Automatic copy" is on and the channel copy is missing or older than
#    6 hours. Integration 0.3.0: the old rule (25 s no new SUBPAGE) was not met on large carousels (24 HORAS, 578
#    subpages, no copy in 5 minutes; ARD nothing in 85 s; ZDF only after ~4.5 minutes);
#  - location: on the mounted disk or stick (/media/hdd, /media/usb), otherwise in /etc/enigma2; limited to the chosen
#    space, oldest copies are removed first. /media/hdd is usually a symlink to /run/media/...: mount is verified on the
#    real path (ismount on the link returns False, and copies would end up on internal memory);
#  - list of copies (channel, date, pages), loading a copy into the core (eHdsTeletext.copie: 0 TV, 1 web
#    page), without tuner;
#  - "Refresh": zap to channel (motor rotates itself if needed), complete carousel (rule above), copy, back to the
#    previous channel; at most 10 minutes, and without any teletext page 90 s; on failure, the result states the
#    reason and how many pages were collected (text_rezultat, for TV and web);
#  - list of channels that have teletext (from lamedb, c:02 = teletext PID).
#
# The file does not require enigma2 at load: tests on PC give their kernel, clock and folder.
import hashlib
import io
import json
import os
import time
import zlib

DOSARE_DISC = ("/media/hdd", "/media/usb")
DOSAR_FLASH = "/etc/enigma2"
SUBDOSAR = "hdsteletext"
INDEX = "index.json"
SPATII_MB = ("5", "10", "20", "50", "100")
SPATIU_IMPLICIT_MB = "20"
VARSTA_MAX_S = 6 * 3600         # automatic copy is redone after 6 hours
PE_CANAL_MIN_S = 40             # complete carousel: at least this long on the channel
TRECERI_COMPLETE = 2            # and each page received at least this many times (carousel cycled twice)
FARA_PAGINI_NOI_S = 75          # or this long with no new page (large carousels, pages no longer sent)
REIMPROSPATARE_MAX_S = 600      # refresh stops after 10 minutes
FARA_TELETEXT_S = 90            # refresh stops after this long on the channel without any teletext page
PAS_MS = 5000
MOTIV_INREGISTRARE = "inregistrare"
MOTIV_TIMP = "timp"
MOTIV_FARA_TELETEXT = "fara_teletext"
MOTIV_ZAP = "zap"


def N_(text):
	"""Marker for xgettext (--keyword=N_): text is translated when displayed (text_rezultat)."""
	return text


TEXT_TIMP = N_("Copia nu s-a reîmprospătat: în %(minute)d minute teletextul canalului nu s-a strâns tot. Pagini strânse: %(pagini)d.")
TEXT_FARA_TELETEXT = N_("Copia nu s-a reîmprospătat: în %(secunde)d de secunde canalul nu a trimis nicio pagină de teletext (fără semnal sau fără teletext).")
TEXT_ZAP = N_("Copia nu s-a reîmprospătat: receptorul nu a putut trece pe canal.")


def setari():
	"""config.plugins.hdsteletext (done once): hd (smooth teletext), outline, shadow, relief, copie_automata,
	space (MB), over (type chosen on TV)."""
	from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigSelection
	import Plugins.Plugin  # noqa: F401  (config.plugins)
	try:
		return config.plugins.hdsteletext
	except (KeyError, AttributeError):     # ConfigSubsection raises KeyError for an unknown name
		pass
	s = ConfigSubsection()
	config.plugins.hdsteletext = s
	# Smooth teletext (internal name remained hd, so whoever chose it and saved it as "Teletext HD" stays on it) disabled by
	# default (integration 0.3.0): on ARM an HD page takes 310-736 ms (ARD, ZDF) and 0.9-1.6 s (TVR), above the 300 ms
	# threshold; classic 140-180 ms.
	s.hd = ConfigYesNo(default=False)
	# outline (only around light-colored areas), letter shadow, and relief shapes (only for smooth)
	# are options, disabled by default; previously outline and shadow were applied automatically, without settings, so after
	# update they are disabled for everyone
	s.contur = ConfigYesNo(default=False)
	s.umbra = ConfigYesNo(default=False)
	s.relief = ConfigYesNo(default=False)
	s.copie_automata = ConfigYesNo(default=True)
	s.spatiu = ConfigSelection(default=SPATIU_IMPLICIT_MB, choices=[(m, "%s MB" % m) for m in SPATII_MB])
	s.peste = ConfigYesNo(default=False)
	return config.plugins.hdsteletext


def _nucleu(viu=True, loc=0):
	try:
		from enigma import eHdsTeletext
	except ImportError:
		return None
	return eHdsTeletext.getInstance() if viu else eHdsTeletext.copie(loc)


# ---------------------------------------------------------------- location and index

def montat(cale):
	"""Mounted path, and when it is a link: /media/hdd is usually a link to /run/media/<label>-sda1, and
	os.path.ismount on the link returns False."""
	return os.path.ismount(os.path.realpath(cale))


def dosar(baze=DOSARE_DISC, flash=DOSAR_FLASH, montat=None):
	"""Copies folder: on the first mounted and writable disk or stick, otherwise in /etc/enigma2."""
	montat = montat or globals()["montat"]
	for b in baze:
		try:
			if montat(b) and os.access(b, os.W_OK):
				return os.path.join(b, SUBDOSAR)
		except OSError:
			continue
	return os.path.join(flash, SUBDOSAR)


def nume_fisier(ref):
	return hashlib.md5(ref.encode("utf-8", "replace")).hexdigest()[:16] + ".ttx"


def citeste_index(d):
	try:
		with io.open(os.path.join(d, INDEX), encoding="utf-8") as f:
			date = json.load(f)
		if isinstance(date, dict) and isinstance(date.get("copii"), dict):
			return date
	except (IOError, OSError, ValueError):
		pass
	return {"copii": {}}


def _scrie_atomic(cale, octeti):
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except OSError:
		# disk not writable (full, removed, mounted read-only after errors): no half-written .new file remains
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def scrie_index(d, index):
	_scrie_atomic(os.path.join(d, INDEX), json.dumps(index, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8"))


def copii(d=None):
	"""List of copies, by channel name: [{"ref", "name", "date", "pages", "subpages", "bytes", "file"}]."""
	d = d or dosar()
	for incercare in range(2):
		index = citeste_index(d)
		lista = []
		lipsa = False
		for ref, c in index["copii"].items():
			if os.path.isfile(os.path.join(d, c.get("fisier", ""))):
				e = dict(c)
				e["ref"] = ref
				lista.append(e)
			else:
				lipsa = True
		if not lipsa:
			break
	lista.sort(key=lambda e: (e.get("nume", "").lower(), -e.get("data", 0)))
	return lista


def copia(ref, d=None):
	for c in copii(d):
		if c["ref"] == ref:
			return c
	return None


def margineste(d, index, max_octeti, sterge_fisiere=True):
	"""Remove oldest copies until all fit in the chosen space. -> deleted references."""
	sterse = []
	copii_dupa_data = sorted(index["copii"].items(), key=lambda kv: kv[1].get("data", 0))
	total = sum(c.get("octeti", 0) for _, c in copii_dupa_data)
	while total > max_octeti and len(copii_dupa_data) > 1:
		ref, c = copii_dupa_data.pop(0)
		if sterge_fisiere:
			try:
				os.remove(os.path.join(d, c.get("fisier", "")))
			except OSError:
				pass
		total -= c.get("octeti", 0)
		del index["copii"][ref]
		sterse.append(ref)
	return sterse


def _max_octeti():
	try:
		return int(setari().spatiu.value) * 1024 * 1024
	except Exception:
		return int(SPATIU_IMPLICIT_MB) * 1024 * 1024


import threading
_lacatCopii = threading.RLock()


def salveaza(ref, nume, nucleu=None, d=None, acum=None, max_octeti=None):
	with _lacatCopii:
		return _salveaza(ref, nume, nucleu, d, acum, max_octeti)


def _aceiasiOcteti(cale, date):
	try:
		with open(cale, "rb") as f:
			return f.read(len(date) + 1) == date
	except OSError:
		return False


def _identitateDosar(d):
	s = os.stat(d)
	return s.st_dev, s.st_ino


def _curataCopii(d, index):
	"""Only own non-indexed payloads, including a generation left after an interruption."""
	folosite = {c.get("fisier") for c in index["copii"].values()}
	try:
		for nume in os.listdir(d):
			parti = nume[:-4].split("-") if nume.endswith(".ttx") else []
			propriu = (len(parti) in (1, 2) and len(parti[0]) == 16
				and (len(parti) == 1 or len(parti[1]) == 64)
				and all(c in "0123456789abcdef" for p in parti for c in p))
			if propriu and nume not in folosite:
				try:
					os.remove(os.path.join(d, nume))
				except OSError:
					pass
	except OSError:
		pass


def _salveaza(ref, nume, nucleu=None, d=None, acum=None, max_octeti=None):
	n = nucleu if nucleu is not None else _nucleu()
	if n is None or not ref:
		return None
	pid, pagini, subpagini = n.stare()[:3]
	if pid <= 0 or subpagini <= 0:
		return None
	d = d or dosar()
	# On the receiver, the descriptor keeps all operations on the same directory even if the mount disappears
	# or the path is taken by another medium between payload writing and index confirmation.
	if os.name == "posix":
		try:
			os.makedirs(d, exist_ok=True)
			fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
		except OSError:
			return None
		try:
			return _salveazaInDosar(ref, nume, n, "/proc/self/fd/%d" % fd, acum, max_octeti)
		finally:
			os.close(fd)
	return _salveazaInDosar(ref, nume, n, d, acum, max_octeti)


def _salveazaInDosar(ref, nume, nucleu=None, d=None, acum=None, max_octeti=None):
	"""Copy of current channel pages (live core) -> {"ref", "name", "date", ...} or None (no pages)."""
	n = nucleu if nucleu is not None else _nucleu()
	if n is None or not ref:
		return None
	pid, pagini, subpagini = n.stare()[:3]
	if pid <= 0 or subpagini <= 0:
		return None
	date = zlib.compress(n.exporta(), 6)
	d = d or dosar()
	try:
		os.makedirs(d, exist_ok=True)
		mediu = _identitateDosar(d)
	except OSError:
		return None
	index = citeste_index(d)
	confirmate = {c.get("fisier") for c in index["copii"].values()}
	veche = index["copii"].get(ref) or {}
	fisier_vechi = veche.get("fisier", "")
	identica = bool(fisier_vechi) and _aceiasiOcteti(os.path.join(d, fisier_vechi), date)
	# New generation does not overwrite the file indicated by the index. The index is the confirmation point.
	fisier = fisier_vechi if identica else "%s-%s.ttx" % (nume_fisier(ref)[:-4], hashlib.sha256(date).hexdigest())
	info = {"nume": nume or "", "data": int(acum if acum is not None else time.time()), "pagini": pagini,
		"subpagini": subpagini, "octeti": len(date), "fisier": fisier, "pid": pid}
	# date remains the last check, for TV, web, 6-hour rule, and old copy removal.
	info["data_continut"] = veche.get("data_continut", veche.get("data", info["data"])) if identica else info["data"]
	try:
		if _identitateDosar(d) != mediu:
			return None
		if not identica and not _aceiasiOcteti(os.path.join(d, fisier), date):
			_scrie_atomic(os.path.join(d, fisier), date)
		if _identitateDosar(d) != mediu or not os.path.isfile(os.path.join(d, fisier)):
			return None
		index["copii"][ref] = info
		# Do not delete anything from the old index until the new one is successfully written.
		margineste(d, index, max_octeti if max_octeti is not None else _max_octeti(), sterge_fisiere=False)
		scrie_index(d, index)
	except OSError:
		# disk not writable: no copy, and the interface (automatic copy runs from tracker) continues. We do not
		# keep a new unconfirmed payload when the medium is still the same.
		try:
			if fisier not in confirmate and _identitateDosar(d) == mediu:
				os.remove(os.path.join(d, fisier))
		except OSError:
			pass
		return None
	try:
		if _identitateDosar(d) != mediu:
			return None
	except OSError:
		return None
	_curataCopii(d, index)
	if ref not in index["copii"]:
		return None
	rez = dict(info)
	rez["ref"] = ref
	return rez


def sterge(ref, d=None):
	with _lacatCopii:
		return _sterge(ref, d)


def _sterge(ref, d=None):
	d = d or dosar()
	index = citeste_index(d)
	c = index["copii"].pop(ref, None)
	if c is None:
		return False
	try:
		os.remove(os.path.join(d, c.get("fisier", "")))
	except OSError:
		pass
	try:
		scrie_index(d, index)
	except OSError:
		return False
	return True


def octeti_copie(ref, d=None):
	"""Uncompressed copy (core format) or None."""
	c, date = _citesteCopia(ref, d)
	return date


def _citesteCopia(ref, d=None):
	"""Bytes and metadata of the same generation, without waiting for the writing worker."""
	d = d or dosar()
	for incercare in range(2):
		c = citeste_index(d)["copii"].get(ref)
		if not c:
			return None, None
		try:
			with open(os.path.join(d, c["fisier"]), "rb") as f:
				date = zlib.decompress(f.read())
			info = dict(c)
			info["ref"] = ref
			return info, date
		except (IOError, OSError, KeyError, zlib.error):
			# Generation read from index may have just been replaced and cleaned.
			pass
	return None, None


def incarca(ref, loc=0, d=None, nucleu=None):
	"""Channel copy in core (0 TV, 1 web page), without tuner. -> copy information or None."""
	info, date = _citesteCopia(ref, d)
	n = nucleu if nucleu is not None else _nucleu(False, loc)
	if date is None or n is None:
		return None
	if n.incarca(date) < 0:
		return None
	return info


def data_text(secunde):
	try:
		return time.strftime("%d.%m.%Y %H:%M", time.localtime(int(secunde)))
	except (TypeError, ValueError, OverflowError):
		return ""


# ---------------------------------------------------------------- channels with teletext

def canale_cu_teletext(lamedb="/etc/enigma2/lamedb"):
	"""TV channels from lamedb that have teletext (c:02): [(ref, name)], by name."""
	try:
		from Components import HdsIndexCanale
		with io.open(lamedb, encoding="utf-8", errors="replace") as f:
			canale = HdsIndexCanale.citeste_lamedb(f.read())
	except Exception:
		return []
	lista = [(c.ref, c.nume) for c in canale if getattr(c, "ttx_lamedb", False) and not getattr(c, "radio", False)]
	lista.sort(key=lambda x: (x[1] or "").lower())
	return lista


# ---------------------------------------------------------------- tracker (background)

def ref_salvabila(ref):
	"""Copies only for channels (DVB or http stream), not for recorded files."""
	if not ref or not ref.startswith("1:"):
		return False
	cale = ref.split(":", 10)[10] if ref.count(":") >= 10 else ""
	return not cale.startswith("/")


class Urmaritor(object):
	"""Tracks the carousel of the running channel; automatic copy; refresh. A single object (start())."""

	def __init__(self, session=None, nucleu=None, ceas=time.time):
		self.session = session
		self.nucleu = nucleu
		self.ceas = ceas
		self.ref = None
		self.nume = ""
		self.inceput = 0
		self.ultima_crestere = 0        # when the last new page appeared
		self.subpagini = 0
		self.pagini = 0
		self.versiuni = {}              # page -> its version at the previous step (increases when the page comes again)
		self.treceri = {}               # page -> how many times it has been received since we are on the channel
		self.salvat = False
		self.complet = False
		self.reimprospatare = None      # {"ref", "back", "start", "done"}
		self.timer = None
		self._copieInCurs = None
		self._decizieCopie = None

	def _n(self):
		return self.nucleu if self.nucleu is not None else _nucleu()

	def _ref_acum(self):
		try:
			r = self.session.nav.getCurrentlyPlayingServiceReference()
			if r is None:
				return None, ""
			from ServiceReference import ServiceReference
			return r.toString(), ServiceReference(r).getServiceName() or ""
		except Exception:
			return None, ""

	def porneste_ceasul(self):
		from enigma import eTimer
		self.timer = eTimer()
		self.timer.callback.append(self.pas)
		self.timer.start(PAS_MS, False)

	def stare(self):
		return {"ref": self.ref, "nume": self.nume, "complet": self.complet, "subpagini": self.subpagini,
			"pagini": self.pagini,
			"secunde": int(self.ceas() - self.inceput) if self.ref else 0,
			"reimprospatare": dict((k, v) for k, v in self.reimprospatare.items() if k != "cb") if self.reimprospatare else None}

	def pas(self, ref=None, nume=None):
		"""Called at 5 s (or from tests with given ref and name)."""
		explicit = ref is not None
		if ref is None:
			ref, nume = self._ref_acum()
		acum = self.ceas()
		n = self._n()
		if ref != self.ref:
			self.ref, self.nume = ref, nume or ""
			self.inceput = self.ultima_crestere = acum
			self.subpagini = self.pagini = 0
			self.versiuni = {}
			self.treceri = {}
			self.salvat = False
			self.complet = False
		salvata = None
		copiere = self._copieInCurs
		if copiere is not None and copiere["gata"]:
			self._copieInCurs = None
			if copiere["vizita"] == (self.ref, self.inceput):
				salvata = copiere["rezultat"]
				self.salvat = salvata is not None
		st = n.stare() if n is not None else (-1, 0, 0)
		pid, subpagini = st[0], st[2]
		if pid <= 0 or not ref_salvabila(ref):
			self.complet = False
			self.pagini = self.subpagini = 0
			return self._reimprospatare_pas(acum, salvata)
		self.subpagini = subpagini
		r = self.reimprospatare
		if (self.salvat and self.complet and subpagini > 0 and st[1] == self.pagini
				and not (r and r["ref"] == ref and not r.get("gata"))):
			# visit copy is done (or doesn't need to be done), carousel is complete and no page has appeared: counting
			# passes page by page (one call to the core for each of the up to ~800 pages, at 5 s, while the user watches the
			# channel) no longer changes anything, because passes only increase. It counts again when the number of pages
			# in the core changes (a new page makes the carousel incomplete until it comes a second time) and on
			# a refresh on the same channel (saved = False).
			return self._reimprospatare_pas(acum, salvata)
		pagini = self._numara_treceri(n, acum)
		self.pagini = len(pagini)
		self.complet = subpagini > 0 and acum - self.inceput >= PE_CANAL_MIN_S and (
			self._toate_primite_de_doua_ori(pagini) or acum - self.ultima_crestere >= FARA_PAGINI_NOI_S)
		if self.complet and not self.salvat:
			r = self.reimprospatare
			fortat = r is not None and r["ref"] == ref and not r.get("gata")
			necesara = True if fortat else (self._automat_trebuie(ref, acum) if explicit else self._automatInFundal(ref, acum))
			if necesara is None:
				return self._reimprospatare_pas(acum, salvata)
			if necesara:
				if explicit:
					salvata = salveaza(ref, self.nume, n, acum=acum)
					self.salvat = salvata is not None
				elif self._copieInCurs is None:
					self._copiazaInFundal(n, acum)
			else:
				self.salvat = True       # nothing to do on this visit (copy is fresh or automatic copy is disabled)
		return self._reimprospatare_pas(acum, salvata)

	def _copiazaInFundal(self, n, acum):
		# The core is touched only here, on the interface. The worker receives an independent snapshot.
		stare = tuple(n.stare()[:3])
		date = bytes(n.exporta())
		limita = _max_octeti()
		ref, nume = self.ref, self.nume
		copiere = {"vizita": (ref, self.inceput), "gata": False, "rezultat": None}
		self._copieInCurs = copiere
		def scrie():
			try:
				class Fotografie:
					def stare(self):
						return stare
					def exporta(self):
						return date
				copiere["rezultat"] = salveaza(ref, nume, Fotografie(), acum=acum, max_octeti=limita)
			except Exception as e:
				print("[HdsTeletextCopie] copia in fundal: %s" % type(e).__name__)
			finally:
				copiere["gata"] = True
		try:
			import _thread
			_thread.start_new_thread(scrie, ())
		except Exception:
			self._copieInCurs = None

	def _numara_treceri(self, n, acum):
		"""Current pages; for each, how many times it arrived: its version (lib/dvb/hdsteletext.cpp, versiunePagina)
		increases with every packet received, so a version changed between two steps (5 s) = page arrived again."""
		try:
			pagini = list(n.pagini())
		except Exception:
			return []
		for p in pagini:
			if self.treceri.get(p, 0) >= TRECERI_COMPLETE:
				# already received twice: for the complete carousel it no longer matters (passes only increase); without the
				# call to the core for each of the up to ~800 pages at each step (measured in process on Octagon SF8008)
				continue
			try:
				v = n.versiune(p)
			except Exception:
				v = 0
			vechi = self.versiuni.get(p)
			if vechi is None:
				self.treceri[p] = 1
				self.ultima_crestere = acum
			elif v != vechi:
				self.treceri[p] = self.treceri.get(p, 1) + 1
			self.versiuni[p] = v
		return pagini

	def _toate_primite_de_doua_ori(self, pagini):
		t = self.treceri
		return bool(pagini) and not [p for p in pagini if t.get(p, 0) < TRECERI_COMPLETE]

	def _automat_trebuie(self, ref, acum):
		try:
			if not setari().copie_automata.value:
				return False
		except Exception:
			pass
		c = citeste_index(dosar())["copii"].get(ref)
		return c is None or acum - c.get("data", 0) >= VARSTA_MAX_S

	def _automatInFundal(self, ref, acum):
		"""Reading the index does not occupy the UI clock; an old decision does not touch the new channel."""
		vizita = (ref, self.inceput)
		stare = self._decizieCopie
		if stare is not None:
			if not stare['gata']:
				return None
			self._decizieCopie = None
			if stare['vizita'] == vizita:
				return stare['necesara']
		try:
			if not setari().copie_automata.value:
				return False
		except Exception:
			pass
		stare = {'vizita': vizita, 'gata': False, 'necesara': True}
		self._decizieCopie = stare
		def citeste():
			try:
				c = citeste_index(dosar())['copii'].get(ref)
				stare['necesara'] = c is None or acum - c.get('data', 0) >= VARSTA_MAX_S
			except Exception as e:
				print('[HdsTeletextCopie] indexul in fundal: %s' % type(e).__name__)
			finally:
				stare['gata'] = True
		try:
			import _thread
			_thread.start_new_thread(citeste, ())
		except Exception:
			self._decizieCopie = None
		return None

	# ------------------------------------------------------------ refresh

	def reimprospateaza(self, ref, gata=None):
		"""Zap to channel, one complete carousel pass, copy, then back. done(result) at the end:
		{"ok", "ref", "copy"} or {"ok": False, "reason"}."""
		# a recording in progress: do not change channel (its tuner is not taken, especially at night, started from web)
		try:
			inregistrari = self.session.nav.getRecordings()
		except Exception:
			inregistrari = None
		if inregistrari:
			self.reimprospatare = {"ref": ref, "inapoi": None, "inceput": self.ceas(), "gata": True,
				"rezultat": {"ok": False, "motiv": MOTIV_INREGISTRARE}}
			if gata is not None:
				gata({"ok": False, "ref": ref, "copie": None, "motiv": MOTIV_INREGISTRARE})
			return False
		inapoi, _ = self._ref_acum()
		self.reimprospatare = {"ref": ref, "inapoi": inapoi, "inceput": self.ceas(), "gata": False, "cb": gata}
		if ref != inapoi:
			try:
				from enigma import eServiceReference
				self.session.nav.playService(eServiceReference(ref))
			except Exception as e:
				print("[HdsTeletextCopie] reimprospatare, zap:", e)
				self._termina(False, MOTIV_ZAP)
				return False
		else:
			self.salvat = False        # same channel: copy is done again at complete carousel
		return True

	def _reimprospatare_pas(self, acum, salvata):
		r = self.reimprospatare
		if not r or r.get("gata"):
			return salvata
		if salvata is not None and salvata.get("ref") == r["ref"]:
			self._termina(True, "", salvata)
		elif self.ref == r["ref"] and self.pagini <= 0 and acum - r["inceput"] > FARA_TELETEXT_S:
			self._termina(False, MOTIV_FARA_TELETEXT)
		elif acum - r["inceput"] > REIMPROSPATARE_MAX_S:
			self._termina(False, MOTIV_TIMP)
		return salvata

	def _termina(self, ok, motiv, copie=None):
		r = self.reimprospatare
		r["gata"] = True
		pe_canal = self.ref == r["ref"]
		cifre = {"pagini": self.pagini if pe_canal else 0, "subpagini": self.subpagini if pe_canal else 0,
			"secunde": int(self.ceas() - r["inceput"])}
		if r.get("inapoi") and r["inapoi"] != r["ref"]:
			try:
				from enigma import eServiceReference
				self.session.nav.playService(eServiceReference(r["inapoi"]))
			except Exception:
				pass
		cb = r.pop("cb", None)
		rez = {"ok": ok, "ref": r["ref"], "copie": copie, "motiv": motiv}
		rez.update(cifre)
		r["rezultat"] = {"ok": ok, "motiv": motiv}
		r["rezultat"].update(cifre)
		if cb is not None:
			try:
				cb(rez)
			except Exception as e:
				print("[HdsTeletextCopie] reimprospatare:", e)


def text_rezultat(rez, tr=None):
	"""Human-readable text of a failed refresh (TV and web page), translated with tr (implicit _ from enigma2);
	"" when the reason does not have its own text (then the screen says the general text)."""
	if tr is None:
		try:
			tr = _  # noqa: F821  (set by enigma2 in builtins)
		except NameError:
			tr = N_
	motiv = (rez or {}).get("motiv")
	if motiv == MOTIV_TIMP:
		return tr(TEXT_TIMP) % {"minute": REIMPROSPATARE_MAX_S // 60, "pagini": int(rez.get("pagini") or 0)}
	if motiv == MOTIV_FARA_TELETEXT:
		return tr(TEXT_FARA_TELETEXT) % {"secunde": FARA_TELETEXT_S}
	if motiv == MOTIV_ZAP:
		return tr(TEXT_ZAP)
	return ""


_URMARITOR = []


def porneste(session):
	"""Started once, from the bar (Screens/InfoBar.py)."""
	if _URMARITOR:
		return _URMARITOR[0]
	u = Urmaritor(session)
	try:
		setari()
		u.porneste_ceasul()
	except Exception as e:
		print("[HdsTeletextCopie] urmaritorul nu porneste:", e)
	_URMARITOR.append(u)
	return u


def urmaritor():
	return _URMARITOR[0] if _URMARITOR else None
