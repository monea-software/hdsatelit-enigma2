# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""QuadPiP TV control and read-only hardware status. No driver mode writes."""
from html import escape


def _M():
    from Components import HdsQuadPip
    return HdsQuadPip


def date(session=None):
    M = _M()
    d = M.capabilitati()
    d['pornit'] = bool(session and getattr(session, 'hds_quadpip', None))
    d['mesaj'] = M.mesaj(d)
    d['canale'] = []
    if d['disponibil'] and session:
        from Components.HdsMozaic import canaleTransponder
        ref = session.nav.getCurrentlyPlayingServiceReference()
        if ref:
            d['canale'] = [{'ref': r, 'nume': n} for r, n in canaleTransponder(ref.toString())[:512] if M.permis(r)]
    return d


def rute(baza, resource):
    def sesiune():
        from Screens.InfoBar import InfoBar
        return getattr(InfoBar.instance, 'session', None)

    class Stare(baza):
        def render_GET(self, request):
            return self._raspunde(request, date(sesiune()))

    class Comanda(baza):
        schimbaCeva = True

        def render_GET(self, request):
            return self._eroare(request, _('Se trimite cu POST.'), 405)

        def render_POST(self, request):
            session = sesiune()
            if session is None:
                return self._eroare(request, _('Quad PiP nu poate porni acum pe acest model.'), 409)
            screen = getattr(session, 'hds_quadpip', None)
            action = request.args.get(b'actiune', [b''])[0]
            if action == b'opreste':
                if screen:
                    if session.current_dialog is not screen:
                        return self._eroare(request, _('Închide mai întâi fereastra deschisă pe televizor.'), 409)
                    screen.close()
            elif action == b'porneste':
                if not _M().poateDeschide(session):
                    return self._eroare(request, _('Quad PiP nu poate porni acum pe acest model.'), 409)
                from Screens.InfoBar import InfoBar
                if session.current_dialog is not InfoBar.instance:
                    return self._eroare(request, _('Închide mai întâi fereastra deschisă pe televizor.'), 409)
                from Screens.HdsQuadPip import HdsQuadPip
                session.open(HdsQuadPip)
            elif action == b'alege':
                if not screen or session.current_dialog is not screen:
                    return self._eroare(request, _('Quad PiP nu este deschis pe televizor.'), 409)
                try:
                    i = int(request.args.get(b'fereastra', [b''])[0])
                    ref = request.args.get(b'ref', [b''])[0].decode('ascii')
                except (ValueError, UnicodeError):
                    return self._eroare(request, _('Canal sau fereastră nevalidă.'), 400)
                if i not in range(4) or not _M().permis(ref):
                    return self._eroare(request, _('Canal sau fereastră nevalidă.'), 400)
                from enigma import eServiceReference
                screen.ales(i, eServiceReference(ref))
            elif action == b'lista':
                if not screen or session.current_dialog is not screen:
                    return self._eroare(request, _('Quad PiP nu este deschis pe televizor.'), 409)
                try:
                    i = int(request.args.get(b'fereastra', [b''])[0])
                except ValueError:
                    i = -1
                if i not in range(4):
                    return self._eroare(request, _('Canal sau fereastră nevalidă.'), 400)
                screen.alege(i)
            else:
                return self._eroare(request, _('Comandă necunoscută.'), 400)
            return self._raspunde(request, date(session))

    class Pagina(resource.Resource):
        isLeaf = True

        def render_GET(self, request):
            from .meniu_comun_web import pagina
            def continut(stil, config):
                d = date(sesiune())
                controls = ''
                if d['disponibil']:
                    options = ''.join('<option value="%s">%s</option>' % (escape(c['ref'], quote=True), escape(c['nume'])) for c in d['canale'])
                    controls = ('<button onclick="comanda(\'porneste\')">%s</button> '
                        '<button onclick="comanda(\'opreste\')">%s</button>'
                        '<p><label>%s <select id="f"><option value="0">1</option><option value="1">2</option>'
                        '<option value="2">3</option><option value="3">4</option></select></label> '
                        '<label>%s <select id="canal">%s</select></label> '
                        '<button onclick="comanda(\'alege\')">%s</button> '
                        '<button onclick="comanda(\'lista\')">%s</button></p>') % (
                        escape(_('Pornește pe televizor')), escape(_('Oprește')), escape(_('Fereastra')),
                        escape(_('Canal')), options, escape(_('Alege')), escape(_('Toate canalele pe televizor')))
                script = '''<script>
const CFG=__CONFIG__;
async function comanda(actiune){
 let q=new URLSearchParams({actiune:actiune});
 if(CFG.jeton)q.set('token',CFG.jeton);
 if(actiune==='alege'||actiune==='lista')q.set('fereastra',document.getElementById('f').value);
 if(actiune==='alege')q.set('ref',document.getElementById('canal').value);
 try{
  let r=await fetch('/api/quadpip-command?'+q,{method:'POST',headers:CFG.csrf?{'X-HDS-CSRF':CFG.csrf}:{}});
  let d=await r.json();
  document.getElementById('rezultat').textContent=d.mesaj||d.message||'';
 }catch(e){document.getElementById('rezultat').textContent=__EROARE__}
}
</script>'''.replace('__CONFIG__', config)
                import json
                script = script.replace('__EROARE__', json.dumps(_('Nu se poate comunica acum cu receptorul.'), ensure_ascii=True))
                return ('<!doctype html><html lang="ro"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>%s</title><style>%s</style></head><body><main><h1>%s</h1><p>%s</p>'
                    '%s<p id="rezultat" role="status"></p><p><a href="/telecomanda-tv">%s</a></p></main>%s</body></html>') % (
                    escape(_('Quad PiP')), stil, escape(_('Quad PiP')), escape(d['mesaj']),
                    controls, escape(_('Telecomanda televizorului')), script)
            return pagina(request, continut)

    return {b'quadpip': Stare(), b'quadpip-command': Comanda()}, Pagina()
