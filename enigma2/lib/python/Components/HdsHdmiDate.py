# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HDMI output status, read from driver files and written in plain language (HDMI Info screen,
Screens/HdsHdmiInfo.py). Only in HDSatelit image.

Sources (all optional, each field may be missing on another receiver; then "unknown" is written):
  /proc/msp/hdmi0 HiSilicon HDMI driver status ("Key : value" pairs, two per line, by section) /proc/msp/hdmi0_vo
  sent image (two columns separated by "|": output attributes | AVI InfoFrame) /proc/msp/hdmi0_ao sent
  audio (same, two columns) /proc/msp/hdmi0_sink what the
  TV accepts (EDID: raw bytes and what the driver understood from them) /proc/msp/disp0,
  disp1 displays (the one linked to HDMI has "Interface :HDMI0")
  /proc/stb/video/*, /proc/stb/vmpeg/0/*, /proc/stb/audio/* Enigma2 files (xres/yres in hexadecimal)

No imports from enigma: tested on PC with data saved from the receiver (tests/test_hdmi_info.py). All
paths start from `radacina` ('/' on receiver, different folder for tests). No function here writes anything and
none throws exceptions to the screen: what cannot be read or understood remains None and is displayed as "unknown".
"""
import os
import re
import time


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated where it is shown."""
	return text


def _t(text):
	"""enigma2 translation (_ from builtins); without it (PC tests) the text remains. None and '' remain the same."""
	if not text:
		return text
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


NECUNOSCUT = N_('necunoscut')
TITLU = N_('Informații HDMI')

# files read at every refresh
HDMI0 = 'proc/msp/hdmi0'
HDMI0_VO = 'proc/msp/hdmi0_vo'
HDMI0_AO = 'proc/msp/hdmi0_ao'
HDMI0_SINK = 'proc/msp/hdmi0_sink'
DISP = ('proc/msp/disp1', 'proc/msp/disp0')
STB_VIDEO = 'proc/stb/video'
STB_VMPEG = 'proc/stb/vmpeg/0'
STB_AUDIO = 'proc/stb/audio'
STB_HDMI = 'proc/stb/hdmi'
EDID_BINAR = 'proc/stb/hdmi/raw_edid'      # on other receivers (binary EDID); does not exist on HiSilicon
AMHDMI = 'sys/class/amhdmitx/amhdmitx0'
AMMOD = 'sys/class/display/mode'

# page for experts (raw text, with blue key): (title, path, folder)
PAGINI_BRUTE = (
	(N_('Starea driverului HDMI'), HDMI0, False),
	(N_('Imaginea trimisă'), HDMI0_VO, False),
	(N_('Sunetul trimis'), HDMI0_AO, False),
	(N_('Televizorul (EDID)'), HDMI0_SINK, False),
	(N_('Afișajul 1'), 'proc/msp/disp1', False),
	(N_('Afișajul 0'), 'proc/msp/disp0', False),
	(N_('Setările video Enigma2'), STB_VIDEO, True),
	(N_('Decodorul video'), STB_VMPEG, True),
	(N_('Setările de sunet Enigma2'), STB_AUDIO, True),
	(N_('Ieșirea HDMI Enigma2'), STB_HDMI, True),
)

MAX_OCTETI = 65536          # a /proc file larger than this is not ours; we do not read more

# value tones (color chosen by the screen)
NORMAL, BUN, ATENTIE, RAU, STINS = 'normal', 'bun', 'atentie', 'rau', 'stins'

# manufacturers by EDID code (the three letters from bytes 8-9); an unknown code is shown as such
PRODUCATORI = {
	'GSM': 'LG', 'SAM': 'Samsung', 'SNY': 'Sony', 'PHL': 'Philips', 'MEI': 'Panasonic', 'SHP': 'Sharp',
	'TSB': 'Toshiba', 'VIZ': 'Vizio', 'HEC': 'Hisense', 'DEL': 'Dell', 'ACR': 'Acer', 'AUS': 'ASUS',
	'BNQ': 'BenQ', 'HWP': 'HP', 'LEN': 'Lenovo', 'VSC': 'ViewSonic', 'ENC': 'EIZO', 'NEC': 'NEC',
	'IVM': 'iiyama', 'AOC': 'AOC', 'ONK': 'Onkyo', 'YMH': 'Yamaha', 'DON': 'Denon', 'PIO': 'Pioneer',
}

# audio: driver code -> common name
FORMATE_SUNET = {
	'L-PCM': 'PCM', 'LPCM': 'PCM', 'PCM': 'PCM', 'AC3': 'AC3', 'EAC3': 'E-AC3', 'E-AC3': 'E-AC3', 'DDP': 'E-AC3',
	'DTS': 'DTS', 'DTS-HD': 'DTS-HD', 'DTSHD': 'DTS-HD', 'MAT': 'TrueHD', 'MLP': 'TrueHD', 'AAC': 'AAC',
	'MP3': 'MP3', 'MPEG1': 'MPEG', 'MPEG2': 'MPEG', 'WMA': 'WMA', 'DST': 'DST', 'ATRAC': 'ATRAC',
	'ONE_BIT': 'DSD', 'DRA': 'DRA',
}

# height -> common width, for modes written only with height (1080P_60, 720p50, pal)
LATIME = {2160: 3840, 1080: 1920, 720: 1280, 576: 720, 480: 720}


# ---------------------------------------------------------------- file reading

def cale(radacina, relativ):
	return os.path.join(radacina or '/', relativ)


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def _noduri():
	"""Common list of /proc/stb files that are not read (Components/HdsProcFundal.py)."""
	try:
		from Components import HdsProcFundal
		return HdsProcFundal
	except ImportError:  # PC tests, with different Components package: file next to this one
		import importlib.util
		spec = importlib.util.spec_from_file_location("HdsProcFundal", os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsProcFundal.py"))
		m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(m)
		return m


def citeste_text_direct(cale_fisier):
	"""Content of a text file (at most MAX_OCTETI), or None if missing or unreadable."""
	try:
		with open(cale_fisier, 'rb') as f:
			date = f.read(MAX_OCTETI)
	except Exception:
		return None
	try:
		return date.decode('utf-8', 'replace')
	except Exception:
		return None


def citeste_text(cale_fisier):
	"""Like citeste_text_direct; reads driver files (/proc/msp, /proc/hisi) on the background thread."""
	return _procFundal(citeste_text_direct, cale_fisier)


def citeste_binar_direct(cale_fisier):
	try:
		with open(cale_fisier, 'rb') as f:
			return f.read(MAX_OCTETI)
	except Exception:
		return None


def citeste_binar(cale_fisier):
	"""Like citeste_binar_direct; reads driver files (/proc/msp, /proc/hisi) on the background thread."""
	return _procFundal(citeste_binar_direct, cale_fisier)


def citeste_dosar(cale_dosar, doar=None, fara=()):
	"""{name: value without spaces at ends} for files in a /proc/stb/... folder. *_apply files are not read
	(on some receivers writing or even reading them triggers something). `doar` = desired names."""
	rez = {}
	try:
		nume = sorted(os.listdir(cale_dosar))
	except Exception:
		return rez
	for n in nume:
		if n.endswith('_apply') or n in fara or (doar is not None and n not in doar):
			continue
		p = os.path.join(cale_dosar, n)
		if not os.path.isfile(p):
			continue
		t = citeste_text(p)
		if t is not None:
			rez[n] = t.strip()
	return rez


# ---------------------------------------------------------------- "Key : value" pairs

_RX_ANTET = re.compile(r'^\s*-{3,}')
_RX_SEPARATOR = re.compile(r'\s{2,}')


def _norm(text):
	return re.sub(r'\s+', '', text or '').lower()


def _nume_antet(text):
	"""'---- VideoAttr ----- AVIIfno ---' -> ['VideoAttr', 'AVIIfno']"""
	return [t.strip() for t in re.split(r'-{3,}', text) if t.strip()]


def perechi_din_rand(rand):
	"""Pairs in a line with one or more pairs separated by at least two spaces. The key may have a space
	before ":" ("HDMIEnable : YES") or not ("PreformatInTime: 2872438"); the value may contain ":"
	("16:9") and single spaces ("OPEN START"). What is not a pair (byte lines) is skipped."""
	rez = []
	cheie = None
	cuDouaPuncte = False       # the pending key already had ":" (the value is the next chunk)
	for bucata in _RX_SEPARATOR.split(rand.strip()):
		if not bucata:
			continue
		if bucata.startswith(':'):
			if cheie is not None and not cuDouaPuncte:
				rez.append((cheie, bucata[1:].strip()))
			elif cheie is not None:
				rez.append((cheie, ''))
			cheie, cuDouaPuncte = None, False
			continue
		if ':' in bucata:
			if cheie is not None and cuDouaPuncte:
				rez.append((cheie, ''))
			k, v = bucata.split(':', 1)
			k, v = k.strip(), v.strip()
			cheie, cuDouaPuncte = None, False
			if not k:
				continue
			if v:
				rez.append((k, v))
			else:
				cheie, cuDouaPuncte = k, True
			continue
		if cheie is not None and cuDouaPuncte:
			rez.append((cheie, bucata.strip()))
			cheie, cuDouaPuncte = None, False
		else:
			cheie, cuDouaPuncte = bucata.strip(), False
	if cheie is not None and cuDouaPuncte:
		rez.append((cheie, ''))
	return rez


class Perechi(object):
	"""Pairs of a file, in order, with each one's section. The same key appears in multiple sections
	(HDCPEnable in APPAttr and SWStatus, TMDSMode in SWStatus and HWStatus), so search proceeds by section."""

	def __init__(self, text, doua_coloane=False, una_pe_rand=False):
		self.intrari = []          # (normalized section, normalized key, key, value)
		if not text:
			return
		stanga = dreapta = ''
		for rand in text.splitlines():
			if not rand.strip():
				continue
			if doua_coloane and '|' in rand:
				parti = [(rand.split('|', 1)[0], 'stanga'), (rand.split('|', 1)[1], 'dreapta')]
			else:
				parti = [(rand, 'tot')]
			for parte, loc in parti:
				if _RX_ANTET.match(parte):
					nume = _nume_antet(parte)
					if not nume:
						continue
					if loc == 'stanga':
						stanga = nume[0]
					elif loc == 'dreapta':
						dreapta = nume[0]
					else:
						stanga = nume[0]
						dreapta = nume[1] if len(nume) > 1 else nume[0]
					continue
				sectiune = dreapta if loc == 'dreapta' else stanga
				if una_pe_rand:
					if ':' not in parte:
						continue
					k, v = parte.split(':', 1)
					perechi = [(k.strip(), v.strip())] if k.strip() else []
				else:
					perechi = perechi_din_rand(parte)
				for k, v in perechi:
					self.intrari.append((_norm(sectiune), _norm(k), k, v))

	def __bool__(self):
		return bool(self.intrari)

	__nonzero__ = __bool__

	def val(self, cheie, *sectiuni):
		"""Value of the key from the first section that has it; otherwise the first occurrence anywhere; otherwise None."""
		c = _norm(cheie)
		for s in sectiuni:
			ns = _norm(s)
			for sec, k, _k, v in self.intrari:
				if k == c and sec == ns:
					return v
		for sec, k, _k, v in self.intrari:
			if k == c:
				return v
		return None

	def din_sectiune(self, sectiune):
		ns = _norm(sectiune)
		return [(k, v) for sec, _n, k, v in self.intrari if sec == ns]


# ---------------------------------------------------------------- special chunks in hdmi0 and hdmi0_sink

def evenimente(text):
	""""CNT|ErrTotal|HPD|UnHPD|..." table with "WR:" (or "RD:") row -> {'HPD': 2, 'UnHPD': 1, ...}."""
	rez = {}
	if not text:
		return rez
	randuri = text.splitlines()
	for i, rand in enumerate(randuri):
		if not rand.strip().upper().startswith('CNT|'):
			continue
		antet = [t.strip() for t in rand.strip().split('|')]
		valori = None
		for urm in randuri[i + 1:i + 4]:
			u = urm.strip().upper()
			if u.startswith('WR:') or (valori is None and u.startswith('RD:')):
				valori = [t.strip() for t in urm.strip().split('|')]
				if u.startswith('WR:'):
					break
		if valori is None:
			return rez
		for k, v in zip(antet[1:], valori[1:]):
			try:
				rez[k] = int(v)
			except ValueError:
				pass
		return rez
	return rez


def edid_din_text(text):
	"""EDID bytes from the EDIDRawData section of hdmi0_sink ("/*00H:*/ 0x00,0xff,..."), or b''."""
	if not text:
		return b''
	octeti = []
	inauntru = False
	for rand in text.splitlines():
		if _RX_ANTET.match(rand):
			nume = _norm(' '.join(_nume_antet(rand)))
			if inauntru and nume != 'edidrawdata':
				break
			inauntru = nume == 'edidrawdata'
			continue
		if inauntru:
			octeti.extend(int(h, 16) for h in re.findall(r'0x([0-9a-fA-F]{2})', rand))
	return bytes(bytearray(octeti[:512]))


def decodeaza_edid(date):
	"""From the first EDID block: manufacturer (three letters), year, TV name (0xFC descriptor).
	{} if bytes are not an EDID."""
	rez = {}
	try:
		b = bytearray(date or b'')
		if len(b) < 128 or bytes(b[0:8]) != b'\x00\xff\xff\xff\xff\xff\xff\x00':
			return rez
		v = (b[8] << 8) | b[9]
		litere = ''.join(chr(((v >> s) & 31) + 64) for s in (10, 5, 0))
		if litere.isalpha() and litere.isupper():
			rez['producator'] = litere
		rez['cod_produs'] = b[10] | (b[11] << 8)
		if 0 < b[17] < 0xFF:
			rez['an'] = 1990 + b[17]
		for d in (54, 72, 90, 108):
			if b[d] == 0 and b[d + 1] == 0 and b[d + 3] == 0xFC:
				nume = bytes(b[d + 5:d + 18]).split(b'\x0a')[0]
				nume = ''.join(ch if 32 <= ord(ch) < 127 else ' ' for ch in nume.decode('latin-1')).strip()
				if nume:
					rez['nume'] = nume
				break
	except Exception:
		return {}
	return rez


def moduri_din_formatcap(text):
	"""Modes from the FormatCap section of hdmi0_sink -> list of (width, height, 'p'|'i', frequency),
	no duplicates, in file order. Computer modes (640x480_60, V800X600_60) are skipped."""
	if not text:
		return []
	rez = []
	inauntru = False
	for rand in text.splitlines():
		if _RX_ANTET.match(rand):
			inauntru = _norm(' '.join(_nume_antet(rand))) == 'formatcap'
			continue
		if not inauntru:
			continue
		# entries have fixed width, so sometimes they are separated by a single space ("4096X2160P60 256:135 720P_60
		# 16:9"); each word is tried individually, proportions ("16:9") are not modes
		for cuvant in rand.split():
			m = mod_tv(cuvant)
			if m and m not in rez:
				rez.append(m)
	return rez


def mod_tv(text):
	"""A mode written by driver or Enigma2 -> (width, height, 'p'|'i', frequency) or None.
	3840X2160P60, 1080P_60, 1080i_50, 720p50, 2160p, 1080i, pal, ntsc, 576p"""
	t = (text or '').strip()
	if not t:
		return None
	tl = t.lower().rstrip('*')
	if tl.endswith('hz'):
		tl = tl[:-2]
	m = re.fullmatch(r'smpte(24|25|30|50|60)', tl)
	if m:
		return (4096, 2160, 'p', int(m.group(1)))
	if tl == 'pal':
		return (720, 576, 'i', 50)
	if tl == 'ntsc':
		return (720, 480, 'i', 60)
	m = re.match(r'^(\d{3,4})x(\d{3,4})([pi])(\d{2,3})$', tl)
	if m:
		return (int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4)))
	m = re.match(r'^(2160|1080|720|576|480)([pi])_?(\d{2,3})?$', tl)
	if m:
		h = int(m.group(1))
		if m.group(3):
			f = int(m.group(3))
		else:
			f = 50 if h == 576 else 60        # Enigma2: 720p, 1080i, 2160p without frequency = 60 Hz
		return (LATIME[h], h, m.group(2), f)
	return None


def blocuri_sunet(perechi_sink):
	"""TV audio formats (AudioCap section, "NO.0:", "NO.1:" blocks) -> [{'format':
	'PCM', 'channels': 2, 'frequencies': [32000, ...]}, ...]"""
	rez = []
	if not perechi_sink:
		return rez
	bloc = None
	for k, v in perechi_sink.din_sectiune('AudioCap'):
		if re.match(r'^NO\.\d+$', k.strip(), re.I):
			bloc = {}
			rez.append(bloc)
			continue
		if bloc is None:
			bloc = {}
			rez.append(bloc)
		kn = _norm(k)
		if kn == 'codetype':
			bloc['format'] = FORMATE_SUNET.get(v.strip().upper(), v.strip())
		elif kn == 'maxchannelnum':
			bloc['canale'] = _intreg(v)
		elif kn.startswith('samplerate'):
			bloc['frecvente'] = [int(x) for x in re.findall(r'\d+', v)]
	return [b for b in rez if b.get('format')]


# ---------------------------------------------------------------- state, read once at 2 s

def _intreg(text, baza=10):
	try:
		return int(str(text).strip(), baza)
	except Exception:
		m = re.match(r'^\s*(\d+)', str(text or ''))
		return int(m.group(1)) if m and baza == 10 else None


def _da(v):
	"""YES/NO, Y/N, TRUE/FALSE, 1/0, ON/OFF -> True/False; altceva -> None"""
	if v is None:
		return None
	t = v.strip().upper()
	if t in ('YES', 'Y', 'TRUE', '1', 'ON', 'ENABLE', 'ENABLED'):
		return True
	if t in ('NO', 'N', 'FALSE', '0', 'OFF', 'DISABLE', 'DISABLED'):
		return False
	return None


def are_amhdmi(radacina):
	"""Effective capabilities, no assumptions based on model name."""
	return any(os.path.isfile(cale(radacina, AMHDMI + '/' + n))
		for n in ('hpd_state', 'config', 'disp_cap', 'aud_cap'))


def mod_normalizat(text):
	m = mod_tv(text)
	if m is None:
		return None
	return ('%dx%d%s%d' % m if m[0] != LATIME.get(m[1]) else '%d%s%d' % m[1:])


def _am_config(text):
	valori = {}
	for rand in (text or '').splitlines():
		m = re.fullmatch(r'\s*([^:=]+?)\s*[:=]\s*(.*?)\s*', rand)
		if m:
			valori[_norm(m.group(1))] = m.group(2)
	return valori


def _am_numar(text, sufix):
	m = re.fullmatch(r'\s*(\d{1,3}(?:\.\d{1,3})?)\s*' + sufix + r'\s*', text or '', re.I)
	return float(m.group(1)) if m else None


def _am_format(text):
	t = _norm(text).upper().replace('-', '').replace('_', '')
	alias = {'DOBLYDIGITAL+': 'E-AC3', 'DOLBYDIGITAL+': 'E-AC3', 'ONEBITAUDIO': 'DSD', 'WMAPRO': 'WMA'}
	return FORMATE_SUNET.get(t) or alias.get(t)


def _am_edid(text):
	# rawedid is hexadecimal text, never assumed binary.
	t = re.sub(r'\s+', '', text or '')
	if not re.fullmatch(r'[0-9a-fA-F]{256,2048}', t) or len(t) % 256:
		return {}
	b = bytes.fromhex(t)
	if b[:8] != b'\x00\xff\xff\xff\xff\xff\xff\x00' or len(b) != (b[126] + 1) * 128:
		return {}
	if any(sum(b[i:i + 128]) % 256 for i in range(0, len(b), 128)):
		return {}
	return decodeaza_edid(b)


def citeste_amhdmi(radacina='/', citire=None, detalii=False):
	"""Common sysfs contract, read-only. No EDID cache between batches.
	The calling reader imposes the batch term; each node has a MAX_OCTETI limit.
	HPD/config/mode are checked at both ends. A changed batch does not describe a TV.
	"""
	inceput = time.monotonic()
	if citire is None:
		citire = lambda root, rel: citeste_text(cale(root, rel))
	texte = {}
	def text(rel):
		v = citire(radacina, rel) if time.monotonic() - inceput <= 2.0 else None
		texte[rel] = v
		return v
	def hpd(v):
		return {'0': False, '1': True}.get((v or '').strip())
	prima = text(AMHDMI + '/hpd_state')
	config = text(AMHDMI + '/config')
	mod = text(AMMOD)
	disp = text(AMHDMI + '/disp_cap')
	aud = text(AMHDMI + '/aud_cap')
	raw = text(AMHDMI + '/rawedid')
	if detalii:
		for name in ('hdcp_mode', 'hdcp_auth', 'hdr_status', 'cec_enabled', 'hdr_cap', 'dc_cap'):
			text(AMHDMI + '/' + name)
	config_final = text(AMHDMI + '/config')
	mod_final = text(AMMOD)
	ultima = text(AMHDMI + '/hpd_state')
	tranzitie = (prima, config, mod) != (ultima, config_final, mod_final)
	conectat = hpd(ultima)
	cfg = _am_config(config_final if not tranzitie else None)
	mod = mod_normalizat(mod_final) if not tranzitie else None
	culoare = {'444': 'YCbCr444', '422': 'YCbCr422', '420': 'YCbCr420', 'rgb': 'RGB'}.get(cfg.get('colorspace', '').lower())
	adancime = _am_numar(cfg.get('colordepth'), 'bit')
	adancime = int(adancime) if adancime in (8, 10, 12, 16) else None
	vic = cfg.get('cur_vic') or cfg.get('cur_video_param->vic')
	vic = int(vic) if vic and re.fullmatch(r'\d{1,3}', vic) else None
	format_audio = _am_format(cfg.get('audiotype'))
	canale = _am_numar(cfg.get('audiochannelnum'), 'channels?')
	frecv = _am_numar(cfg.get('audiosamplerate'), 'khz')
	biti = _am_numar(cfg.get('audiosamplesize'), 'bit')
	sunet = {'format': format_audio, 'canale': int(canale) if canale and 1 <= canale <= 32 else None,
		'frecventa': int(frecv * 1000) if frecv and 1 <= frecv <= 768 else None,
		'biti': int(biti) if biti in (16, 20, 24, 32) else None,
		'activ': _da(cfg.get('audioon/off')), 'sursa': cfg.get('audiosource')}
	moduri, sunet_tv, nativ = [], [], None
	valid_tv = conectat is True and not tranzitie and bool(disp) and 'nulledid' not in _norm(disp)
	if valid_tv:
		for rand in disp.splitlines():
			m = mod_tv(rand.strip())
			if m and m not in moduri:
				moduri.append(m)
			if m and rand.strip().endswith('*'):
				nativ = m
	if valid_tv:
		for rand in (aud or '').splitlines():
			m = re.fullmatch(r'\s*([^,]+),\s*(\d{1,2}) ch,\s*([\d./]{1,80}) kHz,.*', rand, re.I)
			if m:
				fmt = _am_format(m.group(1))
				if fmt:
					sunet_tv.append({'format': fmt, 'canale': int(m.group(2)),
						'frecvente': [int(float(x) * 1000) for x in m.group(3).split('/') if re.fullmatch(r'\d{1,3}(?:\.\d{1,3})?', x)]})
	edid = _am_edid(raw) if valid_tv else {}
	proaspat = time.monotonic() - inceput <= 2.0
	return {'backend': 'amhdmitx', 'conectat': conectat, 'rsen': None, 'evenimente': {},
		'disp': mod, 'out_color': culoare, 'adancime': adancime, 'vic': vic, 'sunet': sunet,
		'tmds': None, 'gp0': None, 'moduri_tv': moduri, 'sunet_tv': sunet_tv, 'edid': edid, 'nativ': nativ,
		'legatura_inceput': {'conectat': hpd(prima)}, 'legatura_sfarsit': {'conectat': conectat},
		'tranzitie': tranzitie, 'texte': texte, 'proaspat': proaspat,
		'cheie_conectare': (os.path.realpath(radacina or '/'), 'amhdmitx', conectat, disp, aud, raw),
		'complet': bool(proaspat and valid_tv and mod and vic and culoare and adancime and format_audio
			and sunet['canale'] and sunet['frecventa'] and moduri and sunet_tv)}


# Read-only HiSilicon HDMI 2.x ABI. The command size is part of the ABI.
# The H8 Plus and SE use different GET_ATTR sizes. No INIT, OPEN, polling
# events, CEC messages or forced EDID refresh on the shared HDMI port.
_AUDIO_CTA = ('', 'PCM', 'AC3', 'MPEG', 'MP3', 'MPEG2', 'AAC', 'DTS', 'ATRAC',
	'DSD', 'E-AC3', 'DTS-HD', 'TrueHD', 'DST', 'WMA')


# A fixed driver may reject specific structure sizes. Remember unsupported
# requests for the lifetime of the interface, never the TV data.
_HI_UNSUPPORTED = set()


def _citeste_hi(path):
	try:
		import errno
		import fcntl
		import struct
		device = open(path, 'rb', buffering=0)
	except (ImportError, OSError):
		return {}

	def get(cmd):
		if path == '/dev/hi_hdmi' and cmd in _HI_UNSUPPORTED:
			return b''
		size = (cmd >> 16) & 0x3fff
		try:
			data = fcntl.ioctl(device.fileno(), cmd, bytes(size))
			if len(data) == size:
				return data
		except OSError as err:
			if path == '/dev/hi_hdmi' and (err.errno == errno.ENOTTY or
					(err.errno == errno.EINVAL and cmd in (0xc054230a, 0xc030232a))):
				_HI_UNSUPPORTED.add(cmd)
		return b''

	def words(cmd):
		data = get(cmd)
		return struct.unpack('<%dI' % (len(data) // 4), data)

	result = {}
	with device:
		status = words(0xc01c2327)
		if status:
			result.update(HotPlug=status[1], Rsen=status[2], HDCPAuthStatus=status[3])
		hdcp = words(0xc0102322)
		if hdcp:
			result.update(HDCPMode={1: '1.4', 2: '2.2'}.get(hdcp[1]), HDCPEnable=hdcp[2],
				HDCPErrCode={0: 'UNDO', 1: 'NONE'}.get(hdcp[3], str(hdcp[3])))
		cec = words(0xc02c2317)
		if cec:
			result['CECEnable'] = cec[1]
		app = words(0xc054230a) or words(0xc04c230a)
		if app:
			result.update(VideoEnable=app[2], AudioEnable=app[3], DeepColorMode={0: 24, 1: 30, 2: 36, 3: 48}.get(app[5]),
				OutColorSpace={0: 'RGB', 1: 'YCbCr422', 2: 'YCbCr444', 3: 'YCbCr420'}.get(app[4]))
		depth = words(0xc0082312)
		if depth:
			result['OutBitDepth'] = {0: 8, 1: 10, 2: 12, 3: 16}.get(depth[1])
		video = words(0xc0582310)
		if video:
			result.update(PixelClk=video[1], Colorimetry={1: 'BT.601', 2: 'BT.709'}.get(video[11]))
		audio = words(0xc01c2325)
		if audio:
			result.update(SampleFreq=audio[2], ChannelCnt=audio[3], SampleDepth=audio[5],
				CodeType=_AUDIO_CTA[audio[6]] if audio[6] < len(_AUDIO_CTA) else None)
		hdr = words(0xc030232a)
		if hdr:
			result['HdrEotfType'] = 'SDR' if not hdr[1] else ('DOLBY' if hdr[1] in (1, 2)
				else {0: 'SDR', 2: 'HDR10', 3: 'HLG'}.get(hdr[3]))
		if result.get('HotPlug') == 0:
			result.pop('AudioEnable', None)
		else:
			raw = get(0xc20c2319)
			if raw and raw[4] == 1:
				size = int.from_bytes(raw[8:12], 'little')
				if 128 <= size <= 512 and size % 128 == 0:
					result['edid'] = raw[12:12 + size]
			end = words(0xc01c2327)
			if status and not end:
				result.pop('edid', None)
			if status and end and end[1:3] != status[1:3]:
				return {'HotPlug': end[1], 'Rsen': end[2]}
	return result


def _edid_bytes(raw):
	if not raw:
		return b''
	if not raw.startswith(b'\x00\xff\xff\xff\xff\xff\xff\x00'):
		try:
			raw = bytes.fromhex(raw.decode('ascii').lower().replace('0x', '').replace(',', ' '))
		except (UnicodeError, ValueError):
			return b''
	if len(raw) < 128 or sum(raw[:128]) % 256 or not raw.startswith(b'\x00\xff\xff\xff\xff\xff\xff\x00'):
		return b''
	return raw


# Common CTA video identification codes used when no driver mode list exists.
_VIC = {2: '480p60', 3: '480p60', 4: '720p60', 5: '1080i60', 6: '480i60', 7: '480i60',
	16: '1080p60', 17: '576p50', 18: '576p50', 19: '720p50', 20: '1080i50', 21: '576i50',
	22: '576i50', 31: '1080p50', 32: '1080p24', 33: '1080p25', 34: '1080p30', 93: '2160p24',
	94: '2160p25', 95: '2160p30', 96: '2160p50', 97: '2160p60'}


def _capabilitati(s, raw):
	"""Read the preferred timing and CTA data blocks without trusting block lengths."""
	data = _edid_bytes(raw)
	if not data:
		return
	if not s.edid:
		s.edid = decodeaza_edid(data)
	d = data[54:72]
	clock = int.from_bytes(d[:2], 'little') * 10000
	x, y = d[2] + ((d[4] & 240) << 4), d[5] + ((d[7] & 240) << 4)
	total = (x + d[3] + ((d[4] & 15) << 8)) * (y + d[6] + ((d[7] & 15) << 8))
	if x and y and clock and total and not (d[17] & 128):
		hz = round(clock / total)
		if 1 <= hz <= 1000:
			s.preferat = (x, y, 'p', hz)

	audio = {}
	modes = []
	caps = {}
	for pos in range(128, min(len(data), (1 + data[126]) * 128), 128):
		block = data[pos:pos + 128]
		if len(block) != 128 or block[0] != 2 or sum(block) % 256 or not 4 <= block[2] <= 127:
			continue
		i = 4
		while i < block[2]:
			tag, size = divmod(block[i], 32)
			i += 1
			if i + size > block[2]:
				break
			v = block[i:i + size]
			i += size
			if tag == 1:
				for j in range(0, size - 2, 3):
					code = (v[j] >> 3) & 15
					if 0 < code < len(_AUDIO_CTA):
						fmt = _AUDIO_CTA[code]
						audio[fmt] = max(audio.get(fmt, 0), 1 + (v[j] & 7))
			elif tag == 2 and not s.moduri:
				for svd in v:
					mode = mod_tv(_VIC.get(svd & 127 if 129 <= svd <= 192 else svd))
					if mode and mode not in modes:
						modes.append(mode)
			elif tag == 3 and v[:3] == b'\x03\x0c\x00' and size >= 5:
				if v[3:5] not in (b'\xff\xff', b'\x00\x00'):
					s.cec_addr = '.'.join(v[3:5].hex())
				if size >= 6:
					caps['DeepColor'] = '%dBIT' % (16 if v[5] & 64 else 12 if v[5] & 32 else 10 if v[5] & 16 else 8)
				if size >= 7 and v[6]:
					s.tmds_max = max(s.tmds_max, v[6] * 5)
			elif tag == 3 and v[:3] == b'\xd8\x5d\xc4' and size >= 5:
				s.tmds_max = max(s.tmds_max, v[4] * 5)
			elif tag == 3 and v[:3] == b'\x46\xd0\x00':
				caps['DolbyOUI'] = '0x00d046'
			elif tag == 7 and size >= 3:
				if v[0] == 6:
					caps.update(HdrEotfSt2084=bool(v[1] & 4), HdrEotfHLG=bool(v[1] & 8))
				elif v[0] == 5 and v[1] & 224:
					caps['Colorimetry'] = 'BT2020'
	if not s.sunet_tv:
		s.sunet_tv = [{'format': fmt, 'canale': n} for fmt, n in audio.items()]
	if not s.moduri and modes:
		s.moduri = modes
	_completeaza(s.sink, caps)


def _completeaza(pairs, values):
	"""Fill missing driver fields, keeping the original MSP readings first."""
	for key, value in values.items():
		if value is not None and value != '' and not pairs.val(key):
			pairs.intrari.append(('', _norm(key), key, str(value)))


def _stare_cablu(value):
	v = (value or '').strip().lower()
	if v in ('connected', 'disconnected'):
		return v == 'connected'
	return _da(v)


def _legatura(s, values):
	_completeaza(s.hdmi0, {k: values.get(k) for k in ('HotPlug', 'Rsen', 'HDCPEnable', 'HDCPAuthStatus',
		'HDCPMode', 'HDCPErrCode', 'CECEnable', 'VideoEnable')})
	_completeaza(s.vo, {k: values.get(k) for k in ('OutColorSpace', 'OutBitDepth', 'DeepColorMode',
		'PixelClk', 'Colorimetry', 'HdrEotfType')})
	_completeaza(s.ao, {k: values.get(k) for k in ('AudioEnable', 'SampleFreq', 'ChannelCnt', 'SampleDepth', 'CodeType')})


def _hdcp(value):
	v = (value or '').strip().lower().replace('hdcp', '').strip()
	version = {'14': '1.4', '22': '2.2', '1.4': '1.4', '2.2': '2.2'}.get(v)
	return {'HDCPEnable': True if version else _da(v), 'HDCPMode': version}


def _supliment(s, root):
	"""Read only known status nodes. Never open the shared CEC receiver."""
	nodes = citeste_dosar(cale(root, STB_HDMI), ('hotplug', 'hpd', 'status', 'connected', 'hdcp', 'hdcp_mode',
		'hdcp_auth', 'cec', 'cec_enabled', 'colorspace', 'colordepth', 'hdr', 'colorimetry'))
	values = _hdcp(nodes.get('hdcp_mode') or nodes.get('hdcp'))
	values.update(HDCPAuthStatus=nodes.get('hdcp_auth'), CECEnable=nodes.get('cec_enabled') or nodes.get('cec'),
		HotPlug=_stare_cablu(nodes.get('hotplug') or nodes.get('hpd') or nodes.get('connected') or nodes.get('status')),
		HdrEotfType=nodes.get('hdr'), Colorimetry=nodes.get('colorimetry'))
	space = (nodes.get('colorspace') or s.video.get('hdmi_colorspace') or '').lower()
	if space in ('444', '422', '420'):
		space = 'YCbCr' + space
	if re.fullmatch(r'(?:rgb(?:444)?|(?:yuv|ycbcr)(?:444|422|420))', space, re.I):
		values['OutColorSpace'] = space
	values['DeepColorMode'] = nodes.get('colordepth') or s.video.get('hdmi_colordepth')
	path = cale(root, 'dev/hi_hdmi')
	native = {}
	if os.path.exists(path) and not (s.hdmi0 and s.vo and s.ao and s.edid):
		native = _procFundal(_citeste_hi, path) or {}
		_legatura(s, native)
	_legatura(s, values)
	if _da(s.hdmi0.val('HotPlug', 'HWStatus')) is False:
		s.edid, s.moduri, s.sunet_tv, s.sink = {}, [], [], Perechi(None)
		s.cec_addr, s.preferat, s.tmds_max = None, None, 0
		return
	if s.edid:
		return
	raw = native.get('edid')
	for rel in (EDID_BINAR, STB_HDMI + '/edid', 'proc/stb/video/edid'):
		if _edid_bytes(raw):
			break
		if os.path.isfile(cale(root, rel)):
			raw = citeste_binar(cale(root, rel))
	if not _edid_bytes(raw):
		import glob
		disconnected = False
		for connector in sorted(glob.glob(cale(root, 'sys/class/drm/card*-HDMI-*'))):
			connected = _stare_cablu(citeste_text(os.path.join(connector, 'status')))
			if connected is False:
				disconnected = True
			else:
				raw = citeste_binar(os.path.join(connector, 'edid'))
				if connected or _edid_bytes(raw):
					_completeaza(s.hdmi0, {'HotPlug': connected})
					break
		else:
			if disconnected and not s.hdmi0.val('HotPlug'):
				_completeaza(s.hdmi0, {'HotPlug': False})
				s.moduri = []
	_capabilitati(s, raw)


def _supliment_am(s):
	am = s.amhdmi
	if am['tranzitie'] or not am['proaspat'] or am['conectat'] is not True:
		return
	def read(name):
		return (am['texte'].get(AMHDMI + '/' + name) or '').strip()
	values = _hdcp(read('hdcp_mode'))
	values.update(HDCPAuthStatus=read('hdcp_auth'), HdrEotfType=read('hdr_status'),
		CECEnable=read('cec_enabled'))
	_legatura(s, values)
	if s.edid:
		_capabilitati(s, read('rawedid').encode('ascii'))
	if not s.moduri:
		return
	hdr = _am_config(read('hdr_cap'))
	depths = re.findall(r'\b(8|10|12|16)bit\b', read('dc_cap'), re.I)
	_completeaza(s.sink, {'HdrEotfSt2084': hdr.get('smptest2084'),
		'HdrEotfHLG': hdr.get('hybridloggamma') or hdr.get('hlg'),
		'DeepColor': str(max(map(int, depths))) + 'BIT' if depths else None})


class Stare(object):
	"""Everything read during a refresh. Missing fields remain empty; `gasit` says if anything arrived."""

	def __init__(self):
		self.hdmi0 = Perechi(None)
		self.vo = Perechi(None)
		self.ao = Perechi(None)
		self.sink = Perechi(None)
		self.disp = Perechi(None)
		self.evenimente = {}
		self.edid = {}
		self.moduri = []
		self.sunet_tv = []
		self.video = {}
		self.vmpeg = {}
		self.audio = {}
		self.texte = {}            # relative path -> raw text (for raw page)
		self.cheie_conectare = None
		self.fara_msp = False        # /proc/msp is completely missing (HDMI driver is not HiSilicon msp: ZGEMMA H8.2H Plus, Broadcom)
		self.backend = None
		self.amhdmi = None
		self.sursa = None
		self.preferat = None
		self.tmds_max = 0
		self.cec_addr = None
		self.msp = 'proc/msp'

	@property
	def gasit(self):
		if getattr(self, 'windows', None):
			return True
		return bool(self.edid or self.amhdmi or self.hdmi0 or self.vo or self.ao or self.sink or self.disp or any(self.video.values())
			or any(self.vmpeg.values()))


def _cheie_conectare(hdmi0, ev):
	"""Changes only when the cable is connected/disconnected or the TV changes; then EDID is re-read."""
	return (hdmi0.val('HotPlug', 'HWStatus'), hdmi0.val('Rsen', 'HWStatus'), ev.get('HPD'), ev.get('UnHPD'),
		ev.get('RsenCon'), ev.get('RsenDis'), ev.get('EdidFail'))


def citeste(radacina='/', anterior=None, brut=False):
	"""Reads HDMI status under `radacina`. `anterior` = status from last read: if nothing connected or
	disconnected in the meantime, what the TV accepts (hdmi0_sink, longest file) is not read again. `brut`
	= also reads entire /proc/stb folders, for the raw page. Does not throw exceptions."""
	import sys
	if sys.platform == 'win32' and radacina == '/':
		from Components.HdsWindowsInfo import textPagina
		s = Stare()
		s.windows = textPagina('hdmi', _t)
		return s
	s = Stare()
	for rel in ('proc/msp', 'proc/hisi/msp', 'proc/hisi'):
		if any(os.path.isfile(cale(radacina, rel + '/' + n)) for n in ('hdmi0', 'hdmi0_vo', 'hdmi0_sink', 'hdmi0_ao')):
			s.msp = rel
			break
	s.fara_msp = not os.path.isdir(cale(radacina, s.msp))
	s.sursa = os.path.realpath(radacina or '/')
	if are_amhdmi(radacina):
		s.backend = 'amhdmitx'
		s.fara_msp = True
		s.amhdmi = citeste_amhdmi(radacina, detalii=True)
		s.texte = s.amhdmi['texte']
		s.cheie_conectare = s.amhdmi['cheie_conectare']
		s.edid, s.moduri, s.sunet_tv = s.amhdmi['edid'], s.amhdmi['moduri_tv'], s.amhdmi['sunet_tv']
		# Settings and decoder only, no probing of another backend's driver.
		s.video = citeste_dosar(cale(radacina, STB_VIDEO), ('videomode',))
		s.vmpeg = citeste_dosar(cale(radacina, STB_VMPEG), ('xres', 'yres', 'progressive', 'framerate', 'gamma'))
		_supliment_am(s)
		return s
	s.backend = 'msp' if not s.fara_msp else 'stb'
	def msp(rel):
		if not s.fara_msp:
			return citeste_text(cale(radacina, rel.replace('proc/msp', s.msp)))
	try:
		t = msp(HDMI0)
		s.texte[HDMI0] = t
		s.hdmi0 = Perechi(t)
		s.evenimente = evenimente(t)
		s.cheie_conectare = _cheie_conectare(s.hdmi0, s.evenimente) if s.hdmi0 else None

		t = msp(HDMI0_VO)
		s.texte[HDMI0_VO] = t
		s.vo = Perechi(t, doua_coloane=True)
		t = msp(HDMI0_AO)
		s.texte[HDMI0_AO] = t
		s.ao = Perechi(t, doua_coloane=True)

		# (a past read that found nothing is not kept: retried at every refresh)
		if (anterior is not None and anterior.backend == s.backend and anterior.msp == s.msp
				and anterior.sursa == s.sursa and anterior.sink and anterior.texte.get(HDMI0_SINK)
				and s.cheie_conectare is not None and anterior.cheie_conectare == s.cheie_conectare):
			s.sink, s.edid, s.moduri, s.sunet_tv = anterior.sink, anterior.edid, anterior.moduri, anterior.sunet_tv
			s.preferat, s.tmds_max, s.cec_addr = anterior.preferat, anterior.tmds_max, anterior.cec_addr
			s.texte[HDMI0_SINK] = anterior.texte.get(HDMI0_SINK)
		else:
			t = msp(HDMI0_SINK)
			s.texte[HDMI0_SINK] = t
			s.sink = Perechi(t)
			if s.sink and _da(s.sink.val('CapIsValid', 'SWStatus')) is False:
				s.sink = Perechi(None)
			else:
				s.moduri = moduri_din_formatcap(t)
				s.sunet_tv = blocuri_sunet(s.sink)
			if s.sink:
				raw = edid_din_text(t)
				s.edid = decodeaza_edid(raw)
				_capabilitati(s, raw)

		# display linked to HDMI (on this receiver disp1; disp0 is analog output)
		for i, rel in enumerate(DISP):
			t = msp(rel)
			s.texte[rel] = t
			p = Perechi(t, una_pe_rand=True)
			if p and ('HDMI' in (p.val('Interface') or '').upper() or (i == len(DISP) - 1 and not s.disp)):
				if not s.disp:
					s.disp = p
			if s.disp and not brut:
				break

		# on some SF8008 boards reading these two stops the kernel (hi_dvb), like audio files: raw page skips them
		s.video = citeste_dosar(cale(radacina, STB_VIDEO), None if brut else ('videomode', 'videomode_preferred',
				'hdmi_colorspace', 'hdmi_colordepth', 'hdmi_colorimetry', 'hdmi_hdrtype'),
			_noduri().VIDEO_OPRITE_HISILICON if not s.fara_msp or os.path.exists(cale(radacina, 'dev/hi_hdmi')) else ())
		s.vmpeg = citeste_dosar(cale(radacina, STB_VMPEG), None if brut else ('xres', 'yres', 'progressive', 'framerate', 'gamma'))
		s.audio = citeste_sunet(radacina, brut, not s.fara_msp)
		if brut:
			s.texte[STB_HDMI] = _text_dosar(citeste_dosar(cale(radacina, STB_HDMI)))
		if not s.moduri and s.video.get('videomode_preferred'):
			for tok in s.video['videomode_preferred'].split():
				m = mod_tv(tok)
				if m and m not in s.moduri:
					s.moduri.append(m)
		_supliment(s, radacina)
	except Exception as e:
		print('[HdsHdmiDate] citire: %s' % e)
	return s


def _text_dosar(valori):
	if not valori:
		return None
	return '\n'.join('%s: %s' % (k, v) for k, v in sorted(valori.items()))


def citeste_sunet(radacina, brut, msp=False):
	"""Audio files. On HiSilicon only *_choices lists are read: on some SF8008 boards reading the others stops the kernel
	(proc_audio_*_read from hi_dvb, report 481062); ac3 and dts come from what the image wrote, with AC3 / DTS empty ("unwritten")
	as long as nothing was written."""
	dosar = cale(radacina, STB_AUDIO)
	if not msp and not os.path.isdir(cale(radacina, 'proc/msp')):
		# Never expand a native H8 audio read to all nodes on the raw page.
		return citeste_dosar(dosar, None if brut and not os.path.exists(cale(radacina, 'dev/hi_hdmi')) else ('ac3', 'dts'))
	try:
		nume = sorted(os.listdir(dosar))
	except Exception:
		return {}
	rez = citeste_dosar(dosar, [n for n in nume if not _noduri().nodOprit('audio/' + n, True)]) if brut else {}
	try:
		from Components.AVSwitch import AUDIO_SCRIS
	except Exception:
		AUDIO_SCRIS = {}
	for n in ('ac3', 'dts'):
		if n in nume:
			rez[n] = AUDIO_SCRIS.get(n, '')
	return rez


def pagini_brute(stare):
	"""[(translated title, absolute path on receiver, text)] for raw page; only sources that exist."""
	if getattr(stare, 'windows', None):
		return [(_t('Afișaj Windows'), 'Components/HdsWindowsInfo.py', stare.windows)]  # sursa ca o cale (probe HDI: fara text netradus)
	rez = []
	for titlu, rel, dosar in PAGINI_BRUTE:
		if dosar:
			valori = {STB_VIDEO: stare.video, STB_VMPEG: stare.vmpeg, STB_AUDIO: stare.audio}.get(rel)
			text = _text_dosar(valori) if valori is not None else stare.texte.get(rel)
		else:
			text = stare.texte.get(rel)
		if text and text.strip():
			rez.append((_t(titlu), '/' + rel.replace('proc/msp', stare.msp), text.strip('\n')))
	return rez


# ---------------------------------------------------------------- plain language texts

def _nr(x, zecimale=3):
	"""50.0 -> '50', 59.94 -> '59,94', 23.976 -> '23,976'"""
	t = ('%.*f' % (zecimale, x)).rstrip('0').rstrip('.')
	return t.replace('.', ',')


def text_da_nu(v):
	return {True: _t('Da'), False: _t('Nu')}.get(v) or _t(NECUNOSCUT)


def text_spatiu_culoare(v):
	"""RGB444 / RGB -> RGB; YCbCr444 -> YCbCr 4:4:4; YCBCR422 -> YCbCr 4:2:2; YCbCr420 -> YCbCr 4:2:0"""
	if not v:
		return None
	t = v.strip().upper().replace('_', '').replace(' ', '')
	if t.startswith('RGB'):
		return 'RGB'
	m = re.match(r'^(?:YCBCR|YUV)(4)(4|2)(4|2|0)$', t)
	if m:
		return 'YCbCr %s:%s:%s' % m.groups()
	return v.strip()


def biti_culoare(vo_biti, adancime):
	"""'08 Bit' -> 8; DeepColorMode '24 Bit(OFF)' / '24' -> 8, 30 -> 10, 36 -> 12"""
	n = _intreg(vo_biti) if vo_biti else None
	if n in (8, 10, 12, 16):
		return n
	n = _intreg(adancime) if adancime else None
	if n in (24, 30, 36, 48):
		return n // 3
	if n in (8, 10, 12, 16):
		return n
	return None


def text_cadre(f):
	return None if f is None else _nr(f, 3)


def _rezolutie_iesire(s):
	"""(width, height, 'p'|'i', frequency) for current HDMI output, from the most reliable source."""
	if s.amhdmi is not None:
		return mod_tv(s.amhdmi.get('disp')) or (None, None, None, None)
	lat = inalt = bal = frecv = None
	vt = s.vo.val('VideoTiming', 'VideoAttr') or s.vo.val('CurrentFormat', 'AVIIfno')
	m = re.match(r'^\s*(\d{3,4})\s*[*xX]\s*(\d{3,4})\s*([pPiI])\s*(\d+(?:\.\d+)?)?', vt or '')
	if m:
		lat, inalt, bal = int(m.group(1)), int(m.group(2)), m.group(3).lower()
		frecv = float(m.group(4)) if m.group(4) else None
	if lat is None:
		h, v = _intreg(s.hdmi0.val('HactiveCnt')), _intreg(s.hdmi0.val('VactiveCnt'))
		if h and v:
			lat, inalt = h, v
	if bal is None:
		p = _da(s.hdmi0.val('Progressive'))
		bal = {True: 'p', False: 'i'}.get(p)
	if lat is not None and bal == 'i' and inalt in (240, 288, 540):
		inalt *= 2              # for interlaced, the driver counts the lines of a field
	if frecv is None:
		ceas = _intreg(s.vo.val('PixelClk', 'VideoAttr'))
		ht, vt2 = _intreg(s.hdmi0.val('HsyncTotal')), _intreg(s.hdmi0.val('VsyncTotal'))
		if ceas and ht and vt2:
			frecv = round(ceas * 1000.0 / (ht * vt2) * (2 if bal == 'i' else 1), 2)
	if lat is None or frecv is None or bal is None:
		m = mod_tv(s.video.get('videomode', ''))
		if m:
			lat = lat or m[0]
			inalt = inalt or m[1]
			bal = bal or m[2]
			frecv = frecv or float(m[3])
	return lat, inalt, bal, frecv


def text_mod(mod):
	"""'720p50' -> '720p, 50 Hz'; '1080i' -> '1080i, 60 Hz'; 'pal' -> '576i, 50 Hz'"""
	if not mod:
		return None
	m = mod_tv(mod)
	if not m:
		return mod.strip()
	return '%d%s, %d Hz' % (m[1], m[2], m[3])


def _frecvente(moduri, inaltime, baleiaj):
	f = sorted(set(m[3] for m in moduri if m[1] == inaltime and m[2] == baleiaj and m[0] < 4000))
	return (', '.join(str(x) for x in f) + ' Hz') if f else _t('Nu')


def _text_canale(n):
	if not n:
		return None
	return {1: _t('mono'), 2: _t('stereo'), 6: '5.1', 8: '7.1'}.get(n) or _t('%d canale') % n


def _titlu(text):
	return ('titlu', text)


def _rand(eticheta, valoare, ton=None):
	if valoare is None or valoare == '':
		return ('valoare', eticheta, _t(NECUNOSCUT), STINS)
	return ('valoare', eticheta, valoare, ton or NORMAL)


def coloane(s, ales_in_setari=None):
	"""The three columns of the screen: lists of ('title', text) and ('value', label, value, tone).
	`ales_in_setari` = mode from Settings (config.av.hds_videomode), if the screen knows it."""
	if getattr(s, 'windows', None):
		col = [_titlu(_t('Afișaj Windows'))]
		for line in s.windows.splitlines():
			key, _, value = line.lstrip(' •').partition(':')
			col.append(_rand(key, value.strip()))
		return [col, [], []]
	try:
		c = [_coloana_iesire(s, ales_in_setari), _coloana_legatura(s), _coloana_televizor(s)]
	except Exception as e:
		print('[HdsHdmiDate] coloane: %s' % e)
		return [[_titlu(_t('Ieșire HDMI')), _rand(_t('Stare'), None)], [], []]
	if s.gasit and s.fara_msp:
		c = [_faraNecunoscute(x) for x in c]
		if not s.hdmi0 and not s.amhdmi and not s.edid:
			c[1][:0] = [_titlu(_t('Legătură')), _rand(_t('Detalii'), _t('indisponibile'), STINS)]
	cec = _da(s.hdmi0.val('CECEnable', 'SWStatus'))
	if cec is not None:
		# Keep the entire MSP table on one page when the link column is full.
		row = _rand(_t('CEC'), text_da_nu(cec))
		if len(c[1]) < 18:
			if not c[1] or c[1][0][1] != _t('Legătură'):
				c[1].insert(0, _titlu(_t('Legătură')))
			c[1].insert(1, row)
		else:
			c[2].append(row)
	if s.cec_addr:
		row = _rand(_t('Adresă CEC'), s.cec_addr)
		if len(c[1]) < 18 and c[1] and c[1][0][1] == _t('Legătură'):
			c[1].insert(2, row)
		else:
			c[2].append(row)
	return c


def _faraNecunoscute(col):
	"""Column without "unknown" lines and without titles left with no lines under them."""
	necunoscut = _t(NECUNOSCUT)
	randuri = [r for r in col if not (r[0] == 'valoare' and r[2] == necunoscut and r[3] == STINS)]
	rez = []
	for i, r in enumerate(randuri):
		if r[0] == 'titlu' and (i + 1 >= len(randuri) or randuri[i + 1][0] == 'titlu'):
			continue
		rez.append(r)
	return rez


def _coloana_iesire(s, ales):
	c = []
	lat, inalt, bal, frecv = _rezolutie_iesire(s)
	c.append(_titlu(_t('Ieșire HDMI')))
	c.append(_rand(_t('Rezoluție'), ('%d x %d' % (lat, inalt)) if lat and inalt else None))
	if frecv and bal == 'i':
		# 1080i50 = 50 fields per second, i.e., 25 full frames
		cadre = _t('%s (%s câmpuri)') % (text_cadre(frecv / 2.0), text_cadre(frecv))
	else:
		cadre = text_cadre(frecv)
	c.append(_rand(_t('Cadre pe secundă'), cadre))
	c.append(_rand(_t('Baleiaj'), {'p': _t('Progresiv'), 'i': _t('Întrețesut')}.get(bal)))
	ales = ales or s.video.get('videomode')
	ton = None
	m = mod_tv(ales or '')
	# resolution and scan only: frequency (50/60 Hz) is changed by the driver itself based on channel (videomode_50hz/60hz)
	if m and inalt and bal and (m[1] != inalt or m[2] != bal):
		ton = ATENTIE          # output is not what was chosen in settings
	c.append(_rand(_t('Ales în setări'), text_mod(ales), ton))
	tmds = (s.hdmi0.val('TMDSMode', 'HWStatus') or '').upper().replace(' ', '')
	mt = re.match(r'^HDMI(\d)\.?(\d)', tmds)
	if mt:
		tmds_text = 'HDMI %s.%s' % mt.groups()
	elif tmds.startswith('DVI'):
		tmds_text = _t('DVI, fără sunet')
	else:
		tmds_text = None
	c.append(_rand(_t('Semnal TMDS'), tmds_text))
	ceas = _intreg(s.vo.val('PixelClk', 'VideoAttr'))
	c.append(_rand(_t('Frecvența pixelilor'), (_nr(ceas / 1000.0, 3) + ' MHz') if ceas else None))

	c.append(_titlu(_t('Culoare')))
	c.append(_rand(_t('Spațiu de culoare'), text_spatiu_culoare(s.vo.val('OutColorSpace', 'VedioPath', 'VideoPath')
		or (s.amhdmi or {}).get('out_color') or s.hdmi0.val('OutColorSpace', 'APPAttr'))))
	b = biti_culoare(s.vo.val('OutBitDepth', 'VedioPath', 'VideoPath'), s.vo.val('DeepColorMode', 'VedioPath', 'VideoPath')
		or s.hdmi0.val('DeepColorMode', 'APPAttr'))
	if s.amhdmi is not None:
		b = s.amhdmi.get('adancime')
	c.append(_rand(_t('Adâncime de culoare'), (_t('%d biți') % b) if b else None))
	q = (s.vo.val('OutQuantization', 'VedioPath', 'VideoPath') or '').upper()
	c.append(_rand(_t('Niveluri'), _t('limitate (16-235)') if q.startswith('LIMIT') else (_t('complete (0-255)') if q.startswith('FULL') else None)))
	col = s.vo.val('Colorimetry', 'VideoAttr') or ''
	mc = re.search(r'BT\.?\s*(709|601|2020)', col.upper())
	c.append(_rand(_t('Colorimetrie'), ('BT.%s' % mc.group(1)) if mc else (col.strip() or None)))
	hdr = _text_hdr_acum(s)
	c.append(_rand(_t('HDR acum'), hdr))
	if not hdr and s.video.get('hdmi_hdrtype'):
		v = s.video['hdmi_hdrtype']
		c.append(_rand(_t('HDR în setări'), _t('automat') if v == 'auto' else v))
	if not col and s.video.get('hdmi_colorimetry'):
		v = s.video['hdmi_colorimetry']
		c.append(_rand(_t('Colorimetrie în setări'), _t('automat') if v == 'auto' else v))

	c.append(_titlu(_t('Imaginea decodată acum')))
	xr, yr = _intreg(s.vmpeg.get('xres'), 16), _intreg(s.vmpeg.get('yres'), 16)
	if xr == 0 or yr == 0:
		c.append(_rand(_t('Rezoluția canalului'), _t('nicio imagine'), STINS))
	else:
		c.append(_rand(_t('Rezoluția canalului'), ('%d x %d' % (xr, yr)) if xr and yr else None))
	p = _da(s.vmpeg.get('progressive'))
	c.append(_rand(_t('Baleiaj'), {True: _t('Progresiv'), False: _t('Întrețesut')}.get(p)))
	fr = _intreg(s.vmpeg.get('framerate'))
	c.append(_rand(_t('Cadre pe secundă'), text_cadre(fr / 1000.0 if fr and fr > 1000 else fr) if fr else None))
	if xr != 0 and yr != 0:
		c.append(_rand(_t('HDR în canal'), text_gama(s.vmpeg.get('gamma'))))
	return c


# decoded image gamut, from /proc/stb/vmpeg/0/gamma (hexadecimal, as in decoder.cpp): same values as decoder
# event 17 (0 traditional SDR gamut, 1 traditional HDR gamut, 2 SMPTE ST 2084 = HDR10, 3 HLG)
GAMA = {0: N_('Nu (SDR)'), 1: 'HDR', 2: 'HDR10', 3: 'HLG'}


def text_gama(v):
	text = GAMA.get(_intreg(v, 16))
	return _t(text) if text == GAMA[0] else text      # only No (SDR) has words; HDR, HDR10 and HLG remain


def _text_hdr_acum(s):
	t = (s.disp.val('ActualDispOutType') or s.vo.val('HdrEotfType', 'HDRAttr') or '').upper()
	mod = (s.vo.val('HdrMode', 'HDRAttr') or '').upper()
	if t in ('HDR10PLUS', 'HDR10+'):
		return 'HDR10+'
	if 'DOLBY' in t:
		return 'Dolby Vision'
	if 'HLG' in t:
		return 'HLG'
	if '2084' in t or 'HDR10' in t or t == 'HDR':
		return 'HDR10'
	if t.startswith('SDR') or mod == 'DISABLE':
		return _t('Nu (SDR)')
	return None


def _coloana_legatura(s):
	c = []
	h = s.hdmi0
	c.append(_titlu(_t('Legătură')))
	cablu = s.amhdmi['conectat'] if s.amhdmi is not None else _da(h.val('HotPlug', 'HWStatus'))
	c.append(_rand(_t('Cablu HDMI'), {True: _t('conectat'), False: _t('neconectat')}.get(cablu), BUN if cablu else RAU))
	tv = _da(h.val('Rsen', 'HWStatus'))
	c.append(_rand(_t('Televizorul răspunde'), text_da_nu(tv) if tv is not None else None, BUN if tv else ATENTIE))
	iesire = _da(h.val('PhyOutputEnable', 'HWStatus'))
	mut = _da(h.val('AvMute', 'HWStatus'))
	if iesire is None and mut is None and h.val('VideoEnable') is not None:
		c.append(_rand(_t('Ieșire video activă'), text_da_nu(_da(h.val('VideoEnable')))))
	if iesire is None and mut is None:
		semnal = None
	elif iesire is False:
		semnal = (_t('Nu, ieșirea e oprită'), RAU)
	elif mut:
		semnal = (_t('Nu, imaginea e oprită'), RAU)
	else:
		semnal = (_t('Da'), BUN)
	c.append(_rand(_t('Semnal trimis'), semnal[0] if semnal else None, semnal[1] if semnal else None))

	if s.tmds_max and not s.sink.val('MaxTMDSClock(MHz)'):
		c.append(_rand(_t('TMDS maxim TV'), '%d MHz' % s.tmds_max))
	ev = s.evenimente
	c.append(_titlu(_t('Evenimente de la pornire')))
	c.append(_rand(_t('Conectări'), str(ev['HPD']) if 'HPD' in ev else None))
	c.append(_rand(_t('Deconectări'), str(ev['UnHPD']) if 'UnHPD' in ev else None))
	if 'ErrTotal' in ev:
		n = ev['ErrTotal']
		detalii = []
		if ev.get('EdidFail'):
			detalii.append('EDID %d' % ev['EdidFail'])
		if ev.get('HdcpFail'):
			detalii.append('HDCP %d' % ev['HdcpFail'])
		text = str(n) + (' (%s)' % ', '.join(detalii) if detalii else '')
		c.append(_rand(_t('Erori'), text, ATENTIE if n else None))
	else:
		c.append(_rand(_t('Erori'), None))

	c.append(_titlu(_t('Protecție la copiere (HDCP)')))
	activ = _da(h.val('HDCPEnable', 'SWStatus'))
	c.append(_rand(_t('HDCP pornit'), text_da_nu(activ) if activ is not None else None))
	versiune = (h.val('HDCPMode', 'SWStatus') or '').upper()
	mv = re.search(r'(\d)\.(\d)', versiune)
	auto = (h.val('enHDCPMode', 'APPAttr') or '').upper() == 'AUTO'
	if mv:
		versiune = '%s.%s' % mv.groups()
		if auto:
			versiune = _t('%s, aleasă automat') % versiune
	c.append(_rand(_t('Versiune'), versiune if mv else None))
	auth = _da(h.val('HDCPAuthStatus', 'SWStatus'))
	cod = (h.val('HDCPErrCode', 'SWStatus') or '').strip()
	if auth:
		a = (_t('reușită'), BUN)
	elif auth is False and (cod.upper() in ('', 'UNDO', 'NONE', 'NO_ERR', 'NOERR') or activ is False):
		a = (_t('nu s-a cerut'), None)
	elif auth is False:
		a = (_t('eșuată (%s)') % cod, RAU)
	else:
		a = (None, None)
	c.append(_rand(_t('Autentificare'), a[0], a[1]))

	c.append(_titlu(_t('Sunet HDMI')))
	ao = s.ao
	pornit = s.amhdmi['sunet']['activ'] if s.amhdmi is not None else _da(ao.val('AudioEnable', 'AudioPath'))
	mut = _da(ao.val('AudioMute', 'AudioPath'))
	if pornit is None and mut is None:
		trimis = (None, None)
	elif pornit is False:
		trimis = (_t('Nu, sunetul HDMI e oprit'), RAU)
	elif mut:
		trimis = (_t('Nu, sunetul e oprit'), ATENTIE)
	else:
		trimis = (_t('Da'), BUN)
	c.append(_rand(_t('Sunet trimis'), trimis[0], trimis[1]))
	fmt = (ao.val('CodeType', 'AudioAttr') or '').strip().upper()
	if s.amhdmi is not None:
		fmt = s.amhdmi['sunet']['format'] or ''
	c.append(_rand(_t('Format'), FORMATE_SUNET.get(fmt, fmt or None)))
	canale = s.amhdmi['sunet']['canale'] if s.amhdmi is not None else _intreg(ao.val('ChannelCnt', 'AudioAttr'))
	c.append(_rand(_t('Canale'), _text_canale(canale)))
	frec = _intreg(ao.val('SampleFreq', 'AudioAttr'))
	adanc = _intreg(ao.val('SampleDepth', 'AudioAttr'))
	if s.amhdmi is not None:
		frec, adanc = s.amhdmi['sunet']['frecventa'], s.amhdmi['sunet']['biti']
	if frec and adanc:
		es = _t('%s kHz, %d biți') % (_nr(frec / 1000.0, 1), adanc)
	elif frec:
		es = _nr(frec / 1000.0, 1) + ' kHz'
	else:
		es = None
	c.append(_rand(_t('Eșantionare'), es))
	c.append(_rand(_t('AC3 / DTS în setări'), text_setari_sunet(s.audio)))
	return c


# what the image writes in /proc/stb/audio/ac3 and dts (A/V Settings, AUDIO key)
SETARI_SUNET = {'downmix': N_('stereo'), 'passthrough': N_('neschimbat'), 'multichannel': N_('PCM multicanal')}


def text_setari_sunet(audio):
	"""AC3 and DTS in a single line (second column already has 18 lines, as many as fit in the skin): 'stereo / unchanged'; an
	empty file (unwritten since boot, as `dts` was on the receiver) appears as 'unwritten', a missing one as 'missing'"""
	if 'ac3' not in audio and 'dts' not in audio:
		return None
	texte = []
	for nume in ('ac3', 'dts'):
		if nume not in audio:
			texte.append(_t('lipsă'))
		else:
			v = (audio[nume] or '').lower()
			texte.append(_t(SETARI_SUNET[v]) if v in SETARI_SUNET else (v or _t('nescris')))
	return ' / '.join(texte)


def _coloana_televizor(s):
	c = [_titlu(_t('Televizor'))]
	sk = s.sink
	c.append(_rand(_t('Nume'), s.edid.get('nume')))
	cod = s.edid.get('producator') or (sk.val('ManufacturerName', 'BasicCap') or '').strip().upper() or None
	c.append(_rand(_t('Producător'), (PRODUCATORI.get(cod) or (_t('cod %s') % cod)) if cod else None))
	an = s.edid.get('an') or _intreg(sk.val('YearOfManufacture', 'BasicCap'))
	c.append(_rand(_t('An de fabricație'), str(an) if an and 1990 < an < 2200 else None))
	nat = mod_tv((sk.val('NativeFormat', 'VidoCap', 'VideoCap') or '').split(' ')[0])
	if s.amhdmi is not None:
		nat = s.amhdmi['nativ']
	nat = nat or s.preferat
	c.append(_rand(_t('Rezoluție nativă'), ('%d x %d, %d Hz' % (nat[0], nat[1], nat[3])) if nat else None))
	h20 = _da(sk.val('HDMI2.0Support', 'BasicCap'))
	h14 = _da(sk.val('HDMI1.4Support', 'BasicCap'))
	ceas = _intreg(sk.val('MaxTMDSClock(MHz)', 'BasicCap'))
	ver = '2.0' if h20 else ('1.4' if h14 else None)
	c.append(_rand(_t('Versiune HDMI'), (ver + ((', %d MHz' % ceas) if ceas else '')) if ver else None))
	if s.moduri:
		c.append(_rand('2160p (4K)', _frecvente(s.moduri, 2160, 'p')))
		c.append(_rand('1080p', _frecvente(s.moduri, 1080, 'p')))
		c.append(_rand('1080i', _frecvente(s.moduri, 1080, 'i')))
		c.append(_rand('720p', _frecvente(s.moduri, 720, 'p')))
		sd = []
		for inalt, bal in ((576, 'p'), (576, 'i'), (480, 'p'), (480, 'i')):
			if any(m[1] == inalt and m[2] == bal for m in s.moduri):
				sd.append('%d%s' % (inalt, bal))
		c.append(_rand('SD', ', '.join(sd) if sd else _t('Nu')))
	else:
		c.append(_rand(_t('Moduri acceptate'), None))
	c.append(_rand('HDR', _text_hdr_tv(s)))
	c.append(_rand(_t('Culoare'), _text_culoare_tv(sk)))
	if s.sunet_tv:
		for i, b in enumerate(s.sunet_tv):
			text = b['format'] + ((' ' + _text_canale(b['canale'])) if b.get('canale') else '')
			label = _t('Sunet') if i == 0 else ''
			if i == 4:
				label = _t('și altele (%d)') % (len(s.sunet_tv) - 4)
			c.append(_rand(label, text))
	else:
		c.append(_rand(_t('Sunet'), None))
	return c


def _text_hdr_tv(s):
	d, sk = s.disp, s.sink
	hdr10 = _da(d.val('bHdr10Support'))
	hlg = _da(d.val('bHlgSupport'))
	dv = _da(d.val('bDolbySupport'))
	if hdr10 is None:
		hdr10 = _da(sk.val('HdrEotfSt2084', 'HdrCap'))
	if hlg is None:
		hlg = _da(sk.val('HdrEotfHLG', 'HdrCap'))
	if dv is None:
		oui = (sk.val('DolbyOUI', 'DolbyCap') or '').strip().lower()
		dv = None if not oui else oui not in ('0', '0x0', '0x00', '0x000000')
	if hdr10 is None and hlg is None and dv is None:
		return None
	lista = [n for n, v in (('HDR10', hdr10), ('HLG', hlg), ('Dolby Vision', dv)) if v]
	return ', '.join(lista) if lista else _t('Nu')


def _text_culoare_tv(sk):
	adanc = (sk.val('DeepColor', 'VidoCap', 'VideoCap') or '').upper()
	biti = [int(x) for x in re.findall(r'(\d+)BIT', adanc.replace('_', ''))]
	maxim = max([8] + [b // 3 if b > 16 else b for b in biti]) if adanc or biti else None
	bt2020 = 'BT2020' in (sk.val('Colorimetry', 'VidoCap', 'VideoCap') or '').upper()
	if maxim is None and not bt2020:
		return None
	parti = []
	if maxim:
		parti.append(_t('până la %d biți') % maxim)
	if bt2020:
		parti.append('BT.2020')
	return ', '.join(parti)


def text_actualizat(secunde, interval=2.0):
	"""Bottom row: how old the last successful read is, rounded up to the next second (screen writes it once
	per second and re-reads at 2s, so it normally alternates "1s ago" and "2s ago"). When reads fail, the
	number grows and the reason is stated. None = no successful read since opening."""
	if secunde is None:
		return _t('Starea HDMI nu s-a putut citi')
	n = int(max(0.0, secunde) + 0.25) + 1       # 0.25s tolerance for heartbeat arriving slightly early
	if secunde > 2.5 * interval:
		return _t('Actualizat acum %d s, starea HDMI nu se mai poate citi') % n
	return _t('Actualizat acum %d s') % n
