# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# aspect_web.py: web pages for aspect and information screens, gathered in one place, so plugin.py can
# link them with two loops (routes under /api and pages at
#   the root): marime_text_web /size-text Menu > Interface and aspect > Text size (Screens/FontSetup.py)
#   margini_web /screen-margins Menu > Interface and aspect > Screen margins (Screens/OSDCalibration.py)
#   font_interfata_web /font-interface Menu > Interface and aspect > Interface font (Screens/HdsFontInterfata.py)
#   culori_web /colours-skin Skin settings > Role-based colors (skin plugin, HdsSkinSetari)
#   informatii_tabel_web /information System information as tables (replaces route in informatii_web.py)
#   tema_tv_web /theme-tv Menu > Interface and aspect > Interface theme (Classic / Pro, only on
#                                           TV; Screens/HdsTemaInterfata.py)
#   meniu_pagini_web pages of menu entries that only opened on the TV (power, disks, logs,
#                                           network, media, extensions and others; list in its module)
#   playlisturi_web /playlists channel lists ready for home players (web only; button
#                                           in /channels)
#
# Each module has routes(base, resource) -> ({name: /api resource}, {name: page resource}). A module that cannot load does
# not break the rest: it is written in the log and its pages are missing.

MODULE = ("marime_text_web", "margini_web", "font_interfata_web", "culori_web", "informatii_tabel_web", "tema_tv_web",
	"meniu_pagini_web", "playlisturi_web", "vremea_web", "ci_web")


# Addresses are linked without importing pages at boot.
AMANATE = {
	'marime_text_web': ((b'size-text', b'size-text-set'), (b'size-text',)),
	'margini_web': ((b'screen-margins', b'screen-margins-set'), (b'screen-margins',)),
	'font_interfata_web': ((b'font-interface', b'font-interface-set', b'font-interface-file'), (b'font-interface',)),
	'culori_web': ((b'colours-skin', b'colours-skin-set', b'colours-skin-custom', b'colours-skin-palette', b'colours-skin-restart'), (b'colours-skin',)),
	'informatii_tabel_web': ((b'information',), (b'information',)),
	'tema_tv_web': ((b'theme-tv', b'theme-tv-set', b'theme-tv-restart', b'theme-tv-photo', b'theme-tv-reload', b'theme-tv-resolution', b'theme-tv-background', b'theme-tv-background-select', b'theme-tv-background-photo'), (b'theme-tv',)),
	'playlisturi_web': ((b'playlists', b'playlists-m3u'), (b'playlists',)),
	'vremea_web': ((b'weather', b'weather-set', b'weather-cities'), (b'weather',)),
	'ci_web': ((b'ci', b'ci-command', b'ci-allocation', b'ci-choices'), (b'common-interface',)),
}


def rute(baza, resource):
	try:
		from .rute_amanate import rute as amanate
	except ImportError:
		from rute_amanate import rute as amanate
	api, pagini = {}, {}
	for nume in MODULE:
		try:
			if nume in AMANATE:
				chei, pag = AMANATE[nume]
				a, p = amanate(nume, chei, lambda m: m.rute(baza, resource), resource, pagini=pag)
			else:
				modul = __import__(__name__.rsplit(".", 1)[0] + "." + nume, fromlist=[nume]) if "." in __name__ else __import__(nume)
				a, p = modul.rute(baza, resource)
		except Exception as eroare:
			print("[HdsWebControl] %s nu s-a incarcat: %r" % (nume, eroare))
			continue
		api.update(a)
		pagini.update(p)
	api.update(ruteEcm(baza))
	if b"theme-tv" in pagini:
		original = pagini[b"theme-tv"]
		class TemaCuEcm(resource.Resource):
			isLeaf = True

			def render_GET(self, request):
				return paginaEcm(original.render(request))
		pagini[b"theme-tv"] = TemaCuEcm()
	return api, pagini


def N_(text):
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def ecmAspect(argumente=None):
	"""Same configuration and save as the INFO button in the Interface theme."""
	from Components import HdsEcmTema as E
	if argumente is not None:
		value = argumente.get("compact")
		if value not in ("da", "nu"):
			return {"result": False, "message": _t(N_("Alege Da sau Nu."))}
		E.alegeCompact(value == "da")
	return {"result": True, "compact": E.compact()}


def ruteEcm(baza):
	class Stare(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, ecmAspect())
			except Exception:
				return self._eroare(request, _t(N_("Alegerea ECM nu poate fi citită.")), 500)

	class Scrie(baza):
		schimbaCeva = True

		def render_POST(self, request):
			from .tema_tv_web import argumente
			try:
				return self._raspunde(request, ecmAspect(argumente(request)))
			except Exception:
				return self._eroare(request, _t(N_("Alegerea ECM nu a putut fi salvată.")), 500)

	return {b"ecm-aspect": Stare(), b"ecm-aspect-set": Scrie()}


def paginaEcm(date):
	"""Extends only the authorized theme page, keeping the gate and request/CSRF."""
	if not isinstance(date, bytes) or b"var CFG =" not in date:
		return date
	from html import escape
	sectiune = ('<section class="card rezolutie"><h2><label for="ecmCompact">%s</label></h2>'
		'<select id="ecmCompact" disabled><option value="nu">%s</option><option value="da">%s</option></select>'
		'<p>%s</p><p id="ecmMesaj" role="status"></p></section>') % tuple(escape(_t(t)) for t in (
		N_("Rând ECM compact"), N_("Nu"), N_("Da"),
		N_("Prescurtări comune și fontul parametrilor. Punctele … indică informații păstrate în pagina Acces din a doua bară.")))
	import json
	eroare = json.dumps(_t(N_("Receptorul nu răspunde.")), ensure_ascii=True)
	script = '''<script>
(function(){
 var a=document.getElementById('ecmCompact'), m=document.getElementById('ecmMesaj'), aleasa=null;
 function arata(d){if(!d.result){throw new Error(d.message || %s);} aleasa=d.compact?'da':'nu'; a.value=aleasa;}
 function esec(e){if(aleasa!==null){a.value=aleasa;} m.textContent=e.message || %s;}
 cerere('/api/ecm-aspect').then(arata).then(function(){a.disabled=false;}).catch(esec);
 a.addEventListener('change',function(){
  a.disabled=true; m.textContent='';
  var d=new URLSearchParams(); d.set('compact',a.value);
  cerere('/api/ecm-aspect-set','POST',d).then(arata).catch(esec).finally(function(){a.disabled=false;});
 });
})();</script>''' % (eroare, eroare)
	return date.replace(b"</main>", sectiune.encode("utf-8") + b"</main>", 1).replace(
		b"</body>", script.encode("utf-8") + b"</body>", 1)
