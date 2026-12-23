# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Address of failed download, without changing import or source selection."""
from functools import wraps
from threading import RLock

_ERORI = []
_ASCULTATORI = []
_GENERATIE = 0
_ACTIV = None
_LACAT = RLock()


def asculta(functie):
	with _LACAT:
		if functie not in _ASCULTATORI:
			_ASCULTATORI.append(functie)


def lasa(functie):
	with _LACAT:
		if functie in _ASCULTATORI:
			_ASCULTATORI.remove(functie)


def _anunta():
	with _LACAT:
		if not _ASCULTATORI:
			return
	from twisted.internet import reactor
	def livreaza():
		with _LACAT:
			functii = tuple(_ASCULTATORI)
		for functie in functii:
			try:
				functie()
			except Exception:
				pass
	reactor.callFromThread(livreaza)


def text():
	with _LACAT:
		if not _ERORI:
			return ""
		ultima = _ERORI[-1]
	if ultima[4]:
		return ultima[4]
	mesaj = (_("Descărcarea listei de canale a eșuat la %s.") if ultima[2] == "canale" else
		_("Descărcarea ghidului a eșuat la %s."))
	return mesaj % ultima[3]


def _noteaza(context, esec, mesaj=""):
	with _LACAT:
		if context is None or context[0] != _GENERATIE:
			return
		# Keep sources with identical labels distinct.
		_ERORI[:] = [e for e in _ERORI if not (e[1] is context[1] and e[2] == context[2])]
		if esec:
			_ERORI.append(context + (mesaj,))
			del _ERORI[:-8]
	_anunta()


def _canaleFaraEmisiuni(filename, url):
	"""Inspect the local download on its worker, stopping at the first programme."""
	try:
		from Components.HdsGhidInternet import adresaLocala
		if not adresaLocala(url):
			return 0
		from xml.etree import ElementTree as ET
		reader = open
		if str(filename).endswith(".gz"):
			import gzip
			reader = gzip.open
		parser = ET.XMLPullParser(events=("start", "end"))
		count = depth = 0
		with reader(filename, "rb") as stream:
			# Bound the uncompressed data inspected, even for compressed exports.
			remaining = 2 * 1024 * 1024
			while remaining:
				block = stream.read(min(16384, remaining))
				if not block:
					parser.close()
					return count
				remaining -= len(block)
				parser.feed(block)
				for event, node in parser.read_events():
					if event == "start":
						depth += 1
						if (depth == 1 and node.tag != "tv") or node.tag == "programme":
							return 0
					else:
						if depth == 2 and node.tag == "channel":
							count += 1
						depth -= 1
						node.clear()
	except Exception:
		# Unsupported compression, incomplete XML or an unavailable file: let the importer handle it.
		pass
	return 0


def _stergeTemporar(cale):
	"""Only for a temporary download whose callback was consumed here."""
	import os
	try:
		os.unlink(cale)
	except OSError:
		pass


def instaleaza(plugin):
	"""Singleton already loaded; no reading/writing of plugin files."""
	global _ACTIV, _GENERATIE
	if getattr(plugin, "__name__", "") != "Plugins.Extensions.EPGImport.plugin":
		return False
	importer = getattr(plugin, "epgimport", None)
	if importer is None or getattr(importer, "_hdsDiagnostic", False):
		return False
	nume_descarcare = next((n for n in ("urlDownload", "do_download") if callable(getattr(importer, n, None))), None)
	if nume_descarcare is None or not all(callable(getattr(importer, n, None)) for n in
		("beginImport", "downloadFail", "channelDownloadFail", "isImportRunning")):
		return False
	inceput = importer.beginImport
	descarca = getattr(importer, nume_descarcare)
	context_curent = [None]
	with _LACAT:
		_ACTIV = importer
		_GENERATIE += 1
		ciclu = [_GENERATIE]
		_ERORI[:] = []

	@wraps(inceput)
	def incepe(*args, **kwargs):
		global _GENERATIE
		if not importer.isImportRunning() and _ACTIV is importer:
			with _LACAT:
				_GENERATIE += 1
				ciclu[0] = _GENERATIE
				context_curent[0] = None
				_ERORI[:] = []
			_anunta()
		return inceput(*args, **kwargs)

	def eroare(original):
		@wraps(original)
		def esuat(*args, **kwargs):
			_noteaza(context_curent[0], True)
			return original(*args, **kwargs)
		esuat._hdsOriginal = original
		return esuat

	@wraps(descarca)
	def descarcare(sourcefile, afterDownload, downloadFail):
		url, dupa, esec = sourcefile, afterDownload, downloadFail
		adresa = url.decode("utf-8", "replace") if isinstance(url, bytes) else str(url)
		etapa = "canale" if getattr(esec, "__name__", "") == "channelDownloadFail" else "ghid"
		context = (ciclu[0], getattr(importer, "source", None), etapa, adresa)
		context_curent[0] = context
		original_esec = getattr(esec, "_hdsOriginal", esec)
		reluat = False

		def expirat():
			return context[0] != _GENERATIE or context[1] is not getattr(importer, "source", None)

		def nereusit(*args, **kwargs):
			if reluat and expirat():
				_noteaza(context, False)
				return
			_noteaza(context, True)
			return original_esec(*args, **kwargs)

		def reia():
			if expirat():
				_noteaza(context, False)
				return
			try:
				descarca(url, reusit, nereusit)
			except Exception as exc:
				nereusit(exc)

		def reusit(*args, **kwargs):
			nonlocal reluat
			temporar = kwargs.get("deleteFile", args[1] if len(args) > 1 else False)
			cale = args[0] if args else kwargs.get("filename")
			if etapa == "ghid" and temporar and cale:
				if reluat and expirat():
					_noteaza(context, False)
					_stergeTemporar(cale)
					return
				canale = _canaleFaraEmisiuni(cale, adresa)
				if canale:
					# A local exporter may publish its channel list before the schedule is ready.
					if not reluat:
						from twisted.internet import reactor
						reluat = True
						_noteaza(context, True, _("Am primit doar lista canalelor (%d). Reîncerc peste 50 de secunde.") % canale)
						reactor.callFromThread(reactor.callLater, 50, reia)
						_stergeTemporar(cale)
						return
					_noteaza(context, True, _("Sursa locală a trimis lista canalelor (%d) fără emisiuni.") % canale)
					return dupa(*args, **kwargs)
			_noteaza(context, False)
			return dupa(*args, **kwargs)
		try:
			return descarca(url, reusit, nereusit)
		except Exception:
			_noteaza(context, True)
			raise

	importer.beginImport = incepe
	importer.downloadFail = eroare(importer.downloadFail)
	importer.channelDownloadFail = eroare(importer.channelDownloadFail)
	setattr(importer, nume_descarcare, descarcare)
	importer._hdsDiagnostic = True

	clasa = getattr(plugin, "EPGImportConfig", None)
	if callable(getattr(clasa, "updateStatus", None)) and not getattr(clasa, "_hdsDiagnostic", False):
		original = clasa.updateStatus
		@wraps(original)
		def actualizeaza(ecran, *args, **kwargs):
			rezultat = original(ecran, *args, **kwargs)
			if getattr(ecran, "instance", None) is not None and "footnote" in ecran:
				acum = ecran["footnote"].getText()
				baza = getattr(ecran, "_hdsNotaBaza", "") if acum == getattr(ecran, "_hdsNota", None) else acum
				mesaj = text()
				ecran._hdsNotaBaza = baza
				with _LACAT:
					local = bool(_ERORI and _ERORI[-1][4])
				ecran._hdsNota = mesaj if local else (_("Eroare la descărcare. Apasă INFO pentru adresă.") if mesaj else baza)
				ecran.setFootnote(ecran._hdsNota)
			return rezultat
		clasa.updateStatus = actualizeaza
		info = getattr(clasa, "keyInfo", None)
		if callable(info):
			@wraps(info)
			def detalii(ecran, *args, **kwargs):
				mesaj = text()
				if mesaj and getattr(ecran, "instance", None) is not None:
					from Screens.MessageBox import MessageBox
					return ecran.session.open(MessageBox, mesaj, type=MessageBox.TYPE_INFO,
						timeout=10, close_on_any_key=True)
				return info(ecran, *args, **kwargs)
			clasa.keyInfo = detalii
		clasa._hdsDiagnostic = True
	_anunta()
	return True
