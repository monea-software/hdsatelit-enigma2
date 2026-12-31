# -*- coding: utf-8 -*-
"""Ecranul de setari al pluginului HdsTunerRetea. Facut de Monea Software pentru HD Satelit.

Doua setari: serverul pornit si reglajul motorului din retea (bifat implicit). Sub ele: starea serverului,
tunerele folosite acum de PC-uri si PC-urile imperecheate. Butoane: rosu inchide, verde salveaza, galben opreste
legatura (tunerele se intorc la receptor), albastru sterge un PC imperecheat.
"""
from __future__ import absolute_import

import threading

from Components.ActionMap import ActionMap
from Components.config import configfile, getConfigListEntry
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import eTimer, getDesktop

from . import protocol
from . import texte
from .legatura_e2 import LegaturaE2
from .unelte import pentru_enigma2

SKIN_HD = """
<screen name="HdsTunerReteaSetari" position="center,center" size="1000,600" title="HD Satelit">
  <widget name="config" position="20,20" size="960,100" itemHeight="40" scrollbarMode="showOnDemand" />
  <widget name="ajutor" position="20,130" size="960,60" font="Regular;20" foregroundColor="#aaaaaa" />
  <widget name="info" position="20,200" size="960,330" font="Regular;22" />
  <widget source="key_red" render="Label" position="20,550" size="230,40" backgroundColor="#9f1313" font="Regular;20" halign="center" valign="center" />
  <widget source="key_green" render="Label" position="260,550" size="230,40" backgroundColor="#1f771f" font="Regular;20" halign="center" valign="center" />
  <widget source="key_yellow" render="Label" position="500,550" size="230,40" backgroundColor="#a08500" font="Regular;20" halign="center" valign="center" />
  <widget source="key_blue" render="Label" position="740,550" size="240,40" backgroundColor="#18188b" font="Regular;20" halign="center" valign="center" />
</screen>"""

SKIN_FHD = """
<screen name="HdsTunerReteaSetari" position="center,center" size="1500,900" title="HD Satelit">
  <widget name="config" position="30,30" size="1440,150" itemHeight="60" scrollbarMode="showOnDemand" />
  <widget name="ajutor" position="30,195" size="1440,90" font="Regular;30" foregroundColor="#aaaaaa" />
  <widget name="info" position="30,300" size="1440,495" font="Regular;33" />
  <widget source="key_red" render="Label" position="30,825" size="345,60" backgroundColor="#9f1313" font="Regular;30" halign="center" valign="center" />
  <widget source="key_green" render="Label" position="390,825" size="345,60" backgroundColor="#1f771f" font="Regular;30" halign="center" valign="center" />
  <widget source="key_yellow" render="Label" position="750,825" size="345,60" backgroundColor="#a08500" font="Regular;30" halign="center" valign="center" />
  <widget source="key_blue" render="Label" position="1110,825" size="360,60" backgroundColor="#18188b" font="Regular;30" halign="center" valign="center" />
</screen>"""


def _t(cheie, argumente=None):
    return pentru_enigma2(texte.text(cheie, argumente))


class EcranSetari(Screen, ConfigListScreen):
    def __init__(self, session, stare):
        try:
            lat = getDesktop(0).size().width()
        except Exception:
            lat = 1280
        self.skin = SKIN_FHD if lat >= 1920 else SKIN_HD
        Screen.__init__(self, session)
        self.stare = stare
        cfg = LegaturaE2.config()
        self.cfg = cfg
        lista = [getConfigListEntry(_t('server_pornit'), cfg.server),
                 getConfigListEntry(_t('motor_din_retea'), cfg.motor_din_retea),
                 getConfigListEntry(_t('permite_intreruperea'), cfg.permite_intreruperea)]
        ConfigListScreen.__init__(self, lista, session=session)
        # 20.09.2026: eticheta de ajutor era statica (mereu textul motorului) -- cu a treia bifa
        # (permite_intreruperea), textul ei nu s-ar mai vedea niciodata. Facuta dinamica dupa randul
        # selectat, fara sa schimbe nimic din randurile/ordinea de mai sus.
        self._chei_ajutor = (None, 'ajutor_motor', 'ajutor_intreruperea')
        self['ajutor'] = Label(_t('ajutor_motor'))
        self['info'] = Label('')
        self['key_red'] = StaticText(_t('inchide'))
        self['key_green'] = StaticText(_t('salveaza'))
        self['key_yellow'] = StaticText(_t('opreste_legatura'))
        self['key_blue'] = StaticText(_t('sterge_pc'))
        self['actions'] = ActionMap(['SetupActions', 'ColorActions'], {
            'cancel': self.anuleaza, 'red': self.anuleaza, 'green': self.salveaza, 'save': self.salveaza,
            'ok': self.salveaza, 'yellow': self.opreste_legatura, 'blue': self.sterge_pc}, -2)
        self._timer = eTimer()
        try:
            self._timer.callback.append(self.actualizeaza)
        except AttributeError:
            self._legatura_timer = self._timer.timeout.connect(self.actualizeaza)
        self.onLayoutFinish.append(self._la_afisare)
        self.onClose.append(self._timer.stop)
        try:
            self['config'].onSelectionChanged.append(self._actualizeaza_ajutor)
        except Exception:
            pass

    def _actualizeaza_ajutor(self):
        try:
            idx = self['config'].getCurrentIndex()
            cheie = self._chei_ajutor[idx] if 0 <= idx < len(self._chei_ajutor) else None
        except Exception:
            cheie = None
        self['ajutor'].setText(_t(cheie) if cheie else '')

    def _la_afisare(self):
        self.setTitle(_t('nume_plugin') + ' - ' + _t('autor'))
        self.actualizeaza()
        self._timer.start(2000, False)

    def actualizeaza(self):
        srv = self.stare.get('server')
        randuri = []
        if srv is None:
            randuri.append(texte.text('dezactivat') if self.stare.get('eroare') else texte.text('stare_oprit'))
        else:
            if srv.tcp is not None:
                randuri.append(texte.text('stare_pornit', {'port': srv.port_efectiv()}))
            else:
                randuri.append(texte.text('stare_oprit'))
            try:
                st = srv.contor8001.stare()
                randuri.append(texte.text('sesiuni_8001_rand', st))
                if st.get('mesaj'):
                    randuri.append(texte.text(st['mesaj'], st))
            except Exception:
                pass
            with srv.zavor:
                tunere = [t for t in srv.tunere.values() if not isinstance(t, str)]
            for t in sorted(tunere, key=lambda x: x.slot):
                randuri.append(texte.text('tuner_in_retea', {'litera': protocol.litera_tuner(t.slot),
                                                             'nume': t.proprietar.nume_client,
                                                             'ip': t.proprietar.ip}))
            randuri.append('')
            pcuri = srv.clienti.lista()
            if pcuri:
                randuri.append(texte.text('pc_imperecheate'))
                for pc in pcuri:
                    randuri.append('  %s (%s)' % (pc.get('nume') or '?', pc.get('ultimul_ip') or '-'))
            else:
                randuri.append(texte.text('niciun_pc'))
        self['info'].setText(pentru_enigma2(u'\n'.join(texte_unicode(r) for r in randuri)))

    def salveaza(self):
        for x in self['config'].list:
            x[1].save()
        configfile.save()
        self.close()

    def anuleaza(self):
        for x in self['config'].list:
            x[1].cancel()
        self.close()

    def opreste_legatura(self):
        srv = self.stare.get('server')
        if srv is None:
            return
        # eliberarea asteapta firele tunerelor: nu se face in firul principal
        threading.Thread(target=srv.elibereaza_toate, args=('oprit_de_pe_receptor', True)).start()
        self.session.open(MessageBox, _t('legatura_oprita'), MessageBox.TYPE_INFO, timeout=5)

    def sterge_pc(self):
        srv = self.stare.get('server')
        if srv is None:
            return
        pcuri = srv.clienti.lista()
        if not pcuri:
            self.session.open(MessageBox, _t('niciun_pc'), MessageBox.TYPE_INFO, timeout=5)
            return
        lista = [(pentru_enigma2(u'%s (%s)' % (texte_unicode(pc.get('nume') or '?'), pc.get('ultimul_ip') or '-')),
                  pc) for pc in pcuri]
        lista.append((_t('toate_pc'), None))
        self.session.openWithCallback(self._ales_pc, ChoiceBox, title=_t('sterge_pc'), list=lista)

    def _ales_pc(self, ales):
        if not ales:
            return
        pc = ales[1]
        nume = texte.text('toate_pc') if pc is None else (pc.get('nume') or '?')
        self._de_sters = pc
        self.session.openWithCallback(self._confirmat, MessageBox, _t('confirma_sterge', {'nume': nume}),
                                      MessageBox.TYPE_YESNO)

    def _confirmat(self, da):
        srv = self.stare.get('server')
        if not da or srv is None:
            return
        pc = self._de_sters
        tinte = [p['client_id'] for p in srv.clienti.lista()] if pc is None else [pc['client_id']]

        def sterge():
            for cid in tinte:
                srv.clienti.sterge(cid)
                srv.pc_sters(cid)
        threading.Thread(target=sterge).start()
        self.actualizeaza()


def texte_unicode(t):
    try:
        if isinstance(t, bytes) and bytes is str:
            return t.decode('utf-8', 'replace')
    except Exception:
        pass
    return t
