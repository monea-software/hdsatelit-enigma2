# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# copie_setari_web.py: "Settings backup" in the web interface (HdsWebControl).
#
# Any screen on the receiver has a pair in the web interface. On the TV: Menu > Settings > Software & Firmware >
# Settings backup (Screens/HdsCopieSetari.py). Here: same media (update stick chosen first), same backups, same
# automatic backup, same restore and delete, from the same module (Components/HdsCopieSetari.py): backup and search
# on their thread, restore at interface restart (enigma2.sh), never while the interface is running. Responses
# have only names, dates, and numbers: no content from the backup (Wi-Fi passwords, module settings, token).
#
# Routes (common gate of HdsJsonResource: local network, then ?token= or the associated browser cookie;
# anything that changes something requires cookie, POST, same origin,
#   and panel CSRF header): GET /api/settings-backup[?search=1] media, backups, automatic backup, work in progress,
#   last result POST /api/settings-backup-execute?media=<id> makes the backup now
#   (on its thread) POST /api/settings-backup-set?backup=<id> requests restore and restarts
#   the interface POST /api/settings-backup-delete?backup=<id>
#   deletes the backup POST /api/settings-backup-automatic?automatic=off|daily&kept=<1-10>
#   POST /api/settings-backup-modules puts access modules from the backup now that are not installed
#                                                    (Yes to the prompt on the TV, Components/HdsReinstalare.pune_modulele)
#   GET /settings-backup page
#
# THREAD: render_GET / render_POST run on the enigma2 thread and respond immediately; backup and search run on their own
# thread, and the page polls again. The file imports nothing from enigma2 on load: PC tests provide their module (M).


import os


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _m(M=None):
	if M is not None:
		return M
	from Components import HdsCopieSetari
	return HdsCopieSetari


def argumente(request):
	"""Request arguments as text: {key: text}, without token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def copie_publica(M, c):
	return {
		"id": c["id"],
		"titlu": _t("Copia din %s") % c["data_text"],
		"data": c["data_text"],
		"versiune": c["versiune"] or "?",
		"acest": bool(c["acest"]),
		"receptor": _t("acest receptor") if c["acest"] else _t("alt receptor"),
		"automata": c["fel"] == "automata",
		"mediu_nume": c["mediu_nume"],
		"descriere": M.descriere_copie(c),
		"marime_kb": int((c.get("marime") or 0) + 1023) // 1024,
		"intrebare_pune": M.text_intrebare_punere(c),
		"intrebare_iptv": _t("Pui la loc și conturile și listele IPTV din copie?"),
		"intrebare_sterge": M.text_intrebare_stergere(c),
	}


def stare(a, M=None):
	"""GET /api/settings-backup: the first request (or cauta=1) starts the search; the others read the common state."""
	M = _m(M)
	st = M.stare()
	schimbate = getattr(M, "medii_schimbate", lambda: False)()
	if not st["cauta"] and not st["lucreaza"] and (a.get("cauta") == "1" or not st["cand"] or schimbate):
		try:
			M.porneste_cautarea()
		except Exception as eroare:
			return {"result": False, "message": _t("Căutarea nu a pornit: %s.") % eroare.__class__.__name__}
	st = M.stare()
	c = M.config_copie()
	implicit = M.mediu_implicit(st["medii"] or [])
	rez = M.citeste_rezultat()
	rez_stare = {
		"result": True,
		"cauta": bool(st["cauta"]),
		"lucreaza": bool(st["lucreaza"]),
		"medii": [{"id": m["id"], "nume": m["nume"], "actualizare": bool(m.get("actualizare"))} for m in st["medii"] or []],
		"implicit": implicit["id"] if implicit else "",
		"copii": [copie_publica(M, x) for x in st["copii"] or []],
		"automat": c.automat.value,
		"pastrate": int(c.pastrate.value),
		"pastrate_maxim": M.PASTRATE_MAXIM,
		"text_automat": M.text_automat(),
		"avertisment": M.text_avertisment(),
		"spatiu": M.avertizare_spatiu() if hasattr(M, "avertizare_spatiu") else "",
		"mesaj_mutare": st.get("mesaj_mutare", ""),
		"ultimul": st["ultimul"],
		"cerere": bool(M.cerere_in_asteptare()),
		# The result of the restore and, after it, of reinstalling packages from feeds (same text as the "Last restore"
		# row on the TV; the backup module on old images does not have text_ultima_punere).
		"punere": M.text_ultima_punere() if hasattr(M, "text_ultima_punere") else
			"\n".join(t for t in (M.mesaj_rezultat(rez) if rez else "", M.mesaj_reinstalare()) if t),
	}
	rez_stare.update(stare_module(M))
	return rez_stare


def _r(M):
	"""Components/HdsReinstalare via the backup module; None on old images."""
	try:
		return M._reinstalare()
	except Exception:
		return None


# Last explicit result, common to TV and web; without archives or access data.
_REZULTAT_MODULE = None


def stare_module(M):
	"""Reads only restore metadata and the status of existing work."""
	st = {"module": [], "intrebare_module": "", "module_lucreaza": False,
		"module_mesaj": "", "module_eroare": False}
	R = _r(M)
	if R is None or not hasattr(R, "module_de_pus"):
		return st
	try:
		pe_fir = getattr(R, "stare_module_pe_fir", None)
		snapshot = pe_fir() if pe_fir else None
		nume = snapshot["nume"] if snapshot is not None else R.module_de_pus()
		lucreaza = bool(R.module_in_lucru())
		st.update(module=[R._scurt(n) for n in nume], intrebare_module=R.intrebare_module(nume),
			module_lucreaza=lucreaza)
		if lucreaza:
			st["module_mesaj"] = _t("Modulul se pune acum. Durează până la câteva minute.")
		elif _REZULTAT_MODULE and _REZULTAT_MODULE[:2] == (R, tuple(nume)):
			st["module_mesaj"], st["module_eroare"] = _REZULTAT_MODULE[2:]
		elif snapshot is not None:
			st["module_mesaj"], st["module_eroare"] = snapshot["mesaj"], snapshot["eroare"]
		elif nume and hasattr(M, "mesaj_reinstalare"):
			st["module_mesaj"] = M.mesaj_reinstalare()
	except Exception:
		st.update(module_mesaj=_t("Starea modulelor din copie nu se poate citi acum. Copia a rămas păstrată."),
			module_eroare=True)
	return st


def _alegere_schimbata(R):
	"""Verifies only restore metadata and the link to the chosen script."""
	if not hasattr(R, "_citeste_json"):
		return False
	rez = R._citeste_json(os.path.join(R.dosar("/"), R.REZULTAT)) or {}
	for rel, tinta in (rez.get("legaturi") or {}).items():
		if not R.TIPAR_LEGATURA.match(rel) or not rel.startswith("etc/init.d/"):
			continue
		cale = os.path.join("/", rel)
		if not os.path.islink(cale):
			continue
		ales = os.path.basename(os.readlink(cale))
		if ales != os.path.basename(tinta) and not ales.endswith("." + R.SUFIX_GOL):
			if os.path.isfile(os.path.join("/etc/init.d", ales)):
				return True
	return False


def module(a, M=None):
	"""Starts the existing work; the result comes on the interface thread."""
	global _REZULTAT_MODULE
	M = _m(M)
	R = _r(M)
	if R is None or not hasattr(R, "porneste_modulele"):
		return {"result": False, "message": _t("Imaginea aceasta nu poate pune modulele din copie.")}
	try:
		if hasattr(R, "stare_module_pe_fir"):
			def gata_pe_fir(rez):
				global _REZULTAT_MODULE
				st = R.stare_module_pe_fir()
				_REZULTAT_MODULE = (R, tuple(st["nume"]), R.mesaj_module(rez),
					bool(rez.get("nereusite") or rez.get("lipsa") or rez.get("eroare")))
			if R.module_in_lucru() or R.porneste_modulele(la_sfarsit=gata_pe_fir):
				return {"result": True, "message": _t("Modulul se pune acum. Durează până la câteva minute.")}
			return {"result": False, "message": _t("Modulul nu s-a putut porni acum. Încearcă din nou.")}
		if R.module_in_lucru():
			return {"result": True, "message": _t("Modulul se pune acum. Durează până la câteva minute.")}
		if not R.module_de_pus():
			return {"result": False, "message": _t("Niciun modul din copie nu așteaptă să fie pus.")}

		if _alegere_schimbata(R):
			mesaj = _t("Ai ales deja alt modul. Instalarea din copie nu a pornit, ca să păstreze alegerea ta. Copia a rămas păstrată.")
			_REZULTAT_MODULE = (R, tuple(R.module_de_pus()), mesaj, True)
			return {"result": False, "message": mesaj}

		def gata(rez):
			global _REZULTAT_MODULE
			rez = rez or {}
			nume_ramase = ()
			try:
				nume_ramase = tuple(R.module_de_pus())
				_REZULTAT_MODULE = (R, nume_ramase, R.mesaj_module(rez),
					bool(rez.get("nereusite") or rez.get("lipsa")))
			except Exception:
				_REZULTAT_MODULE = (R, nume_ramase,
					_t("Starea modulelor din copie nu se poate citi acum. Copia a rămas păstrată."), True)

		_REZULTAT_MODULE = None
		pornit = R.porneste_modulele(la_sfarsit=gata)
		if pornit or R.module_in_lucru():
			return {"result": True, "message": _t("Modulul se pune acum. Durează până la câteva minute.")}
	except Exception:
		pass
	mesaj = _t("Modulul nu s-a putut porni acum. Încearcă din nou.")
	try:
		nume = R.stare_module_pe_fir()["nume"] if hasattr(R, "stare_module_pe_fir") else R.module_de_pus()
		_REZULTAT_MODULE = (R, tuple(nume), mesaj, True)
	except Exception:
		_REZULTAT_MODULE = None
	return {"result": False, "message": mesaj}


def fa(a, M=None):
	M = _m(M)
	if a.get("actiune") == "elibereaza":
		pornit, mesaj = M.porneste_mutarea()
	else:
		pornit, mesaj = M.porneste_copia(a.get("mediu", ""))
	return {"result": bool(pornit), "message": mesaj}


def pune(a, sesiune, M=None):
	"""POST /api/settings-backup-set: the written request, then restarting the interface (as from the menu); the backup is
	restored by enigma2.sh before the interface starts."""
	M = _m(M)
	if sesiune is None:
		return {"result": False, "message": _t("Interfața nu este gata pentru repornire.")}
	opts = {"cu_iptv": True} if a.get("iptv") == "1" else {}
	ok, mesaj = M.cere_punerea(a.get("copie", ""), M.stare()["copii"] or None, **opts)
	if not ok:
		return {"result": False, "message": mesaj}
	from Screens.Standby import TryQuitMainloop
	sesiune.open(TryQuitMainloop, 3)
	return {"result": True, "message": _t("Interfața repornește și pune la loc copia. Pagina se reîncarcă singură.")}


def sterge(a, M=None):
	M = _m(M)
	ok, mesaj = M.sterge_copia(a.get("copie", ""), M.stare()["copii"] or None)
	if ok:
		M.porneste_cautarea()
	return {"result": bool(ok), "message": mesaj}


def automat(a, M=None):
	M = _m(M)
	ok, mesaj = M.seteaza_automat(a.get("automat") or None, a.get("pastrate") or None)
	return {"result": bool(ok), "message": mesaj}


def anuleaza(a, M=None):
	M = _m(M)
	M.anuleaza_cererea()
	return {"result": True, "message": _t("Copia nu se mai pune la loc.")}


def rute(baza, resource, M=None, sesiune=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; `sesiune`
	is a function that returns the enigma2 session (plugin._session is set only at session startup)."""

	class StareResource(baza):
		"""GET /api/settings-backup: read-only (the search reads media, does not write anything)."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(argumente(request), M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	def resursa(functie):
		class Resursa(baza):
			schimbaCeva = True

			def render_POST(self, request):
				try:
					return self._raspunde(request, functie(argumente(request)))
				except Exception as eroare:
					return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

			def render_GET(self, request):
				if argumente(request).get("actiune") == "elibereaza":
					return self._eroare(request, "POST", 405)
				return self.render_POST(request)
		return Resursa()

	class PaginaResource(resource.Resource):
		"""GET /settings-backup: "Settings backup" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"settings-backup": StareResource(),
		b"settings-backup-execute": resursa(lambda a: fa(a, M)),
		b"settings-backup-set": resursa(lambda a: pune(a, sesiune() if sesiune else None, M)),
		b"settings-backup-delete": resursa(lambda a: sterge(a, M)),
		b"settings-backup-automatic": resursa(lambda a: automat(a, M)),
		b"settings-backup-cancel": resursa(lambda a: anuleaza(a, M)),
		b"settings-backup-modules": resursa(lambda a: module(a, M)),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gateway as /import: local network, then ?token= or the associated browser cookie."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina)


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Copia setărilor</title>
<style>__STIL_COMUN__
  main{max-width:820px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:1rem;margin:0 0 10px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  label.alegere{display:flex;gap:10px;align-items:center;min-height:44px;cursor:pointer;overflow-wrap:anywhere;}
  label.alegere input{min-width:20px;min-height:20px;}
  select{min-height:44px;padding:6px 10px;border-radius:8px;border:1px solid var(--bordura);background:#1b2130;color:#fff;font:inherit;max-width:100%;}
  .rand{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:8px 0;}
  .rand span{min-width:12em;}
  .copie{border-top:1px solid var(--bordura);padding:12px 0;}
  .copie:first-child{border-top:none;padding-top:0;}
  .titlu{font-weight:600;}
  .eticheta{display:inline-block;font-size:.8rem;padding:2px 8px;border-radius:10px;background:#2a3140;margin-left:6px;}
  .eticheta.acest{background:#1f5f1f;}
  .desc{color:var(--text-slab);font-size:.85rem;line-height:1.45;white-space:pre-line;overflow-wrap:anywhere;margin:4px 0 0;}
  .avertisment{color:#ffd28a;font-size:.9rem;line-height:1.45;margin:8px 0 0;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;white-space:pre-line;}
  .mesaj:empty{display:none;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  .butoane{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px;}
  .intrebare{background:#1b2130;border:1px solid var(--bordura);border-radius:8px;padding:10px;margin-top:10px;line-height:1.45;}
  button{min-height:44px;padding:8px 16px;border-radius:8px;border:1px solid var(--bordura);background:#2a3140;color:#fff;font:inherit;cursor:pointer;}
  button.verde{background:#1f771f;}
  button.galben{background:#7a5a10;}
  button.rosu{background:#7a2420;}
  button:disabled{opacity:.5;cursor:default;}
</style>
</head>
<body>
<main>
<h1>Copia setărilor</h1>
<section class="card ascuns" id="card-spatiu">
  <p class="avertisment" id="spatiu"></p>
  <button type="button" id="muta">Mută pe USB</button>
  <p class="mesaj" id="mesaj-mutare"></p>
</section>
<section class="card">
  <h2>Fă copia acum</h2>
  <div id="medii"><p class="mesaj">Se caută stickurile și discurile...</p></div>
  <p class="nota">Copia are canalele, buchetele, listele DAB+ și DVB-T2, listele, conturile și portalurile IPTV, favoritele și țara de la
  radio, pluginurile cu setările lor, setările, rețeaua și Wi-Fi, cheile SSH și
  modulele de acces condiționat. După o actualizare, imaginea nouă o pune singură la loc la prima pornire, dacă
  stickul e băgat.</p>
  <p class="avertisment" id="avertisment"></p>
  <div class="butoane"><button type="button" class="verde" id="fa" disabled>Fă copia acum</button>
  <button type="button" id="cauta">Caută din nou</button></div>
  <p class="mesaj" id="mesaj-copie"></p>
</section>
<section class="card">
  <h2>Copie automată</h2>
  <div class="rand"><span>Copie automată</span><select id="automat"><option value="oprita">Oprită</option><option value="zilnic">Zilnic</option></select></div>
  <div class="rand"><span>Copii automate păstrate</span><select id="pastrate"></select></div>
  <p class="nota" id="text-automat"></p>
  <p class="nota">Copia automată merge pe stickul de actualizare, dacă e băgat, altfel pe primul stick sau disc găsit.
  Copiile făcute de mână nu se șterg singure.</p>
  <p class="mesaj" id="mesaj-automat"></p>
</section>
<section class="card">
  <h2>Copiile găsite</h2>
  <div id="cerere" class="intrebare ascuns">O copie așteaptă să fie pusă la loc la repornirea interfeței.
    <div class="butoane"><button type="button" id="anuleaza">Renunță la punerea la loc</button></div></div>
  <div id="copii"><p class="mesaj">Se caută copiile...</p></div>
  <p class="mesaj" id="mesaj-copii"></p>
</section>
<section class="card ascuns" id="card-punere">
  <h2>Ultima punere la loc</h2>
  <p class="desc" id="punere" style="white-space:pre-line"></p>
  <div id="module" class="intrebare ascuns"><span id="intrebare-module"></span>
    <div class="butoane"><button type="button" class="verde" id="pune-module">Da, pune acum</button></div></div>
  <p class="mesaj" id="mesaj-module"></p>
</section>
<p class="nota">Pe televizor: Meniu, Setări, Software &amp; Firmware, Copia setărilor.</p>
</main>
<script>
var CFG = __CONFIG__;
var ales = null, asteapta = null, ultimaStare = null;
var ceas = null, semnMedii = null, semnCopii = null;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(id, text, eroare){ var m = $(id); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function el(tip, clasa, text){ var e = document.createElement(tip); if(clasa){ e.className = clasa; } if(text !== undefined){ e.textContent = text; } return e; }
function desenMedii(d){
  var c = $("medii"); c.textContent = "";
  var lista = d.medii || [];
  if(!lista.length){
    c.appendChild(el("p", "mesaj", d.cauta ? "Se caută stickurile și discurile..." : "Bagă un stick USB sau un disc în receptor. Lista se reface singură."));
    ales = null;
  } else {
    if(!lista.some(function(m){ return m.id === ales; })){ ales = d.implicit || lista[0].id; }
    lista.forEach(function(m){
      var l = el("label", "alegere"); var i = el("input"); i.type = "radio"; i.name = "mediu"; i.checked = m.id === ales;
      i.addEventListener("change", function(){ ales = m.id; });
      l.appendChild(i); l.appendChild(document.createTextNode(m.nume)); c.appendChild(l);
    });
  }
  $("fa").disabled = d.lucreaza || asteapta === "copie";
}
function intrebare(loc, text, da, cand, optIptv){
  var vechi = loc.querySelector(".intrebare"); if(vechi){ vechi.remove(); }
  var q = el("div", "intrebare", text);
  var iptv = el("input"); iptv.type = "checkbox";
  if(optIptv){
    var l = el("label", "alegere"); l.appendChild(iptv);
    l.appendChild(document.createTextNode(optIptv)); q.appendChild(l);
  }
  var b = el("div", "butoane");
  var nu = el("button", "", "Nu"); var dab = el("button", "rosu", da);
  nu.type = "button"; dab.type = "button";
  nu.addEventListener("click", function(){ q.remove(); });
  dab.addEventListener("click", function(){ q.remove(); cand(iptv.checked); });
  b.appendChild(nu); b.appendChild(dab); q.appendChild(b); loc.appendChild(q); nu.focus();
}
function desenCopii(d){
  var c = $("copii"); c.textContent = "";
  var lista = d.copii || [];
  if(!lista.length){ c.appendChild(el("p", "mesaj", d.cauta ? "Se caută copiile..." : "Nicio copie găsită pe stickurile și discurile băgate.")); return; }
  lista.forEach(function(x){
    var r = el("div", "copie");
    var t = el("div", "titlu", x.titlu);
    t.appendChild(el("span", "eticheta" + (x.acest ? " acest" : ""), x.receptor));
    t.appendChild(el("span", "eticheta", "imaginea " + x.versiune));
    if(x.automata){ t.appendChild(el("span", "eticheta", "automată")); }
    r.appendChild(t);
    r.appendChild(el("p", "desc", x.descriere));
    var b = el("div", "butoane");
    var pune = el("button", "galben", "Pune la loc"); pune.type = "button";
    var sterge = el("button", "", "Șterge"); sterge.type = "button";
    pune.addEventListener("click", function(){
      intrebare(r, x.intrebare_pune,
        "Da, pune la loc", function(iptv){
          mesaj("mesaj-copii", "Se cere punerea la loc...");
          cerere("/api/settings-backup-set?copie=" + encodeURIComponent(x.id) + (iptv ? "&iptv=1" : ""), "POST").then(function(d){
            mesaj("mesaj-copii", d.message, !d.result);
            if(d.result){ setTimeout(function(){ location.reload(); }, 20000); }
          }).catch(function(){ mesaj("mesaj-copii", "Receptorul nu răspunde.", true); });
        }, x.intrebare_iptv);
    });
    sterge.addEventListener("click", function(){
      intrebare(r, x.intrebare_sterge, "Da, șterge", function(){
        cerere("/api/settings-backup-delete?copie=" + encodeURIComponent(x.id), "POST").then(function(d){
          mesaj("mesaj-copii", d.message, !d.result); setTimeout(citeste, 600);
        }).catch(function(){ mesaj("mesaj-copii", "Receptorul nu răspunde.", true); });
      });
    });
    b.appendChild(pune); b.appendChild(sterge); r.appendChild(b); c.appendChild(r);
  });
}
function desenAutomat(d){
  var s = $("pastrate");
  if(!s.options.length){ for(var i = 1; i <= (d.pastrate_maxim || 10); i++){ var o = el("option", "", String(i)); o.value = String(i); s.appendChild(o); } }
  if(document.activeElement !== $("automat")){ $("automat").value = d.automat; }
  if(document.activeElement !== s){ s.value = String(d.pastrate); }
  s.disabled = d.automat !== "zilnic";
  $("text-automat").textContent = d.text_automat || "";
}
function citeste(cauta){
	if(ceas){ clearTimeout(ceas); ceas = null; }
	if(document.hidden){ ceas = setTimeout(function(){ citeste(); }, 3000); return; }
  return cerere("/api/settings-backup" + (cauta ? "?cauta=1" : "")).then(function(d){
    if(!d.result){
      mesaj("mesaj-copie", d.message || "Receptorul nu a putut citi starea.", true);
      ceas = setTimeout(function(){ citeste(); }, 3000); return;
    }
    ultimaStare = d;
    $("card-spatiu").classList.toggle("ascuns", !d.spatiu && !d.mesaj_mutare);
    $("spatiu").textContent = d.spatiu || "";
    $("muta").hidden = !d.spatiu;
    $("muta").disabled = !!d.lucreaza;
    mesaj("mesaj-mutare", d.mesaj_mutare);
    $("avertisment").textContent = d.avertisment || "";
    var mediiNoi = JSON.stringify([d.medii, d.cauta, d.lucreaza, asteapta]);
    if(semnMedii !== mediiNoi){ desenMedii(d); semnMedii = mediiNoi; }
    var copiiNoi = JSON.stringify([d.copii, d.cauta]);
    if(semnCopii !== copiiNoi){ desenCopii(d); semnCopii = copiiNoi; }
    desenAutomat(d);
    $("cerere").classList.toggle("ascuns", !d.cerere);
    var areModule = !!(d.module && d.module.length);
    $("card-punere").classList.toggle("ascuns", !d.punere && !areModule && !d.module_mesaj); $("punere").textContent = d.punere || "";
    $("module").classList.toggle("ascuns", !areModule); $("intrebare-module").textContent = d.intrebare_module || "";
    $("pune-module").disabled = !!d.module_lucreaza;
    mesaj("mesaj-module", d.module_mesaj || "", !!d.module_eroare);
    if(asteapta === "copie" && !d.lucreaza){
      asteapta = null;
      var u = d.ultimul || {mesaje: []};
      mesaj("mesaj-copie", (u.mesaje || []).join("\\n"), !u.ok);
      desenMedii(d);
    }
    ceas = setTimeout(function(){ citeste(); }, d.cauta || d.lucreaza || d.module_lucreaza || asteapta ? 1000 : 3000);
  }).catch(function(){
    mesaj("mesaj-copie", "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.", true);
    ceas = setTimeout(function(){ citeste(); }, 3000);
  });
}
$("muta").addEventListener("click", function(){
  $("muta").disabled = true;
  cerere("/api/settings-backup-execute?actiune=elibereaza", "POST").then(function(d){
    mesaj("mesaj-mutare", d.message, !d.result); citeste();
  }).catch(function(){ mesaj("mesaj-mutare", "Receptorul nu răspunde.", true); $("muta").disabled = false; });
});
$("fa").addEventListener("click", function(){
  $("fa").disabled = true; mesaj("mesaj-copie", "Se face copia. Nu scoate stickul până nu scrie „Copia e gata”.");
  cerere("/api/settings-backup-execute?mediu=" + encodeURIComponent(ales || ""), "POST").then(function(d){
    if(!d.result){ mesaj("mesaj-copie", d.message, true); $("fa").disabled = false; return; }
    asteapta = "copie"; setTimeout(citeste, 800);
  }).catch(function(){ mesaj("mesaj-copie", "Receptorul nu răspunde.", true); $("fa").disabled = false; });
});
$("cauta").addEventListener("click", function(){ mesaj("mesaj-copie", ""); citeste(true); });
$("pune-module").addEventListener("click", function(){
  $("pune-module").disabled = true; mesaj("mesaj-module", "");
  cerere("/api/settings-backup-modules", "POST").then(function(d){
    mesaj("mesaj-module", d.message, !d.result); citeste();
  }).catch(function(){ mesaj("mesaj-module", "Receptorul nu răspunde.", true); $("pune-module").disabled = false; });
});
function salveazaAutomat(){
  cerere("/api/settings-backup-automatic?automat=" + $("automat").value + "&pastrate=" + $("pastrate").value, "POST").then(function(d){
    mesaj("mesaj-automat", d.message, !d.result); citeste();
  }).catch(function(){ mesaj("mesaj-automat", "Receptorul nu răspunde.", true); });
}
$("automat").addEventListener("change", salveazaAutomat);
$("pastrate").addEventListener("change", salveazaAutomat);
$("anuleaza").addEventListener("click", function(){
  cerere("/api/settings-backup-cancel", "POST").then(function(d){ mesaj("mesaj-copii", d.message, !d.result); citeste(); });
});
citeste(false);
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
		N_("Copia setărilor"),
		N_("Mută pe USB"),
		N_("Fă copia acum"),
		N_("Se caută stickurile și discurile..."),
		N_("Copia are canalele, buchetele, listele DAB+ și DVB-T2, listele, conturile și portalurile IPTV, favoritele și țara de la "
			"radio, pluginurile cu setările lor, setările, rețeaua și Wi-Fi, cheile SSH "
			"și modulele de acces condiționat. După o actualizare, imaginea nouă o pune singură la loc la "
			"prima pornire, dacă stickul e băgat."),
		N_("Caută din nou"),
		N_("Copie automată"),
		N_("Oprită"),
		N_("Zilnic"),
		N_("Copii automate păstrate"),
		N_("Copia automată merge pe stickul de actualizare, dacă e băgat, altfel pe primul stick sau disc "
			"găsit. Copiile făcute de mână nu se șterg singure."),
		N_("Copiile găsite"),
		N_("O copie așteaptă să fie pusă la loc la repornirea interfeței."),
		N_("Renunță la punerea la loc"),
		N_("Se caută copiile..."),
		N_("Ultima punere la loc"),
		N_("Da, pune acum"),
		N_("Pe televizor: Meniu, Setări, Software &amp; Firmware, Copia setărilor."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Se caută stickurile și discurile..."),
		N_("Bagă un stick USB sau un disc în receptor. Lista se reface singură."),
		N_("Nu"),
		N_("Se caută copiile..."),
		N_("Nicio copie găsită pe stickurile și discurile băgate."),
		N_("imaginea"),
		N_("automată"),
		N_("Pune la loc"),
		N_("Șterge"),
		N_("Da, pune la loc"),
		N_("Se cere punerea la loc..."),
		N_("Receptorul nu răspunde."),
		N_("Da, șterge"),
		N_("Receptorul nu a putut citi starea."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se face copia. Nu scoate stickul până nu scrie „Copia e gata”."),
		N_("Modulul se pune acum. Durează până la câteva minute."),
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
