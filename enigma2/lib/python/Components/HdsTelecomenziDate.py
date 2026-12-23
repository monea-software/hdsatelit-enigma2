# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Data for the "Remote Controls" utility (Screens/HdsTelecomenzi.py). Only in HDSatelit image.

No imports from enigma2, to be testable on PC (tests/test_telecomenzi.py). Here are:
- receiver remote buttons (Amiko Viper 4K V20): label, Linux code, NEC command, HiSilicon KeyId; codes are
  numbers, not KEYIDS[...], so the module doesn't depend on keyids.py (where 227 and 438 are just being added);
- association file /etc/enigma2/hds-telecomenzi.json: read that throws nothing (a broken file is moved
  aside as .stricat and started from zero), atomic write (.nou file + os.replace);
- association rules (steps, collisions, "hold 2 seconds = Skip"), as pure state, without screen;
- key test, IR signal counter (only sign, not code), exports for applications and other modules.

Right arrow (KEY_RIGHT, NEC command 0x41) is in the table like all others: in one capture it was missing only
because it wasn't pressed; the key works.
"""
import json
import os
import time
import glob
import re
import threading


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: labels and messages below are
	translated upon use, in screen and web page (_())."""
	return text

VERSIUNE_FISIER = 1
TITLU_COMENZI_VIRTUALE = N_('Comenzi virtuale')
CALE_ASOCIERI = '/etc/enigma2/hds-telecomenzi.json'
CALE_IR = '/etc/enigma2/hds-ir-asocieri.txt'

# name of the receiver remote input device (EVIOCGNAME on /dev/input/event0)
NATIV = 'dreambox advanced remote control (native)'
# receiver's own devices are never association sources (its remote, front panel)
PREFIX_PROPRIU = 'dreambox '
CLIENT_VIPER = 0xCD02            # NEC client code of Viper remote (address bytes 0x02, 0xCD)

# types of a key event (eRCKey::flags)
APASAT, ELIBERAT, TINUT, LUNG, ASCII = 0, 1, 2, 3, 4
DOAR_SCAN = -1
FELURI = {APASAT: N_('apăsat'), ELIBERAT: N_('eliberat'), TINUT: N_('ținut'), LUNG: N_('apăsare lungă'),
	ASCII: N_('caracter')}

# capture modes from C++ (eRCMapper::setCapture) and stop reasons (captureEnded)
CAPTURA_OPRITA, CAPTURA_TOT, CAPTURA_ALTELE, CAPTURA_ASCULTA = 0, 1, 2, 3
OPRIRE_CERUTA, OPRIRE_FARA_TASTE, OPRIRE_TERMEN, OPRIRE_TASTE_IESIRE, OPRIRE_TINUTA, OPRIRE_SEMN_VIATA = 0, 1, 2, 3, 4, 5

# timeouts (seconds); those from C++ are set by the screen when starting capture
TERMEN_FARA_TASTE = 30
TERMEN_TOTAL_CITITOR = 120       # “Key test” and reader: 2 minutes total (revision, P2)
TERMEN_TOTAL_ASOCIERE = 600      # pairing does not stop the receiver remote, so it may take longer
TERMEN_SEMN_VIATA = 20           # screen sends signal at 5 s; without it, C++ stops capture
TINERE_SARI_MS = 2000            # at pairing: any key held 2 s on new remote = Skip (revision, P10)
TINERE_IESIRE_MS = 3000          # at reader and test: any key held 3 s = exit (in C++)

NUMAR_ISTORIC = 9                # reader history rows (9 x 34 px fit above the help row)
MAX_TELECOMENZI = 32
MAX_TASTE = 512
MAX_NUME = 48

# (id, label, Linux code, Linux name, NEC command), in order from the remote, top to bottom.
# Labels in lowercase are translated (_()); uppercase ones are written as such on the remote.
BUTOANE_VIPER = (
	('power', 'POWER', 116, 'KEY_POWER', 0x0C),
	('mute', 'MUTE', 113, 'KEY_MUTE', 0x02),
	('ecran1', N_('ecran 1'), 373, 'KEY_MODE', 0x31),
	('ecran2', N_('ecran 2'), 227, 'KEY_SWITCHVIDEOMODE', 0x32),
	('ecran3', N_('ecran 3'), 438, 'KEY_CONTEXT_MENU', 0x33),
	('1', '1', 2, 'KEY_1', 0x06),
	('2', '2', 3, 'KEY_2', 0x60),
	('3', '3', 4, 'KEY_3', 0x61),
	('4', '4', 5, 'KEY_4', 0x62),
	('5', '5', 6, 'KEY_5', 0x63),
	('6', '6', 7, 'KEY_6', 0x64),
	('7', '7', 8, 'KEY_7', 0x65),
	('8', '8', 9, 'KEY_8', 0x66),
	('9', '9', 10, 'KEY_9', 0x09),
	('anterior', '<', 412, 'KEY_PREVIOUS', 0x01),
	('0', '0', 11, 'KEY_0', 0x05),
	('urmator', '>', 407, 'KEY_NEXT', 0x43),
	('epg', 'EPG', 365, 'KEY_EPG', 0x44),
	('info', 'INFO', 358, 'KEY_INFO', 0x4C),
	('sus', N_('sus'), 103, 'KEY_UP', 0x55),
	('stanga', N_('stânga'), 105, 'KEY_LEFT', 0x03),
	('ok', 'OK', 352, 'KEY_OK', 0x1A),
	('dreapta', N_('dreapta'), 106, 'KEY_RIGHT', 0x41),
	('jos', N_('jos'), 108, 'KEY_DOWN', 0x5B),
	('menu', 'MENU', 139, 'KEY_MENU', 0x46),
	('exit', 'EXIT', 174, 'KEY_EXIT', 0x42),
	('audio', 'AUDIO', 392, 'KEY_AUDIO', 0x50),
	('ttx', 'TTX', 388, 'KEY_TEXT', 0x11),
	('subt', 'SUBT', 370, 'KEY_SUBTITLE', 0x00),
	('volplus', 'VOL+', 115, 'KEY_VOLUMEUP', 0x0A),
	('volminus', 'VOL-', 114, 'KEY_VOLUMEDOWN', 0x40),
	('chplus', 'CH+', 402, 'KEY_CHANNELUP', 0x1C),
	('chminus', 'CH-', 403, 'KEY_CHANNELDOWN', 0x18),
	('rosu', N_('roșu'), 398, 'KEY_RED', 0x14),
	('verde', N_('verde'), 399, 'KEY_GREEN', 0x10),
	('galben', N_('galben'), 400, 'KEY_YELLOW', 0x52),
	('albastru', N_('albastru'), 401, 'KEY_BLUE', 0x56),
	('emc', 'EMC', 393, 'KEY_VIDEO', 0x4B),
	('portal', 'Portal', 150, 'KEY_WWW', 0x47),
	('mplay', 'Mplay', 395, 'KEY_LIST', 0x15),
	('timer', 'Timer', 359, 'KEY_TIME', 0x45),
	('salt_inapoi', N_('salt înapoi'), 165, 'KEY_PREVIOUSSONG', 0x4D),
	('derulare_inapoi', N_('derulare înapoi'), 168, 'KEY_REWIND', 0x67),
	('derulare_inainte', N_('derulare înainte'), 208, 'KEY_FASTFORWARD', 0x68),
	('salt_inainte', N_('salt înainte'), 163, 'KEY_NEXTSONG', 0x69),
	('pauza', N_('pauză'), 119, 'KEY_PAUSE', 0x0B),
	('stop', N_('stop'), 128, 'KEY_STOP', 0x5D),
	('redare', N_('redare'), 207, 'KEY_PLAY', 0x59),
	('inregistrare', N_('înregistrare'), 167, 'KEY_RECORD', 0x51),
	('tv', 'TV', 377, 'KEY_TV', 0x04),
	('help', 'HELP', 138, 'KEY_HELP', 0x4A),
	('fav', 'FAV', 364, 'KEY_FAVORITES', 0x13),
	('radio', 'Radio', 385, 'KEY_RADIO', 0x54),
)

DUPA_ID = dict((b[0], b) for b in BUTOANE_VIPER)
DUPA_COD = dict((b[2], b) for b in BUTOANE_VIPER)
CODURI_VIPER = frozenset(DUPA_COD)
NUMAR_BUTOANE = len(BUTOANE_VIPER)

# pairing step order: most used first (project, 2.4)
ORDINE_DE_BAZA = ('power', 'ok', 'sus', 'jos', 'stanga', 'dreapta', 'exit', 'menu')
# buttons that always lead to the menu, thus to Remotes: unmapped keys of a remote stop only
# after it has all of them (including MENU)
BUTOANE_NAVIGARE = ('ok', 'sus', 'jos', 'stanga', 'dreapta', 'exit', 'menu')
ORDINE_ASOCIERE = ORDINE_DE_BAZA + (
	'volplus', 'volminus', 'chplus', 'chminus', 'mute',
	'1', '2', '3', '4', '5', '6', '7', '8', '9', '0',
	'rosu', 'verde', 'galben', 'albastru', 'info', 'epg',
)
ORDINE_ASOCIERE = ORDINE_ASOCIERE + tuple(b[0] for b in BUTOANE_VIPER if b[0] not in ORDINE_ASOCIERE)
INDEX_MENU = ORDINE_ASOCIERE.index('menu')

# Linux name of some keyboard keys, for the reader (the rest are provided by keyids.py in the screen)
NUME_TASTE_EXTRA = {
	1: 'KEY_ESC', 14: 'KEY_BACKSPACE', 15: 'KEY_TAB', 28: 'KEY_ENTER', 57: 'KEY_SPACE',
	102: 'KEY_HOME', 104: 'KEY_PAGEUP', 107: 'KEY_END', 109: 'KEY_PAGEDOWN', 110: 'KEY_INSERT', 111: 'KEY_DELETE',
	142: 'KEY_SLEEP', 158: 'KEY_BACK', 159: 'KEY_FORWARD', 164: 'KEY_PLAYPAUSE', 166: 'KEY_STOPCD',
	172: 'KEY_HOMEPAGE', 353: 'KEY_SELECT', 369: 'KEY_PVR', 381: 'KEY_SAT', 510: 'KEY_ASCII',
}


def jurnal(text):
	print('[HdsTelecomenzi] %s' % text)


# ------------------------------------------------------------------ codes

def keyid_viper(comanda):
	"""HiSilicon KeyId (32-bit, first byte transmitted low) of a NEC Viper command: 0x<~cmd><cmd>CD02."""
	c = comanda & 0xFF
	return ((~c & 0xFF) << 24) | (c << 16) | CLIENT_VIPER


def nec_msb(comanda):
	"""Same sequence read in bit order from the wire (LIRC, IRremoteESP8266 format). Calculated, not captured."""
	octeti = (0x02, 0xCD, comanda & 0xFF, ~comanda & 0xFF)
	v = 0
	for o in octeti:
		r = 0
		for i in range(8):
			if o & (1 << i):
				r |= 1 << (7 - i)
		v = (v << 8) | r
	return v


def e_viper_ir(keyid):
	"""Exact equality of the lower 16 bits with 0xCD02 (revision, P11): the mask in showiframe, (k & cc) == cc,
	would mistake a NEC remote with address 0x02 (0xFD02) for a Viper."""
	return (keyid & 0xFFFF) == CLIENT_VIPER


def difera_un_bit(a, b):
	"""RC5 and RC6 change a bit on each new press of the same button (revision, P12). Its position in the driver
	KeyId is unproven, which is why the button is requested twice during pairing: if the two codes differ
	by exactly one bit, both are kept."""
	x = (a ^ b) & 0xFFFFFFFFFFFFFFFF
	return x != 0 and (x & (x - 1)) == 0


def e_dispozitiv_propriu(nume):
	return isinstance(nume, str) and nume.startswith(PREFIX_PROPRIU)


class ProfilTelecomanda(object):
	"""Local description; missing list does not mean a Viper remote."""
	def __init__(self, model, butoane=(), dispozitive=(), viper=False, descriere=''):
		self.model = model
		self.butoane = tuple(butoane)
		self.dupa_cod = dict((b[2], b) for b in self.butoane)
		self.dupa_id = dict((b[0], b) for b in self.butoane)
		self.dispozitive = frozenset((NATIV,) + tuple(dispozitive))
		self.viper = viper
		self.descriere = descriere

	def propriu(self, nume):
		return nume in self.dispozitive

	def buton(self, ev):
		cod = ev['tinta'] if ev['tinta'] >= 0 else (ev['cod'] if self.propriu(ev['dispozitiv']) else -1)
		if self.butoane:
			return self.dupa_cod.get(cod)
		# Only known Linux codes; we do not invent physical keys or IR commands.
		if cod in DUPA_COD:
			b = DUPA_COD[cod]
			return (b[0], b[3], cod, b[3], None)
		nume = NUME_TASTE_EXTRA.get(cod)
		return ('key%d' % cod, nume, cod, nume, None) if nume else None


def _text_local(cale):
	try:
		with open(cale, 'r', encoding='utf-8', errors='replace') as f:
			return f.read(8192)
	except (OSError, IOError):
		return ''


# Receivers with the remote on rc-core (hisiir/input0): GigaBlue UHD TRIO 4K and TRIO 4K PRO (hisi-ir.ko identical in
# gbtrio4k-hiko-20230224 and gbtrio4kpro-hiko-20240301, md5 73a1f050; GBT0112A)
MODELE_HISIIR = ('gbtrio4k', 'gbtrio4kpro')
_PROFIL_LACAT = threading.Lock()
_PROFIL_CITIRE = None


def profil_receptor(model=None, director=None, radacina=''):
	"""Isolated read; the slow result remains tied to the initial request."""
	if threading.current_thread() is not threading.main_thread():
		return _profil_receptor(model, director, radacina)
	profil = ProfilTelecomanda(model or 'unknown', dispozitive=(('hisiir', 'hisiir/input0')
		if model in MODELE_HISIIR else ()))
	profil._cerere = (model, director, radacina)
	profil._citire = None
	_profil_cere(profil)
	citire = profil._citire
	if citire is not None:
		citire['gata'].wait(0.2)
	return profil_actual(profil)


def _profil_cere(profil):
	global _PROFIL_CITIRE
	with _PROFIL_LACAT:
		citire = _PROFIL_CITIRE
		if citire is None or citire['gata'].is_set():
			citire = {'cheie': profil._cerere, 'gata': threading.Event(), 'profil': None}
			_PROFIL_CITIRE = citire
			def incarca():
				try:
					citire['profil'] = _profil_receptor(*citire['cheie'])
				except Exception:
					# A failed read remains a limited test, it does not stop the interface.
					pass
				finally:
					citire['gata'].set()
			threading.Thread(target=incarca, name='HdsProfilTelecomanda', daemon=True).start()
		if citire['cheie'] == profil._cerere:
			profil._citire = citire


def profil_actual(profil):
	"""Fetch only on the main thread; do not modify objects of a closed session."""
	if threading.current_thread() is not threading.main_thread() or not hasattr(profil, '_cerere'):
		return profil
	if profil._citire is None:
		_profil_cere(profil)
	citire = profil._citire
	if citire is not None and citire['gata'].is_set():
		return citire['profil'] or ProfilTelecomanda(profil.model, dispozitive=profil.dispozitive)
	return profil


def _profil_receptor(model=None, director=None, radacina=''):
	"""Own model and related description from the image; without a profile, limited test."""
	if model is None:
		try:
			from Tools.HardwareInfo import getModelName
			model = getModelName()
		except Exception:
			model = 'unknown'
	try:
		from Components.HdsBoxInfoModele import MODELE
		cap = MODELE.get(model, {})
	except ImportError:
		cap = {}
	dispozitive = set()
	for cale in glob.glob(os.path.join(radacina or '/', 'sys/class/rc/rc*/input*/name')):
		nume = _text_local(cale).strip()
		if nume:
			dispozitive.add(nume)
	# Proven name of the Trio rc-core driver, not a USB keyboard name.
	if model in MODELE_HISIIR:
		dispozitive.update(('hisiir', 'hisiir/input0'))
	viper = model in ('viper4k', 'viper4kv20')
	if viper:
		return ProfilTelecomanda(model, BUTOANE_VIPER, dispozitive, True, 'telecomanda-viper.json')
	rcname = cap.get('rcname', '')
	butoane = []
	cale = ''
	if re.fullmatch(r'[a-zA-Z0-9_-]+', rcname):
		if director is None:
			director = '/usr/share/enigma2'
		cale = os.path.join(director, 'telecomanda-%s.json' % rcname)
		try:
			with open(cale, 'rb') as f:
				date = json.loads(f.read(512 * 1024).decode('utf-8'))
			iduri, coduri = set(), set()
			for b in date['butoane']:
				ident, cod, nume = b['id'], b['cod'], b['nume']
				if (not isinstance(ident, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,48}', ident)
						or type(cod) is not int or not 0 < cod <= 767 or cod in coduri or ident in iduri
						or not isinstance(nume, str) or not re.fullmatch(r'KEY_[A-Z0-9_]+', nume)
						or not isinstance(b['eticheta'], str) or not 0 < len(b['eticheta']) <= 48):
					raise ValueError('profil')
				butoane.append((ident, b['eticheta'], cod, nume, None))
				iduri.add(ident)
				coduri.add(cod)
			if not 0 < len(butoane) <= MAX_TASTE:
				raise ValueError('profil')
		except (OSError, ValueError, TypeError, KeyError):
			butoane = []
	return ProfilTelecomanda(model, butoane, dispozitive, descriere=cale if butoane else '')


def text_proba(proba, _):
	if proba.gata():
		return _('Toate butoanele merg.')
	if proba.profil.butoane:
		return _('%d din %d de butoane verificate') % (len(proba.verificate), len(proba.profil.butoane))
	return _('Taste cunoscute verificate: %d') % len(proba.verificate)


def detalii_profil(profil, _):
	if profil.butoane:
		return []
	return [_('Lipsește profilul complet al telecomenzii pentru acest model. Verificăm numai tastele cunoscute primite; proba nu poate confirma toate butoanele.')]


def _intreruperi_ir(radacina):
	"""Count CPU columns only. A shared IRQ cannot identify the IR sensor."""
	rows = _text_local(os.path.join(radacina or '/', 'proc/interrupts')).splitlines()
	if not rows or not re.fullmatch(r'(?:\s*CPU\d+)+\s*', rows[0]):
		return None
	cpus = len(rows[0].split())
	for row in rows[1:]:
		fields = row.split()
		if len(fields) <= cpus + 1 or fields[-1] != 'ir_std' or ',' in row:
			continue
		counts = fields[1:1 + cpus]
		if all(n.isdecimal() for n in counts):
			return sum(map(int, counts))
	return None


def citeste_ir(cale=None, radacina=''):
	"""rc-core metadata and optional driver counters; never /dev/input or LIRC."""
	if cale is not None:
		return _text_local(cale)
	contoare, protocoale = {}, set()
	for rc in sorted(glob.glob(os.path.join(radacina or '/', 'sys/class/rc/rc*'))):
		p = _text_local(os.path.join(rc, 'protocols'))
		protocoale.update(re.findall(r'\[([a-zA-Z0-9_-]+)\]', p))
		# rc-core does not guarantee statistics. We accept only counters explicitly
		# named by the driver; available protocols do not prove signal reception.
		for rand in _text_local(os.path.join(rc, 'statistics')).splitlines():
			m = re.fullmatch(r'\s*(unknown_frames|rx_frames)\s*[:=]\s*(\d+)\s*', rand)
			if m:
				fel = 'straine' if m[1] == 'unknown_frames' else 'cadre'
				cheie = rc
				if cheie not in contoare or fel == 'straine':
					contoare[cheie] = (int(m[2]), fel)
	legacy = '/proc/hisi/msp/ir'
	text = _text_local(os.path.join(radacina or '/', legacy.lstrip('/')))
	ok = ContorIR.citeste_ok(text)
	if ok is not None:
		# The same driver can expose both surfaces. We do not duplicate the signal.
		contoare = {legacy: (ok, 'faze')}
	date = {'contoare': contoare, 'protocoale': sorted(protocoale)}
	if not contoare:
		date['irq'] = _intreruperi_ir(radacina)
	return date


def detalii_ir(profil, contor, _):
	randuri = []
	if not profil.viper:
		if contor is not None and contor.protocoale:
			randuri.append(_('IR rc-core: %s') % ', '.join(contor.protocoale))
		else:
			randuri.append(_('Protocolul și adresa IR nu sunt confirmate pentru acest model.'))
	if contor is not None and contor.disponibil is None:
		randuri.append(_('Se verifică dacă există un contor IR disponibil.'))
	elif contor is not None and contor.activitate is not None:
		randuri.append(_('Activitate senzor IR (întreruperi): %d') % contor.activitate)
	elif contor is None or not contor.disponibil:
		randuri.append(_('Nu există un contor IR disponibil; semnalele străine nu pot fi numărate.'))
	return randuri


def nume_tasta(cod, keyids=None):
	b = DUPA_COD.get(cod)
	if b is not None:
		return b[3]
	if cod in NUME_TASTE_EXTRA:
		return NUME_TASTE_EXTRA[cod]
	if keyids:
		for k, v in keyids.items():
			if v == cod:
				return k
	return ''


def eticheta(cod):
	b = DUPA_COD.get(cod)
	return b[1] if b is not None else ''


def text_cod(cod, keyids=None):
	"""„352 (0x160) KEY_OK”."""
	n = nume_tasta(cod, keyids)
	return ('%d (0x%X) %s' % (cod, cod, n)).rstrip()


# ------------------------------------------------------------------ mapping file

def date_goale():
	return {'versiune': VERSIUNE_FISIER, 'codViperImplicit': True, 'telecomenzi': []}


def _intreg(v):
	"""Source code from JSON: “28” or “0x1C” (dictionary keys) or 28."""
	if isinstance(v, bool):
		raise ValueError('bool')
	if isinstance(v, int):
		return v
	if isinstance(v, str):
		s = v.strip().lower()
		return int(s, 16) if s.startswith('0x') else int(s)
	raise ValueError('tip')


def _curata_telecomanda(t, iduri):
	if not isinstance(t, dict):
		return None
	fel = t.get('fel')
	if fel not in ('usb', 'ir'):
		return None
	nume = t.get('nume')
	if not isinstance(nume, str) or not nume.strip():
		nume = str(t.get('dispozitiv') or t.get('protocol') or 'telecomandă')
	nume = nume.strip()[:MAX_NUME]
	r = {'id': '', 'nume': nume, 'fel': fel, 'activa': t.get('activa') is not False}
	if fel == 'usb':
		disp = t.get('dispozitiv')
		if not isinstance(disp, str) or not disp or e_dispozitiv_propriu(disp) or len(disp) > 255:
			return None
		r['dispozitiv'] = disp
		r['neasociate'] = 'opresc' if t.get('neasociate') == 'opresc' else 'trec'
		limita = 0x2FF
	else:
		prot = t.get('protocol')
		if not isinstance(prot, str) or not prot or len(prot) > 64:
			return None
		r['protocol'] = prot
		limita = 0xFFFFFFFFFFFFFFFF
	taste = {}
	sursa = t.get('taste')
	if isinstance(sursa, dict):
		for k, v in sursa.items():
			try:
				cod = _intreg(k)
				tinta = _intreg(v)
			except (ValueError, TypeError):
				continue
			if not 0 < cod <= limita or tinta not in CODURI_VIPER:
				continue
			if fel == 'ir' and e_viper_ir(cod):
				continue
			if len(taste) >= MAX_TASTE:
				break
			taste[cod] = tinta
	r['taste'] = taste
	ident = t.get('id')
	if not isinstance(ident, str) or not ident or ident in iduri or len(ident) > 32:
		ident = id_nou(fel, iduri)
	r['id'] = ident
	iduri.add(ident)
	return r


def id_nou(fel, iduri):
	i = 1
	while '%s-%d' % (fel, i) in iduri:
		i += 1
	return '%s-%d' % (fel, i)


def curata(brut):
	"""Data from JSON, verified: what is not understood is set aside, nothing is discarded."""
	d = date_goale()
	if not isinstance(brut, dict):
		return d
	d['codViperImplicit'] = brut.get('codViperImplicit') is not False
	iduri = set()
	lista = brut.get('telecomenzi')
	if isinstance(lista, list):
		for t in lista:
			r = _curata_telecomanda(t, iduri)
			if r is not None and len(d['telecomenzi']) < MAX_TELECOMENZI:
				d['telecomenzi'].append(r)
	return d


# Messages about the mapping file, as templates: the module does not translate (does not have enigma2); the screen
# passes them through _() and only then inserts the name or reason. Their list enters the texts to be translated (code-tools/texte_po.py).
FISIER_NECITIT = N_('fișierul de asocieri nu se poate citi (%s)')
FISIER_DEOPARTE = N_('fișierul de asocieri e stricat; l-am pus deoparte ca %s.stricat')
FISIER_IGNORAT = N_('fișierul de asocieri e stricat; îl ignor')
MESAJE_FISIER = (FISIER_NECITIT, FISIER_DEOPARTE, FISIER_IGNORAT)


def text_mesaj(sablon, argument, traducere=None):
	"""Message ready to show: the template (translated, if `traducere` is given) with the argument inserted; '' if not a message."""
	if not sablon:
		return ''
	text = traducere(sablon) if traducere is not None else sablon
	return text % argument if argument is not None else text


def incarca_cu_sablon(cale=CALE_ASOCIERI):
	"""(date, template, argument). Missing file = empty data, no message (template ''). Corrupted file = moved aside as
	.corrupted, empty data and a single info row; receiver remote control works anyway. The template is one of
	MESAJE_FISIER, untranslated; the argument (file name or reason) is inserted after translation."""
	try:
		with open(cale, 'rb') as f:
			brut = f.read(1024 * 1024 + 1)
	except FileNotFoundError:
		return date_goale(), '', None
	except OSError as e:
		return date_goale(), FISIER_NECITIT, str(e.strerror or e)
	try:
		if len(brut) > 1024 * 1024:
			raise ValueError('prea mare')
		obiect = json.loads(brut.decode('utf-8'))
		if not isinstance(obiect, dict) or not isinstance(obiect.get('telecomenzi', []), list):
			raise ValueError('forma')
	except (ValueError, UnicodeDecodeError):
		try:
			os.replace(cale, cale + '.stricat')
		except OSError:
			return date_goale(), FISIER_IGNORAT, None
		return date_goale(), FISIER_DEOPARTE, os.path.basename(cale)
	return curata(obiect), '', None


def incarca(cale=CALE_ASOCIERI):
	"""(date, message): like incarca_cu_sablon, with the message in Romanian, for log and for boot."""
	date, sablon, argument = incarca_cu_sablon(cale)
	return date, text_mesaj(sablon, argument)


def de_scris(date):
	"""File format: codes as strings (JSON has no numeric keys); IR in hex."""
	lista = []
	for t in date['telecomenzi']:
		r = {'id': t['id'], 'nume': t['nume'], 'fel': t['fel'], 'activa': bool(t['activa'])}
		if t['fel'] == 'usb':
			r['dispozitiv'] = t['dispozitiv']
			r['neasociate'] = t.get('neasociate', 'trec')
			r['taste'] = dict((str(k), v) for k, v in sorted(t['taste'].items()))
		else:
			r['protocol'] = t['protocol']
			r['taste'] = dict(('0x%X' % k, v) for k, v in sorted(t['taste'].items()))
		lista.append(r)
	return {'versiune': VERSIUNE_FISIER, 'codViperImplicit': bool(date.get('codViperImplicit', True)), 'telecomenzi': lista}


def salveaza(date, cale=CALE_ASOCIERI):
	"""Atomic write: .new file, fsync, os.replace. Returns '' or error text (does not throw)."""
	nou = cale + '.nou'
	try:
		text = json.dumps(de_scris(date), ensure_ascii=False, indent=1, sort_keys=True)
		with open(nou, 'wb') as f:
			f.write(text.encode('utf-8'))
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except (OSError, TypeError, ValueError) as e:
		try:
			os.unlink(nou)
		except OSError:
			pass
		return getattr(e, 'strerror', None) or str(e)
	return ''


# ------------------------------------------------------------------ working with mappings

def gaseste(date, ident):
	for t in date['telecomenzi']:
		if t['id'] == ident:
			return t
	return None


def gaseste_dispozitiv(date, dispozitiv):
	for t in date['telecomenzi']:
		if t['fel'] == 'usb' and t['dispozitiv'] == dispozitiv:
			return t
	return None


def adauga_usb(date, dispozitiv, nume=None):
	"""A new USB remote (or the existing one for the same device). Returns None if not possible."""
	if not isinstance(dispozitiv, str) or not dispozitiv or e_dispozitiv_propriu(dispozitiv):
		return None
	t = gaseste_dispozitiv(date, dispozitiv)
	if t is not None:
		return t
	if len(date['telecomenzi']) >= MAX_TELECOMENZI:
		return None
	iduri = set(x['id'] for x in date['telecomenzi'])
	nume = (nume or dispozitiv).strip()[:MAX_NUME] or dispozitiv[:MAX_NUME]
	# a keyboard lets unmapped keys pass; a remote control stops them, so an unknown button doesn't do something
	# unexpected (project, 6), but only after OK, arrows, EXIT and MENU (opreste_neasociate)
	neasociate = 'trec' if 'keyboard' in dispozitiv.lower() else 'opresc'
	t = {'id': id_nou('usb', iduri), 'nume': nume, 'fel': 'usb', 'dispozitiv': dispozitiv, 'activa': True,
		'neasociate': neasociate, 'taste': {}}
	date['telecomenzi'].append(t)
	return t


def sursa_pentru(t, cod_tinta):
	"""Source codes of a remote control that give the Viper `cod_tinta` button."""
	return sorted(k for k, v in t['taste'].items() if v == cod_tinta)


def asociaza(date, ident, cod_sursa, cod_tinta, muta=False):
	"""Sets cod_sursa -> cod_tinta on remote control `ident`. Returns (status, detail):
	('ok', None); ('used', cod_tinta_vechi) if the same code is already assigned to another button on the same remote and
	move=False; ('other', (ident_alt, cod_tinta_vechi)) if an IR code is already assigned to another remote and move=False;
	('refused', reason) for what cannot be mapped."""
	t = gaseste(date, ident)
	if t is None:
		return 'refuzat', 'telecomanda nu există'
	if cod_tinta not in CODURI_VIPER:
		return 'refuzat', 'butonul nu e pe telecomanda receptorului'
	if not isinstance(cod_sursa, int) or cod_sursa <= 0:
		return 'refuzat', 'cod greșit'
	if t['fel'] == 'ir' and e_viper_ir(cod_sursa):
		return 'refuzat', 'codul telecomenzii receptorului'
	if t['fel'] == 'usb' and cod_sursa > 0x2FF:
		return 'refuzat', 'cod greșit'
	vechi = t['taste'].get(cod_sursa)
	if vechi is not None and vechi != cod_tinta and not muta:
		return 'folosit', vechi
	if t['fel'] == 'ir':
		for alt in date['telecomenzi']:
			if alt is not t and alt['fel'] == 'ir' and cod_sursa in alt['taste']:
				if not muta:
					return 'alta', (alt['id'], alt['taste'][cod_sursa])
				del alt['taste'][cod_sursa]
	if len(t['taste']) >= MAX_TASTE and cod_sursa not in t['taste']:
		return 'refuzat', 'prea multe taste'
	t['taste'][cod_sursa] = cod_tinta
	return 'ok', None


def sterge_buton(date, ident, cod_tinta):
	"""Removes all source codes that give the Viper `cod_tinta` button (resetting a button, "Back")."""
	t = gaseste(date, ident)
	if t is None:
		return 0
	coduri = sursa_pentru(t, cod_tinta)
	for k in coduri:
		del t['taste'][k]
	return len(coduri)


def sterge_tasta(date, ident, cod_sursa):
	t = gaseste(date, ident)
	if t is None or cod_sursa not in t['taste']:
		return False
	del t['taste'][cod_sursa]
	return True


def sterge_telecomanda(date, ident):
	n = len(date['telecomenzi'])
	date['telecomenzi'] = [t for t in date['telecomenzi'] if t['id'] != ident]
	return len(date['telecomenzi']) != n


def sterge_tot(date):
	date['telecomenzi'] = []


def redenumeste(date, ident, nume):
	t = gaseste(date, ident)
	if t is None or not isinstance(nume, str) or not nume.strip():
		return False
	t['nume'] = nume.strip()[:MAX_NUME]
	return True


def comuta_activa(date, ident):
	t = gaseste(date, ident)
	if t is None:
		return None
	t['activa'] = not t['activa']
	return t['activa']


def comuta_neasociate(date, ident):
	t = gaseste(date, ident)
	if t is None or t['fel'] != 'usb':
		return None
	t['neasociate'] = 'trec' if t.get('neasociate') == 'opresc' else 'opresc'
	return t['neasociate']


def navigare_completa(t):
	"""Does it have all navigation buttons paired (OK, arrows, EXIT and MENU)?"""
	facute = set(DUPA_COD[v][0] for v in t['taste'].values() if v in DUPA_COD)
	return all(i in facute for i in BUTOANE_NAVIGARE)


def opreste_neasociate(t):
	"""Unmapped keys of a USB remote stop only when it has all navigation buttons paired, including MENU. Until then
	they pass, so OK (KEY_ENTER), arrows, EXIT and MENU work as before pairing: an
	unfinished pairing (a timeout, a crash, “Keep what you paired? Yes” after two steps) or one finished without MENU
	does not leave the user without a remote and without a path to the menu, even after reboot. The “stop” choice
	remains written in the file and works automatically after the last of these buttons."""
	return t['fel'] == 'usb' and t.get('neasociate') == 'opresc' and navigare_completa(t)


def tabel_mapper(date):
	"""What eRCMapper receives: ([(device, code, cod_tinta)], [devices with unmapped keys stopped]). Only
	active USB remotes; IR ones are translated by the library in showiframe."""
	perechi, oprite = [], []
	for t in date['telecomenzi']:
		if t['fel'] != 'usb' or not t['activa']:
			continue
		for k, v in sorted(t['taste'].items()):
			perechi.append((t['dispozitiv'], k, v))
		if opreste_neasociate(t):
			oprite.append(t['dispozitiv'])
	return perechi, oprite


def incarca_in_mapper(mapper, date):
	"""Puts the table into eRCMapper (clear, add, setBlockUnmapped, setDefaultViper). `mapper` is the C++ object or a
	mock in tests."""
	perechi, oprite = tabel_mapper(date)
	mapper.clear()
	for disp, cod, tinta in perechi:
		mapper.add(disp, cod, tinta)
	for disp in oprite:
		mapper.setBlockUnmapped(disp, True)
	mapper.setDefaultViper(bool(date.get('codViperImplicit', True)))
	return len(perechi)


def porneste(cale=CALE_ASOCIERI, mapper=None):
	"""At interface startup (mytest.py): pairings from the file into eRCMapper. A corrupted file is moved aside
	with a single row in the log; the receiver remote works anyway. enigma is imported only here, so the module
	remains testable on PC."""
	if mapper is None:
		from enigma import eRCMapper
		mapper = eRCMapper.getInstance()
	if mapper is None:
		return 0
	date, mesaj = incarca(cale)
	if mesaj:
		jurnal(mesaj)
	n = incarca_in_mapper(mapper, date)
	mapper.apply()
	if n:
		jurnal('%d taste asociate, de pe %d telecomenzi' % (n, len(date['telecomenzi'])))
	return n


def text_ir(date, acum=None, asociere_in_curs=False):
	"""File read by libhdsir.so: rows “protocol<TAB>KeyId<TAB>KeyIdViper” in hex. Viper codes never enter
	(exact equality). The “#pairing <seconds>” row asks the library to stop providing foreign keys for the duration of
	the pairing, with a 5-minute timeout from the written date (revision, P11)."""
	randuri = ['# hds-ir-asocieri, scris de Telecomenzi']
	if asociere_in_curs:
		randuri.append('#asociere %d' % int(acum if acum is not None else time.time()))
	for t in date['telecomenzi']:
		if t['fel'] != 'ir' or not t['activa']:
			continue
		for k, v in sorted(t['taste'].items()):
			b = DUPA_COD.get(v)
			if b is None or e_viper_ir(k):
				continue
			randuri.append('%s\t0x%X\t0x%08X' % (t['protocol'], k, keyid_viper(b[4])))
	return '\n'.join(randuri[:257]) + '\n'


# ------------------------------------------------------------------ exports for applications

def tabel_viper():
	"""Viper buttons with all code forms (for export and web page)."""
	r = []
	for ident, et, cod, nume, cmd in BUTOANE_VIPER:
		r.append({'id': ident, 'eticheta': et, 'cod': cod, 'codHex': '0x%X' % cod, 'nume': nume,
			'necAdresa': '0x02 0xCD', 'necComanda': '0x%02X' % cmd, 'keyId': '0x%08X' % keyid_viper(cmd),
			'necMsb': '0x%08X' % nec_msb(cmd)})
	return r


def tabel_profil(profil=None):
	"""Confirmed profile codes; IR only for the proven Viper profile."""
	if profil is None or profil.viper:
		return tabel_viper()
	return [{'id': b[0], 'eticheta': b[1], 'cod': b[2], 'codHex': '0x%X' % b[2], 'nume': b[3]}
		for b in profil.butoane]


def export_json(date, profil=None):
	corp = {'telecomandaReceptorului': tabel_profil(profil), 'asocieri': de_scris(date)['telecomenzi']}
	if profil is not None:
		corp['profil'] = {'model': profil.model, 'complet': bool(profil.butoane)}
	return json.dumps(corp, ensure_ascii=False, indent=1)


def export_csv(date, profil=None):
	randuri = ['sursa;dispozitiv;cod;cod_hex;nume;tinta;tinta_nume;nec_comanda;keyid']
	for b in tabel_profil(profil):
		randuri.append('%s;%s;%d;%s;%s;%s;%s;%s;%s' % ('telecomanda receptorului', NATIV, b['cod'], b['codHex'],
			b['nume'], b['id'], b['nume'], b.get('necComanda', ''), b.get('keyId', '')))
	for t in date['telecomenzi']:
		disp = t.get('dispozitiv') or t.get('protocol', '')
		for k, v in sorted(t['taste'].items()):
			b = DUPA_COD[v]
			nume = t['nume'].replace(';', ',')
			randuri.append('%s;%s;%d;0x%X;%s;%s;%s;;' % (nume, disp.replace(';', ','), k, k, nume_tasta(k) if t['fel'] == 'usb' else '',
				b[0], b[3]))
	return '\n'.join(randuri) + '\n'


# ------------------------------------------------------------------ web page

MODUL_WEB = 'Plugins.Extensions.HdsWebControl.plugin'


def adresa_pagina_web(modul):
	"""Address of the /remotes page for the row on screen, or '' (revision, P21). `modul` is the web plugin already
	loaded (sys.modules), never imported from here. The address is taken from adresaWeb() of the plugin (IP plus port from
	settings, default 80, without ":80" in address), and the row is shown only if the server is actually listening (`_server_pornit`,
	set by its boot) and if the page exists: the plugin has `ARE_PAGINA_TELECOMENZI = True` along
	with the page."""
	try:
		if modul is None or getattr(modul, 'ARE_PAGINA_TELECOMENZI', False) is not True:
			return ''
		if getattr(modul, '_server_pornit', None) is None:
			return ''
		adresa = modul.adresaWeb()
		if not isinstance(adresa, str) or not adresa.startswith('http://'):
			return ''
		from urllib.parse import urlsplit
		port = urlsplit(adresa).port
		return 'http://hdsatelit.local' + ((':%d' % port) if port and port != 80 else '') + '/remotes'
	except Exception:
		return ''


# ------------------------------------------------------------------ events from C++

def eveniment(t):
	"""Decode a capture event. Linux carries 32-bit scan codes in signed evdev values."""
	try:
		numar, ms, disp, cod, fel, tinta, scan = t
		scan = int(scan)
		if scan != -1 or int(fel) == DOAR_SCAN:
			scan &= 0xffffffff
		return {'numar': int(numar), 'ms': int(ms), 'dispozitiv': str(disp), 'cod': int(cod), 'fel': int(fel),
			'tinta': int(tinta), 'scan': scan}
	except (TypeError, ValueError):
		return None


def detalii_scan(profil, ev, _):
	"""A standalone scan proves neither the transmitter's identity nor a key press."""
	randuri = []
	if ev is not None:
		if ev['fel'] != DOAR_SCAN:
			return randuri
		randuri.extend([_('Dispozitiv: %s') % ev['dispozitiv'], _('Cod brut: 0x%X') % ev['scan']])
		if not profil.propriu(ev['dispozitiv']):
			return randuri
	if profil.model == 'sf8008':
		randuri.append(_('Pe un televizor Samsung, încearcă profilul Octagon „8008 4K”.'))
	else:
		randuri.append(_('Pentru o telecomandă universală, alege profilul exact al receptorului.'))
	return randuri


def ancora_ceas(ev):
	"""(ms on wall clock, ms on C++ monotonic clock) taken at the first key of the reader. The key arrives here directly
	from keyEvent() (rawKey), so the two clocks are read almost at the same time."""
	return int(round(time.time() * 1000)), ev['ms']


def ora_tastei(ev, ancora=None):
	""""22:15:07.123": key time, from a single clock. With `ancora` (ancora_ceas), the time is
	calculated from the monotonic event clock, in whole milliseconds, so two keys have times in the order they arrived, no
	matter how close they are and even across a second boundary. Without anchor, it is the current time, with its milliseconds
	(seconds and milliseconds from the same clock)."""
	if ancora is not None:
		ms = ancora[0] + (ev['ms'] - ancora[1])
	else:
		ms = int(time.time() * 1000)
	secunde, rest = divmod(ms, 1000)
	return time.strftime('%H:%M:%S', time.localtime(secunde)) + '.%03d' % rest


def rand_istoric(ev, ora=None, keyids=None, ancora=None, traduce=None):
	"""“22:15:07.123 Logitech USB Receiver 352 (0x160) KEY_OK pressed”."""
	if ora is None:
		ora = ora_tastei(ev, ancora)
	if ev['fel'] == DOAR_SCAN:
		return '%s  %s  scan 0x%X' % (ora, ev['dispozitiv'][:32], ev['scan'])
	if ev['fel'] == ASCII:
		cod = 'caracter %r' % chr(ev['cod']) if 0 < ev['cod'] < 0x110000 else 'caracter %d' % ev['cod']
	else:
		cod = text_cod(ev['cod'], keyids)
	disp = ev['dispozitiv']
	if disp == NATIV:
		disp = 'telecomanda receptorului'
	scan = '  scan 0x%X' % ev['scan'] if ev['scan'] >= 0 else ''
	fel = FELURI.get(ev['fel'], str(ev['fel']))
	if traduce is not None:
		fel = traduce(fel)
	return '%s  %s  %s  %s%s' % (ora, disp[:32], cod, fel, scan)


class Proba(object):
	"""Keys received directly or via pairing, limited to the model's proven profile."""

	def __init__(self, profil=None):
		self.profil = profil if profil is not None else profil_receptor()
		self.verificate = set()
		self.ultima = None
		self.evenimente = []
		self.ancora = None
		self._in_asteptare = {}

	def actualizeaza_profil(self, profil):
		if profil is self.profil:
			return
		vechi = self.profil
		self.profil = profil
		if hasattr(vechi, '_cerere'):
			self.verificate = set()
			self.ultima = None
		elif profil.butoane:
			self.verificate.intersection_update(profil.dupa_id)
		for ev in self._in_asteptare.values():
			b = profil.buton(ev)
			if b is not None:
				self.verificate.add(b[0])
				self.ultima = b[0]
		self._in_asteptare.clear()

	def primeste(self, ev):
		"""Returns the ID of the Viper button triggered by the event or None."""
		if ev['fel'] != ASCII:
			# Only codes, in the test opened by the user. No typed text.
			print('[HdsTelecomenzi] tasta=%d semn=%d ms=%d' %
				(ev['cod'], ev['fel'], ev['ms']))
		if self.ancora is None:
			self.ancora = ancora_ceas(ev)
		# We also keep releases. A lit button does not prove holding.
		self.evenimente.append(dict(ev))
		self.evenimente = self.evenimente[-NUMAR_ISTORIC:]
		if ev['fel'] not in (APASAT, TINUT, LUNG):
			return None
		if hasattr(self.profil, '_cerere'):
			# Only unique keys while the profile loads, not unlimited history or text.
			cheie = (ev['dispozitiv'], ev['cod'], ev['tinta'])
			if len(self._in_asteptare) < MAX_TASTE or cheie in self._in_asteptare:
				self._in_asteptare[cheie] = dict(ev)
		b = self.profil.buton(ev)
		if b is None:
			return None
		self.verificate.add(b[0])
		self.ultima = b[0]
		return b[0]

	def istoric(self, traduce=None):
		"""Same order and same phases on TV and web page."""
		return [rand_istoric(ev, ancora=self.ancora, traduce=traduce)
			for ev in reversed(self.evenimente)]

	def ramase(self):
		return [b[0] for b in self.profil.butoane if b[0] not in self.verificate]

	def gata(self):
		return bool(self.profil.butoane) and len(self.verificate) == len(self.profil.butoane)


# repeat and release of the key that starts capture: 41 out of 54 Viper presses have a repeat,
# release comes at 169-364 ms (measured on Viper remote)
CREDIT_TASTA_PORNIRE = 2


class ContorIR(object):
	"""Approximate IR signal, from available driver counters.

	Accepts Get(Try/OK) for HiSilicon phases and optional rc-core snapshots. Frames
	do not include synthetic releases; absence of a counter does not mean zero signals.
	"""

	def __init__(self, credit=0, profil=None):
		self.pornit_la = time.perf_counter()
		self.profil = profil if profil is not None else profil_receptor()
		self.disponibil = None
		self.protocoale = []
		self.irq_baza = self.activitate = None
		self.baze = {}
		self.cadre_native = 0
		self.ok = None
		self.native = 0
		self.straine = 0
		self.straine_dovedite = 0
		# the receiver key that started the capture (OK) was pressed
		# BEFORE the capture, so its repeat (~280 ms) and release (169-364 ms, measured on Viper remote) increase the counter without
		# being events in enigma2 (rcmapper.cpp does not create an event for a key pressed before). In the first window
		# after the base, at most `credit` signals are subtracted (CREDIT_TASTA_PORNIRE); then the credit no longer exists.
		self.credit = credit

	@staticmethod
	def citeste_ok(text):
		for rand in text.splitlines():
			if 'Get(Try/OK)' in rand:
				try:
					return int(rand.rsplit('/', 1)[1].strip())
				except (ValueError, IndexError):
					return None
		return None

	def nativ(self, ev):
		if self.profil.propriu(ev['dispozitiv']) and ev['fel'] in (APASAT, TINUT, ELIBERAT):
			self.native += 1
			if ev['fel'] in (APASAT, TINUT):
				self.cadre_native += 1

	def fereastra(self, text):
		if isinstance(text, dict):
			return self._surse(text)
		ok = self.citeste_ok(text or '')
		self.disponibil = ok is not None
		if ok is None:
			return self.straine
		if self.ok is not None:
			if ok >= self.ok:
				# a receiver key can fall into the window after its signal (the read came between them): everything is subtracted from
				# the number, so the number does not remain higher because of it
				rest = (ok - self.ok) - self.native
				rest -= min(self.credit, max(0, rest))      # V5: repeat and release of the start key
				self.straine = max(0, self.straine + rest)
			self.credit = 0
		self.ok = ok
		self.native = 0
		return self.straine

	def _surse(self, date):
		self.protocoale = date.get('protocoale', [])
		# Sensor activity includes releases and decode errors, not just presses.
		irq = date.get('irq')
		if irq is None or self.irq_baza is None or irq < self.irq_baza:
			self.irq_baza = irq
		self.activitate = None if irq is None else irq - self.irq_baza
		contoare = date.get('contoare', {})
		self.disponibil = bool(contoare)
		if not contoare:
			self.baze = {}
			self.native = self.cadre_native = 0
			return None
		faze, cadre, straine = 0, 0, 0
		comune = set()
		for sursa, (numar, fel) in contoare.items():
			vechi = self.baze.get(sursa)
			if vechi is None or vechi[1] != fel or numar < vechi[0]:
				continue
			comune.add(fel)
			delta = numar - vechi[0]
			if fel == 'straine':
				straine += delta
			elif fel == 'cadre':
				cadre += delta
			elif fel == 'faze':
				faze += delta
		if comune:
			rest = 0
			if 'faze' in comune:
				rest += faze - self.native
			if 'cadre' in comune:
				rest += cadre - self.cadre_native
			rest -= min(self.credit, max(0, rest))
			self.credit = 0
			# Start key credit and own phase corrections are applied to the
			# estimate; an explicit counter of unknown frames is not reduced.
			estimat = max(0, self.straine - self.straine_dovedite + rest)
			self.straine_dovedite += straine
			self.straine = self.straine_dovedite + estimat
		self.baze = dict(contoare)
		self.native = self.cadre_native = 0
		return self.straine

	def reia(self, credit=0):
		"""After a pause without capture (receiver keys from the pause were not counted): the base is taken again,
		the number so far remains. `credit`: capture starts again at a receiver key (V5)."""
		self.ok = None
		self.pornit_la = time.perf_counter()
		self.native = 0
		self.credit = credit
		self.baze = {}
		self.cadre_native = 0
		self.irq_baza = self.activitate = None
		self.disponibil = None


class DetectorTinere(object):
	"""A held key: time from press until the last repeat of the same key, without release between them."""

	def __init__(self):
		self.cheie = None
		self.inceput = 0
		self.consumata = False

	def primeste(self, ev):
		"""Returns duration in ms while the key is held (0 at press or release)."""
		cheie = (ev['dispozitiv'], ev['cod'])
		if ev['fel'] == APASAT:
			self.cheie, self.inceput, self.consumata = cheie, ev['ms'], False
			return 0
		if ev['fel'] == ELIBERAT:
			if cheie == self.cheie:
				self.cheie = None
			return 0
		if cheie == self.cheie and ev['fel'] in (TINUT, LUNG):
			return max(0, ev['ms'] - self.inceput)
		return 0


# ------------------------------------------------------------------ mapping, as state

class Asociere(object):
	"""Steps for pairing a USB remote, without screen (project 2.4, with revision P10).

	1. The first key from a foreign device chooses the remote (the receiver's cannot be paired).
	2. Name: that of the device; it changes afterwards with YELLOW = Rename (pairing can also be done only
	   from the new remote, when the receiver's does not work).
	3. Button by button, in ORDINE_ASOCIERE. Code already used for another button: it asks to be pressed again to
	   be moved (without a question window, so it can be answered from the new remote too). A key held 2 s on the
	   new remote = Skip; held 2 s key already mapped to EXIT = Done, after the base buttons (de_baza_facute). Each
	button is written immediately (caller saves after `schimbat`), so a crash does not lose what was done."""

	ALEGE, PAS, GATA = 'alege', 'pas', 'gata'

	def __init__(self, date):
		self.date = date
		self.stare = self.ALEGE
		self.ident = None
		self.dispozitiv = None
		self.index = 0
		self.sarite = set()
		self.asociate = set()
		self.mesaj = ''
		self.refacere = False      # remote was already paired
		self.confirma = None       # (cod_sursa, cod_tinta_vechi) how long to wait for the second press
		self.schimbat = False
		self.tinere = DetectorTinere()
		self.apasat = None         # (code, ms) of the key pressed on the new remote, until release

	def buton_curent(self):
		if self.stare != self.PAS or self.index >= len(ORDINE_ASOCIERE):
			return None
		return DUPA_ID[ORDINE_ASOCIERE[self.index]]

	def de_baza_facute(self):
		"""Done is possible after base buttons: OK, arrows and EXIT mapped, and
		MENU step passed (mapped or skipped). POWER and MENU can be missing from a small remote; without MENU
		mapped, unmapped keys are not stopped (opreste_neasociate), so its MENU, if it has one, continues to work."""
		for i in BUTOANE_NAVIGARE:
			if i not in self.asociate and not (i == 'menu' and self.index > INDEX_MENU):
				return False
		return True

	def lipsa_pentru_gata(self):
		"""After the MENU step, basic buttons that are missing so Done is possible (skipped: OK, arrows, EXIT); before the
		MENU step, empty list (Done comes anyway only after it)."""
		if self.stare != self.PAS or self.index <= INDEX_MENU:
			return []
		return [i for i in BUTOANE_NAVIGARE if i != 'menu' and i not in self.asociate]

	def _trece(self):
		self.index += 1
		self.confirma = None
		if self.index >= len(ORDINE_ASOCIERE):
			self.stare = self.GATA
			self.mesaj = 'gata'

	def primeste(self, ev):
		"""A raw event. Returns a word for the screen: 'nothing', 'own', 'chosen', 'reset', 'mapped',
		'confirm', 'skipped', 'done', 'alt_dispozitiv'."""
		self.schimbat = False
		if ev is None or ev['fel'] == ASCII:
			return 'nimic'
		disp = ev['dispozitiv']
		if self.stare == self.ALEGE:
			if ev['fel'] != APASAT:
				return 'nimic'
			if e_dispozitiv_propriu(disp):
				self.mesaj = 'propriu'
				return 'propriu'
			vechi = gaseste_dispozitiv(self.date, disp)
			t = adauga_usb(self.date, disp)
			if t is None:
				return 'nimic'
			self.ident, self.dispozitiv = t['id'], disp
			self.refacere = vechi is not None and bool(vechi['taste'])
			if self.refacere:
				self.asociate = set(DUPA_COD[v][0] for v in t['taste'].values() if v in DUPA_COD)
			self.stare = self.PAS
			self.index = 0
			self.tinere.primeste(ev)
			self.tinere.consumata = True     # the key that chose the remote, held, does not skip the first button
			self.schimbat = True
			return 'refacere' if self.refacere else 'ales'
		if self.stare != self.PAS:
			return 'nimic'
		if disp != self.dispozitiv:
			return 'alt_dispozitiv' if ev['fel'] == APASAT and not e_dispozitiv_propriu(disp) else 'nimic'
		# the code is taken at release, so a key held 2 s can mean Skip without having been paired before
		durata = self.tinere.primeste(ev)
		cod = ev['cod']
		if ev['fel'] == APASAT:
			self.apasat = (cod, ev['ms'])
			return 'nimic'
		if self.apasat is None or self.apasat[0] != cod:
			return 'nimic'
		if ev['fel'] in (TINUT, LUNG):
			if durata >= TINERE_SARI_MS and not self.tinere.consumata:
				self.tinere.consumata = True
				t = gaseste(self.date, self.ident)
				if t is not None and t['taste'].get(cod) == 174 and self.de_baza_facute():
					self.stare = self.GATA
					return 'gata'
				return self.sari()
			return 'nimic'
		if ev['fel'] != ELIBERAT:
			return 'nimic'
		inceput = self.apasat[1]
		self.apasat = None
		if self.tinere.consumata:
			return 'nimic'
		if ev['ms'] - inceput >= TINERE_SARI_MS:
			return self.sari()          # held without repeats (device without EV_REP)
		b = self.buton_curent()
		if b is None:
			return 'nimic'
		if self.confirma is not None and self.confirma[0] == cod:
			return self._pune(cod, b, muta=True)
		t = gaseste(self.date, self.ident)
		vechi = t['taste'].get(cod) if t is not None else None
		if vechi is not None and vechi != b[2]:
			self.confirma = (cod, vechi)
			return 'confirma'
		return self._pune(cod, b, muta=False)

	def _pune(self, cod, b, muta):
		sterge_buton(self.date, self.ident, b[2])      # a redone button loses previous codes
		stare, detaliu = asociaza(self.date, self.ident, cod, b[2], muta=muta)
		if stare != 'ok':
			self.mesaj = str(detaliu)
			return 'nimic'
		if muta and self.confirma is not None:
			vechi = DUPA_COD.get(self.confirma[1])
			if vechi is not None:
				self.asociate.discard(vechi[0])
		self.asociate.add(b[0])
		self.sarite.discard(b[0])
		self.schimbat = True
		self._trece()
		return 'gata' if self.stare == self.GATA else 'asociat'

	def sari(self):
		b = self.buton_curent()
		if b is None:
			return 'nimic'
		self.sarite.add(b[0])
		self._trece()
		return 'gata' if self.stare == self.GATA else 'sarit'

	def inapoi(self):
		"""RED: redo the previous button (its codes are removed)."""
		if self.stare == self.GATA:
			self.stare = self.PAS
			self.index = len(ORDINE_ASOCIERE)
		if self.stare != self.PAS or self.index == 0:
			return False
		self.index -= 1
		self.confirma = None
		b = self.buton_curent()
		if sterge_buton(self.date, self.ident, b[2]):
			self.schimbat = True
		self.asociate.discard(b[0])
		self.sarite.discard(b[0])
		return True

	def termina(self):
		"""GREEN: done (after basic buttons)."""
		if self.stare == self.PAS and self.de_baza_facute():
			self.stare = self.GATA
			return True
		return False

	def rezumat(self):
		t = gaseste(self.date, self.ident) if self.ident else None
		n = len(set(t['taste'].values())) if t is not None else 0
		return n, NUMAR_BUTOANE - n


# ------------------------------------------------------------------ drawing

def incarca_desen(cale):
	"""telecomanda-viper.json, written by the drawing script: {width, height, buttons: [{id, code, x, y, w, h, shape,
	polygon | circle}]}. Returns (width, height, {id: button}) or None; unknown buttons are skipped."""
	try:
		with open(cale, 'rb') as f:
			d = json.loads(f.read(512 * 1024).decode('utf-8'))
		latime, inaltime = int(d['latime']), int(d['inaltime'])
		butoane = {}
		for b in d['butoane']:
			ident = b.get('id')
			if ident not in DUPA_ID:
				continue
			r = {'id': ident, 'forma': str(b.get('forma', '')), 'x': float(b['x']), 'y': float(b['y']),
				'w': float(b['w']), 'h': float(b['h'])}
			if 'cerc' in b:
				cx, cy, raza = (float(v) for v in b['cerc'])
				r['cerc'] = (cx, cy, raza)
			pol = b.get('poligon')
			if isinstance(pol, list) and len(pol) >= 3:
				r['poligon'] = [(float(p[0]), float(p[1])) for p in pol[:256]]
			if 'cerc' not in r and 'poligon' not in r:
				continue
			butoane[ident] = r
		return latime, inaltime, butoane
	except (OSError, ValueError, KeyError, TypeError, IndexError):
		return None
