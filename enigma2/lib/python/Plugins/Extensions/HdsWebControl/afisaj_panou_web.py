# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Editorul si al doilea ecran, sub poarta autentificata /display."""
import json
import html
import time

from Components import HdsAfisajPagini as P

_lucrator = None
_context = None


def raspunde(request, config_pagina, stil):
	from Components import HdsAfisaj as A
	from . import plugin as W
	setari = P.setari(A._cfg())
	ce = request.args.get(b"panou", [b""])[0]
	if ce == b"cadru":
		global _lucrator, _context
		request.setHeader(b"cache-control", b"private, no-store")
		from Components.HdsAfisajStapan import permiteImagine
		if setari["panou_ecran_browser"] != "da" or not permiteImagine():
			request.setResponseCode(403)
			return _(P.ETICHETE["oprit"]).encode("utf-8")
		from Components import HdsAfisajDate as D
		from twisted.internet import reactor
		if _lucrator is None:
			_lucrator = P.Lucrator()
			_context = D.Context(getattr(W, "_sesiune", None))
		_context.laInfo()
		motor = getattr(A, "_afisaj", None)
		mod = "asteptare" if A._inAsteptareAcum() else "redare" if _context.fisier() else "pornit"
		_lucrator.cere(_context, mod, setari, reactor, time.time(),
			sigla=getattr(motor, "_picon", ""), prepara_png=True)
		if not _lucrator.png:
			request.setResponseCode(503)
			return _(P.ETICHETE["asteapta"]).encode("utf-8")
		request.setHeader(b"content-type", b"image/png")
		return _lucrator.png
	try:
		plan = P.valideaza(setari["panou_plan"])
	except ValueError:
		plan = P.implicit()
	from Components import HdsAfisajTableta as AT
	c = A._cfg()
	# AFC1512A: tema si pictograma ecranelor color, aceleasi ca in meniul „Afișaj pe telefon sau tabletă”
	culori = dict(teme=[(k, _(v)) for k, v in A.alegeriColorTema()], picoane=[(k, _(v)) for k, v in A.alegeriColorPicon()],
		tema=A.temaColor(), picon=getattr(getattr(c, "color_picon", None), "value", "langa_nume"),
		eticheta_tema=_("Tema afișajului"), eticheta_picon=_("Pictograma canalului"))
	d = dict(tableta=dict({k:_(v) for k,v in AT.TEXTE.items()}, **culori), setari=setari, plan=plan, moduri=[(k, _(v)) for k, v in P.MODURI],
		elemente=[(k, _(v)) for k, v in P.ELEMENTE],
		optiuni=[("panou_" + k, _(v)) for k, v in P.OPTIUNI],
		stiluri={k:_(v) for k,v in P.STILURI.items()}, stil_implicit=P.STIL_IMPLICIT,
		posta={k:_(v) for k,v in (("server","Server"),("username","Utilizator"),("password","Parolă"),("port","Port"))},
		campuri=[("panou_" + k, _(v)) for k, v in P.CAMPURI],
		alegeri_campuri={"panou_"+k:[list(v) for v in valori] for k,valori in P.ALEGERI_CAMPURI.items()},
		texte={k: _(v) for k, v in P.ETICHETE.items()}, da=_("Yes"), nu=_("No"))
	def js(v):
		return json.dumps(v, ensure_ascii=False).replace("<", "\\u003c").replace("&", "\\u0026")
	return (PAGINA.replace("__STIL__", stil).replace("__DATI__", js(d))
		.replace("__CFG__", config_pagina).replace("__ECRAN__", "true" if ce == b"ecran" else "false")
		.replace("__TITLU__", html.escape(_(P.TITLU), quote=True))).encode("utf-8")


PAGINA = r'''<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLU__</title>
<style>__STIL__
main{max-width:1000px;margin:auto;padding:16px;box-sizing:border-box}label{display:inline-flex;flex-direction:column;margin:8px;gap:4px;max-width:calc(100% - 16px)}
input,select,button{padding:9px;max-width:100%;box-sizing:border-box}input[type=number]{width:90px}input[type=text]{width:400px}
fieldset{min-inline-size:0;min-width:0;max-width:100%;box-sizing:border-box}legend{overflow-wrap:anywhere}
#plan{position:relative;width:100%;aspect-ratio:5/3;background:#0c1828;touch-action:none;overflow:hidden}
.element{position:absolute;border:1px solid #42dde5;box-sizing:border-box;overflow:hidden;color:#dce9f4;
font-size:clamp(8px,2vw,20px);touch-action:none;cursor:move}.ales{background:#264361}
#imagine{width:100%;height:100%;object-fit:contain}body.ecran{margin:0;background:#000}
body.ecran main{padding:0;max-width:100vw}body.ecran #editare{display:none}
body.ecran #monitor{width:100vw;height:100vh;position:relative}body.ecran #plin{position:absolute;bottom:8px;right:8px}
#mesaj{min-height:1.6em}a{margin-right:12px}</style></head><body><main>
<nav><a href="/display">HD Satelit</a><a id="legEditor" href="/display?panou=editor"></a>
<a id="legEcran" href="/display?panou=ecran"></a></nav><h1>__TITLU__</h1><p id="mesaj" role="status"></p>
<section id="editare"><fieldset><legend id="tabletaTitlu"></legend><p id="tabletaNota"></p><div id="tabletaCulori"></div><button id="tabletaCod">QR</button><button id="tabletaRefa"></button><p><a id="tabletaAdresa" rel="noreferrer"></a></p><img id="tabletaQr" alt="QR" hidden style="width:min(360px,100%);height:auto"></fieldset><p id="nota"></p><div id="setari"></div><div id="selectoare"></div>
<button id="adauga"></button><button id="scoate"></button><div id="plan" aria-label="__TITLU__"></div>
<div id="geometrie"></div><button id="salveaza"></button></section>
<section id="monitor"><img id="imagine" alt=""><button id="plin"></button></section>
</main><script>
"use strict";
const D=__DATI__, CFG=__CFG__, ECRAN=__ECRAN__, T=D.texte, $=id=>document.getElementById(id);
function adresa(c){return c+(CFG.jeton?(c.includes('?')?'&':'?')+'token='+encodeURIComponent(CFG.jeton):'');}
document.querySelectorAll('a[href^="/display"]').forEach(a=>a.href=adresa(a.getAttribute('href')));
['legEditor','legEcran','nota','adauga','scoate','salveaza','plin'].forEach((id,i)=>{
$(id).textContent=[T.setari,T.ecran,T.nota,T.adauga,T.scoate,T.salveaza,T.plin][i];});
$('imagine').alt=T.ecran;
if(ECRAN)document.body.classList.add('ecran');else $('monitor').hidden=true;
const controale={}; let mod='pornit',nr=0,ales='ora';
function control(loc,k,t,tip,valori){const l=document.createElement('label');l.textContent=t;
const c=document.createElement(valori?'select':'input');c.id='c_'+k;
if(valori)valori.forEach(([v,s])=>{const o=document.createElement('option');o.value=v;o.textContent=s;c.append(o);});
else c.type=tip;l.htmlFor=c.id;l.append(c);$(loc).append(l);return c;}
D.optiuni.forEach(([k,t])=>{controale[k]=control('setari',k,t,'', [['nu',D.nu],['da',D.da]]);controale[k].value=D.setari[k];});
D.campuri.forEach(([k,t])=>{if(k==='panou_cont_posta')return;controale[k]=control('setari',k,t,'text',D.alegeri_campuri[k]);controale[k].value=D.setari[k];});
const cont=document.createElement('fieldset');cont.id='contPosta';const titluCont=document.createElement('legend');titluCont.textContent=new Map(D.campuri).get('panou_cont_posta');cont.append(titluCont);$('setari').append(cont);
const posta={};Object.keys(D.posta).forEach(k=>{posta[k]=control('contPosta','posta_'+k,D.posta[k],k==='password'?'password':k==='port'?'number':'text');if(k==='port')posta[k].value='993';posta[k].autocomplete='off';});
const salvaPosta=document.createElement('button');salvaPosta.type='button';salvaPosta.textContent=T.salveaza+' · '+new Map(D.elemente).get('posta');cont.append(salvaPosta);
salvaPosta.onclick=async()=>{const q=new URLSearchParams();Object.keys(posta).forEach(k=>q.set(k,posta[k].value));const headers={'Content-Type':'application/x-www-form-urlencoded'};if(CFG.csrf)headers['X-HDS-CSRF']=CFG.csrf;
salvaPosta.disabled=true;try{const r=await fetch(adresa('/api/display-mail'),{method:'POST',headers,body:q});const j=await r.json();$('mesaj').textContent=j.message||T.eroare;}catch(_){$('mesaj').textContent=T.eroare;}finally{posta.password.value='';salvaPosta.disabled=false;}};
const cm=control('selectoare','mod',T.mod,'',D.moduri),cp=control('selectoare','pagina',T.pagina,'',[]);
const ce=control('selectoare','element',T.element,'',D.elemente);ce.value=ales;
const nums={};['da','x','y','w','h','secunde'].forEach(k=>{
nums[k]=control('geometrie',k,T[k], 'number',k==='da'?[['nu',D.nu],['da',D.da]]:null);
if(k!=='da'){nums[k].min=['w','h','secunde'].includes(k)?(k==='secunde'?3:1):0;nums[k].max=k==='secunde'?300:100;}});
const stiluri={};Object.keys(D.stiluri).forEach(k=>{
const valori=k==='rotire'?[[0,'0'],[90,'90'],[180,'180'],[270,'270']]:k==='aliniere'?[['left','←'],['center','↔'],['right','→']]:null;
stiluri[k]=control('geometrie','stil_'+k,D.stiluri[k],k==='font'?'number':k==='culoare'||k==='fundal'?'color':'text',valori);
if(k==='font'){stiluri[k].min=0;stiluri[k].max=256;}
stiluri[k].onchange=()=>{element().stil=Object.fromEntries(Object.keys(stiluri).map(n=>[n,n==='rotire'||n==='font'?Number(stiluri[n].value):stiluri[n].value]));desen();};});
function pagina(){return D.plan[mod][nr];}
function element(){let e=pagina().elemente.find(v=>v.id===ales);if(!e){e={id:ales,da:false,x:0,y:0,w:100,h:20};pagina().elemente.push(e);}return e;}
function incarca(){cp.replaceChildren();D.plan[mod].forEach((_,i)=>{const o=document.createElement('option');o.value=i;o.textContent=i+1;cp.append(o);});cp.value=nr;
const e=element();['x','y','w','h'].forEach(k=>nums[k].value=e[k]);nums.da.value=e.da?'da':'nu';nums.secunde.value=pagina().secunde;
const st=Object.assign({},D.stil_implicit,e.stil||{});Object.keys(stiluri).forEach(k=>stiluri[k].value=st[k]);desen();}
function desen(){const pan=$('plan');pan.replaceChildren();pagina().elemente.filter(e=>e.da).forEach(e=>{
const v=document.createElement('div');v.className='element'+(e.id===ales?' ales':'');v.textContent=new Map(D.elemente).get(e.id);
Object.assign(v.style,{left:e.x+'%',top:e.y+'%',width:e.w+'%',height:e.h+'%'});pan.append(v);
const st=e.stil||{};if(st.culoare)v.style.color=st.culoare;if(st.fundal)v.style.background=st.fundal;if(st.aliniere)v.style.textAlign=st.aliniere;
v.onpointerdown=ev=>{ev.preventDefault();ales=e.id;ce.value=ales;const r=pan.getBoundingClientRect(),sx=ev.clientX,sy=ev.clientY,ox=e.x,oy=e.y;
v.setPointerCapture(ev.pointerId);v.onpointermove=m=>{e.x=Math.max(0,Math.min(100-e.w,ox+(m.clientX-sx)*100/r.width));e.y=Math.max(0,Math.min(100-e.h,oy+(m.clientY-sy)*100/r.height));
v.style.left=e.x+'%';v.style.top=e.y+'%';nums.x.value=Math.round(e.x);nums.y.value=Math.round(e.y);};v.onpointerup=()=>{v.onpointermove=null;incarca();};};});}
cm.onchange=()=>{mod=cm.value;nr=0;incarca();};cp.onchange=()=>{nr=Number(cp.value);incarca();};ce.onchange=()=>{ales=ce.value;incarca();};
Object.keys(nums).forEach(k=>nums[k].onchange=()=>{const e=element();if(k==='da')e.da=nums.da.value==='da';
else if(k==='secunde')pagina().secunde=Math.max(3,Math.min(300,Math.round(Number(nums[k].value)||3)));
else{e[k]=Math.max(k==='w'||k==='h'?1:0,Math.min(100,Number(nums[k].value)||0));e.x=Math.min(99,e.x);e.y=Math.min(99,e.y);e.w=Math.min(e.w,100-e.x);e.h=Math.min(e.h,100-e.y);}incarca();});
$('adauga').onclick=()=>{if(D.plan[mod].length<9){D.plan[mod].push({secunde:10,elemente:[]});nr=D.plan[mod].length-1;incarca();}};
$('scoate').onclick=()=>{if(D.plan[mod].length>1){D.plan[mod].splice(nr,1);nr=0;incarca();}};
$('salveaza').onclick=async()=>{const q=new URLSearchParams();Object.keys(controale).forEach(k=>q.set(k,controale[k].value));q.set('panou_plan',JSON.stringify(D.plan));
const headers={'Content-Type':'application/x-www-form-urlencoded'};if(CFG.csrf)headers['X-HDS-CSRF']=CFG.csrf;
try{const r=await fetch(adresa('/api/display-set'),{method:'POST',headers,body:q});const j=await r.json();$('mesaj').textContent=j.message||T.eroare;}catch(_){$('mesaj').textContent=T.eroare;}};
$('tabletaTitlu').textContent=D.tableta.titlu;$('tabletaNota').textContent=D.tableta.scaneaza;$('tabletaRefa').textContent=D.tableta.refa;
async function codTableta(refa){
const headers={'Content-Type':'application/x-www-form-urlencoded'};if(CFG.csrf)headers['X-HDS-CSRF']=CFG.csrf;
try{const r=await fetch('/display?panou=legatura'+(refa?'&refa=1':''),{method:'POST',headers});if(!r.ok)throw Error();const j=await r.json();
$('tabletaQr').src='data:image/png;base64,'+j.qr;$('tabletaQr').hidden=false;$('tabletaAdresa').href=j.adresa;$('tabletaAdresa').textContent=D.tableta.titlu;
}catch(_){$('mesaj').textContent=T.eroare;}}
const culori={color_tema:control('tabletaCulori','tableta_tema',D.tableta.eticheta_tema,'',D.tableta.teme),
color_picon:control('tabletaCulori','tableta_picon',D.tableta.eticheta_picon,'',D.tableta.picoane)};
culori.color_tema.value=D.tableta.tema;culori.color_picon.value=D.tableta.picon;
Object.keys(culori).forEach(k=>culori[k].onchange=async()=>{const q=new URLSearchParams();q.set(k,culori[k].value);
const headers={'Content-Type':'application/x-www-form-urlencoded'};if(CFG.csrf)headers['X-HDS-CSRF']=CFG.csrf;
try{const r=await fetch(adresa('/api/display-set'),{method:'POST',headers,body:q});const j=await r.json();$('mesaj').textContent=j.message||T.eroare;
if(!j.result){culori.color_tema.value=j.color_tema||D.tableta.tema;culori.color_picon.value=j.color_picon||D.tableta.picon;}}catch(_){$('mesaj').textContent=T.eroare;}});
$('tabletaCod').onclick=()=>codTableta(false);$('tabletaRefa').onclick=()=>codTableta(true);
if(ECRAN)location.replace('/display?panou=ecran');else incarca();
</script></body></html>'''
