# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Menu > Network & Internet > Tailscale; web: /tailscale (tailscale_web.py)."""
from Components import HdsTailscale as T
from Screens.HdsReteaPrivata import HdsReteaPrivata


class HdsTailscale(HdsReteaPrivata):
	titlu, M = 'Tailscale', T

	def continut(self, s):
		if not s['instalat']:
			return '', '', _('Tailscale leagă receptorul de telefonul și calculatorul tău, de oriunde.'), dict(
				green=(_('Instalează'), lambda: self.cere('instaleaza')))
		detalii = [_('Rețeaua de acasă se vede de la distanță: %s') % (_('Da') + ' (' + s['retea'] + ')' if s['retea'] else _('Nu'))]
		if s['retea']:
			detalii.append(_('De făcut o singură dată: în contul tău Tailscale aprobă și rețeaua acestui receptor (subnet routes).'))
		if s['legatura']:
			detalii.append(s['legatura'])
		oprire, pornire = (_('Oprește'), lambda: self.cere('opreste')), (_('Pornește'), lambda: self.cere('porneste'))
		taste = dict(green=oprire if s['pornit'] else pornire, yellow=(_('Rețeaua de acasă'), lambda: self.cere('retea')))
		if s['pornit'] and s['stare'] == 'NeedsLogin' and not s['legatura']:
			# after a restart before the login was finished, or when the account asks for a new login
			taste.update(green=(_('Leagă contul'), pornire[1]), red=oprire)
		return '\n\n'.join(detalii), s['legatura'], _('Cât e oprit nu ocupă memorie. Contul rămâne legat și după oprire.'), taste
