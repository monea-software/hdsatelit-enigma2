# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Adresele vechi pentru imaginile care au numai rutele noi."""


def _jurnal(text):
    print("[HdsRuteVechi] %s" % text)


def instaleaza(web=None):
    if web is None:
        from Plugins.Extensions.HdsWebControl import plugin as web
    # Reparatia integrata are propriul tabel si propriile cereri HTTP.
    if 'rute_vechi' in web._construiesteResurse.__code__.co_names:
        return False
    if getattr(web, '_hdsRuteVechi', False):
        return False
    from .rute_vechi import instaleaza as leaga, caleApi
    from twisted.web import resource
    resurse_originale = web._construiesteResurse
    server_original = web._construiesteServer

    def resurse():
        radacina = resurse_originale()
        # Adresele vechi nu au voie sa opreasca interfata web: la o eroare raman numai cele noi.
        try:
            leaga(radacina, resource)
        except Exception as eroare:
            _jurnal("adresele vechi nu sunt legate: %s" % eroare)
        return radacina

    def server(radacina):
        fabrica = server_original(radacina)
        try:
            cerere = fabrica.wrappedFactory.requestFactory
            primeste = cerere.requestReceived
            limita = cerere._limitaCorpului
        except AttributeError as eroare:
            _jurnal("cererile API raman numai pe numele noi: %s" % eroare)
            return fabrica

        def requestReceived(self, command, path, version):
            return primeste(self, command, caleApi(path), version)

        def limitaCorpului(self):
            cale = getattr(self.channel, '_path', None)
            if not isinstance(cale, bytes):
                return limita(self)
            noua = caleApi(cale)
            if noua is cale:
                return limita(self)
            # gotLength precede requestReceived. Canalul este folosit sincron,
            # numai cat se calculeaza limita; calea initiala se pastreaza.
            self.channel._path = noua
            try:
                return limita(self)
            finally:
                self.channel._path = cale

        cerere.requestReceived = requestReceived
        cerere._limitaCorpului = limitaCorpului
        return fabrica

    web._construiesteResurse = resurse
    web._construiesteServer = server
    web._hdsRuteVechi = True
    return True


def autostart(reason, **kwargs):
    if reason == 0:
        # Fara fereastra de eroare pe ecran: interfata web porneste oricum, cu adresele noi.
        try:
            instaleaza()
        except Exception as eroare:
            _jurnal("adresele vechi nu sunt legate: %s" % eroare)


def Plugins(**kwargs):
    from Plugins.Plugin import PluginDescriptor
    # AUTOSTART este executat la inventariere, inainte de SESSIONSTART web.
    return [PluginDescriptor(where=PluginDescriptor.WHERE_AUTOSTART,
                             needsRestart=True, fnc=autostart)]
