# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Adresa descarcarii esuate, fara schimbarea importului sau a alegerii surselor."""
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
	mesaj = (_("Descărcarea listei de canale a eșuat la %s.") if ultima[2] == "canale" else
		_("Descărcarea ghidului a eșuat la %s."))
	return mesaj % ultima[3]


def _noteaza(context, esec):
	with _LACAT:
		if context is None or context[0] != _GENERATIE:
			return
		# Cheia include chiar sursa, astfel doua descrieri egale nu sunt confundate.
		_ERORI[:] = [e for e in _ERORI if not (e[1] is context[1] and e[2] == context[2])]
		if esec:
			_ERORI.append(context)
			del _ERORI[:-8]
	_anunta()


def instaleaza(plugin):
	"""Singletonul deja incarcat; nicio citire/scriere a fisierelor pluginului."""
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
		def nereusit(*args, **kwargs):
			_noteaza(context, True)
			return original_esec(*args, **kwargs)
		def reusit(*args, **kwargs):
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
				ecran._hdsNota = _("Eroare la descărcare. Apasă INFO pentru adresă.") if mesaj else baza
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
