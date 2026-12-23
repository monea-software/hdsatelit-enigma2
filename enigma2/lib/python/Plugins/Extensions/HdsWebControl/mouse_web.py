# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# mouse_web.py: mouse on the receiver screen in the web interface (HdsWebControl). Here is only the web part:
# route and page script. What happens on a click (list, row, button, scroll bar, wheel) is in Components/HdsMouseEcran.py,
# the same logic that a USB mouse connected to the receiver can use later; no second logic here.
#
# Route (common gate of HdsJsonResource, like /api/remotecontrol: local network, then ?token= or the associated browser
# cookie; with cookie, only POST, from the receiver page, with X-HDS-CSRF header; while the "SSH Access" screen is open
# on the TV, only from a browser connected with the code, same as keys):
#   POST /api/mouse?type=click|double|drag|dragend|wheel|right|middle|page|end|text&xp=&yp= (GET only with ?token=) xp,
#     yp: location in screen percentages (0-100, with decimals), or x, y in screen pixels enigma2 (1920x1080);
#     clicks=1|2 (which click: 2 = double click); drag: also x0p, y0p (or x0, y0) = location where pressed,
#     new=1 at the first drag movement; click / double: mode=ctrl|shift|ctrl,shift = keys held during click on the
#     page (Ctrl / Shift + click in channel editor: checkboxes), missing = no
#     key; wheel: steps = -12..12 (positive = down), 3 or more = one page;
#     right = EXIT, middle (wheel click) = MENU, as in emulator; names indicate the mouse button, not the key;
#     page (Page Up/Down from page keyboard): steps=-1|1, one page in the main list, without channel +/- list; end
#     (Home/End): steps=-1|1, first or last row of the main list; text: text=written
#     characters (at most HdsMouseEcran.TEXT_MAXIM; %08 = Backspace): in the text field opened on the TV, otherwise
#     remote control keys (digits, M, I, E, T, space, Backspace); see HdsMouseEcran.text. Keys without
#   signs (arrows, Enter, Esc, F1-F4) leave the page via /api/remotecontrol, like remote control keys from the
#   panel (mouse-ecran.js, KEYS).
#   -> {result, type, done: selection|ok|button|bar|scroll|key|nothing, screen, list, row, key, name, total, drag}
#
# Page: in_panou(page) puts the mouse-ecran.js script (the file next to it, read once) into the main panel, with its text
# translations in the menu language in place of the SEMN_TEXTE sign, before the panel script. The script stays on the page, not
# at its own address: this is how it works even with the panel opened with ?token= (the page policy there does not receive
# scripts from other addresses).
#
# THREAD: render_* runs on the enigma2 thread (reactor is the enigma2 loop), so screens are accessed directly, like remote
# control keys. The module imports nothing from enigma2 on load: PC probes provide the session and their keys.
import json
import os


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated at serving with _t()."""
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# Script texts (mouse-ecran.js, TEXTE: same keys and same Romanian), translated at serving.
TEXTE = {
	"ajutor": N_("Mouse pe ecran: clic = alege, dublu clic = OK, clic dreapta = Ieșire, clic pe rotiță = Meniu; după un clic în casetă, rotița = sus și jos (un clic în afară o oprește)."),
	"taste": N_("Tastatura, cu caseta activă: săgeți, Enter = OK, Esc sau Backspace = Ieșire, 0-9, PgUp/PgDn = pagină (la privit, canal), Home/End, F1-F4 = culorile, M = Meniu, I = Info, E = EPG, T = Teletext, spațiu = Pauză; într-un câmp de text deschis pe televizor, literele se scriu în el."),
	"tastatura": N_("Tastatură: %s"),
	"ajutor_deget": N_("Pe ecran: atinge = alege, atinge rândul ales = OK, glisează spre dreapta sau Înapoi = Ieșire, ține apăsat = Meniu; după o atingere în casetă, glisarea în sus și în jos derulează lista."),
	"ajutor_live": N_("Mouse-ul merge pe imaginea live cu \"Afișajul receptorului\" pornit."),
	"tasta": N_("Mouse: %s"),
	"rand": N_("Mouse: rândul %s"),
	"nimic": N_("Mouse: nimic de apăsat acolo"),
	"eroare": N_("Clicul nu a ajuns la receptor (%s)."),
	"telecomanda": N_("Telecomandă"),
	"telecomanda_titlu": N_("Telecomanda peste imagine, pe ecranul întreg"),
	"muta": N_("Trage de aici ca să muți telecomanda"),
	"ascunde": N_("Ascunde telecomanda"),
}
SEMN_TEXTE = "/*__TEXTE__*/null"
FISIER_JS = "mouse-ecran.js"
# Beginning of the panel script (_PAGINA_PANOU, before its __CONFIG__ replacement): the mouse script is placed
# before it, so the last </script> remains the panel's (ecran_negru_web, standby_tv_web, and acces_web put their script
# before the last </script>). It does not need panel functions on load: request, live, and grabesteCaptura look for
# them only at a click.
ANCORA = "<script>\nvar CFG = __CONFIG__;"
SEMN_PUS = "window.HDS_MOUSE_PLAYER = legaLive;"


def _caleJs():
	return os.path.join(os.path.dirname(os.path.abspath(__file__)), FISIER_JS)


def scriptTradus():
	"""mouse-ecran.js with its text translations instead of the SEMN_TEXTE sign (JSON ASCII only, so no "</").
	Read at each panel (like player.js in tv_web.py): a small file, and an update to it works without reboot."""
	with open(_caleJs(), "rb") as f:
		text = f.read().decode("utf-8")
	traduse = json.dumps(dict((k, _t(v)) for k, v in TEXTE.items()), ensure_ascii=True, sort_keys=True)
	return text.replace(SEMN_TEXTE, traduse, 1)


def in_panou(pagina):
	"""Main panel with mouse on screen: script before the panel script (ANCHOR). Without anchor (only
	once), without screen box or script file, the page remains as is."""
	try:
		# The "already placed" sign is a line of the script, not its name: the panel itself calls window.HDS_MOUSE_PLAYER.
		if pagina.count(ANCORA) != 1 or 'id="cutieCaptura"' not in pagina or SEMN_PUS in pagina:
			return pagina
		js = scriptTradus()
		if "</script" in js.lower():
			raise ValueError("scriptul are </script> in el")
		i = pagina.index(ANCORA)
		return pagina[:i] + "<script>\n" + js + "\n</script>\n" + pagina[i:]
	except Exception as eroare:
		print("[HdsWebControl] mouse pe ecran: %s" % eroare)
		return pagina


# ---------------------------------------------------------------- ruta
_MOUSE = {}


def _mouse(sesiune, apasa, M=None):
	"""A single MouseEcran for all browsers (remembers the last click and drag on the bar)."""
	if "m" not in _MOUSE:
		if M is None:
			from Components import HdsMouseEcran as M

		def ecranCurent():
			s = sesiune() if sesiune is not None else None
			return getattr(s, "current_dialog", None) if s is not None else None
		_MOUSE["m"] = M.MouseEcran(ecranCurent, apasa)
	return _MOUSE["m"]


def _arg(request, nume):
	v = request.args.get(nume.encode("ascii"))
	if not v:
		return None
	return v[0].decode("utf-8", "replace").strip()


def _numar(request, nume, fel=float):
	v = _arg(request, nume)
	if v is None or v == "":
		return None
	return fel(v)


MODURI = ("ctrl", "shift")


def _mod(text):
	"""mod=ctrl|shift|ctrl,shift -> set of held keys; None when missing (screen reads receiver keyboard)."""
	if text is None:
		return None
	alese = frozenset(t.strip() for t in text.lower().split(",") if t.strip())
	if not alese <= frozenset(MODURI):
		raise ValueError("mod trebuie sa fie ctrl, shift sau ctrl,shift")
	return alese


def _punct(request, M, px, py, pp_x, pp_y):
	"""(x, y) in enigma2 screen pixels, from x/y (pixels) or from percentages; (None, None) when missing."""
	xp, yp = _numar(request, pp_x), _numar(request, pp_y)
	if xp is not None and yp is not None:
		if not (-1.0 <= xp <= 101.0 and -1.0 <= yp <= 101.0):
			raise ValueError("procentele trebuie sa fie intre 0 si 100")
		return M.dinProcente(xp, yp)
	x, y = _numar(request, px, int), _numar(request, py, int)
	if x is not None and y is not None:
		w, h = M.marimeEcran()
		if not (0 <= x < w and 0 <= y < h):
			raise ValueError("x, y trebuie sa fie in ecran (%dx%d)" % (w, h))
		return x, y
	return None, None


def raspunde(request, sesiune, apasa, M=None, acces_ssh=None):
	"""Route work: (body, cod_http). Separate from resource, so PC tests can run it without twisted."""
	if M is None:
		from Components import HdsMouseEcran as M
	fel = _arg(request, "fel") or ""
	if fel not in M.GESTURI:
		return {"result": False, "message": _t("'fel' trebuie sa fie unul din: %s") % ", ".join(M.GESTURI)}, 400
	try:
		x, y = _punct(request, M, "x", "y", "xp", "yp")
		x0, y0 = _punct(request, M, "x0", "y0", "x0p", "y0p")
		clicuri = max(1, min(3, _numar(request, "clicuri", int) or 1))
		pasi = max(-M.PASI_MAXIM, min(M.PASI_MAXIM, _numar(request, "pasi", int) or 0))
		nou = _arg(request, "nou") == "1"
		mod = _mod(_arg(request, "mod"))
		# Text without strip: space is a sign.
		brut = request.args.get(b"text")
		text = brut[0].decode("utf-8", "strict") if brut else ""
	except (ValueError, TypeError) as eroare:
		return {"result": False, "message": "parametri gresiti: %s" % eroare}, 400
	if fel in ("clic", "dublu", "drag") and x is None:
		return {"result": False, "message": "lipseste locul: xp si yp (procente) sau x si y (pixeli)"}, 400
	if fel == "text" and not 0 < len(text) <= M.TEXT_MAXIM:
		return {"result": False, "message": "text: intre 1 si %d semne" % M.TEXT_MAXIM}, 400
	try:
		extra = {"mod": mod} if mod is not None else {}
		rezultat = _mouse(sesiune, apasa, M).gest(fel, x, y, clicuri=clicuri, pasi=pasi, x0=x0, y0=y0, nou=nou, text=text,
			**extra)
	except Exception as eroare:
		print("[HdsWebControl] mouse %s: %s" % (fel, eroare))
		return {"result": False, "message": "mouse: %s" % eroare}, 500
	corp = {"result": True, "fel": fel}
	corp.update(rezultat)
	return corp, 200


def rute(HdsJsonResource, resource, sesiune, apasa):
	"""{b"mouse": resource}. session() gives the enigma2 session (screen above: current_dialog), press(code) sends a key like
	remote control from web (plugin.py, _trimiteTasta)."""

	class MouseResource(HdsJsonResource):
		# GET remains for scripts with ?token=; from browser, POST with CSRF header (schimbaCeva, like remotecontrol).
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			corp, cod = raspunde(request, sesiune, apasa)
			return self._raspunde(request, corp, cod)

	return {b"mouse": MouseResource()}
