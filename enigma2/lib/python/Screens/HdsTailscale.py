# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.QRCode import QRCode
from Components import HdsTailscale as T
from enigma import eTimer


class HdsTailscale(Screen):
	skin = '''<screen position="center,center" size="1150,660" title="Tailscale">
	<widget name="status" position="25,20" size="1100,75" font="Regular;25" />
	<widget name="url" position="25,105" size="740,180" font="Regular;23" />
	<widget name="qr" position="820,110" size="280,280" />
	<widget name="lan" position="25,310" size="740,150" font="Regular;23" />
	<widget name="help" position="25,480" size="1100,150" font="Regular;23" />
	</screen>'''

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_('Tailscale'))
		self.deschis = True
		self['status'], self['url'], self['lan'] = Label(''), Label(''), Label('')
		self['qr'] = QRCode()
		self['help'] = Label(_('VERDE: pornește și conectează · ROȘU: oprește\nGALBEN: rețeaua locală · ALBASTRU: instalează sau reîmprospătează\nDeschide legătura sau codul QR pe telefon pentru autentificare. EXIT: înapoi.'))
		self['actions'] = ActionMap(['OkCancelActions', 'ColorActions'], dict(cancel=self.close,
			green=lambda:self.cere('porneste'), red=lambda:self.cere('opreste'), yellow=self.retea, blue=self.actualizeaza), -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self.deseneaza)
		self.onShown.append(self.pornit)
		self.onClose.append(self.inchis)

	def pornit(self):
		T.manager.cere()
		self.deseneaza()
		self.ceas.start(1000, False)

	def inchis(self):
		self.deschis = False
		self.ceas.stop()

	def cere(self, actiune, valoare=''):
		T.manager.cere(actiune, valoare)
		self.deseneaza()

	def actualizeaza(self):
		self.cere('citeste' if T.manager.stare()['instalat'] else 'instaleaza')

	def deseneaza(self):
		if not getattr(self, 'deschis', False):
			return
		T.manager.cere()
		s = T.manager.stare()
		self['status'].setText(T.text(s))
		self['url'].setText(s['legatura'])
		self['qr'].setText(s['legatura'])
		self['lan'].setText(_('Rețele locale anunțate: %s\nAprobă rutele și accesul în contul tău Tailscale. Lasă câmpul gol pentru a retrage rutele.') % (s['retele'] or _('niciuna')))

	def retea(self):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		def gata(valoare):
			if getattr(self, 'deschis', False) and valoare is not None:
				self.cere('retele', valoare)
		self.session.openWithCallback(gata, VirtualKeyBoard,
			title=_('Rețeaua locală, cu masca ei (exemplu: 192.168.1.0/24)'), text=T.manager.stare()['retele'])
