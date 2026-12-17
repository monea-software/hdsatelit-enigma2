# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Datele gestionarului de extensii (Screens/HdsExtensii.py). Doar in imaginea HDSatelit.

Citeste direct, fara comenzi, fisierele pe care opkg le tine pe receptor:
  - configurarea (/etc/opkg/*.conf): sursele (src, src/gz), arhitecturile, dosarele, verificarea semnaturii;
  - listele descarcate de `opkg update` (un fisier Packages pe sursa, in lists_dir);
  - starea pachetelor instalate (status_file) si fisierele fiecarui pachet (info_dir/<pachet>.list).
Instalarea, stergerea si actualizarea le face tot opkg (Components/Ipkg.py, fara shell); aici nu se porneste nimic.

Siguranta: textele din liste (nume, descrieri) sunt doar afisate. Un pachet se poate instala numai daca numele lui
trece de nume_valid() si exista intr-o sursa configurata (a HD Satelit sau una adaugata de utilizator in
/etc/opkg/hds-surse-utilizator.conf, scrisa doar de aici, cu nume si adrese verificate); un fisier .ipk doar de pe
stick, disc, retea sau /tmp. Pachetele din afara sursei HD Satelit sunt aratate ca atare (sursa si adresa).
Modulul nu depinde de enigma, ca sa poata fi incercat si pe PC (parametrul radacina)."""
import os
import posixpath
import re
import stat
import tarfile
import io
import time
import zlib
import hashlib
import sys
from collections import OrderedDict
from threading import RLock, local, main_thread
from sys import getsizeof
try:
	from urllib.parse import urlsplit
except ImportError:  # Python 2 (doar pentru teste vechi)
	from urlparse import urlsplit
try:
	import _thread as _fire
except ImportError:  # Python 2 (doar pentru teste vechi)
	import thread as _fire

def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi daca nu exista (probele de pe PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text
# fisierul care face dintr-un dosar al pachetului un plugin: plugin.py/.pyc/.pyo sau compilat ca modul nativ (plugin.so,
# plugin.cpython-314-<arh>.so, plugin.abi3.so), aceleasi ca PluginComponent.numeFisierePlugin
_DOSAR_PLUGIN = re.compile(r'^(.*?/Plugins/[^/]+/[^/]+)(?:/|$)')
_FISIER_PLUGIN = re.compile(
	r'^(.*?/Plugins/[^/]+/[^/]+)/plugin(?:\.py|\.pyc|\.pyo|\.so|\.cpython-[^/]+\.so|\.abi3\.so)$')
# ceasul pentru durata cautarii: ora receptorului sare la pornire (TDT, NTP), iar „raspunde greu” nu trebuie sa apara
# din saritura (Python 2: time.time)
_ceas = getattr(time, 'monotonic', time.time)

# FIR1512A (15.12.2026): lucratorii care citesc catalogul (Extensii pe televizor si in pagina web, planurile,
# actualizarile) sunt fire Python in procesul enigma2. Tin GIL-ul in felii de 5 ms, iar interfata isi asteapta randul
# dupa fiecare citire de disc: pe Zgemma H8.2H (HiSilicon, ca SF8008) firul catalogului ducea o „tasta” de proba
# (20 os.stat + 1 ms Python, una la 300 ms) de la 13 ms mediana la 44 ms, cu p95 1,5 s (si ast.parse, vezi
# HdsVersiunePlugin). Buclele lungi cheama _cedeaza(): pe un lucrator, cat tine fereastra unei taste sau a unui zap
# (Tools.HdsFereastraZap: 1 s dupa tasta, 3 s dupa zap) lucrul sta, dar cel mult ASTEPTARE_MAXIMA_S la rand (cine
# apasa fara oprire tot isi vede lista); tasta sau zap-ul de dinaintea primului _cedeaza al firului (de pilda OK-ul care
# a deschis Extensiile si a cerut catalogul) nu-l opresc: lucrul cerut porneste imediat. In rest lasa GIL-ul
# PAUZA_LUCRU_S dupa fiecare FELIE_LUCRU_S de lucru. Cu ele
# tasta de proba: 13 ms mediana, p95 22 ms, niciuna peste 50 ms. Pe firul principal _cedeaza nu face nimic.
FELIE_LUCRU_S = .002
PAUZA_LUCRU_S = .001
ASTEPTARE_MAXIMA_S = 4.0
PAS_ASTEPTARE_S = .05
_ID_PRINCIPAL = main_thread().ident
_stare_fir = local()
# felia de lucru se masoara cu ceasul fin: time.monotonic are pe unele sisteme pasi de 16 ms (Windows, Python 3.12)
_ceas_felie = getattr(time, 'perf_counter', _ceas)


def _cedeaza():
	if _fire.get_ident() == _ID_PRINCIPAL:
		return
	st = _stare_fir
	inceput = getattr(st, 'inceput', None)
	if inceput is None:
		inceput = st.inceput = _ceas()
	zap = sys.modules.get('Tools.HdsFereastraZap')
	fereastra = getattr(zap, 'ramas', None)
	if fereastra is not None:
		def ramas():
			try:
				return fereastra(de_la=inceput)
			except TypeError:            # HdsFereastraZap de dinainte de de_la
				return fereastra()
		try:
			r = ramas()
			if not r:
				st.de_la = None          # nicio fereastra: urmatoarea asteptare porneste de la zero
			else:
				de_la = getattr(st, 'de_la', None)
				if de_la is None:
					de_la = st.de_la = _ceas()
				while r and _ceas() - de_la < ASTEPTARE_MAXIMA_S:
					time.sleep(min(PAS_ASTEPTARE_S, r))
					st.felie = _ceas_felie()
					r = ramas()
		except Exception:
			pass
	if _ceas_felie() - getattr(st, 'felie', 0.0) >= FELIE_LUCRU_S:
		time.sleep(PAUZA_LUCRU_S)
		st.felie = _ceas_felie()
try:
	from Components.HdsNavigator import readMountTable, NETWORK_FS
except ImportError:  # teste pe PC: modulul incarcat singur, din dosarul Components
	from HdsNavigator import readMountTable, NETWORK_FS
try:
	from Components import HdsPluginuriImagine as I
except ImportError:  # probe pe PC
	import HdsPluginuriImagine as I
# pachetele numai pentru Python 2 (0.6.8): dupa lista feedului (Pachet.python2) si dupa fisier (FisierIpk.python2)
try:
	from Components import HdsPython2 as H
except ImportError:  # teste pe PC
	try:
		import HdsPython2 as H
	except ImportError:  # modulul incarcat singur, dintr-o cale: vecinul din acelasi dosar
		import importlib.util
		_spec = importlib.util.spec_from_file_location('HdsPython2',
			os.path.join(os.path.dirname(os.path.abspath(__file__)), 'HdsPython2.py'))
		H = importlib.util.module_from_spec(_spec)
		_spec.loader.exec_module(H)

PREFIX = 'enigma2-plugin-'
# 0.7.7 (BSC, e-mailul 6525, Vu+ Solo SE): pachetele fara prefixul extensiilor pe care imaginea le aduce singura din feed, la
# cerere (programul Vu+ al cautarii oarbe, Components/HdsCautareOarba.InstalareVuplus). Intra in catalog (_toate: planInstalare
# si cautarea lor dupa nume), dar nu in listele Extensiilor (se_arata cere prefixul). Pana in 0.7.6 catalogul tinea numai
# enigma2-plugin-*, deci programul Vu+ nu se gasea niciodata: dupa descarcarea listei venea „nu e in lista de pe internet”.
PACHETE_APLICATII = frozenset(('hds-navigator', 'enigma2-hdsatelit-youtube'))
# JLF1312A (0.8.2): serverele media (Components/HdsServereMedia: DLNA cu MiniDLNA sau Gerbera, Navidrome, Jellyfin), aduse la
# prima pornire din Meniu > Setari > Retea > Servere media; hds-servere-media vine ca dependinta a fiecaruia.
PACHETE_SERVERE_MEDIA = frozenset(('hds-servere-media', 'minidlna', 'gerbera', 'navidrome', 'jellyfin-server'))
PACHETE_LA_CERERE = frozenset(('vuplus-blindscan-dvbs-utils', 'hds-calibration-assets')) | PACHETE_APLICATII | PACHETE_SERVERE_MEDIA

def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la folosire, cu _t."""
	return text


OWN_PACKAGE_TEXTS = {
	'hds-calibration-assets': (N_('Semnale de calibrare'), N_('Semnale video pentru reglarea imaginii și sincronizarea sunetului.')),
	'enigma2-plugin-extensions-ajpanel-unelte': (N_('AJPanel optional tools'), N_('Installs command-line tools for AJPanel. Install AJPanel itself separately; this package has no screen.')),
	'enigma2-plugin-extensions-ipaudio-dependinte': (N_('IPAudioPro optional tools'), N_("Provides audio utilities and Python modules for a compatible IPAudioPro plugin. Install the author's plugin separately.")),
	'enigma2-plugin-extensions-opkg-tools': (N_('GNU ar for IPK packages'), N_('Installs GNU ar from binutils for reading and creating IPK and DEB packages. This package has no screen.')),
	'p7zip': (N_('7-Zip compatibility package'), N_('Provides 7za through 7-Zip for plugins that request p7zip. This package has no screen.')),
	# NSF0512A (Eduard 05.12 22:09): cand e bun navigatorul mic si unde merg YouTube si Netflix
	'enigma2-plugin-extensions-hdsnavigatormic': (N_('Navigator web mic'), N_('Bun pentru pagini simple, știri, forumuri și site-ul nostru: pornește repede și folosește cam 30 MB. YouTube și Netflix merg în navigatorul mare sau în aplicațiile lor.')),
}


# categoriile, in ordinea filelor; eticheta si icoana (skinul: liste/ext_<icoana>_<88|160>.png, HdsExtensiiImage)
CATEGORII = (
	('limbi', N_('Limbi'), 'altele'),
	('extensions', N_('Extensii'), 'extensii'),
	('systemplugins', N_('Setări de sistem'), 'sistem'),
	('skins', N_('Skinuri'), 'skinuri'),
	('acces', N_('Acces condiționat'), 'emulatoare'),
	('settings', N_('Liste de canale'), 'liste'),
	('picons', N_('Sigle canale'), 'sigle'),
	('drivers', N_('Drivere'), 'sistem'),
	('display', N_('Afișaj'), 'sistem'),
	('weblinks', N_('Legături web'), 'extensii'),
	('altele', N_('Altele'), 'altele'),
)
# categoria pachetelor modulelor de acces in feedurile enigma2: un cuvant (numai litere mici) care se termina in "cams"
TIPAR_CATEGORIE_ACCES = re.compile(r'^[a-z]+cams$')
ETICHETE = dict((c, e) for c, e, _i in CATEGORII)
ICOANE = dict((c, i) for c, _e, i in CATEGORII)
ORDINE = dict((c, n) for n, (c, _e, _i) in enumerate(CATEGORII))

# pachete care nu se arata (se instaleaza doar ca dependente): codul comun al pluginurilor HD Satelit
ASCUNSE = frozenset(('enigma2-plugin-extensions-hdsatelit-comun',))
SUFIXE_ASCUNSE = ('-dev', '-dbg', '-doc', '-src', '-staticdev', '-po', '-meta')
# team test packages (unelte/proba_receptor) live in the public feed but are put only by the remote help; listed only when
# already installed on this receiver (pirobi1, LinuxSat 164215 #973188)
PREFIX_PROBA = 'enigma2-plugin-hds-proba-'

# un nume de pachet opkg: litere mici, cifre si + - . ; niciodata un inceput cu '-' (ar fi citit ca optiune)
# (acelasi tipar ca in Components/Ipkg.py, care il verifica din nou chiar inainte de pornirea opkg)
# \Z, nu $: $ lasa sa treaca un rand nou la sfarsit ("Package: x" urmat de un rand " ." in lista)
_NUME = re.compile(r'^[a-z0-9][a-z0-9+.\-]{0,120}\Z')

# sursele HD Satelit: adresa pe hdsatelit.com (sau un subdomeniu); celelalte sunt surse externe
DOMENIU_HDS = 'hdsatelit.com'
# OPK1: prefix of the lines the image adds to the opkg output (same value as Components/HdsSurseOpkg.PREFIX_NOTA)
PREFIX_NOTA = '[HDS] '
# fisierul cu sursele adaugate de utilizator (scris doar de gestionar)
FISIER_SURSE_UTILIZATOR = '/etc/opkg/hds-surse-utilizator.conf'
_NUME_SURSA = re.compile(r'^[a-z0-9][a-z0-9_.\-]{0,31}\Z')
_ADRESA_SURSA = re.compile(r'^https?://[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,252})(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~%/+\-]*)?\Z')
# de unde se poate instala un fisier .ipk (ca in Components/Ipkg.py: PACKAGE_FILE_ROOTS, fara dosarul imaginii)
RADACINI_FISIERE = ('/media', '/hdd', '/mnt', '/autofs', '/tmp')
# unde mai poate sta calea reala a unui .ipk de instalat (0.6.20): sistemul monteaza stick-urile si discurile in
# /run/media/<eticheta>-<dispozitiv> (Components/Harddisk.py, SYSTEM_MOUNT_BASE), iar /media/hdd si /hdd sunt legaturi
# spre acolo; /tmp e o legatura spre /var/volatile/tmp. Fara ele niciun fisier de pe stick sau disc nu se instala
# din fila Din fisier (reprodus pe receptor)
RADACINI_REALE = ('/run/media', '/var/volatile/tmp')
# locurile de retea in care cautarea fisierelor .ipk nu intra singura (doar cand utilizatorul le deschide): cele
# obisnuite ale imaginilor enigma2 si orice montare de retea din /proc/mounts (tipurile din Components/HdsNavigator.py,
# plus autofs: o intrare in dosarul automontarii porneste montarea); o sursa //server/... e tot retea
LOCURI_RETEA = ('/media/net', '/media/autofs', '/autofs')
TIPURI_RETEA = tuple(NETWORK_FS) + ('autofs', 'ncpfs', 'fuse.rclone')

def nume_valid(nume):
	return isinstance(nume, str) and _NUME.match(nume) is not None


# ---------------------------------------------------------------- versiuni (algoritmul dpkg/opkg)

def _ordine(c):
	if c.isdigit():
		return 0
	if c.isascii() and c.isalpha():
		return ord(c)
	if c == '~':
		return -1
	return ord(c) + 256


def _verrevcmp(a, b):
	i = j = 0
	la, lb = len(a), len(b)
	while i < la or j < lb:
		while (i < la and not a[i].isdigit()) or (j < lb and not b[j].isdigit()):
			ac = _ordine(a[i]) if i < la and not a[i].isdigit() else 0
			bc = _ordine(b[j]) if j < lb and not b[j].isdigit() else 0
			if ac != bc:
				return -1 if ac < bc else 1
			if i < la and not a[i].isdigit():
				i += 1
			if j < lb and not b[j].isdigit():
				j += 1
		while i < la and a[i] == '0':
			i += 1
		while j < lb and b[j] == '0':
			j += 1
		diferenta = 0
		while i < la and a[i].isdigit() and j < lb and b[j].isdigit():
			if not diferenta:
				diferenta = ord(a[i]) - ord(b[j])
			i += 1
			j += 1
		if i < la and a[i].isdigit():
			return 1
		if j < lb and b[j].isdigit():
			return -1
		if diferenta:
			return -1 if diferenta < 0 else 1
	return 0


def _desparte(v):
	v = (v or '').strip()
	epoca = 0
	if ':' in v:
		e, v = v.split(':', 1)
		try:
			epoca = int(e)
		except ValueError:
			epoca = 0
	if '-' in v:
		v, rev = v.rsplit('-', 1)
	else:
		rev = ''
	return epoca, v, rev


def compara_versiuni(a, b):
	"""-1, 0 sau 1, ca `opkg compare-versions`."""
	ea, va, ra = _desparte(a)
	eb, vb, rb = _desparte(b)
	if ea != eb:
		return -1 if ea < eb else 1
	r = _verrevcmp(va, vb)
	if r:
		return r
	return _verrevcmp(ra, rb)


# NCM0712A (07.12.2026): modulele de acces (softcam) puse de om din alta parte, cu acelasi nume de pachet ca al nostru.
# Din 06.12 NCam-ul nostru are epoca 1 (F70R0612: constructia imaginii facea 15.8+git109230, mai „nou” decat feed-070), deci
# pentru opkg orice 1:... e mai nou decat orice versiune fara epoca. NCam V16.0-r0 al altcuiva (JAKITAKI, forum 827; robiul,
# AS644) aparea atunci in Actualizari ca „actualizare” spre 1:15.8+git10956 si „Actualizeaza tot” il cobora (pana la epoca
# nu aparea: pentru opkg V16.0 > 15.8+git...). Regula: un softcam instalat e AL NOSTRU cand lista lui opkg are fisierul de
# informatii /usr/share/hdsatelit/cam/<modul>.json (il pun toate pachetele noastre, din feed si din imagine, din 28.10.2026;
# cel dinainte, 0+git10902, e oricum mai mic). Peste unul strain, o versiune care castiga NUMAI prin epoca (epoca ei mai
# mare) e o actualizare doar daca e mai noua si fara epoca, ca inainte de epoca (V16.0 si 16.0 raman, 15.6 se actualizeaza).
# Peste unul al nostru hotaraste opkg, cu epoca (r7-ul 15.8+git109230 din A5 trece la 1:15.8+git10956, pentru asta s-a pus
# epoca). Cu aceeasi epoca nu se schimba nimic.
PREFIX_SOFTCAM = 'enigma2-plugin-softcams-'
DOSAR_INFO_CAM = '/usr/share/hdsatelit/cam/'


def e_softcam(nume):
	return isinstance(nume, str) and nume.startswith(PREFIX_SOFTCAM)


def fara_epoca(v):
	"""Versiunea fara epoca ("1:15.8+git10956+43aae89-r2" -> "15.8+git10956+43aae89-r2")."""
	return (v or '').strip().split(':', 1)[-1] if ':' in (v or '') else (v or '').strip()


def lista_softcam_nostru(randuri):
	"""True cand randurile listei opkg a unui pachet (info_dir/<pachet>.list, "cale<TAB>mod") au fisierul de informatii al
	unui modul de acces facut de noi (/usr/share/hdsatelit/cam/<modul>.json)."""
	for r in randuri or ():
		r = r.split('\t', 1)[0].strip()
		if r.startswith(DOSAR_INFO_CAM) and r.endswith('.json') and '/' not in r[len(DOSAR_INFO_CAM):]:
			return True
	return False


def sursa_noastra(adresa):
	"""adresa unui feed al nostru (hdsatelit.com si subdomeniile lui, feedul extern de pe moneasoftware.com): numai acolo
	pune epoca noastra; o epoca din alt feed ramane a lui si opkg hotaraste singur"""
	try:
		gazda_ = (urlsplit(adresa or '').hostname or '').lower()
	except ValueError:
		return False
	return any(gazda_ == g or gazda_.endswith('.' + g) for g in (DOMENIU_HDS, 'moneasoftware.com'))


def softcam_al_nostru(nume, radacina='/', conf=None):
	"""True cand softcam-ul instalat `nume` e facut de noi (lista lui opkg din info_dir are /usr/share/hdsatelit/cam/*.json)."""
	try:
		dosar = conf.info_dir if conf is not None else citeste_configurarea(radacina).info_dir
	except Exception:
		dosar = DOSAR_INFO
	return lista_softcam_nostru(_randuri(os.path.join(_cale(radacina, dosar), nume + '.list')))


def coboara_softcam_strain(nume, noua, instalata, al_nostru):
	"""True cand versiunea `noua` a softcam-ului `nume` ar inlocui unul STRAIN numai prin epoca: epoca lui `noua` e mai mare
	decat a celui instalat, iar fara epoca `noua` nu e mai noua (V16.0-r0 strain fata de 1:15.8+git10956). `al_nostru`:
	True/False/None, sau o functie fara argumente chemata numai cand trebuie (None sau o eroare = nu se stie = strain)."""
	if not e_softcam(nume) or not noua or not instalata:
		return False
	if _desparte(noua)[0] <= _desparte(instalata)[0]:
		return False
	if callable(al_nostru):
		try:
			al_nostru = al_nostru()
		except Exception:
			al_nostru = None
	if al_nostru:
		return False
	return compara_versiuni(fara_epoca(noua), fara_epoca(instalata)) <= 0


# ---------------------------------------------------------------- texte

def marime_text(octeti):
	"""34 KB, 1,2 MB, 2,3 GB (virgula romaneasca); '' daca nu se stie."""
	try:
		n = int(octeti)
	except (TypeError, ValueError):
		return ''
	if n <= 0:
		return ''
	if n < 1024:
		return '%d B' % n
	if n < 1024 * 1024:
		return '%d KB' % max(1, int(round(n / 1024.0)))
	mb = n / (1024.0 * 1024.0)
	if mb < 10:
		return ('%.1f MB' % mb).replace('.', ',')
	if mb < 1024:
		return '%d MB' % int(round(mb))
	gb = mb / 1024.0
	if gb < 10:
		return ('%.1f GB' % gb).replace('.', ',')
	return '%d GB' % int(round(gb))


_ANSI = re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]')
_CONTROALE = re.compile(r'[\x00-\x09\x0b-\x1f\x7f]')


def text_utf8(text):
	"""textul care se poate trimite interfetei: un nume de fisier care nu e UTF-8 (stick FAT montat fara utf8) vine
	din Python cu surogate (surrogateescape), pe care lista le-ar da mai departe ca NULL (elistboxcontent.cpp) si
	setText le refuza; aici devin '?'"""
	text = text or ''
	try:
		text.encode('utf-8')
		return text
	except UnicodeEncodeError:
		return text.encode('utf-8', 'replace').decode('utf-8')


def e_utf8(text):
	"""True daca textul (o cale) se poate da ca argument unui program: fara surogate"""
	try:
		text.encode('utf-8')
		return True
	except (UnicodeEncodeError, AttributeError):
		return False


def _curat(text, maxim=400):
	"""Textul din liste, doar pentru afisare: fara secvente de terminal si caractere de control, cel mult `maxim`
	caractere."""
	text = _ANSI.sub('', text_utf8(text))
	text = _CONTROALE.sub(' ', text)
	text = re.sub(r'[ \t]+', ' ', text).strip()
	if len(text) > maxim:
		text = text[:maxim - 1].rstrip() + '…'
	return text


def _functie_incape(incape):
	"""`incape`: numarul de semne care incap sau o functie(text) -> True cand textul incape (latimea masurata pe ecran)"""
	if callable(incape):
		return incape
	return lambda text: len(text) <= incape


def _cel_mai_lung(incape, k_maxim, fa):
	"""fa(k) cu cel mai mare k din 0..k_maxim care incape (latimea creste cu k); None cand nici fa(0) nu incape"""
	if not incape(fa(0)):
		return None
	jos, sus = 0, k_maxim
	while jos < sus:
		k = (jos + sus + 1) // 2
		if incape(fa(k)):
			jos = k
		else:
			sus = k - 1
	return fa(jos)


def scurt_sfarsit(text, incape):
	"""textul taiat la sfarsit cu „…” cat sa incapa (vezi _functie_incape)"""
	incape = _functie_incape(incape)
	text = text or ''
	if incape(text):
		return text
	rez = _cel_mai_lung(incape, len(text) - 1, lambda k: text[:k].rstrip() + '…')
	return rez if rez is not None else '…'


def scurt_la_cuvant(text, incape):
	"""textul taiat dupa ultimul cuvant intreg care incape, cu „…” (vezi _functie_incape); pentru un paragraf pe mai
	multe randuri, unde `incape` masoara inaltimea textului asezat. Virgula sau punctul si virgula de dinaintea taieturii
	nu raman langa „…”. Cand nici primul cuvant nu incape, taietura e ca in scurt_sfarsit."""
	incape = _functie_incape(incape)
	text = text or ''
	if incape(text):
		return text
	parti = re.findall(r'\S+\s*', text)
	rez = None
	if len(parti) > 1:
		rez = _cel_mai_lung(incape, len(parti) - 1, lambda k: ''.join(parti[:k]).rstrip().rstrip(',;:') + '…')
	if rez is None or rez == '…':
		return scurt_sfarsit(text, incape)
	return rez


def scurt_mijloc(text, incape):
	"""o cale scurtata cu „…” la mijloc cat sa incapa (vezi _functie_incape): numele fisierului ramane intreg si se taie
	dosarele dinaintea lui (/media/usb/Pach…/nume.ipk); cand nici numele nu incape, se vad inceputul caii si
	sfarsitul numelui, cu „…” intre ele"""
	incape = _functie_incape(incape)
	text = text or ''
	if incape(text):
		return text
	i = text.rfind('/')
	if i > 0:
		dosar, nume = text[:i], text[i:]
		rez = _cel_mai_lung(incape, len(dosar) - 1, lambda k: dosar[:k] + '…' + nume)
		if rez is not None:
			return rez
	n = len(text)
	rez = _cel_mai_lung(incape, n - 1, lambda k: text[:k // 3] + '…' + text[n - (k - k // 3):] if k else '…')
	return rez if rez is not None else '…'


def categorie_din_nume(nume):
	"""Categoria din numele pachetului (enigma2-plugin-<categorie>-<nume>). Categoria modulelor de acces se recunoaste
	dupa forma, fara numele ei in cod: un cuvant care se termina in "cams" (TIPAR_CATEGORIE_ACCES) da cheia 'acces'."""
	if esteLimba(nume):
		return 'limbi'
	if not nume.startswith(PREFIX):
		return 'altele'
	rest = nume[len(PREFIX):]
	cat = rest.split('-', 1)[0]
	if cat in ETICHETE:
		return cat
	return 'acces' if TIPAR_CATEGORIE_ACCES.match(cat) else 'altele'


def nume_scurt(nume):
	if nume.startswith(PREFIX):
		rest = nume[len(PREFIX):]
		if '-' in rest:
			return rest.split('-', 1)[1]
		return rest
	return nume


def in_catalog(nume):
	"""True pentru pachetele tinute in catalog (_toate): extensiile (PREFIX) si cele aduse de imagine la cerere"""
	return nume.startswith(PREFIX) or nume in PACHETE_LA_CERERE or esteLimba(nume)


# Numele proprii ale limbilor nu se traduc. Cheile si propozitiile romanesti se traduc la afisare.
LIMBI_EXTENSII = {
	'ka': (N_('Georgian'), 'ქართული', ''),  # TRL1312A: ca in ramura Windows (WLB1212A), fara text nou
	'zh': (N_('Chinese'), '中文', ''),
	'en': (N_('Engleză'), 'English', N_('Meniurile receptorului în engleză.')),
	'ro': (N_('Română'), 'Română', N_('Meniurile receptorului în română.')),
	'de': (N_('Germană'), 'Deutsch', N_('Meniurile receptorului în germană.')),
	'bg': (N_('Bulgară'), 'Български', N_('Meniurile receptorului în bulgară.')),
	'ca': (N_('Catalană'), 'Català', N_('Meniurile receptorului în catalană.')),
	'da': (N_('Daneză'), 'Dansk', N_('Meniurile receptorului în daneză.')),
	'el': (N_('Greacă'), 'Ελληνικά', N_('Meniurile receptorului în greacă.')),
	'et': (N_('Estonă'), 'Eesti', N_('Meniurile receptorului în estonă.')),
	'fi': (N_('Finlandeză'), 'Suomi', N_('Meniurile receptorului în finlandeză.')),
	'fr': (N_('Franceză'), 'Français', N_('Meniurile receptorului în franceză.')),
	'es': (N_('Spaniolă'), 'Español', N_('Meniurile receptorului în spaniolă.')),
	'it': (N_('Italiană'), 'Italiano', N_('Meniurile receptorului în italiană.')),
	'hu': (N_('Maghiară'), 'Magyar', N_('Meniurile receptorului în maghiară.')),
	'pl': (N_('Poloneză'), 'Polski', N_('Meniurile receptorului în poloneză.')),
	'pt': (N_('Portugheză'), 'Português', N_('Meniurile receptorului în portugheză.')),
	'nl': (N_('Neerlandeză'), 'Nederlands', N_('Meniurile receptorului în neerlandeză.')),
	'ru': (N_('Rusă'), 'Русский', N_('Meniurile receptorului în rusă.')),
	'tr': (N_('Turcă'), 'Türkçe', N_('Meniurile receptorului în turcă.')),
	'cs': (N_('Cehă'), 'Čeština', N_('Meniurile receptorului în cehă.')),
	'uk': (N_('Ucraineană'), 'Українська', N_('Meniurile receptorului în ucraineană.')),
	'sk': (N_('Slovacă'), 'Slovenčina', N_('Meniurile receptorului în slovacă.')),
	'hr': (N_('Croată'), 'Hrvatski', N_('Meniurile receptorului în croată.')),
	'sr': (N_('Sârbă'), 'Српски', N_('Meniurile receptorului în sârbă.')),
	'sl': (N_('Slovenă'), 'Slovenščina', N_('Meniurile receptorului în slovenă.')),
	'sv': (N_('Suedeză'), 'Svenska', N_('Meniurile receptorului în suedeză.')),
	'no': (N_('Norvegiană'), 'Norsk', N_('Meniurile receptorului în norvegiană.')),
	'lt': (N_('Lituaniană'), 'Lietuvių', N_('Meniurile receptorului în lituaniană.')),
	'lv': (N_('Letonă'), 'Latviešu', N_('Meniurile receptorului în letonă.')),
	'is': (N_('Islandeză'), 'Íslenska', N_('Meniurile receptorului în islandeză.')),
	'fy': (N_('Frizonă'), 'Frysk', N_('Meniurile receptorului în frizonă.')),
	'ar': (N_('Arabă'), 'العربية', N_('Meniurile receptorului în arabă.')),
	'uz': (N_('Uzbecă'), 'O‘zbekcha', N_('Meniurile receptorului în uzbecă.')),
	'sq': (N_('Albaneză'), 'Shqip', N_('Meniurile receptorului în albaneză.')),
}
_LIMBA_PACHET = re.compile(r'(?:-po-|-locale-|-meta-(?:.*-)?languages?-)([a-z]{2,3})(?:[-_]([a-z0-9]{2,8}))?$')


def codLimba(nume):
	if (nume or '').endswith(('-dbg', '-dev', '-doc', '-src', '-staticdev')):
		return ''
	m = _LIMBA_PACHET.search(nume or '')
	return m.group(1) if m else ''


def _pachetTraduceri(nume):
	if (nume or '').endswith(('-dbg', '-dev', '-doc', '-src', '-staticdev')):
		return False
	return bool(codLimba(nume)) or bool(re.search(r'-meta-.*languages?(?:-|$)', nume or '')) or (nume or '').endswith(('-po', '-locale'))


def esteLimba(nume):
	"""LMB1312A (Eduard 13.12.2026 04:51): numai limbile intregi ale imaginii (meniurile), adica fila Limbi."""
	return bool(re.fullmatch(r'enigma2-hdsatelit-po-[a-z]{2,3}', nume or ''))


def esteTraducere(nume):
	"""Traducerea unei extensii sau biblioteci (libfontconfig-locale-ka, avahi-locale, ...): nu e o limba a imaginii.
	Nu are rand nicaieri; se instaleaza singura odata cu extensia, in limba meniului (HdsExtensiiLucru.traduceriNoi)."""
	return _pachetTraduceri(nume) and not esteLimba(nume)


def recipeta(strofa):
	"""reteta OE din care vine pachetul (campul OE, altfel Source fara _versiune.bb)"""
	oe = (strofa.get('oe') or '').strip()
	if oe:
		return oe
	return re.sub(r'(?:_[^_]*)?\.bb$', '', (strofa.get('source') or '').strip())


def bazaTraducere(nume):
	"""'libfontconfig-locale-ka' -> 'libfontconfig'; 'enigma2-plugin-extensions-x-po' -> 'enigma2-plugin-extensions-x'"""
	return re.split(r'-po(?:-|$)|-locale(?:-|$)|-meta-', nume or '', maxsplit=1)[0]


def traduceriPentru(strofe, nume, cod):
	"""LMB1312A: din strofele feedului, traducerile pachetelor `nume` pentru limba `cod` (si cele cu toate limbile,
	-po/-locale fara cod). Legatura: aceeasi reteta OE, altfel numele (libfontconfig1 -> libfontconfig-locale-ka)."""
	reteta = {}
	for s in strofe:
		n = s.get('package', '')
		if n and n not in reteta:
			reteta[n] = recipeta(s)
	ale_lor = set(reteta.get(n, '') for n in nume) - {''}
	rez = []
	for t in reteta:
		if not esteTraducere(t) or t in nume:
			continue
		c = codLimba(t)
		if c and c != cod:
			continue
		baza = bazaTraducere(t)
		if (reteta[t] and reteta[t] in ale_lor) or any(n == baza or (n.startswith(baza) and n[len(baza):].isdigit()) for n in nume):
			rez.append(t)
	return sorted(rez)


def numeLimba(nume):
	c = codLimba(nume)
	if c in LIMBI_EXTENSII:
		a, propriu, _d = LIMBI_EXTENSII[c]
		return '%s (%s)' % (_t(a), propriu)
	if c:
		return _t('Limbă: %s') % c
	return _t('Traduceri pentru extensii')


def descriereLimba(nume):
	c = codLimba(nume)
	if nume.startswith('enigma2-hdsatelit-po-') and c in LIMBI_EXTENSII:
		return _t(LIMBI_EXTENSII[c][2])
	if c:
		return _t('Traducerea extensiei în %s.') % numeLimba(nume)
	return _t('Traduceri folosite de extensiile instalate.')


def limbaMeniului(nume):
	try:
		from Components import HdsLimbiFeed as LF
	except ImportError:
		import HdsLimbiFeed as LF
	return bool(codLimba(nume)) and codLimba(nume) == LF.cod(LF.activa() or LF.aleasa())


def limbaProtejata(nume):
	if not esteLimba(nume):
		return False
	try:
		from Components.HdsLimbiFeed import protejat
	except ImportError:
		from HdsLimbiFeed import protejat
	if codLimba(nume):
		return protejat('enigma2-hdsatelit-po-' + codLimba(nume))
	return False


def pachetTehnic(nume):
	return (nume or '').endswith(SUFIXE_ASCUNSE) or nume_scurt(nume or '').startswith(('lib', 'python3-')) or esteTraducere(nume)


def se_arata(nume):
	if esteLimba(nume):
		return True
	if esteTraducere(nume) or not nume.startswith(PREFIX) or nume in ASCUNSE:
		return False
	if pachetTehnic(nume):
		return False
	return True


# ---------------------------------------------------------------- fisierele opkg

def _cale(radacina, p):
	if not radacina or radacina == '/':
		return p
	return os.path.join(radacina, p.lstrip('/'))


DOSAR_INFO = '/var/lib/opkg/info'


class Configurare(object):
	def __init__(self):
		self.surse = []                 # (nume, adresa)
		self.fisier_sursa = {}          # nume -> fisierul .conf in care e scrisa
		self.arhitecturi = {}           # arhitectura -> prioritate
		self.lists_dir = '/var/lib/opkg/lists'
		self.status_file = '/var/lib/opkg/status'
		self.info_dir = DOSAR_INFO
		self.lock_file = '/run/opkg.lock'
		self.cache_dir = '/var/cache/opkg'  # option cache_dir: pachetele descarcate (in RAM pe receptor)
		self.tmp_dir = None             # opkg: option tmp_dir, apoi TMPDIR, apoi /tmp
		self.semnatura = False          # option check_signature 1

	def nume_surse(self):
		return [n for n, _a in self.surse]

	def adresa(self, nume):
		for n, a in self.surse:
			if n == nume:
				return a
		return ''

	def e_hdsatelit(self, nume):
		return sursa_hdsatelit(self.adresa(nume))

	def e_a_utilizatorului(self, nume):
		fisier = self.fisier_sursa.get(nume, '')
		return bool(fisier) and os.path.basename(fisier) == os.path.basename(FISIER_SURSE_UTILIZATOR)


def sursa_hdsatelit(adresa):
	"""adresa unei surse HD Satelit: pe hdsatelit.com sau pe un subdomeniu al lui"""
	try:
		parti = urlsplit(adresa or '')
		gazda = (parti.hostname or '').lower()
	except ValueError:
		return False
	# doar https: pe http lista si pachetele pot fi schimbate pe drum (router, retea), deci nu se arata ca verificate
	if parti.scheme != 'https':
		return False
	return gazda == DOMENIU_HDS or gazda.endswith('.' + DOMENIU_HDS)


def gazda(adresa):
	try:
		return (urlsplit(adresa or '').hostname or '').lower()
	except ValueError:
		return ''


def _adresa_sursa_actuala(adresa):
	if "j00zek.one.pl" not in adresa:
		return adresa
	try:
		from Components.HdsSurseOpkg import adresa_actuala
	except ImportError:
		try:
			from HdsSurseOpkg import adresa_actuala
		except ImportError:
			return adresa
	return adresa_actuala(adresa)


def citeste_configurarea(radacina='/'):
	c = Configurare()
	fisiere = []
	principal = _cale(radacina, '/etc/opkg/opkg.conf')
	if os.path.isfile(principal):
		fisiere.append(principal)
	vechi = _cale(radacina, '/etc/opkg.conf')
	if os.path.isfile(vechi):
		fisiere.append(vechi)
	dosar = _cale(radacina, '/etc/opkg')
	try:
		for f in sorted(os.listdir(dosar)):
			p = os.path.join(dosar, f)
			if f.endswith('.conf') and p not in fisiere and os.path.isfile(p):
				fisiere.append(p)
	except OSError:
		pass
	vazute = set()
	for p in fisiere:
		try:
			with open(p, 'r', encoding='utf-8', errors='replace') as fh:
				randuri = fh.read().splitlines()
		except OSError:
			continue
		for r in randuri:
			parti = r.split()
			if not parti or parti[0].startswith('#'):
				continue
			cheie = parti[0]
			if cheie in ('src', 'src/gz') and len(parti) >= 3:
				if parti[1] not in vazute:
					vazute.add(parti[1])
					c.surse.append((parti[1], _adresa_sursa_actuala(parti[2])))
					c.fisier_sursa[parti[1]] = p
			elif cheie == 'arch' and len(parti) >= 3:
				try:
					c.arhitecturi[parti[1]] = int(parti[2])
				except ValueError:
					pass
			elif cheie == 'option' and len(parti) >= 3:
				if parti[1] == 'lists_dir':
					c.lists_dir = parti[-1]
				elif parti[1] == 'status_file':
					c.status_file = parti[2]
				elif parti[1] == 'info_dir':
					c.info_dir = parti[2]
				elif parti[1] == 'lock_file' and parti[2].startswith('/'):
					c.lock_file = parti[2]
				elif parti[1] == 'cache_dir':
					c.cache_dir = parti[2]
				elif parti[1] == 'tmp_dir':
					c.tmp_dir = parti[2]
				elif parti[1] == 'check_signature':
					c.semnatura = parti[2] not in ('0', 'false', 'no')
			elif cheie == 'lists_dir' and len(parti) >= 2:
				c.lists_dir = parti[-1]
	return c


def cale_manifest(radacina, cale, legaturi=True):
	"""Rezolvare POSIX in radacina virtuala, inclusiv tinte absolute ale legaturilor.

	Nu foloseste realpath al gazdei pentru o legatura absoluta din root offline.
	Metadatele se cer fara legaturi; inventarul poate urma legaturile receptorului.
	"""
	if not isinstance(cale, str) or not cale.startswith('/') or '\\' in cale or '\x00' in cale:
		raise ValueError('cale inventar invalida')
	if '..' in cale.split('/') or any(ord(c) < 32 for c in cale):
		raise ValueError('traversare inventar')
	root = os.path.realpath(radacina or '/')
	rest, parti, salturi = cale.split('/'), [], 0
	while rest:
		p = rest.pop(0)
		if p in ('', '.'):
			continue
		if p == '..':
			if not parti:
				raise ValueError('legatura in afara radacinii')
			parti.pop()
			continue
		local = os.path.join(root, *parti, p)
		if os.path.islink(local):
			if not legaturi:
				raise ValueError('metadate prin legatura')
			salturi += 1
			if salturi > 40:
				raise ValueError('ciclu de legaturi')
			tinta = os.readlink(local)
			if '\\' in tinta:
				raise ValueError('legatura inventar invalida')
			if tinta.startswith('/'):
				parti = []
			rest = tinta.split('/') + rest
		else:
			parti.append(p)
	return os.path.join(root, *parti), '/' + posixpath.join(*parti) if parti else '/'


def pregatire_manifeste(radacina, conf):
	"""Citeste listele INSTALATE, nu Packages, si propune numai eliminari de directoare.

	Toate listele sunt necesare: opkg alege si dependinte/autoremove. Fisierele,
	legaturile proprii si directoarele private din afara temporarelor raman intacte.
	"""
	info, _ = cale_manifest(radacina, conf.info_dir, False)
	try:
		nume = sorted(os.listdir(info))
	except FileNotFoundError:
		return {}
	temporare = ['/tmp', '/var/tmp', '/var/volatile/tmp']
	tmp = getattr(conf, 'tmp_dir', None) or os.environ.get('TMPDIR') or '/tmp'
	if not tmp.startswith('/'):
		raise ValueError('director temporar opkg relativ')
	temporare.append(tmp)
	comune = {'/'}
	for cale in temporare + [conf.info_dir, conf.status_file, conf.lock_file, conf.cache_dir,
			'/var/lib/hdsatelit/manifeste-opkg']:
		_, real = cale_manifest(radacina, cale)
		# Fisierul status/lacat nu devine director comun, numai parintii lui.
		if cale in (conf.status_file, conf.lock_file):
			real = real.rpartition('/')[0] or '/'
		while real and real != '/':
			comune.add(real)
			real = real.rpartition('/')[0]
	baze = [cale_manifest(radacina, c)[1] for c in temporare]
	liste, proprietari = {}, {}
	for n in nume:
		if not n.endswith('.list') or not nume_valid(n[:-5]):
			continue
		cale, _ = cale_manifest(radacina, conf.info_dir.rstrip('/') + '/' + n, False)
		st = os.lstat(cale)
		if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
			raise ValueError('lista instalata nesigura')
		fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
		with os.fdopen(fd, 'rb') as f:
			acum = os.fstat(f.fileno())
			if (st.st_dev, st.st_ino) != (acum.st_dev, acum.st_ino):
				raise ValueError('lista inlocuita concurent')
			raw = f.read(16 * 1024 * 1024 + 1)
		if len(raw) > 16 * 1024 * 1024:
			raise ValueError('lista instalata prea mare')
		randuri = []
		for rand in raw.splitlines(keepends=True):
			parti = rand.rstrip(b'\r\n').decode('utf-8', 'surrogateescape').split('\t', 1)
			p = parti[0]
			if not p:
				randuri.append((rand, None, False))
				continue
			if not p.startswith('/') and '..' not in p.split('/'):
				# Unele liste vechi contin randuri necunoscute. Nu le interpretam
				# drept directoare si nu le eliminam din inventarul pachetului.
				randuri.append((rand, None, False))
				continue
			local, real = cale_manifest(radacina, p)
			director = os.path.isdir(local)
			if len(parti) == 2:
				try:
					mod = int(parti[1], 8)
					director = director and (stat.S_ISDIR(mod) or
						(stat.S_ISLNK(mod) and p.rstrip('/') in ('/tmp', '/var/tmp')))
				except ValueError:
					director = False  # format necunoscut pastrat octet cu octet
			# /tmp si /var/tmp sunt adesea legaturi ale sistemului. Alte legaturi
			# raman fisiere ale pachetului, chiar daca tinta lor este un director.
			parent, _, ultim = p.rstrip('/').rpartition('/')
			lexical = os.path.join(cale_manifest(radacina, parent or '/')[0], ultim)
			if os.path.islink(lexical) and p.rstrip('/') not in ('/tmp', '/var/tmp'):
				director = False
			randuri.append((rand, real, director))
			if director:
				proprietari.setdefault(real, set()).add(n)
		liste[n] = (cale, raw, stat.S_IMODE(st.st_mode), randuri)
	rez = {}
	for n, (cale, raw, mod, randuri) in liste.items():
		def comun(real):
			return real in comune or len(proprietari.get(real, ())) > 1 or any(
				real == b or real.startswith(b.rstrip('/') + '/') for b in baze)
		nou = b''.join(rand for rand, real, director in randuri if not (director and comun(real)))
		if nou != raw:
			rez[n] = {'vechi': raw.hex(), 'nou': nou.hex(), 'mod': mod,
				'suma': hashlib.sha256(raw).hexdigest(), 'suma_noua': hashlib.sha256(nou).hexdigest()}
	return rez


_strofe_pregatite = {}
# PLG1512A: (firul, calea) -> semnul ultimei citiri reusite a listei pe firul acela (_strofe_stabile, _amprenta_citirii)
_ultime_semne = {}
_diagnostic_pregatit = None
_generatie_strofe = 0
_date_indici = OrderedDict()
_zavor_indici = RLock()
_MARIME_INDICI = 24 * 1024 * 1024
_date_metadate = OrderedDict()
_octeti_metadate = 0
_MAXIM_METADATE = 16384
_MARIME_METADATE = 48 * 1024 * 1024


def elibereazaIndicii():
	"""Drop duplicate parser data, preserving the published catalog and active transactions."""
	global _octeti_metadate
	with _zavor_indici:
		_date_indici.clear()
		_date_metadate.clear()
		_octeti_metadate = 0


def invalideaza_strofe():
	"""Called on the UI thread when a new package command starts."""
	global _strofe_pregatite, _diagnostic_pregatit, _generatie_strofe, _octeti_metadate
	with _zavor_indici:
		_generatie_strofe += 1
		_strofe_pregatite = {}
		_diagnostic_pregatit = None
		_date_indici.clear()
		_date_metadate.clear()
		_octeti_metadate = 0
	return _generatie_strofe


def invalideaza_pentru_opkg():
	"""Retrage fotografia si citirile in curs, pastrand numai datele reverificabile.
	Indicii pastrati se reutilizeaza numai dupa citirea integrala SHA, iar metadatele
	au cheia prin strofa completa. Plafoanele celor doua cache-uri raman aceleasi.
	"""
	global _strofe_pregatite, _diagnostic_pregatit, _generatie_strofe
	with _zavor_indici:
		_generatie_strofe += 1
		_strofe_pregatite = {}
		_diagnostic_pregatit = None
	return _generatie_strofe


def _metadate_strofe(s):
	return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


class _InventarSchimbat(OSError):
	pass


def _semnatura_strofe(cale):
	"""Verificare pe lucrator: stat singur nu identifica o rescriere de aceeasi marime.
	Citirea binara streaming evita reparsarea si nu pastreaza o a doua copie a indexului.
	Interfata foloseste fotografia publicata, fara aceasta verificare pentru fiecare rand.
	"""
	try:
		s = os.stat(cale)
		# Apelantii planurilor folosesc aceeasi functie si pentru directoare.
		# Numai fisierele obisnuite sunt indici care pot fi cititi.
		if not stat.S_ISREG(s.st_mode):
			return _metadate_strofe(s)
		with io.open(cale, 'rb') as fh:
			inainte = _metadate_strofe(os.fstat(fh.fileno()))
			precedenta = None
			# Doua scanari identice prind si scrierea in cursul primei citiri,
			# cand nici metadatele descriptorului nu disting continuturile.
			for _scanare in range(2):
				fh.seek(0)
				amprenta = hashlib.sha256()
				while True:
					bloc = fh.read(256 * 1024)
					if not bloc:
						break
					amprenta.update(bloc)
				curenta = amprenta.digest()
				if precedenta is not None and precedenta != curenta:
					raise _InventarSchimbat('Package inventory changed during reading')
				precedenta = curenta
			if inainte != _metadate_strofe(os.fstat(fh.fileno())):
				raise _InventarSchimbat('Package inventory changed during reading')
		# Pe unele sisteme stat pe cale are timpi din inventarul directorului,
		# diferiti de cei actuali ai descriptorului. Aici verificam inlocuirea;
		# marimea/timpii si continutul au fost citite de pe descriptor.
		if inainte[:2] != _metadate_strofe(os.stat(cale))[:2]:
			raise _InventarSchimbat('Package inventory changed during reading')
	except FileNotFoundError:
		return None
	return inainte + (amprenta.digest(),)


def _date_stabile(cale, fel, parseaza, erori='replace'):
	"""Cache limitat al citirilor opkg; semnele se verifica pe lucratorul apelantului.
	O operatie opkg invalideaza si citirile deja pornite, nu numai intrarile publicate.
	Datele interne nu se dau apelantilor pentru modificare.
	"""
	cheie = (os.path.abspath(cale), fel)
	generatie = _generatie_strofe
	for _incercare in range(3):
		try:
			inainte = _semnatura_strofe(cale)
		except _InventarSchimbat:
			continue
		if inainte is None:
			return None, []
		with _zavor_indici:
			if generatie != _generatie_strofe:
				raise OSError('Inventarul opkg a fost invalidat in timpul citirii')
			vechi = _date_indici.get(cheie)
		if vechi is not None and vechi[1] == inainte:
			with _zavor_indici:
				if generatie != _generatie_strofe:
					raise OSError('Inventarul opkg a fost invalidat in timpul citirii')
				if _date_indici.get(cheie) is vechi:
					_date_indici.move_to_end(cheie)
				return inainte, vechi[2]
		try:
			with open(cale, 'rb') as fh:
				continut = fh.read()
		except FileNotFoundError:
			continue
		# Parsam exact octetii identificati de semnatura, inclusiv daca scriitorul
		# revine la continutul initial intre cele doua verificari (A/B/A).
		if hashlib.sha256(continut).digest() != inainte[-1]:
			continue
		text = continut.decode('utf-8', errors=erori).replace('\r\n', '\n').replace('\r', '\n')
		del continut
		date = parseaza(text)
		if generatie != _generatie_strofe:
			raise OSError('Inventarul opkg a fost invalidat in timpul citirii')
		try:
			dupa = _semnatura_strofe(cale)
		except _InventarSchimbat:
			continue
		if inainte == dupa:
			with _zavor_indici:
				if generatie != _generatie_strofe:
					raise OSError('Inventarul opkg a fost invalidat in timpul citirii')
				# Dicturile si sirurile parsate ocupa mai mult decat textul de pe disc.
				cost = max(1024, len(text) * 8)
				if cost <= _MARIME_INDICI:
					_date_indici[cheie] = (generatie, inainte, date, cost)
					_date_indici.move_to_end(cheie)
					while len(_date_indici) > 128 or sum(x[3] for x in _date_indici.values()) > _MARIME_INDICI:
						_date_indici.popitem(last=False)
			return inainte, date
	raise OSError('Package inventory changed during reading')


def _strofe_stabile(cale):
	semn, date = _date_stabile(cale, 'strofe', strofe_din_text)
	# PLG1512A: semnul ultimei citiri reusite a fiecarui fir (HdsPachete.incarca il ia pentru Catalog.amprente_liste)
	if len(_ultime_semne) > 256:
		_ultime_semne.clear()
	_ultime_semne[(_fire.get_ident(), os.path.abspath(cale))] = semn
	return semn, [dict(s) for s in date]


def randuri_lista(cale):
	"""Lista opkg verificata, inclusiv in-place/replace, fara reparsare la redeschidere."""
	return list(_date_stabile(cale, 'lista', str.splitlines, 'surrogateescape')[1])


def _cai_inventar(conf):
	return (conf.status_file, conf.lists_dir, conf.info_dir, tuple(n for n, _adresa in conf.surse))


class CitireInventar(object):
	"""Plain Python data only; the worker never calls an Enigma object or a callback."""
	def __init__(self):
		self.generatie = _generatie_strofe
		self.gata = False
		self.strofe = {}
		self.eroare = False
		self.anulat = False
		self.verificat = False
		self.valid = False
		self.cai = None
		self.diagnostic = ((), ())

	def porneste(self):
		_fire.start_new_thread(self._citeste, ())
		return self

	def _citeste(self):
		try:
			conf = citeste_configurarea()
			self.cai = _cai_inventar(conf)
			cai = [conf.status_file] + [os.path.join(conf.lists_dir, s) for s, _adresa in conf.surse]
			for cale in cai:
				if self.anulat:
					return
				_cedeaza()
				self.strofe[os.path.abspath(cale)] = _strofe_stabile(cale)
			status = self.strofe[os.path.abspath(conf.status_file)][1]
			# Aceeasi fotografie verificata ca inventarul, pregatita numai pe lucrator.
			# Status este suficient si cand instalarea nu a creat fisierele info.
			self.diagnostic = (tuple(conf.surse), tuple(sorted(set(s.get('package', '') for s in status
				if nume_valid(s.get('package', '')) and
				any(stare in s.get('status', '').split() for stare in STARI_NECONFIGURATE)))))
			for s in status:
				if self.anulat:
					return
				n = s.get('package', '')
				if nume_valid(n) and in_catalog(n) and 'installed' in s.get('status', '').split():
					_cedeaza()
					cale = os.path.abspath(os.path.join(conf.info_dir, n + '.control'))
					self.strofe[cale] = _strofe_stabile(cale)
		except Exception:
			self.eroare = True
		finally:
			self.gata = True

	def verifica(self):
		"""Schedule the final disk checks without blocking the UI timer."""
		self.gata = False
		self.valid = False
		self.verificat = True
		_fire.start_new_thread(self._verifica, ())

	def _verifica(self):
		self.valid = False
		try:
			if self.anulat or self.cai != _cai_inventar(citeste_configurarea()):
				return
			for cale, (semnatura, _strofe) in self.strofe.items():
				if self.anulat or semnatura != _semnatura_strofe(cale):
					return
			self.valid = True
		except Exception:
			self.eroare = True
		finally:
			self.gata = True

	def publica(self):
		"""UI thread only: publish already checked Python data, with no disk access."""
		global _strofe_pregatite, _diagnostic_pregatit
		if not self.gata or self.eroare or not self.valid or self.anulat or self.generatie != _generatie_strofe:
			return False
		_strofe_pregatite = self.strofe
		# Ecranul cere rezultatul si dupa recitirea asincrona a catalogului.
		# Pastram numai rezumatul, pana la urmatoarea comanda opkg, nu strofele.
		_diagnostic_pregatit = (self.generatie, self.diagnostic)
		return True

	def retrage(self):
		"""The snapshot is scoped to EVENT_DONE, never a persistent stale cache."""
		global _strofe_pregatite
		if _strofe_pregatite is self.strofe:
			_strofe_pregatite = {}


def citeste_strofe(cale):
	"""Fisierele Packages / status / .control: cate un dict pe pachet (cheile cu litere mici). Randurile de
	continuare (care incep cu spatiu) se adauga la campul de dinainte; ' .' e un rand gol."""
	try:
		pregatit = _strofe_pregatite.get(os.path.abspath(cale))
		if pregatit is not None:
			# Callers have always owned their result, including the dictionaries.
			return [dict(s) for s in pregatit[1]]
		return _strofe_stabile(cale)[1]
	except OSError:
		return []


def _amprenta_citirii(cale):
	"""PLG1512A: sha256 al octetilor din care citeste_strofe(cale) tocmai a luat strofele pe firul acesta: semnul citirii
	verificate de pe disc (_strofe_stabile) sau al fotografiei inventarului, fara o citire in plus; None cand nu se stie
	(citirea a cazut): atunci, dupa un opkg update, catalogul se citeste din nou, ca inainte."""
	cheie = os.path.abspath(cale)
	semn = _ultime_semne.pop((_fire.get_ident(), cheie), None)
	if semn is None:
		pregatit = _strofe_pregatite.get(cheie)
		semn = pregatit[0] if pregatit is not None else None
	return semn[-1] if semn and isinstance(semn[-1], bytes) else None


def amprente_liste(radacina='/', conf=None):
	"""PLG1512A (15.12.2026): sursa -> sha256 al listei ei descarcate, pentru sursele cu lista (ca Catalog.amprente_liste).
	Citeste listele de pe disc (~1 MB pe receptor): numai pe un fir de lucru, niciodata pe firul interfetei."""
	conf = conf or citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	rez = {}
	for sursa, _adresa in conf.surse:
		f = os.path.join(dosar, sursa)
		if not os.path.isfile(f):
			continue
		try:
			semn = _semnatura_strofe(f)
		except (OSError, _InventarSchimbat):
			semn = None
		rez[sursa] = semn[-1] if semn else None
	return rez


def strofe_din_text(text):
	rez = []
	cur = {}
	ultima = None
	for i, r in enumerate(text.split('\n')):
		if not i & 255:
			_cedeaza()
		if not r.strip():
			if cur:
				rez.append(cur)
			cur = {}
			ultima = None
			continue
		if r[0] in ' \t':
			if ultima is not None:
				r2 = r.strip()
				cur[ultima] += '\n' + ('' if r2 == '.' else r2)
			continue
		if ':' not in r:
			continue
		k, v = r.split(':', 1)
		ultima = k.strip().lower()
		cur[ultima] = v.strip()
	if cur:
		rez.append(cur)
	return rez


def _int(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return 0


def _dependente(text):
	rez = []
	for parte in (text or '').split(','):
		for alt in parte.split('|'):
			n = alt.strip().split(' ', 1)[0].split('(', 1)[0].strip()
			if n and n not in rez:
				rez.append(n)
				break
	return rez


# ---------------------------------------------------------------- catalogul

class Pachet(object):
	__slots__ = ('nume', 'categorie', 'titlu', 'subtitlu', 'descriere', 'versiune', 'versiune_instalata',
		'marime', 'marime_instalat', 'sursa', 'depinde', 'din_imagine', 'arhitectura', 'dosar_plugin', 'sectiune', 'fisier', 'arhiva',
		'python2', 'dependinte_py2', 'destinatie', 'versiune_plugin', 'softcam_nostru', 'stare_instalare', 'licenta')

	def __init__(self, nume):
		self.nume = nume
		self.categorie = categorie_din_nume(nume)
		self.titlu = nume_scurt(nume)
		self.subtitlu = ''
		self.descriere = ''
		self.licenta = ''
		self.versiune = ''              # cea mai noua versiune din surse ('' = nu e in nicio sursa)
		self.versiune_instalata = ''    # '' = nu e instalat
		self.stare_instalare = ''
		self.destinatie = ''           # aplicatie pusa pe stick, altfel radacina
		self.marime = 0
		self.marime_instalat = 0
		self.sursa = ''
		self.depinde = []
		self.din_imagine = False
		self.arhitectura = ''
		self.dosar_plugin = ''
		self.versiune_plugin = ''
		self.sectiune = ''              # Section din lista sursei, cu litere mici
		self.fisier = ''                # Filename din lista sursei (calea pachetului fata de adresa sursei)
		self.arhiva = ''                # arhiva sursei de langa pachet (randul "Source archive:" din descriere)
		# versiunea din surse e numai pentru Python 2 (dupa Depends din lista, Components/HdsPython2.py): (cod, detaliu)
		# al motivului, altfel None. Un asemenea pachet nu se instaleaza si nu e o actualizare (0.6.8)
		self.python2 = None
		# 0.7.4: pachetele Python 2 cerute in Depends de versiunea din surse (python-core ...); la instalare in locul lor se pun
		# perechile python3 (Components/HdsPython2.perechi, Components/HdsExtensiiLucru.perechiPython3)
		self.dependinte_py2 = []
		# NCM0712A: pentru un softcam instalat, True cand opkg hotaraste singur: lista lui opkg are /usr/share/hdsatelit/cam/
		# <modul>.json (facut de noi) sau versiunea noua vine din alt feed decat ale noastre; None = nu se stie (socotit strain
		# la epoca; vezi coboara_softcam_strain)
		self.softcam_nostru = None

	@property
	def instalat(self):
		return bool(self.versiune_instalata) and not self.incomplet

	@property
	def incomplet(self):
		return self.stare_instalare in ('half-installed', 'half-configured', 'unpacked')

	@property
	def disponibil(self):
		return bool(self.versiune)

	@property
	def actualizare(self):
		# 0.7.4 (PY3): nici cand versiunea din surse cere pachete Python 2 (dependinte_py2): opkg nu o actualizeaza dupa nume, nici
		# cu --force-depends (probat pe receptor); pachetul vechi instalat ramane cum e
		# STK0512A: si pachetele de pe stick (destinatie hdsstick, in catalog numai cat stickul e pus): opkg pune versiunea
		# noua in destinatia celei vechi (opkg 0.10.0 libsolv, opkg_solver_libsolv.c), iar planActualizare cere
		# --dest=hdsstick, ca si dependintele noi sa mearga pe stick
		# NCM0712A: nici versiunea noastra care castiga numai prin epoca peste un softcam strain (NCam V16.0 pus de om)
		return self.instalat and self.disponibil and not self.python2 and not self.dependinte_py2 and \
			compara_versiuni(self.versiune, self.versiune_instalata) > 0 and not (e_softcam(self.nume) and
			coboara_softcam_strain(self.nume, self.versiune, self.versiune_instalata, getattr(self, 'softcam_nostru', None)))

	@property
	def se_poate_sterge(self):
		# si cele venite cu imaginea (confirmarea spune asta si daca se mai pot pune la loc)
		return (self.instalat or self.incomplet) and nume_valid(self.nume) and not I.pachetProtejat(self.nume) and not limbaProtejata(self.nume)

	@property
	def se_poate_instala(self):
		return self.disponibil and nume_valid(self.nume) and not self.python2 and (not self.instalat or self.actualizare)

	def texte(self, rezumat, extins):
		"""Titlul (scurt, pentru lista), randul de sub titlu si descrierea din detalii."""
		if self.nume in OWN_PACKAGE_TEXTS:
			rezumat, extins = [_t(text) for text in OWN_PACKAGE_TEXTS[self.nume]]
		rezumat = _curat(rezumat, 120)
		extins = _curat(extins, 600)
		if rezumat and len(rezumat) <= 34:
			self.titlu = rezumat
			self.subtitlu = extins.split('\n', 1)[0] if extins else ''
			self.descriere = extins
		else:
			scurt = nume_scurt(self.nume).replace('-', ' ')
			self.titlu = scurt[:1].upper() + scurt[1:]
			self.subtitlu = rezumat
			self.descriere = (rezumat + ('\n' + extins if extins else '')).strip()


# randul descrierii care numeste arhiva sursei, pusa langa pachet in feed (pachetele feedului pluginurilor externe:
# "Source archive: <nume>-<versiune>.tar.gz, next to this package in the feed."); numai un nume de fisier, fara dosare
_ARHIVA_SURSA = re.compile(r'(?:^|\n)[ \t]*Source archive:[ \t]*([A-Za-z0-9][A-Za-z0-9._+~\-]{0,200}?\.(?:tar\.gz|tar\.xz|tar\.bz2|tar\.zst|tgz|zip))(?=[\s,;]|\Z)')


def arhiva_sursa(descriere):
	"""numele arhivei sursei din descrierea unui pachet (randul "Source archive: <fisier>"), sau ''"""
	m = _ARHIVA_SURSA.search(descriere or '')
	return m.group(1) if m else ''


def _text_descriere(strofa):
	d = strofa.get('description', '')
	if '\n' in d:
		rezumat, extins = d.split('\n', 1)
	else:
		rezumat, extins = d, ''
	extins = '\n'.join(x for x in extins.split('\n')).strip()
	return rezumat, extins


def licenta_pachet(s):
	"""Licenta declarata de pachet; descrierea retetelor vechi are campul License."""
	text = s.get('license', '')
	if not text:
		m = re.search(r'^License:\s*([A-Za-z0-9.+() /-]+?)(?:,|;|$)',
			s.get('description', ''), re.M | re.I)
		text = m.group(1) if m else ''
	return _curat(text, 160).replace('\n', ' ').strip()


def _metadate_pachet(s, sursa):
	"""Date exclusiv din index, inghetate inaintea aplicarii starii instalate."""
	p = Pachet(s['package'])
	p.versiune = s.get('version', '')
	p.arhitectura = s.get('architecture', '')
	p.marime = _int(s.get('size'))
	p.marime_instalat = _int(s.get('installed-size'))
	p.sursa = sursa
	p.depinde = _dependente(s.get('depends', ''))
	p.texte(*_text_descriere(s))
	p.licenta = licenta_pachet(s)
	p.fisier = s.get('filename', '')
	p.sectiune = s.get('section', '').strip().lower()
	p.arhiva = arhiva_sursa(s.get('description', ''))
	v2 = H.din_control(s)
	p.python2 = v2.motiv if v2.python2 else v2.python2
	p.dependinte_py2 = list(v2.dependinte)
	return (p.nume, p.categorie, p.titlu, p.subtitlu, p.descriere, p.versiune,
		p.marime, p.marime_instalat, p.sursa, tuple(p.depinde), p.arhitectura,
		p.sectiune, p.fisier, p.arhiva, p.python2, tuple(p.dependinte_py2), p.licenta), p


def _pachet_din_metadate(date):
	"""Un obiect nou pentru fiecare catalog; numai sirurile/tuplele sunt partajate."""
	p = Pachet.__new__(Pachet)
	(p.nume, p.categorie, p.titlu, p.subtitlu, p.descriere, p.versiune,
		p.marime, p.marime_instalat, p.sursa, depinde, p.arhitectura,
		p.sectiune, p.fisier, p.arhiva, p.python2, dependinte_py2, p.licenta) = date
	p.depinde = list(depinde)
	p.dependinte_py2 = list(dependinte_py2)
	p.versiune_instalata = p.destinatie = p.dosar_plugin = p.versiune_plugin = ''
	p.stare_instalare = ''
	p.din_imagine = False
	p.softcam_nostru = None
	return p


def _marime_metadate(date):
	# Supraevaluare intentionata: si referintele repetate se numara, plus locul
	# intrarii din OrderedDict. Sunt admise numai valori imuabile din parser.
	return getsizeof(date) + sum(getsizeof(x) +
		(sum(getsizeof(v) for v in x) if isinstance(x, tuple) else 0) for x in date)


def _pachet_sursa(s, sursa, generatie):
	global _octeti_metadate
	# Cheie prin continutul complet, inclusiv campurile control adaugate ulterior.
	# Pachetele cu texte proprii se traduc la fiecare incarcare, in limba curenta.
	cheie = (sursa, H.DEPENDINTE_PERECHI) + tuple(v for camp in sorted(s.items()) for v in camp)
	memoreaza = s['package'] not in OWN_PACKAGE_TEXTS
	with _zavor_indici:
		vechi = _date_metadate.get(cheie) if memoreaza and generatie == _generatie_strofe else None
		if vechi is not None:
			_date_metadate.move_to_end(cheie)
	if vechi is not None:
		return _pachet_din_metadate(vechi[0])
	date, p = _metadate_pachet(s, sursa)
	if memoreaza:
		marime = _marime_metadate(cheie) + _marime_metadate(date) + 256
		with _zavor_indici:
			if generatie == _generatie_strofe and marime <= _MARIME_METADATE:
				precedent = _date_metadate.pop(cheie, None)
				if precedent is not None:
					_octeti_metadate -= precedent[1]
				while _date_metadate and (len(_date_metadate) >= _MAXIM_METADATE or
						_octeti_metadate + marime > _MARIME_METADATE):
					_octeti_metadate -= _date_metadate.popitem(last=False)[1][1]
				_date_metadate[cheie] = (date, marime)
				_octeti_metadate += marime
	return p


class Catalog(object):
	def __init__(self):
		self.configurare = Configurare()
		self.pachete = {}               # nume -> Pachet (doar cele care se arata)
		self.dupa_dosar = {}            # dosarul pluginului (.../Plugins/Cat/Nume) -> numele pachetului
		self.varsta_liste = 0           # mtime-ul celei mai noi liste (0 = nicio lista)
		self.surse_cu_lista = []
		self.erori = []
		self._toate = {}                # si pachetele ascunse (dependentele), pentru textul confirmarii
		self.generatie_versiuni = 0     # completari locale primite pe firul principal
		# 0.7.4: pachetele python3*/libpython3* din liste (nume -> (versiunea cea mai noua, sursa ei)) si cele instalate: perechile
		# pentru dependintele Python 2 ale pachetelor vechi (Components/HdsExtensiiLucru.perechiPython3)
		self.python3 = {}
		self.python3_instalate = set()
		# PLG1512A (15.12.2026): sursa -> sha256 al listei citite (amprente_liste), ca dupa un opkg update cu aceleasi
		# liste ecranul sa nu mai citeasca tot catalogul inca o data (HdsExtensiiLucru.listeNeschimbate)
		self.amprente_liste = {}

	def categorii(self):
		"""Categoriile care au macar un pachet, in ordinea filelor, cu numarul lor."""
		numar = {}
		for p in self.pachete.values():
			numar[p.categorie] = numar.get(p.categorie, 0) + 1
		return [(c, _t(ETICHETE[c]), numar[c]) for c, _e, _i in CATEGORII if c in numar]

	def din_categoria(self, categorie):
		rez = [p for p in self.pachete.values() if p.categorie == categorie]
		rez.sort(key=lambda p: (p.titlu.lower(), p.nume))
		return rez

	def actualizari(self):
		rez = [p for p in self.pachete.values() if p.actualizare]
		rez.sort(key=lambda p: (p.titlu.lower(), p.nume))
		return rez

	def cauta(self, text):
		t = (text or '').strip().lower()
		if not t:
			return []
		rez = [p for p in self.pachete.values()
			if t in p.titlu.lower() or t in p.nume.lower() or t in p.subtitlu.lower()]
		rez.sort(key=lambda p: (not p.titlu.lower().startswith(t), p.titlu.lower(), p.nume))
		return rez

	def pachet_pentru_dosar(self, dosar):
		n = self.dupa_dosar.get((dosar or '').rstrip('/'))
		return self.pachete.get(n) if n else None

	def dependente_de_instalat(self, pachet):
		"""Dependentele din surse care nu sunt instalate (doar pentru textul confirmarii), cu nume afisabile."""
		rez = []
		for n in pachet.depinde:
			p = self._toate.get(n)
			if p is not None and not p.instalat and p.disponibil:
				rez.append(p)
		return rez


def _arhitectura_buna(arh, arhitecturi):
	if not arhitecturi:
		return True
	return arh in arhitecturi


def incarca(radacina='/'):
	"""Tot catalogul. Nu arunca exceptii: ce nu se poate citi ajunge in catalog.erori."""
	cat = Catalog()
	generatie = _generatie_strofe
	try:
		cat.configurare = citeste_configurarea(radacina)
	except Exception as e:
		cat.erori.append('configurare: %s' % e)
	conf = cat.configurare
	toate = {}

	# 1. listele din surse
	dosar_liste = _cale(radacina, conf.lists_dir)
	cu_python2 = set()               # sursele care au Python 2 insusi (python-core 2.x): feeduri ale imaginilor vechi
	for sursa, _adresa in conf.surse:
		f = os.path.join(dosar_liste, sursa)
		if not os.path.isfile(f):
			continue
		# PLG1512A: semnul citirii de mai jos se ia numai din citirea asta (_amprenta_citirii)
		_ultime_semne.pop((_fire.get_ident(), os.path.abspath(f)), None)
		try:
			cat.varsta_liste = max(cat.varsta_liste, int(os.path.getmtime(f)))
		except OSError:
			pass
		cat.surse_cu_lista.append(sursa)
		for i, s in enumerate(citeste_strofe(f)):
			if not i & 31:
				_cedeaza()
			n = s.get('package', '')
			if not nume_valid(n) or not in_catalog(n):
				if H.e_python2_insusi(s):
					cu_python2.add(sursa)
				elif nume_valid(n) and H.e_pachet_python3(n) and _arhitectura_buna(s.get('architecture', ''), conf.arhitecturi):
					v3 = s.get('version', '')
					vechi3 = cat.python3.get(n)
					if vechi3 is None or compara_versiuni(v3, vechi3[0]) > 0:
						cat.python3[n] = (v3, sursa)
				continue
			arh = s.get('architecture', '')
			if not _arhitectura_buna(arh, conf.arhitecturi):
				continue
			p = toate.get(n)
			v = s.get('version', '')
			if p is not None and p.versiune:
				r = compara_versiuni(v, p.versiune)
				# aceeasi versiune: arhitectura cu prioritatea mai mare (ca opkg)
				if r < 0 or (r == 0 and conf.arhitecturi.get(arh, 0) <= conf.arhitecturi.get(p.arhitectura, 0)):
					continue
			toate[n] = _pachet_sursa(s, sursa, generatie)
		# PLG1512A: amprenta octetilor din care tocmai s-a citit lista (fara a o citi inca o data)
		cat.amprente_liste[sursa] = _amprenta_citirii(f)

	# 1b. pachetele cu cod Python din feedurile imaginilor cu Python 2 (grupul sursei are python-core 2.x), care nu cer
	# nimic din Python 3: facute pentru Python 2 (0.6.8)
	if cu_python2:
		grupe = set(H.grup_sursa(conf.adresa(x)) for x in cu_python2)
		for p in toate.values():
			if p.python2 is None and p.sursa and p.categorie in H.FELURI_COD and \
					H.grup_sursa(conf.adresa(p.sursa)) in grupe:
				p.python2 = (H.FEED, p.sursa)

	# 2. pachetele instalate
	status = _cale(radacina, conf.status_file)
	instalate = []
	for i, s in enumerate(citeste_strofe(status)):
		if not i & 63:
			_cedeaza()
		n = s.get('package', '')
		st = s.get('status', '')
		stare = st.split()[-1:]
		incomplet = stare and stare[0] in ('half-installed', 'half-configured', 'unpacked')
		if not n or (not incomplet and ('installed' not in st.split() or 'not-installed' in st)):
			continue
		instalate.append((n, s))
		if not incomplet and H.e_pachet_python3(n):
			cat.python3_instalate.add(n)
	dosar_info = _cale(radacina, conf.info_dir)
	for n, s in instalate:
		if not in_catalog(n) or not nume_valid(n):
			continue
		p = toate.get(n)
		if p is None:
			_cedeaza()
			p = toate[n] = Pachet(n)
			control = citeste_strofe(os.path.join(dosar_info, n + '.control'))
			sursa_text = control[0] if control else s
			p.texte(*_text_descriere(sursa_text))
			p.licenta = licenta_pachet(sursa_text)
			p.arhiva = arhiva_sursa(sursa_text.get('description', ''))
			p.marime_instalat = _int(sursa_text.get('installed-size'))
			p.depinde = _dependente(s.get('depends', ''))
		p.versiune_instalata = s.get('version', '') or '?'
		p.stare_instalare = s.get('status', '').split()[-1]

	# 3. ce plugin (dosar) tine fiecare pachet instalat
	liste_instalate = {}
	for n, _s in instalate:
		if not n.startswith('enigma2'):
			continue
		_cedeaza()
		fisiere = liste_instalate[n] = []
		for r in _randuri(os.path.join(dosar_info, n + '.list')):
			r = r.split('\t', 1)[0].strip()
			if not r or r == '.':
				continue
			fisiere.append(r.rstrip('/'))
			# si pluginul compilat ca modul nativ (plugin.so, plugin.cpython-314-<arh>.so), ca in PluginComponent.numeFisierePlugin
			intrare = _FISIER_PLUGIN.match(r)
			if intrare:
				dosar = intrare.group(1)
				cat.dupa_dosar[dosar] = n
				if n in toate:
					toate[n].dosar_plugin = dosar
		# NCM0712A: softcam-ul instalat e al nostru (are /usr/share/hdsatelit/cam/<modul>.json) sau strain; si cand versiunea
		# noua vine din alt feed decat ale noastre, hotaraste opkg (epoca aceluia nu e a noastra)
		if e_softcam(n) and n in toate:
			p = toate[n]
			p.softcam_nostru = lista_softcam_nostru(fisiere) or bool(p.sursa and not sursa_noastra(conf.adresa(p.sursa)))

	# Catalogul se citeste pe firul de lucru; desenarea TV/web foloseste numai valoarea capturata.
	try:
		from Components.HdsVersiunePlugin import diferita
	except ImportError:
		from HdsVersiunePlugin import diferita
	for p in toate.values():
		if p.versiune_instalata and p.dosar_plugin:
			_cedeaza()
			def gata(value, p=p):
				if p.versiune_plugin != value:
					p.versiune_plugin = value
					cat.generatie_versiuni += 1
			p.versiune_plugin = diferita(_cale(radacina, p.dosar_plugin), p.versiune_instalata, gata=gata)

	# Unele pachete separa modulele interne ale unui plugin. Ele raman
	# pentru dependente, dar nu sunt extensii de sine statatoare.
	interne = set()
	for n, fisiere in liste_instalate.items():
		if n not in toate or toate[n].dosar_plugin:
			continue
		radacini = set()
		for r in fisiere:
			m = _DOSAR_PLUGIN.match(r)
			if m:
				radacini.add(m.group(1))
		if len(radacini) != 1:
			continue
		parinte = radacini.pop()
		if parinte not in cat.dupa_dosar:
			continue
		if all(r == parinte or r.startswith(parinte + '/') or
				parinte.startswith(r + '/') for r in fisiere):
			interne.add(n)

	# Pachetele de pe stick (NAV8; din STK0512A orice pachet din feed care nu a incaput in memoria interna) au o baza
	# opkg proprie: conteaza ca instalate, cu destinatia lor (stergerea si actualizarea merg tot acolo), numai cat stickul
	# e pus. Listele lor au in fata prefixul destinatiei (legatura stabila /etc/hds-stick/radacina/usr/... din 0.8.0, calea
	# reala a stickului din STK0612A): dosarul pluginului se citeste fara el (S.relDinLista), ca la cele din radacina.
	try:
		from Components import HdsAplicatiiStick as S
		if S.gasesteStick(radacina):
			info_stick = os.path.join(S._dosarOpkg(radacina), 'info')
			for n, versiune in S.instalate(radacina).items():
				if not in_catalog(n) or not nume_valid(n) or (n in toate and toate[n].instalat):
					continue
				p = toate.get(n)
				if p is None:
					p = toate[n] = Pachet(n)
					control = citeste_strofe(os.path.join(info_stick, n + '.control'))
					if control:
						p.texte(*_text_descriere(control[0]))
						p.licenta = licenta_pachet(control[0])
						p.marime_instalat = _int(control[0].get('installed-size'))
						p.depinde = _dependente(control[0].get('depends', ''))
				p.versiune_instalata, p.destinatie = versiune, S.DEST
				p.stare_instalare = 'installed'
				if H.e_pachet_python3(n):
					cat.python3_instalate.add(n)
				if e_softcam(n):
					# NCM0712A: ca la cele din radacina, dupa calea fara prefixul destinatiei
					cai = []
					for r in _randuri(os.path.join(info_stick, n + '.list')):
						rel = S.relDinLista(r)
						cai.append('/' + rel if rel is not None else r)
					p.softcam_nostru = lista_softcam_nostru(cai) or bool(p.sursa and not sursa_noastra(conf.adresa(p.sursa)))
				if not n.startswith('enigma2') or p.dosar_plugin:
					continue
				for r in _randuri(os.path.join(info_stick, n + '.list')):
					rel = S.relDinLista(r)
					r = '/' + rel if rel is not None else r.split('\t', 1)[0].strip()
					intrare = _FISIER_PLUGIN.match(r)
					if intrare:
						cat.dupa_dosar[intrare.group(1)] = n
						p.dosar_plugin = intrare.group(1)
	except ImportError:
		pass
	except (OSError, UnicodeError, ValueError) as e:
		cat.erori.append('application storage: %s' % e)

	# Manifestul ramane cel de la constructie, inclusiv dupa actualizarea unui pachet.
	# Pastram datele complete pentru dependente; listele extensiilor arata numai ce pune omul.
	din_imagine = I.pacheteImagine(radacina)
	for n, p in toate.items():
		p.din_imagine = n in din_imagine
	cat._toate = toate
	arata_imagine = getattr(I, 'arataPacheteImagine', lambda rad: False)(radacina)
	cat.pachete = dict((n, p) for n, p in toate.items()
		if n in PACHETE_APLICATII or n == 'hds-calibration-assets' or (se_arata(n) and (not p.din_imagine or arata_imagine or esteLimba(n)) and n not in interne and not (n.startswith(PREFIX_PROBA) and not p.instalat)))
	try:
		from Components import HdsIPAudio
		HdsIPAudio.completeazaCatalog(cat, Pachet, radacina)
	except ImportError:
		pass
	return cat


def marime_din_fisiere(nume, dosar_info=None):
	"""Cati octeti ocupa fisierele obisnuite ale unui pachet instalat, din info_dir/<pachet>.list; 0 daca nu se stie."""
	total = 0
	for r in _randuri(os.path.join(dosar_info or DOSAR_INFO, nume + '.list')):
		try:
			s = os.lstat(r.split('\t', 1)[0].strip())
		except (OSError, ValueError):
			continue
		if stat.S_ISREG(s.st_mode):
			total += s.st_size
	return total


def _randuri(cale):
	try:
		if cale.endswith('.list'):
			return randuri_lista(cale)
		with open(cale, 'r', encoding='utf-8', errors='replace') as fh:
			return fh.read().splitlines()
	except OSError:
		return []


def text_varsta(momentul, acum=None):
	"""„azi, 14:32", „ieri, 09:10", „31.12, 18:00"."""
	if not momentul:
		return ''
	acum = acum or time.time()
	a = time.localtime(acum)
	m = time.localtime(momentul)
	if (a.tm_year, a.tm_yday) == (m.tm_year, m.tm_yday):
		zi = _t('azi')
	elif (acum - momentul) < 2 * 86400 and time.localtime(acum - 86400).tm_yday == m.tm_yday:
		zi = _t('ieri')
	else:
		zi = '%02d.%02d' % (m.tm_mday, m.tm_mon)
	return '%s, %02d:%02d' % (zi, m.tm_hour, m.tm_min)


# ---------------------------------------------------------------- sursele adaugate de utilizator

_FARA_DIACRITICE = dict(zip(map(ord, 'ăâîșşțţĂÂÎȘŞȚŢ'), 'aaissttAAISSTT'))


def curata_nume_sursa(text):
	"""din ce a scris utilizatorul: litere mici fara diacritice, spatiile devin '-', restul semnelor dispar"""
	text = (text or '').strip().translate(_FARA_DIACRITICE).lower()
	text = re.sub(r'\s+', '-', text)
	text = re.sub(r'[^a-z0-9_.\-]', '', text)
	return text.lstrip('-_.')[:32]


def verifica_sursa(nume, adresa, existente=(), noua=False):
	"""None daca sursa se poate adauga, altfel motivul, pentru ecran. Opkg citeste fisierul pe cuvinte si randuri,
	deci un nume sau o adresa cu spatii, ghilimele sau randuri noi ar putea adauga optiuni: nu trec de tipare."""
	if not nume or not _NUME_SURSA.match(nume):
		return _t('Numele poate avea doar litere mici, cifre și semnele - _ . (cel mult 32).')
	if nume in existente:
		return _t('Există deja un feed cu numele „%s”.') % nume
	if not adresa or len(adresa) > 300 or not _ADRESA_SURSA.match(adresa):
		return _t('Adresa trebuie să înceapă cu http:// sau https:// și să nu aibă spații sau semne speciale.')
	if noua:
		try:
			cale = urlsplit(adresa).path
		except ValueError:
			return _t('Adresa trebuie să înceapă cu http:// sau https:// și să nu aibă spații sau semne speciale.')
		if re.search(r'/file-download/[0-9]+/*(?:Packages(?:\.gz)?)?/*$', cale, re.I):
			return _t('Adresa feedului indică o descărcare de fișier. Este necesară adresa listei de pachete oferită de autor.')
	return None


def citeste_surse_utilizator(radacina='/'):
	"""[(nume, adresa)] din fisierul utilizatorului; un rand care nu trece verificarea e sarit"""
	rez = []
	for r in _randuri(_cale(radacina, FISIER_SURSE_UTILIZATOR)):
		parti = r.split()
		if len(parti) == 3 and parti[0] in ('src', 'src/gz') and verifica_sursa(parti[1], parti[2], [n for n, _a in rez]) is None:
			rez.append((parti[1], parti[2]))
	return rez


def scrie_surse_utilizator(surse, radacina='/'):
	"""scrie fisierul utilizatorului doar cu randuri `src/gz nume adresa` verificate; intai .nou, apoi rename.
	Intoarce None sau textul erorii."""
	randuri = ['# Surse de pachete adaugate din gestionarul de extensii HDSatelit. Nu sunt verificate de HD Satelit.']
	vazute = []
	for nume, adresa in surse:
		motiv = verifica_sursa(nume, adresa, vazute)
		if motiv:
			return motiv
		vazute.append(nume)
		randuri.append('src/gz %s %s' % (nume, adresa))
	cale = _cale(radacina, FISIER_SURSE_UTILIZATOR)
	nou = cale + '.nou'
	try:
		dosar = os.path.dirname(cale)
		if not os.path.isdir(dosar):
			os.makedirs(dosar)
		if not surse:
			if os.path.exists(cale):
				os.remove(cale)
			return None
		with open(nou, 'w', encoding='utf-8') as fh:
			fh.write('\n'.join(randuri) + '\n')
			fh.flush()
			os.fsync(fh.fileno())
		os.replace(nou, cale)       # ca rename pe receptor; si peste un fisier existent pe PC (probe)
	except (OSError, IOError) as e:
		try:
			os.remove(nou)
		except OSError:
			pass
		return _t('Fișierul feedurilor nu s-a putut scrie (%s).') % (getattr(e, 'strerror', None) or e)
	return None


# ---------------------------------------------------------------- cache-ul opkg

# lacatul lui opkg 0.10 din imagine: /run/opkg.lock (valoare compilata, opkg.conf nu are lock_file; vazut pe receptor in
# timpul unei instalari). /var/run duce in /var/volatile/run, alt dosar: cu /var/run/opkg.lock, curata_cache
# lua un lacat pe care opkg nu-l foloseste si stergea pachetele si cat rula alt opkg. Aceeasi cale ca
# Components/HdsActualizari.LACAT_OPKG (de acolo nu se importa: HdsActualizari importa modulul acesta).
LACAT_OPKG = '/run/opkg.lock'


def curata_cache(radacina='/', lacat=LACAT_OPKG):
	"""Sterge pachetele (.ipk) descarcate de opkg in cache_dir, dupa o instalare: pe receptor cache-ul e in RAM
	(/var/cache -> /var/volatile/cache) si opkg le tinea pana la repornire (0.6.6; un pachet al imaginii are ~20 MB).
	Numai cu lacatul lui opkg luat (lockf, fara asteptare): cat ruleaza alt opkg nu se atinge nimic (ar putea instala
	chiar un fisier de acolo). Aici lacatul se ia intentionat (cateva milisecunde, cat se sterg fisierele), ca sa nu
	porneasca alt opkg chiar atunci. Fisierul lacatului nu se face: opkg il sterge la iesire, deci lipsa lui = niciun opkg,
	iar altii il cauta dupa simpla existenta (HdsBetaTester.opkgLucreaza); unul ramas dupa un opkg oprit se ia ca oricare.
	Listele din cache (*_Packages.gz) raman. Intoarce numarul fisierelor sterse, sau None cand ruleaza alt opkg."""
	conf = citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.cache_dir)
	try:
		nume = [n for n in os.listdir(dosar) if n.endswith('.ipk')]
	except OSError:
		return 0
	if not nume:
		return 0
	fd = None
	try:
		import fcntl
	except ImportError:            # probele de pe Windows: fara lacat
		fcntl = None
	if fcntl is not None:
		try:
			fd = os.open(_cale(radacina, lacat), os.O_RDWR)
		except OSError as e:
			import errno
			if e.errno != errno.ENOENT:
				return None
			fd = None              # fara fisier nu ruleaza niciun opkg (il face si il sterge el)
	if fd is not None:
		try:
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			os.close(fd)
			return None
	sterse = 0
	try:
		for n in nume:
			p = os.path.join(dosar, n)
			try:
				if os.path.isfile(p) and not os.path.islink(p):
					os.remove(p)
					sterse += 1
			except OSError:
				pass
	finally:
		if fd is not None:
			try:
				fcntl.lockf(fd, fcntl.LOCK_UN)
			except (IOError, OSError):
				pass
			os.close(fd)
	return sterse


# ---------------------------------------------------------------- playerele comune si pachetele imaginii: fara --autoremove

# VOD0112A (asistenta AS346, 01.12.2026, SF8008 0.8.0): stergerea unei extensii din Extensii (opkg remove --autoremove
# enigma2-plugin-extensions-lukatv) a sters si ServiceApp, venit ca dependinta a ei; GT IPTV Player Pro il folosea fara sa-l
# ceara in Depends si n-a mai pornit niciun flux. opkg-ul imaginii (0.10, libsolv; probat sub qemu cu el insusi) sterge la
# --autoremove orice pachet cu "Auto-Installed: yes" pe care nu-l mai cere altul. Nici `opkg install` peste el, nici
# `opkg flag user` nu scot marcajul, iar `opkg flag hold` l-ar opri si de la actualizari. Deci, inaintea unei stergeri cu
# --autoremove (Components/Ipkg.py, pe firul de dinainte), playerele si bibliotecile folosite de mai multe extensii si pachetele
# puse la constructia imaginii devin instalate de utilizator: randul "Auto-Installed: yes" iese din strofa lor. Restul fisierului
# ramane octet cu octet; dependintele unei extensii care nu sunt nici comune, nici ale imaginii pleaca cu ea, ca pana acum.
PACHETE_COMUNE = frozenset((
	'enigma2-plugin-systemplugins-serviceapp', 'exteplayer3', 'gstplayer', 'gstplayer2', 'libgstplayer-1.0-0', 'ffmpeg',
	'rtmpdump', 'librtmp1', 'uchardet', 'hlsdl', 'f4mdump', 'duktape', 'streamlink', 'streamlinksrv', 'python3-streamlink',
	'python3-yt-dlp', 'python3-youtube-dl', 'yt-dlp', 'wget', 'curl', 'gstreamer1.0-libav',
	'enigma2-plugin-extensions-streamlinkwrapper', 'enigma2-plugin-extensions-ytdlpwrapper', 'enigma2-plugin-extensions-ytdlwrapper',
))
PREFIXE_COMUNE = ('gstreamer1.0-plugins-', 'gstreamer1.0-libav', 'python3-yt-dlp', 'python3-streamlink', 'libavcodec', 'libavformat',
	'libavutil', 'libswresample', 'libswscale', 'libavfilter')
_AUTOMAT = re.compile(r'^auto-installed:\s*yes\s*$', re.I)
_AUTOMAT_ORIUNDE = re.compile(r'^auto-installed:\s*yes\s*$', re.I | re.M)


def pachet_comun(nume):
	"""Un player sau o biblioteca pe care o folosesc mai multe extensii, adesea fara sa o ceara in Depends."""
	return nume in PACHETE_COMUNE or nume.startswith(PREFIXE_COMUNE)


def fara_marcaj_automat(text, pastreaza):
	"""(textul fisierului de stare fara "Auto-Installed: yes" la pachetele pentru care pastreaza(nume) e adevarat, numele
	schimbate). Toate celelalte randuri raman cum erau, cu ordinea si spatiile lor."""
	rez, schimbate, strofa = [], [], []

	def inchide():
		nume = ''
		for r in strofa:
			if r[:8].lower() == 'package:':
				nume = r.split(':', 1)[1].strip()
		if nume and pastreaza(nume):
			noi = [r for r in strofa if not _AUTOMAT.match(r)]
			if len(noi) != len(strofa):
				schimbate.append(nume)
				strofa[:] = noi
		rez.extend(strofa)
		del strofa[:]

	for r in text.split('\n'):
		if r.strip():
			strofa.append(r)
		else:
			inchide()
			rez.append(r)
	inchide()
	return '\n'.join(rez), schimbate


def limbi_protejate(radacina='/'):
	"""LMB1 / REV0212C: numele pachetelor cataloagelor care nu pleaca niciodata (engleza, romana si limba aleasa)."""
	try:
		from Components import HdsLimbiFeed as L
	except ImportError:
		import HdsLimbiFeed as L
	rad = radacina or '/'
	return frozenset(L.PREFIX + c for c in ('en', 'ro', L.cod(L.aleasa(rad))))


def pastreaza_instalate(radacina='/', imagine=None, lacat=LACAT_OPKG):
	"""Pachetele comune (pachet_comun), cele ale imaginii (manifestul de la constructie, HdsPluginuriImagine.pacheteImagine) si
	cataloagele protejate ale limbilor (limbi_protejate, REV0212C), instalate ca dependinte, devin instalate de utilizator, ca un
	`opkg remove --autoremove` sa nu le mai stearga. Numai cu
	lacatul lui opkg luat (ca la curata_cache) si numai cand e ceva de schimbat; scrierea e atomica (alt fisier, fsync, rename).
	-> lista numelor schimbate ([] = nimic de facut), sau None cand nu s-a putut (alt opkg ruleaza, manifestul sau fisierul de
	stare nu se pot citi ori scrie): atunci Components/Ipkg.py sterge fara --autoremove."""
	try:
		conf = citeste_configurarea(radacina)
		cale = _cale(radacina, conf.status_file)
		with open(cale, 'rb') as fh:
			text = fh.read().decode('utf-8', 'surrogateescape')
	except (OSError, IOError) as e:
		import errno
		if getattr(e, 'errno', None) == errno.ENOENT:
			return []              # niciun pachet instalat: nimic de pastrat (si opkg ar cadea oricum)
		print('[HdsPachete] starea pachetelor: %s' % type(e).__name__)
		return None
	if not _AUTOMAT_ORIUNDE.search(text):
		return []
	if imagine is None:
		try:
			try:
				from Components.HdsPluginuriImagine import pacheteImagine
			except ImportError:
				from HdsPluginuriImagine import pacheteImagine
			imagine = pacheteImagine('' if radacina == '/' else radacina)
		except Exception as e:
			print('[HdsPachete] pachetele imaginii: %s' % type(e).__name__)
			return None
	imagine = frozenset(imagine or ())
	try:
		limbi = limbi_protejate(radacina)
	except Exception as e:
		print('[HdsPachete] limbile protejate: %s' % type(e).__name__)
		return None

	def pastreaza(nume):
		return pachet_comun(nume) or nume in imagine or nume in limbi

	if not fara_marcaj_automat(text, pastreaza)[1]:
		return []
	fd = None
	try:
		import fcntl
	except ImportError:            # probele de pe Windows: fara lacat
		fcntl = None
	if fcntl is not None:
		try:
			fd = os.open(_cale(radacina, lacat), os.O_RDWR)
		except OSError as e:
			import errno
			if e.errno != errno.ENOENT:
				return None
			fd = None              # fara fisier nu ruleaza niciun opkg (il face si il sterge el)
	if fd is not None:
		try:
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			os.close(fd)
			return None
	tmp = cale + '.hds-pastrate'
	try:
		with open(cale, 'rb') as fh:
			text = fh.read().decode('utf-8', 'surrogateescape')
		nou, schimbate = fara_marcaj_automat(text, pastreaza)
		if schimbate:
			mod = stat.S_IMODE(os.stat(cale).st_mode)
			with open(tmp, 'wb') as fh:
				fh.write(nou.encode('utf-8', 'surrogateescape'))
				fh.flush()
				os.fsync(fh.fileno())
			os.chmod(tmp, mod)
			os.replace(tmp, cale)
			print('[HdsPachete] instalate de utilizator acum (nu mai pleaca la --autoremove): %s' % ', '.join(schimbate))
		return schimbate
	except (OSError, IOError) as e:
		print('[HdsPachete] starea pachetelor, scrierea: %s' % type(e).__name__)
		try:
			os.remove(tmp)
		except OSError:
			pass
		return None
	finally:
		if fd is not None:
			try:
				fcntl.lockf(fd, fcntl.LOCK_UN)
			except (IOError, OSError):
				pass
			os.close(fd)


# ---------------------------------------------------------------- pachetele neconfigurate si jurnalele pe disc

# starile din Status (opkg) ale unui pachet despachetat dar neconfigurat: scriptul lui de dupa instalare (postinst) a
# cazut sau instalarea s-a oprit la jumatate
STARI_NECONFIGURATE = ('unpacked', 'half-configured', 'half-installed')
# jurnalele care trebuie sa ramana dupa repornire stau in dosarul jurnalelor de pe memoria interna (il arata Jurnalele
# sistemului pe televizor si in interfata web); fiecare cel mult MARIME_JURNAL, plus o copie veche (<nume>.1)
DOSAR_JURNALE = '/home/root/logs'
MARIME_JURNAL = 128 * 1024
def fara_parola(text):
	"""Textul intreg, si cu numele si parola din adrese (REGULA 0, ASI7: in imagine nu se mascheaza nimic pana dupa 1.0;
	jurnalul extensiilor de pe receptor arata adresele surselor asa cum sunt). Numele ramane pentru cei care il cheama."""
	return text if isinstance(text, str) else str(text)


def pachete_neconfigurate(radacina='/', conf=None):
	"""Numele pachetelor din status-ul opkg ramase neconfigurate (STARI_NECONFIGURATE), in ordine. opkg 0.8.0 incearca
	sa le configureze din nou la sfarsitul ORICAREI instalari (opkg_configure_packages) si iese cu 255 cand unul cade
	iar, chiar daca pachetele cerute s-au instalat bine."""
	conf = conf or citeste_configurarea(radacina)
	rez = []
	for s in citeste_strofe(_cale(radacina, conf.status_file)):
		n = s.get('package', '')
		stare = s.get('status', '').split()
		if n and any(x in stare for x in STARI_NECONFIGURATE):
			rez.append(n)
	return sorted(set(rez))


def scrie_jurnal_rotit(cale, text, maxim=MARIME_JURNAL, sincron=False):
	"""Adauga text la jurnalul `cale`. Cand ar trece de `maxim` octeti, jurnalul de pana acum trece in <cale>.1 (unul
	singur vechi; cel dinainte se pierde), deci pe disc stau cel mult 2 x maxim. Dosarul trebuie sa existe (pe receptor
	DOSAR_JURNALE il face paznicul la pornire; nu se face de aici, ca probele de pe PC sa nu scrie in afara dosarelor
	lor); fara legaturi simbolice (O_NOFOLLOW, si o legatura pusa in locul fisierului nu se urmeaza), fisier nou cu
	drepturile 0600. sincron: fsync dupa scriere (o repornire dura a receptorului, de pilda de la watchdogul HW, lasa
	altfel randurile din ultimul minut zerouri pe eMMC). sincron=SINCRON_FUNDAL: scrierea ramane aici (ordinea randurilor
	si rotirea sunt ale apelantului), iar fsync-ul il face un fir separat (sincronizeaza_in_fundal). False la orice eroare
	(nu arunca)."""
	date = (text if isinstance(text, str) else str(text)).encode('utf-8', 'replace')[:maxim]
	fundal = sincron == SINCRON_FUNDAL
	try:
		if not os.path.isdir(os.path.dirname(cale) or '.') or os.path.islink(cale):
			return False
		if os.path.isfile(cale) and os.path.getsize(cale) + len(date) > maxim:
			os.replace(cale, cale + '.1')
			if fundal:
				sincronizeaza_in_fundal(cale + '.1')
		fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0) |
			getattr(os, 'O_BINARY', 0), 0o600)
		try:
			os.write(fd, date)
			if sincron and not fundal:
				os.fsync(fd)
		finally:
			os.close(fd)
		if fundal:
			sincronizeaza_in_fundal(cale)
		return True
	except (IOError, OSError):
		return False


# fsync-ul jurnalelor pe un fir separat (0.7.5 ASM, TODO 15.11 00:02 (HdsPachete in fir)): pe Vu+ Solo SE, in timpul
# actualizarii, HdsActualizari._jurnal facea fsync pe firul enigma2 la fiecare rand scris de opkg, iar opkg scria in
# acelasi timp pe memoria interna: firul principal statea 2,8-4 s (HdsPaznic, asistenta 011723) si tastele intarziau pana
# la 1,4 s. Acum firul enigma2 numai scrie (in memoria nucleului, cateva microsecunde); fsync-ul il face un singur fir pe
# fisier, care se reia o data daca s-au mai scris randuri cat lucra (cererile din timpul lui nu pornesc alte fire). Ce s-a
# scris ramane si dupa repornirea interfetei (memoria nucleului nu se pierde); fsync-ul tine randurile si dupa o repornire
# dura, ca inainte, cu o intarziere de cel mult cat dureaza un fsync.
SINCRON_FUNDAL = 'fundal'


class _ScriitorJurnale:
	"""O singura coada, in ordinea cererilor, cu limita de memorie si bariera la iesire."""
	def __init__(self):
		import threading
		from collections import deque
		self._cond = threading.Condition()
		self._coada = deque()
		self._octeti = self._cerut = self._scris = 0
		self._pornit = False

	def trimite(self, cale, text, maxim, sincron):
		import _thread
		date = (text if isinstance(text, str) else str(text)).encode('utf-8', 'replace')[:maxim]
		with self._cond:
			if self._octeti + len(date) > 1024 * 1024:
				print('[HdsPachete] jurnalul asteapta discul; coada este plina')
				return False
			if not self._pornit:
				try:
					_thread.start_new_thread(self._ruleaza, ())
				except Exception:
					return False
				self._pornit = True
			self._cerut += 1
			self._coada.append((self._cerut, cale, date, maxim, sincron))
			self._octeti += len(date)
			self._cond.notify()
		return True

	def _ruleaza(self):
		import threading
		threading.current_thread().name = 'HdsJurnaleDisc'
		while True:
			with self._cond:
				while not self._coada:
					self._cond.wait()
				cerut, cale, date, maxim, sincron = self._coada.popleft()
			try:
				if not scrie_jurnal_rotit(cale, date.decode('utf-8', 'replace'), maxim, bool(sincron)):
					print('[HdsPachete] jurnalul nu a putut fi scris')
			except Exception as eroare:
				print('[HdsPachete] jurnalul: %s' % type(eroare).__name__)
			finally:
				with self._cond:
					self._octeti -= len(date)
					self._scris = cerut
					self._cond.notify_all()

	def asteapta(self, timeout=2):
		with self._cond:
			cerut = self._cerut
			return self._cond.wait_for(lambda: self._scris >= cerut, timeout)


_scriitorJurnale = _ScriitorJurnale()


def scrie_jurnal_fundal(cale, text, maxim=MARIME_JURNAL, sincron=False):
	"""Accepta un rand fara I/O pe apelant; rezultatul confirma numai punerea in coada."""
	return _scriitorJurnale.trimite(cale, text, maxim, sincron)


import atexit
atexit.register(_scriitorJurnale.asteapta)

_sincron_fundal = {}            # cale -> True cand trebuie inca un fsync dupa cel de acum
_lacat_sincron = _fire.allocate_lock()


def sincronizeaza_in_fundal(cale):
	"""fsync pe `cale` pe un fir separat; True cand a pornit un fir nou, False cand unul lucreaza deja (se reia)."""
	with _lacat_sincron:
		if cale in _sincron_fundal:
			_sincron_fundal[cale] = True
			return False
		_sincron_fundal[cale] = False
	try:
		_fire.start_new_thread(_sincronizeaza, (cale,))
	except Exception:
		with _lacat_sincron:
			_sincron_fundal.pop(cale, None)
		return False
	return True


def _sincronizeaza(cale):
	while True:
		try:
			fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
		except (IOError, OSError):
			pass
		with _lacat_sincron:
			if _sincron_fundal.get(cale):
				_sincron_fundal[cale] = False
				continue
			_sincron_fundal.pop(cale, None)
			return


# ---------------------------------------------------------------- fisiere .ipk de pe stick, disc sau retea

def fisier_ipk_permis(cale, radacina='/'):
	"""calea reala a unui .ipk care se poate instala (existent, in RADACINI_FISIERE sau RADACINI_REALE), altfel None"""
	if not isinstance(cale, str) or not cale.startswith('/') or not cale.lower().endswith('.ipk'):
		return None
	if any(ord(c) < 32 or c == '\x7f' for c in cale) or not e_utf8(cale):
		return None
	reala = os.path.realpath(_cale(radacina, cale))
	baza = os.path.realpath(radacina) if radacina and radacina != '/' else ''
	if baza:
		if not reala.startswith(baza + os.sep):
			return None
		interior = '/' + os.path.relpath(reala, baza).replace(os.sep, '/')
	else:
		interior = reala
	if not interior.lower().endswith('.ipk') or not os.path.isfile(reala):
		return None
	if not any(interior == r or interior.startswith(r + '/') for r in RADACINI_FISIERE + RADACINI_REALE):
		return None
	return interior


def locuri_retea():
	"""locurile de retea (cai fara '/' la sfarsit): LOCURI_RETEA si fiecare montare de retea din /proc/mounts
	(HDS_PROBA_MOUNTS la probe, prin Components/HdsNavigator.py readMountTable). Doar citeste tabelul, nu atinge
	montarile. Radacina sistemului nu e niciodata printre ele."""
	locuri = list(LOCURI_RETEA)
	for punct, (sursa, tip) in sorted(readMountTable().items()):
		if punct != '/' and punct.startswith('/') and (tip in TIPURI_RETEA or sursa.startswith('//')) and punct not in locuri:
			locuri.append(punct)
	return locuri


def _sub(cale, locuri):
	return any(cale == l or cale.startswith(l + '/') for l in locuri)


def _numele_exista(radacina, cale):
	"""cale exista, aflat din lista dosarului parinte (fara stat pe ea: poate fi o montare de retea care nu raspunde)"""
	parinte, nume = cale.rsplit('/', 1)
	try:
		return nume in os.listdir(_cale(radacina, parinte or '/'))
	except OSError:
		return False


def _tinta_radacinii(radacina, cale, sare):
	"""unde duce radacina `cale` cand e o legatura (in imaginea HDSatelit /hdd -> media/hdd si /mnt -> media), aflat
	textual cu os.readlink; cale cand nu e legatura. Pe o tinta care e loc de retea nu se mai face lstat."""
	for _k in range(8):
		if _sub(cale, sare):
			break
		try:
			if not os.path.islink(_cale(radacina, cale)):
				break
			t = os.readlink(_cale(radacina, cale)).replace(os.sep, '/')
		except OSError:
			break
		# o tinta absoluta e in imagine (radacina), una relativa fata de dosarul legaturii
		cale = posixpath.normpath(t if t.startswith('/') else posixpath.join(posixpath.dirname(cale), t))
	return cale


def e_plugin_ipk(cale, nume=''):
	"""True for an enigma2 plugin package (enigma2-plugin-*), from the package name or else the file name"""
	baza = (nume or posixpath.basename(cale or '')).lower()
	return baza.startswith('enigma2-plugin-')


def cauta_fisiere_ipk(radacina='/', radacini=RADACINI_FISIERE, adancime=5, maxim=300, maxim_dosare=4000, info=None,
		maxim_nume=3000, retea=None, timp_maxim=2.0):
	"""[(cale, marime, data)] ale fisierelor .ipk din radacini, intai pluginurile (enigma2-plugin-*), apoi cele mai noi.
	adancime 5 (was 4): /media is level 0 and the stick level 1, so the files four folders down on a stick are found
	(three before). Nu urmeaza legaturile, sare
	peste dosarele ascunse si peste cele care nu se pot citi; se opreste la `maxim_nume` nume gasite sau `maxim_dosare`
	dosare si intoarce cele mai noi `maxim` (asa un dosar cu mii de .ipk vechi nu ascunde pachetul abia copiat).
	Locurile de retea (locuri_retea) nu se deschid: un dosar de retea care nu raspunde tinea cautarea zeci de secunde,
	iar o intrare in dosarul automontarii porneste montarea; nici stat nu se face pe ele (verificarea e pe nume,
	inainte de is_dir). O radacina care e legatura se verifica dupa tinta ei (/mnt -> media ar fi parcurs /media/net
	sub numele /mnt/net). Cele intalnite ajung in info['retea']. Cu `retea` (lista locurilor de retea deschise de
	utilizator, de obicei info['retea'] al cautarii de mai inainte) se cauta numai in ele, in afara locurilor de unde
	nu se poate instala (RADACINI_FISIERE).
	`info` (dict), daca e dat, primeste 'taiat': True cand s-au gasit mai multe decat se intorc, si 'retea'."""
	gasite = {}
	pornit = _ceas()
	sisteme = {}
	def expirat():
		return timp_maxim is not None and _ceas() - pornit >= timp_maxim
	def dosar_sistem(parinte, nume):
		if nume not in ('usr', 'etc', 'var', 'lib', 'lib64', 'bin', 'sbin', 'proc', 'sys', 'dev', 'lost+found'):
			return False
		if parinte not in sisteme:
			# Numai un arbore Linux recunoscut, nu orice dosar al utilizatorului numit lib sau usr.
			sisteme[parinte] = all(os.path.isdir(os.path.join(parinte, n)) for n in ('usr', 'etc', 'var'))
		return sisteme[parinte]
	dosare = 0
	taiat = False
	intalnite = []
	if retea is None:
		sare = locuri_retea()
	else:
		sare = []
		permise = [r for r in retea if _sub(r, radacini)]
		# un loc cuprins in altul (/media/net si /media/net/nas) se parcurge o singura data
		radacini = [r for r in permise if not any(a != r and _sub(r, [a]) for a in permise)]
	toate = [x.rstrip('/') or '/' for x in radacini]
	for r in toate:
		if expirat():
			taiat = True
			break
		sare_aici, tinta = sare, r
		if sare:
			tinta = _tinta_radacinii(radacina, r, sare)
			if _sub(tinta, sare):
				# un loc de retea sau o legatura spre unul (/hdd cand /media/hdd e o montare nfs); numele se cauta in
				# dosarul parinte doar cand nici acela nu e in retea
				if tinta not in intalnite and not _sub(posixpath.dirname(tinta), sare) and _numele_exista(radacina, tinta):
					intalnite.append(tinta)
				continue
			if tinta != r:
				if tinta in toate:
					continue          # /mnt -> media: /media se parcurge oricum, a doua trecere ar fi doar drum dublu
				# locurile de retea de sub tinta se sar si sub numele legaturii (/hdd/nas cand /media/hdd/nas e nfs)
				pre = tinta.rstrip('/')
				sare_aici = sare + [r + l[len(pre):] for l in sare if l.startswith(pre + '/')]
		start = _cale(radacina, r)
		if not os.path.isdir(start):
			continue
		coada = [(start, r, 0)]
		while coada and dosare < maxim_dosare and len(gasite) < maxim_nume and not expirat():
			dosar, interior, nivel = coada.pop(0)
			dosare += 1
			try:
				intrari = os.scandir(dosar)
			except OSError:
				continue
			for e in intrari:
				if expirat():
					taiat = True
					break
				try:
					if e.name.startswith('.'):
						continue
					cale = interior.rstrip('/') + '/' + e.name
					if sare_aici and _sub(cale, sare_aici):
						loc = tinta.rstrip('/') + cale[len(r):] if tinta != r else cale      # numele fara legatura
						if loc not in intalnite:
							intalnite.append(loc)
						continue
					if e.is_dir(follow_symlinks=False):
						# Pe un stick de pornire nu cautam pachete in sistemul instalat sau in copiile lui.
						if dosar_sistem(dosar, e.name):
							continue
						if nivel + 1 <= adancime:
							coada.append((e.path, cale, nivel + 1))
					elif e.name.lower().endswith('.ipk') and e.is_file(follow_symlinks=False):
						reala = os.path.realpath(e.path)
						if reala in gasite:
							continue
						st = e.stat(follow_symlinks=False)
						gasite[reala] = (cale, st.st_size, int(st.st_mtime))
						if len(gasite) >= maxim_nume:
							taiat = True
							break
				except OSError:
					continue
			intrari.close()
		if coada and (dosare >= maxim_dosare or expirat()):
			taiat = True
	rez = list(gasite.values())
	# plugins first, then the newest: a stick with a copy of a feed (hundreds of newer python3-* libraries) hid the
	# person's plugins at the end of the list or past the cut (FAA7MED, GigaBlue UHD TRIO 4K, forum 588 #3880)
	rez.sort(key=lambda x: (not e_plugin_ipk(x[0]), -x[2], x[0]))
	if len(rez) > maxim:
		taiat = True
		rez = rez[:maxim]
	if info is not None:
		info['taiat'] = taiat
		info['retea'] = sorted(l for l in intalnite if _sub(l, RADACINI_FISIERE))
	return rez


class CautareIpk(object):
	"""O cautare de fisiere .ipk intr-un fir separat. Parcurgerea dosarelor si citirea lui control din fiecare fisier
	tineau pe loc firul interfetei (secunde pe un stick lent, zeci de secunde pe o retea care nu raspunde). Firul nu
	atinge nimic din interfata: la sfarsit completeaza campurile si pune `gata`, ultimul; ecranul (Screens/HdsExtensii.py)
	le citeste din firul principal, cu un eTimer. Firul porneste cu _thread.start_new_thread, ca in
	Hds/DabT2/fundal.py: nu se asteapta pornirea lui, iar un fir agatat pe o retea nu tine
	iesirea din enigma2."""

	def __init__(self, retea=None, radacina='/'):
		self.retea = retea            # None: stick, disc, memorie; altfel locurile de retea deschise de utilizator
		self.radacina = radacina
		self.pornit = _ceas()
		self.gata = False
		self.fisiere = []             # [FisierIpk], cele care se pot citi primele, apoi cele mai noi
		self.taiat = False
		self.locuri_retea = []        # locurile de retea intalnite si sarite (numai la cautarea fara retea)
		self.eroare = None
		self.durata = 0.0

	def porneste(self):
		_fire.start_new_thread(self._lucreaza, ())
		return self

	def _lucreaza(self):
		try:
			info = {}
			fel = self.retea is not None
			vechi, noi, fisiere = _citite.get(fel) or {}, {}, []
			for c, m, d in cauta_fisiere_ipk(self.radacina, info=info, retea=self.retea,
					timp_maxim=2.0 if self.retea is None else None):
				if self.retea is None and _ceas() - self.pornit >= 4.0:
					info['taiat'] = True
					break
				cheie = (c, m, d, self.radacina)
				f = vechi.get(cheie)
				if f is None:
					f = FisierIpk(c, m, d, retea=fel, radacina=self.radacina)
				noi[cheie] = f
				fisiere.append(f)
			# o singura atribuire: cele gasite acum raman pentru cautarea urmatoare de acelasi fel
			_citite[fel] = noi
			fisiere.sort(key=lambda f: (not f.citit, not e_plugin_ipk(f.cale, f.nume), -f.data, f.cale))
			# La deschidere citim numai control, fara dezarhivarea datelor. Verificarea continutului ramane
			# la instalarea ceruta de utilizator (planFisier), tot pe fir separat.
			self.fisiere, self.taiat, self.locuri_retea = fisiere, bool(info.get('taiat')), info.get('retea') or []
		except Exception as e:
			self.eroare = '%s: %s' % (e.__class__.__name__, e)
		self.durata = _ceas() - self.pornit
		self.gata = True


# cat timp (secunde, de la pornirea cautarii) se verifica pe fir fisierele gasite pentru Python 2
TIMP_PYTHON2 = 10.0

# fisierele .ipk deja citite (control si verdictul Python 2), pe felul cautarii (False: stick, disc, /tmp; True: retea),
# dupa (cale, marime, data, radacina): o cautare noua nu le mai citeste si nu le mai dezarhiveaza (12.11.2026: pe SF8008
# fiecare cautare a 10 pachete tinea 10 s de procesor, iar decodarea Sky se oprea). Se tin numai cele gasite la ultima
# cautare de fiecare fel; cel mult o cautare de fiecare fel ruleaza odata (cautare_ipk), deci fiecare fir isi scrie
# numai intrarea lui, dintr-o singura atribuire.
_citite = {}

# cautarile in curs, cel mult una de fiecare fel (fara retea, in retea): un ecran redeschis se leaga de cea care ruleaza.
# Un fir agatat pe o retea care nu raspunde nu se poate opri; asa nu se mai porneste inca unul langa el.
_cautari = {}


def cautare_ipk(retea=None, radacina='/'):
	"""cautarea care ruleaza de felul cerut, altfel una noua, pornita acum"""
	fel = 'local' if retea is None else 'retea'
	c = _cautari.get(fel)
	if c is None or c.gata:
		c = _cautari[fel] = CautareIpk(retea, radacina).porneste()
	return c


def cautare_in_curs(retea=False):
	c = _cautari.get('retea' if retea else 'local')
	return c is not None and not c.gata


def ultima_cautare(retea=False):
	"""cautarea de felul cerut, in curs sau ultima terminata (pornita de ecran sau de pagina web), sau None"""
	return _cautari.get('retea' if retea else 'local')


_CONTROL_MAXIM = 1024 * 1024
# cat se dezarhiveaza cel mult dintr-un tar ca sa se ajunga la control: fara limita, un control.tar.gz de 1 MB plin
# cu acelasi octet (sau un .ipk vechi, tar.gz, cu date mari inaintea lui control) tinea interfata pe loc zeci de
# secunde, pentru fiecare fisier din fila Din fisier (getmembers() dezarhiva tot)
_TAR_MAXIM = 16 * 1024 * 1024
_ERORI_ARHIVA = (tarfile.TarError, OSError, EOFError, ValueError, zlib.error)
try:
	import lzma
	_ERORI_ARHIVA += (lzma.LZMAError,)
except ImportError:
	pass


def _membri(t):
	"""membrii unui tar, pe rand, pana la _TAR_MAXIM octeti dezarhivati"""
	for m in t:
		yield m
		if m.offset_data + max(0, m.size) > _TAR_MAXIM:
			return


def _control_din_tar(date):
	try:
		with tarfile.open(fileobj=io.BytesIO(date), mode='r:*') as t:
			for m in _membri(t):
				if m.isfile() and m.name.lstrip('./') == 'control' and m.size <= 65536:
					fh = t.extractfile(m)
					if fh is not None:
						text = fh.read().decode('utf-8', 'replace')
						strofe = strofe_din_text(text)
						return strofe[0] if strofe else {}
	except _ERORI_ARHIVA:
		pass
	return {}


def citeste_control_ipk(cale):
	"""campurile din control ale unui .ipk (ar ca la Debian sau tar.gz ca la opkg-build vechi), cheile cu litere
	mici; {} daca fisierul nu se poate citi. Nu se despacheteaza nimic pe disc si nu se ruleaza nimic din pachet."""
	try:
		with open(cale, 'rb') as fh:
			cap = fh.read(8)
			if cap == b'!<arch>\n':
				for _k in range(16):         # un .ipk are 3 membri; mii de antete intr-un fisier nu tin interfata pe loc
					antet = fh.read(60)
					if len(antet) < 60:
						break
					nume = antet[:16].strip().rstrip(b'/').decode('ascii', 'replace')
					try:
						marime = int(antet[48:58].strip() or b'0')
					except ValueError:
						break
					if nume.startswith('control.tar') and 0 < marime <= _CONTROL_MAXIM:
						return _control_din_tar(fh.read(marime))
					fh.seek(marime + (marime % 2), 1)
				return {}
			fh.seek(0)
			with tarfile.open(fileobj=fh, mode='r:*') as t:
				for m in _membri(t):
					if m.isfile() and m.name.lstrip('./').startswith('control.tar') and 0 < m.size <= _CONTROL_MAXIM:
						date = t.extractfile(m)
						if date is not None:
							return _control_din_tar(date.read())
	except _ERORI_ARHIVA:
		pass
	return {}


class FisierIpk(object):
	"""un pachet dintr-un fisier: calea, marimea si ce spune fisierul control (doar pentru afisare)"""

	def __init__(self, cale, marime=0, data=0, retea=False, radacina='/'):
		self.cale = cale                # calea adevarata (poate avea surogate, vezi utf8), pentru opkg
		self.marime = marime
		self.data = data
		self.retea = retea              # gasit intr-un loc de retea (cautarea ceruta de utilizator)
		# numele si calea pentru ecran; un nume care nu e UTF-8 nu se poate da nici interfetei, nici lui opkg
		self.utf8 = e_utf8(cale)
		self.nume_fisier = _curat(os.path.basename(cale), 255)
		self.cale_text = _curat(cale, 400)
		control = citeste_control_ipk(_cale(radacina, cale))
		nume = control.get('package', '')
		self.nume = nume if nume_valid(nume) else ''
		self.versiune = _curat(control.get('version', ''), 40)
		self.licenta = licenta_pachet(control)
		self.arhitectura = _curat(control.get('architecture', ''), 40)
		rezumat, extins = _text_descriere(control) if control else ('', '')
		self.rezumat = _curat(rezumat, 120)
		self.descriere = _curat(extins, 600)
		self.depinde = _dependente(control.get('depends', ''))
		# 0.7.6 (EX2): Depends intreg, cu versiunile cerute (depinde de mai sus pastreaza numai numele, pentru ecran): dupa
		# el Extensii afla daca fisierul cere o versiune mai noua a imaginii (HdsExtensiiLucru.imagineTrasaFisier)
		self.depinde_text = _curat(control.get('depends', ''), 4000)
		self.citit = bool(self.nume)
		# pachet numai pentru Python 2 (0.6.8): Components/HdsPython2.Verdict, aflat pe firul cautarii (verificaPython2)
		# sau, daca n-a apucat, la confirmarea instalarii; None = neverificat inca
		self._citire = _cale(radacina, cale)
		self.verdict = None
		if control:
			v = H.din_control(control)
			if v.python2:
				self.verdict = v

	def verificaPython2(self, timp_maxim=H.TIMP_MAXIM, refa=False):
		"""verdictul dupa control si continut (o singura data; `refa`: inca o data cand prima citire s-a oprit la o
		limita fara un raspuns); numai citit, nimic rulat"""
		v = self.verdict
		if v is None or (refa and v.taiat and v.python2 is None):
			self.verdict = H.din_ipk(self._citire, timp_maxim=timp_maxim)
		return self.verdict

	@property
	def python2(self):
		"""(cod, detaliu) al motivului cand fisierul e numai pentru Python 2, altfel None (si cand nu s-a verificat)"""
		v = self.verdict
		return v.motiv if v is not None and v.python2 else None

	@property
	def dependinte_py2(self):
		"""0.7.4: pachetele Python 2 cerute in Depends (dupa verificare; la instalare se pun in loc perechile python3)"""
		v = self.verdict
		return list(v.dependinte) if v is not None and not v.python2 else []

	@property
	def titlu(self):
		if esteLimba(self.nume):
			return numeLimba(self.nume)
		if self.rezumat and len(self.rezumat) <= 40:
			return self.rezumat
		if self.nume:
			scurt = nume_scurt(self.nume).replace('-', ' ')
			return scurt[:1].upper() + scurt[1:]
		return self.nume_fisier

	@property
	def categorie(self):
		return categorie_din_nume(self.nume) if self.nume else 'altele'


# ---------------------------------------------------------------- iesirea opkg, pe romaneste

_RE_DESCARC = re.compile(r'^Downloading (\S+?)\.?$')
_RE_INSTALEZ = re.compile(r'^Installing (\S+) \(([^)]*)\)')
_RE_ACTUALIZEZ = re.compile(r'^Upgrading (\S+) (?:on \S+ )?from (\S+) to (\S+?)\.{0,3}$')
_RE_STERG = re.compile(r'^Removing (?:package )?(\S+)')
_RE_CONFIGUREZ = re.compile(r'^Configuring (\S+?)\.?$')
_RE_LA_ZI = re.compile(r'^Package (\S+) \(([^)]*)\) installed in \S+ is up to date')
_RE_DEPENDENT = re.compile(r'^\*\s*print_dependents_warning:\s+(\S+)$')
_RE_LISTA = re.compile(r'^(?:Updated source |Updated list of available packages in \S+/)\'?([A-Za-z0-9_.\-]+?)\'?\.?$')


def _baza_adresei(adresa):
	a = adresa.rstrip('/')
	return a.rsplit('/', 1)[-1] or a


def cu_versiune(titlu, versiune):
	"""titlul cu versiunea dupa el ("DAB+ din satelit 0.1.6"); cand titlul are deja versiunea ("Radio online 0.2.5"),
	numai titlul. Aceeasi regula ca HdsExtensiiLucru.numeCuVersiune (INS2, 0.8.0)."""
	v = (versiune or '').split(':')[-1]
	baza = v.rsplit('-', 1)[0] if re.search(r'-r[0-9]', v) else v
	cifre = re.findall(r'[0-9]+', baza)
	titlu = titlu or ''
	if not cifre or '.'.join(cifre[:2]) in titlu:
		return titlu
	return ('%s %s' % (titlu, baza)).strip()


def linie_jurnal(linie, titluri=None, fisier=False):
	"""(fel, text) pentru jurnalul scurt al progresului: fel 'pas', 'eroare' sau '' (rand fara rost aici).
	Textul din iesirea opkg e doar afisat (curatat de caractere de control). `titluri`: nume pachet -> titlul aratat
	in lista, ca jurnalul sa vorbeasca despre „DAB+ din satelit”, nu despre enigma2-plugin-extensions-hdsdab."""
	titluri = titluri or {}

	def t(nume):
		return titluri.get(nume) or nume_scurt(nume)
	# OPK1: lines of the image itself (Components/HdsSurseOpkg.PREFIX_NOTA), already translated
	if isinstance(linie, str) and linie.startswith(PREFIX_NOTA):
		return 'pas', _curat(linie[len(PREFIX_NOTA):], 200)
	l = _curat(linie, 200)
	if not l or l == 'Collected errors:':
		return '', ''
	# la o actualizare opkg scoate fisierele vechi pe care pachetul nou nu le mai are ("Removing obsolete file X."):
	# nu e stergerea unui pachet (randul ar fi fost "Se șterge obsolete")
	if l.startswith('Removing obsolete file'):
		return '', ''
	m = _RE_DESCARC.match(l)
	if m:
		fisier = _baza_adresei(m.group(1))
		nume = fisier.split('_', 1)[0]
		if fisier.endswith('.ipk') and nume in titluri:
			return 'pas', _t('Se descarcă %s') % titluri[nume]
		if fisier.startswith('Packages'):
			return 'pas', _t('Se descarcă lista de la %s') % (gazda(m.group(1)) or fisier)
		return 'pas', _t('Se descarcă %s') % fisier
	m = _RE_ACTUALIZEZ.match(l)
	if m:
		return 'pas', _t('Se actualizează %s de la %s la %s') % (t(m.group(1)), m.group(2), m.group(3))
	m = _RE_INSTALEZ.match(l)
	if m:
		# INS2 (0.8.0): titlul din feed are uneori versiunea ("Radio online 0.2.5"); ea nu se mai scrie de doua ori
		return 'pas', _t('Se instalează %s') % cu_versiune(t(m.group(1)), m.group(2))
	m = _RE_STERG.match(l)
	if m:
		return 'pas', _t('Se șterge %s') % t(m.group(1).rstrip('.'))
	m = _RE_CONFIGUREZ.match(l)
	if m:
		return 'pas', _t('Se configurează %s') % t(m.group(1))
	m = _RE_LA_ZI.match(l)
	if m:
		return 'pas', _t('%s %s este deja la zi') % (t(m.group(1)), m.group(2))
	m = _RE_LISTA.match(l)
	if m:
		return 'pas', _t('Lista feedului %s este la zi') % m.group(1)
	if l.startswith('Signature check'):
		return 'pas', _t('Semnătura listei a fost verificată')
	# randurile care doar repeta eroarea spusa deja (motivul e pe randul de dinainte); textele lui opkg, in engleza
	# oricare ar fi limba meniurilor: se compara, nu se traduc (fara _t)
	for zgomot in ('Cannot install package', 'Failed to unpack data', 'These might cease to work', 'Force removal of',
			'force-removal-of-dependent', 'with --force', "Couldn't retrieve", 'No packages removed', 'Collected errors'):
		if zgomot in l:
			return '', ''
	m = _RE_DEPENDENT.match(l)
	if m:
		return 'eroare', _t('Are nevoie de el: %s') % t(m.group(1))
	motiv = motiv_eroare([l], implicit='', ceas=False, fisier=fisier)
	if motiv or l.startswith('*') or 'error' in l.lower() or 'fail' in l.lower():
		return 'eroare', motiv or l.lstrip('* ')
	return '', ''


def _ceas_scurt(linii):
	"""„Ceasul e în urmă” intr-un rand (Components/HdsCeasHttps.py) cand opkg nu a putut verifica certificatul sursei din
	cauza ceasului receptorului (opkg cu wget -q spune numai „wget returned 5”); altfel None."""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.scurt(list(linii))
	except Exception:
		return None


# Descarcarile lui opkg (wget): „wget returned 8” = serverul a raspuns cu o eroare (de pilda 404 pentru o lista care nu exista
# pe server, cum era feedul pluginurilor externe pe un procesor fara dosar); 4 = retea, 5 = certificat. Cand serverul a raspuns,
# internetul merge, deci mesajul de internet ar fi neadevarat. Un rand de retea in aceeasi iesire lasa mesajul de internet.
_RE_SERVER_EROARE = re.compile(r'failed to download (\S+?),? wget returned 8\b')
_RE_RETEA = re.compile(r'wget returned [45]\b|network is unreachable|bad address|could not resolve|timed out|connection refused')
# randurile lui opkg update pentru o lista descarcata bine (aceleasi ca _RE_LISTA, mai jos, pe textul cu litere mici)
_RE_LISTA_DESCARCATA = re.compile(r"updated source |updated list of available packages in ")


def _server_a_raspuns(t):
	"""'lista' cand serverul a raspuns cu o eroare la o lista de pachete (Packages, Packages.gz), 'pachet' la un .ipk, None
	altfel (si cand iesirea are si un rand de retea). `t`: iesirea lui opkg, cu litere mici."""
	adrese = _RE_SERVER_EROARE.findall(t)
	if not adrese or _RE_RETEA.search(t):
		return None
	if any(a.rstrip('.').endswith('.ipk') for a in adrese):
		return 'pachet'
	return 'lista'


_RE_POSTINST = re.compile(r'(?:package ["\x27]([a-z0-9+.-]+)["\x27] postinst script|'
	 r'opkg_configure: ([a-z0-9+.-]+)\.postinst) returned(?: status)? [1-9][0-9]*\b')
_RE_CONFIGURARE = re.compile(r'(?:^|\s)configuring ([a-z0-9+.-]+?)\.?\s*$')


def _motiv_configurare(linii):
	"""Fiecare postinst cazut cu mesajele lui, inclusiv cand opkg aduna erorile la sfarsit."""
	nume, sectiuni, activ = [], {}, None
	for linie in linii:
		mic = linie.lower()
		m = _RE_CONFIGURARE.search(mic)
		if m:
			activ = m.group(1)
			sectiuni.setdefault(activ, [])
			continue
		m = _RE_POSTINST.search(mic)
		if m:
			n = m.group(1) or m.group(2)
			if n not in nume:
				nume.append(n)
		elif activ is not None:
			sectiuni[activ].append(mic)
	if not nume:
		return ''
	texte = []
	for n in nume:
		# Fara delimitari si cu un singur pachet, iesirea veche a lui opkg e neambigua.
		context = '\n'.join(sectiuni.get(n, ())) if sectiuni else ('\n'.join(linii).lower() if len(nume) == 1 else '')
		if 'install script not found' in context:
			text = _t('Configurarea pachetului %s a eșuat: lipsește un script de instalare.')
		elif 'unsupported version of python' in context:
			text = _t('Configurarea pachetului %s a eșuat: instalatorul a raportat o problemă cu versiunea Python a imaginii.')
		elif 'update-alternatives:' in context and 'exists and is not a link' in context:
			text = _t('Configurarea pachetului %s a eșuat: un fișier existent blochează legătura executabilului. Fișierul a fost păstrat.')
		elif "can't stat" in context and 'no such file or directory' in context:
			text = _t('Configurarea pachetului %s a eșuat: lipsește un fișier cerut de instalator.')
		elif re.search(r'(?:wget|curl).*server returned error|http/[0-9.]+ [45][0-9]{2}\b', context):
			text = _t('Configurarea pachetului %s a eșuat: serverul folosit de instalator a răspuns cu o eroare.')
		else:
			text = _t('Configurarea pachetului %s a eșuat. Detaliile sunt în jurnalul extensiilor.')
		texte.append(text % n)
	return '\n'.join(texte)


def detaliu_descarcare(linii, conf=None):
	"""Pachetul lipsa si fisierul sursei, fara URL, cont, parola sau presupuneri despre HTTP."""
	rez = []
	text = '\n'.join(linii)
	for m in re.finditer(_RE_SERVER_EROARE.pattern, text, re.I):
		adresa = m.group(1).rstrip(',.')
		try:
			fisier = posixpath.basename(urlsplit(adresa).path)
		except ValueError:
			continue
		parti = fisier.rsplit('_', 2)
		if len(parti) != 3 or not fisier.endswith('.ipk') or not nume_valid(parti[0]):
			continue
		pachet = parti[0]
		potrivite = [(len(baza), nume) for nume, baza in (getattr(conf, 'surse', ()) or ())
			if adresa.startswith(baza.rstrip('/') + '/')]
		fisier_sursa = ''
		if potrivite:
			nume = max(potrivite)[1]
			fisier_sursa = os.path.basename((getattr(conf, 'fisier_sursa', {}) or {}).get(nume, ''))
		if fisier_sursa and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}\.conf', fisier_sursa):
			rand = _t('Nu am putut descărca pachetul %s din sursa %s.') % (pachet, fisier_sursa)
		else:
			rand = _t('Nu am putut descărca pachetul %s.') % pachet
		if rand not in rez:
			rez.append(rand)
	return '\n'.join(rez[:4])


# PKG1412A (14.12.2026, FEX1412E, jamp: Custom IPTV Archive Maker Pro 9.0 de pe USB): iesirile lui opkg 0.10.0 cu libsolv din
# imagine (probate sub qemu-arm cu runda-0013/PKG1412A/proba_opkg.sh). Un .ipk local nu iese niciodata „din feed”:
# - aceeasi versiune deja instalata: „Refusing to load file '<cale>' as it matches the installed version of <nume> (<ver>).”
#   plus „No candidates to install <cale>” (planFisier pune acum --force-reinstall, deci aici ajunge numai din alte locuri);
# - dependinta lipsa: „nothing provides <dep>[ >= <ver>] needed by <nume>-<ver>.<arh>” (opkg spune numai prima, pe problema);
# - alta arhitectura: „package <nume>-<ver>.<arh> does not have a compatible architecture”; fara Architecture: „is not
#   installable”;
# - fisierul disparut (stick scos): „No candidates to install <cale>”; un nume fara lista: „No candidates to install <nume>”.
_RE_ACEEASI_VERSIUNE = re.compile(r"refusing to load file '[^']*' as it matches the installed version of (\S+) \(([^)]*)\)", re.I)
_RE_NIMIC_NU_OFERA = re.compile(r'nothing provides (.+?) needed by \S+', re.I)
_RE_ALT_PROCESOR = re.compile(r'package (\S+) does not have a compatible architecture', re.I)
# „No candidates to install %s %s!”: calea poate avea spatii (stick „Custom IPTV Pro 9.0.ipk”), deci pana la „ (null)!”
_RE_FARA_CANDIDATI = re.compile(r'no candidates to install (.+?)(?: \(null\))?!', re.I)


def _motiv_solver(text, fisier, complet=True):
	"""motivul din erorile rezolvitorului opkg (libsolv) sau '' (vezi mai sus). `fisier`: lucrarea instala un .ipk local,
	deci un nume fara candidati e o dependinta a lui, nu extensia disparuta din feed. complet: toata iesirea, nu un rand."""
	m = _RE_ACEEASI_VERSIUNE.search(text)
	if m:
		return _t('Versiunea %s a extensiei %s este deja instalată.') % (m.group(2), m.group(1))
	lipsa = []
	for m in _RE_NIMIC_NU_OFERA.finditer(text):
		d = m.group(1).strip()
		if d not in lipsa:
			lipsa.append(d)
	if lipsa:
		return _t('Extensia are nevoie de %s, care nu se află în feedurile receptorului.') % ', '.join(lipsa[:4])
	m = _RE_ALT_PROCESOR.search(text)
	if m:
		return _t('Extensia este făcută pentru alt procesor (%s), nu pentru acest receptor.') % m.group(1).rsplit('.', 1)[-1]
	if re.search(r'package \S+ is not installable', text, re.I):
		return _t('Extensia nu este făcută pentru acest receptor.')
	m = _RE_FARA_CANDIDATI.search(text)
	if m:
		x = m.group(1)
		if x.startswith('/') or x.lower().endswith('.ipk'):
			# fara atingerea discului (un stick scos sau o retea cazuta pot bloca): „Refusing to load file” (aceeasi versiune) e
			# prins mai sus; altfel, in toata iesirea, fisierul nu mai era la locul lui. Un singur rand (jurnalul) nu stie.
			if complet:
				return _t('Fișierul %s nu se mai găsește. Verifică dacă stickul sau discul este încă conectat.') % posixpath.basename(x)
			return _t('Fișierul %s nu a putut fi încărcat.') % posixpath.basename(x)
		if fisier:
			return _t('Extensia are nevoie de %s, care nu se află în feedurile receptorului.') % x
	return ''


def _motiv_principal(linii, implicit, ceas, fisier=False):
	"""cel mai probabil motiv al unei erori opkg, spus simplu. ceas: si „ceasul e în urmă” (randul de stare al
	ecranului); randurile jurnalului (linie_jurnal) nu il cer. fisier: lucrarea instala un .ipk local (PKG1412A)."""
	t = '\n'.join(linii).lower()
	if 'no space left' in t or 'only have' in t and 'available' in t:
		return _t('Nu mai este loc în memoria receptorului.')
	if re.search(r'\bwget returned 3\b', t):
		return _t('Descărcarea a eșuat la citirea sau scrierea fișierului pe receptor.')
	if 'could not obtain administrative lock' in t or 'could not lock' in t:
		return _t('Altă instalare rulează acum. Încearcă din nou peste un minut.')
	if ceas:
		m = _ceas_scurt(linii)
		if m:
			return m
	if 'is depended upon by' in t or 'dependent' in t and 'remove' in t:
		return _t('Alte extensii au nevoie de aceasta. Șterge-le întâi pe ele.')
	solver = _motiv_solver('\n'.join(linii), fisier, complet=ceas)
	if solver:
		return solver
	if 'unknown package' in t or 'cannot find package' in t or 'no candidates to install' in t:
		return _t('Extensia nu se mai află în feed. Descarcă din nou lista (tasta albastră).')
	if 'incompatible with the architectures' in t or 'not compatible with' in t:
		return _t('Extensia nu este făcută pentru acest receptor.')
	if 'signature' in t and ('fail' in t or 'invalid' in t or 'bad' in t):
		return _t('Semnătura feedului nu se potrivește. Extensia nu a fost instalată.')
	if 'mismatch' in t or 'truncated input file' in t:
		# 'Truncated input file': arhiva descarcata pe jumatate (randul 816, jurnalele testerilor din 31.10)
		return _t('Fișierul descărcat este deteriorat. Încearcă din nou.')
	server = _server_a_raspuns(t)
	if server == 'lista':
		adrese = _RE_SERVER_EROARE.findall(t)
		if any(re.search(r'/file-download/[0-9]+/+/packages(?:\.gz)?$', a) for a in adrese):
			return _t('Adresa feedului indică o descărcare de fișier. Este necesară adresa listei de pachete oferită de autor.')
		if _RE_LISTA_DESCARCATA.search(t):
			return _t('Serverul a răspuns cu o eroare la o listă de pachete. Alte liste s-au descărcat.')
		return _t('Serverul a răspuns cu o eroare la lista de pachete. Accesul poate fi refuzat sau lista poate lipsi.')
	if server == 'pachet':
		return _t('Serverul a răspuns cu o eroare la descărcarea extensiei. Accesul poate fi refuzat sau fișierul poate lipsi.')
	# Erorile descarcarii opkg raman prioritare. Un wget din postinst nu spune insa
	# ca internetul receptorului e oprit: serverul instalatorului poate refuza cererea.
	configurare = _motiv_configurare(linii)
	if configurare and not _RE_RETEA.search(t) and 'failed to download' not in t:
		return configurare
	if 'failed to download' in t or 'wget' in t or 'curl' in t or 'download failed' in t or 'network is unreachable' in t \
			or 'bad address' in t or 'could not resolve' in t or 'timed out' in t or 'connection refused' in t:
		return _t('Nu s-a putut descărca. Verifică legătura la internet.')
	if 'clash' in t or 'file conflicts' in t:
		return _t('Extensia ar scrie peste fișierele alteia. Nu a fost instalată.')
	if 'malformed' in t or 'error unpacking' in t or 'not a valid' in t or 'failed to extract' in t:
		return _t('Fișierul extensiei nu se poate citi.')
	if 'not installed' in t and 'remove' in t:
		return _t('Extensia nu este instalată.')
	if re.search(r'postinst(?: script)? returned(?: status)? [1-9][0-9]*\b', t):
		if configurare:
			return configurare
		return _t('Configurarea unui pachet a eșuat. Detaliile sunt în jurnalul extensiilor.')
	return _t(implicit)


def _liste_indisponibile(linii, surse):
	"""Identifica numai listele raportate ca esuate, fara citiri sau adrese de acces."""
	rez = []
	for m in re.finditer(r'failed to download (\S+?),? wget returned [0-9]+\b', '\n'.join(linii), re.I):
		adresa = m.group(1).rstrip(',.')
		try:
			parti = urlsplit(adresa)
		except ValueError:
			continue
		if posixpath.basename(parti.path).lower() not in ('packages', 'packages.gz'):
			continue
		potrivite = [(len(baza), nume) for nume, baza in surse
			if adresa.startswith(baza.rstrip('/') + '/') and re.fullmatch(r'[A-Za-z0-9_.+\-]{1,120}', nume)]
		if potrivite:
			nume = max(potrivite)[1]
		else:
			# Fara configurare publicata: numai gazda si numele listei, fara cont,
			# parola, parametri ori fragmente din adresa sursei.
			nume = '%s/%s' % (gazda(adresa), posixpath.basename(parti.path))
		if nume not in rez:
			rez.append(nume)
	return rez


def motiv_eroare(linii, implicit=N_('Operațiunea nu a reușit.'), ceas=True, fisier=False):
	"""Motivul prioritar si defectele independente, comune ecranului si paginii.
	Rezumatul inventarului validat ramane pana la urmatoarea comanda opkg.
	Nu se reciteste pe UI, nici la afisarea asincrona a rezultatului.
	Jurnalul pe linii (ceas=False) nu repeta starea pachetelor la fiecare rand.
	fisier: lucrarea instala un .ipk local (PKG1412A): un pachet negasit e o dependinta a fisierului, nu extensia din feed.
	"""
	linii = list(linii)
	motiv = _motiv_principal(linii, implicit, ceas, fisier)
	if not ceas:
		return motiv
	surse, incomplete = (), ()
	if _diagnostic_pregatit is not None and _diagnostic_pregatit[0] == _generatie_strofe:
		surse, incomplete = _diagnostic_pregatit[1]
	texte = [motiv] if motiv else []
	liste = _liste_indisponibile(linii, surse)
	if liste:
		texte.append(_t('Liste indisponibile: %s.') % ', '.join(liste))
	configurare = _motiv_configurare(linii)
	if configurare and configurare != motiv:
		texte.append(configurare)
	# Un postinst identificat spune deja starea acelui pachet. Celelalte instalari
	# incomplete raman distincte, chiar daca opkg update nu le mentioneaza.
	configurate = set((m.group(1) or m.group(2)) for linie in linii for m in _RE_POSTINST.finditer(linie.lower()))
	for nume in incomplete:
		if nume not in configurate:
			if any('failed to download' in linie.lower() for linie in linii):
				texte.append(_t('Instalarea pachetului %s este incompletă. După rezolvarea erorilor de descărcare, reîncearcă instalarea din Extensii.') % nume)
			else:
				texte.append(_t('Instalarea pachetului %s este incompletă. Reîncearcă instalarea din Extensii.') % nume)
	return '\n'.join(texte)
