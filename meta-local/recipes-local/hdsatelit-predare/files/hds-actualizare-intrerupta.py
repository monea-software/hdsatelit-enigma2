#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-actualizare-intrerupta.py: termina la pornire o actualizare prin pachete oprita la jumatate (0.7.4).
#
# De ce (LinuxSat 164125 #969426, SF8008 cu radacina pe stick, 10.11.2026): opkg ruleaza ca proces copil al enigma2
# (Components/Ipkg.py, eConsoleAppContainer), iar la orice iesire a enigma2 (repornirea interfetei, o cadere) destructorul
# lui trimite SIGKILL grupului copilului (lib/base/console.cpp). opkg a murit la jumatatea dezarhivarii pachetului
# enigma2-hdsatelit: status-ul opkg (scris de opkg numai la iesire) a ramas pe versiunea veche, /etc/image-version si
# Components/* erau noi, Screens/* vechi, deci enigma2 cadea la fiecare pornire, si in modul sigur.
#
# Cine il porneste: tools/enigma2.sh, inainte de enigma2, numai cand vede un semn (scriptul si acest program sunt printre
# primele fisiere din arhiva pachetului, ./usr/bin, deci sunt cei noi si dupa o dezarhivare oprita devreme):
#   - semnul SEMN, scris de Components/HdsActualizari.py inainte de opkg si scos cand opkg iese singur;
#   - pachete .ipk ramase in DOSAR_PACHETE (/tmp, deci numai fara repornirea receptorului; acolo raman numai fisierele
#     deja verificate, cele neterminate sunt .partial);
#   - versiunea din /etc/image-version (fisierul pachetului principal, primul din arhiva) alta decat versiunea pachetului
#     principal din status-ul opkg, sau pachetul principal nu e "installed".
#
# Ce face (o singura data pe pornirea receptorului, semnul PE_PORNIRE din /tmp; iese mereu cu 0, pornirea nu depinde de el;
# dupa o descarcare cazuta, de obicei reteaua inca nepornita, se reia la urmatoarea rulare a lui enigma2.sh, cel mult
# MAX_DESCARCARI_PE_PORNIRE incercari pe pornire, ca omul sa nu trebuiasca sa reporneasca receptorul):
#   1. asteapta un opkg pornit din alta parte (lacatul lui), cel mult ASTEPTARE_LACAT_S;
#   2. `opkg configure` (un pachet dezarhivat, dar neconfigurat); daca acum totul e la zi, gata;
#   3. altfel pachetele tinta se instaleaza din nou, numai din ce e semnat de HD Satelit, printr-un singur lant: listele
#      feedului din /var/lib/opkg/lists trebuie sa aiba chiar sha256 si marimea tinute minte din stare.json semnat la
#      ultima cautare (/etc/enigma2/hds-indexuri-semnate.json, Components/HdsActualizari.tine_minte_indexurile); un .ipk
#      ramas in /tmp se foloseste numai daca suma lui e SHA256sum din aceste liste; altfel opkg il descarca dupa nume,
#      cu o configurare proprie care are numai sursele verificate (opkg verifica SHA256sum la descarcare); inainte de o
#      descarcare se asteapta o ruta implicita (IPv4 sau IPv6), cel mult RETEA_ASTEPTARE_S;
#      Un pachet tinta ramas in status cu chiar versiunea ceruta, dar half-installed sau unpacked (o ciocnire de fisiere
#      cu un pachet strain), se instaleaza cu --force-reinstall --force-overwrite (0.7.5, JAK); pachetele hdsatelit-*
#      ramase asa sunt si ele tinte, cu versiunea din status, cand listele semnate o au;
#   4. fiecare pachet tinta se verifica apoi in status: versiunea ceruta si "installed". Un pachet ramas pe versiunea veche
#      cu cod 0 (opkg cu libsolv il poate tine pe loc fara eroare) e tot esec;
#   5. rezultatul (REZULTAT, in /tmp) il arata enigma2 pe televizor si in pagina web (HdsActualizari.porneste); randurile
#      lui opkg merg in jurnalul actualizarilor (acelasi cu cel din meniu).
# opkg nu se opreste niciodata la un termen (asta a facut defectul). Incercarile cu opkg ajuns la pachete (sau iesit cu 0
# fara sa le schimbe) se numara in SEMN; dupa MAX_INCERCARI semnul ramane cu renuntat=1 (nu se mai incearca, nu se mai
# arata nimic) pana la o actualizare reusita din meniu. O descarcare cazuta (fara retea, ceasul in urma dupa o repornire
# dura) nu se numara.
#
# Al doilea mod, `pachete-pornire` (0.7.5, CTU, TODO 15.11 07:08; Ustym 4K PRO, raportul 340957): un pachet strain instalat cu
# opkg a inlocuit python3-attrs si twisted ale imaginii, iar enigma2 cadea la fiecare pornire in importul lui twisted din
# mytest.py (attr.exceptions.UnannotatedAttributeError), si in modul sigur. tools/enigma2.sh numara caderile cu stiva in
# importurile de baza (mytest.py, e2reactor, twisted, attr, zope, fara niciun plugin) si, de la a doua in 10 minute, porneste
# acest mod, o data pe pornirea receptorului (PE_PORNIRE_BAZA): pachetele pornirii (PACHETE_PORNIRE, aceeasi lista ca in
# Components/HdsPachetePornire.py) se instaleaza din nou numai din listele semnate ale feedului HD Satelit (acelasi lant ca
# mai sus), cu --force-reinstall --force-overwrite si, cand pachetul strain avea versiunea mai mare, --force-downgrade.
# Pachetele straine care au fisierele lor sau le inlocuiesc NU se sterg (sunt ale omului): numele lor merg in jurnal si in
# rezultat (stare pornire-reparata sau pornire-nereparata), pe care enigma2 il arata o data, pe televizor si in pagina web.
# Daca chiar python3-core e stricat, programul nu poate porni: ramane modul sigur.
#
# Pe televizor (MI6 0.7.5, raportul pornirii 606060: SF8008 cu radacina pe un stick USB 2.0, opkg minute intregi in starea
# D, omul a taiat curentul): cand lucrul tine mai mult de ECRAN_DUPA_S secunde, tools/hds-rezerva-ecran.py deseneaza "Se
# termina actualizarea software..., nu opri receptorul". Randurile lui opkg merg in jurnal fara fsync pe fiecare rand.
# tools/hds-raport.sh nu trimite "nu porneste" cat ruleaza programul (fisierul RULEAZA).
#
# Numai biblioteca standard Python (fara module enigma2 si fara alte module HD Satelit: acelea pot fi chiar fisierele
# amestecate). Variabilele HDS_AI_* sunt numai pentru probele de pe PC (teste/test_actualizare_intrerupta_074.py).

import gzip
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time

RADACINA = os.environ.get('HDS_AI_RADACINA', '')
# probele dau aici programul lor, cu argumentele despartite prin |
OPKG = [x for x in os.environ.get('HDS_AI_OPKG', 'opkg').split('|') if x]
AFISAJ = os.environ.get('HDS_AI_AFISAJ', '/dev/dbox/oled0')
# MI6 0.7.5 (raportul pornirii 606060): imaginea de pe televizor cat se termina actualizarea (tools/hds-rezerva-ecran.py)
ECRAN = os.environ.get('HDS_AI_ECRAN', '/usr/bin/hds-rezerva-ecran.py')
ECRAN_FB = os.environ.get('HDS_AI_FB', '/dev/fb0')
ECRAN_DOSAR = '/tmp/hds-actualizare-ecran'
ECRAN_PYTHON = '/usr/lib/enigma2/python'
ECRAN_DUPA_S = float(os.environ.get('HDS_AI_ECRAN_S', '5'))
ECRAN_TERMEN_S = 60
# randurile lui opkg in jurnal: fsync cel mult o data la atatea secunde (nu dupa fiecare rand)
JURNAL_FSYNC_S = 10

SEMN = '/etc/enigma2/hds-actualizare.in-curs'
DOSAR_PACHETE = '/tmp/hds-actualizare'
IMAGE_VERSION = '/etc/image-version'
OPKG_CONF = '/etc/opkg/opkg.conf'
ARCH_CONF = '/etc/opkg/arch.conf'
CONF_CANAL = {'public': '/etc/opkg/hdsatelit-feed.conf', 'proba': '/etc/opkg/hdsatelit-proba-feed.conf'}
# After a power cut UBIFS gives back empty the files written in the last ~35 s; opkg flushes only at its end. With these on the flash (what
# the next start reads) it goes on by itself; the rest is flushed every PE_FLASH_S seconds in an update handed over by the menu.
LISTA_ALATURATA = tuple(d + '/HdsListaAlaturata' + s for d in ('/usr/lib/enigma2/python/Components', '/usr/share/hdsatelit/predare') for s in ('.py', '.pyc'))
DE_PORNIRE = LISTA_ALATURATA + ('/usr/bin/enigma2.sh', '/usr/bin/hds-actualizare-intrerupta.py', '/usr/lib/enigma2/python/Components/HdsPluginPolicy.py',
	'/usr/lib/enigma2/python/Components/HdsPluginPolicy.pyc', IMAGE_VERSION, OPKG_CONF, ARCH_CONF) + tuple(CONF_CANAL.values()) + (
	'/etc/tuxbox/satellites.xml',)		# put back by the script of its package, and only when it is missing: left empty it would stay so
PE_FLASH_S = 10
INDEXURI = '/etc/enigma2/hds-indexuri-semnate.json'
DOSAR_JURNALE = '/home/root/logs'
JURNAL = DOSAR_JURNALE + '/hds-actualizari.log'
MARIME_JURNAL = 128 * 1024
REZULTAT = '/tmp/hds-actualizare-intrerupta.rezultat'
RULEAZA = '/tmp/hds-actualizare-intrerupta.ruleaza'
PE_PORNIRE = '/tmp/hds-actualizare-intrerupta.incercata'
# lacatul lui opkg 0.10 din imagine: /run/opkg.lock (vazut pe receptorul de proba in timpul unei instalari); /var/run e alt dosar
# (/var/volatile/run). Calea veche ramane a doua.
LACAT = '/run/opkg.lock'
LACATE = (LACAT, '/var/run/opkg.lock')
LUCRU = '/tmp/hds-reparare-opkg'
LISTE_IMPLICIT = '/var/lib/opkg/lists'
STATUS_IMPLICIT = '/var/lib/opkg/status'
PACHET_PRINCIPAL = 'enigma2-hdsatelit'
# 0.7.5 (JAK, TODO 13.11 11:20): si celelalte pachete ale imaginii (hdsatelit-*) ramase la jumatate in status se termina
# aici, cu pachetul principal; starile de status care inseamna "dezarhivat, dar neterminat"
PREFIX_IMAGINE = 'hdsatelit-'
STARI_NETERMINATE = ('half-installed', 'unpacked', 'half-configured')
# partea a doua pe stick (Components/HdsParteaDoua.py, receptoarele cu NAND): legaturile din /usr spre stick se scot pe
# durata lui opkg, ca baza sa nu se scrie pe stick prin ele (ca detaseazaPentruBaza din meniu), si se pun la loc dupa
# cu motorul ei (aceeasi comanda ca scriptul de pornire rc3 S05)
PARTEA_DOUA_CONF = '/etc/hdsatelit-partea-doua.conf'
PARTEA_DOUA_LEGATURI = '/etc/hdsatelit-partea-doua/legaturi'
PARTEA_DOUA_MOTOR = '/usr/lib/enigma2/python/Components/HdsParteaDoua.py'
PYTHON = os.environ.get('HDS_AI_PYTHON', '/usr/bin/python3')
MAX_INCERCARI = 3
ASTEPTARE_LACAT_S = 600
# o descarcare cazuta (reteaua inca nepornita la prima rulare a lui enigma2.sh) se reia in aceeasi pornire, la rularile
# urmatoare ale lui enigma2.sh (dupa fiecare cadere a interfetei), de cel mult atatea ori pe pornire
MAX_DESCARCARI_PE_PORNIRE = 3
MAX_OMORARI = 3
# inainte de o descarcare: cat se asteapta o ruta implicita; tabelele de rute care nu se pot citi = nu se asteapta
RETEA_ASTEPTARE_S = int(os.environ.get('HDS_AI_RETEA_S', '60'))
RUTE = ('/proc/net/route', '/proc/net/ipv6_route')
_descarcari_inainte = 0      # descarcarile cazute la rularile de dinainte ale acestei porniri (pornire())
# PNT2212A (22.12.2026, H8.2H Plus, 334 MB): the update from the menu held every package in RAM (163 MB) and ran out of it. The menu now
# leaves the update to this program when it does not fit ("predare" in the mark, Components/HdsPredare.py): there is no interface in
# memory here, and opkg keeps only the package it works on. opkg 0.10 fetches each package just before it unpacks it and never reads
# that file again, but leaves it in its cache; WGET is the wget it finds first in PATH and removes the ones already used.
WGET = '''#!/bin/sh
[ ! -e "$HDS_MERS.oprit" ] || exit 4
p= d=
for a; do [ "$p" = -O ] && d=$a; p=$a; done
echo "$$ $d" >> "$HDS_MERS"
for f in "${d%/*}"/????????????????????????????????_*; do
	n=${f##*/}; n=${n#*_}
	case " $HDS_PASTREAZA " in *" ${n%%_*} "*) ;; *) [ "$f" = "$d" ] || rm -f "$f" ;; esac
done
exec "$HDS_WGET" "$@"
'''
# the internet lost in the middle: opkg stops between two packages; it goes on when the network is back. After this long without a
# single new package the interface starts (whole, the old or the new one) and the mark stays for the next start. A server that gives a
# few bytes from time to time never reaches the limit of wget, so _pazeste ends that wget; a big package on a slow line counts by its
# bytes. Nothing keeps the receiver without the interface longer than TOTAL_S; a script of a package that hangs is ended after SCRIPT_S.
FARA_PAS_S = int(os.environ.get('HDS_AI_FARA_PAS_S', '300'))
PAS_OCTETI = int(os.environ.get('HDS_AI_PAS_OCTETI', str(8 * 1024 * 1024)))
TOTAL_S = int(os.environ.get('HDS_AI_TOTAL_S', '3600'))
SCRIPT_S = int(os.environ.get('HDS_AI_SCRIPT_S', '1200'))
TINERE = '/var/lib/opkg/hds-predare.tine'
MAX_UCIS = 2		# how many times an opkg ended by a signal is started again at once
COPIA_ECRANULUI = '/usr/share/hdsatelit/predare/hds-rezerva-ecran.py'      # with the small update of 0.8.0 and 0.8.2
BARA = '/run/hds-bara-pornire'      # the start progress bar (Components/HdsBaraPornire.py) stops drawing while it has the file "pauza"
RELUARE_S = float(os.environ.get('HDS_AI_RELUARE_S', '10'))
REPORNIRE = [x for x in os.environ.get('HDS_AI_REPORNIRE', 'reboot').split('|') if x]
_PROGRAM = '/usr/bin/hds-actualizare-intrerupta.py'
_ADRESA = re.compile(r'^https://stb\.hdsatelit\.com/feed/(proba|public)/([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})/'
	r'([a-z0-9][a-z0-9_\-]{0,63})/?\Z')
_NUME = re.compile(r'^[a-z0-9][a-z0-9+.\-]{0,127}\Z')
_PAROLA_IN_ADRESA = re.compile(r'(?i)\b((?:https?|ftps?)://)[^/\s@]+@')
# 0.7.5 (CTU): pachetele de care porneste interfata (aceeasi lista ca Components/HdsPachetePornire.py; test_ctu_* le compara)
PACHETE_PORNIRE = frozenset((
	'python3', 'python3-core', 'python3-attrs', 'python3-automat', 'python3-cffi', 'python3-constantly',
	'python3-cryptography', 'python3-hyperlink', 'python3-idna', 'python3-incremental', 'python3-pyasn1',
	'python3-pyasn1-modules', 'python3-pyopenssl', 'python3-service-identity', 'python3-six', 'python3-typing-extensions',
	'python3-zopeinterface',
))
PREFIXE_PORNIRE = ('python3-twisted', 'libpython3')
# fara ele mytest.py nu trece de twisted: se pun la loc si cand pachetul strain le-a scos (Replaces)
PORNIRE_NEAPARAT = ('python3-attrs', 'python3-twisted', 'python3-twisted-core', 'python3-zopeinterface',
	'python3-automat', 'python3-constantly', 'python3-hyperlink', 'python3-incremental', 'python3-typing-extensions')
PE_PORNIRE_BAZA = '/tmp/hds-pachete-pornire.incercata'
INFO = '/var/lib/opkg/info'

# randurile lui opkg care arata ca a ajuns la pachete (nu numai la descarcare): numai atunci se numara incercarea
_A_LUCRAT = re.compile(r'^(Upgrading|Installing|Configuring|Removing obsolete) ')
_COBORARE = re.compile(r'allow downgrade of (\S+) to (\S+)')
_NEDESCARCAT = re.compile(r'Failed to download |wget returned |Failed to fetch ')
_coborari_cerute = []
_nedescarcat = [False]
# the resolver of opkg says no to the whole transaction: the packages were not even asked for
_REFUZAT = re.compile(r'^\s*(Problem [0-9]+/[0-9]+:|- (nothing provides|conflicting requests|package .* requires )|.*No candidates to install)')
_refuzat = ['']


def c(cale):
	return RADACINA + cale


# ---------------------------------------------------------------- jurnal si fisiere mici

_ultimul_fsync = [0.0]


def jurnal(rand, sincron=True):
	"""Un rand in jurnalul actualizarilor (rotit ca HdsPachete.scrie_jurnal_rotit), fara parole din adrese. sincron=False
	(randurile lui opkg, MI6 0.7.5): fsync numai daca ultimul a fost acum mai bine de JURNAL_FSYNC_S secunde. Pe un stick
	USB cu ext4 (data=ordered) fiecare fsync impinge pe disc si tot ce a scris opkg pana atunci, iar opkg astepta dupa el
	(raportul 606060, SF8008 cu radacina pe stick: opkg in starea D minute intregi); ruleaza_opkg face sync la sfarsit."""
	rand = _PAROLA_IN_ADRESA.sub(r'\1', u'%s' % rand)
	rand = ''.join(x for x in rand if x >= ' ' or x == '\t')[:400]
	text = '%s pornire: %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), rand)
	cale = c(JURNAL)
	try:
		if not os.path.isdir(os.path.dirname(cale)):
			os.makedirs(os.path.dirname(cale))
		if os.path.exists(cale) and os.path.getsize(cale) + len(text) > MARIME_JURNAL:
			os.replace(cale, cale + '.1')
		with open(cale, 'a', encoding='utf-8') as f:
			f.write(text)
			f.flush()
			acum = time.monotonic()
			if sincron or acum - _ultimul_fsync[0] >= JURNAL_FSYNC_S:
				os.fsync(f.fileno())
				_ultimul_fsync[0] = acum
	except (IOError, OSError):
		pass
	sys.stdout.write('[hds-actualizare-intrerupta] %s' % text)


def scrie_atomic(cale, text, sincron=True):
	nou = cale + '.nou'
	with open(nou, 'w', encoding='utf-8') as f:
		f.write(text)
		f.flush()
		if sincron:
			os.fsync(f.fileno())
	os.replace(nou, cale)


def sterge(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def afisaj(text):
	"""Patru semne pe afisajul din fata, ca tools/hds-rezerva.sh (numai unde exista)"""
	try:
		if stat.S_ISCHR(os.stat(AFISAJ).st_mode) or os.path.isfile(AFISAJ):
			with open(AFISAJ, 'w') as f:
				f.write(('%-4.4s' % text))
	except (IOError, OSError):
		pass


# ---------------------------------------------------------------- citirile

def strofe(cale):
	"""Strofele unui fisier de control opkg (status sau lista), ca dictionare cu chei mici; [] fara fisier"""
	try:
		if cale.endswith('.gz'):
			f = gzip.open(cale, 'rt', encoding='utf-8', errors='replace')
		else:
			f = open(cale, 'r', encoding='utf-8', errors='replace')
		with f:
			text = f.read()
	except (IOError, OSError, EOFError, ValueError):
		return []
	rez = []
	d = {}
	cheie = None
	for rand in text.splitlines():
		if not rand.strip():
			if d:
				rez.append(d)
			d, cheie = {}, None
			continue
		if rand[:1] in (' ', '\t'):
			if cheie:
				d[cheie] += '\n' + rand
			continue
		k, semn, v = rand.partition(':')
		if semn:
			cheie = k.strip().lower()
			d[cheie] = v.strip()
	if d:
		rez.append(d)
	return rez


def configurarea():
	"""(optiuni din opkg.conf, randurile arch din arch.conf)"""
	optiuni = {}
	randuri = []
	try:
		with open(c(OPKG_CONF), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f:
				p = rand.split()
				if len(p) >= 3 and p[0] == 'option':
					optiuni[p[1]] = p[2]
				if p and p[0] in ('option', 'dest'):
					randuri.append(rand.strip())
	except (IOError, OSError):
		pass
	arh = []
	try:
		with open(c(ARCH_CONF), 'r', encoding='utf-8', errors='replace') as f:
			arh = [r.strip() for r in f if r.split()[:1] == ['arch']]
	except (IOError, OSError):
		pass
	return optiuni, randuri, arh


def instalate(optiuni):
	"""{nume: (versiune, instalat)} din status-ul opkg"""
	rez = {}
	for s in strofe(c(optiuni.get('status_file', STATUS_IMPLICIT))):
		nume = s.get('package')
		if not nume:
			continue
		st = s.get('status', '').split()
		# "install ok not-installed" with the new version: the package whose download failed. It is not there at all, so it is asked for
		# by name; opkg refuses to reinstall it ("cannot install both")
		rez[nume] = ('' if 'not-installed' in st else s.get('version', ''), 'installed' in st and 'not-installed' not in st)
	return rez


def setari_goale(optiuni, inainte=None):
	"""The settings files (Conffiles) that are empty. One written by a cut run and left empty by the power cut looks changed by the user, so
	opkg keeps it empty and puts the good one beside it, "-opkg": the address of the updates (hdsatelit-feed.conf) would be lost for ever.
	With `inainte` = {file: hour of its last change} of those empty before opkg, the ones that are not the user's take the good one."""
	rez = {}
	for s in strofe(c(optiuni.get('status_file', STATUS_IMPLICIT))):
		for cale in re.findall(r'^ (/\S+) [0-9a-f]{32}', s.get('conffiles', ''), re.M):
			try:
				st = os.lstat(c(cale))
				if st.st_size:
					continue
				rez[cale] = st.st_ctime
				if inainte is not None and cale not in inainte and os.path.getsize(c(cale) + '-opkg'):
					os.replace(c(cale) + '-opkg', c(cale))
					jurnal('%s ramasese gol dupa pana de curent: pus cel din pachet' % cale)
			except OSError:
				pass
	return rez


def al_imaginii(nume):
	return nume == PACHET_PRINCIPAL or nume.startswith(PREFIX_IMAGINE)


def neterminate_imagine(optiuni):
	"""{nume: versiune} ale pachetelor imaginii (al_imaginii) cerute la instalare ("install ...") si ramase in status
	half-installed, unpacked sau half-configured: o instalare oprita la jumatate sau cazuta pe o ciocnire de fisiere. Un
	pachet scos (deinstall, config-files) nu intra."""
	rez = {}
	for s in strofe(c(optiuni.get('status_file', STATUS_IMPLICIT))):
		nume = s.get('package')
		st = s.get('status', '').split()
		if nume and al_imaginii(nume) and st[:1] == ['install'] and st[-1:] and st[-1] in STARI_NETERMINATE and \
				s.get('version'):
			rez[nume] = s['version']
	return rez


def versiunea_imaginii():
	"""imageversion= din /etc/image-version (0.7.4), sau '' """
	try:
		with open(c(IMAGE_VERSION), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f.read(4096).splitlines():
				if rand.startswith('imageversion='):
					v = rand.split('=', 1)[1].strip()
					if re.match(r'^[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{1,2}\Z', v):
						return v
	except (IOError, OSError):
		pass
	return ''


def versiune_scurta(versiune):
	"""0.7.3+git0+8f5d312fdc-r0 -> 0.7.3 (partea vazuta de om)"""
	v = (versiune or '').split(':', 1)[-1]
	return re.split(r'[+\-~]', v, maxsplit=1)[0]


def citeste_semnul():
	try:
		with open(c(SEMN), 'r', encoding='utf-8') as f:
			d = json.load(f)
	except (IOError, OSError, ValueError):
		return None if not os.path.exists(c(SEMN)) else {}
	return d if isinstance(d, dict) else {}


def pachete_ramase():
	"""Caile .ipk ramase in DOSAR_PACHETE (fara .partial)"""
	try:
		nume = sorted(os.listdir(c(DOSAR_PACHETE)))
	except OSError:
		return []
	return [os.path.join(c(DOSAR_PACHETE), n) for n in nume if n.endswith('.ipk') and
		os.path.isfile(os.path.join(c(DOSAR_PACHETE), n))]


def sha256(cale, dezarhiveaza=False):
	h = hashlib.sha256()
	n = 0
	f = gzip.open(cale, 'rb') if dezarhiveaza else open(cale, 'rb')
	with f:
		while True:
			b = f.read(1 << 16)
			if not b:
				break
			h.update(b)
			n += len(b)
	return h.hexdigest(), n


def surse_verificate(optiuni):
	"""[(nume, adresa, cale_lista)] ale canalului din indexurile semnate, numai cu lista egala (sha256 si marime) cu indexul
	semnat al arhitecturii ei; plus lista greselilor, pentru jurnal"""
	try:
		with open(c(INDEXURI), 'r', encoding='utf-8') as f:
			tinute = json.load(f)
	except (IOError, OSError, ValueError):
		return [], ['indexurile semnate lipsesc (%s)' % INDEXURI]
	if not isinstance(tinute, dict) or tinute.get('canal') not in CONF_CANAL or not isinstance(tinute.get('indexuri'),
			dict):
		return [], ['indexurile semnate nu se pot citi']
	canal, baza = tinute['canal'], tinute.get('baza')
	dosar = c(optiuni.get('lists_dir', LISTE_IMPLICIT))
	bune, greseli = [], []
	try:
		with open(c(CONF_CANAL[canal]), 'r', encoding='utf-8', errors='replace') as f:
			randuri = f.read().splitlines()
	except (IOError, OSError):
		return [], ['sursele canalului %s lipsesc' % canal]
	for rand in randuri:
		p = rand.split()
		if len(p) < 3 or p[0] not in ('src', 'src/gz'):
			continue
		m = _ADRESA.match(p[2])
		if not m or m.group(1) != canal or m.group(2) != baza:
			greseli.append('sursa %s nu e a canalului %s/%s' % (p[1], canal, baza))
			continue
		x = tinute['indexuri'].get(m.group(3))
		cale = None
		for cand in (os.path.join(dosar, p[1]), os.path.join(dosar, p[1] + '.gz')):
			if os.path.isfile(cand):
				cale = cand
				break
		if cale is None or not isinstance(x, dict):
			greseli.append('lista %s lipseste sau nu are index semnat' % p[1])
			continue
		try:
			bun = sha256(cale, cale.endswith('.gz')) == (x.get('sha256'), x.get('marime'))
		except (IOError, OSError, EOFError, ValueError):
			bun = False
		if bun:
			bune.append((p[1], p[2], cale))
		else:
			greseli.append('lista %s nu e cea semnata' % p[1])
	return bune, greseli


def intrari_verificate(surse):
	"""Pachetele din listele verificate: [{nume, versiune, sha256, fisier}]"""
	rez = []
	for _nume, _adresa, cale in surse:
		for s in strofe(cale):
			if s.get('package') and s.get('version') and s.get('sha256sum'):
				rez.append({'nume': s['package'], 'versiune': s['version'], 'sha256': s['sha256sum'].lower(),
					'fisier': s.get('filename', '')})
	return rez


def compara_versiuni(a, b):
	"""Ordinea opkg/dpkg: epoca, versiunea sursei, apoi revizia de dupa ultimul '-'.
	Ramane independenta de modulele imaginii, care pot fi amestecate la recuperare.
	"""
	def numar(s):
		s = s.lstrip('0')
		return len(s), s

	def epoca(v):
		e, semn, rest = v.partition(':')
		return (numar(e), rest) if semn and e and all('0' <= c <= '9' for c in e) else (numar('0'), v)

	def cifra(c):
		return '0' <= c <= '9'

	def ordine(c):
		if c == '~':
			return -1
		if not c or cifra(c):
			return 0
		return ord(c) if 'A' <= c <= 'Z' or 'a' <= c <= 'z' else ord(c) + 256

	def parte(x, y):
		i = j = 0
		while i < len(x) or j < len(y):
			while (i < len(x) and not cifra(x[i])) or (j < len(y) and not cifra(y[j])):
				cx = x[i] if i < len(x) else ''
				cy = y[j] if j < len(y) else ''
				ox, oy = ordine(cx), ordine(cy)
				if ox != oy:
					return -1 if ox < oy else 1
				if cx and not cifra(cx):
					i += 1
				if cy and not cifra(cy):
					j += 1
			inceput_x, inceput_y = i, j
			while i < len(x) and cifra(x[i]):
				i += 1
			while j < len(y) and cifra(y[j]):
				j += 1
			nx, ny = numar(x[inceput_x:i]), numar(y[inceput_y:j])
			if nx != ny:
				return -1 if nx < ny else 1
		return 0

	ea, ra = epoca(a)
	eb, rb = epoca(b)
	if ea != eb:
		return -1 if ea < eb else 1
	va, semn_a, rev_a = ra.rpartition('-')
	vb, semn_b, rev_b = rb.rpartition('-')
	return parte(va if semn_a else ra, vb if semn_b else rb) or parte(rev_a if semn_a else '', rev_b if semn_b else '')


# ---------------------------------------------------------------- hotararea

def neterminata(semn, ramase, inst, img):
	"""Motivul pentru care actualizarea pare neterminata, sau '' cand nu e nimic de facut"""
	if semn is not None:
		return 'semnul actualizarii in curs'
	if ramase:
		return 'pachete ramase in %s' % DOSAR_PACHETE
	principal = inst.get(PACHET_PRINCIPAL)
	if principal is None:
		return ''
	if not principal[1]:
		return '%s nu e instalat de tot in status' % PACHET_PRINCIPAL
	if img and versiune_scurta(principal[0]) != img:
		return 'imaginea spune %s, iar status-ul opkg %s' % (img, versiune_scurta(principal[0]))
	return ''


def tinte(semn, ramase_verificate, inst, img, intrari, neterminate=None):
	"""{nume: versiune} de instalat: din semn, din pachetele ramase si verificate, iar fara ele pachetul principal cu
	versiunea din /etc/image-version (cea mai mare intrare verificata cu partea scurta egala)"""
	rez = {}
	for nume, versiune in ((semn or {}).get('pachete') or {}).items():
		if _NUME.match(u'%s' % nume) and isinstance(versiune, str) and versiune:
			rez[nume] = versiune
	for _cale, x in ramase_verificate:
		rez.setdefault(x['nume'], x['versiune'])
	# 0.7.5 (JAK): un pachet hdsatelit-* ramas la jumatate (neterminate_imagine) se termina cu versiunea din status cand
	# listele semnate o au (opkg nu-l mai socoteste de instalat: reinstalare, _optiuni_reinstalare)
	for nume, versiune in sorted((neterminate or {}).items()):
		if nume != PACHET_PRINCIPAL and nume not in rez and \
				any(x['nume'] == nume and x['versiune'] == versiune for x in intrari):
			rez[nume] = versiune
	principal = inst.get(PACHET_PRINCIPAL)
	if PACHET_PRINCIPAL not in rez and img and principal is not None and \
			(not principal[1] or versiune_scurta(principal[0]) != img):
		potrivite = [x['versiune'] for x in intrari if x['nume'] == PACHET_PRINCIPAL and versiune_scurta(x['versiune']) == img]
		if potrivite:
			best = potrivite[0]
			for v in potrivite[1:]:
				if compara_versiuni(v, best) > 0:
					best = v
			rez[PACHET_PRINCIPAL] = best
	return rez


def nesatisfacute(tinta, inst):
	return sorted(n for n, v in tinta.items() if inst.get(n) != (v, True))


def _optiuni_reinstalare(lipsa, tinta, inst):
	"""Optiunile opkg cand un pachet de terminat are in status chiar versiunea ceruta, dar neinstalat (half-installed dupa
	o ciocnire de fisiere, unpacked): opkg 0.10 cu libsolv il socoteste instalat si nu face nimic, dupa nume sau din
	cale ("Refusing to load file ... as it matches the installed version", proba AJU pe receptorul de proba, 15.11.2026). Atunci
	--force-reinstall, plus --force-overwrite: fisierul luat de un pachet strain (JAKITAKI, OAWeather strain) se ia
	inapoi, ca la instalarea din meniu (HdsActualizari.argumente_instalare). Numai pachete din listele semnate ajung
	aici. Otherwise only --force-overwrite, as the update from the menu always has (PUB2112A, 22.12.2026): the files that
	moved from one package of the image to another (hdsatelit-skin -> hdsatelit-skin-2k, the languages) stopped this
	program with "already provided by package", and the interface stayed half written after a power cut."""
	if any((inst.get(n) or ('', False))[0] == tinta[n] for n in lipsa):
		return ['--force-reinstall', '--force-overwrite']
	return ['--force-overwrite']


def principal_coerent(inst, img):
	p = inst.get(PACHET_PRINCIPAL)
	return p is None or (p[1] and (not img or versiune_scurta(p[0]) == img))


# ---------------------------------------------------------------- opkg

def opkg_ocupat():
	tinute = lacate_tinute(c('/proc/locks'))
	return any(_lacat_tinut(c(cale), tinute) for cale in LACATE)


def lacate_tinute(cale):
	"""{(major, minor, inode)} ale fisierelor cu un lacat tinut acum (/proc/locks), sau None cand nu se poate citi"""
	try:
		with open(cale, 'r', encoding='ascii', errors='replace') as f:
			text = f.read(1 << 16)
	except (IOError, OSError):
		return None
	rez = set()
	for rand in text.splitlines():
		p = rand.replace('->', ' ').split()
		if len(p) >= 6 and p[1] in ('POSIX', 'OFDLCK', 'FLOCK'):
			d = p[5].split(':')
			try:
				rez.add((int(d[0], 16), int(d[1], 16), int(d[2])))
			except (ValueError, IndexError):
				pass
	return rez


def _lacat_tinut(cale, tinute=None):
	"""Cu /proc/locks (tinute) fara sa ia lacatul; numai fara el (probele de pe PC), cu lockf o clipa"""
	if not os.path.exists(cale):
		return False
	if tinute is not None and hasattr(os, 'major'):
		try:
			st = os.stat(cale)
		except OSError:
			return False
		return (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino) in tinute
	try:
		import fcntl
		fd = os.open(cale, os.O_RDWR)
	except (ImportError, OSError):
		return False
	try:
		try:
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			return True
		fcntl.lockf(fd, fcntl.LOCK_UN)
		return False
	finally:
		os.close(fd)


def are_ruta():
	"""True: o ruta implicita IPv4 sau IPv6 (nu pe lo); False: niciuna; None: tabelele nu se pot citi"""
	citit = False
	for cale in RUTE:
		try:
			with open(c(cale), 'r', encoding='ascii', errors='replace') as f:
				randuri = f.read(1 << 16).splitlines()
		except (IOError, OSError):
			continue
		citit = True
		for rand in randuri:
			p = rand.split()
			if cale.endswith('ipv6_route'):
				# destinatia, prefixul, sursa, prefixul ei, urmatorul pas, metrica, ref, folosiri, steagurile, interfata
				if len(p) >= 10 and p[0] == '0' * 32 and p[1] == '00' and p[9] != 'lo':
					return True
			elif len(p) >= 3 and p[0] != 'Iface' and p[0] != 'lo' and p[1] == '00000000':
				return True
	return False if citit else None


def asteapta_reteaua():
	"""Inainte de o descarcare: cel mult RETEA_ASTEPTARE_S pana apare o ruta implicita (reteaua porneste uneori dupa
	enigma2.sh). Nu se asteapta cand tabelele de rute nu se pot citi."""
	t = 0
	while are_ruta() is False and t < RETEA_ASTEPTARE_S:
		if t == 0:
			jurnal('nicio ruta spre internet inca; astept reteaua cel mult %d s' % RETEA_ASTEPTARE_S)
		time.sleep(2)
		t += 2
	if t:
		jurnal('reteaua %s dupa %d s' % ('a pornit' if are_ruta() else 'tot nu are ruta', t))


def descarcari_cazute():
	"""Cate descarcari au cazut la pornirea aceasta, la rularile de dinainte ale programului (PE_PORNIRE)"""
	return pe_pornire('descarcari')


def pe_pornire(cheie):
	try:
		with open(c(PE_PORNIRE), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f.read(256).splitlines():
				k, semn, v = rand.partition('=')
				if semn and k.strip() == cheie and v.strip().isdigit():
					return int(v.strip())
	except (IOError, OSError):
		pass
	return 0


def scrie_pe_pornire(descarcari, omorari=0):
	try:
		scrie_atomic(c(PE_PORNIRE), '%d\ndescarcari=%d\nomorari=%d\n' % (int(time.time()), descarcari, omorari), sincron=False)
	except (IOError, OSError):
		pass


def optionalPlugins():
	import importlib.util
	for suffix in ('.py', '.pyc'):
		file = c('/usr/lib/enigma2/python/Components/HdsPluginPolicy' + suffix)
		if os.path.isfile(file):
			try:
				spec = importlib.util.spec_from_file_location('hds_optional_plugins', file)
				module = importlib.util.module_from_spec(spec)
				spec.loader.exec_module(module)
				if hasattr(module, 'recommendationOptions'):		# an empty file, left by a power cut, is the same as none
					return module
			except Exception as error:
				jurnal('optional plugin policy unavailable during recovery: %s' % error)
	return None


def mediul_opkg(pastreaza=()):
	"""Environment of opkg with WGET first in PATH; the packages named in `pastreaza` stay in the cache. As before without the real wget"""
	mediu = dict(os.environ)
	dosar = os.path.join(c(LUCRU), 'bin')
	wget = next((os.path.join(d, 'wget') for d in mediu.get('PATH', os.defpath).split(os.pathsep) if d and d != dosar and
		os.access(os.path.join(d, 'wget'), os.X_OK)), None)
	if not wget:
		return mediu
	try:
		os.makedirs(dosar, exist_ok=True)
		scrie_atomic(os.path.join(dosar, 'wget'), WGET, sincron=False)
		os.chmod(os.path.join(dosar, 'wget'), 0o755)
	except (IOError, OSError) as e:
		jurnal('pachetele raman toate in memorie: %s' % e)
		return mediu
	df = next((os.path.join(d, 'df') for d in mediu.get('PATH', os.defpath).split(os.pathsep) if d and d != dosar and
		os.access(os.path.join(d, 'df'), os.X_OK)), None)
	sterge(os.path.join(dosar, 'df'))
	if _loc.pus and df:
		try:
			scrie_atomic(os.path.join(dosar, 'df'), DF, sincron=False)
			os.chmod(os.path.join(dosar, 'df'), 0o755)
			mediu.update(HDS_DF=df, HDS_LOC_PUS=str(_loc.pus))
			jurnal('%d MB sunt deja puse de instalarea oprita; se scriu peste ele' % (_loc.pus // 1024))
		except (IOError, OSError):
			pass
	mediu.update(PATH=dosar + os.pathsep + mediu.get('PATH', os.defpath), HDS_WGET=wget, HDS_PASTREAZA=' '.join(pastreaza),
		HDS_MERS=os.path.join(c(LUCRU), 'mers'))
	return mediu


# An opkg cut half way (power, killed) does not write its status, so the next one puts the same packages again, over the files that are already
# there: they need no more room. The preinst of hdsatelit-watchdog measures only what is free now, and stopped the update for good at 86 MB
# after 13-17 MB put by the run before (.132, 23.12.2026). What the cut runs have put (KiB, from the free room before and during them) is
# kept next to the opkg status and `df` answers it as free to the scripts of opkg, only for / and only then.
LOC_PUS = '/var/lib/opkg/hds-predare.loc'
LOC_S = float(os.environ.get('HDS_AI_LOC_S', '20'))
DF = """#!/bin/sh
case "$*" in *k*) ;; *) exec "$HDS_DF" "$@" ;; esac
"$HDS_DF" "$@" | awk -v p="$HDS_LOC_PUS" '$NF == "/" && $4 ~ /^[0-9]+$/ { $4 += p } { print }'
"""


def liber_kib():
	"""What df -kP / says (as the preinst reads it); None when it does not"""
	try:
		p = subprocess.run(['df', '-kP', RADACINA or '/'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
		return int(p.stdout.decode('ascii', 'replace').strip().splitlines()[-1].split()[3])
	except (OSError, ValueError, IndexError, subprocess.SubprocessError):
		return None


class LocPus(object):
	def __init__(self):
		self.pus, self.inainte, self.scris = 0, None, 0

	def incepe(self):
		"""before an opkg install: what the cut ones before it have put"""
		try:
			with open(c(LOC_PUS)) as f:
				self.pus = max(0, int(f.read()))
		except (IOError, OSError, ValueError):
			self.pus = 0
		self.inainte, self.scris = liber_kib(), time.monotonic()

	def masoara(self, acum=False):
		"""while it works, every LOC_S seconds"""
		if self.inainte is None or not acum and time.monotonic() - self.scris < LOC_S:
			return
		self.scris, liber = time.monotonic(), liber_kib()
		if liber is not None and self.inainte > liber:
			try:
				scrie_atomic(c(LOC_PUS), '%d\n' % (self.pus + self.inainte - liber), sincron=False)
			except (IOError, OSError):
				pass

	def gata(self, cod):
		"""opkg ended by itself: its status says what it has put. Killed: the next one goes over it"""
		if cod < 0 or cod == 137:
			self.masoara(True)
		else:
			sterge(c(LOC_PUS))
		self.inainte = None


_loc = LocPus()


def nu_ma_omori():
	"""This program and what it starts are the last ones the kernel picks when memory ends: opkg killed half way leaves no interface"""
	try:
		with open('/proc/self/oom_score_adj', 'w') as f:
			f.write('-900')
	except (IOError, OSError):
		pass


def elibereaza_memoria():
	"""The packages opkg fetched so far (RAM) and the read files the kernel keeps"""
	dosar = c('/var/cache/opkg')
	try:
		for n in os.listdir(dosar):
			if n[:32].isalnum() and n[32:33] == '_':
				sterge(os.path.join(dosar, n))
		if not RADACINA:
			with open('/proc/sys/vm/drop_caches', 'w') as f:
				f.write('3')
	except (IOError, OSError):
		pass


class Mers(object):
	"""How far the update is: for the TV, the front display and the limits."""

	def __init__(self):
		self.inceput = self.pas = time.monotonic()
		self.total = self.dinainte = self.octeti = 0
		self.limita = FARA_PAS_S
		self.aduse, self.configurate, self.pachet, self.oprit, self.fara_loc = set(), set(), '', False, False

	def de_la_capat(self):
		self.aduse, self.configurate, self.pachet, self.octeti, self.pas = set(), set(), '', 0, time.monotonic()
		sterge(os.path.join(c(LUCRU), 'mers'))

	def aduce(self, nume):
		"""A package not seen before is a step forward; the same one tried again is not"""
		if nume and nume not in self.aduse:
			self.aduse.add(nume)
			self.pas, self.octeti = time.monotonic(), 0
			if len(self.aduse) > 1:
				self.limita = FARA_PAS_S		# one came whole: the network is back
		self.pachet = nume or self.pachet

	def citeste(self):
		"""The rows of WGET. -> (pid of the wget of now, bytes it has)"""
		try:
			with open(os.path.join(c(LUCRU), 'mers'), 'r', encoding='utf-8', errors='replace') as f:
				randuri = [r.rstrip('\n').split(' ', 1) for r in f if ' ' in r]
		except (IOError, OSError):
			return 0, 0
		for _pid, cale in randuri:
			p = os.path.basename(cale).split('_')
			self.aduce(p[1] if len(p) > 1 else '')
		try:
			pid, cale = int(randuri[-1][0]), randuri[-1][1]
			with open('/proc/%d/comm' % pid) as f:
				if f.read().strip() != 'wget':
					return 0, 0
			return pid, os.path.getsize(cale)
		except (IOError, OSError, ValueError, IndexError):
			return (pid, 0) if randuri and os.path.isdir('/proc/%s' % randuri[-1][0]) else (0, 0)

	def date(self):
		"""for the screen: {} until the transaction is known"""
		if not self.total:
			return {}
		gata = min(self.total, self.dinainte + max(0, len(self.aduse) - 1 if not self.configurate else len(self.aduse)))
		procent = (70 * gata + 30 * min(self.total, self.dinainte + len(self.configurate))) // self.total
		return {'progres': '%d/%d' % (gata, self.total), 'procent': procent, 'pachet': self.pachet}


_mers = Mers()


def copiii(pid):
	rez = []
	for n in os.listdir('/proc') if os.path.isdir('/proc') else ():
		if n.isdigit():
			try:
				with open('/proc/%s/stat' % n) as f:
					if int(f.read().rsplit(')', 1)[1].split()[1]) == pid:
						rez.append(int(n))
			except (IOError, OSError, ValueError, IndexError):
				pass
	return rez


def fisierele_pornirii():
	rez = []
	for x in DE_PORNIRE:
		try:
			s = os.stat(c(x))
			rez.append((s.st_ino, s.st_size, s.st_ctime))
		except OSError:
			rez.append(None)
	return rez


def pe_flash(cale=None):
	"""One file with its name in the folder, at once; without `cale` everything"""
	try:
		if cale is None:
			return os.sync()
	except AttributeError:
		return
	for x in (cale, os.path.dirname(cale)):
		try:
			fd = os.open(x, os.O_RDONLY)
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
		except OSError:
			pass


def _pazeste(p, gata):
	"""On a thread while opkg installs. opkg itself is never stopped: what is ended is the download or the script it waits for, and
	it goes on or stops by itself between two packages."""
	import signal
	import threading
	pornirea, golire, golit = fisierele_pornirii(), None, time.monotonic()
	while not gata.wait(1):
		acum = fisierele_pornirii()
		for cale, x, inainte in zip(DE_PORNIRE, acum, pornirea):
			if x is not None and x != inainte:
				pe_flash(c(cale))
		pornirea = acum
		if golire is not None and golire.is_alive():
			golit = time.monotonic()
		elif _mers.total and time.monotonic() - golit >= PE_FLASH_S:
			# on its own thread: a slow memory can take many seconds, and the start files do not wait for it
			golire, golit = threading.Thread(target=pe_flash, daemon=True), time.monotonic()
			golire.start()
		_loc.masoara()
		pid, octeti = _mers.citeste()
		acum = time.monotonic()
		if octeti - _mers.octeti >= PAS_OCTETI * _mers.limita // max(1, FARA_PAS_S):
			# slow but it comes (27 KB/s are enough, in the short wait too)
			_mers.pas, _mers.octeti, _mers.limita = acum, octeti, FARA_PAS_S
		tinte = []
		if pid and (acum - _mers.pas > _mers.limita or acum - _mers.inceput > TOTAL_S):
			jurnal('%s: ma opresc aici, interfata porneste' % ('niciun pachet nou in %d s' % _mers.limita if acum - _mers.pas > _mers.limita else
				'descarcarea dureaza de %d s' % TOTAL_S))
			_mers.oprit = True
			try:
				scrie_atomic(os.path.join(c(LUCRU), 'mers.oprit'), '1\n', sincron=False)
			except (IOError, OSError):
				pass
			tinte = [pid]
		elif not pid and acum - _mers.pas > SCRIPT_S:
			tinte = copiii(p.pid)
			jurnal('un script de pachet nu se mai termina; il opresc: %s' % tinte)
			_mers.pas = acum
		for x in tinte:
			try:
				os.kill(x, signal.SIGKILL)
			except OSError:
				pass


def cu_recomandarile_omului(argumente):
	argumente = list(argumente)
	if 'install' in argumente:
		module = optionalPlugins()
		if module is not None:
			argumente.extend(module.recommendationOptions(RADACINA or '/'))
	return argumente


def tranzactia(argumente, intrari):
	"""{name: version} of everything opkg would install with these arguments. What it brings by itself (dependencies, recommended
	packages) is asked for only by the first command: once a part is installed, a new command no longer brings the rest."""
	try:
		p = subprocess.run(OPKG + cu_recomandarile_omului(argumente[:2] + ['--noaction'] + argumente[2:]), stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
	except OSError:
		return {}
	nume = set(re.findall(r'^(?:Installing|Upgrading \S+ \(\S*\) to) (\S+) \(', p.stdout.decode('utf-8', 'replace'), re.M)) if p.returncode == 0 else ()
	rez = {}
	for x in intrari:
		if x['nume'] in nume and (x['nume'] not in rez or compara_versiuni(x['versiune'], rez[x['nume']]) > 0):
			rez[x['nume']] = x['versiune']
	return rez


def lista_alaturata(argumente):
	"""opkg rewrites its list in place, at its end: a power cut then leaves it empty and nothing to go on from. With
	Components/HdsListaAlaturata.py it works on a list beside the good one, moved over it in one step. None without it: as before."""
	import importlib.util
	for cale in LISTA_ALATURATA:
		if os.path.isfile(c(cale)):
			try:
				spec = importlib.util.spec_from_file_location('hds_lista', c(cale))
				modul = importlib.util.module_from_spec(spec)
				spec.loader.exec_module(modul)
				return modul.ListaAlaturata(RADACINA, conf=[argumente[1]] if argumente[:1] == ['-f'] else None, jurnal=jurnal)
			except Exception as e:
				jurnal('lista alaturata: %r' % (e,))
	return None


def ruleaza_opkg(argumente, pastreaza=()):
	"""(cod, a_lucrat): opkg cu randurile in jurnal, fara termen (nu se opreste niciodata la jumatate)"""
	argumente = cu_recomandarile_omului(argumente)
	lista = lista_alaturata(argumente) if '--noaction' not in argumente else None
	if lista is not None:
		argumente = lista.incepe() + argumente[2 if argumente[:1] == ['-f'] else 0:]
	jurnal('opkg %s' % ' '.join(argumente))
	a_lucrat = False
	_coborari_cerute[:] = []
	_nedescarcat[0], _refuzat[0] = False, ''
	pune = 'install' in argumente and '--noaction' not in argumente
	if pune:
		_loc.incepe()
	try:
		p = subprocess.Popen(OPKG + list(argumente), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
			stderr=subprocess.STDOUT, env=mediul_opkg(pastreaza))
	except OSError as e:
		jurnal('opkg nu porneste: %s' % e)
		if lista is not None:
			lista.incheie(127)
		return 127, False
	import threading
	gata = threading.Event()
	paza = threading.Thread(target=_pazeste, args=(p, gata), daemon=True) if 'install' in argumente else None
	if paza is not None:
		paza.start()
	for rand in p.stdout:
		rand = rand.decode('utf-8', 'replace').rstrip()
		if rand:
			if 'MB available in' in rand and 'only have' in rand:
				# hdsatelit-watchdog before the interface is changed; it also stops opkg
				m = re.search(r'only have ([0-9]+) MB available in the internal memory.* needs ([0-9]+) MB', rand)
				_mers.fara_loc = 'loc %s/%s' % m.groups() if m else 'loc'
			m = re.match(r'(Installing|Upgrading \S+ \(\S*\) to|Configuring) ([^\s(]+?)\.?(?: \(|$)', rand)
			if m and m.group(1) == 'Configuring':
				if m.group(2) not in _mers.configurate:
					_mers.configurate.add(m.group(2))
					_mers.pas, _mers.pachet = time.monotonic(), m.group(2)
			elif m and not os.path.exists(os.path.join(c(LUCRU), 'mers')):
				_mers.aduce(m.group(2))		# packages from files: no download to count
			for cerere in _COBORARE.findall(rand):
				if cerere not in _coborari_cerute and len(_coborari_cerute) < 33:
					_coborari_cerute.append(cerere)
			if _A_LUCRAT.match(rand):
				a_lucrat = True
			if _NEDESCARCAT.search(rand):
				_nedescarcat[0] = True
			if _REFUZAT.match(rand) and not rand.strip().startswith('Problem '):
				_refuzat[0] = _refuzat[0] or rand.strip(' -')[:160]
			jurnal(rand, sincron=False)
	cod = p.wait()
	gata.set()
	if paza is not None:
		paza.join(10)
	if pune:
		_loc.gata(cod)
	if lista is not None:
		lista.incheie(cod)
	pe_flash()
	return cod, a_lucrat


def coborari_straine(cerute, intrari, inst, arh):
	"""Accepta numai pachete straine, coborate exact la versiunea din listele semnate."""
	if not cerute or len(cerute) > 32:
		return []
	arhitecturi = {'all', 'noarch'}
	for rand in arh:
		parti = rand.split()
		if len(parti) == 3 and parti[0] == 'arch':
			arhitecturi.add(parti[1])
	rez = []
	for de_la, la in cerute:
		gasite = set()
		for x in intrari:
			nume, versiune = x['nume'], x['versiune']
			veche = (inst.get(nume) or ('', False))[0]
			if not veche or compara_versiuni(veche, versiune) <= 0:
				continue
			if any(y['nume'] == nume and y['versiune'] == veche for y in intrari):
				continue
			if any(la == '%s-%s.%s' % (nume, versiune, a) for a in arhitecturi) and \
					any(de_la == '%s-%s.%s' % (nume, veche, a) for a in arhitecturi):
				gasite.add((nume, versiune))
		if len(gasite) != 1:
			return []
		for pereche in gasite:
			if pereche not in rez:
				rez.append(pereche)
	return rez


def configurare_proprie(randuri, arh, surse):
	"""O configurare opkg cu numai sursele verificate (copii ale listelor lor in LUCRU/lists): pachetele cerute dupa nume
	nu pot veni din alta lista"""
	dosar = c(LUCRU)
	liste = os.path.join(dosar, 'lists')
	if not os.path.isdir(liste):
		os.makedirs(liste)
	text = []
	text.extend(arh)
	text.extend(r for r in randuri if not r.startswith('option lists_dir'))
	text.append('option lists_dir %s' % liste)
	for nume, adresa, cale in surse:
		tinta = os.path.join(liste, nume)
		if cale.endswith('.gz'):
			with gzip.open(cale, 'rb') as f, open(tinta, 'wb') as g:
				g.write(f.read())
		else:
			with open(cale, 'rb') as f, open(tinta, 'wb') as g:
				g.write(f.read())
		text.append('src/gz %s %s' % (nume, adresa))
	cale_conf = os.path.join(dosar, 'opkg.conf')
	scrie_atomic(cale_conf, '\n'.join(text) + '\n', sincron=False)
	return cale_conf


def detaseaza_partea_doua():
	"""Scoate legaturile partii a doua (numai cele din inventarul ei care sunt inca legaturi spre tinta scrisa acolo) si
	le scoate si din inventar, ca HdsParteaDoua.reconciliaza(numai_scoate=True). True cand receptorul are partea a doua
	(atunci reataseaza_partea_doua o pune la loc dupa opkg)."""
	if not os.path.isfile(c(PARTEA_DOUA_CONF)):
		return False
	cale = c(PARTEA_DOUA_LEGATURI)
	try:
		with open(cale, 'r', encoding='utf-8') as f:
			randuri = f.read().splitlines()
	except (IOError, OSError):
		randuri = []
	ramase, scoase = [], 0
	for rand in randuri:
		p = rand.split('\t')
		if len(p) != 2 or not p[0] or not p[1]:
			continue
		plin = c('/' + p[0].lstrip('/'))
		try:
			if os.path.islink(plin) and os.readlink(plin) == p[1]:
				os.remove(plin)
				scoase += 1
				continue
		except OSError:
			pass
		ramase.append(rand)
	if scoase:
		try:
			scrie_atomic(cale, ''.join(r + '\n' for r in ramase))
		except (IOError, OSError) as e:
			jurnal('partea a doua: inventarul nu se poate scrie: %s' % e)
	jurnal('partea a doua: %d legaturi spre stick scoase pe durata lui opkg' % scoase)
	return True


def reataseaza_partea_doua():
	"""Legaturile partii a doua puse la loc de motorul ei (monteaza stickul si reconciliaza), cu termenul scriptului de
	pornire; nu e opkg, deci termenul nu lasa nimic la jumatate"""
	if not os.path.isfile(c(PARTEA_DOUA_MOTOR)):
		jurnal('partea a doua: motorul lipseste; legaturile se pun la loc la pornirea urmatoare')
		return
	try:
		r = subprocess.run([PYTHON, c(PARTEA_DOUA_MOTOR), 'porneste'], stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
		jurnal('partea a doua: legaturile puse la loc (cod %s, %s)' % (r.returncode,
			r.stdout.decode('utf-8', 'replace').strip()[-120:]))
	except (OSError, subprocess.TimeoutExpired) as e:
		jurnal('partea a doua: legaturile nu s-au putut pune la loc: %s' % e)


def goleste_lucrul():
	dosar = c(LUCRU)
	for sub, _d, fisiere in os.walk(dosar, topdown=False):
		for n in fisiere:
			sterge(os.path.join(sub, n))
		try:
			os.rmdir(sub)
		except OSError:
			pass


def scrie_rezultat(stare, versiune, detaliu, ramase=()):
	try:
		scrie_atomic(c(REZULTAT), 'stare=%s\nversiune=%s\nramase=%s\ndetaliu=%s\nora=%d\n' % (stare, versiune,
			' '.join(ramase[:20]), detaliu.replace('\n', ' ')[:300], int(time.time())), sincron=False)
	except (IOError, OSError) as e:
		jurnal('rezultatul nu se poate scrie: %s' % e)


def scrie_semnul(semn):
	try:
		scrie_atomic(c(SEMN), json.dumps(semn, sort_keys=True) + '\n')
	except (IOError, OSError, TypeError, ValueError) as e:
		jurnal('semnul nu se poate scrie: %s' % e)


# ---------------------------------------------------------------- pornirea

def scoate_tinerea():
	"""The interface held in place since the move to the feed of 0.8.2 (Components/HdsPredare.py, TINERE): the update may change it now"""
	if os.path.exists(c(TINERE)) and ruleaza_opkg(['flag', 'ok', PACHET_PRINCIPAL])[0] == 0:
		sterge(c(TINERE))


def pornire():
	scoate_tinerea()
	optiuni, randuri, arh = configurarea()
	semn = citeste_semnul()
	ramase = pachete_ramase()
	inst = instalate(optiuni)
	img = versiunea_imaginii()
	motiv = neterminata(semn, ramase, inst, img)
	if not motiv:
		return 0
	if semn and semn.get('renuntat') and not ramase:
		return 0
	global _descarcari_inainte
	_descarcari_inainte = 0
	omorari = 0
	if os.path.exists(c(PE_PORNIRE)):
		# o singura data pe pornire; numai dupa o descarcare cazuta (reteaua) se mai incearca, de cel mult
		# MAX_DESCARCARI_PE_PORNIRE ori
		_descarcari_inainte = descarcari_cazute()
		# handed over from the menu: the interface told "it goes on at the next start of the interface", so it does, also after more lost
		# downloads (they take a minute), and when this program itself was killed (RULEAZA is still there; .132, 23.12.2026), up to
		# MAX_OMORARI times. An opkg that fails is counted in the mark (MAX_INCERCARI)
		omorari = pe_pornire('omorari') + (1 if os.path.exists(c(RULEAZA)) else 0)
		if not 0 < _descarcari_inainte < MAX_DESCARCARI_PE_PORNIRE and not ((semn or {}).get('predare') and omorari <= MAX_OMORARI):
			return 0
		jurnal('descarcarea a cazut de %d ori la pornirea aceasta, programul a fost omorat de %d ori; incerc din nou' %
			(_descarcari_inainte, omorari))
	# descarcari=0 pana se dovedeste altfel: o rulare oprita la jumatate nu se reia la nesfarsit
	scrie_pe_pornire(0, omorari)
	goleste_lucrul()		# of a run that was killed: its counted packages are not of this one
	try:
		scrie_atomic(c(RULEAZA), '%d\n' % os.getpid(), sincron=False)
	except (IOError, OSError):
		pass
	try:
		return _termina(optiuni, randuri, arh, semn, ramase, inst, img, motiv)
	finally:
		sterge(c(RULEAZA))
		goleste_lucrul()


def ecran_actualizare(versiune=''):
	"""MI6 0.7.5 (raportul pornirii 606060, SF8008 cu radacina pe un stick USB 2.0): cat timp programul termina actualizarea,
	enigma2 nu ruleaza si pe televizor ramanea numai imaginea de pornire; dupa ~5 minute omul a taiat curentul (exact ce
	lasa actualizarea pe jumatate). Acum tools/hds-rezerva-ecran.py (numai biblioteca standard, fara enigma2) deseneaza
	"Se termina actualizarea software..., nu opri receptorul" (faza=actualizare; textele in 13 limbi din
	Components/HdsDiagnostic.py, altfel romana/engleza din ecran). enigma2 ia ecranul cand porneste. Nu arunca."""
	if not os.path.isfile(c(ECRAN)) or not os.path.exists(c(ECRAN_FB)):
		return False
	try:
		dosar = c(ECRAN_DOSAR)
		if not os.path.isdir(dosar):
			os.makedirs(dosar)
		model = modelul_placii()
		scrie_atomic(os.path.join(dosar, 'date.txt'), 'faza=actualizare\nmodel=%s\nimagine=%s\n' % (model,
			re.sub(r'[^0-9A-Za-z.+~-]', '', versiune or '')[:40]), sincron=False)
		r = subprocess.run([PYTHON, '-I', '-S', '-B', c(ECRAN), '--date', os.path.join(dosar, 'date.txt'), '--fb',
			c(ECRAN_FB), '--python', c(ECRAN_PYTHON)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
			stderr=subprocess.STDOUT, timeout=ECRAN_TERMEN_S)
		jurnal('imaginea de pe televizor: %s' % r.stdout.decode('utf-8', 'replace').strip().replace('\n', '; ')[:200])
		return r.returncode == 0
	except (OSError, ValueError, subprocess.SubprocessError) as e:
		jurnal('imaginea de pe televizor nu s-a desenat: %s' % e)
		return False


def ecranul_din_modul():
	"""The screen program loaded here (class Actualizarea of tools/hds-rezerva-ecran.py), or None with one that only draws once"""
	import importlib.util
	for cale in (c(COPIA_ECRANULUI), c(ECRAN)):
		try:
			with open(cale, 'rb') as f:
				if b'class Actualizarea' not in f.read():
					continue
			spec = importlib.util.spec_from_file_location('hds_ecran', cale)
			m = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(m)
			return m.Actualizarea(c(ECRAN_FB), c(ECRAN_PYTHON))
		except Exception as e:
			if os.path.exists(cale):
				jurnal('ecranul %s: %r' % (cale, e))
	return None


def pauza_barei(opreste):
	"""The start progress bar draws over the same OSD: "loading" for minutes under our screen. As its own pauza()/continua()."""
	d = c(BARA)
	if not opreste:
		return sterge(os.path.join(d, 'pauza'))
	if not os.path.isdir(d) or os.path.exists(os.path.join(d, 'pauza')):
		return False
	try:
		import fcntl
		scrie_atomic(os.path.join(d, 'pauza'), '', sincron=False)
		fd = os.open(os.path.join(d, 'lock'), os.O_CREAT | os.O_RDWR, 0o600)
		try:
			fcntl.flock(fd, fcntl.LOCK_EX)		# the frame being written now ends
		finally:
			os.close(fd)
		return True
	except (ImportError, IOError, OSError):
		return False


def ecranul_mereu(gata, versiune, dupa):
	"""On a thread: the TV shows all the time that something is going on, in the language of the receiver, until the interface starts."""
	if gata.wait(dupa):
		return
	pauza = pauza_barei(True)
	try:
		e = ecranul_din_modul() if os.path.exists(c(ECRAN_FB)) else None
		if e is None:
			ecran_actualizare(versiune)
		model, spus = modelul_placii(), None
		while True:
			t, d = time.monotonic(), _mers.date()
			if d:
				afisaj('%d%%' % d['procent'])
			if e is not None:
				try:
					e.arata(faza='actualizare', model=model, imagine=versiune, secunde=int(t - _mers.inceput), **d)
					if spus != e.stare:
						spus = e.stare
						jurnal('ecranul actualizarii: %s' % spus)
				except Exception as x:
					jurnal('ecranul actualizarii: %r' % (x,))
					e = None
			if gata.wait(max(4.0, 10 * (time.monotonic() - t))):
				return
	finally:
		if pauza:
			pauza_barei(False)


def modelul_placii():
	try:
		with open(c('/proc/stb/info/model'), 'r', encoding='ascii', errors='replace') as f:
			return re.sub(r'[^A-Za-z0-9_. -]', '', f.read(40)).strip()
	except (IOError, OSError):
		return ''


def _termina(optiuni, randuri, arh, semn, ramase, inst, img, motiv):
	jurnal('actualizare neterminata: %s' % motiv)
	afisaj('UPD')
	# imaginea de pe televizor numai cand lucrul tine mai mult de ECRAN_DUPA_S (pe un fir, ca sa nu intarzie nimic)
	ceas, gata = None, None
	try:
		import threading
		gata = threading.Event()
		ceas = threading.Thread(target=ecranul_mereu, args=(gata, (semn or {}).get('versiune') or img or '',
			0 if (semn or {}).get('predare') else ECRAN_DUPA_S), daemon=True)
		ceas.start()
	except Exception as e:
		jurnal('ceasul imaginii: %s' % e)
	try:
		return _termina_lucrul(optiuni, randuri, arh, semn, ramase, inst, img)
	finally:
		if ceas is not None:
			gata.set()
			# un desen inceput se lasa sa termine (cateva secunde), ca sa nu ajunga peste ecranul enigma2
			ceas.join(10)


def _termina_lucrul(optiuni, randuri, arh, semn, ramase, inst, img):
	t = 0
	while opkg_ocupat() and t < ASTEPTARE_LACAT_S:
		if t == 0:
			jurnal('alt opkg ruleaza; astept sa termine')
		time.sleep(5)
		t += 5
	if opkg_ocupat():
		jurnal('alt opkg ruleaza de %d s; nu ating nimic acum' % t)
		return 0
	detasat = detaseaza_partea_doua()
	try:
		return _termina_opkg(optiuni, randuri, arh, semn, ramase, inst, img)
	finally:
		if detasat:
			reataseaza_partea_doua()


def _termina_opkg(optiuni, randuri, arh, semn, ramase, inst, img):
	semn = dict(semn or {})
	versiune = semn.get('versiune') or img
	inainte = inst
	ruleaza_opkg(['configure'])
	inst = instalate(optiuni)
	surse, greseli = surse_verificate(optiuni)
	for g in greseli:
		jurnal(g)
	intrari = intrari_verificate(surse)
	dupa_suma = {}
	for x in intrari:
		dupa_suma.setdefault(x['sha256'], x)
	verificate = []
	for cale in ramase:
		try:
			suma, _n = sha256(cale)
		except (IOError, OSError):
			continue
		x = dupa_suma.get(suma)
		if x is None:
			jurnal('%s nu e in listele semnate; nu se foloseste' % os.path.basename(cale))
		else:
			verificate.append((cale, x))
	tinta = tinte(semn, verificate, inst, img, intrari, neterminate_imagine(optiuni))
	toate = dict((x['nume'], x['versiune']) for x in intrari if (semn.get('toate') or {}).get(x['nume']) == x['versiune'])
	for n, v in toate.items():
		tinta.setdefault(n, v)
	lipsa = nesatisfacute(tinta, inst)
	if not lipsa and principal_coerent(inst, img):
		if nesatisfacute(tinta, inainte) or not principal_coerent(inainte, img):
			return _gata(semn, versiune, tinta, 'opkg configure')
		# nimic de terminat (opkg a apucat sa iasa singur, sau pachetele ramase nu sunt in listele semnate): numai curatenie
		jurnal('nimic de terminat; semnul si pachetele ramase se scot')
		sterge(c(SEMN))
		for cale in pachete_ramase():
			sterge(cale)
		return 0
	if not lipsa:
		# imaginea si status-ul nu se potrivesc, dar listele semnate nu au pachetul principal cu versiunea imaginii
		jurnal('listele semnate nu au %s %s; nu se poate termina aici' % (PACHET_PRINCIPAL, img))
		semn['renuntat'] = 1
		scrie_semnul(semn)
		return 0
	fisiere, nume = [], []
	for n in lipsa:
		cale = next((cl for cl, x in verificate if x['nume'] == n and x['versiune'] == tinta[n]), None)
		if cale:
			fisiere.append(cale)
		elif any(x['nume'] == n and x['versiune'] == tinta[n] for x in intrari):
			nume.append(n)
		else:
			jurnal('%s %s nu e in listele semnate' % (n, tinta[n]))
	if not fisiere and not nume:
		semn.update({'renuntat': 1, 'pachete': tinta})
		scrie_semnul(semn)
		scrie_rezultat('esuata', versiune, 'pachetele nu sunt in listele semnate', lipsa)
		return 0
	try:
		conf = configurare_proprie(randuri, arh, surse)
	except (IOError, OSError) as e:
		jurnal('configurarea opkg nu se poate scrie: %s' % e)
		return 0
	if nume:
		asteapta_reteaua()
	ignorate = ['--add-ignore-recommends=%s' % n for n in semn.get('ignorate') or () if _NUME.match(u'%s' % n)]
	cale_a = dict((x['nume'], cl) for cl, x in verificate if x['versiune'] == tinta.get(x['nume']))
	# a cut update that cannot fetch anything leaves the start to go on at once, as before. One handed over tries for a moment: nothing
	# has changed yet, so the interface can come back. Only an update already half way is worth the long wait.
	a_lucrat, asteptare, ucis = False, min(30, FARA_PAS_S) if semn.get('predare') else 0, 0
	nu_ma_omori()
	goale = dict((cale, ora) for cale, ora in setari_goale(optiuni).items() if ora < float(semn.get('ora') or 0))		# emptied by the user
	if nume and not toate:
		toate = tranzactia(['-f', conf, 'install', '--force-overwrite'] + ignorate + [cale_a.get(n, n) for n in lipsa if n in cale_a or n in nume], intrari)
		if toate:
			semn['toate'] = toate
			scrie_semnul(semn)
	_mers.pas, _mers.total = time.monotonic(), len(toate or lipsa)
	if semn.get('cazuta'):
		_mers.limita = min(60, FARA_PAS_S)
	_mers.dinainte = _mers.total - len(nesatisfacute(toate or dict((n, tinta[n]) for n in lipsa), inst))
	paznic = _tine_programul() if semn.get('predare') else None
	era_semn = os.path.exists(c(SEMN))
	try:
		while True:
			inainte_de, cod = inst, 0
			for grup, optiuni_grup in _grupe(lipsa, tinta, inst):
				argumente = optiuni_grup + ignorate + [cale_a.get(n, n) for n in grup if n in cale_a or n in nume]
				if argumente == optiuni_grup + ignorate:
					continue
				cod_grup, lucrat = ruleaza_opkg(['-f', conf, 'install'] + argumente, grup if '--force-reinstall' in optiuni_grup else ())
				if cod_grup > 0 and not _nedescarcat[0]:
					coborari = coborari_straine(_coborari_cerute, intrari, inst, arh)
					if coborari:
						jurnal('reiau o data cu versiunile semnate ale pachetelor straine: %s' %
							', '.join(n for n, _v in coborari))
						cod_grup, lucrat_din_nou = ruleaza_opkg(['-f', conf, 'install', '--force-downgrade'] + argumente +
							['%s=%s' % (n, v) for n, v in coborari], grup if '--force-reinstall' in optiuni_grup else ())
						lucrat = lucrat or lucrat_din_nou
				a_lucrat, cod = a_lucrat or lucrat, cod_grup or cod
				if _nedescarcat[0]:
					break
			inst = instalate(optiuni)
			if _nedescarcat[0]:
				for n, v in toate.items():
					if n not in tinta:
						tinta[n] = v
						nume.append(n)
			lipsa = nesatisfacute(tinta, inst)
			if lipsa and (cod < 0 or cod == 137) and ucis < MAX_UCIS and not _mers.fara_loc and (not era_semn or os.path.exists(c(SEMN))):
				# opkg ended by a signal while this program lives: the kernel took it for memory (.132, 23.12.2026). The files of the
				# interface may be half written and the opkg status still says the old version, so the interface must not start now
				ucis += 1
				jurnal('opkg a fost oprit de un semnal (cod %d); iau instalarea de la capat, a %d-a oara' % (cod, ucis + 1))
				elibereaza_memoria()
				_mers.de_la_capat()
				continue
			# the network: every package that did arrive counts as a step forward, and the wait starts again
			if not lipsa or not _nedescarcat[0] or _mers.oprit:
				break
			if inst != inainte_de:
				_mers.pas, asteptare = time.monotonic(), FARA_PAS_S
			if time.monotonic() - _mers.pas >= asteptare or time.monotonic() - _mers.inceput >= TOTAL_S:
				break
			jurnal('un pachet nu s-a putut descarca; continui cand merge reteaua (%d ramase)' % len(lipsa))
			time.sleep(RELUARE_S)
			asteapta_reteaua()
	finally:
		if paznic is not None:
			paznic()
	if lipsa and all((inst.get(n) or ('', False))[0] == tinta[n] for n in lipsa):
		# pachetele au versiunea ceruta, dar au ramas dezarhivate (configurarea unui pachet a cazut): inca o configurare
		ruleaza_opkg(['configure'])
		inst = instalate(optiuni)
		lipsa = nesatisfacute(tinta, inst)
	setari_goale(optiuni, goale)
	img = versiunea_imaginii() or img      # an update handed over starts with the old one on the disk
	jurnal('instalare la pornire: cod %s, ramase %s' % (cod, lipsa))
	if not lipsa and principal_coerent(inst, img):
		return _gata(semn, versiune, tinta, 'opkg install')
	if era_semn and (_mers.fara_loc or not os.path.exists(c(SEMN))):
		# the script of a package took the mark away and stopped opkg (hdsatelit-watchdog, too little room on the internal memory): it is
		# not tried again at every start; its reason is in the log above
		jurnal('un pachet a oprit actualizarea si a scos semnul; nu mai incerc')
		sterge(c(SEMN))
		scrie_rezultat('esuata', versiune, _mers.fara_loc or 'oprita de un pachet', lipsa)		# "loc": said by HdsPredare
		return 0
	# se numara orice incercare in care opkg a ajuns la pachete sau a iesit cu 0 fara sa le schimbe (libsolv tine un
	# pachet pe loc: se va intampla la fel data viitoare); nu se numara o descarcare cazuta (retea, ceas)
	cazuta = _nedescarcat[0]
	refuzat = _refuzat[0] if cod and not a_lucrat and not cazuta else ''
	if (a_lucrat or cod == 0 or refuzat) and not cazuta:
		semn['incercari'] = int(semn.get('incercari') or 0) + 1
		if refuzat:
			jurnal('opkg a refuzat pachetele (cod %s): %s' % (cod, refuzat))
	else:
		# descarcarea a cazut: rularea urmatoare a lui enigma2.sh (dupa caderea interfetei) mai incearca o data
		scrie_pe_pornire(_descarcari_inainte + 1, pe_pornire('omorari'))
		if _descarcari_inainte + 1 < MAX_DESCARCARI_PE_PORNIRE:
			jurnal('%s; incerc din nou la urmatoarea pornire a interfetei' % ('descarcarea a cazut' if cazuta else 'opkg nu a ajuns la pachete (cod %s)' % cod))
	semn['pachete'] = tinta
	if cazuta:
		# the same slow server at every start of the interface: the long wait only once, then a minute for the first package
		semn['cazuta'] = 1
	if int(semn.get('incercari') or 0) >= MAX_INCERCARI:
		semn['renuntat'] = 1
		jurnal('actualizarea nu s-a putut termina dupa %d incercari; nu mai incerc' % MAX_INCERCARI)
	scrie_semnul(semn)
	detaliu = 'pachetele nu s-au descarcat' if cazuta else 'opkg a refuzat pachetele (cod %s)' % cod if refuzat else 'cod %s' % cod
	if cazuta and semn.get('predare') and _mers.total:
		detaliu = 'retea %d/%d' % (_mers.total - len(nesatisfacute(toate, inst)), _mers.total)      # said by HdsPredare: it goes on later
	scrie_rezultat('esuata', versiune, detaliu, lipsa)
	return 0


def _grupe(lipsa, tinta, inst):
	"""[(names, options)]: with --force-reinstall opkg fetches every package named in the command before the first one, so the ones it
	is needed for go each in a command of its own (WGET keeps it), first: they are the ones broken now."""
	stricate = [n for n in lipsa if (inst.get(n) or ('', False))[0] == tinta[n]]
	return [(g, _optiuni_reinstalare(g, tinta, inst)) for g in [[n] for n in stricate] + [[n for n in lipsa if n not in stricate]] if g]


def _tine_programul():
	"""An update handed over from the menu replaces this file too, maybe with one that keeps every package in RAM: after a power cut
	the next start has to find this one. -> the function that puts the file of the package back at the end."""
	import threading
	try:
		with open(os.path.abspath(__file__), 'rb') as f:
			al_meu = f.read()
	except (IOError, OSError):
		return lambda: None
	cale, gata, al_pachetului = c(_PROGRAM), threading.Event(), [None]

	def scrie(date):
		with open(cale + '.hds-nou', 'wb') as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(cale + '.hds-nou', 0o755)
		os.replace(cale + '.hds-nou', cale)

	def priveste():
		while not gata.wait(1):
			try:
				with open(cale, 'rb') as f:
					acum = f.read()
				# a file still being written by opkg ends without its last lines: it is looked at again
				if acum != al_meu and b'sys.exit(' in acum[-400:]:
					al_pachetului[0] = acum
					if b'HDS_PASTREAZA' not in acum:
						scrie(al_meu)
			except (IOError, OSError):
				pass
	fir = threading.Thread(target=priveste, daemon=True)
	fir.start()

	def la_sfarsit():
		gata.set()
		fir.join(10)
		if al_pachetului[0] is not None:
			try:
				scrie(al_pachetului[0])
			except (IOError, OSError) as e:
				jurnal('programul pachetului nu s-a pus la loc: %s' % e)
	return la_sfarsit


def _gata(semn, versiune, tinta, cum):
	jurnal('actualizarea %s s-a terminat la pornire (%s): %s' % (versiune or '?', cum,
		' '.join('%s %s' % kv for kv in sorted(tinta.items())) or PACHET_PRINCIPAL))
	sterge(c(SEMN))
	for cale in pachete_ramase():
		sterge(cale)
	if semn.get('predare'):
		# handed over from the menu nothing was cut, so nothing to tell: "What's new" opens by itself. Also not the stop of a start before
		sterge(c(REZULTAT))
	else:
		scrie_rezultat('terminata', versiune, cum)
	if semn.get('receptor'):
		# handed over with a new board driver or kernel module: the interface must not start over the old one
		jurnal('driverul placii e nou: repornesc receptorul')
		os.sync() if hasattr(os, 'sync') else None
		try:
			if subprocess.call(REPORNIRE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
				time.sleep(float(os.environ.get('HDS_AI_REPORNIRE_S', '120')))
		except OSError as e:
			jurnal('repornirea nu a pornit: %s' % e)
	return 0


# ---------------------------------------------------------------- pachetele pornirii (0.7.5, CTU)

def al_pornirii(nume):
	return nume in PACHETE_PORNIRE or nume.startswith(PREFIXE_PORNIRE)


def _lista(nume):
	try:
		with open(c('%s/%s.list' % (INFO, nume)), 'r', encoding='utf-8', errors='replace') as f:
			return [r.strip() for r in f if r.strip().startswith('/')]
	except (IOError, OSError):
		return []


def straini_peste_pornire(optiuni, inst):
	"""{pachet strain: ce atinge} pentru pachetele instalate care nu sunt ale pornirii, dar le inlocuiesc (Replaces, Provides,
	Conflicts) sau au fisiere ale lor (dupa listele din INFO; un fisier luat cu --force-overwrite trece in lista celui nou)"""
	rez = {}
	for s in strofe(c(optiuni.get('status_file', STATUS_IMPLICIT))):
		nume = s.get('package', '')
		if not nume or al_pornirii(nume):
			continue
		for camp in ('replaces', 'provides', 'conflicts'):
			for parte in s.get(camp, '').replace('|', ',').split(','):
				n = parte.strip().split(' ', 1)[0].split('(', 1)[0]
				if n and al_pornirii(n):
					rez.setdefault(nume, n)
	ale_lor = set()
	for n in inst:
		if al_pornirii(n):
			ale_lor.update(_lista(n))
	# un fisier de-al lor luat de alt pachet nu mai e in lista lor: se cauta dosarele lor in listele celorlalte pachete
	dosare = set(os.path.dirname(f) for f in ale_lor if '/site-packages/' in f)
	for n in sorted(inst):
		if al_pornirii(n) or n in rez:
			continue
		for f in _lista(n):
			if f in ale_lor or os.path.dirname(f) in dosare:
				rez[n] = f
				break
	return rez


def scrie_rezultat_pornire(stare, versiune, straine, ramase=()):
	try:
		scrie_atomic(c(REZULTAT), 'stare=%s\nversiune=%s\nramase=%s\nstraine=%s\ndetaliu=%s\nora=%d\n' % (stare, versiune,
			' '.join(ramase), ' '.join(sorted(straine))[:300], 'pachetele pornirii', int(time.time())), sincron=False)
	except (IOError, OSError) as e:
		jurnal('rezultatul nu se poate scrie: %s' % e)


def pachete_pornire():
	"""Pune la loc pachetele pornirii din listele semnate (vezi antetul); o data pe pornirea receptorului"""
	if os.path.exists(c(PE_PORNIRE_BAZA)):
		return 0
	try:
		scrie_atomic(c(PE_PORNIRE_BAZA), '%d\n' % int(time.time()), sincron=False)
	except (IOError, OSError):
		pass
	optiuni, randuri, arh = configurarea()
	inst = instalate(optiuni)
	img = versiunea_imaginii()
	jurnal('interfata cade la pornire in importurile de baza (twisted, attr): pun la loc pachetele Python ale imaginii')
	afisaj('PY3')
	straine = straini_peste_pornire(optiuni, inst)
	for n, ce in sorted(straine.items()):
		jurnal('pachet strain peste pachetele pornirii: %s (%s); nu-l sterg' % (n, ce))
	t = 0
	while opkg_ocupat() and t < ASTEPTARE_LACAT_S:
		time.sleep(5)
		t += 5
	if opkg_ocupat():
		jurnal('alt opkg ruleaza de %d s; nu ating nimic acum' % t)
		return 0
	surse, greseli = surse_verificate(optiuni)
	for g in greseli:
		jurnal(g)
	feed = {}
	for x in intrari_verificate(surse):
		if al_pornirii(x['nume']) and (x['nume'] not in feed or compara_versiuni(x['versiune'], feed[x['nume']]) > 0):
			feed[x['nume']] = x['versiune']
	tinta = dict((n, feed[n]) for n in feed if n in inst or n in PORNIRE_NEAPARAT)
	if not tinta:
		jurnal('listele semnate nu au pachetele pornirii; nu se pot pune la loc aici')
		scrie_rezultat_pornire('pornire-nereparata', img, straine)
		return 0
	optiuni_opkg = ['--force-reinstall', '--force-overwrite']
	if any(n in inst and inst[n][0] and compara_versiuni(inst[n][0], v) > 0 for n, v in tinta.items()):
		optiuni_opkg.append('--force-downgrade')
	try:
		conf = configurare_proprie(randuri, arh, surse)
	except (IOError, OSError) as e:
		jurnal('configurarea opkg nu se poate scrie: %s' % e)
		return 0
	asteapta_reteaua()
	detasat = detaseaza_partea_doua()
	try:
		cod, _a_lucrat = ruleaza_opkg(['-f', conf, 'install'] + optiuni_opkg + sorted(tinta))
		inst = instalate(optiuni)
		lipsa = nesatisfacute(tinta, inst)
		if lipsa and all((inst.get(n) or ('', False))[0] == tinta[n] for n in lipsa):
			ruleaza_opkg(['configure'])
			inst = instalate(optiuni)
			lipsa = nesatisfacute(tinta, inst)
	finally:
		if detasat:
			reataseaza_partea_doua()
		goleste_lucrul()
	jurnal('pachetele pornirii: cod %s, ramase %s' % (cod, lipsa))
	scrie_rezultat_pornire('pornire-nereparata' if lipsa else 'pornire-reparata', img, straine, lipsa)
	return 0


def verifica_pyc():
	"""Reface compilate trunchiate inaintea importurilor interfetei, fara importarea lor."""
	import importlib.util
	import marshal
	import py_compile
	import shutil
	import types
	marcaj = c('/var/lib/hdsatelit/pyc-verificate.json')
	incercat = c('/tmp/hds-pyc-verificate')
	if os.path.exists(incercat) or opkg_ocupat():
		return 0
	status = c('/var/lib/opkg/status')
	try:
		s = os.stat(status)
		semn = [sys.version, versiunea_imaginii(), s.st_mtime_ns, s.st_size]
	except OSError:
		semn = None
	try:
		with open(marcaj) as f:
			if semn is not None and json.load(f) == semn:
				return 0
	except (OSError, ValueError):
		pass
	scrie_atomic(incercat, '1\n', sincron=False)
	baze = [c('/usr/lib/python%d.%d' % sys.version_info[:2]), c('/usr/lib/enigma2/python')]
	gresite, refacute = [], 0
	for baza in baze:
		for dosar, subdosare, fisiere in os.walk(baza, followlinks=False):
			subdosare.sort()
			for nume in sorted(fisiere):
				if not nume.endswith('.pyc'):
					continue
				cale = os.path.join(dosar, nume)
				if os.path.islink(cale):
					continue
				inainte = None
				try:
					inainte = os.stat(cale)
					with open(cale, 'rb') as f:
						cap = f.read(16)
						if len(cap) < 4:
							raise ValueError('antet incomplet')
						# Bytecode de alt ABI apartine recuperarii pluginurilor, nu acestei reparatii.
						if cap[:4] != importlib.util.MAGIC_NUMBER:
							continue
						if len(cap) != 16 or not isinstance(marshal.load(f), types.CodeType):
							raise ValueError('compilat incomplet')
					continue
				except (OSError, EOFError, ValueError, TypeError):
					pass
				try:
					if inainte is None:
						raise OSError('compilatul nu se poate citi')
					sursa = importlib.util.source_from_cache(cale) if os.path.basename(dosar) == '__pycache__' else cale[:-1]
					if not os.path.isfile(sursa) or os.path.islink(sursa):
						raise OSError('sursa lipsa')
					sursa_inainte = os.stat(sursa)
					temporar = cale + '.hds-refacere-%d' % os.getpid()
					try:
						shutil.copy2(cale, cale + '.hds-inainte-refacere')
						optim = 2 if '.opt-2.' in nume else (1 if '.opt-1.' in nume or os.path.basename(dosar) != '__pycache__' else 0)
						py_compile.compile(sursa, cfile=temporar, doraise=True, optimize=optim)
						def identitate(s):
							return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns
						if opkg_ocupat() or identitate(os.stat(cale)) != identitate(inainte) or identitate(os.stat(sursa)) != identitate(sursa_inainte):
							sterge(incercat)
							return 0
						os.chmod(temporar, os.stat(cale).st_mode & 0o777)
						os.replace(temporar, cale)
					finally:
						if os.path.exists(temporar):
							os.unlink(temporar)
					refacute += 1
				except (OSError, ValueError, py_compile.PyCompileError):
					gresite.append(cale)
	jurnal('compilate Python: refacute %d, nerefacut %d' % (refacute, len(gresite)))
	if gresite:
		# Lantul existent reface pachetele de baza, inclusiv cryptography, din feedul verificat.
		# Nu schimbam regulile lui si nu importam cryptography in acest proces.
		baza_gresita = False
		for cale in gresite:
			jurnal('compilat nerefacut: %s' % cale)
			if '/site-packages/cryptography/' in cale.replace(os.sep, '/'):
				baza_gresita = True
		if baza_gresita:
			pachete_pornire()
		return 0
	if semn is not None:
		s = os.stat(status)
		if not opkg_ocupat() and semn == [sys.version, versiunea_imaginii(), s.st_mtime_ns, s.st_size]:
			os.makedirs(os.path.dirname(marcaj), exist_ok=True)
			scrie_atomic(marcaj, json.dumps(semn))
	return 0


def main(argv):
	if argv[1:2] == ['verifica-pyc']:
		try:
			return verifica_pyc() or 0
		except Exception as e:
			jurnal('compilatele Python nu au putut fi verificate: %r' % (e,))
			return 0
	if argv[1:2] == ['pachete-pornire']:
		try:
			return pachete_pornire() or 0
		except Exception as e:  # pornirea interfetei nu depinde de acest program
			jurnal('eroare neprevazuta (pachetele pornirii): %r' % (e,))
			return 0
	if argv[1:2] != ['pornire']:
		sys.stderr.write('folosire: hds-actualizare-intrerupta.py pornire | pachete-pornire\n')
		return 0
	try:
		return pornire() or 0
	except Exception as e:  # pornirea interfetei nu depinde de acest program
		jurnal('eroare neprevazuta: %r' % (e,))
		return 0
	finally:
		try:
			module = optionalPlugins()
			if module is not None:
				module.apply(RADACINA or '/')
		except Exception as error:
			jurnal('optional plugin choices: %s' % error)


if __name__ == '__main__':
	sys.exit(main(sys.argv))
