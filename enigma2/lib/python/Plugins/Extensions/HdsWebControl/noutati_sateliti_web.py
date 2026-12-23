# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
import json
from html import escape

def _n():
    from Components import HdsNoutatiSateliti
    return HdsNoutatiSateliti

def _t(text):
    try: return _(text)
    except NameError: return text

def argumente(request):
    return {k.decode("utf-8") if isinstance(k, bytes) else k:
        v[0].decode("utf-8") if isinstance(v[0], bytes) else v[0] for k,v in request.args.items() if v}

def rute(baza, resource):
    class Stare(baza):
        def render_GET(self, request):
            return self._raspunde(request, dict(result=True, **_n().stare()))
    class Seteaza(baza):
        schimbaCeva = True
        def render_POST(self, request):
            try:
                return self._raspunde(request, dict(result=True, **_n().seteaza(argumente(request).get("numai"))))
            except (ValueError, UnicodeError):
                return self._eroare(request, _t("Valoare necunoscută."), 400)
    class Pagina(resource.Resource):
        isLeaf = True
        def render_GET(self, request): return pagina(request)
    return {b"satellite-changes": Stare(), b"satellite-changes-set": Seteaza()}, Pagina()

def pagina(request):
    from . import plugin as P
    if not P._esteAdresaLocala(P._adresaClient(request)):
        request.setResponseCode(403)
        return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
    P._anteteHtml(request)
    if P.PARAM_JETON in request.args and P._jetonValid(request):
        cfg = P._configPanou("", P._jetonConfigurat(), "")
    else:
        secret, browser = P._sesiuneDinCerere(request)
        if browser is None: return P._PAGINA_ASOCIERE.encode("utf-8")
        cfg = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
    n = _n()
    values = [escape(_t(x)) for x in (n.TITLU,n.OPTIUNE,n.NOTA,"No","Yes","Save","Deschide SatBase")]
    html = """<!doctype html><html><head><meta charset="utf-8"><title>%s</title><style>body{max-width:850px;margin:3em auto;font:20px sans-serif;padding:1em}select,button{font:inherit;margin:1em}a{display:block;margin-top:2em}</style></head><body><h1>%s</h1><label>%s <select id="numai"><option value="nu">%s</option><option value="da">%s</option></select></label><p>%s</p><button id="save">%s</button><p id="stare" role="status"></p><a id="link" rel="noreferrer" target="_blank">%s</a><script>const CFG=__CFG__;
function url(p){return p+(CFG.jeton?'?token='+encodeURIComponent(CFG.jeton):'');}
function arata(d){document.getElementById('numai').value=d.numai?'da':'nu';document.getElementById('link').href=d.url;}
fetch(url('/api/satellite-changes')).then(r=>r.json()).then(arata).catch(()=>document.getElementById('stare').textContent='__ERR__');
document.getElementById('save').onclick=()=>{fetch(url('/api/satellite-changes-set'),{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded','X-HDS-CSRF':CFG.csrf||''},body:'numai='+document.getElementById('numai').value}).then(r=>{if(!r.ok)throw Error();return r.json();}).then(d=>{arata(d);document.getElementById('stare').textContent='__OK__';}).catch(()=>document.getElementById('stare').textContent='__ERR__');};</script></body></html>""" % (values[0],values[0],values[1],values[3],values[4],values[2],values[5],values[6])
    # Script text is encoded as a JSON literal, without markup from the response.
    html=html.replace("__CFG__",cfg).replace("'__ERR__'", json.dumps(_t("Nu am putut salva setările."),ensure_ascii=True)).replace("'__OK__'",json.dumps(_t("Setările au fost salvate."),ensure_ascii=True))
    return html.encode("utf-8")
