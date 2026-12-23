# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Aceeași setare ca pe receptor. Vocea și mostra sunt cele din /dublaj."""
from html import escape

from Components import HdsCititor as C


def pagina(stil, configurare):
	return """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titlu}</title><style>{stil}
main{{max-width:42rem;margin:auto;padding:1.2rem}}
label,select,button,a{{font-size:1.15rem}}select,button{{padding:.6rem;margin:.5rem}}
:focus-visible{{outline:3px solid currentColor;outline-offset:3px}}
</style></head><body><main>
<h1>{titlu}</h1>
<p id="ajutor">{ajutor}</p>
<form id="formular">
<label for="activ">{titlu}</label>
<select id="activ" aria-describedby="ajutor">
<option value="0">{nu}</option><option value="1" {ales}>{da}</option></select>
<button type="submit">{salveaza}</button>
</form>
<p role="status" id="stare" data-bun="{bun}" data-eroare="{eroare}"></p>
<a id="voce" href="/dublaj">{voce}</a>
<p>{comun}</p>
<script>
const cfg = {configurare}, stare = document.getElementById("stare");
const sufix = cfg.jeton ? "?token=" + encodeURIComponent(cfg.jeton) : "";
document.getElementById("voce").href += sufix;
document.getElementById("formular").onsubmit = async function(e) {{
  e.preventDefault();
  const buton = this.querySelector("button");
  buton.disabled = true;
  stare.textContent = "";
  try {{
    const raspuns = await fetch("/api/screen-reader-set" + sufix, {{
      method: "POST", headers: {{"X-HDS-CSRF": cfg.csrf}},
      body: new URLSearchParams({{activ: document.getElementById("activ").value}})
    }});
    const date = await raspuns.json();
    stare.textContent = date.result ? stare.dataset.bun : stare.dataset.eroare;
  }} catch (err) {{ stare.textContent = stare.dataset.eroare; }}
  finally {{ buton.disabled = false; }}
}};
</script></main></body></html>""".format(
		stil=stil, configurare=configurare, ales="selected" if C.setare().value else "",
		titlu=escape(_("Cititor de ecran")), ajutor=escape(C.indiciu()),
		da=escape(_("Da")), nu=escape(_("Nu")), salveaza=escape(_("Salvează")),
		bun=escape(_("Setare salvată.")), eroare=escape(_("Setarea nu a putut fi salvată.")),
		voce=escape(_("Voce, viteză și mostră")),
		comun=escape(_("Vocea și viteza se folosesc și la dublajul subtitrărilor."))).encode("utf-8")


def rute(baza, resource):
	class Setare(baza):
		schimbaCeva = True

		def render_POST(self, request):
			valori = request.args.get(b"activ")
			if valori not in ([b"0"], [b"1"]):
				return self._eroare(request, _("Alege Da sau Nu."), 400)
			C.seteaza(valori == [b"1"])
			return self._raspunde(request, {"result": True, "activ": C.setare().value})

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from . import plugin as P
			if not P._esteAdresaLocala(P._adresaClient(request)):
				request.setResponseCode(403)
				return b""
			P._anteteHtml(request)
			if P.PARAM_JETON in request.args and P._jetonValid(request):
				cfg = P._configPanou("", P._jetonConfigurat(), "")
			else:
				secret, browser = P._sesiuneDinCerere(request)
				if browser is None:
					return P._PAGINA_ASOCIERE.encode("utf-8")
				cfg = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
			return pagina(P._STIL_COMUN, cfg)

	return {b"screen-reader-set": Setare()}, Pagina()
