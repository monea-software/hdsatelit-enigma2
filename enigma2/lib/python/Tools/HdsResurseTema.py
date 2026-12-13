# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Verificari de resurse statice pregatite in afara firului GUI."""
from contextvars import ContextVar
from os import path
import os
import stat
from threading import BoundedSemaphore, Event, Thread

MAX_CAI = 2048
MAX_URMARIRI = 256
_locuri = BoundedSemaphore(2)
_activa = ContextVar("hds_resurse_tema", default=None)
_generatie = 0


class ResurseSchimbate(Exception):
	pass


def invalideaza():
	global _generatie
	_generatie += 1


def activa():
	return _activa.get() is not None


def _refuza():
	# Fallbackul sincron nu trebuie sa regaseasca raspunsul vechi in alte cacheuri.
	from sys import modules
	invalideaza()
	skin = modules.get("skin")
	if skin is not None:
		getattr(skin, "_caiPoze", {}).clear()
	directoare = modules.get("Tools.Directories")
	if directoare is not None:
		directoare.golestePictograme()
	memorie = modules.get("Tools.HdsCautareTema")
	if memorie is not None:
		memorie.invalideaza()


def consulta(fel, cale):
	foto = _activa.get()
	return foto.citeste(fel, cale) if foto is not None else (False, None)


class _Urmarire:
	"""Notificari locale; legaturile si sistemele neacoperite folosesc fallback."""
	def __init__(self, cai):
		import ctypes
		import select
		self.fd = -1
		self.fdMontari = -1
		self.nume = {}
		lib = ctypes.CDLL(None, use_errno=True)
		lib.inotify_init1.argtypes = [ctypes.c_int]
		lib.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
		lib.statfs.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
		self.fd = lib.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
		if self.fd < 0:
			raise OSError(ctypes.get_errno(), "inotify_init1")
		try:
			self.fdMontari = os.open("/proc/self/mounts", os.O_RDONLY | os.O_CLOEXEC)
			self.montari = select.poll()
			self.montari.register(self.fdMontari, select.POLLPRI | select.POLLERR)
			vazute = set()
			def urmareste(cale, nume):
				if cale not in vazute:
					if len(vazute) >= MAX_URMARIRI:
						raise ValueError("limita urmarire")
					buf = ctypes.create_string_buffer(256)
					if lib.statfs(os.fsencode(cale), buf) != 0:
						raise OSError(ctypes.get_errno(), "statfs")
					fel = ctypes.c_long.from_buffer(buf).value & 0xffffffff
					if fel not in (0xef53, 0x01021994, 0x794c7630, 0x58465342, 0x9123683e):
						raise ValueError("filesystem fara contract local")
					vazute.add(cale)
				wd = lib.inotify_add_watch(self.fd, os.fsencode(cale), 0x00000fce)
				if wd < 0:
					raise OSError(ctypes.get_errno(), "inotify_add_watch")
				self.nume.setdefault(wd, set()).add(nume)
			for cale in cai:
				dosar = os.path.sep
				for parte in cale.split(os.path.sep)[1:]:
					urmareste(dosar, os.fsencode(parte))
					urmator = path.join(dosar, parte)
					try:
						st = os.lstat(urmator)
					except FileNotFoundError:
						break
					if stat.S_ISLNK(st.st_mode):
						raise ValueError("legatura necesita resolverul sincron")
					if not stat.S_ISDIR(st.st_mode):
						urmareste(urmator, None)
						break
					dosar = urmator
		except BaseException:
			self.inchide()
			raise

	def valida(self):
		import struct
		if self.fd < 0:
			return False
		if self.montari.poll(0):
			return False
		# Buget finit inclusiv sub o furtuna de evenimente fara legatura cu tema.
		for _i in range(4):
			try:
				data = os.read(self.fd, 65536)
			except BlockingIOError:
				return True
			except OSError:
				return False
			if not data:
				return False
			at = 0
			while at + 16 <= len(data):
				wd, mask, _cookie, size = struct.unpack_from("iIII", data, at)
				if at + 16 + size > len(data):
					return False
				nume = data[at + 16:at + 16 + size].split(b"\0", 1)[0]
				if mask & 0x0000fc00 or not nume or nume in self.nume.get(wd, ()):
					return False
				at += 16 + size
			if at != len(data):
				return False
		return False

	def inchide(self):
		fd, self.fd = self.fd, -1
		montari, self.fdMontari = self.fdMontari, -1
		if fd >= 0:
			os.close(fd)
		if montari >= 0:
			os.close(montari)


class Fotografie:
	def __init__(self, rezultate, urmarire, semn):
		self.rezultate, self.urmarire, self.semn = rezultate, urmarire, semn

	def verifica(self, semn=None):
		if (semn is not None and semn != self.semn) or not self.urmarire.valida():
			self.inchide()
			_refuza()
			raise ResurseSchimbate("resursele temei s-au schimbat")

	def citeste(self, fel, cale):
		self.verifica()
		if not isinstance(cale, str) or ".." in cale.replace("\\", "/").split("/"):
			return False, None
		cheie = (fel, path.abspath(cale))
		return (True, self.rezultate[cheie]) if cheie in self.rezultate else (False, None)

	def inchide(self):
		self.urmarire.inchide()


class Cerere:
	def __init__(self, cai, semn, acces=os.access, fisier=path.isfile, urmaritor=_Urmarire):
		self.gata, self.oprita = Event(), Event()
		self.fotografie = None
		cai = tuple(cai)
		if any(".." in c.replace("\\", "/").split("/") for c in cai):
			self.gata.set()
			return
		cai = tuple(dict.fromkeys(path.abspath(c) for c in cai))
		if not cai or len(cai) > MAX_CAI or not _locuri.acquire(False):
			self.gata.set()
			return
		def lucreaza():
			urmarire = None
			try:
				urmarire = urmaritor(cai)
				rezultate = {}
				for cale in cai:
					if self.oprita.is_set():
						return
					rezultate["r", cale] = acces(cale, os.R_OK)
					if self.oprita.is_set():
						return
					rezultate["isfile", cale] = fisier(cale)
				if not urmarire.valida():
					return
				self.fotografie = Fotografie(rezultate, urmarire, semn)
				urmarire = None
				if self.oprita.is_set():
					self.fotografie.inchide()
			except Exception:
				# Fara inotify, permisiuni, limita, legaturi: API-ul sincron ramane disponibil.
				pass
			finally:
				if urmarire is not None:
					urmarire.inchide()
				_locuri.release()
				self.gata.set()
		try:
			Thread(target=lucreaza, name="HdsResurseTema", daemon=True).start()
		except Exception:
			_locuri.release()
			self.gata.set()

	def anuleaza(self):
		self.oprita.set()
		if self.fotografie is not None:
			self.fotografie.inchide()


def semnTema():
	from Tools import Directories as D
	from Components.config import config
	return (_generatie, tuple(sorted(D.defaultPaths.items())),
		config.skin.primary_skin.value,
		getattr(getattr(config.skin, "display_skin", None), "value", ""),
		getattr(getattr(getattr(config, "osd", None), "language", None), "value", ""),
		D._inaltimeEcran(0), D._inaltimeEcran(1))


def planifica(nume_prefixe):
	"""Superset finit al cailor citite de resolver, fara acces la filesystem."""
	from Tools import Directories as D
	rad = D.defaultPaths[D.SCOPE_SKIN][0]
	cfg = D.defaultPaths[D.SCOPE_CONFIG][0]
	lcd = D.defaultPaths[D.SCOPE_LCDSKIN][0]
	tema, afisaj = D._dosarSkin("primary_skin"), D._dosarSkin("display_skin")
	dosare = [cfg, path.join(cfg, tema), path.join(cfg, "skin_common"), rad,
		D.defaultPaths[D.SCOPE_SKIN_IMAGE][0],
		path.join(rad, tema), path.join(rad, "HDSatelit"), path.join(rad, "skin_default"),
		path.join(rad, "skin_fallback_%d" % D._inaltimeEcran(0)), lcd,
		path.join(cfg, "display", afisaj), path.join(cfg, "display", "skin_common"),
		path.join(lcd, afisaj), path.join(rad, afisaj), D.defaultPaths[D.SCOPE_FONTS][0],
		path.join(cfg, "fonts"), path.join(cfg, tema, "fonts"),
		path.join(cfg, "skin_common", "fonts"), path.join(rad, tema, "fonts"),
		path.join(rad, "skin_default", "fonts"), path.join(lcd, afisaj, "fonts")]
	from Components.config import config
	ales = getattr(getattr(config.skin, "display_skin", None), "value", "")
	cai = {path.join(rad, "hds-protectie-sigla.png"), path.join(rad, ales), path.join(lcd, ales)}
	for nume, prefix in nume_prefixe:
		for base in {nume, nume.partition("#")[0]}:
			if prefix:
				cai.add(path.join(prefix, base))
				if base.startswith("~/"):
					cai.add(path.join(prefix, base[2:]))
			if path.isabs(base):
				cai.add(base)
			else:
				cai.update(path.join(dosar, base) for dosar in dosare)
		if len(cai) > MAX_CAI:
			return ()
	return tuple(cai)


def pregateste(screen, noduri, poze):
	from Tools import Directories as D
	nume = []
	for nod, prefix in noduri:
		for atribut, value in nod.items():
			if atribut in poze:
				nume.append((value, prefix))
			elif atribut in ("pointer", "seek_pointer", "seekPointer"):
				nume.append((value.partition(":")[0], prefix))
			if len(nume) > MAX_CAI:
				return
	if not nume:
		return
	semn = semnTema()
	cerere = screen._hdsCerereResurse = Cerere(planifica(nume), semn, D.access, D.os_path.isfile)
	while not cerere.gata.is_set():
		yield "resurse-asteptare"
	if semnTema() != semn:
		_refuza()
		raise ResurseSchimbate("contextul temei s-a schimbat")
	if cerere.fotografie is not None:
		cerere.fotografie.verifica(semnTema())
		screen._hdsFotografieResurse = cerere.fotografie
		yield "resurse-gata"


def peEtape(screen, iteratie):
	"""Fotografia este activa numai in next(), niciodata intre ticurile reactorului."""
	screen._hdsPregatesteResurse = True
	try:
		while True:
			foto = getattr(screen, "_hdsFotografieResurse", None)
			if foto is not None:
				foto.verifica(semnTema())
			semn = _activa.set(foto)
			try:
				try:
					valoare = next(iteratie)
				except StopIteration:
					if foto is not None:
						foto.verifica(semnTema())
					return
				foto = getattr(screen, "_hdsFotografieResurse", None)
				if foto is not None:
					foto.verifica(semnTema())
			finally:
				_activa.reset(semn)
			yield valoare
	finally:
		try:
			iteratie.close()
		finally:
			cerere = getattr(screen, "_hdsCerereResurse", None)
			if cerere is not None:
				cerere.anuleaza()
			for nume in ("_hdsPregatesteResurse", "_hdsCerereResurse", "_hdsFotografieResurse"):
				screen.__dict__.pop(nume, None)
