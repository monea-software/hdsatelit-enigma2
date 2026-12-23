# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What distinguishes HdsDab from HdsT2mi. The rest of the common code receives a Profile and does not know which plugin it belongs
to. Made by hdsatelit.com."""
from .limba import N_

# DAB: types coming through port 8001 on a carrier service (entire TS, lossless, like T2-MI); TAP loses ~35% on
# HiSilicon. EDI remains on MPE sections, with the tuner held by the plugin.
FELURI_ETI = ('ts2na', 'ts2na12', 'tsniv2ni')

# The "About" text in windows, in the image. The plugin for other images puts its text (plugin.py, before
# the first window); ecrane.py reads it on opening.
DESPRE = N_('DAB+ si DVB-T2 din satelit, parte din imaginea HDSatelit. Facut de hdsatelit.com.')


class Profil(object):
    def __init__(self, **k):
        self.nume = k['nume']                  # HdsDab / HdsT2mi (directory name in Extensions)
        self.tip = k['tip']                    # dab / t2 (feed types in the list)
        self.titlu = k['titlu']
        self.eticheta = k['eticheta']          # in log
        self.port = k['port']                  # relay port on 127.0.0.1
        self.prefix_url = k['prefix_url']      # /dab/ or /t2/
        self.releu = k['releu']                # script in motor/
        self.buchet = k['buchet']              # userbouquet.*.radio / .tv
        self.nume_buchet = k['nume_buchet']
        self.index_buchete = k['index_buchete']  # bouquets.radio / bouquets.tv
        self.tip_index = k['tip_index']        # 2 radio, 1 tv (in linia FROM BOUQUET)
        self.director = k['director']          # /etc/enigma2/hdsdab
        self.config = k['config']              # subsection name in config.plugins
        self.tmp = '/tmp'
        # DAB holds the tuner itself (raw channel + filters on demux). T2 DOES NOT: T2-MI packets come only through enigma2's
        # port 8001 (proven on receiver), on a carrier service from lamedb; the tuner is taken by the streamserver.
        self.tine_tuner = k.get('tine_tuner', True)
        # port on which the relay responds to /stare and /servicii. T2 (0.1.3): the stream is served by the t2mi_decap binary
        # on `port`, and the Python relay responds on the control port (port + 1). DAB: same port.
        self.port_control = k.get('port_control', self.port)
        # ports used by older versions in bouquet references; only for recognition, does not connect
        self.porturi_vechi = tuple(k.get('porturi_vechi', ()))
        # DAB: sound requested as TS with a program ("<SID>.ts", 1 type, board decoder). imagine.py puts it; the plugin
        # for other images remains on LOAS / raw MP2 via 4097 (bouquets.forma_dab)
        self.sunet_ts = bool(k.get('sunet_ts', False))

    def porturi_ref(self):
        """Ports after which a bouquet reference belongs to this profile: current one, then old ones."""
        return (self.port,) + tuple(p for p in self.porturi_vechi if p != self.port)

    def fisier_feed(self):
        return '%s/%s-feed.json' % (self.tmp, self.nume.lower())

    def fisier_erori_releu(self):
        return '%s/%s-releu.err' % (self.tmp, self.nume.lower())

    def url_releu(self, cale):
        """/stare, /dab/.../lista, /t2/.../servicii: relay control port."""
        return 'http://127.0.0.1:%d%s' % (self.port_control, cale)


# DAB on 8898 from 0.1.9: 8888 is occupied on the receiver by another program's web interface (bind -> EADDRINUSE, relay
# does not start). 8898 is not used by anything in the image (netstat on receiver). Old references on 8888
# remain recognized (porturi_vechi): bouquet rebuilding rewrites them with the new port instead of duplicating them, at
# startup all user bouquets are rewritten once (buchete.rescrie_porturi_vechi), and a zap on an old reference remaining
# elsewhere is played on the new port (pornire.Controlor._extensie_zap).
DAB = Profil(nume='HdsDab', tip='dab', titlu=N_('DAB+ din satelit'), eticheta='dab', port=8898,
             prefix_url='/dab/', releu='releu_dab.py', buchet='userbouquet.hds_dab.radio',
             nume_buchet=N_('DAB+ din satelit'), index_buchete='bouquets.radio', tip_index=2,
             director='/etc/enigma2/hdsdab', config='hdsdab', porturi_vechi=(8888,))

T2 = Profil(nume='HdsT2mi', tip='t2', titlu=N_('DVB-T2 din satelit'), eticheta='t2', port=8889,
            prefix_url='/t2/', releu='releu_t2.py', buchet='userbouquet.hds_t2.tv',
            nume_buchet=N_('DVB-T2 din satelit'), index_buchete='bouquets.tv', tip_index=1,
            director='/etc/enigma2/hdst2mi', config='hdst2mi', tine_tuner=False, port_control=8890)
