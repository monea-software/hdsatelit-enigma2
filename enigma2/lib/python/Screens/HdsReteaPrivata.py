# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The common screen of Tailscale and ZeroTier (ZTT2112A): the state in large letters, details, a QR code and the four colour keys.
The classes in HdsTailscale.py and HdsZeroTier.py say only what is written and what each key does."""
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.QRCode import QRCode
from enigma import eTimer


class HdsReteaPrivata(Screen):
	skin = '''<screen position="center,center" size="1200,600" title="">
	<widget name="stare" position="30,25" size="1140,110" font="Regular;32" />
	<widget name="detalii" position="30,155" size="800,250" font="Regular;25" />
	<widget name="qr" position="860,155" size="310,310" />
	<widget name="ajutor" position="30,415" size="800,90" font="Regular;22" />
	<widget name="bara_red" position="30,575" size="270,5" backgroundColor="#00c81e1e" zPosition="1" />
	<widget name="bara_green" position="320,575" size="270,5" backgroundColor="#0016a34a" zPosition="1" />
	<widget name="bara_yellow" position="610,575" size="270,5" backgroundColor="#00e0b000" zPosition="1" />
	<widget name="bara_blue" position="900,575" size="270,5" backgroundColor="#002060d0" zPosition="1" />
	<widget name="key_red" position="30,525" size="270,48" font="Regular;24" />
	<widget name="key_green" position="320,525" size="270,48" font="Regular;24" />
	<widget name="key_yellow" position="610,525" size="270,48" font="Regular;24" />
	<widget name="key_blue" position="900,525" size="270,48" font="Regular;24" />
	</screen>'''
	# set by the two screens
	titlu, M = '', None

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = [self.__class__.__name__, 'HdsReteaPrivata']
		self.setTitle(self.titlu)
		self.deschis = True
		self.ultima = None
		self.taste = {}
		for nume in ('stare', 'detalii', 'ajutor'):
			self[nume] = Label('')
		for culoare in ('red', 'green', 'yellow', 'blue'):
			self['key_' + culoare] = Label('')
			self['bara_' + culoare] = Label('')
		self['qr'] = QRCode()
		self['actiuni'] = ActionMap(['OkCancelActions', 'ColorActions'], dict(cancel=self.close, ok=lambda: self.apasa('green'),
			red=lambda: self.apasa('red'), green=lambda: self.apasa('green'), yellow=lambda: self.apasa('yellow'),
			blue=lambda: self.apasa('blue')), -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self.deseneaza)
		self.onShown.append(self.pornit)
		self.onClose.append(self.inchis)

	def pornit(self):
		self.deseneaza()
		self.ceas.start(1000, False)

	def inchis(self):
		self.deschis = False
		self.ceas.stop()

	def cere(self, actiune, valoare=''):
		self.M.manager.cere(actiune, valoare)
		self.deseneaza()

	def apasa(self, culoare):
		functie = self.taste.get(culoare)
		if functie and not self.M.manager.stare().get('lucreaza'):
			functie[1]()

	def deseneaza(self):
		if not self.deschis:
			return
		self.M.manager.cere()
		s = self.M.manager.stare()
		s.pop('ocupat', None)
		if s == self.ultima:
			return
		self.ultima = s
		self['stare'].setText(self.M.text(s))
		detalii, qr, ajutor, self.taste = self.continut(s)
		self['detalii'].setText(detalii)
		self['qr'].setText(qr)
		self['ajutor'].setText(ajutor)
		for culoare in ('red', 'green', 'yellow', 'blue'):
			nume = self.taste.get(culoare, ('', None))[0]
			self['key_' + culoare].setText(nume)
			self['bara_' + culoare].setVisible(bool(nume))
