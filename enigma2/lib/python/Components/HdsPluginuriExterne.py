# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""External plugin feed (0.6.6): plugins sourced from others, built by Monea Software
from their public source, one folder per processor architecture on our server (where the image feed also resides). Each
image base has its own folder, as packages from one base do not work on another (same opkg architecture):
  0.7.x (OE-Alliance 6.0, Python 3.14, OpenSSL 4): https://stb.hdsatelit.com/feed/externe/feed-070/<architecture>
                                                    (and feed-070-proba/<architecture>, for testing only)
  0.6.x (Python 3.13, libssl.so.3), DOSARE_VECHI: https://moneasoftware.com/apps/hdsatelit-enigma2/feed/<architecture>
                                                    and feed-proba/<architecture>
This image never uses an old folder: a source with its address, added by the user or imported from settings
backed up on 0.6.x, is removed from the user's source file (inlocuirea_vechilor), and a list downloaded from an
old address is deleted so opkg does not install from it before the next opkg update.
Our plugin feed remains on stb.hdsatelit.com (Components/HdsActualizari.py, hdsatelit-feed recipe).

Address prior to 0.7.7 (ADRESA_MONEA): https://moneasoftware.com/apps/hdsatelit-enigma2/feed-070/<architecture>, on
shared hosting. The hosting's anti-bot filter sometimes blacklisted a user's address, and opkg received 403: the plugin
list would not download, and every new request from the receiver kept it on the list. Since 0.7.8, the image writes only
our server address (the same files, placed by tools/external-plugins/feed_vps.py at each release)
and no longer touches the hosting; our file written by an older image (with ADRESA_MONEA, or with the server address
after the switch to the backup at that time) is overwritten at the first boot, and the downloaded list remains when
the architecture is the same (same index on both hosts; opkg pulls packages from the source address). ADRESA_MONEA remains
recognized as an external feed (a source added by the user with it is not duplicated by ours). There is no longer a
backup address: a backup on hosting would lead the receiver back to its filter, and when our server goes down, the
image feed goes down too. dupa_update remains for those who call it (Extensions, support) and changes nothing.

The image places it in /etc/opkg/hds-pluginuri-externe.conf itself at interface startup (mytest.py): this is how it arrives
via package update, without flashing (the image layer does not change via update, and the interface restarts anyway after
installation), and in any subsequent image. The architecture is not hardcoded: it is that of the installed base packages
(python3-core, libc6, busybox, opkg; in OE = TUNE_PKGARCH, the same on Amiko Viper 4K V10, V20, V30 and V40:
cortexa15hf-neon-vfpv4), verified in opkg's `arch` list. A receiver with a different processor receives its folder only if the
architecture is in ARHITECTURI_FEED; otherwise, the source is not written. The list is declared in the image, not verified via
network at startup. Its expansion is delivered along with the feed folders, after checking packages and dependencies.

No duplicated sources (opkg errors on two sources with the same name): it is not written when the same name or address is already
in another file in /etc/opkg (added by the user from Extensions > Sources or via command); then our remaining file is
deleted. A file without our header line is not touched. The image's opkg does not verify signatures: the feed is fetched only
via https; Extensions shows it separately, with its name (Components/HdsExtensiiLucru.py).
The module does not depend on enigma, so it can be tested on PC (root parameter)."""
import os
import re
try:
	from urllib.parse import urlsplit
except ImportError:  # Python 2 (only for old tests)
	from urlparse import urlsplit

try:
	from Components import HdsPachete as P
except ImportError:  # probes on PC: module loaded alone, from the Components folder
	import HdsPachete as P

FISIER = '/etc/opkg/hds-pluginuri-externe.conf'
NUME_SURSA = 'pluginuri-externe'
# Address written by the image: our server.
GAZDA = 'stb.hdsatelit.com'
DOSAR = '/feed/externe/feed-070'
ADRESA = 'https://' + GAZDA + DOSAR
# Address written until 0.7.7, on moneasoftware.com hosting: recognized, no longer written.
GAZDA_MONEA = 'moneasoftware.com'
DOSAR_MONEA = '/apps/hdsatelit-enigma2/feed-070'
ADRESA_MONEA = 'https://' + GAZDA_MONEA + DOSAR_MONEA
# folders of old bases (0.6.x) on GAZDA_MONEA, which this image does not use
DOSARE_VECHI = ('/apps/hdsatelit-enigma2/feed', '/apps/hdsatelit-enigma2/feed-proba')
# Our file signature: unchanged, so that files written by previous images are recognized and rewritten.
ANTET = '# HD Satelit: feedul pluginurilor externe (Monea Software, moneasoftware.com). Il scrie imaginea la pornire.'
# Base packages of the image, built for the processor (not for the machine or for all): their Architecture is the
# processor architecture; the first one found decides.
PACHETE_PROCESOR = ('python3-core', 'libc6', 'busybox', 'opkg')
FARA_PROCESOR = ('all', 'any', 'noarch')
# 0.7.9 (EXA7): processor folders accepted for the feed. On a processor outside the list, the source is not written
# (and our remaining file is deleted): a source to a non-existent folder caused opkg update to exit with an error on every
# download (ZGEMMA H8.2H Plus, cortexa7hf-vfp, in 0.7.8: 404), and the user read "Check internet connection". A new folder
# on the server enters here and reaches receivers with the image update. Adding an ABI here does not prove the folder
# is already published or complete. Each ABI has its own folder, no alias between mips32el and mips32el-nf.
ARHITECTURI_FEED = ('cortexa15hf-neon-vfpv4', 'mips32el', 'cortexa7hf-vfp', 'aarch64', 'mips32el-nf', 'sh4')
_ARH = re.compile(r'^[a-z0-9][a-z0-9_\-]{0,63}\Z')
# path of a feed folder: FOLDER/<arch> (public) or FOLDER-proba/<arch>; same on GAZDA_MONEA, with DOSAR_MONEA
_CALE = re.compile(r'^' + re.escape(DOSAR) + r'(-proba)?/([a-z0-9][a-z0-9_\-]{0,63})/?\Z')
_CALE_MONEA = re.compile(r'^' + re.escape(DOSAR_MONEA) + r'(-proba)?/([a-z0-9][a-z0-9_\-]{0,63})/?\Z')
# Addresses in opkg error lines (wget: "Failed to download <address>, wget returned 8.").
_ADRESA_IN_RAND = re.compile(r'https?://[^\s,\'"]+')
_CALE_VECHE = re.compile(r'^(?:%s)/[a-z0-9][a-z0-9_\-]{0,63}/?\Z' % '|'.join(re.escape(d) for d in DOSARE_VECHI))


def _jurnal(text):
	print('[HdsPluginuriExterne] %s' % text)


def _potrivire(adresa):
	try:
		parti = urlsplit(adresa or '')
		gazda = (parti.hostname or '').lower()
	except ValueError:
		return None
	if parti.scheme != 'https' or parti.query or parti.fragment:
		return None
	if gazda == GAZDA:
		return _CALE.match(parti.path or '')
	if gazda == GAZDA_MONEA:
		return _CALE_MONEA.match(parti.path or '')
	return None


def e_feed_extern(adresa):
	"""True for the address of an external plugin feed folder (public or test, on our server or at the
	address until 0.7.7), only via https."""
	return _potrivire(adresa) is not None


def e_feed_extern_public(adresa):
	"""True for a public feed folder (not the test one)."""
	m = _potrivire(adresa)
	return m is not None and not m.group(1)


def e_feed_extern_vechi(adresa):
	"""True for a folder of an external feed of an old base (DOSARE_VECHI), via http or https"""
	try:
		parti = urlsplit(adresa or '')
		gazda = (parti.hostname or '').lower()
	except ValueError:
		return False
	if parti.scheme not in ('http', 'https') or gazda != GAZDA_MONEA:
		return False
	return _CALE_VECHE.match(parti.path or '') is not None


def inlocuirea_vechilor(radacina='/'):
	"""Removes from the user's source file (HdsPachete.FISIER_SURSE_UTILIZATOR) the sources with the address of an old base's
	external feed: packages from there do not work on this image, and its feed is provided by pune_feedul. Returns how many
	sources were removed (0 if there was nothing to remove or the file could not be written)."""
	surse = P.citeste_surse_utilizator(radacina)
	ramase = [(n, a) for n, a in surse if not e_feed_extern_vechi(a)]
	if len(ramase) == len(surse):
		return 0
	motiv = P.scrie_surse_utilizator(ramase, radacina)
	if motiv:
		_jurnal('sursele vechi nu s-au putut scoate')
		return 0
	return len(surse) - len(ramase)


def _sterge_lista(radacina, conf):
	"""Downloaded list of our source (lists_dir/NUME_SURSA), so opkg does not install from the previous address list
	until the next opkg update"""
	try:
		os.remove(os.path.join(P._cale(radacina, conf.lists_dir), NUME_SURSA))
	except OSError:
		pass


def adresa_pentru(arhitectura):
	return '%s/%s' % (ADRESA, arhitectura)


def text_fisier(arhitectura):
	return '%s\nsrc/gz %s %s\n' % (ANTET, NUME_SURSA, adresa_pentru(arhitectura))


def _aceeasi_lista(adresa, arhitectura):
	"""True when the address is the public feed folder for the same architecture, on any host (same index): the list
	downloaded from it remains valid under the new address."""
	m = _potrivire(adresa)
	return m is not None and not m.group(1) and m.group(2) == arhitectura


def arhitectura_procesorului(radacina='/', conf=None):
	"""Processor architecture for opkg packages (e.g., cortexa15hf-neon-vfpv4), from the state of installed base packages
	(PACHETE_PROCESOR), or None when it cannot be determined reliably. Read-only."""
	conf = conf or P.citeste_configurarea(radacina)
	try:
		with open(P._cale(radacina, conf.status_file), 'r', encoding='utf-8', errors='replace') as fh:
			text = fh.read()
	except (IOError, OSError):
		return None
	gasite = {}
	for strofa in text.split('\n\n'):
		cap = strofa.lstrip('\n')
		if not cap.startswith('Package: '):
			continue
		nume = cap[9:].split('\n', 1)[0].strip()
		if nume not in PACHETE_PROCESOR or nume in gasite:
			continue
		campuri = {}
		for rand in cap.split('\n'):
			if ':' in rand and rand[:1] not in ' \t':
				k, v = rand.split(':', 1)
				campuri[k.strip().lower()] = v.strip()
		stare = campuri.get('status', '').split()
		if 'installed' in stare and 'not-installed' not in stare:
			gasite[nume] = campuri.get('architecture', '')
	for nume in PACHETE_PROCESOR:
		arh = gasite.get(nume, '')
		if arh and arh not in FARA_PROCESOR and _ARH.match(arh) and (not conf.arhitecturi or arh in conf.arhitecturi):
			return arh
	return None


def _surse_din_alte_fisiere(radacina):
	"""[(name, address, file)] from all opkg configuration files, except FILE (no deduplication: two sources
	with the same name in different files must both be seen)."""
	rez = []
	fisiere = []
	for p in ('/etc/opkg/opkg.conf', '/etc/opkg.conf'):
		if os.path.isfile(P._cale(radacina, p)):
			fisiere.append(P._cale(radacina, p))
	dosar = P._cale(radacina, '/etc/opkg')
	try:
		for f in sorted(os.listdir(dosar)):
			p = os.path.join(dosar, f)
			if f.endswith('.conf') and p not in fisiere and os.path.isfile(p):
				fisiere.append(p)
	except OSError:
		pass
	al_nostru = os.path.basename(FISIER)
	for p in fisiere:
		if os.path.basename(p) == al_nostru and os.path.dirname(p) == dosar:
			continue
		try:
			with open(p, 'r', encoding='utf-8', errors='replace') as fh:
				randuri = fh.read().splitlines()
		except (IOError, OSError):
			continue
		for r in randuri:
			parti = r.split()
			if len(parti) >= 3 and parti[0] in ('src', 'src/gz'):
				rez.append((parti[1], parti[2], p))
	return rez


def _scrie(cale, text):
	nou = cale + '.nou'
	try:
		dosar = os.path.dirname(cale)
		if not os.path.isdir(dosar):
			os.makedirs(dosar)
		with open(nou, 'w', encoding='utf-8') as fh:
			fh.write(text)
			fh.flush()
			os.fsync(fh.fileno())
		os.replace(nou, cale)
		return None
	except (IOError, OSError) as e:
		try:
			os.remove(nou)
		except OSError:
			pass
		return str(getattr(e, 'strerror', None) or e)


def pune_feedul(radacina='/'):
	"""Writes (or keeps up to date) FILE. Returns (type, detail): type 'written', 'up-to-date', 'duplicated' (the same
	source is in another file; a remaining file of ours was deleted), 'foreign' (FILE exists without HEADER: untouched),
	'no-architecture', 'no-folder' (processor has no folder in the feed, ARHITECTURI_FEED; a remaining file of ours and
	its list were deleted) or 'error'. Does not start anything (the list is downloaded at the next opkg update:
	Extensions on opening, daily update check)."""
	cale = P._cale(radacina, FISIER)
	try:
		with open(cale, 'r', encoding='utf-8', errors='replace') as fh:
			acum = fh.read()
	except (IOError, OSError):
		acum = None
	if acum is not None and not acum.startswith(ANTET):
		return 'strain', ''
	scoase = inlocuirea_vechilor(radacina)
	if scoase:
		_jurnal('surse cu adresa feedului unei baze vechi scoase: %d' % scoase)
	for nume, adresa, fisier in _surse_din_alte_fisiere(radacina):
		if e_feed_extern_vechi(adresa) and nume != NUME_SURSA:
			# In a foreign file (added via command): not touched, but does not replace this base's feed.
			_jurnal('o sursa straina are adresa feedului unei baze vechi: %s' % os.path.basename(fisier))
			continue
		if nume == NUME_SURSA or e_feed_extern_public(adresa):
			if acum is not None:
				try:
					os.remove(cale)
				except OSError as e:
					return 'eroare', str(e)
			return 'dublat', fisier
	conf = P.citeste_configurarea(radacina)
	arh = arhitectura_procesorului(radacina, conf)
	if not arh:
		return 'fara-arhitectura', ''
	if arh not in ARHITECTURI_FEED:
		if acum is not None:
			try:
				os.remove(cale)
			except OSError as e:
				return 'eroare', str(e)
			_sterge_lista(radacina, conf)
		return 'fara-dosar', arh
	text = text_fisier(arh)
	if acum == text:
		return 'la-zi', arh
	eroare = _scrie(cale, text)
	if eroare:
		return 'eroare', eroare
	if acum is not None and not _aceeasi_lista(_adresa_din_fisier(acum), arh):
		# Different architecture, test folder, or old base file: old list is no longer valid. From the address until
		# 0.7.7, for the same architecture, the list remains (same index), so Extensions and modules do not lose it.
		_sterge_lista(radacina, conf)
	return 'scris', arh


def _adresa_din_fisier(text):
	"""Address of our source from the file text (None if not present)."""
	for rand in (text or '').splitlines():
		parti = rand.split()
		if len(parti) >= 3 and parti[0] in ('src', 'src/gz') and parti[1] == NUME_SURSA:
			return parti[2]
	return None


def adrese_cazute(linii):
	"""Addresses that opkg says it could not download ("Failed to download ..." lines)."""
	rez = []
	for rand in linii or ():
		if 'ailed to download' not in rand:
			continue
		for a in _ADRESA_IN_RAND.findall(rand.split('ailed to download', 1)[1]):
			a = a.rstrip('.:;)')
			if a not in rez:
				rez.append(a)
	return rez


def dupa_update(linii, radacina='/'):
	"""Called after an `opkg update` with an error code (Components/HdsExtensiiLucru.treciPeRezerva, support). Until 0.7.7,
	it moved the source here to our server when hosting went down; now the source is on our server and has nowhere
	to move, so it always returns False (the caller does not start another opkg update). Does not raise exceptions."""
	return False


# /etc/opkg/all-feed.conf, where plugins written for OE-Alliance images find it: first line "src/gz
# <image>-all <address>"; some plugins take the image name from it, using the second word of the line or cut -d'-'
# -f1, and fail to load at all when it is missing. For us, sources are in hdsatelit-feed.conf, so the source line
# here is a note (#src/gz ...), which opkg and image tools do not read: no duplicated source. The image writes
# it before the first plugin read, so it also arrives via package update; an all-feed.conf without
# ANTET_COMPAT (placed by user or package) is not touched. No package should place this file: opkg refuses to install
# over a file that exists and does not belong to any package.
FISIER_ALL = '/etc/opkg/all-feed.conf'
NUME_ALL = 'hdsatelit-all'
ANTET_COMPAT = '# HD Satelit: nota pentru pluginurile scrise pentru alte imagini. O scrie imaginea la pornire.'


def text_all_feed(adresa=None):
	"""Content of all-feed.conf: note with the format of an OE-Alliance source (second word: NUME_ALL), then ANTET_COMPAT."""
	nota = '#src/gz %s %s' % (NUME_ALL, adresa) if adresa else '#src/gz %s' % NUME_ALL
	return '%s\n%s\n# Sursele de pachete sunt in hdsatelit-feed.conf; randul de sus e numai o nota, opkg nu-l citeste.\n' % (
		nota, ANTET_COMPAT)


# /etc/issue and /etc/issue.net: the first line is "hdsatelit <version> \n \l" (in issue.net "... %h"), written by the base-files
# package with the image version from the stick. base-files does not change via package update (oe-build/feed_actualizare.py,
# TIPARE_IMAGINE_NOUA), so after updates, the base version remained (0.7.0 or 0.7.1 on receivers with 0.7.6), and plugins that take
# the version from there (second word of the line) and the crash log (main/bsod.cpp, issue.net) saw the old one. At startup, the
# image puts the running version in its place (the version= line from /etc/image-version, like the About screen); the rest
# of the file remains byte for byte. A file that does not start with "hdsatelit <version>" (changed by user or another package)
# is not touched, a missing one is not created, and one already up to date is not rewritten (no flash write at startup).
FISIERE_ISSUE = ('/etc/issue', '/etc/issue.net')
_RAND_ISSUE = re.compile(br'\Ahdsatelit[ \t]+([0-9]{1,3}(?:\.[0-9]{1,3}){1,3})(?=[ \t\r\n]|\Z)')
_ISSUE_MAX = 4096


def versiune_care_ruleaza(radacina='/'):
	"""Running image version ("0.7.6", "0.3.10") from the version= line of /etc/image-version (16 or 19 digits,
	Components/HdsJurnalVersiuni.py); "" for a missing or corrupted file and for a test build."""
	try:
		from Components import HdsJurnalVersiuni as J
	except ImportError:  # probes on PC: module loaded alone, from the Components folder
		import HdsJurnalVersiuni as J
	return J.versiune_din_build(J.build_curent(P._cale(radacina, J.IMAGE_VERSION)))


def _scrie_octeti(cale, date):
	"""Replaces the file at once (file.new, then rename), with the permissions of the old one. None or error text."""
	nou = cale + '.nou'
	try:
		mod = os.stat(cale).st_mode & 0o7777
		with open(nou, 'wb') as fh:
			fh.write(date)
			fh.flush()
			os.fsync(fh.fileno())
		os.chmod(nou, mod)
		os.replace(nou, cale)
		return None
	except (IOError, OSError) as e:
		try:
			os.remove(nou)
		except OSError:
			pass
		return str(getattr(e, 'strerror', None) or e)


def pune_versiunea_issue(radacina='/'):
	"""Updates the version in /etc/issue and /etc/issue.net (see above). Returns the list of written files; does not raise exceptions."""
	scrise = []
	try:
		versiune = versiune_care_ruleaza(radacina)
	except Exception as e:
		_jurnal('issue: versiunea imaginii: %s' % e)
		return scrise
	if not versiune:
		return scrise
	nou_v = versiune.encode('ascii')
	for fisier in FISIERE_ISSUE:
		cale = P._cale(radacina, fisier)
		try:
			if os.path.islink(cale) or not os.path.isfile(cale):
				continue
			with open(cale, 'rb') as fh:
				acum = fh.read(_ISSUE_MAX + 1)
			if len(acum) > _ISSUE_MAX:
				continue
			m = _RAND_ISSUE.match(acum)
			if not m or m.group(1) == nou_v:
				continue
			eroare = _scrie_octeti(cale, acum[:m.start(1)] + nou_v + acum[m.end(1):])
		except Exception as e:
			eroare = str(e)
		if eroare:
			_jurnal('%s: %s' % (fisier, eroare))
		else:
			scrise.append(fisier)
	return scrise


def pune_fisierele_compat(radacina='/'):
	"""Put or keep up to date all-feed.conf (see above) and the version in /etc/issue and /etc/issue.net (pune_versiunea_issue),
	before the first plugin reading (Components/PluginComponent.py). Without /etc/opkg/opkg.conf (not a receiver, e.g.,
	PC tests) it writes nothing. Returns the list of written files."""
	scrise = []
	if not os.path.isfile(P._cale(radacina, '/etc/opkg/opkg.conf')):
		return scrise
	# Issue before the returns below: a foreign or already up-to-date all-feed.conf does not stop the version.
	scrise.extend(pune_versiunea_issue(radacina))
	cale = P._cale(radacina, FISIER_ALL)
	try:
		with open(cale, 'r', encoding='utf-8', errors='replace') as fh:
			acum = fh.read()
	except (IOError, OSError):
		acum = None
	if acum is not None and ANTET_COMPAT not in acum:
		return scrise
	adresa = None
	for nume, adr, _f in _surse_din_alte_fisiere(radacina):
		if nume == NUME_ALL:
			adresa = adr
			break
	text = text_all_feed(adresa)
	if acum == text:
		return scrise
	eroare = _scrie(cale, text)
	if eroare:
		_jurnal('all-feed.conf: %s' % eroare)
	else:
		scrise.append(FISIER_ALL)
	return scrise


def porneste(radacina='/'):
	"""From mytest.py, at startup. Startup does not depend on it."""
	try:
		fel, detaliu = pune_feedul(radacina)
	except Exception as e:
		_jurnal('eroare: %s' % e)
		return None
	if fel != 'la-zi':
		_jurnal('%s %s' % (fel, detaliu))
	return fel
