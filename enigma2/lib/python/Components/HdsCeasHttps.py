# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCeasHttps.py: "receiver clock is behind" on any HTTPS request, not just for fonts.
#
# Why: after a flash or a long power-off, the receiver starts with the saved time (fake-hwclock), which can be
# days or months behind, and until it sets NTP time or a transponder, site certificates seem "still invalid".
# Until 0.2.5 only fonts said the clock was to blame; translation, DAB+ and DVB-T2 lists, DVB-I, OCR models,
# downloaded subtitles, and packages gave a network error that sent the user to check the internet.
#
# Ce face:
#   1. felCertificat(error): what the error says about the certificate. The error can be an exception (urllib, ssl, with
#      its whole chain: reason, __cause__, __context__, args) or program text (opkg output). X509 codes from
#      ssl.SSLCertVerificationError.verify_code take precedence; otherwise the text. NU_INCA ("not yet valid"),
#      EXPIRED ("has expired"), OTHER (other known reason: wrong name, unknown issuer, self-signed) or UNKNOWN
#      (verification failed, reason not visible: opkg with wget -q only says "wget returned 5").
#   2. judecaCeasul(): current time versus what the receiver knows, with the same benchmarks as lib/dvb/dvbtime.cpp:
#        IN_URMA time is before the lower bound: build date from /etc/image-version (minus one week, as in C++; at least
#                   ORA_MINIMA_COD) or the last saved safe time (minus one day). Obviously wrong. IN_VIITOR
#        time is after ORA_MAXIMA (2037, as much as the kernel handles on 32 bits). Obviously
#        wrong. UNSAFE C++ says the time is not yet safe (saved, provisional, or unknown): exactly the case after a
#        flash. None time is safe (NTP, two transponders, RTC) or nothing can be said.
#   3. The clock is at fault only like this: NU_INCA with IN_URMA or UNSAFE; EXPIRED with IN_VIITOR; UNKNOWN with any of
#      them. OTHER is never the clock. When the clock is not at fault, each place keeps its usual message.
#   4. Text for the user: that the clock is behind (or ahead, or time is not secure), what time it shows and what to do (Date
#      and time: "Sync now" or a satellite channel; time cannot be set manually in the image). mesaj() is the full text,
#      texte() gives it in two (cause, what to do) for pages that show them separately, scurt() is a single line.
#   5. An Internet time resync (HdsCeas, NTP), AT MOST ONCE per enigma2 boot, only when sync is enabled (source
#      "auto" or "ntp"), not already running and HdsCeas started it (mytest.py). Request leaves on the enigma2
#      thread (reactor.callFromThread from download threads). No loops: no download resumes from here.
#   6. Certificate verification is NOT touched anywhere: the module only reads the error after the verification has refused.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import calendar
import re
import threading
import time

try:
	from Components import HdsCeas as _C
except ImportError:
	try:
		import HdsCeas as _C
	except ImportError:
		_C = None

# type of certificate error
NU_INCA, EXPIRAT, ALT, NECUNOSCUT = "nu_inca", "expirat", "alt", "necunoscut"
# clock
IN_URMA, IN_VIITOR, NESIGUR = "in_urma", "in_viitor", "nesigur"

CALE_IMAGE_VERSION = "/etc/image-version"
CALE_ORA_SIGURA = "/etc/hds-ora-sigura.data"   # same as HdsCeas.CALE_ORA_SIGURA and HDS_ORA_SIGURA from dvbtime.cpp

# same benchmarks as lib/dvb/dvbtime.h
MARJA_CONSTRUIRE_S = 7 * 86400
ORA_MINIMA_COD = 1789776000      # 2026-09-19 00:00:00 UTC
ORA_MAXIMA = 2145916799          # 2037-12-31 23:59:59 UTC
# last saved secure time: with one day of patience (C++ leaves 120 s), so "obviously behind" is obvious
MARJA_ORA_SIGURA_S = 86400

# C++ time states (like HdsCeas): from SIGURA_INTERNET upwards the time is safe
SIGURA_INTERNET = 3

# X509_V_ERR codes from OpenSSL (ssl.SSLCertVerificationError.verify_code)
_COD_NU_INCA = (9, 11)           # CERT_NOT_YET_VALID, CRL_NOT_YET_VALID
_COD_EXPIRAT = (10, 12)          # CERT_HAS_EXPIRED, CRL_HAS_EXPIRED

# texts (small), after it was seen that it is about a certificate
_TEXT_NU_INCA = ("not yet valid", "not yet activated", "not_yet_valid")
_TEXT_EXPIRAT = ("has expired", "cert_has_expired", "certificate expired")
_TEXT_ALT = ("self signed", "self-signed", "unable to get local issuer", "unable to get issuer", "name mismatch",
	"ip address mismatch", "doesn't match", "does not match", "not trusted", "unknown ca", "revoked",
	"signature failure", "unsupported certificate purpose", "invalid ca", "path length")
_TEXT_CERTIFICAT = ("certif",)
# verification failed, no reason: wget (GNU) exits with 5 on "SSL verification failure"; opkg with wget -q says only that
_RE_WGET_5 = re.compile(r"wget returned 5\b")

_DIN_CEAS = object()             # default state: read from C++


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCeasHttps] %s" % text)


# ---------------------------------------------------------------- error type

def _lant(eroare):
	"""The error and those behind it (reason in URLError, __cause__, __context__, args), no repetitions, at most 8."""
	vazute = []
	coada = [eroare]
	while coada and len(vazute) < 8:
		e = coada.pop(0)
		if e is None or any(e is v for v in vazute):
			continue
		vazute.append(e)
		if isinstance(e, BaseException):
			for nume in ("reason", "__cause__", "__context__"):
				x = getattr(e, nume, None)
				if isinstance(x, BaseException):
					coada.append(x)
			for x in getattr(e, "args", ()) or ():
				if isinstance(x, BaseException):
					coada.append(x)
	return vazute


def _text(x):
	try:
		return u"%s" % (x,)
	except Exception:
		try:
			return repr(x)
		except Exception:
			return u""


def felDinText(text):
	"""Type of certificate error from a text (program output, exception message) or None."""
	t = (text or u"").lower()
	if not t:
		return None
	if _RE_WGET_5.search(t):
		return NECUNOSCUT
	if not any(x in t for x in _TEXT_CERTIFICAT):
		return None
	if any(x in t for x in _TEXT_NU_INCA):
		return NU_INCA
	if any(x in t for x in _TEXT_EXPIRAT):
		return EXPIRAT
	if any(x in t for x in _TEXT_ALT):
		return ALT
	if ("verify failed" in t or "verify_failed" in t or "ssl certificate problem" in t or "ssl peer certificate" in t
			or "cannot verify" in t or "sslcertverificationerror" in t or "certificate verification" in t):
		return NECUNOSCUT
	return None


def felCertificat(eroare):
	"""NU_INCA, EXPIRED, OTHER, UNKNOWN or None (not a certificate error). `eroare`: an exception, a text,
	or a list of lines (program output)."""
	if eroare is None:
		return None
	if isinstance(eroare, (list, tuple)):
		return felDinText(u"\n".join(_text(x) for x in eroare))
	if not isinstance(eroare, BaseException):
		return felDinText(_text(eroare))
	texte = []
	for e in _lant(eroare):
		cod = getattr(e, "verify_code", None)
		if isinstance(cod, int) and not isinstance(cod, bool) and cod > 0:
			if cod in _COD_NU_INCA:
				return NU_INCA
			if cod in _COD_EXPIRAT:
				return EXPIRAT
			return ALT
		texte.append(e.__class__.__name__)
		texte.append(_text(e))
		mesaj = getattr(e, "verify_message", None)
		if mesaj:
			texte.append(_text(mesaj))
	return felDinText(u" ".join(texte))


# ---------------------------------------------------------------- clock

def _citesteMic(cale, maxim=4096):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return u""


def oraConstruirii(text=None):
	"""Build date from /etc/image-version ("version=0<version><YYYYMMDDHHMM>", Makefile.am) minus a week, as
	hdsceas::oraDinImageVersion from dvbtime.cpp; 0 when it cannot be read."""
	if text is None:
		text = _citesteMic(CALE_IMAGE_VERSION)
	m = re.search(r"(?m)^version=(\d{13,})\s*$", text or u"")
	if not m:
		return 0
	d = m.group(1)[-12:]
	try:
		an, luna, zi, ora, minut = int(d[0:4]), int(d[4:6]), int(d[6:8]), int(d[8:10]), int(d[10:12])
		if not (1 <= luna <= 12 and 1 <= zi <= 31 and ora < 24 and minut < 60):
			return 0
		return calendar.timegm((an, luna, zi, ora, minut, 0, 0, 0, 0)) - MARJA_CONSTRUIRE_S
	except (ValueError, OverflowError):
		return 0


def oraSiguraSalvata(cale=None):
	"""Last secure time saved by HdsCeas (UTC seconds) or 0."""
	text = _citesteMic(cale or CALE_ORA_SIGURA, 64).strip()
	try:
		return calendar.timegm(time.strptime(text, "%Y-%m-%d %H:%M:%S"))
	except (ValueError, OverflowError):
		return 0


def limitaDeJos(construire=None, sigura=None):
	"""Below this time the clock is obviously behind: build date (at least ORA_MINIMA_COD, like minimImagine from C++) and
	the last saved safe time, minus one day."""
	construire = oraConstruirii() if construire is None else construire
	if not (ORA_MINIMA_COD < construire <= ORA_MAXIMA):
		construire = ORA_MINIMA_COD
	sigura = oraSiguraSalvata() if sigura is None else sigura
	jos = construire
	if ORA_MINIMA_COD < sigura <= ORA_MAXIMA:
		jos = max(jos, sigura - MARJA_ORA_SIGURA_S)
	return jos


def stareCeas():
	"""Time state from C++ (HdsCeas: 0 unknown .. 5 RTC secure) or None (no C++, e.g., on PC)."""
	if _C is None:
		return None
	try:
		return _C.stareOra(_C._handler())
	except Exception:
		return None


def judecaCeasul(acum=None, stare=_DIN_CEAS, jos=None):
	"""IN_URMA, IN_VIITOR, UNSAFE or None (clock seems good, or nothing is known about it)."""
	acum = time.time() if acum is None else acum
	jos = limitaDeJos() if jos is None else jos
	if stare is _DIN_CEAS:
		stare = stareCeas()
	if acum < jos:
		return IN_URMA
	if acum > ORA_MAXIMA:
		return IN_VIITOR
	if stare is not None and stare < SIGURA_INTERNET:
		return NESIGUR
	return None


def _ceasulEDeVina(fel, ceas):
	if fel == NU_INCA:
		return ceas in (IN_URMA, NESIGUR)
	if fel == EXPIRAT:
		return ceas == IN_VIITOR
	if fel == NECUNOSCUT:
		return ceas in (IN_URMA, IN_VIITOR, NESIGUR)
	return False


def deVinaECeasul(eroare, acum=None, stare=_DIN_CEAS, jos=None):
	"""IN_URMA, IN_VIITOR or UNSAFE when the certificate error comes from the clock, otherwise None."""
	fel = felCertificat(eroare)
	if fel is None or fel == ALT:
		return None
	ceas = judecaCeasul(acum, stare, jos)
	return ceas if _ceasulEDeVina(fel, ceas) else None


# ---------------------------------------------------------------- resynchronization (one time only)

_RESINCRONIZARE = {"ceruta": False}
_LACAT = threading.Lock()


def _peFirulPrincipal(functie):
	principal = getattr(threading, "main_thread", None)
	if principal is not None and threading.current_thread() is principal():
		functie()
		return True
	try:
		from twisted.internet import reactor
		reactor.callFromThread(functie)
		return True
	except Exception as e:
		_jurnal("resincronizarea nu a putut fi trimisa pe firul enigma2: %r" % (e,))
		return False


def ceareResincronizare(planifica=None):
	"""Requests an Internet time sync (HdsCeas), at most once per enigma2 boot. -> True if it requested it now.
	Nothing when HdsCeas is not started, when source is only transponder or when a sync is already running."""
	s = _C._unic[0] if _C is not None else None
	if s is None:
		return False
	try:
		if s.mod() not in ("auto", "ntp") or s.inCurs():
			return False
	except Exception:
		return False
	with _LACAT:
		if _RESINCRONIZARE["ceruta"]:
			return False
		_RESINCRONIZARE["ceruta"] = True

	def sincronizeaza():
		try:
			pornit, motiv = s.sincronizeaza()
			_jurnal("resincronizare ceruta dupa o eroare de certificat: %s" % motiv)
		except Exception as e:
			_jurnal("resincronizarea: %r" % (e,))

	return bool((planifica or _peFirulPrincipal)(sincronizeaza))


# ---------------------------------------------------------------- human-readable texts

def textOra(acum):
	try:
		return time.strftime("%d.%m.%Y %H:%M", time.localtime(acum))
	except (ValueError, OverflowError, OSError):
		return u"?"


def _cauza(ceas, ora):
	if ceas == IN_URMA:
		return _("Ceasul receptorului e în urmă (arată %s), de aceea certificatele site-urilor par încă nevalabile.") % ora
	if ceas == IN_VIITOR:
		return _("Ceasul receptorului e înainte (arată %s), de aceea certificatele site-urilor par expirate.") % ora
	return _("Ora receptorului nu e încă sigură (arată %s), iar certificatul site-ului nu se potrivește cu ea: de vină "
		"e ceasul, nu internetul.") % ora


def textCeFaci():
	return _("Potrivește ora din Meniu › Setări › Sistem și dispozitive › Data și ora, apoi încearcă din nou.")


def _scurt(ceas, ora):
	if ceas == IN_URMA:
		return _("Ceasul e în urmă (%s): potrivește ora în Data și ora.") % ora
	if ceas == IN_VIITOR:
		return _("Ceasul e înainte (%s): potrivește ora în Data și ora.") % ora
	return _("Ora nu e încă sigură (%s): potrivește ora în Data și ora.") % ora


def texte(eroare, acum=None, stare=_DIN_CEAS, jos=None, resincronizeaza=True):
	"""(cause, ce_faci) when the certificate error comes from the clock, otherwise None. The cause also says that the time is
	synchronizing now, when a resync was requested just now."""
	acum = time.time() if acum is None else acum
	ceas = deVinaECeasul(eroare, acum, stare, jos)
	if ceas is None:
		return None
	ora = textOra(acum)
	cauza = _cauza(ceas, ora)
	_jurnal("eroare de certificat din cauza ceasului (%s, ceasul arata %s)" % (ceas, ora))
	if resincronizeaza and ceareResincronizare():
		cauza += u" " + _("Ora se sincronizează acum prin Internet.")
	return cauza, textCeFaci()


def mesaj(eroare, acum=None, stare=_DIN_CEAS, jos=None, resincronizeaza=True):
	"""Full text (cause and what to do) when the certificate error comes from the clock, otherwise None."""
	t = texte(eroare, acum, stare, jos, resincronizeaza)
	return None if t is None else u"%s %s" % t


def scurt(eroare, acum=None, stare=_DIN_CEAS, jos=None, resincronizeaza=True):
	"""A single line (screens with little space), when the certificate error comes from the clock, otherwise None."""
	acum = time.time() if acum is None else acum
	ceas = deVinaECeasul(eroare, acum, stare, jos)
	if ceas is None:
		return None
	ora = textOra(acum)
	_jurnal("eroare de certificat din cauza ceasului (%s, ceasul arata %s)" % (ceas, ora))
	if resincronizeaza:
		ceareResincronizare()
	return _scurt(ceas, ora)
