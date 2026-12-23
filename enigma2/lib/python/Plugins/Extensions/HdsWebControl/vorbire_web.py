# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Same authenticated and CSRF-protected gate as the other receiver settings.
#
# The page shows the key steps of the chosen service in place (the short steps, PASI_SCURTI, and the official key page
# of the translation configurator, traducere_configurare_web). A pasted key goes through the configurator route
# function (traducere_configurare_web.cheie: same checks, then HdsConfigurareTraducere.configurator().porneste_cheie,
# which recognises, probes and saves it in the shared key store). The same request turns speech subtitles on with
# the chosen service: when the key is saved the key store calls HdsVorbire.setariSchimbate() and the TV loop starts
# listening by itself. Key presence is read from the key store (T.chei().stare()), never from the TV loop copy.
import html
import json
import time


from Components import HdsVorbire as V
_t = V._t

ORDINE = ("gemini", "groq", "nvidia", "grok")	# Gemini first: no card needed
_T = None			# translation module given by PC tests (default Components.HdsTraducereSubtitrari)
_C = None			# configurator module given by PC tests (default Components.HdsConfigurareTraducere)
_cerere = {"id": 0, "serviciu": ""}	# the configurator job started from this page
ASTEPTARE_S = 40.0		# no missing-key message on TV while the key check started here runs
REZULTAT_S = 60.0		# how long the result of that check stays the status line; then the live state speaks


def _tcw():
	"""traducere_configurare_web: from the package, or loaded by path when this file is loaded alone (PC tests)."""
	try:
		from . import traducere_configurare_web as m
		return m
	except ImportError:
		import importlib.util
		import os
		import sys
		nume = "hds_vorbire_traducere_configurare_web"
		m = sys.modules.get(nume)
		if m is None:
			cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), "traducere_configurare_web.py")
			spec = importlib.util.spec_from_file_location(nume, cale)
			m = importlib.util.module_from_spec(spec)
			sys.modules[nume] = m
			spec.loader.exec_module(m)
		return m


def _cheia():
	W = _tcw()
	T = W._tr(_T)
	try:
		puse = dict(T.chei().stare())
	except Exception:
		puse = {}
	etichete = W.etichete(T)
	pasi = {}
	for s in ORDINE:
		# the same pieces as W.servicii(T), only for the two speech services (the page asks every second)
		d = W._instructiuni(T, "openai" if s == "grok" else s)
		pasi[s] = {"nume": T.numeServiciu(s), "pagina_cheie": W.doarHttps(d.get("pagina_cheie", "")),
			"pasi": [W._t(p) for p in W.PASI_SCURTI.get(s, ())], "eticheta": etichete.get(s, "")}
		if s == "grok":
			pasi[s].update(pagina_cheie="https://console.x.ai", pasi=[_t("Aceeași cheie Grok se folosește la vorbire și la traducere.")])
			puse[s] = V.cheiPuse().get(s, False)
	conf = None
	if _cerere["id"]:
		c = W._cf(_C).configurator().stare()
		if c.get("id") == _cerere["id"]:
			conf = dict((k, c.get(k)) for k in ("stare", "pas", "mesaj", "ce_faci", "serviciu", "serviciu_nume", "salvat",
				"rezerva"))
			if _cerere["serviciu"] == "grok" and conf.get("serviciu") == "openai":
				conf.update(serviciu="grok", serviciu_nume="Grok (xAI)")
			if conf["stare"] != "lucru":
				V._cheie_asteptata = 0
				_cerere.setdefault("gata_la", time.monotonic())
				if time.monotonic() - _cerere["gata_la"] > REZULTAT_S:
					conf = None
	return {"chei": dict((s, bool(puse.get(s))) for s in ORDINE), "servicii": pasi, "ordine": list(ORDINE),
		"configurare": conf}


def _ceruta(d):
	return d.get("pe_canal") or (not d.get("numai_alese") and (d.get("pornit") or d.get("automat")))


def _textStare(d):
	"""(text, fel) for the status line: lucru, eroare, avertisment, ok or nota."""
	chei, conf, serv = d["chei"], d.get("configurare"), d.get("serviciu")
	nume = lambda s: (d["servicii"].get(s) or {}).get("nume") or s
	if d.get("salveaza"):
		return d.get("mesaj_salvare") or "", "lucru"
	if d.get("recunoastere") == "automat" and not any(chei.values()) and _ceruta(d) and d.get("motiv") == "ascult":
		return d.get("mesaj_local") or d.get("mesaj") or "", "nota"		# the receiver listens (or gets ready): no key needed
	if d.get("recunoastere", "internet") not in ("internet", "automat"):
		if not _ceruta(d) and not (d.get("proba") or {}).get("lucreaza"):
			return _t("Subtitrările din vorbire sunt oprite."), "nota"
		return d.get("mesaj_local") or d.get("mesaj") or "", "nota"
	if conf:
		if conf["stare"] == "lucru":
			return conf.get("pas") or _t("Se trimite..."), "lucru"
		if conf["stare"] != "ok":
			return " ".join(x for x in (conf.get("mesaj"), conf.get("ce_faci")) if x), "eroare"
		if conf.get("serviciu") not in V.SERVICII:
			return _t("Cheia este pentru %s. Alege mai jos un serviciu de recunoaștere a vorbirii.") % (conf.get("serviciu_nume") or conf.get("serviciu") or ""), "avertisment"
	if not any(chei.values()):
		if _ceruta(d):
			text = _t("Subtitrările din vorbire sunt pornite, dar lipsește cheia. Creează cheia mai jos și lipește-o aici.")
			oprire = _t("Sau alege Oprit și apasă Salvează.") if d.get("pornit") else V.textOprireCanal()
			if d.get("recunoastere") == "automat" and d.get("limbi_receptor"):
				text = d["limbi_receptor"] + " " + text
			return text + " " + oprire, "avertisment"
		return _t("Pentru recunoașterea pe internet poți folosi o cheie gratuită. După verificarea cheii, subtitrările pornesc singure."), "avertisment"
	if d.get("mesaj_salvare"):
		return d["mesaj_salvare"], "eroare"
	if not _ceruta(d) and not (d.get("proba") or {}).get("lucreaza"):
		# the TV loop keeps its last reason after a stop: off is said as off
		if d.get("numai_alese"):
			return _t("Pe fiecare canal dorit, alege subtitrarea din vorbire cu tasta SUBTITLE."), "nota"
		return _t("Subtitrările din vorbire sunt oprite."), "nota"
	if d.get("motiv") in ("serviciu", "sunet", "format", "nucleu", "model", "cota", "traducere"):
		# a problem seen now (quota, no sound, the model turned off in the account, speech paused for quota) comes
		# before the key check result
		return d.get("mesaj") or "", "avertisment"
	if d.get("model_oprit"):
		# AS461: the other service listens, but this one has its model turned off in the account (the key is good)
		return d["model_oprit"]["text"], "avertisment"
	if conf and conf["stare"] == "ok":
		return _t("Gata: cheia pentru %s merge, iar subtitrările din vorbire sunt pornite.") % nume(conf["serviciu"]), "ok"
	if not chei.get(serv):
		alt = [s for s in ORDINE if chei.get(s)][0]
		return _t("%s nu are cheie, așa că ascultă %s.") % (nume(serv), nume(alt)), "nota"
	return ("" if d.get("motiv") == "cheie" else d.get("mesaj") or ""), "nota"


def stare():
	from Components import HdsVorbireTV as TV
	d = TV.stare()
	d["mesaj"] = TV.mesaj(d["motiv"], d.get("traducere"), d.get("sunet_cauza"))
	d["alegeri_limba"] = [[x, str(y)] for x, y in V.initConfig().limba.choices.choices]
	d["alegeri_recunoastere"] = [[x, str(y)] for x, y in V.initConfig().recunoastere.choices.choices]
	from Components import HdsTraducereSubtitrari as T
	ritm = T.initConfig().ritm
	d["ritm"], d["alegeri_ritm"] = ritm.value, [[x, str(y)] for x, y in ritm.choices.choices]
	sincron = T.initConfig().sincron
	d["sincron"], d["alegeri_sincron"] = sincron.value, [[x, str(y)] for x, y in sincron.choices.choices]
	d["alegeri_vorbire"] = [[x, str(y)] for x, y in V.initConfig().limba_vorbirii.choices.choices]
	from Components import HdsSubtitrariAspect as A
	d["aspect"] = A.stare()
	d.update(_cheia())
	d["model_oprit"] = _modelOprit(TV, d)
	d["stare_text"], d["stare_fel"] = _textStare(d)
	return d


def _modelOprit(TV, d):
	"""AS461: the first speech service whose model is turned off in the user's account, with the text (the exact step,
	who listens meanwhile) and the official settings page for the button; None when no model is off"""
	oprite = d.get("modele_oprite") or {}
	if not oprite or not _ceruta(d) and not (d.get("proba") or {}).get("lucreaza"):
		return None
	serv = sorted(oprite)[0]
	pagina = getattr(V._traducere(), "PAGINA_MODELE", {}).get(serv, "")
	return {"serviciu": serv, "model": oprite[serv], "text": TV.textModel(),
		"pagina": pagina if pagina.startswith("https://") else ""}


def _valori(a, s):
	"""{nume: valoare} for the speech settings in a, or None on an unknown name or value."""
	valori = {}
	for nume, valoare in a.items():
		if nume in ("pornit", "numai_alese", "intai_postul"):
			if valoare not in ("0", "1"):
				return None
			valori[nume] = valoare == "1"
		elif nume not in ("serviciu", "limba", "recunoastere", "limba_vorbirii") or valoare not in [x for x, y in getattr(s, nume).choices.choices]:
			return None
		else:
			valori[nume] = valoare
	return valori


def _textSincron():
	from Components.HdsImagineIntarziata import textExplicatie
	return textExplicatie().replace("\n\n", " ")


def seteaza(a):
	s = V.initConfig()
	a = dict(a)
	ritm = a.pop("ritm", None)
	if ritm is not None and not V.puneRitm(ritm):
		return {"result": False}
	sincron = a.pop("sincron", None)
	if sincron is not None:
		from Components.HdsImagineIntarziata import puneSincron
		if not puneSincron(sincron):
			return {"result": False}
	if any(n not in ("pornit", "numai_alese", "intai_postul", "serviciu", "limba", "recunoastere", "limba_vorbirii") for n in a):
		return {"result": False, "message": V._t("Setare necunoscută.")}
	valori = _valori(a, s)
	if valori is None:
		return {"result": False}
	if valori.get("pornit") is False:
		_cerere.pop("gata_la", None)
		_cerere.update(id=0, serviciu="")		# an old key check result is not shown after Off
	if not V.salveaza(valori):
		return {"result": False, "message": V.stareSalvare()["mesaj_salvare"] or V._t("Se salvează setările.")}
	return stare()


def cheie(a):
	"""Keep the channel scope when completing speech setup from the phone."""
	W = _tcw()
	s = V.initConfig()
	serv = a.get("serviciu", "")
	if serv not in ORDINE:
		return dict(stare(), result=False, message=_t("Serviciu necunoscut. Nu s-a pornit nimic."))
	valori = _valori({k: a[k] for k in ("limba", "numai_alese") if k in a}, s)
	if valori is None:
		return dict(stare(), result=False, message=_t("Serviciu necunoscut. Nu s-a pornit nimic."))
	if serv == "grok":
		# DUB1912A: the key route takes no "openai" (it needs an address and a model, not just a key), so Grok was refused
		# with "Unknown service"; an xai- key is recognised by its form (OpenAI compatible, https://api.x.ai/v1)
		if not "".join(a.get("cheie", "").split()).startswith("xai-"):
			return dict(stare(), result=False, message=_t("Cheia Grok începe cu xai- (de pe console.x.ai). Nu s-a pornit nimic."))
		r = W.cheie({"cheie": a.get("cheie", ""), "serviciu": "auto"}, set(), _T, _C)
	else:
		r = W.cheie({"cheie": a.get("cheie", ""), "serviciu": serv}, set(), _T, _C)
	if not r.get("result"):
		return dict(stare(), result=False, message=r.get("message") or "")
	_cerere.pop("gata_la", None)
	_cerere.update(id=W._cf(_C).configurator().stare().get("id"), serviciu=serv)
	V._cheie_asteptata = time.monotonic() + ASTEPTARE_S
	valori["serviciu"] = serv
	from Components import HdsPisteLimbi as P, HdsVorbireTV as TV
	if not valori.get("numai_alese", s.numai_alese.value) and not TV.alesPeCanal(P.infobarActiv()):
		valori["pornit"] = True
	if not V.salveaza(valori):
		return dict(stare(), result=False, message=V.stareSalvare()["mesaj_salvare"] or _t("Se salvează setările."))
	return dict(stare(), result=True, pornire_globala="pornit" in valori)


def proba():
	# An explicit request has the same privacy meaning as enabling speech subtitles.
	from Components import HdsVorbireTV as TV, HdsPisteLimbi as P
	p = P.infobarActiv()
	if p is None:
		return {"result": False, "message": V._t("Pornește întâi un canal pe televizor.")}
	if not TV.incearca():
		return {"result": False}
	return stare()


def rute(baza, resource):
	class Stare(baza):
		def render_GET(self, request):
			return self._raspunde(request, stare())

	class Schimba(baza):
		schimbaCeva = True
		def render_POST(self, request):
			from .traducere_subtitrari_web import argumente
			return self._raspunde(request, seteaza(argumente(request)))

	class Cheie(baza):
		schimbaCeva = True
		def render_POST(self, request):
			return self._raspunde(request, cheie(_tcw().argumente(request)))

	class Proba(baza):
		schimbaCeva = True
		def render_POST(self, request):
			return self._raspunde(request, proba())

	class Pagina(resource.Resource):
		isLeaf = True
		def render_GET(self, request):
			from . import plugin as P
			if not P._esteAdresaLocala(P._adresaClient(request)):
				request.setResponseCode(403)
				return b"403"
			P._anteteHtml(request)
			if P.PARAM_JETON in request.args and P._jetonValid(request):
				cfg = P._configPanou("", P._jetonConfigurat(), "")
			else:
				secret, browser = P._sesiuneDinCerere(request)
				if browser is None:
					return P._PAGINA_ASOCIERE.encode("utf-8")
				cfg = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
			return pagina(P._STIL_COMUN, cfg).encode("utf-8")
	return {b"speech": Stare(), b"speech-set": Schimba(), b"speech-key": Cheie(), b"speech-test": Proba()}, Pagina()


STIL = """
  main{max-width:760px;margin:0 auto;overflow-wrap:anywhere;}
  h1{font-size:1.25rem;margin:0 0 6px;line-height:1.3;}
  h2{font-size:1.05rem;margin:0 0 10px;}
  p{line-height:1.45;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:14px 16px;margin:0 0 12px;}
  .alegeri{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;}
  .alegere{display:flex;flex-direction:column;align-items:flex-start;gap:4px;width:100%;min-width:0;min-height:76px;padding:12px 14px;border-radius:10px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;text-align:left;cursor:pointer;}
  .alegere strong{font-size:1.02rem;}
  .alegere.ales{border-color:var(--accent);box-shadow:inset 0 0 0 2px var(--accent);}
  .eticheta{color:#8fd19e;font-size:.84rem;font-style:normal;font-weight:600;line-height:1.35;}
  .semn{font-size:.84rem;font-weight:600;border-radius:6px;padding:1px 8px;}
  .semn.bine{background:rgba(47,143,91,.25);color:#8fd19e;}
  .semn.lipsa{background:rgba(240,198,116,.18);color:#f0c674;}
  button{min-height:44px;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;cursor:pointer;}
  button:disabled{opacity:.55;cursor:default;}
  .mare{display:flex;align-items:center;justify-content:center;width:100%;min-height:52px;margin:10px 0 0;padding:12px 16px;border-radius:10px;font-weight:600;font-size:1.02rem;text-align:center;text-decoration:none;}
  .principal{background:var(--accent);border:1px solid var(--accent);color:#fff;}
  a.mare{color:#fff;}
  input,select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;min-width:0;}
  label{display:block;margin:12px 0 6px;}
  .nota{color:var(--text-slab);font-size:.86rem;margin:8px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .stare{border-radius:8px;padding:10px 12px;margin:0 0 12px;line-height:1.45;border:1px solid var(--bordura);}
  .stare.avertisment{color:#f0c674;background:rgba(240,198,116,.12);border-color:rgba(240,198,116,.45);}
  .stare.eroare{color:#ffb4a8;background:rgba(192,57,43,.14);border-color:rgba(255,180,168,.45);}
  .stare.ok{color:#8fd19e;background:rgba(47,143,91,.16);border-color:rgba(143,209,158,.45);font-weight:600;}
  .stare.lucru{color:#f0c674;}
  .eroare{color:#ffb4a8;}
  .bine{color:#8fd19e;font-weight:600;}
  .traducere-sub{color:#fff3b0;}
  .configurare{display:flex;flex-direction:column;}
  #card-setari,#card-cheie{scroll-margin-top:100px;}
  #fara-cheie{margin-bottom:14px;}
  #card-cheie.primul{order:-1;}
  .pasi{margin:8px 0;padding-inline-start:22px;line-height:1.5;}
  .pasi li{margin:0 0 5px;}
  a.leg{display:inline-block;padding:12px 0;line-height:20px;margin:0 18px 0 0;}
  .ascuns{display:none !important;}
"""


def _json(o):
	return json.dumps(o, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def pagina(stil, cfg):
	from Components import HdsVorbireLocala as L
	# Static labels are translated and escaped before insertion, responses use textContent.
	e = html.escape		# labels go through _t(...) literally, so xgettext sees them
	tx = {"local": not L.potrivire(), "pusa": _t("cheia e pusă"), "fara": _t("fără cheie"), "pentru": _t("Cheia pentru %s"),
		"gemini": _t("3. Creează cheia Gemini"), "pagina": _t("Deschide pagina cheii"),
		"pas4": _t("4. Lipește cheia aici după ce revii de pe pagina Gemini."), "cheie": _t("Lipește cheia"),
		"e_pusa": _t("Cheia pentru %s e pusă."), "lipeste": _t("Lipește întâi cheia."), "trimite": _t("Se trimite..."),
		"nu_raspunde": _t("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.")}
	try:
		drum = _tcw()._drumMeniu("hds_vorbire")
	except Exception:
		drum = e(_t("Meniu"))
	jos = e(_t("Aceleași setări sunt pe televizor, în __DRUM_MENIU__.")).replace("__DRUM_MENIU__", drum)
	alegeri = "".join('<button type="button" class="alegere" id="alege-%s" aria-pressed="false"><strong id="nume-%s">%s</strong>'
		'<em class="eticheta" id="eticheta-%s"></em><span class="semn" id="semn-%s"></span></button>' % (s, s, html.escape(n), s, s)
		for s, n in (("gemini", "Gemini"), ("groq", "Groq"), ("nvidia", "NVIDIA"), ("grok", "Grok (xAI)")))
	return '''<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>''' + e(_t("Subtitrări din vorbire")) + '''</title>
<style>''' + stil + STIL + '''</style>
</head>
<body>
<main>
<h1>''' + e(_t("Subtitrări din vorbire")) + '''</h1>
<p class="stare nota" id="stare" role="status">''' + e(_t("Se citește starea...")) + '''</p>
<a class="mare principal ascuns" id="model-pagina" target="_blank" rel="noopener noreferrer">''' + e(_t("Deschide setările modelelor")) + '''</a>
<button type="button" class="mare ascuns" id="fara-cheie">''' + e(_t("Engleză fără cheie")) + '''</button>
<div class="configurare">
<section class="card" id="card-setari">
  <p class="nota ascuns" id="explicatie-locala"></p>
  <label for="pornit">''' + e(_t("Subtitrări din vorbire")) + '''</label>
  <select id="pornit"><option value="0">''' + e(_t("Oprit")) + '''</option><option value="1">''' + e(_t("Pornit")) + '''</option></select>
  <label for="numai_alese">''' + e(_t("Numai pe canalele alese")) + '''</label>
  <select id="numai_alese"><option value="0">''' + e(_t("Nu")) + '''</option><option value="1">''' + e(_t("Da")) + '''</option></select>
  <label for="intai_postul">''' + e(_t("Folosește întâi subtitrarea postului")) + '''</label>
  <select id="intai_postul"><option value="1">''' + e(_t("Da")) + '''</option><option value="0">''' + e(_t("Nu")) + '''</option></select>
  <label for="recunoastere">''' + e(_t("Recunoașterea vorbirii")) + '''</label>
  <select id="recunoastere"></select>
  <label for="limba_vorbirii">''' + e(_t("Limba vorbirii")) + '''</label>
  <select id="limba_vorbirii"></select>
  <div id="servicii-online">
    <label>''' + e(_t("Serviciul care ascultă")) + '''</label>
    <div class="alegeri" id="alegeri">''' + alegeri + '''</div>
  </div>
  <label for="limba">''' + e(_t("Limba textului")) + '''</label>
  <select id="limba"></select>
  <label for="sincron">''' + e(_t("Imaginea și traducerea")) + '''</label>
  <select id="sincron"></select>
  <p class="nota">''' + e(_textSincron()) + '''</p>
  <label for="ritm">''' + e(_t("Subtitrările live și din vorbire")) + '''</label>
  <select id="ritm"></select>
  <button type="button" class="mare" id="salveaza">''' + e(_t("Salvează")) + '''</button>
</section>
<section class="card" id="card-cheie">
  <h2 id="cheie-titlu">''' + e(_t("Cheia")) + '''</h2>
  <p class="bine ascuns" id="cheie-pusa"></p>
  <button type="button" class="ascuns" id="alta">''' + e(_t("Pune altă cheie")) + '''</button>
  <div id="cheie-bloc">
    <a class="mare principal ascuns" id="cheie-pagina" target="_blank" rel="noopener noreferrer">''' + e(_t("Deschide pagina cheii")) + '''</a>
    <ul class="pasi" id="cheie-pasi"></ul>
    <label for="cheie" id="eticheta-cheie">''' + e(_t("Lipește cheia")) + '''</label>
    <input type="text" id="cheie" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="2048" placeholder="''' + e(_t("lipește cheia aici")) + '''">
    <button type="button" class="mare principal" id="cheie-trimite">''' + e(_t("Verifică și salvează")) + '''</button>
    <p class="mesaj" id="mesaj-cheie" role="status"></p>
  </div>
  <p class="nota">''' + e(_t("Aceeași cheie merge și la traducerea subtitrărilor: receptorul o probează cu o traducere scurtă și pornește și traducerea.")) + '''</p>
</section>
</div>
<p class="nota">''' + html.escape(V.confidentialitate()) + '''</p>
<section class="card" id="card-proba">
  <button type="button" class="mare" id="proba">''' + e(_t("Spune ce auzi acum pe canal")) + '''</button>
  <p class="mesaj traducere-sub" id="text" aria-live="polite"></p>
</section>
<footer>
  <p><a class="leg" href="/translation-configuration">''' + e(_t("Traducerea subtitrărilor: configurare pas cu pas")) + '''</a><a class="leg" href="/translation-subtitles">''' + e(_t("Toate setările traducerii")) + '''</a><a class="leg" href="/">''' + e(_t("Panoul receptorului")) + '''</a></p>
  <p class="nota">''' + jos + '''</p>
</footer>
</main>
<script>
var CONFIG=''' + cfg + ''';
var TX=''' + _json(tx) + ''';
function cerere(url, body){var h={}; if(CONFIG.csrf)h['X-HDS-CSRF']=CONFIG.csrf;
if(CONFIG.jeton)url+=(url.indexOf('?')<0?'?':'&')+'token='+encodeURIComponent(CONFIG.jeton);
if(body)h['Content-Type']='application/x-www-form-urlencoded';
return fetch(url,{method:body?'POST':'GET',headers:h,body:body,credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json()});}
var $=function(x){return document.getElementById(x)}, init=false, ales=null, ultim=null, alta=false, pasiPentru=null;
function nume(d,s){return ((d.servicii||{})[s]||{}).nume||s}
function faraChei(d){return !d.ordine.some(function(c){return d.chei[c]})}
function arataCheia(d,online,fara){
  var s=(d.servicii||{})[ales]||{}, are=!!(d.chei||{})[ales], deschis=!are||alta;
  var ghid=online&&fara&&ales==='gemini';
  $('card-cheie').classList.toggle('primul',ghid);
  $('card-cheie').classList.toggle('ascuns',!online&&fara);
  $('servicii-online').classList.toggle('ascuns',!online&&fara);
  $('fara-cheie').classList.toggle('ascuns',!TX.local||!online||!fara);
  $('explicatie-locala').textContent=d.limbi_receptor||'';
  $('explicatie-locala').classList.toggle('ascuns',['automat','receptor'].indexOf($('recunoastere').value)<0||!d.limbi_receptor);
  $('cheie-pagina').textContent=ghid?TX.gemini:TX.pagina;
  $('eticheta-cheie').textContent=ghid?TX.pas4:TX.cheie;
  (d.ordine||[]).forEach(function(c){var b=$('alege-'+c); if(!b)return; var x=c===ales;
    b.classList.toggle('ales',x); b.setAttribute('aria-pressed',x?'true':'false');
    $('eticheta-'+c).textContent=((d.servicii||{})[c]||{}).eticheta||'';
    var m=$('semn-'+c), p=!!(d.chei||{})[c]; m.textContent=p?TX.pusa:TX.fara; m.className='semn '+(p?'bine':'lipsa');});
  $('cheie-titlu').textContent=TX.pentru.replace('%s',nume(d,ales));
  $('cheie-pusa').textContent=TX.e_pusa.replace('%s',nume(d,ales));
  $('cheie-pusa').classList.toggle('ascuns',!are);
  $('alta').classList.toggle('ascuns',deschis);
  $('cheie-bloc').classList.toggle('ascuns',!deschis);
  if(pasiPentru!==ales){pasiPentru=ales; var ol=$('cheie-pasi'); while(ol.firstChild)ol.removeChild(ol.firstChild);
    (s.pasi||[]).forEach(function(t){var li=document.createElement('li'); li.textContent=t; ol.appendChild(li)});
    var a=$('cheie-pagina'); if((s.pagina_cheie||'').indexOf('https://')===0){a.href=s.pagina_cheie; a.classList.remove('ascuns')}else{a.removeAttribute('href'); a.classList.add('ascuns')}}
}
function mostra(d){
  if(!d||!d.chei){$('stare').textContent=(d&&d.message)||''; $('stare').className='stare eroare'; return;}
  ultim=d;
  var fara=faraChei(d);
  if(!init){d.alegeri_limba.forEach(function(x){var o=document.createElement('option');o.value=x[0];o.textContent=x[1];$('limba').appendChild(o)});
    [['recunoastere',d.alegeri_recunoastere],['limba_vorbirii',d.alegeri_vorbire],['ritm',d.alegeri_ritm],['sincron',d.alegeri_sincron]].forEach(function(a){(a[1]||[]).forEach(function(x){var o=document.createElement('option');o.value=x[0];o.textContent=x[1];$(a[0]).appendChild(o)});$(a[0]).value=d[a[0]];});
    $('pornit').value=d.pornit?'1':'0'; $('limba').value=d.limba;
    $('numai_alese').value=d.numai_alese?'1':'0'; $('intai_postul').value=d.intai_postul===false?'0':'1';
    ales=fara&&['internet','automat'].indexOf(d.recunoastere)>=0?d.ordine[0]:d.serviciu; init=true}
  var online=['internet','automat'].indexOf($('recunoastere').value)>=0;
  arataCheia(d,online,fara);
  var t=d.stare_text||''; if(d.indiciu&&d.stare_fel!=='eroare')t+=(t?' ':'')+'~'+Math.round(d.intarziere)+' s';
  if(!online&&fara&&['internet','automat'].indexOf(d.recunoastere)>=0&&d.stare_fel==='avertisment')t='';
  $('stare').textContent=t; $('stare').className='stare '+(d.stare_fel||'nota')+(t?'':' ascuns');
  var mp=$('model-pagina'), pg=(d.model_oprit||{}).pagina||'';
  if(pg.indexOf('https://')===0){mp.href=pg; mp.classList.remove('ascuns')}else{mp.removeAttribute('href'); mp.classList.add('ascuns')}
  $('text').textContent=(d.proba||{}).text||d.text||'';
  var lucru=!!(d.configurare&&d.configurare.stare==='lucru');
  $('salveaza').disabled=!!d.salveaza; $('cheie-trimite').disabled=lucru||!!d.salveaza;
}
function la(id,f){$(id).addEventListener('click',f)}
$('recunoastere').addEventListener('change',function(){
  if(!ultim)return;
  if(faraChei(ultim))ales=['internet','automat'].indexOf($('recunoastere').value)>=0?ultim.ordine[0]:ultim.serviciu;
  mostra(ultim);
});
la('fara-cheie',function(){
  $('recunoastere').value='receptor'; $('limba_vorbirii').value='en'; $('limba').value='en';
  $('pornit').value='1'; ales=ultim.serviciu; mostra(ultim); $('card-setari').scrollIntoView();
});
['gemini','groq','nvidia','grok'].forEach(function(c){la('alege-'+c,function(){ales=c; alta=false; if(ultim)mostra(ultim)})});
la('alta',function(){alta=true; if(ultim)mostra(ultim); $('cheie').focus()});
la('salveaza',function(){var q=new URLSearchParams(); q.set('pornit',$('pornit').value); q.set('serviciu',ales||'gemini'); q.set('limba',$('limba').value);
  q.set('numai_alese',$('numai_alese').value);
  q.set('intai_postul',$('intai_postul').value);
  q.set('recunoastere',$('recunoastere').value);q.set('limba_vorbirii',$('limba_vorbirii').value);
  if($('ritm').value)q.set('ritm',$('ritm').value);
  if($('sincron').value&&$('sincron').value!==ultim.sincron)q.set('sincron',$('sincron').value);
  cerere('/api/speech-set',q.toString()).then(function(d){mostra(d); if(d&&d.chei&&d.pornit&&(!d.recunoastere||d.recunoastere==='internet')&&!d.chei[ales])$('card-cheie').scrollIntoView()})});
la('cheie-trimite',function(){var v=$('cheie').value.trim(); if(!v){$('mesaj-cheie').textContent=TX.lipeste; return}
  var q=new URLSearchParams(); q.set('serviciu',ales||'gemini'); q.set('cheie',v); q.set('limba',$('limba').value);
  q.set('numai_alese',$('numai_alese').value);
  $('mesaj-cheie').textContent=TX.trimite;
  cerere('/api/speech-key',q.toString()).then(function(d){$('mesaj-cheie').textContent=d.result===false?(d.message||''):'';
    if(d.result!==false){$('cheie').value=''; if(d.pornire_globala||d.pornit)$('pornit').value='1'} mostra(d)}).catch(function(){$('mesaj-cheie').textContent=TX.nu_raspunde})});
la('proba',function(){cerere('/api/speech-test','proba=1').then(mostra)});
function pas(){cerere('/api/speech').then(mostra).catch(function(){$('stare').textContent=TX.nu_raspunde; $('stare').className='stare eroare'}).then(function(){setTimeout(pas,1000)})}pas();
</script>
</body>
</html>'''
