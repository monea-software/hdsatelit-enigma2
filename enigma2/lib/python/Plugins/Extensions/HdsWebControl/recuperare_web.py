# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Dreambox recovery: cookie, POST, origin and CSRF, then common unique code.

Execution passes through the same TV window and backend as the menu entry.
GET reads the status/page; it never prepares boot_mode.
"""
from html import escape

CONFIRMARE = "dreambox-recuperare"


def _r():
	from Components import HdsDreamboxRecuperare
	return HdsDreamboxRecuperare


def _mc():
	from . import meniu_comun_web
	return meniu_comun_web


def poarta(request, P):
	"""Explicit gate for this action, including whether the base allows scripts."""
	if request.method != b"POST":
		return None, (405, _("Folosește POST pentru cererea de recuperare."))
	if P.PARAM_JETON in request.args:
		return None, (403, _("Deschide pagina recuperării într-un browser conectat."))
	if not P.gazdaPermisa(P._antet(request, b"host"), P._numeProprii()):
		return None, (403, _("Cererea trebuie trimisă din pagina receptorului."))
	secret = P._secretDinCookie(request)
	browser = P.obtineAsociere().sesiune(secret, tip=P.TIP_BROWSER) if secret else None
	if browser is None:
		return None, (401, _("Deschide pagina recuperării într-un browser conectat."))
	if not P._acelasiOriginCerere(request):
		return None, (403, _("Cererea trebuie trimisă din pagina receptorului."))
	if not P.obtineAsociere().csrfValid(secret, P._antet(request, b"x-hds-csrf")):
		return None, (403, _("Confirmarea de securitate a paginii nu este validă. Reîncarcă pagina."))
	return P.csrfPentru(secret), None


def fa(argumente, sesiune, browser, R=None, MC=None, A=None):
	R, MC = R or _r(), MC or _mc()
	if A is None:
		from Components import HdsAlimentare as A
	s = R.stare()
	# The code is linked to both the browser and the model, without keeping the cookie.
	tinta = browser + ":" + s["model"]
	pas = argumente.get("pas", "")
	if pas == "renunta":
		MC.uita(CONFIRMARE, tinta)
		return {"result": True, "message": _("Nu s-a făcut nimic.")}
	if not s["disponibil"] or s["ocupat"]:
		MC.uita(CONFIRMARE, tinta)
		return {"result": False, "message": _("Recuperarea este indisponibilă sau are deja o cerere în curs.")}
	if sesiune is None:
		return {"result": False, "message": _("Interfața receptorului nu este încă pregătită.")}
	from Screens import Standby
	if Standby.inTryQuitMainloop:
		return {"result": False, "message": _("Răspunde întâi întrebării de repornire de pe receptor.")}
	if pas == "intreaba":
		st = A.stareReceptor(sesiune)
		detalii = [_("Pentru revenire poate fi necesar accesul fizic la receptor.")]
		if st.get("inregistrari") or st.get("curand") or st.get("lucrari"):
			detalii.append(_("Sunt înregistrări în curs sau apropiate ori lucrări active. Confirmă și pe receptor."))
		return MC.raspunsIntrebare(CONFIRMARE, tinta, _("Repornești în modul de recuperare?"),
			_("Repornește în modul de recuperare"), detalii)
	if not MC.verifica(CONFIRMARE, tinta, argumente.get("cod", "")):
		return MC.codGresit()
	try:
		R.deschide(sesiune, dupa_ms=1500, confirmat=True)
	except Exception as e:
		print("[recuperare_web] cererea: %r" % e)
		return {"result": False, "message": _("Cererea de recuperare nu a pornit. Încearcă din nou.")}
	return {"result": True, "message": _("Cererea de recuperare a fost trimisă. Dacă apar înregistrări sau lucrări, confirmă pe receptor.")}


def rute(baza, resource, sesiune=None, P=None, R=None, MC=None):
	if P is None:
		from . import plugin as P
	MC, R = MC or _mc(), R or _r()

	class StareResource(baza):
		def render_GET(self, request):
			s = R.stare()
			s["result"] = True
			return self._raspunde(request, s)

	class CerereResource(baza):
		schimbaCeva = True

		def render_GET(self, request):
			request.setHeader(b"allow", b"POST")
			return self._eroare(request, _("Folosește POST pentru cererea de recuperare."), 405)

		def render_POST(self, request):
			browser, refuz = poarta(request, P)
			if refuz is not None:
				return self._eroare(request, refuz[1], refuz[0])
			s = sesiune() if sesiune is not None else MC.sesiune()
			return self._raspunde(request, fa(MC.argumente(request, ("pas", "cod")), s, browser, R, MC))

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			if (not P._esteAdresaLocala(P._adresaClient(request)) or P.PARAM_JETON in request.args or
					not P.gazdaPermisa(P._antet(request, b"host"), P._numeProprii())):
				request.setResponseCode(403)
				return _("Deschide pagina recuperării într-un browser conectat.").encode("utf-8")
			secret, browser = P._sesiuneDinCerere(request)
			if browser is None:
				return MC.pagina(request, pagina_text)
			# Local access without a password automatically receives its own cookie.
			# It does not ask the user for an additional setting for the same action.
			if browser.get("liber"):
				secret, browser = P.obtineAsociere().adaugaSesiune(P._antet(request, b"user-agent") or "",
					P._adresaClient(request) or "")
				P._puneCookie(request, secret, P.DURATA_SESIUNE_S)
			P._anteteHtml(request)
			config = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
			return MC._cuBandaAsistenta(pagina_text(P._STIL_COMUN, config)).encode("utf-8")

	return ({b"dreambox-recovery": StareResource(), b"dreambox-recovery-execute": CerereResource()}, PaginaResource())


def pagina_text(stil, config_pagina):
	MC = _mc()
	sablon = """<!doctype html><html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLU__</title><style>__STIL_COMUN__ __STIL_PAGINI__</style></head><body><main>
<h1>__TITLU__</h1><div id="mesaj"></div><div id="confirmare" class="card ascuns"></div>
<div class="card"><p>__NOTA__</p><button id="recuperare" disabled>__TITLU__</button></div>
<a href="/power">__INAPOI__</a></main><script>__SCRIPT_COMUN__
cerere('/api/dreambox-recovery').then(function(d){
  $('recuperare').disabled = !d.result || !d.disponibil || d.ocupat;
}).catch(nimicNuRaspunde);
$('recuperare').addEventListener('click', function(){
  cuConfirmare('/api/dreambox-recovery-execute', new URLSearchParams(), function(d){
    if(d.result){ $('recuperare').disabled = true; }
  });
});</script></body></html>"""
	return MC.sablon(sablon, stil, config_pagina, {
		"__TITLU__": escape(_("Repornește în modul de recuperare")),
		"__NOTA__": escape(_("Pornești recuperarea Dreambox, fără să instalezi o imagine.")),
		"__INAPOI__": escape(_("Standby și repornire")),
	})
