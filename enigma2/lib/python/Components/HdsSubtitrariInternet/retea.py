# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# retea.py: HTTPS requests for subtitle sources, only with standard modules (urllib, ssl with system
# certificates). Runs only on the download worker thread (lucru.py), never on the enigma2 thread.
#
# - a timeout on each request (TIMP_S) and a response size limit (MAX_OCTETI);
# - at least PAUZA_S between two requests to the same host (OpenSubtitles requests at most 5 per second);
# - User-Agent "HDSatelit v<image version>", as requested by sources;
# - the response comes as (HTTP code, headers, bytes); a network error raises EroareRetea with a text for the user;
# - redirects: only http(s), no downgrade from https to http, no keys to another host (_Redirectionare). Nothing from
# requests (headers with keys, bodies with passwords, responses with tokens) is written to the log.

import json
import ssl
import threading
import time

try:
	from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler
	from urllib.error import HTTPError, URLError
	from urllib.parse import urlencode, urlsplit
except ImportError:  # Python 2 is not the target; the import must not crash on old tools
	Request = build_opener = HTTPSHandler = HTTPRedirectHandler = HTTPError = URLError = urlencode = urlsplit = None

TIMP_S = 20
MAX_OCTETI = 10 * 1024 * 1024
PAUZA_S = 0.25


class EroareRetea(Exception):
	"""A request that did not reach a response (no network, unknown name, timeout, certificate). clock: the certificate
	failed due to the receiver clock (the common text from Components/HdsCeasHttps.py), the same for all sources."""
	ceas = False


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _mesajCeas(eroare):
	"""The common text "clock is behind" when the certificate fails due to the receiver clock, otherwise None. Certificate
	verification remains on; here only the text is chosen."""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.mesaj(eroare)
	except Exception:
		return None


def agent():
	"""User-Agent: „HDSatelit v0.1.5”."""
	versiune = ""
	try:
		from Components.About import about
		versiune = (about.getImageVersionString() or "").split(" ")[0]
	except Exception:
		versiune = ""
	return "HDSatelit v%s" % (versiune or "1")


_ULTIMA = {}
_LACAT = threading.Lock()


def _asteapta(gazda):
	with _LACAT:
		acum = time.time()
		urmatoarea = _ULTIMA.get(gazda, 0) + PAUZA_S
		if urmatoarea > acum:
			time.sleep(urmatoarea - acum)
		_ULTIMA[gazda] = time.time()


# headers carrying keys or tokens: do not pass to another host or on another scheme during a redirect
ANTETE_SECRETE = frozenset(("api-key", "x-subs-api-key", "authorization", "cookie"))


def _gazdaSiSchema(adresa):
	p = urlsplit(adresa)
	return (p.scheme or "").lower(), (p.hostname or "").lower(), p.port


if HTTPRedirectHandler is not None:
	class _Redirectionare(HTTPRedirectHandler):
		"""Source redirects: only to http(s), never from https to http; to another host (or another port, another
		scheme) the new request leaves without the headers from ANTETE_SECRETE. urllib copies them all (except
		content-*), so a download sent to a CDN would have taken the user's key and account token there."""

		def redirect_request(self, req, fp, code, msg, headers, newurl):
			vechi = _gazdaSiSchema(req.full_url)
			nou = _gazdaSiSchema(newurl)
			if nou[0] not in ("http", "https") or (vechi[0] == "https" and nou[0] != "https"):
				return None
			cerere_noua = HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)
			if cerere_noua is not None and nou != vechi:
				for nume in list(cerere_noua.headers):
					if nume.lower() in ANTETE_SECRETE:
						del cerere_noua.headers[nume]
				for nume in list(cerere_noua.unredirected_hdrs):
					if nume.lower() in ANTETE_SECRETE:
						del cerere_noua.unredirected_hdrs[nume]
			return cerere_noua
else:
	_Redirectionare = None


def _deschizator():
	context = ssl.create_default_context()
	return build_opener(HTTPSHandler(context=context), _Redirectionare())


def cerere(metoda, adresa, antete=None, parametri=None, corp_json=None, maxim=MAX_OCTETI, timp=TIMP_S):
	"""-> (code, headers (dict with lowercase names), bytes). Parameters are put in the address in alphabetical order (as
	OpenSubtitles requires). An HTTP error response (4xx, 5xx) does not raise: it returns with its code."""
	if parametri:
		adresa += ("&" if "?" in adresa else "?") + urlencode(sorted((k, v) for k, v in parametri.items() if v not in (None, "")))
	antete = dict(antete or {})
	antete.setdefault("User-Agent", agent())
	date = None
	if corp_json is not None:
		date = json.dumps(corp_json).encode("utf-8")
		antete["Content-Type"] = "application/json"
	_asteapta(urlsplit(adresa).netloc)
	r = Request(adresa, data=date, headers=antete, method=metoda)
	try:
		raspuns = _deschizator().open(r, timeout=timp)
		cod = raspuns.getcode()
	except HTTPError as e:
		raspuns = e
		cod = e.code
	except (URLError, ssl.SSLError, OSError) as e:
		from Components import HdsDiagnosticHttps
		HdsDiagnosticHttps.noteaza([(adresa, False, e)])
		motiv = getattr(e, "reason", e)
		ceas = _mesajCeas(e)
		if ceas:
			eroare = EroareRetea(ceas)
			eroare.ceas = True
			raise eroare
		raise EroareRetea(_t("Receptorul nu a putut ajunge la %s (%s).") % (urlsplit(adresa).netloc, motiv))
	from Components import HdsDiagnosticHttps
	HdsDiagnosticHttps.noteaza([(adresa, True, None)])
	try:
		corp = raspuns.read(maxim + 1)
	except (OSError, ValueError) as e:
		raise EroareRetea(_t("Răspunsul de la %s s-a întrerupt (%s).") % (urlsplit(adresa).netloc, e))
	finally:
		try:
			raspuns.close()
		except Exception:
			pass
	if len(corp) > maxim:
		raise EroareRetea(_t("Răspunsul de la %s e prea mare.") % urlsplit(adresa).netloc)
	antete_r = dict((k.lower(), v) for k, v in (raspuns.headers.items() if getattr(raspuns, "headers", None) else []))
	return cod, antete_r, corp


def json_din(corp):
	"""Bytes of a response -> JSON object, or None."""
	try:
		return json.loads(corp.decode("utf-8"))
	except (ValueError, UnicodeDecodeError, AttributeError):
		return None
