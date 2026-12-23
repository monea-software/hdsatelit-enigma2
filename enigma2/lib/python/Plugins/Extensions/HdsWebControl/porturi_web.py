# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# porturi_web.py: port watchdog in the web interface (HdsWebControl), pair of the TV query from
# Components/HdsPorturi.py (from 0.7.4). SINGLE LOGIC: reading, conflicts, plan and
# change are in HdsPorturi; here only the routes.
#
# Routes (common gateway of HdsJsonResource; anything that changes requires cookie, POST, same origin and CSRF
#   header): GET /api/ports-conflicts current conflicts, as text to show: [{"port", "type", "text",
#                                               "proposal"}], plus "button" (button text, translated)
#   POST /api/ports-conflicts-change?port=N moves services from the conflict on port N (no port: all) to the
#                                               next free ports; the response states the new ports. The
# panel (plugin.py, "Now on receiver" card, under "module web interface" links) shows a warning row with the
# "Change port" button for each conflict. The "Not now" postponement on the TV does not hide the row in the panel.
#
# THREAD: reading (/proc, settings) and writing settings run on a separate thread (meniu_comun_web.peFir);
# setting moved extensions and restarting moved modules is done on thread enigma2 (HdsPorturi.termina_pe_principal, via
# reactor.callFromThread). The file imports nothing from enigma2 on load: tests provide module P (HdsPorturi).

_STEAG_CITIRE = [False]
_STEAG_SCHIMBARE = [False]
MAX_VALOARE = 8


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _p(P=None):
	if P is not None:
		return P
	from Components import HdsPorturi
	return HdsPorturi


def stare(P=None):
	"""For GET /api/ports-conflicts (on a separate thread)."""
	P = _p(P)
	try:
		a = P.analiza_web()
		return {"result": True, "conflicte": P.pentru_om(a), "buton": _t(P.BUTON_SCHIMBA), "titlu": _t(P.TITLU)}
	except Exception as eroare:
		print("[HdsWebControl] porturi: %s: %s" % (eroare.__class__.__name__, eroare))
		return {"result": False, "conflicte": []}


def port_din_cerere(request):
	"""The port from ?port=N, or None (no port: all conflicts). ValueError for a value that is not a port."""
	valori = (getattr(request, "args", None) or {}).get(b"port") or (getattr(request, "args", None) or {}).get("port")
	if not valori:
		return None
	v = valori[0]
	if isinstance(v, bytes):
		v = v.decode("ascii", "replace")
	v = str(v).strip()[:MAX_VALOARE]
	if not v.isdigit() or not 0 < int(v) < 65536:
		raise ValueError(v)
	return int(v)


def schimba(port, P=None, pe_principal=None):
	"""For POST /api/ports-conflicts-change (on a separate thread): change, then what is needed on the enigma2 thread."""
	P = _p(P)
	try:
		r = P.schimba_viu(port)
	except Exception as eroare:
		print("[HdsWebControl] porturi: %s: %s" % (eroare.__class__.__name__, eroare))
		return {"result": False, "message": _t("Eroare pe receptor: %s") % eroare.__class__.__name__}
	P.uita_analiza_web()
	(pe_principal or P._pe_principal)(lambda: P.termina_pe_principal(r))
	return {"result": bool(r["ok"]), "message": r["mesaj"], "mutate": [{"nume": m["nume"], "de": m["de"],
		"la": m["la"]} for m in r["mutate"]]}


def rute(baza, P=None, pe_fir=None, pe_principal=None):
	"""Resources under /api. `baza` is HdsJsonResource from plugin.py."""

	def lucru(request, functie, steag, termen):
		f = pe_fir
		if f is None:
			from .meniu_comun_web import peFir
			f = peFir
		return f(request, functie, steag, termen)

	class ConflicteResource(baza):
		def render_GET(self, request):
			if _STEAG_CITIRE[0]:
				return self._raspunde(request, {"result": False, "ocupat": True, "conflicte": []})
			return lucru(request, lambda: stare(P), _STEAG_CITIRE, 20)

	class SchimbaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				port = port_din_cerere(request)
			except ValueError:
				return self._eroare(request, _t("Portul ales nu există."))
			if _STEAG_SCHIMBARE[0]:
				return self._raspunde(request, {"result": False, "message": _t("Așteaptă să se termine comanda de acum.")})
			return lucru(request, lambda: schimba(port, P, pe_principal), _STEAG_SCHIMBARE, 30)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	return {
		b"ports-conflicts": ConflicteResource(),
		b"ports-conflicts-change": SchimbaResource(),
	}
