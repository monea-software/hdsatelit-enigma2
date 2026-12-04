# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Native account services: the same controller as the TV; no account export."""


def N_(text):
    return text


def _t(text):
    try:
        return _(text)
    except NameError:
        return text


def _service(request):
    from Components.HdsServicii import SERVICES
    value = request.args.get(b"service", [b""])[0].decode("utf-8", "replace")[:32] or SERVICES[0][0]
    return value if any(row[0] == value for row in SERVICES) else None


def rute(baza, resource, sesiune):
    class Api(baza):
        schimbaCeva = True

        def render_GET(self, request):
            return self._eroare(request,_t(N_("Se trimite cu POST.")),405)

        def render_POST(self, request):
            from twisted.internet.threads import deferToThread
            from twisted.web.server import NOT_DONE_YET
            from Components.HdsServicii import controller
            from Components.HdsServiciiRedare import Error
            from .meniu_comun_web import numaiBrowser
            refusal = numaiBrowser(request)
            if refusal:
                return self._eroare(request,refusal,403)
            def arg(name, limit):
                return request.args.get(name,[b""])[0].decode("utf-8","replace")[:limit]
            action,id_,query = arg(b"action",32),arg(b"id",64),arg(b"query",200)
            service = _service(request)
            if service is None:
                return self._eroare(request,_t(N_("Serviciul ales nu este disponibil.")),400)
            if action not in ("start","poll","disconnect","profiles","home","my-stuff","search","open","back","email","code"):
                return self._eroare(request,_t(N_("Comanda aleasă nu este validă.")),400)
            # PIN, e-mail and code stay in the POST body, never in the browser's URL or history.
            from urllib.parse import parse_qs, urlsplit
            in_url = parse_qs(urlsplit(request.uri.decode("ascii","replace")).query)
            if "pin" in in_url:
                return self._eroare(request,_t(N_("PIN-ul se trimite în formular.")),400)
            if "value" in in_url:
                return self._eroare(request,_t(N_("Datele de conectare se trimit în formular.")),400)
            pin, value = arg(b"pin",16), arg(b"value",128)
            closed=[False]
            request.notifyFinish().addErrback(lambda failure:closed.__setitem__(0,True))
            def work():
                try:
                    return controller(service).action(action,id_=id_,query=query,pin=pin or None,value=value)
                except Error as error:
                    return {"result":False,"message":_t(str(error))}
                except Exception:
                    return {"result":False,"message":_t(N_("Serviciul nu răspunde acum. Încearcă din nou."))}
            def done(result):
                bridge=result.pop("play",None)
                if closed[0] or getattr(request,"finished",False):
                    if bridge:
                        bridge.close()
                    return
                if bridge:
                    try:
                        from Screens.HdsServicii import play
                        from .meniu_comun_web import ocupat
                        session=sesiune()
                        if session is None or ocupat(session):
                            bridge.close()
                            result={"result":False,"message":_t(N_("Receptorul este ocupat. Încearcă din nou după închiderea ferestrei de pe ecran."))}
                        else:
                            play(session,bridge,result.get("title") or "Max")
                    except Exception:
                        bridge.close()
                        result={"result":False,"message":_t(N_("Redarea nu a pornit. Încearcă din nou."))}
                request.write(self._raspunde(request,result))
                request.finish()
            deferToThread(work).addCallbacks(done,lambda failure:done({"result":False,"message":_t(N_("Serviciul nu răspunde acum. Încearcă din nou."))}))
            return NOT_DONE_YET

    class State(baza):
        def render_GET(self, request):
            from Components.HdsServicii import controller
            service = _service(request)
            if service is None:
                return self._eroare(request,_t(N_("Serviciul ales nu este disponibil.")),400)
            try:
                return self._raspunde(request,controller(service).state())
            except Exception:
                return self._eroare(request,_t(N_("Serviciul nu răspunde acum. Încearcă din nou.")),503)

        def render_POST(self, request):
            return self._eroare(request,_t(N_("Comanda aleasă nu este validă.")),405)

    class Page(resource.Resource):
        isLeaf=True

        def render_GET(self, request):
            from .meniu_comun_web import pagina
            return pagina(request,pagina_text)

    return {b"native-services":State(),b"native-services-action":Api()},Page()


def pagina_text(stil,config):
    import html
    import json
    labels={key:_t(value) for key,value in {
        "title":N_("Servicii cu cont"), "connect":N_("Conectează contul"), "disconnect":N_("Deconectează contul"),
        "back":N_("Înapoi"),
        "empty":N_("Serviciul nu a trimis titluri pentru această listă."),
        "home":N_("Catalog"), "profiles":N_("Profiluri"), "mine":N_("Lista mea"), "search":N_("Caută"),
        "confirm":N_("Deconectezi contul?"), "error":N_("Serviciul nu răspunde acum. Încearcă din nou."),
        "linked":N_("Cont conectat."), "pin":N_("PIN-ul profilului"), "continue":N_("Continuă"), "cancel":N_("Renunță"),
        "link":N_("Deschide această adresă pe telefon sau calculator:"),
        "email":N_("Adresa de e-mail a contului"), "send":N_("Trimite codul"), "code":N_("Codul primit prin e-mail"),
        "otp":N_("Am cerut codul. Scrie codul primit prin e-mail.")}.items()}
    result=PAGE.replace("__STYLE__",stil).replace("__CONFIG__",config).replace("__LABELS__",json.dumps(labels,ensure_ascii=False).replace("<","\\u003c"))
    for key,value in labels.items():
        result=result.replace("__"+key.upper()+"__",html.escape(value))
    return result


PAGE='''<!doctype html><html lang="ro"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>__STYLE__
main{max-width:980px;margin:auto;padding:20px}nav,form{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}
button,input{font:inherit;padding:12px;border-radius:8px}#status{white-space:pre-wrap;padding:16px;background:var(--panou)}
#entries{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}article{padding:16px;background:var(--panou)}
article button{text-align:left;width:100%}button:focus-visible,input:focus-visible{outline:3px solid var(--accent)}
nav#services button[aria-pressed="true"]{outline:3px solid var(--accent)}
</style><main><h1 id="heading">__TITLE__</h1><nav id="services" aria-label="__TITLE__"></nav><p id="status" role="status" aria-live="polite"></p>
<form id="signin" hidden><label>__EMAIL__ <input id="email" type="email" autocomplete="email" maxlength="128" required></label><button>__SEND__</button></form>
<form id="otp" hidden><label>__CODE__ <input id="otp-code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code" required></label><button>__CONTINUE__</button></form>
<nav><button data-action="back" id="back">__BACK__</button><button data-action="start">__CONNECT__</button><button data-action="disconnect">__DISCONNECT__</button>
<button data-action="home">__HOME__</button><button data-action="profiles">__PROFILES__</button>
<button data-action="my-stuff">__MINE__</button></nav><form id="search"><input aria-label="__SEARCH__" id="query" type="search" maxlength="200"><button>__SEARCH__</button></form>
<section id="entries"></section><dialog id="pin-dialog"><form method="dialog"><label>__PIN__
<input id="pin" type="password" inputmode="numeric" maxlength="16" autocomplete="off"></label>
<button value="ok">__CONTINUE__</button><button value="cancel" formnovalidate>__CANCEL__</button></form></dialog></main><script>
const CFG=__CONFIG__,L=__LABELS__,S=document.getElementById('status'),E=document.getElementById('entries');let busy=false,timer=null,SV=new URLSearchParams(location.search).get('service')||'';
function services(data){const nav=document.getElementById('services');nav.replaceChildren();for(const row of data.services||[]){const b=document.createElement('button');
b.textContent=row.title;b.setAttribute('aria-pressed',String(row.id===data.service));b.onclick=()=>{if(busy||row.id===SV)return;SV=row.id;request('').then(next=>{show(next);if(next.result&&!(next.entries||[]).length&&!next.account.pending)action('home');}).catch(()=>{S.textContent=L.error;});};nav.append(b);}}
function show(data){if(!data.result){S.textContent=data.message||L.error;return;}const a=data.account;SV=data.service||SV;
document.getElementById('heading').textContent=L.title+': '+data.title;services(data);
const mail=data.auth==='email'&&!a.linked,otp=mail&&a.auth_stage==='otp';document.getElementById('signin').hidden=!mail||otp;document.getElementById('otp').hidden=!otp;
document.getElementById('back').disabled=!data.can_back;
S.textContent=otp?L.otp:(data.auth!=='email'&&a.pending?L.link+'\\n'+a.url+'\\n'+a.code:(a.linked?L.linked:L.connect));
if(data.version>0&&!(data.entries||[]).length&&!a.pending)S.textContent+='\\n'+L.empty;
E.replaceChildren();for(const row of data.entries||[]){const card=document.createElement('article'),b=document.createElement('button'),p=document.createElement('p');
b.textContent=row.title;p.textContent=row.description;b.onclick=async()=>{const pin=row.pin?await askPin():'';if(pin!==null)action('open',row.id,'',pin);};card.append(b,p);E.append(card);if(row.id===data.selected)queueMicrotask(()=>b.focus());}
clearTimeout(timer);if(a.pending&&data.auth!=='email')timer=setTimeout(()=>action('poll'),Math.max(500,a.poll_after*1000));}
function askPin(){const dialog=document.getElementById('pin-dialog'),field=document.getElementById('pin');field.value='';dialog.returnValue='';
return new Promise(resolve=>{dialog.addEventListener('close',()=>{const value=dialog.returnValue==='ok'?field.value:null;field.value='';resolve(value);},{once:true});dialog.showModal();field.focus();});}
async function request(action,id='',query='',pin='',value=''){const headers={},body=new URLSearchParams({action,id,query,pin});body.set('service',SV);if(value)body.set('value',value);if(CFG.csrf)headers['X-HDS-CSRF']=CFG.csrf;
const response=await fetch('/api/native-services'+(action?'-action':'?service='+encodeURIComponent(SV)),{method:action?'POST':'GET',headers,body:action?body:undefined,credentials:'same-origin'});return await response.json();}
async function action(op,id='',query='',pin='',value=''){if(busy)return;if(op==='disconnect'&&!confirm(L.confirm))return;busy=true;
try{show(await request(op,id,query,pin,value));}catch(error){S.textContent=L.error;}finally{busy=false;}}
document.getElementById('signin').onsubmit=e=>{e.preventDefault();action('email','','','',document.getElementById('email').value.trim());};
document.getElementById('otp').onsubmit=e=>{e.preventDefault();const f=document.getElementById('otp-code'),v=f.value.trim();f.value='';action('code','','','',v);};
document.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>action(b.dataset.action));
document.getElementById('search').onsubmit=e=>{e.preventDefault();action('search','',document.getElementById('query').value);};
request('').then(data=>{show(data);if(data.result&&!(data.entries||[]).length&&!data.account.pending)action('home');}).catch(()=>{S.textContent=L.error;});
</script></html>'''
