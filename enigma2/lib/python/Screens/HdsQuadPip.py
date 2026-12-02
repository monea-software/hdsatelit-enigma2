# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Four live DVB windows. Hidden until the model passes the hardware tests."""
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.VideoWindow import VideoWindow
from Components import HdsQuadPip as M
from enigma import getDesktop, eServiceReference, eTimer


class HdsQuadPip(Screen):
    def __init__(self, session):
        self.latime, self.inaltime = getDesktop(0).size().width(), getDesktop(0).size().height()
        w, h = self.latime // 2, (self.inaltime - 100) // 2
        widgets = []
        for i in range(4):
            x, y = (i % 2) * w, (i // 2) * h
            widgets.append('<widget name="video%d" position="%d,%d" size="%d,%d" />' % (i, x, y, w, h))
            widgets.append('<widget name="nume%d" position="%d,%d" size="%d,30" font="Regular;22" backgroundColor="#102030" />' % (i, x, y + h - 30, w))
        self.skin = '<screen position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="transparent">%s<widget name="stare" position="20,%d" size="%d,90" font="Regular;24" /></screen>' % (self.latime, self.inaltime, ''.join(widgets), self.inaltime - 96, self.latime - 40)
        Screen.__init__(self, session)
        self.setTitle(_('Quad PiP'))
        self.refs = []
        self.redare = M.Redare(M.Serviciu, M.permis, self.esec)
        self.paza = eTimer()
        self.paza.callback.append(self.redare.expirat)
        self.detine = False
        self.mod = M.ModDriver(M.MODURI.get(M.modelCurent()))
        for i in range(4):
            self['video%d' % i] = VideoWindow(decoder=i, fb_width=self.latime, fb_height=self.inaltime)
            self['video%d' % i].hide()
            self['nume%d' % i] = Label('')
        self['stare'] = Label(_('ROȘU, VERDE, GALBEN, ALBASTRU: alegi canalul ferestrei. EXIT: revii la un singur canal.'))
        self['actions'] = ActionMap(['OkCancelActions', 'ColorActions'], {
            'cancel': self.close, 'ok': self.close,
            'red': lambda: self.alege(0), 'green': lambda: self.alege(1),
            'yellow': lambda: self.alege(2), 'blue': lambda: self.alege(3)}, -2)
        self.onLayoutFinish.append(self.porneste)
        self.onClose.append(self.opreste)

    def porneste(self):
        if not M.poateDeschide(self.session):
            self.close()
            return
        if not self.mod.intra():
            self.close()
            return
        from Components.HdsMozaic import canaleTransponder
        ref = self.session.nav.getCurrentlyPlayingServiceReference().toString()
        candidates = [r for r, name in canaleTransponder(ref) if r != ref and M.permis(r)]
        # Repeating the main channel keeps all four windows usable on a small mux.
        self.refs = [ref] + (candidates + [ref] * 3)[:3]
        self.session.hds_quadpip = self
        self.detine = True
        self.actualizeaza()

    def actualizeaza(self):
        self.paza.stop()
        if not self.redare.porneste(self.refs[1:]):
            self['stare'].setText(_('Nu au pornit toate ferestrele. Verifică resursele video și tunerele disponibile.'))
            for i in range(4):
                self['video%d' % i].hide()
            return False
        from ServiceReference import ServiceReference
        for i, ref in enumerate(self.refs):
            self['video%d' % i].show()
            self['nume%d' % i].setText('%d: %s' % (i + 1, ServiceReference(ref).getServiceName()))
        self['stare'].setText(_('ROȘU, VERDE, GALBEN, ALBASTRU: alegi canalul ferestrei. EXIT: revii la un singur canal.'))
        self.paza.start(12000, True)
        return True

    def esec(self):
        self.paza.stop()
        self.close()

    def alege(self, i):
        if not getattr(self, 'detine', False):
            return
        from Screens.ChannelSelection import SimpleChannelSelection
        self.session.openWithCallback(lambda ref: self.ales(i, ref), SimpleChannelSelection, _('Alege canalul'), True)

    def ales(self, i, ref):
        if not getattr(self, 'detine', False) or ref is None or not M.permis(ref.toString()):
            return
        before = list(self.refs)
        if i == 0:
            self.redare.opreste()
            if self.session.nav.playService(ref) not in (None, 0):
                self.session.nav.playService(eServiceReference(before[0]))
                self.actualizeaza()
                return
        self.refs[i] = ref.toString()
        if not self.actualizeaza():
            self.refs = before
            if i == 0:
                self.session.nav.playService(eServiceReference(before[0]))
            self.actualizeaza()

    def opreste(self):
        self.paza.stop()
        self.detine = False
        self.redare.opreste()
        self.mod.iese()
        if getattr(self.session, 'hds_quadpip', None) is self:
            self.session.hds_quadpip = None
