# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
import html
import json
from Components import HdsDublaj as D


def modifica(a, test):
	d = D.valori()
	d.update({k: a[k] for k in D.CAMPURI if k in a})
	try:
		D.normalizeaza(d)
	except (TypeError, ValueError):
		return {"result": False, "message": _("Verifică opțiunile de voce.")}
	secret = a.get("cheie", "").strip()
	if test == "install":
		if d["motor"] != "piper":
			return {"result": False}
		D.opreste("mostra")
		D.P.cere(d["voce"])
	elif test:
		D.mostra(d, secret)
	else:
		D.salveaza(d, secret)
		from Components.HdsImagineIntarziata import puneSincron, sincronizat
		if a.get("sincron") in ("da", "nu") and (a["sincron"] == "da") != sincronizat():
			puneSincron(a["sincron"])
	return {"result": True, "message": D.stare() if test else _("Am salvat setările.")}


def rute(baza, resource):
	from .traducere_configurare_web import argumente

	class Stare(baza):
		def render_GET(self, request):
			d = dict(D.valori(), message=D.stare())
			if d["motor"] == "elevenlabs" or request.args.get(b"motor", [b""])[0] == b"elevenlabs":
				D.cont()
				d["cont"] = {"text": D.nota("elevenlabs"), "voci": D.voci("elevenlabs"), "gata": not D._cont["lucreaza"]}
			return self._raspunde(request, d)

	class Set(baza):
		schimbaCeva = True
		test = False

		def render_POST(self, request):
			return self._raspunde(request, modifica(argumente(request), self.test))

	class Test(Set):
		test = True

	class Install(Set):
		test = "install"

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
	return {b"dublaj": Stare(), b"dublaj-set": Set(), b"dublaj-test": Test(), b"dublaj-install": Install()}, Pagina()


def pagina(stil, cfg):
	from Components.HdsImagineIntarziata import sincronizat, textExplicatie
	from Components.HdsTraducereSubtitrari import initConfig
	model = dict(sincron="da" if sincronizat() else "nu", alegeri_sincron=[[x, str(y)] for x, y in initConfig().sincron.choices.choices], valori=D.valori(), campuri=[(k, v) for k, v in D.etichete().items() if k != "server" or D.P.pc()], motoare=list(D.nume().items()),
		voci={m: D.voci(m) for m in D.MOTOARE}, note={m: D.nota(m) for m in D.MOTOARE},
		chei={m: D.etichetaCheie(m) for m in D.MOTOARE}, fara_cheie=list(D.FARA_CHEIE), tonuri=D.tonuri(), ton={m: D.tonImplicit(m, D.voceImplicita(m)) for m in D.MOTOARE},
		implicita={m: D.voceImplicita(m) for m in D.MOTOARE}, da=_("Da"), nu=_("Nu"), eroare=_("Receptorul nu răspunde."))
	def js(o):
		return json.dumps(o).replace("<", "\\u003c")
	return """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><style>%s
main{max-width:44rem;margin:2rem auto;padding:1rem} label{display:flex;flex-wrap:wrap;justify-content:space-between;
gap:.5rem;margin:.75rem 0}select,input{width:18rem;max-width:100%%;font:inherit;padding:.45rem}
button{margin:.5rem;padding:.7rem;font:inherit} [hidden]{display:none}</style>
<main><h1>%s</h1><form><div id="rows"></div>
<label>%s<select name="sincron" id="sincron"></select></label><p>%s</p>
<label id="key"><span id="key-text"></span><input name="cheie" type="password" autocomplete="new-password"></label>
<p id="note"></p><button type="button" id="sample">%s</button><button>%s</button><button type="button" id="install">%s</button></form>
<p role="status" id="result"></p></main>
<script>const cfg=%s, d=%s;
""" % (html.escape(_("Dublaj vocal")), stil, html.escape(_("Dublaj vocal")),
		html.escape(_("Imaginea și traducerea")), html.escape(textExplicatie().replace("\n\n", " ")),
		html.escape(_("Ascultă mostra")),
		html.escape(_("Salvează")), html.escape(_("Instalează vocea")), cfg, js(model)) + """
const f=document.forms[0], e=f.elements, el=id=>document.getElementById(id);
function choices(c,list){c.replaceChildren();for(const [v,t] of list)c.add(new Option(t,v))}
for(const [k,name] of d.campuri){
 const label=document.createElement('label'), c=document.createElement(['regiune','identificator'].includes(k)?'input':'select');
 label.textContent=name;c.name=k;label.append(c);el('rows').append(label);
 if(k==='motor')choices(c,d.motoare);
 else if(k==='ton')choices(c,d.tonuri);
 else if(typeof d.valori[k]==='boolean')choices(c,[['true',d.da],['false',d.nu]]);
 else if(k==='volum'||k==='viteza'){for(let i=k==='volum'?0:50;i<=(k==='volum'?100:200);i+=5)c.add(new Option(i,i))}
 else if(k==='volum_voce'){for(let i=20;i<=200;i+=10)c.add(new Option(i,i))}
 c.value=String(d.valori[k]);
}
choices(el('sincron'),d.alegeri_sincron);el('sincron').value=d.sincron;
function change(){
 const m=e.motor.value;choices(e.voce,d.voci[m]);e.cheie.value='';
 e.voce.value=m===d.valori.motor?d.valori.voce:d.implicita[m];
 e.voce.parentElement.hidden=e.ton.parentElement.hidden=m==='auto';e.regiune.parentElement.hidden=m!=='azure';e.identificator.parentElement.hidden=m!=='elevenlabs';
 el('install').hidden=m!=='piper';el('key').hidden=d.fara_cheie.includes(m);el('note').textContent=d.note[m];
 el('key-text').textContent=d.chei[m];if(m==='elevenlabs')account(6)
}
async function account(left){
 try{
 const r=await fetch('/api/dublaj?motor=elevenlabs'+(cfg.jeton?'&token='+encodeURIComponent(cfg.jeton):''),{cache:'no-store'});
 const c=(await r.json()).cont;if(!c||e.motor.value!=='elevenlabs')return;
 el('note').textContent=c.text;const v=e.voce.value;
 if(JSON.stringify(c.voci)!==JSON.stringify(d.voci.elevenlabs)){d.voci.elevenlabs=c.voci;choices(e.voce,c.voci);if(c.voci.some(x=>x[0]===v))e.voce.value=v}
 if(!c.gata&&left>0)setTimeout(()=>account(left-1),1000)
 }catch(err){}
}
change();e.motor.onchange=()=>{change();e.ton.value=d.ton[e.motor.value]};
el('install').onclick=()=>send('-install');
let poll, left=0;
async function send(path){
 clearTimeout(poll);if(path)left=path==='-install'?150:20;
 try{
 const opt={cache:'no-store',headers:{}};
 if(path){opt.method='POST';opt.body=new URLSearchParams(new FormData(f))}
 if(cfg.csrf)opt.headers['X-HDS-CSRF']=cfg.csrf;
 const r=await fetch('/api/dublaj'+path+(cfg.jeton?'?token='+encodeURIComponent(cfg.jeton):''),opt);
 const res=await r.json();el('result').textContent=res.message||'';
 if(path==='-set'&&res.result)e.cheie.value='';
 if(path!=='-set'&&res.message&&res.result!==false&&left-->0)poll=setTimeout(()=>send(''),800)
 }catch(err){el('result').textContent=d.eroare}
}
f.onsubmit=ev=>{ev.preventDefault();send('-set')};el('sample').onclick=()=>send('-test');
</script>"""
