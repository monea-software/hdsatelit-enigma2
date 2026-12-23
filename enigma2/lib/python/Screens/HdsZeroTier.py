# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Menu > Network & Internet > ZeroTier; web: /zerotier (zerotier_web.py)."""
from Components import HdsZeroTier as Z
from Screens.HdsReteaPrivata import HdsReteaPrivata


class HdsZeroTier(HdsReteaPrivata):
	titlu, M = 'ZeroTier', Z

	def continut(self, s):
		if not s['instalat']:
			return '', '', _('ZeroTier pune receptorul, telefonul și calculatorul tău în aceeași rețea, de oriunde.'), dict(
				green=(_('Instalează'), lambda: self.cere('instaleaza')))
		detalii = []
		if s['retea']:
			detalii.append(_('Rețeaua: %s') % (s['retea'] + (' (' + s['nume'] + ')' if s['nume'] else '')))
		if s['receptor']:
			detalii.append(_('Aparatul (receptorul): %s') % s['receptor'])
		taste = dict(green=(_('Oprește'), lambda: self.cere('opreste')) if s['pornit'] else (_('Pornește'), lambda: self.cere('porneste')),
			yellow=(_('ID-ul rețelei'), self.scrie))
		if s['retea']:
			taste['blue'] = (_('Părăsește rețeaua'), lambda: self.cere('paraseste'))
		return '\n\n'.join(detalii), '', _('Cât e oprit nu ocupă memorie. Rețeaua și aparatul rămân aceleași și după oprire.'), taste

	def scrie(self):
		from Screens.VirtualKeyBoard import VirtualKeyBoard

		def gata(valoare):
			if self.deschis and valoare:
				self.cere('retea', valoare)
		self.session.openWithCallback(gata, VirtualKeyBoard, title=_('ID-ul rețelei ZeroTier (16 caractere)'), text=Z.manager.stare()['retea'])
