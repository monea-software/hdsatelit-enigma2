# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Perechea web a ecranului Setarile aplicatiei PC."""
import html
import json
from Components import HdsSetariAplicatie as A

CHEI = ("fullscreen", "porneste_fullscreen", "autostart", "scara", "limba")


def stare():
    info = A.stare()
    info["limbi"] = A.limbi()
    info["texte"] = {key: A.text(key) for key in A.RO_EN}
    return info


def argumente(request):
    rez = {}
    for key in CHEI:
        valori = request.args.get(key.encode(), request.args.get(key, []))
        if valori:
            value = valori[0]
            rez[key] = value.decode("utf-8") if isinstance(value, bytes) else value
    return rez


def rute(baza, resource):
    class StareResource(baza):
        def render_GET(self, request):
            if not A.pe_pc():
                return self._eroare(request, A.text("Setările aplicației sunt disponibile pe calculator."), 404)
            return self._raspunde(request, stare())

    class SeteazaResource(baza):
        schimbaCeva = True
        def render_POST(self, request):
            try:
                return self._raspunde(request, A.seteaza(argumente(request)))
            except Exception as e:
                return self._eroare(request, A.text("Nu am putut salva setările: %s") % e, 400)

    class PaginaResource(resource.Resource):
        isLeaf = True
        def render_GET(self, request):
            from . import plugin as P
            if not A.pe_pc():
                request.setResponseCode(404)
                return A.text("Setările aplicației sunt disponibile pe calculator.").encode("utf-8")
            P._anteteHtml(request)
            if P.PARAM_JETON in request.args and P._jetonValid(request):
                cfg = P._configPanou("", P._jetonConfigurat(), "")
            else:
                secret, browser = P._sesiuneDinCerere(request)
                if browser is None:
                    return P._PAGINA_ASOCIERE.encode("utf-8")
                cfg = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
            return pagina_text(P._STIL_COMUN, cfg).encode("utf-8")
    return {b"application-settings": StareResource(), b"application-settings-set": SeteazaResource()}, PaginaResource()


def pagina_text(stil="", config_pagina="{}"):
    info = stare()
    def t(s):
        return html.escape(A.text(s))
    rows = []
    for key, label in (("fullscreen", "Ecran întreg"), ("porneste_fullscreen", "Pornește pe ecran întreg"), ("autostart", "Pornire odată cu Windows")):
        if key == "autostart" and not info["windows"]:
            continue
        options = "".join('<option value="%s"%s>%s</option>' % (value, ' selected' if bool(info[key]) == (value == "1") else '', t(label_value)) for value, label_value in (("0", "Nu"), ("1", "Da")))
        rows.append('<label><span>%s%s</span><select data-key="%s">%s</select></label>' % (t(label), ' (F11)' if key == 'fullscreen' else '', key, options))
    options = "".join('<option value="%d"%s>%d%%</option>' % (v, ' selected' if v == info["scara"] else '', v) for v in A.SCARI)
    rows.append('<label><span>%s</span><select data-key="scara">%s</select></label>' % (t("Scara ferestrei"), options))
    options = "".join('<option value="%s"%s>%s</option>' % (html.escape(cod, quote=True), ' selected' if cod == info["limba"] else '', html.escape(nume)) for cod, nume in A.limbi())
    rows.append('<label><span>%s</span><select data-key="limba">%s</select></label>' % (t("Limba aplicației"), options))
    for label, value in (("Dosarul de date", info["date"]), ("Versiunea", info["versiune"])):
        rows.append('<div class="rand"><span>%s</span><strong>%s</strong></div>' % (t(label), html.escape(value)))
    updates = '/menu#i-hds_versiuni_windows' if info['windows'] else '/updates'
    links = '<a href="/antenna/tuner">%s</a><a href="%s">%s</a>' % (t("Tunere PC și din rețea"), updates, t("Caută actualizări"))
    data = json.dumps(info).replace("<", "\\u003c")
    return PAGINA.replace("__STIL__", stil).replace("__CONFIG__", config_pagina).replace("__TITLU__", t("Setările aplicației")).replace("__RANDURI__", "".join(rows)).replace("__LINKURI__", links).replace("__TASTE__", t("M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg")).replace("__DATE__", data)


PAGINA = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLU__</title>
<style>__STIL__
main{max-width:980px;margin:24px auto;padding:24px;background:var(--panou,#171e31);border-radius:16px;color:var(--text,#f2f4f8)}
h1{font-size:1.55rem;margin:0 0 18px}label,.rand{display:flex;align-items:center;justify-content:space-between;gap:24px;padding:12px 0;border-bottom:1px solid var(--bordura,#35415c)}
select{font:inherit;min-width:190px;padding:8px;color:inherit;background:var(--fundal,#10162a);border:1px solid var(--bordura,#35415c);border-radius:6px}.rand strong{font-weight:400;overflow-wrap:anywhere;text-align:right}.legaturi{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}.legaturi a{padding:10px 16px;border:1px solid var(--bordura,#35415c);border-radius:8px;color:inherit}p{line-height:1.6}#mesaj{min-height:1.5em;color:#e3ba65}@media(max-width:600px){main{margin:0;padding:16px}label,.rand{align-items:flex-start;gap:12px}select{min-width:140px;max-width:50%}}</style></head>
<body><main><h1>__TITLU__</h1><section>__RANDURI__</section><div class="legaturi">__LINKURI__</div><p>__TASTE__</p><p id="mesaj" role="status"></p></main>
<script>
const CFG=__CONFIG__, INIT=__DATE__;let busy=false;
function url(path){return CFG.jeton?path+(path.includes('?')?'&':'?')+'token='+encodeURIComponent(CFG.jeton):path;}
async function request(path,method,body){let headers={};if(CFG.csrf)headers['X-HDS-CSRF']=CFG.csrf;if(body)headers['Content-Type']='application/x-www-form-urlencoded';let res=await fetch(url(path),{method:method||'GET',credentials:'same-origin',cache:'no-store',headers:headers,body:body});if(res.status===401){location.href='/';return null;}return res.json();}
document.querySelectorAll('select[data-key]').forEach(el=>el.addEventListener('change',async()=>{busy=true;try{let key=el.dataset.key;let d=await request('/api/application-settings-set','POST',new URLSearchParams({[key]:el.value}));document.getElementById('mesaj').textContent=d.message||'';if(d.result&&key==='limba')location.reload();}catch(e){document.getElementById('mesaj').textContent=String(e);}finally{busy=false;}}));
setInterval(async()=>{if(busy||document.hidden)return;try{let d=await request('/api/application-settings');let el=document.querySelector('[data-key="fullscreen"]');if(d&&d.result&&document.activeElement!==el)el.value=d.fullscreen?'1':'0';}catch(e){}},800);
</script></body></html>"""
