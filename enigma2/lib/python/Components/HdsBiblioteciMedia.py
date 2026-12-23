# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Completes the swresample link omitted by a media module, only with verified ABI."""
import glob
import os
import re

DOSARE = ("/usr/lib", "/lib")
_incarcate = {}


def _dosare():
	import sysconfig
	triplet = sysconfig.get_config_var("MULTIARCH") or ""
	return tuple(dict.fromkeys(DOSARE + tuple(os.path.join(d, triplet) for d in DOSARE if triplet)))


def _elf(cale):
	from Components.HdsBibliotecaLipsa import _citesteElf
	return _citesteElf(cale)


def _biblioteca(nume, masina, dosare):
	for dosar in dosare:
		cale = os.path.join(dosar, nume)
		if not os.path.isfile(cale):
			continue
		d = _elf(cale)
		if d and d[0] == masina and d[3] == nume:
			return cale, d
	return None


def candidat(cale, dosare=None):
	"""A single swresample installed, with the same avutil required by the codec/format. Loads nothing."""
	d = _elf(cale)
	if not d:
		return None
	dosare = dosare or _dosare()
	masina, _interp, necesare, _soname = d
	avutil = {n for n in necesare if re.fullmatch(r"libavutil\.so\.[0-9]+", n)}
	media = [n for n in necesare if re.fullmatch(r"libav(?:codec|format)\.so\.[0-9]+", n)]
	if not media:
		return None
	for nume in media:
		b = _biblioteca(nume, masina, dosare)
		if b is None:
			return None
		avutil.update(n for n in b[1][2] if re.fullmatch(r"libavutil\.so\.[0-9]+", n))
	if len(avutil) != 1:
		return None
	potrivite = {}
	for dosar in dosare:
		for fisier in glob.glob(os.path.join(dosar, "libswresample.so.[0-9]*")):
			nume = os.path.basename(fisier)
			if not re.fullmatch(r"libswresample\.so\.[0-9]+", nume):
				continue
			b = _biblioteca(nume, masina, (dosar,))
			if b and avutil == {n for n in b[1][2] if re.fullmatch(r"libavutil\.so\.[0-9]+", n)}:
				potrivite[os.path.realpath(b[0])] = True
	return next(iter(potrivite)) if len(potrivite) == 1 else None


def necesara(cale, eroare):
	"""Missing SONAME for the known swr_convert error, only after ELF/ABI verification."""
	try:
		p = str(cale or "").replace("\\", "/").rstrip("/")
		if not p.endswith("/Plugins/Extensions/IPaudioPro") or not re.search(
				r"/Plugins/Extensions/IPaudioPro/_eIPaudioPro\.so: undefined symbol: swr_convert\Z", str(eroare)):
			return None
		d = _elf(os.path.join(cale, "_eIPaudioPro.so"))
		from Components.HdsBibliotecaLipsa import masinaNoastra
		if not d or d[0] != masinaNoastra():
			return None
		media = {n for n in d[2] if re.fullmatch(r"libav(?:codec|format)\.so\.[0-9]+", n)}
		if media != {"libavcodec.so.63", "libavformat.so.63"}:
			return None
		dosare = _dosare()
		avutil = {n for n in d[2] if re.fullmatch(r"libavutil\.so\.[0-9]+", n)}
		for nume in media:
			b = _biblioteca(nume, d[0], dosare)
			if b is None:
				return None
			avutil.update(n for n in b[1][2] if re.fullmatch(r"libavutil\.so\.[0-9]+", n))
		if avutil != {"libavutil.so.61"} or _biblioteca("libswresample.so.7", d[0], dosare):
			return None
		return "libswresample.so.7"
	except Exception:
		return None


def completeaza(cale, eroare):
	"""True only when the appropriate library exports the missing symbol. Does not change files or SONAME."""
	try:
		p = str(cale or "").replace("\\", "/")
		if "/Plugins/Extensions/IPaudioPro/" not in p or os.path.basename(p) != "_eIPaudioPro.so":
			return False
		m = re.search(r"undefined symbol: (swr_[A-Za-z0-9_]{1,80})\b", str(eroare))
		if m is None or not isinstance(eroare, ImportError):
			return False
		fisier = candidat(cale)
		if fisier is None:
			return False
		import ctypes
		biblioteca = _incarcate.get(fisier)
		if biblioteca is None:
			biblioteca = ctypes.CDLL(fisier, mode=os.RTLD_NOW | ctypes.RTLD_GLOBAL)
			_incarcate[fisier] = biblioteca
		if not hasattr(biblioteca, m.group(1)):
			return False
		print("[HdsBiblioteciMedia] Legatura swresample completata: %s" % os.path.basename(fisier))
		return True
	except Exception as e:
		print("[HdsBiblioteciMedia] Legatura nu se poate completa: %s" % type(e).__name__)
		return False
