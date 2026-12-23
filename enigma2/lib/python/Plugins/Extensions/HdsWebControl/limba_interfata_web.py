# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# limba_interfata_web.py: "Menu language" in the web interface (HdsWebControl).
#
# On the receiver: language_setup entry from menu.xml (Screens/LanguageSelection.py). Here: the same list of languages
# (Components/Language.py, getLanguageList), with the same names as on the receiver (Components/language_cache.py, in the currently
# selected language), and the same change as OK on the receiver (LanguageSelection.run):
# config.osd.language, activateLanguage, config.misc.languageselected = 0, then saving settings. Like on the receiver, the
# interface does not restart: what is opened from now on is in the new language, already open screens remain until closed.
#
# Routes (common gateway of HdsJsonResource: local network, then ?token= or the associated browser cookie;
# anything that changes something requires, with cookie, POST, same
#   origin and the panel's CSRF header): GET /api/language-interface current language and list of languages (code,
#   name from the receiver) POST /api/language-interface-set?limba=ro_RO changes menu
#   language and saves it GET /language-interface page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread (activateLanguage calls language notifications,
# which change texts in memory). The file imports nothing from enigma2 upon loading: PC tests provide their own language
# (Lg), settings (cfg), and name (nume).

MAX_COD = 16


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _limba(Lg=None):
	if Lg is not None:
		return Lg
	from Components.Language import language
	return language


def _config(cfg=None):
	if cfg is not None:
		return cfg
	from Components.config import config
	return config


def _nume(nume=None):
	"""{active language: {code: language name}} of the screen on TV (Components/language_cache.LANG_TEXT)."""
	if nume is not None:
		return nume
	try:
		from Components.language_cache import LANG_TEXT
		return LANG_TEXT
	except ImportError:
		return {}


def _salveazaFisierul(configfile=None):
	if configfile is None:
		from Components.config import configfile
	configfile.save()


def _listaCuStick(Lg):
	try:
		return Lg.getLanguageList(suplimentare=True)
	except TypeError:
		return Lg.getLanguageList()


def _peStick(pe_stick=None):
	"""Vu+ Solo SE with the second part: languages without a catalog come from the stick (Components/Language.limbiPeStick); otherwise
	from the feed, alone (small image). On PC, without module: from the feed."""
	if pe_stick is not None:
		return pe_stick
	try:
		from Components.Language import limbiPeStick
		return limbiPeStick()
	except ImportError:
		return False


def _eticheta(pe_stick=None):
	return _t("(pe stick)") if _peStick(pe_stick) else _t("(se descarcă)")


def _cereDescarcarea():
	"""Components/HdsLimbaRestaurare.cereAcum: chosen language is downloaded and installed automatically, on the spot."""
	try:
		from Components import HdsLimbaRestaurare
		HdsLimbaRestaurare.cereAcum(spus=True)
	except Exception as e:
		print("[HdsWebControl] descarcarea limbii: %r" % (e,))


def _textSeDescarca(nume):
	try:
		from Components.HdsLimbaRestaurare import textSeDescarca
		return textSeDescarca(nume)
	except ImportError:
		return _t("Limba %s se descarcă și se instalează singură când receptorul are internet. "
			"Până atunci meniurile sunt în engleză.") % nume


def _limbi(Lg, cfg, nume, pe_stick=None):
	"""[[code, name]] in the order from TV; name as in LanguageSelection.updateList (in the currently chosen language), otherwise
	the name from the language list."""
	activa = cfg.osd.language.value
	instalate = {c for c, d in Lg.getLanguageList()}
	lista = _listaCuStick(Lg)
	if activa not in [c for c, d in lista]:
		# Saved language is hidden (Components/Language.py, LIMBI_COMPLETE): name in the language the menus are in.
		activa = Lg.getActiveLanguage() or activa
	texte = nume.get(activa, {})
	eticheta = None
	rez = []
	for cod, date in lista:
		# date = (name, language, country); name key is limba_tara, as on TV
		cheie = "%s_%s" % (date[1], date[2]) if len(date) > 2 else cod
		if cod not in instalate and eticheta is None:
			eticheta = _eticheta(pe_stick)
		rez.append([cod, (texte.get(cheie) or (date[0] if date else cod)) +
			(" " + eticheta if cod not in instalate else "")])
	return rez


def _steaguri(coduri):
    import base64
    import re
    try:
        from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
    except ImportError:
        return {}
    rez = {}
    for cod in coduri:
        tara = cod.rsplit("_", 1)[-1].lower()
        if not re.fullmatch("[a-z]{1,3}(?:-[a-z]{2})?", tara):
            continue
        try:
            with open(resolveFilename(SCOPE_CURRENT_SKIN, "countries/" + tara + ".png"), "rb") as f:
                date = f.read(32769)
            if len(date) <= 32768:
                rez[cod] = "data:image/png;base64," + base64.b64encode(date).decode("ascii")
        except (OSError, TypeError):
            pass
    return rez


def stare(Lg=None, cfg=None, nume=None, pe_stick=None):
	"""For GET /api/language-interface."""
	Lg, cfg, nume = _limba(Lg), _config(cfg), _nume(nume)
	el = cfg.osd.language
	rez = {"result": True, "activa": Lg.getActiveLanguage() or cfg.osd.language.value,
		"aleasa": getattr(el, "saved_value", el.value) or getattr(el, "default", el.value),
		"limbi": _limbi(Lg, cfg, nume, pe_stick),
		"steaguri": _steaguri([c for c, d in _listaCuStick(Lg)])}
	try:
		from Components.HdsLimbiFeed import optiuni
		rez["optiuni"] = optiuni()
	except ImportError:
		pass
	return rez


def seteaza(argumente, Lg=None, cfg=None, nume=None, configfile=None, cere=None, pe_stick=None):
	"""POST /api/language-interface-set?limba=<code >: only a code from the list; same change as OK on TV. A language from the feed
	(without catalog) is saved the same way, and the receiver downloads it automatically, on the spot (request)."""
	Lg, cfg, nume = _limba(Lg), _config(cfg), _nume(nume)
	cod = argumente.get("limba", "")
	if any(c in argumente for c in ("hds_limbi_feed", "hds_limbi_completari")):
		# Requesting options is separate from changing the language.
		from Components.HdsLimbiFeed import salveaza
		salveaza(argumente)
		rez = stare(Lg, cfg, nume, pe_stick)
		rez["message"] = _t("Setările limbilor au fost salvate.")
		return rez
	coduri = [c for c, n in Lg.getLanguageList()]
	if not cod:
		rez = stare(Lg, cfg, nume, pe_stick)
		rez.update({"result": False, "message": _t("Nu s-a trimis nicio limbă.")})
		return rez
	din_feed = False
	if cod not in coduri:
		rez = stare(Lg, cfg, nume, pe_stick)
		if cod in [c for c, n in _listaCuStick(Lg)]:
			if _peStick(pe_stick):
				rez.update({"result": False, "message": _t("Instaleaza limbile din Partea a doua pe stick, apoi alege limba din nou.")})
				return rez
			din_feed = True
		else:
			rez.update({"result": False, "message": _t("Limba „%s” nu există pe receptor.") % cod[:MAX_COD]})
			return rez
	cfg.osd.language.value = cod
	cfg.osd.language.save()
	Lg.activateLanguage(cod)
	cfg.misc.languageselected.value = 0
	cfg.misc.languageselected.save()
	_salveazaFisierul(configfile)
	print("[HdsWebControl] limba meniurilor: %s (din web)" % cod)
	rez = stare(Lg, cfg, nume, pe_stick)
	ales = dict((c, n) for c, n in rez["limbi"]).get(cod, cod)
	if din_feed:
		(cere or _cereDescarcarea)()
		sufix = " " + _eticheta(pe_stick)
		rez.update({"result": True, "message": _textSeDescarca(ales[:-len(sufix)] if ales.endswith(sufix) else ales)})
		return rez
	(cere or _cereDescarcarea)()
	rez.update({"result": True, "message": _t("Limba meniurilor este acum: %s. Ecranele deschise deja pe televizor "
		"se schimbă la următoarea deschidere.") % ales})
	return rez


def argumente(request):
	"""Request arguments as text: {key: text}, no token; only known keys."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ("limba", "hds_limbi_feed", "hds_limbi_completari"):
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def rute(baza, resource, Lg=None, cfg=None, nume=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		"""GET /api/language-interface: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(Lg, cfg, nume))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SeteazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteaza(argumente(request), Lg, cfg, nume))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PaginaResource(resource.Resource):
		"""GET /language-interface: "Menu language" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"language-interface": StareResource(),
		b"language-interface-set": SeteazaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /languages and /clock."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	request.setHeader(b"content-security-policy",
		b"default-src 'self'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
		b"frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("language_setup"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Limba meniurilor</title>
<style>__STIL_COMUN__
  main{max-width:1100px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:.95rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .rand{display:grid;grid-template-columns:1fr minmax(160px,320px);gap:10px;align-items:center;padding:8px 0;}
  .rand label{font-size:.98rem;}
  select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;}
  button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  button:disabled{opacity:.5;cursor:default;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .acum{font-size:.98rem;line-height:1.45;margin:0 0 8px;}
  .butoane{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  #grilaLimbi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}
  #grilaLimbi label{display:flex;align-items:center;gap:8px;padding:10px;border:1px solid var(--bordura);border-radius:8px;overflow-wrap:anywhere;}
  #grilaLimbi label:has(input:checked){background:var(--verde);color:white;}
  #grilaLimbi img{width:36px;height:24px;object-fit:contain;}
  #grilaLimbi.trei{grid-template-columns:repeat(3,minmax(0,1fr));}
  @media (max-width:560px){ .rand{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Limba meniurilor</h1>
<p class="mesaj" id="incarcare">Se citește limba de acum...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Limba de pe televizor</h2>
    <p class="acum" id="acum"></p>
    <select id="limba" class="ascuns" aria-hidden="true" tabindex="-1"></select>
    <div id="grilaLimbi" role="radiogroup" aria-label="Limba meniurilor"></div>
	<p><a href="/part-two">Partea a doua pe stick</a></p>
    <div class="butoane"><button type="button" class="verde" id="salveaza">Salvează</button></div>
    <div class="rand"><label for="hds_limbi_feed">Descarcă automat limba aleasă</label><select id="hds_limbi_feed"><option value="1">Da</option><option value="0">Nu</option></select></div>
    <div class="rand"><label for="hds_limbi_completari">Descarcă ajutorul și modelul OCR al limbii</label><select id="hds_limbi_completari"><option value="1">Da</option><option value="0">Nu</option></select></div>
    <button type="button" id="salveaza-optiuni">Salvează setările limbilor</button>
    <p><a href="/extensions">Extensii: instalarea și ștergerea limbilor</a></p>
    <p class="nota">Limba se schimbă pe loc, fără repornire. Ce se deschide pe televizor de acum apare în limba nouă; ecranele deschise deja se schimbă la următoarea deschidere. Paginile interfeței web se schimbă la următoarea încărcare.</p>
  </section>
  <p class="mesaj" id="mesaj"></p>
  <p class="nota">Aceeași alegere este pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var DATE = null;
var SCHIMBAT = false;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function numeActiv(d){
  var n = d.activa;
  (d.limbi || []).forEach(function(a){ if(a[0] === d.activa){ n = a[1]; } });
  return n;
}
function arata(d, cuAlegere){
  DATE = d;
  if(!OPTIUNI_SCHIMBATE && d.optiuni){
    ["hds_limbi_feed", "hds_limbi_completari"].forEach(function(c){ $(c).value = d.optiuni[c] ? "1" : "0"; });
  }
  $("acum").textContent = "Acum: " + numeActiv(d) + ".";
  if(cuAlegere || !SCHIMBAT){
    var sel = $("limba"); sel.textContent = "";
    (d.limbi || []).forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; sel.appendChild(o); });
    var ales = d.aleasa || d.activa;
    sel.value = ales;
    var grila = $("grilaLimbi"); grila.textContent = "";
    (d.limbi || []).forEach(function(a){
      var label = document.createElement("label"), input = document.createElement("input");
      input.type = "radio"; input.name = "limbaGrila"; input.value = a[0]; input.checked = a[0] === ales;
      input.addEventListener("change", function(){ sel.value = input.value; SCHIMBAT = true; });
      label.appendChild(input);
      if((d.steaguri || {})[a[0]]){ var img = document.createElement("img"); img.src = d.steaguri[a[0]]; img.alt = ""; label.appendChild(img); }
      var text = document.createElement("span"); text.textContent = a[1]; label.appendChild(text); grila.appendChild(label);
    });
    coloaneLimbi();
    SCHIMBAT = false;
  }
}
function coloaneLimbi(){
  var g = $("grilaLimbi");
  g.classList.toggle("trei", g.children.length > 40 && g.clientWidth >= 840);
}
window.addEventListener("resize", coloaneLimbi);
function citeste(cuAlegere){
  return cerere("/api/language-interface").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi limba."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d, cuAlegere);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
$("limba").addEventListener("change", function(){ SCHIMBAT = true; });
$("salveaza").addEventListener("click", function(){
  var q = new URLSearchParams();
  q.set("limba", $("limba").value);
  mesaj("Se trimite...");
  cerere("/api/language-interface-set", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.limbi){ arata(d, true); }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
var OPTIUNI_SCHIMBATE = false;
["hds_limbi_feed", "hds_limbi_completari"].forEach(function(c){
  $(c).addEventListener("change", function(){ OPTIUNI_SCHIMBATE = true; });
});
$("salveaza-optiuni").addEventListener("click", function(){
  var q = new URLSearchParams();
  ["hds_limbi_feed", "hds_limbi_completari"].forEach(function(c){ q.set(c, $(c).value); });
  cerere("/api/language-interface-set", "POST", q).then(function(d){
    mesaj(d.message, !d.result); if(d.result){ OPTIUNI_SCHIMBATE = false; }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
citeste(true);
setInterval(function(){ citeste(false); }, 15000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Descarcă automat limba aleasă"),
		N_("Descarcă ajutorul și modelul OCR al limbii"),
		N_("Salvează setările limbilor"),
		N_("Extensii: instalarea și ștergerea limbilor"),
		N_("Da"), N_("Nu"),
		N_("Partea a doua pe stick"),
		N_("Limba meniurilor"),
		N_("Se citește limba de acum..."),
		N_("Limba de pe televizor"),
		N_("Salvează"),
		N_("Limba se schimbă pe loc, fără repornire. Ce se deschide pe televizor de acum apare în limba "
			"nouă; ecranele deschise deja se schimbă la următoarea deschidere. Paginile interfeței web se "
			"schimbă la următoarea încărcare."),
		N_("Aceeași alegere este pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Acum:"),
		N_("Receptorul nu a putut citi limba."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Receptorul nu răspunde."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
