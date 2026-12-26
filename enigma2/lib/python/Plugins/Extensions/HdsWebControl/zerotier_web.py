# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""/zerotier, the pair of Menu > Network & Internet > ZeroTier (Screens/HdsZeroTier.py)."""
import builtins


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


def rute(baza, resource):
	from Components import HdsZeroTier as Z
	from .retea_privata_web import rute as comune
	return comune(baza, resource, 'zerotier', Z, ('instaleaza', 'porneste', 'opreste', 'retea', 'paraseste'), continut)


def continut(stil, config_pagina):
	from .retea_privata_web import pagina_html
	texte = dict(eticheta=_('ID-ul rețelei ZeroTier (16 caractere)'), intra=_('Intră în rețea'), paraseste=_('Părăsește rețeaua'),
		aparat=_('Aparatul (receptorul): %s'), nume=_('Rețeaua: %s'),
		ajutor=_('Cât e oprit nu ocupă memorie. Rețeaua și aparatul rămân aceleași și după oprire.'))
	corp = '''<form id="forma" hidden><label id="eticheta" for="retea"></label><br><input id="retea" size="20" maxlength="24" autocomplete="off" spellcheck="false">
	<button id="intra"></button><button id="paraseste" type="button"></button></form><p id="nume"></p><p id="aparat"></p>'''
	script = '''let scris=false;$('retea').oninput=()=>scris=true;$('paraseste').onclick=()=>{scris=false;cere('paraseste');};
	$('forma').onsubmit=e=>{e.preventDefault();cere('retea',$('retea').value).then(()=>scris=false);};
	function arata(s){$('forma').hidden=!s.instalat;if(!scris)$('retea').value=s.retea;$('paraseste').hidden=!s.retea;
	$('nume').textContent=s.nume?TXT.nume.replace('%s',s.nume):'';$('aparat').textContent=s.receptor?TXT.aparat.replace('%s',s.receptor):'';}'''
	return pagina_html(stil, config_pagina, 'zerotier', 'ZeroTier', texte, corp, script)
