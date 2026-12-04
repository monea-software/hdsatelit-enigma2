# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Alegerea stocarii unui plugin cu un candidat care nu se mai poate scrie."""
import errno
import importlib
import os
import sys
import tempfile
import threading
from functools import wraps

_OVERLAY = "Plugins.Extensions.UltraStalker.player_premium_overlays"
_SETARI = "Plugins.Extensions.UltraStalker.ui_screens_settings"
_SETARI_SHA = "c2222824f6faf1215df98563a5215b54e9fba3bd90f1a01cb892d707f5563ef4"
_cacheLock = threading.RLock()
_cautatorOverlay = [None]


def _spatiu(cale):
	"""Octetii liberi, numai dupa o scriere reala de proba in dosarul existent."""
	try:
		cale = os.fsdecode(os.fspath(cale))
		if not os.path.isabs(cale) or not os.path.isdir(cale):
			return None
		v = os.statvfs(cale)
		if v.f_flag & getattr(os, "ST_RDONLY", 1):
			return None
		liber = max(0, v.f_bavail) * v.f_frsize
		if not liber:
			return None
		with tempfile.TemporaryFile(prefix="hds-spatiu-", dir=cale) as proba:
			proba.write(b"\0")
			proba.flush()
		return liber
	except (OSError, TypeError, ValueError):
		return None


def alegeScriibil(original, minFree, default, *candidates):
	"""Pastreaza alegerea pluginului daca e utilizabila; altfel numai un loc real dintre argumentele lui."""
	try:
		ales = original(minFree, default, *candidates)
	except OSError as exc:
		if exc.errno not in (errno.EROFS, errno.EACCES, errno.ENOENT, errno.ENOSPC):
			raise
		ales = None
	if _spatiu(ales) is not None:
		return ales
	# Pragul apartine candidatilor; default este rezerva explicita a apelantului.
	bune = []
	vazute = set()
	for cale in candidates[:16]:
		if not isinstance(cale, (str, bytes)) or cale in vazute:
			continue
		vazute.add(cale)
		liber = _spatiu(cale)
		if liber is not None and liber >= minFree:
			bune.append((liber, cale))
	if bune:
		ales = max(bune, key=lambda rand: rand[0])[1]
	elif _spatiu(default) is not None:
		ales = default
	else:
		raise OSError(errno.EROFS, "No writable storage among the plugin paths", default)
	print("[HdsSpatiuPlugin] PlutoTV: locul ales nu se poate scrie; folosesc", os.fsdecode(ales))
	return ales


def pregateste(categorie, nume):
	"""Inainte de plugin.py: pachetul de baza isi exporta alegerea stocarii."""
	if (categorie, nume) == ("Extensions", "UltraStalker"):
		m = importlib.import_module("Plugins.Extensions.UltraStalker.persistent_cache")
		instaleazaOverlay(m)
		return pregatesteTemporare(m)
	if (categorie, nume) != ("Extensions", "PlutoTV"):
		return False
	m = importlib.import_module("Plugins.Extensions.PlutoTV")
	original = getattr(m, "bigStorage", None)
	if not callable(original) or getattr(original, "hdsScriibil", False):
		return False

	@wraps(original)
	def bigStorage(minFree, default, *candidates):
		return alegeScriibil(original, minFree, default, *candidates)

	bigStorage.hdsScriibil = True
	m.bigStorage = bigStorage
	return True


def pregatesteTemporare(modul, temporar="/tmp", eroareScriere=False):
	"""Numai derivatele refacubile ale sesiunii; biblioteca persistenta ramane pe discul pluginului."""
	if getattr(modul, "_hdsSessionDirectory", None) is not None:
		return False
	vechi = getattr(modul, "VOLATILE_CACHE_ROOT", None)
	if vechi != "/media/hdd/UltraStalker/.sessions/enigma2-%d" % os.getpid() \
			or getattr(modul, "SESSION_CACHE_ROOT", None) != vechi:
		return False
	derivate = {"GENERATED": "generated", "SOURCE_POSTERS": "source_posters", "SOURCE_BACKDROPS": "source_backdrops", "DERIVED": "generated"}
	if any(getattr(modul, nume, None) != os.path.join(vechi, subdir) for nume, subdir in derivate.items()):
		return False
	toate = getattr(modul, "ALL_DIRS", None)
	ready = getattr(modul, "hdd_ready", None)
	if not isinstance(toate, (tuple, list)) or any(not isinstance(cale, str) for cale in toate) or not callable(ready):
		return False
	if not eroareScriere:
		try:
			if ready(force=True):
				return False
		except (OSError, TypeError):
			return False
	liber = _spatiu(temporar)
	if liber is None or liber < 8 * 1024 * 1024:
		raise OSError(errno.ENOSPC, "Temporary graphics cache needs writable space", temporar)
	dosar = tempfile.TemporaryDirectory(prefix="hds-ultrastalker-sesiune-", dir=temporar)
	try:
		nou = os.path.join(dosar.name, ".sessions", "enigma2-%d" % os.getpid())
		os.makedirs(nou, mode=0o700)
		valori = {nume: os.path.join(nou, subdir) for nume, subdir in derivate.items()}
		inlocuiri = {os.path.join(vechi, subdir): valori[nume] for nume, subdir in derivate.items()}
		lista = type(toate)(inlocuiri.get(cale, cale) for cale in toate)
		valori.update(SESSION_CACHE_ROOT=nou, VOLATILE_CACHE_ROOT=nou, ALL_DIRS=lista, _hdsSessionDirectory=dosar)
		modul.__dict__.update(valori)
	except Exception:
		dosar.cleanup()
		raise
	print("[HdsSpatiuPlugin] UltraStalker: grafica sesiunii foloseste locul temporar; biblioteca ramane pe disc")
	return True


def completeazaOverlay(modul, cache):
	"""Reluare o singura data a generarii grafice, numai dupa EROFS in directorul ei."""
	original = getattr(modul, "premium_assets", None)
	if not callable(original) or getattr(original, "hdsCacheScriibil", False):
		return False
	initial = getattr(modul, "GENERATED", None)
	if not isinstance(initial, str) or initial != getattr(cache, "GENERATED", None):
		return False

	@wraps(original)
	def premium_assets(*args, **kwargs):
		vechi = modul.GENERATED
		try:
			return original(*args, **kwargs)
		except OSError as exc:
			if exc.errno != errno.EROFS or not isinstance(exc.filename, (str, bytes)):
				raise
			if not isinstance(vechi, str) or (vechi != initial and vechi != getattr(cache, "GENERATED", None)):
				raise
			cale = os.path.normpath(os.fsdecode(exc.filename))
			radacina = os.path.normpath(vechi)
			if cale != radacina and not cale.startswith(radacina + os.sep):
				raise
			with _cacheLock:
				if getattr(cache, "_hdsSessionDirectory", None) is None:
					pregatesteTemporare(cache, eroareScriere=True)
				nou = getattr(cache, "GENERATED", None)
				if not getattr(cache, "_hdsSessionDirectory", None) or not isinstance(nou, str) or nou == vechi:
					raise
				modul.GENERATED = nou
		# A doua eroare ramane reala. Nu se repeta actiunea utilizatorului sau o cerere de retea.
		return original(*args, **kwargs)

	premium_assets.hdsCacheScriibil = True
	modul.premium_assets = premium_assets
	return True


class _IncarcatorOverlay:
	def __init__(self, original, cache):
		self.original, self.cache = original, cache

	def create_module(self, spec):
		return self.original.create_module(spec) if hasattr(self.original, "create_module") else None

	def exec_module(self, modul):
		self.original.exec_module(modul)
		if modul.__name__ == _SETARI:
			completeazaSetari(modul, self.cache)
		else:
			completeazaOverlay(modul, self.cache)

	def __getattr__(self, nume):
		return getattr(self.original, nume)


class _CautatorOverlay:
	def __init__(self, cache):
		self.cache = cache
		self.local = threading.local()

	def find_spec(self, nume, cale=None, tinta=None):
		if nume not in (_OVERLAY, _SETARI) or getattr(self.local, "activ", False):
			return None
		self.local.activ = True
		try:
			for finder in sys.meta_path:
				if finder is self or not hasattr(finder, "find_spec"):
					continue
				spec = finder.find_spec(nume, cale, tinta)
				if spec is not None:
					if spec.loader is not None and hasattr(spec.loader, "exec_module"):
						spec.loader = _IncarcatorOverlay(spec.loader, self.cache)
					return spec
		finally:
			self.local.activ = False
		return None


def instaleazaOverlay(cache):
	"""Incarcatorul real si toate verificarile lui raman active; UI nu este importat aici."""
	if _cautatorOverlay[0] is None:
		_cautatorOverlay[0] = _CautatorOverlay(cache)
		# Chiar inaintea cautatorilor reali; fiecare dintre ei isi pastreaza verificarile.
		sys.meta_path.insert(0, _cautatorOverlay[0])
	else:
		_cautatorOverlay[0].cache = cache
		if _cautatorOverlay[0] not in sys.meta_path:
			sys.meta_path.insert(0, _cautatorOverlay[0])
	modul = sys.modules.get(_OVERLAY)
	if modul is not None:
		completeazaOverlay(modul, cache)
	modul = sys.modules.get(_SETARI)
	if modul is not None:
		completeazaSetari(modul, cache)


def stergeImaginiSalvate(radacina):
	"""Sterge numai fisiere grafice din cele trei dosare ale bibliotecii de imagini."""
	import stat
	root = os.path.realpath(radacina)
	if os.path.basename(root) != "UltraStalker" or not os.path.isdir(root):
		raise ValueError("biblioteca de imagini necunoscuta")
	numar = 0
	for nume in ("posters", "backdrops", "generated"):
		baza = os.path.join(root, nume)
		if os.path.islink(baza):
			raise ValueError("dosarul imaginilor este o legatura")
		for dosar, copii, fisiere in os.walk(baza, followlinks=False):
			copii[:] = [n for n in copii if not os.path.islink(os.path.join(dosar, n))]
			for fisier in fisiere:
				if os.path.splitext(fisier)[1].lower() not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"):
					continue
				cale = os.path.join(dosar, fisier)
				try:
					if stat.S_ISREG(os.lstat(cale).st_mode):
						os.unlink(cale)
						numar += 1
				except FileNotFoundError:
					pass
	return numar


def completeazaSetari(modul, cache, porneste=None, interfata=None, anunta=None):
	"""Leaga numai confirmarea absenta a versiunii verificate a ecranului."""
	import hashlib
	clasa = getattr(modul, "NovaSettingsScreen", None)
	if not isinstance(clasa, type) or hasattr(clasa, "_confirm_clear_persistent_artwork") or not isinstance(getattr(cache, "ROOT", None), str):
		return False
	try:
		with open(modul.__file__, "rb") as f:
			if hashlib.sha256(f.read()).hexdigest() != _SETARI_SHA:
				return False
	except (OSError, AttributeError):
		return False
	def confirmare(self, alegere):
		if isinstance(alegere, (tuple, list)) and len(alegere) == 2:
			alegere = alegere[1]
		if alegere != "delete" or getattr(self, "_hdsStergereImagini", False):
			return
		trimite = interfata
		if trimite is None:
			from twisted.internet import reactor
			trimite = reactor.callFromThread
		self._hdsStergereImagini = True
		stare = {"inchis": False}
		def inchide():
			stare["inchis"] = True
		self.onClose.append(inchide)
		def gata(numar, esec):
			if stare["inchis"]:
				return
			self._hdsStergereImagini = False
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			text = _("Nu s-au putut șterge toate pozele salvate ale pluginului (afișe și fundaluri). Verifică discul.") if esec else _("Pozele salvate ale pluginului (afișe și fundaluri) au fost șterse: %d.") % numar
			if anunta is not None:
				anunta(text, esec)
			else:
				from Screens.MessageBox import MessageBox
				self.session.open(MessageBox, text, type=MessageBox.TYPE_ERROR if esec else MessageBox.TYPE_INFO)
		def lucru():
			try:
				numar = stergeImaginiSalvate(cache.ROOT)
			except (OSError, ValueError):
				trimite(gata, 0, True)
			else:
				trimite(gata, numar, False)
		try:
			if porneste is not None:
				porneste(lucru)
			else:
				threading.Thread(target=lucru, name="HdsStergereImagini", daemon=True).start()
		except RuntimeError:
			gata(0, True)
	clasa._confirm_clear_persistent_artwork = confirmare
	return True
