# -*- coding: utf-8 -*-
"""Intrarea enigma2 a pluginului HdsTunerRetea (tunerul receptorului prin retea).

Facut de Monea Software pentru HD Satelit. Contractul: CONTRACT-TUNER.md.

La incarcare nu se importa nimic din plugin: serverul porneste abia la WHERE_SESSIONSTART, intr-un try. Daca un
modul nu se poate importa, pluginul se dezactiveaza singur pentru versiunea asta (fisierul
/etc/enigma2/hdstunerretea.dezactivat) si enigma2 porneste normal. O versiune noua incearca din nou.
La oprirea enigma2 (WHERE_AUTOSTART cu reason 1, si atexit ca a doua plasa) motorul se opreste si tunerele se
dau inapoi.
"""
from __future__ import absolute_import

CALE_DEZACTIVAT = '/etc/enigma2/hdstunerretea.dezactivat'
VERSIUNE = '0.1.4'

_stare = {'server': None, 'e2': None, 'eroare': None, 'pornit': False}


def _dezactivat():
    try:
        with open(CALE_DEZACTIVAT, 'r') as f:
            return f.read().split()[0:1] == [VERSIUNE]
    except Exception:
        return False


def _dezactiveaza(motiv):
    try:
        with open(CALE_DEZACTIVAT, 'w') as f:
            f.write('%s %s\n' % (VERSIUNE, motiv))
    except Exception:
        pass


def _jurnal(text, cu_urma=False):
    try:
        from . import jurnal
        if cu_urma:
            jurnal.eroare('plugin', text)
        else:
            jurnal.noteaza('plugin', text)
    except Exception:
        pass


def pornire(session):
    if _stare['pornit']:
        return
    _stare['pornit'] = True
    if _dezactivat():
        _stare['eroare'] = 'dezactivat'
        _jurnal('pluginul e dezactivat pentru versiunea %s' % VERSIUNE)
        return
    try:
        from . import clienti, dvb, legatura_e2, protocol, server
    except Exception:
        _jurnal('importul modulelor a cazut: pluginul se dezactiveaza', cu_urma=True)
        _dezactiveaza('import')
        _stare['eroare'] = 'dezactivat'
        return
    try:
        legatura_e2.exista_dosarul_datelor()

        def la_setare(nume, valoare):
            s = _stare['server']
            if s is None:
                return
            if nume == 'motor_din_retea':
                s.setare_schimbata(valoare)
            elif nume == 'server':
                import threading
                threading.Thread(target=s.seteaza_tcp, args=(valoare,)).start()

        e2 = legatura_e2.LegaturaE2(session, la_setare)
        srv = server.Server(e2, dvb.NucleuReal(), clienti.Clienti())
        _stare['e2'] = e2
        srv.porneste()
        _stare['server'] = srv
        try:
            import atexit
            atexit.register(oprire)
        except Exception:
            pass
        _jurnal('pornit, protocol %s' % protocol.VERSIUNE_PLUGIN)
    except Exception:
        # eroare la rulare (de exemplu poarta ocupata): se noteaza, dar pluginul nu se dezactiveaza
        _jurnal('serverul nu a pornit', cu_urma=True)
        _stare['eroare'] = 'nepornit'


def oprire():
    srv, _stare['server'] = _stare['server'], None
    if srv is not None:
        try:
            srv.opreste('server_oprit')
        except Exception:
            _jurnal('oprirea serverului', cu_urma=True)
    e2 = _stare['e2']
    if e2 is not None:
        try:
            e2.opreste()
        except Exception:
            pass


def sessionstart(reason, session=None, **kwargs):
    if reason == 0 and session is not None:
        try:
            pornire(session)
        except Exception:
            _jurnal('sessionstart', cu_urma=True)


def autostart(reason, **kwargs):
    if reason == 1:
        oprire()


def main(session, **kwargs):
    try:
        from .ecran import EcranSetari
        session.open(EcranSetari, _stare)
    except Exception:
        _jurnal('ecranul de setari', cu_urma=True)


def Plugins(**kwargs):
    from Plugins.Plugin import PluginDescriptor
    nume, descriere = 'Tuner prin retea', 'HD Satelit'
    try:
        from . import texte
        from .unelte import pentru_enigma2
        nume = pentru_enigma2(texte.text('nume_plugin'))
        descriere = pentru_enigma2(texte.text('descriere'))
    except Exception:
        pass
    lista = [
        PluginDescriptor(where=[PluginDescriptor.WHERE_SESSIONSTART], fnc=sessionstart),
        PluginDescriptor(where=[PluginDescriptor.WHERE_AUTOSTART], fnc=autostart),
        PluginDescriptor(name=nume, description=descriere, where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main),
    ]
    return lista
