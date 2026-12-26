# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""/tailscale, the pair of Menu > Network & Internet > Tailscale (Screens/HdsTailscale.py)."""
import builtins


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


def rute(baza, resource):
	from Components import HdsTailscale as T
	from .retea_privata_web import rute as comune
	return comune(baza, resource, 'tailscale', T, ('instaleaza', 'porneste', 'opreste', 'retea'), continut)


def continut(stil, config_pagina):
	from .retea_privata_web import pagina_html
	texte = dict(da=_('Da'), nu=_('Nu'), eticheta=_('Rețeaua de acasă se vede de la distanță: %s') % '',
		aproba=_('De făcut o singură dată: în contul tău Tailscale aprobă și rețeaua acestui receptor (subnet routes).'),
		deschide=_('Intră în contul Tailscale'), leaga=_('Leagă contul'), ajutor=_('Cât e oprit nu ocupă memorie. Contul rămâne legat și după oprire.'))
	corp = '''<p id="cont" hidden><a id="deschide" target="_blank" rel="noopener"></a></p>
	<p id="acasa" hidden><span id="eticheta"></span> <button id="retea"></button></p><p id="fara" hidden><button id="leaga"></button></p><p id="aproba" hidden></p>'''
	script = '''$('retea').onclick=()=>cere('retea');$('leaga').onclick=()=>cere('porneste');
	function arata(s){$('cont').hidden=!s.legatura;$('fara').hidden=!(s.pornit&&s.stare==='NeedsLogin'&&!s.legatura);$('deschide').href=s.legatura||'#';$('acasa').hidden=!s.instalat;
	$('retea').textContent=s.retea?TXT.da+' ('+s.retea+')':TXT.nu;$('aproba').hidden=!s.retea;}'''
	return pagina_html(stil, config_pagina, 'tailscale', 'Tailscale', texte, corp, script)
