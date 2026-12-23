# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCanalBlocat.py (GTV1812A, 0.8.1): no startup loop on a channel that stopped the interface.
#
# Why (forum 683 #9781, SF8008 0.8.0, 18.12.2026): an online channel (Gorj TV, an AWS IVS stream) held the interface
# thread for minutes; the watchdog restarted the interface, and the startup chain (Screens/InfoBarGenerics.startupService,
# "last") started the same channel again, from config.tv.lastservice or from the small remembered-channel file
# (Components/HdsCanalTinut.py). The receiver looped for more than 30 minutes, also after the power plug was pulled.
#
# What this module does:
#   1. MARK BEFORE EVERY ZAP: Navigation._redaChannelZap calls marcheaza(ref) just before the native playService, with the
#      reference the user asked for (the list reference, not the resolved address). The mark (CALE_RAM, in RAM, a few
#      bytes) holds the channel, its state and the last good DVB channel:
#        - a DVB channel is "proba" (on probation) until it has played PROBA_S seconds with the interface alive (an eTimer
#          on the main thread: a held thread cannot fire it), then "bun";
#        - a stream (internet, IPTV, web: a path with "://") stays "flux": it can hold the thread minutes after it started
#          (Gorj TV played, then the spinner came), so no timer can call it good.
#      Standby and a requested exit (HdsCanalTinut.scrie_acum -> iesireCeruta) remove the mark: nothing plays for the user.
#   2. DECISION AT STARTUP (decizie(), once per process, from InfoBarGenerics.startupService, before the first zap): the
#      previous interface died or was stopped for not answering: enigma2.sh writes in /tmp/hds-enigma2.iesire the exit code
#      (a signal, > 128, or a Python crash, 5) and its cause; only the causes in CAUZE_VINA blame the channel (the watchdog,
#      a crash, out of memory, unexplained). A requested stop ("oprire": killall from a plugin install, init 4, a person;
#      "extern"), a clean end and the first start of a boot (power cut, reboot: no record) blame nothing: a healthy stream
#      watched at a power cut starts again. The channel from the mark is skipped when it was a stream, when it was still on
#      probation, or when it had already been restarted once after such an end and it came again (a late hang on a DVB
#      channel cannot loop either: mark "caderi"). A Python error is rarely the channel's doing: whatever the channel, it is
#      started once more, and only the second error in a row skips it. The mark is consumed by the decision: a process that ends before its
#      first zap does not blame the channel again. A hang ended by a pulled plug gives one more start on the channel; the
#      watchdog end of that start skips it, and the replacement is written at once in the small remembered-channel file.
#   3. REPLACEMENT (rezerva()): the last DVB channel that passed probation, else the newest DVB channel of the TV history,
#      else the DVB channel saved in settings on disk; it must exist. Without one no channel is started. In both cases a
#      short message says that the channel blocked the receiver and was skipped (textMesaj). InfoBarGenerics makes the
#      replacement the last channel (saveChannel and the small file), so a clean reboot later does not land on the
#      skipped channel again.
#
# The file imports nothing from enigma2 on load: PC tests use it with fakes.

import os

PROBA_S = 180                                   # seconds a DVB channel plays with the interface alive before it is "bun"
CALE_RAM = "/tmp/hds-canal-proba"               # mark of the channel being started (RAM: lost at reboot)
CALE_IESIRE = "/tmp/hds-enigma2.iesire"         # written by enigma2.sh after each end of enigma2 (env HDS_IESIRE)
CALE_SETARI = "/etc/enigma2/settings"
DURATA_MESAJ_MS = 15000
INTARZIERE_MESAJ_MS = 2500
INCERCARI_MESAJ = 8
# service reference flags that are not channels (eServiceReference: isDirectory 7 bits, isMarker 64, isInvisible 512)
_NU_CANAL = 7 | 64 | 512
# first word of the cause written by enigma2.sh that blames the channel: the interface stopped answering or crashed
CAUZE_VINA = ("paznic", "python", "c++", "memorie", "necunoscuta", "eroare")


def N_(text):
	return text


T_SARIT = N_("Canalul %s a blocat receptorul, așa că l-am sărit la pornire. Am pornit %s.")
T_SARIT_NIMIC = N_("Canalul %s a blocat receptorul, așa că l-am sărit la pornire. Alege alt canal din listă.")

_stare = {
	"canal": None,      # text of the reference in the current mark
	"stare": None,      # "proba", "bun", "flux"
	"bun": "",          # last DVB channel that passed probation (text)
	"ceas": None,       # probation eTimer
	"standby": False,   # notifier added
	"decis": False,
	"decizie": None,    # dict for the skipped channel, or None
	"mostenire": {},    # key -> unclean ends carried to the restart of the same channel
	"mesaj": None,      # eTimer of the message
}


def _jurnal(text):
	print("[HdsCanalBlocat] %s" % text)


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# ---------------------------------------------------------------- references (text only, testable on PC)

def _text(ref):
	if ref is None:
		return ""
	if isinstance(ref, str):
		return ref
	try:
		return ref.toString() or ""
	except Exception:
		return ""


def cheie(text):
	"""Comparison key of a reference text: the first 11 fields (type ... path), without the name, upper case (as
	InfoBarGenerics.hds_canal_de_dupa): the same channel kept with or without its name gives the same key."""
	return ":".join((text or "").split(":")[:11]).upper()


def e_flux(text):
	"""A stream: internet, IPTV, web page (a path with ://, also written %3a// in bouquets)."""
	t = (text or "").lower()
	return "://" in t or "%3a//" in t


def e_dvb(text):
	"""A DVB channel (type 1, no path, not a folder or marker): satellite, cable or terrestrial."""
	p = (text or "").split(":")
	if len(p) < 10 or p[0] != "1":
		return False
	try:
		if int(p[1]) & _NU_CANAL:
			return False
	except ValueError:
		return False
	return not (len(p) > 10 and p[10].strip()) and not e_flux(text)


def _nume_din_text(text):
	"""Name kept at the end of a reference (after the path), or ""."""
	p = (text or "").split(":")
	if len(p) > 11:
		nume = ":".join(p[11:]).strip()
		try:
			from urllib.parse import unquote
			nume = unquote(nume)
		except ImportError:
			pass
		return nume
	return ""


def numeCanal(text):
	"""Channel name for the message: the service name from enigma2, else the name in the reference, else the name from the
	user's bouquets (a channel kept without its name), else the reference."""
	nume = ""
	try:
		from enigma import eServiceCenter, eServiceReference
		ref = eServiceReference(text)
		info = eServiceCenter.getInstance().info(ref)
		if info is not None:
			nume = info.getName(ref) or ""
			if nume == text:
				nume = ""
	except Exception:
		nume = ""
	nume = nume or _nume_din_text(text)
	if not nume:
		try:
			from Components.HdsListaSetari import nume_din_buchete
			nume = nume_din_buchete(text)
		except Exception:
			nume = ""
	return nume or ":".join((text or "").split(":")[:10])


# ---------------------------------------------------------------- files

def _citeste(cale):
	"""Small key=value file -> dict ({} when missing or unreadable)."""
	d = {}
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read(8192)
	except (IOError, OSError):
		return d
	for rand in text.splitlines():
		k, semn, v = rand.partition("=")
		if semn:
			d[k.strip()] = v.strip()
	return d


def _scrie(cale, text):
	try:
		with open(cale, "w", encoding="utf-8") as f:
			f.write(text)
		return True
	except (IOError, OSError):
		return False


def _sterge(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def _cale_iesire():
	return os.environ.get("HDS_IESIRE", CALE_IESIRE)


def _intreg(text, implicit=0):
	try:
		return int(str(text).strip())
	except (TypeError, ValueError):
		return implicit


# ---------------------------------------------------------------- mark before the zap

def marcheaza(ref):
	"""From Navigation._redaChannelZap, just before the native zap: the channel `ref` is starting. Never raises."""
	try:
		text = _text(ref)
		if not text:
			return
		if not _stare["decis"]:
			# a zap before the startup chain: the marks of the previous process are judged before they are replaced
			decizie()
		k = cheie(text)
		flux = e_flux(text)
		stare = "flux" if flux else "proba"
		caderi = _stare["mostenire"].pop(k, 0)
		_stare["canal"], _stare["stare"] = text, stare
		continut = "canal=%s\nstare=%s\ncaderi=%d\nbun=%s\npid=%d\n" % (text, stare, caderi, _stare["bun"] or "", os.getpid())
		_stare["caderi"] = caderi
		_scrie(CALE_RAM, continut)
		_pornesteCeas(flux)
		_urmaresteStandby()
	except Exception as e:
		_jurnal("semnul: %r" % (e,))


def _pornesteCeas(flux):
	try:
		t = _stare["ceas"]
		if flux:
			if t is not None:
				t.stop()
			return
		if t is None:
			from enigma import eTimer
			t = eTimer()
			t.callback.append(probaTrecuta)
			_stare["ceas"] = t
		t.start(PROBA_S * 1000, True)
	except Exception as e:
		_jurnal("ceasul probei: %r" % (e,))


def probaTrecuta():
	"""eTimer, PROBA_S after the zap to a DVB channel, the interface alive all along: the channel is good."""
	try:
		text = _stare["canal"]
		if not text or _stare["stare"] != "proba":
			return
		_stare["stare"] = "bun"
		if e_dvb(text):
			_stare["bun"] = text
		_scrie(CALE_RAM, "canal=%s\nstare=bun\ncaderi=%d\nbun=%s\npid=%d\n" % (text, _stare.get("caderi", 0),
			_stare["bun"] or "", os.getpid()))
	except Exception as e:
		_jurnal("proba trecuta: %r" % (e,))


def _urmaresteStandby():
	if _stare["standby"]:
		return
	try:
		from Components.config import config
		config.misc.standbyCounter.addNotifier(_laStandby, initial_call=False)
		_stare["standby"] = True
	except Exception:
		pass


def uitaSemnele():
	"""Nothing is playing for the user any more (standby, requested exit): no mark, no probation."""
	try:
		if _stare["ceas"] is not None:
			_stare["ceas"].stop()
	except Exception:
		pass
	_stare["canal"], _stare["stare"] = None, None
	_sterge(CALE_RAM)


def _laStandby(*_a):
	uitaSemnele()


def iesireCeruta():
	"""Before a requested exit (restart, shutdown, reboot: Components/HdsCanalTinut.scrie_acum): the end is clean, the
	marks go away, so an exit that then hangs (watchdog, code 143) does not blame the channel."""
	uitaSemnele()


# ---------------------------------------------------------------- decision at startup

def _cauza(iesire):
	return (iesire.get("cauza") or "").split(":")[0].strip().lower()


def _iesireVinovata(iesire):
	"""The previous enigma2 (enigma2.sh record) died or was stopped for not answering: a signal (>128) or a Python crash
	(5), with a cause in CAUZE_VINA. A requested stop (oprire, extern) and a clean end are not the channel's doing."""
	cod = _intreg(iesire.get("cod"), -1)
	return (cod > 128 or cod == 5) and _cauza(iesire) in CAUZE_VINA


def decizie():
	"""Once per process, at startup: dict of the skipped channel {"canal", "cheie", "cauza", "bun"}, or None. Consumes
	the marks (they are written again by the first zap)."""
	if _stare["decis"]:
		return _stare["decizie"]
	_stare["decis"] = True
	try:
		iesire = _citeste(_cale_iesire())
		semn = _citeste(CALE_RAM)
		if not _stare["bun"] and e_dvb(semn.get("bun", "")):
			_stare["bun"] = semn["bun"]
		# no record = first interface of this boot (power cut, reboot): nothing is blamed
		vinovata = bool(iesire) and _iesireVinovata(iesire)
		cauza = _cauza(iesire)
		_sterge(CALE_RAM)
		canal = semn.get("canal", "")
		if not vinovata or not canal:
			return None
		k = cheie(canal)
		stare = semn.get("stare", "")
		caderi = _intreg(semn.get("caderi"))
		if caderi < 1 and (cauza == "python" or not (e_flux(canal) or stare != "bun")):
			# a DVB channel that had passed probation, or a Python error (any screen or plugin, usually nothing to do with the
			# channel): started once more, a second unclean end on it skips it
			_stare["mostenire"][k] = caderi + 1
			_jurnal("pornire dupa o oprire necurata (%s), canalul nu e dovedit vinovat: il pornesc o data" % cauza)
			return None
		bun = semn.get("bun", "") or _stare["bun"]
		_stare["decizie"] = {"canal": canal, "cheie": k, "cauza": cauza, "bun": bun if e_dvb(bun) else ""}
		_jurnal("canalul de pornire sarit: %s (stare %s, caderi %d, oprirea: %s)" % (
			":".join(canal.split(":")[:10]) + (":[flux]" if e_flux(canal) else ""), stare or "?", caderi, cauza or "?"))
		return _stare["decizie"]
	except Exception as e:
		_jurnal("decizia: %r" % (e,))
		return None


def sarit(ref_text):
	"""True when `ref_text` is the channel the previous interface stopped on and must not start by itself again."""
	d = decizie()
	return bool(d and ref_text and cheie(_text(ref_text)) == d["cheie"])


def _dvbDinSetari():
	d = {}
	try:
		with open(CALE_SETARI, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("config.tv.lastservice="):
					d["tv"] = rand.split("=", 1)[1].strip()
	except (IOError, OSError):
		pass
	return d.get("tv", "")


def candidati(istoric=None):
	"""Replacement candidates in order (texts, DVB only, without the skipped channel, without repeats): the last good DVB
	channel, the TV history from the newest, the channel saved in settings on disk."""
	d = _stare["decizie"] or {}
	sarit_k = d.get("cheie")
	rez, vazute = [], set()

	def pune(text):
		text = _text(text)
		if not text or not e_dvb(text):
			return
		k = cheie(text)
		if k == sarit_k or k in vazute:
			return
		vazute.add(k)
		rez.append(text)

	pune(d.get("bun"))
	pune(_stare["bun"])
	for cale in reversed(list(istoric or [])):
		try:
			pune(cale[-1])
		except (IndexError, TypeError):
			continue
	pune(_dvbDinSetari())
	return rez


def rezerva(exista, istoric=None, fabrica=None):
	"""The replacement channel that exists (exista(ref) -> bool), as eServiceReference (fabrica: the constructor, for
	tests), or None."""
	if fabrica is None:
		from enigma import eServiceReference as fabrica
	for text in candidati(istoric):
		try:
			ref = fabrica(text)
			if ref.valid() and exista(ref):
				return ref
		except Exception:
			continue
	return None


# ---------------------------------------------------------------- message

def textMesaj(blocat, pornit):
	"""Text of the message, in the menu language: `blocat` and `pornit` are channel names (pornit "" = nothing started)."""
	if pornit:
		return _(T_SARIT) % (blocat, pornit)
	return _(T_SARIT_NIMIC) % blocat


def _arataMesaj(text):
	try:
		from Screens.InfoBar import InfoBar
		sesiune = InfoBar.instance.session if InfoBar.instance is not None else None
		if sesiune is None:
			return False
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(sesiune, text, "", DURATA_MESAJ_MS)
		return True
	except Exception as e:
		_jurnal("mesajul: %r" % (e,))
		return False


def programeazaMesaj(blocat_text, pornit_ref, arata=None, ramase=INCERCARI_MESAJ):
	"""The message a moment after startup (the first screens are still being drawn), retried while the session is not ready."""
	try:
		text = textMesaj(numeCanal(blocat_text), numeCanal(_text(pornit_ref)) if pornit_ref is not None else "")
	except Exception as e:
		_jurnal("textul mesajului: %r" % (e,))
		return None
	_jurnal("mesaj: %s" % text)

	def incearca(n=ramase):
		if (arata or _arataMesaj)(text) or n <= 0:
			return
		_amana(lambda: incearca(n - 1))

	_amana(incearca)
	return text


def _amana(f):
	try:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(f)
		_stare["mesaj"] = t
		t.start(INTARZIERE_MESAJ_MS, True)
	except Exception:
		f()
