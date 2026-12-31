# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
import html
import json
from . import date as D


def N_(text):
    return text


def state():
    s = D.CLIENT.state()
    return dict(s, result=True, text=D.text(s))


def rute(base, resource):
    class Status(base):
        def render_GET(self, request):
            return self._raspunde(request, state())

    class Refresh(base):
        schimbaCeva = True

        def render_POST(self, request):
            D.CLIENT.refresh(D.antenna())
            return self._raspunde(request, state())

    class Page(resource.Resource):
        isLeaf = True

        def render_GET(self, request):
            from Plugins.Extensions.HdsWebControl.meniu_comun_web import pagina
            return pagina(request, page)
    return {b'avioane': Status(), b'avioane-actualizeaza': Refresh()}, Page()


def page(style, config):
    labels = {k: D.tr(v) for k, v in {
        'title': N_('Nearby aircraft'), 'refresh': N_('Refresh (cached for five minutes)'),
        'age': N_('Data age: %s seconds'), 'error': N_('The receiver could not complete this request.'),
        'load': N_('Press Refresh to load aircraft around the antenna location.')}.items()}
    return '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>__TITLE__</title><style>__STYLE__ main{max-width:1000px;margin:2em auto;padding:1em}pre{white-space:pre-wrap}</style>
    </head><body><main><h1>__TITLE__</h1><button id="refresh"></button><p id="age"></p><pre id="rows"></pre>
    <p><a href="https://www.adsb.lol/docs/open-data/api" target="_blank" rel="noopener">adsb.lol, ODbL 1.0</a></p>
    </main><script>const CFG=__CONFIG__,L=__LABELS__;
    let busy=false,timer;
    document.getElementById('refresh').textContent=L.refresh;
    async function read(refresh){
      const opts={credentials:'same-origin',cache:'no-store',headers:{}};
      if(refresh){opts.method='POST';if(CFG.csrf)opts.headers['X-HDS-CSRF']=CFG.csrf;}
      let url=refresh?'/api/avioane-actualizeaza':'/api/avioane';
      if(CFG.jeton)url+='?token='+encodeURIComponent(CFG.jeton);
      try{const r=await fetch(url,opts),s=await r.json();if(!r.ok||!s.result)throw Error();
        document.getElementById('rows').textContent=s.text||L.load;
        document.getElementById('age').textContent=s.age_s===null?'':L.age.replace('%s',s.age_s);
        busy=s.busy;document.getElementById('refresh').disabled=busy;
        if(busy)timer=setTimeout(()=>read(false),1000);
      }catch(e){document.getElementById('rows').textContent=L.error;}
    }
    document.getElementById('refresh').onclick=()=>read(true);
    window.addEventListener('pagehide',()=>clearTimeout(timer));read(false);
    </script></body></html>'''.replace('__TITLE__', html.escape(labels['title'])).replace('__STYLE__', style).replace(
        '__CONFIG__', config).replace('__LABELS__', json.dumps(labels, ensure_ascii=True).replace('<', '\\u003c'))
