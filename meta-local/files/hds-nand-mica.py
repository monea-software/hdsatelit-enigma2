#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""DM500HD varianta B (DHB0412A, 04.12.2026; Eduard 20:25): tot sistemul in NAND-ul de 64 MB.

Partitia root (mtd3, 60 MiB) ramane JFFS2, cum o stie incarcatorul Dream si cum o scrie buildimage, iar in ea stau:
  /sbin/init (files/hds-pornire-nand), busybox si bibliotecile lui, /hds/sistem.sqsh (radacina imaginii ca squashfs xz,
  numai citire) si /hds/scriibil (stratul scriibil: setarile, listele de canale, pluginurile si limbile luate din feed).
La pornire, hds-pornire-nand monteaza squashfs-ul prin loop, il uneste cu stratul scriibil (unionfs din nucleul Dream)
si intra in sistem cu pivot_root.

Unealta e folosita LA FEL de reteta (classes/hds-nand-mica.bbclass) si de proba de pe PC
(teste/test_dhb0412a_dm500hd_nand_080.py), deci proba ruleaza exact codul constructiei:
  scoate RADACINA LISTA            pastreaza numai inchiderea dependintelor radacinilor din LISTA (files/
                                   hds-nand-mica-dm500hd.txt) si scoate restul ca `opkg remove --force-depends`: fisierele,
                                   metadatele opkg, alternativele ramase fara tinta, legaturile rc rupte
  fisiere RADACINA LISTA           taie fisierele din randurile „fisier” ale LISTEI (NFV1112A: hwdb.bin si hwdb.d, typelib-urile
                                   glib, alsa ucm, pydoc_data); o cale fara potrivire opreste constructia
  tine RADACINA                    pachetele imaginii tinute pe loc in status (hold), dupa curatenia OE
  importuri RADACINA [LISTA]       paza: modulele Python incarcate la pornirea enigma2 (si scripturile .py pornite dupa
                                   cale) gasesc in radacina tot ce importa; un import lipsa = enigma2 nu porneste
  pyc RADACINA                     (cu python3 -X no_debug_ranges de aceeasi versiune) reface .pyc-urile enigma2 din .py,
                                   fara tabelele de coloane: -3,6 MiB in squashfs
  compacteaza RADACINA             (cu Python-ul de aceeasi versiune) DNM1312A: cataloagele .mo fara intrarile identice si toate
                                   .pyc-urile din usr/lib fara coloane in tabela de pozitii; purtarea ramane aceeasi
  fara-py RADACINA [LISTA]         (cu acelasi Python) inlocuieste sursa .py de langa .pyc (enigma2) cu un cap de 8 randuri
                                   care ruleaza .pyc-ul (CAP_PY), ca incarcarea dupa cale si scripturile sa mearga
  etapa RADACINA ETAPA ...         face continutul partitiei root: busybox + biblioteci + init + hds/sistem.sqsh
  jffs2 DOSAR IESIRE               mkfs.jffs2 cu optiunile BSP Dreambox (image_types_nfi): zlib, size, -e 16KiB -n -l
  poarta ROOT.JFFS2 SQSH           radacina JFFS2 sub limita de 52 MiB din 60 (rezerva pentru stratul scriibil)
  root RADACINA ETAPA IESIRE ...   etapa + jffs2 + poarta, cu blocul squashfs cel mai mic care incape (256, 512, 1024 KiB)
Ordinea in reteta: scoate, importuri, pyc, fara-py (in ROOTFS_POSTPROCESS), apoi root (in IMAGE_CMD).
Fiecare comanda scrie un raport JSON (--raport) si iese cu 1 la orice abatere.
"""
import argparse
import ast
import fnmatch
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys

M = 1024 * 1024
# partitia root DM500HD v1: 0x3c00000 = 60 MiB; imaginea nu trece de 52 MiB, ca sa ramana ~8 MiB scriibili
# (setari, liste, limbi si pluginuri din feed), plus blocurile de rezerva ale JFFS2 si blocurile rele
LIMITA_ROOT = 52 * M
PARTITIE_ROOT = 0x3c00000
# stratul scriibil sub care imaginea nu mai are rost (setarile, listele de canale si o limba)
SCRIIBIL_MINIM = 4 * M
# ce cheama files/hds-pornire-nand prin busybox (partitia JFFS2 n-are alte programe)
APLETE_PORNIRE = ('sh', 'mount', 'grep', 'mkdir', 'rm', 'sync', 'sleep', 'ifconfig', 'udhcpc', 'pivot_root', 'chroot')

PYVER = 'python3.14'
# module care nu sunt fisiere: incluse in libpython (lista Python 3.14 de pe PC, aceeasi versiune) si enigma (SWIG,
# legat in programul enigma2)
MODULE_INCLUSE = set(sys.builtin_module_names) | {
	'enigma', '_enigma', 'sys', 'builtins', 'marshal', 'posix', '_imp', '_thread', '_warnings', '_weakref', '_io',
	'_frozen_importlib', '_frozen_importlib_external', 'time', 'errno', 'gc', 'itertools', 'atexit', '_abc',
	'_codecs', '_collections', '_functools', '_operator', '_signal', '_sre', '_stat', '_string', '_symtable',
	'_tracemalloc', 'faulthandler', 'pwd', 'zipimport', '_tokenize', '_typing', '_suggestions', '_types',
	# legate in programul enigma2 (mytest.py le importa inaintea lui enigma)
	'eBaseImpl', 'eConsoleImpl'}


# ---------------------------------------------------------------- lista radacinilor

def citeste_lista(cale):
	"""LISTA: randuri „radacina p1 p2 ...”, „scot p1 ...”, „importuri-ignorate m1 ...”, „pastreaza-py /cale ...”,
	„limbi toate” (CAN2112A: raman toate limbile interfetei), „fisier cale ...” (NFV1112A: fisiere taiate dupa scoaterea pachetelor, caile relative la radacina, cu * si ?);
	numele pot avea * si ?; un nume care se termina cu ? e optional (lipsa lui nu opreste)."""
	rez = {'radacina': [], 'scot': [], 'importuri-ignorate': [], 'pastreaza-py': [], 'recomandari': [], 'taiere-permisa': [],
		'fisier': [], 'limbi': []}
	with open(cale, encoding='utf-8') as f:
		for nr, rand in enumerate(f, 1):
			rand = rand.split('#', 1)[0].strip()
			if not rand:
				continue
			cheie, _, rest = rand.partition(' ')
			if cheie not in rez:
				raise ValueError('%s:%d: cheie necunoscuta %r' % (cale, nr, cheie))
			rez[cheie].extend(rest.split())
	if not rez['radacina']:
		raise ValueError('%s: nicio radacina' % cale)
	return rez


# ---------------------------------------------------------------- opkg

def dosar_opkg(rad):
	for c in ('var/lib/opkg', 'usr/lib/opkg'):
		if os.path.isfile(os.path.join(rad, c, 'status')):
			return c
	raise ValueError('radacina fara stare opkg (var/lib/opkg/status)')


def citeste_stare(rad):
	"""lista de (nume, randuri) din status, in ordine; randurile pastreaza forma exacta"""
	cale = os.path.join(rad, dosar_opkg(rad), 'status')
	stanze, cur = [], []
	with open(cale, encoding='utf-8', errors='surrogateescape') as f:
		for rand in f:
			if rand.strip() == '':
				if cur:
					stanze.append(cur)
					cur = []
				continue
			cur.append(rand.rstrip('\n'))
	if cur:
		stanze.append(cur)
	rez = []
	for s in stanze:
		nume = next((r.split(':', 1)[1].strip() for r in s if r.startswith('Package:')), None)
		if nume:
			rez.append((nume, s))
	return rez


def campuri(randuri):
	d, cheie = {}, None
	for r in randuri:
		if r[:1] in ' \t' and cheie:
			d[cheie] += ' ' + r.strip()
			continue
		if ':' in r:
			cheie, v = r.split(':', 1)
			cheie = cheie.strip()
			d[cheie] = v.strip()
	return d


def alternative(camp):
	"""„a (>= 1), b | c” -> [['a'], ['b', 'c']]"""
	rez = []
	for parte in (camp or '').split(','):
		parte = parte.strip()
		if parte:
			rez.append([re.sub(r'\s*\(.*?\)', '', a).strip() for a in parte.split('|') if a.strip()])
	return rez


def instalat(c):
	return c.get('Status', '').split()[-1:] in (['installed'], ['unpacked'], ['half-configured'])


def inchiderea(pachete, radacini, scot, recomandari=False):
	"""pachete: {nume: campuri}; intoarce (pastrate {nume: motiv}, radacini lipsa, scoase din graf). Cu recomandari, si
	Recommends (cum le instaleaza OE in imagine): altfel ies si scripturile de pornire recomandate (retea, module)."""
	furnizor = {}
	for n in sorted(pachete):
		furnizor.setdefault(n, n)
	for n in sorted(pachete):
		for alt in alternative(pachete[n].get('Provides')):
			furnizor.setdefault(alt[0], n)

	def potriviri(tipar):
		return sorted(n for n in pachete if fnmatch.fnmatchcase(n, tipar))

	scoase = set()
	for t in scot:
		scoase.update(potriviri(t.rstrip('?')))
	pastrate, lipsa, stiva = {}, [], []
	for r in radacini:
		optional = r.endswith('?')
		gasite = potriviri(r.rstrip('?'))
		if not gasite and not optional:
			lipsa.append(r)
		for g in gasite:
			if g not in scoase:
				stiva.append((g, 'radacina'))
	while stiva:
		n, motiv = stiva.pop()
		if n in pastrate or n in scoase:
			continue
		pastrate[n] = motiv
		c = pachete.get(n, {})
		cerute = alternative(c.get('Depends')) + alternative(c.get('Pre-Depends'))
		if recomandari:
			cerute += alternative(c.get('Recommends'))
		for alts in cerute:
			tinta = None
			for a in alts:
				if a in furnizor:
					tinta = furnizor[a]
					break
			if tinta and tinta not in pastrate and tinta not in scoase:
				stiva.append((tinta, n))
	return pastrate, lipsa, sorted(scoase)


def _sub(rad, cale):
	cale = cale.lstrip('/')
	p = os.path.normpath(os.path.join(rad, cale))
	if not (p == os.path.normpath(rad) or p.startswith(os.path.normpath(rad) + os.sep)):
		raise ValueError('cale in afara radacinii: %s' % cale)
	return p


def _lista_pachet(rad, dop, nume):
	cale = os.path.join(rad, dop, 'info', nume + '.list')
	rez = []
	if os.path.isfile(cale):
		with open(cale, encoding='utf-8', errors='surrogateescape') as f:
			for rand in f:
				p = rand.split('\t')[0].strip()
				if p:
					rez.append('/' + p.lstrip('/'))
	return rez


def _exista(rad, cale_abs):
	return os.path.lexists(_sub(rad, cale_abs))


def repara_alternativele(rad):
	"""update-alternatives din opkg-utils: usr/lib/opkg/alternatives/<nume> = legatura, apoi „tinta prioritate” pe rand.
	Tintele scoase pleaca din lista; legatura arata spre cea mai buna tinta ramasa sau dispare."""
	dosar = os.path.join(rad, 'usr/lib/opkg/alternatives')
	schimbate, sterse = [], []
	if not os.path.isdir(dosar):
		return schimbate, sterse
	for nume in sorted(os.listdir(dosar)):
		f = os.path.join(dosar, nume)
		with open(f, encoding='utf-8', errors='surrogateescape') as h:
			randuri = [r.rstrip('\n') for r in h if r.strip()]
		if not randuri:
			continue
		legatura, tinte = randuri[0].strip(), []
		for r in randuri[1:]:
			parti = r.split()
			if len(parti) >= 2 and _exista(rad, parti[0]):
				try:
					tinte.append((int(parti[1]), parti[0], r))
				except ValueError:
					tinte.append((0, parti[0], r))
		pl = _sub(rad, legatura)
		if not tinte:
			if os.path.islink(pl):
				os.unlink(pl)
			os.unlink(f)
			sterse.append(legatura)
			continue
		if len(tinte) != len(randuri) - 1:
			with open(f, 'w', encoding='utf-8', errors='surrogateescape') as h:
				h.write('\n'.join([legatura] + [t[2] for t in tinte]) + '\n')
		buna = sorted(tinte, key=lambda t: (-t[0], t[1]))[0][1]
		if os.path.islink(pl):
			actual = os.readlink(pl)
			tinta_actuala = actual if actual.startswith('/') else os.path.join(os.path.dirname(legatura), actual)
			if _exista(rad, tinta_actuala):
				continue
			os.unlink(pl)
		elif os.path.lexists(pl):
			continue
		os.makedirs(os.path.dirname(pl), exist_ok=True)
		os.symlink(buna, pl)
		schimbate.append('%s -> %s' % (legatura, buna))
	return schimbate, sterse


def stick_roots(rad, report):
	"""Use installed names, never globs or every transitive dependency."""
	path = os.path.join(rad, 'etc', 'hds-completari-automate')
	with open(path, encoding='utf-8') as stream:
		names = set(stream.read().split())
	names.update(report['scoase_din_graf'])
	data = ' '.join(sorted(names)) + '\n'
	# Same parser limits as Components/HdsCompletariAutomate.pachete.
	if len(names) > 256 or len(data) > 16384 or any(not re.fullmatch('[a-z0-9][a-z0-9+.-]*', n) for n in names):
		raise ValueError('invalid automatic package list')
	with open(path, 'w', encoding='utf-8') as stream:
		stream.write(data)


def scoate(rad, lista, stick=False):
	l = citeste_lista(lista)
	dop = dosar_opkg(rad)
	stare = citeste_stare(rad)
	pachete = {n: campuri(s) for n, s in stare if instalat(campuri(s))}
	# @imagine = pachetele cerute de imagine insasi (IMAGE_INSTALL si trasaturile: fara Auto-Installed in status), ca un
	# pachet nou pus in IMAGE_INSTALL sa ramana fara schimbarea listei
	radacini = []
	for r in l['radacina']:
		if r == '@imagine':
			radacini += sorted(n for n, c in pachete.items() if c.get('Auto-Installed', '').lower() != 'yes')
		else:
			radacini.append(r)
	# HdsAplicatiiStick.numaiIntern rejects the entire plan if even one
	# dependency needs early kernel or firmware files.
	if stick:
		# Keep the two built-in language packs on every compact variant; "limbi toate" in the list keeps every language
		# (a user without a stick must read the menu in his own language).
		if 'toate' not in l['limbi']:
			l['scot'].extend(n for n in pachete if n.startswith('enigma2-hdsatelit-po-')
				and n not in ('enigma2-hdsatelit-po-ro', 'enigma2-hdsatelit-po-en'))
		radacini.extend(n for n in pachete if n.startswith(('kernel-module-', 'firmware-', 'linux-firmware',
			'softcam-', 'enigma2-plugin-softcams-', 'pcsc-', 'oscam', 'ncam')))
	pastrate, lipsa, scoase_din_graf = inchiderea(pachete, radacini, l['scot'], 'da' in l['recomandari'])
	if lipsa:
		raise ValueError('radacini lipsa din imagine: ' + ' '.join(lipsa))
	# dependintele tari (Depends, Pre-Depends) ale pachetelor ramase care raman fara pachet: numai la pachetele lasate
	# dinadins in lista (taiere-permisa: meta-pachetele si enigma2, ale caror biblioteci Python le pazeste `importuri`);
	# orice alt pachet ramas fara o dependinta ar putea sa nu mai mearga, deci constructia se opreste
	furnizor = {}
	for n in sorted(pachete):
		furnizor.setdefault(n, n)
	for n in sorted(pachete):
		for alt in alternative(pachete[n].get('Provides')):
			furnizor.setdefault(alt[0], n)
	taiate = []
	for n in sorted(pastrate):
		c = pachete.get(n, {})
		for alts in alternative(c.get('Depends')) + alternative(c.get('Pre-Depends')):
			tinte = [furnizor[a] for a in alts if a in furnizor]
			if tinte and not any(x in pastrate for x in tinte):
				taiate.append((n, alts[0]))
	nepermise = [(n, dep) for n, dep in taiate if not any(fnmatch.fnmatchcase(n, p) for p in l['taiere-permisa'])]
	if nepermise:
		raise ValueError('pachete ramase fara o dependinta taiata (de adaugat la radacina sau la taiere-permisa): ' +
			', '.join('%s -> %s' % x for x in nepermise[:40]))
	de_scos = sorted(n for n in pachete if n not in pastrate)
	# fisierele pachetelor pastrate nu se ating, chiar daca le are si un pachet scos
	ale_pastratelor = set()
	for n in pastrate:
		ale_pastratelor.update(_lista_pachet(rad, dop, n))
	octeti, fisiere, dosare = 0, 0, set()
	for n in de_scos:
		for c in _lista_pachet(rad, dop, n):
			if c in ale_pastratelor:
				continue
			p = _sub(rad, c)
			if os.path.islink(p) or os.path.isfile(p):
				if not os.path.islink(p):
					octeti += os.path.getsize(p)
				os.unlink(p)
				fisiere += 1
			elif os.path.isdir(p):
				dosare.add(p)
		info = os.path.join(rad, dop, 'info')
		for f in os.listdir(info):
			if f.startswith(n + '.') and f[len(n) + 1:] in ('control', 'list', 'md5sums', 'conffiles', 'preinst',
					'postinst', 'prerm', 'postrm'):
				os.unlink(os.path.join(info, f))
	# dosarele pachetelor scoase, de la cele mai adanci, numai daca au ramas goale
	for p in sorted(dosare, key=lambda x: -x.count(os.sep)):
		try:
			os.rmdir(p)
		except OSError:
			pass
	with open(os.path.join(rad, dop, 'status'), 'w', encoding='utf-8', errors='surrogateescape') as f:
		f.write('\n\n'.join('\n'.join(s) for n, s in stare if n not in de_scos) + '\n')
	schimbate, sterse = repara_alternativele(rad)
	rupte = []
	for d in sorted(os.listdir(os.path.join(rad, 'etc'))) if os.path.isdir(os.path.join(rad, 'etc')) else []:
		if re.match(r'^rc[0-6S]\.d$', d):
			for f in sorted(os.listdir(os.path.join(rad, 'etc', d))):
				p = os.path.join(rad, 'etc', d, f)
				if os.path.islink(p):
					t = os.readlink(p)
					t_abs = t if t.startswith('/') else os.path.join('/etc', d, t)
					if not _exista(rad, t_abs):
						os.unlink(p)
						rupte.append('/etc/%s/%s' % (d, f))
	return {'pastrate': len(pastrate), 'scoase': len(de_scos), 'octeti_scosi': octeti, 'fisiere_scoase': fisiere,
		'scoase_din_graf': scoase_din_graf, 'dependinte_taiate': ['%s -> %s' % x for x in taiate], 'alternative_schimbate': schimbate, 'alternative_sterse': sterse,
		'legaturi_rc_sterse': rupte, 'lista_pastrate': {n: pastrate[n] for n in sorted(pastrate)},
		'lista_scoase': de_scos}


def fisiere(rad, lista, cere_toate=True):
	"""NFV1112A (11.12.2026): taie fisierele din randurile „fisier” ale listei. Pentru ce nu e al unui pachet care se poate
	scoate: hwdb.bin e facut la constructie de eudev (udevadm hwdb), nu apartine niciunui pachet, iar fisierele
	bibliotecilor ramase (typelib-urile glib, alsa-ucm) nu se pot scoate cu pachetul lor fara sa taie o dependinta tare.
	Fiecare cale trebuie sa dea cel putin o potrivire (paza: o cale care nu mai exista inseamna ca imaginea s-a schimbat si
	masurarea de marime nu mai e valabila); cai absolute sau cu .. sunt refuzate."""
	import glob
	l = citeste_lista(lista)
	taiate, lipsa, octeti = {}, [], 0
	for model in l['fisier']:
		if model.startswith('/') or '..' in model.split('/'):
			raise ValueError('fisier: calea trebuie sa fie relativa la radacina, fara ..: %s' % model)
		gasite = sorted(glob.glob(os.path.join(rad, model)))
		if not gasite:
			lipsa.append(model)
			continue
		n = 0
		for p in gasite:
			if os.path.islink(p) or os.path.isfile(p):
				octeti += 0 if os.path.islink(p) else os.path.getsize(p)
				os.unlink(p)
				n += 1
			elif os.path.isdir(p):
				for d, ds, fs in os.walk(p):
					for f in fs:
						q = os.path.join(d, f)
						octeti += 0 if os.path.islink(q) else os.path.getsize(q)
						n += 1
				shutil.rmtree(p)
		taiate[model] = n
	if lipsa and cere_toate:
		raise ValueError('fisier: nicio potrivire pentru ' + ', '.join(lipsa))
	return {'taiate': taiate, 'lipsa': lipsa, 'octeti_taiati': octeti}


def tine(rad):
	"""pachetele imaginii stau in squashfs: tinute pe loc (Status: install hold installed), ca un `opkg install` din feed
	sa nu aduca singur o versiune noua a lor in stratul scriibil de ~8 MiB (vine cu .nfi-ul urmator; HdsActualizari da
	„imagine noua” pentru ele). Ruleaza dupa ce OE si-a scos pachetele (ROOTFS_POSTUNINSTALL_COMMAND); run-postinsts si
	ce nu e „install ok installed” raman cum sunt. instalate() din HdsActualizari si HdsPachete le vad tot instalate."""
	cale = os.path.join(rad, dosar_opkg(rad), 'status')
	stare = citeste_stare(rad)
	tinute, iesire = [], []
	for n, s in stare:
		if n != 'run-postinsts' and 'Status: install ok installed' in s:
			s = ['Status: install hold installed' if r == 'Status: install ok installed' else r for r in s]
			tinute.append(n)
		iesire.append('\n'.join(s))
	with open(cale, 'w', encoding='utf-8', errors='surrogateescape') as f:
		f.write('\n\n'.join(iesire) + '\n')
	return {'tinute': len(tinute), 'total': len(stare)}


# ---------------------------------------------------------------- importurile de la pornire

def _prinde_importerror(nod):
	for h in nod.handlers:
		if h.type is None:
			return True
		nume = []
		for t in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]):
			if isinstance(t, ast.Name):
				nume.append(t.id)
			elif isinstance(t, ast.Attribute):
				nume.append(t.attr)
		if set(nume) & {'ImportError', 'ModuleNotFoundError', 'Exception', 'BaseException'}:
			return True
	return False


def importuri_eager(arbore, modul, este_pachet):
	"""(obligatorii, optionale): importurile executate la incarcarea modulului (nu cele din functii); cele dintr-un try
	care prinde ImportError sunt optionale"""
	oblig, opt = set(), set()

	def baza_relativa(n):
		parti = modul.split('.')
		if not este_pachet:
			parti = parti[:-1]
		if n.level > 1:
			parti = parti[:len(parti) - (n.level - 1)]
		return '.'.join(parti + ([n.module] if n.module else []))

	def viziteaza(noduri, optional):
		for n in noduri:
			if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
				continue
			tinta = opt if optional else oblig
			if isinstance(n, ast.Import):
				for a in n.names:
					tinta.add((a.name, None))
			elif isinstance(n, ast.ImportFrom):
				baza = baza_relativa(n) if n.level else (n.module or '')
				for a in n.names:
					tinta.add((baza, a.name))
			if isinstance(n, ast.Try) or type(n).__name__ == 'TryStar':
				prinde = _prinde_importerror(n)
				viziteaza(n.body, optional or prinde)
				# `except ImportError: import varianta_veche` e rezerva: se incarca numai daca prima a cazut
				for h in n.handlers:
					viziteaza(h.body, optional or prinde)
				viziteaza(n.orelse, optional)
				viziteaza(n.finalbody, optional)
				continue
			if isinstance(n, ast.If):
				# `if False:` / TYPE_CHECKING nu se executa
				t = n.test
				if isinstance(t, ast.Name) and t.id == 'TYPE_CHECKING':
					viziteaza(n.orelse, optional)
					continue
			for camp in ('body', 'orelse', 'finalbody', 'handlers'):
				sub = getattr(n, camp, None)
				if isinstance(sub, list):
					viziteaza(sub, optional)
	viziteaza(arbore.body, False)
	return oblig, opt


def importuri_eager_pyc(cod, modul, este_pachet):
	"""STU2112A: the same answer as importuri_eager for a module kept only as bytecode (the SH4 receivers have no .py next to the
	.pyc), read from the code itself. Only a Python of the version of the receiver may run this. An import inside a try whose
	handler takes ImportError, or inside such a handler, is optional."""
	import dis
	oblig, opt = set(), set()

	def viziteaza(co):
		b = dis.Bytecode(co)
		instr = [i for i in b if i.opname not in ('CACHE', 'NOP', 'EXTENDED_ARG', 'NOT_TAKEN')]
		loc = {i.offset: n for n, i in enumerate(instr)}

		def fel(tinta):
			"""'prinde' = the handler takes ImportError, 'in-handler' = the cleanup around the body of a handler"""
			n = loc.get(tinta)
			if n is None:
				return ''
			sir = instr[n:n + 60]
			if sir[0].opname == 'COPY' and len(sir) > 1 and sir[1].opname == 'POP_EXCEPT':
				return 'in-handler'
			if sir[0].opname != 'PUSH_EXC_INFO' or len(sir) < 2:
				return ''
			if sir[1].opname == 'POP_TOP':
				return 'prinde'
			nume = set()
			for k, i in enumerate(sir):
				if i.opname == 'CHECK_EXC_MATCH':
					for j in reversed(sir[1:k]):
						if j.opname in ('LOAD_NAME', 'LOAD_GLOBAL', 'LOAD_ATTR'):
							nume.add(j.argval)
						elif j.opname != 'BUILD_TUPLE':
							break
				elif i.opname in ('RERAISE', 'WITH_EXCEPT_START'):
					break
			return 'prinde' if nume & {'ImportError', 'ModuleNotFoundError', 'Exception', 'BaseException'} else ''
		zone = [(e.start, e.end, fel(e.target)) for e in b.exception_entries]
		for n, i in enumerate(instr):
			if i.opname != 'IMPORT_NAME':
				continue
			din, nivel = instr[n - 1].argval, instr[n - 2].argval
			baza = i.argval or ''
			if nivel:
				parti = modul.split('.')
				if not este_pachet:
					parti = parti[:-1]
				if nivel > 1:
					parti = parti[:len(parti) - (nivel - 1)]
				baza = '.'.join(parti + ([baza] if baza else []))
			tinta = opt if any(s <= i.offset < e and f for s, e, f in zone) else oblig
			for nume in (din or (None,)):
				tinta.add((baza, nume))
		for c in co.co_consts:
			# class bodies run at import, functions do not (CO_OPTIMIZED)
			if hasattr(c, 'co_code') and not c.co_flags & 1:
				viziteaza(c)
	viziteaza(cod)
	return oblig, opt


def cai_python(rad):
	b = 'usr/lib/' + PYVER
	return [os.path.join(rad, x) for x in (b, b + '/lib-dynload', b + '/site-packages', 'usr/lib/enigma2/python')]


def _gaseste(cai, modul):
	"""calea fisierului sau a dosarului care da modulul a.b.c, sau None. Un prefix care e modul simplu (os.path: os
	e fisier, path e numele din el) ajunge."""
	parti = modul.split('.')
	if len(parti) > 1:
		for i in range(1, len(parti)):
			p = _gaseste(cai, '.'.join(parti[:i]))
			if p and not os.path.isdir(p):
				return p
	for baza in cai:
		d = baza
		bun = True
		for p in parti[:-1]:
			d = os.path.join(d, p)
			if not os.path.isdir(d):
				bun = False
				break
		if not bun:
			continue
		ultim = os.path.join(d, parti[-1])
		# un dosar gol (ramas dupa un pachet scos) nu e pachet Python
		if os.path.isdir(ultim) and os.listdir(ultim):
			return ultim
		for suf in ('.py', '.pyc'):
			if os.path.isfile(ultim + suf):
				return ultim + suf
		if os.path.isdir(d):
			for f in os.listdir(d):
				if f.startswith(parti[-1] + '.') and f.endswith('.so') and f.count('.') >= 1:
					mijloc = f[len(parti[-1]):-3]
					if mijloc == '' or mijloc.startswith('.cpython-') or mijloc == '.abi3':
						return os.path.join(d, f)
	return None


def scripturi_pornite_dupa_cale(rad):
	"""fisierele .py pornite dupa cale din scripturi (enigma2.sh, init.d, udev, ...): raman ca sursa"""
	rez = set()
	locuri = ['etc', 'bin', 'sbin', 'usr/bin', 'usr/sbin', 'lib/udev', 'usr/lib/udev', 'usr/share/hdsatelit']
	tipar = re.compile(rb'(/(?:usr|etc|lib|bin|sbin|home|opt)/[A-Za-z0-9_./+-]+\.py)\b')
	for loc in locuri:
		baza = os.path.join(rad, loc)
		for d, ds, fs in os.walk(baza):
			for f in fs:
				p = os.path.join(d, f)
				if os.path.islink(p) or not os.path.isfile(p) or os.path.getsize(p) > 2 * M:
					continue
				try:
					with open(p, 'rb') as h:
						date = h.read()
				except OSError:
					continue
				if b'\0' in date[:4096]:
					continue
				for m in tipar.findall(date):
					rez.add(m.decode('utf-8', 'replace'))
	return sorted(rez)


def importuri(rad, lista=None):
	ignorate = set(citeste_lista(lista)['importuri-ignorate']) if lista else set()
	baza = os.path.join(rad, 'usr/lib/enigma2/python')
	if not os.path.isdir(baza):
		raise ValueError('radacina fara usr/lib/enigma2/python')
	cai = cai_python(rad)
	mod = {}
	for d, ds, fs in os.walk(baza):
		for f in fs:
			if f.endswith('.py') or (f.endswith('.pyc') and f[:-1] not in fs and os.path.basename(d) != '__pycache__'):
				c = os.path.join(d, f)
				rel = os.path.relpath(c, baza).rsplit('.', 1)[0].replace(os.sep, '.')
				nume = rel[:-9] if rel.endswith('.__init__') else rel
				mod[nume] = (c, f in ('__init__.py', '__init__.pyc'))
	start = {'mytest', 'skin', 'StartEnigma'} & set(mod)
	start |= {m for m in mod if m.startswith('Plugins.') and m.endswith('.plugin') and m.count('.') == 3}
	start |= {m for m in mod if m.startswith('Plugins.') and m.count('.') <= 2 and mod[m][1]}
	scripturi = []
	for s in scripturi_pornite_dupa_cale(rad):
		p = _sub(rad, s)
		if os.path.isfile(p):
			scripturi.append(p)
			if p.startswith(baza + os.sep):
				rel = os.path.relpath(p, baza)[:-3].replace(os.sep, '.')
				start.add(rel[:-9] if rel.endswith('.__init__') else rel)
	vazut, stiva, lipsa = set(), sorted(start), {}
	scripturi_straine = [s for s in scripturi if not s.startswith(baza + os.sep)]

	def verifica(sursa, c, este_pachet, nume_modul):
		if c.endswith('.pyc'):
			import importlib.util
			import marshal
			with open(c, 'rb') as h:
				date = h.read()
			if date[:4] != importlib.util.MAGIC_NUMBER:
				raise ValueError('%s: alt numar magic decat Python-ul de constructie %s' % (c, sys.version.split()[0]))
			oblig, _opt = importuri_eager_pyc(marshal.loads(date[16:]), nume_modul, este_pachet)
		else:
			try:
				with open(c, 'rb') as h:
					arbore = ast.parse(h.read())
			except (SyntaxError, ValueError):
				return []
			oblig, _opt = importuri_eager(arbore, nume_modul, este_pachet)
		urm = []
		for b, n in sorted(oblig, key=lambda x: (x[0], x[1] or '')):
			if not b:
				continue
			cerut = b if n is None or n == '*' else b + '.' + n
			if b.split('.')[0] in MODULE_INCLUSE or b.split('.')[0] in ignorate or cerut in ignorate:
				continue
			if b in mod or (n is not None and cerut in mod):
				urm.append(cerut if cerut in mod else b)
				continue
			if _gaseste(cai, b) is None:
				lipsa.setdefault(b, set()).add(sursa)
			# `from a import b`: b poate fi nume din a, nu modul; lipsa se socoteste numai pentru a
		return urm

	while stiva:
		m = stiva.pop()
		if m in vazut or m not in mod:
			continue
		vazut.add(m)
		p = m.split('.')
		for i in range(1, len(p)):
			y = '.'.join(p[:i])
			if y in mod and y not in vazut:
				stiva.append(y)
		c, este_pachet = mod[m]
		stiva.extend(verifica(m, c, este_pachet, m))
	for s in scripturi_straine:
		for u in verifica(os.path.relpath(s, rad).replace(os.sep, '/'), s, False, os.path.basename(s)[:-3]):
			stiva.append(u)
	while stiva:
		m = stiva.pop()
		if m in vazut or m not in mod:
			continue
		vazut.add(m)
		c, este_pachet = mod[m]
		stiva.extend(verifica(m, c, este_pachet, m))
	return {'module_enigma2': len(mod), 'la_pornire': len(vazut), 'scripturi_dupa_cale': sorted(
		os.path.relpath(s, rad).replace(os.sep, '/') for s in scripturi),
		'lipsa': {k: sorted(v)[:8] for k, v in sorted(lipsa.items())}}


# ---------------------------------------------------------------- sursa .py

def pyc_fara_coloane(rad):
	"""reface .pyc-urile care au sursa alaturi (enigma2) fara tabelele de coloane (-X no_debug_ranges): masurat pe
	sistemul Solo SE, squashfs-ul scade de la 52,2 la 48,6 MiB; urmele de eroare raman cu fisierul si randul. Ruleaza
	numai cu un Python de aceeasi versiune ca al receptorului (acelasi numar magic in .pyc)."""
	import importlib.util
	import py_compile
	if 'no_debug_ranges' not in getattr(sys, '_xoptions', {}) and not os.environ.get('PYTHONNODEBUGRANGES'):
		raise ValueError('ruleaza cu python3 -X no_debug_ranges')
	perechi, magic_rau = [], 0
	for d, ds, fs in os.walk(rad):
		for f in fs:
			if f.endswith('.py') and '__pycache__' not in d:
				p = os.path.join(d, f)
				if not os.path.islink(p) and os.path.isfile(p + 'c'):
					with open(p + 'c', 'rb') as h:
						if h.read(4) != importlib.util.MAGIC_NUMBER:
							magic_rau += 1
							continue
					perechi.append(p)
	if magic_rau:
		raise ValueError('%d .pyc au alt numar magic decat Python-ul de constructie %s' % (magic_rau, sys.version.split()[0]))
	inainte = sum(os.path.getsize(p + 'c') for p in perechi)
	for p in perechi:
		py_compile.compile(p, cfile=p + 'c', dfile='/' + os.path.relpath(p, rad).replace(os.sep, '/'), doraise=True,
			invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
	return {'pyc_refacute': len(perechi), 'octeti_inainte': inainte,
		'octeti_dupa': sum(os.path.getsize(p + 'c') for p in perechi), 'python': sys.version.split()[0]}


# Sursa .py langa .pyc (enigma2) se inlocuieste cu acest cap mic, nu se sterge: codul imaginii incarca si module dupa cale
# (importlib.util.spec_from_file_location(..., "<nume>.py"), python3 <script>.py din enigma2.sh si din releele DAB/T2,
# sys.executable <script>.py), iar fara fisierul .py acelea ar cadea. Capul ruleaza codul compilat de alaturi in
# spatiul de nume al modulului (deci __name__, __file__, __package__ si importurile relative raman ale lui). Python il
# gaseste compilat in __pycache__ (UNCHECKED_HASH, facut aici), deci nu scrie nimic in stratul scriibil.
CAP_PY = ('# HD Satelit, varianta pentru memoria interna: programul acestui fisier e in fisierul\n'
	'# compilat de alaturi (acelasi nume, .pyc); fisierul ramane ca sa mearga si pornirea si incarcarea lui dupa cale.\n'
	'import marshal as _hds_m\n'
	'with open(__file__ + "c", "rb") as _hds_f:\n'
	'\t_hds_c = _hds_m.loads(_hds_f.read()[16:])\n'
	'del _hds_m, _hds_f\n'
	'exec(_hds_c, globals())\n'
	'del _hds_c\n')


def fara_py(rad, lista=None):
	"""inlocuieste sursa .py care are .pyc alaturi (enigma2: legacy) cu CAP_PY si ii face __pycache__-ul; ruleaza cu un
	Python de aceeasi versiune ca al receptorului (numarul magic al .pyc-urilor)"""
	import importlib.util
	import py_compile
	pastreaza = set(citeste_lista(lista)['pastreaza-py']) if lista else set()
	inlocuite, octeti, pastrate, magic_rau = 0, 0, [], 0
	perechi = []
	for d, ds, fs in os.walk(rad):
		for f in fs:
			if not f.endswith('.py') or '__pycache__' in d:
				continue
			p = os.path.join(d, f)
			if os.path.islink(p) or not os.path.isfile(p + 'c'):
				continue
			cale = '/' + os.path.relpath(p, rad).replace(os.sep, '/')
			if cale in pastreaza:
				pastrate.append(cale)
				continue
			with open(p + 'c', 'rb') as h:
				if h.read(4) != importlib.util.MAGIC_NUMBER:
					magic_rau += 1
					continue
			perechi.append((p, cale))
	if magic_rau:
		raise ValueError('%d .pyc au alt numar magic decat Python-ul de constructie %s' % (magic_rau, sys.version.split()[0]))
	# MOD0512A (06.12.2026): Python-ul OE-Alliance (python3-native al constructiei si cel de pe receptor) e peticit sa tina
	# .pyc-ul langa sursa: importlib.util.cache_from_source('X.py') da 'X.pyc', nu __pycache__/. Capul compilat cu el
	# suprascria X.pyc-ul adevarat facut de pyc_fara_coloane, deci fiecare modul enigma2 se rula pe sine la nesfarsit
	# (RecursionError; poarta smoke PC a DM800SE nand-mica, 06.12 01:58). Acolo capul nu se compileaza deloc: importurile
	# iau X.pyc (UNCHECKED_HASH, fara scriere), iar `python3 X.py` compileaza capul in memorie. Pe un Python obisnuit
	# (__pycache__) capul se compileaza in __pycache__, ca pana acum. La sfarsit niciun X.pyc nu are voie sa fie capul.
	for p, cale in perechi:
		octeti += os.path.getsize(p)
		mod = stat.S_IMODE(os.stat(p).st_mode)
		with open(p, 'w', encoding='utf-8', newline='\n') as h:
			h.write(CAP_PY)
		os.chmod(p, mod)
		cf = importlib.util.cache_from_source(p)
		if os.path.normpath(cf) != os.path.normpath(p + 'c'):
			py_compile.compile(p, cfile=cf, dfile=cale, doraise=True,
				invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
		inlocuite += 1
	cap_in_pyc = [cale for p, cale in perechi if _pyc_e_cap(p + 'c')]
	if cap_in_pyc:
		raise ValueError('%d .pyc contin capul in locul codului (de pilda %s)' % (len(cap_in_pyc), cap_in_pyc[0]))
	x = os.path.join(rad, 'x.py')
	return {'py_inlocuite': inlocuite, 'octeti_sursa': octeti, 'py_pastrate': sorted(pastrate),
		'pyc_langa_sursa': os.path.normpath(importlib.util.cache_from_source(x)) == os.path.normpath(x + 'c')}


def _pyc_e_cap(cale):
	"""True daca .pyc-ul de la cale e capul CAP_PY compilat (codul lui citeste .pyc-ul de alaturi prin _hds_m)"""
	import marshal
	with open(cale, 'rb') as h:
		c = marshal.loads(h.read()[16:])
	return '_hds_m' in c.co_names and '_hds_c' in c.co_names


# ---------------------------------------------------------------- compactarea fara pierderi (DNM1312A)
# DNM1312A (13.12.2026): 0.8.1 crescuse radacina JFFS2 a DM800SE la 52,96 MiB (poarta 52). Doua micsorari care nu schimba
# nimic din ce face receptorul, masurate pe radacina esuata (squashfs xz 1 MiB): .pyc-urile fara coloane -1,76 MiB,
# cataloagele fara intrarile identice -0,54 MiB. Ruleaza in IMAGE_CMD, dupa `fisiere`, inainte de squashfs.

def _varint(v, out):
	while v >= 64:
		out.append(64 | (v & 63))
		v >>= 6
	out.append(v)


def _citeste_varint(b, i):
	r = s = 0
	while True:
		x = b[i]
		i += 1
		r |= (x & 63) << s
		s += 6
		if not x & 64:
			return r, i


def _citeste_svarint(b, i):
	v, i = _citeste_varint(b, i)
	return (-(v >> 1) if v & 1 else v >> 1), i


def linii_pozitii(tab, prima):
	"""[(unitati de cod, rand sau None)] din tabela de pozitii a unui cod Python 3.11+ (co_linetable, formatul din
	Objects/locations.md: 0-9 scurt, 10-12 un rand, 13 fara coloane, 14 lung, 15 fara pozitie)"""
	rez, rand, i = [], prima, 0
	while i < len(tab):
		x = tab[i]
		i += 1
		if not x & 0x80:
			raise ValueError('tabela de pozitii stricata')
		cod, n = (x >> 3) & 15, (x & 7) + 1
		if cod == 15:
			rez.append((n, None))
			continue
		if cod == 14:
			d, i = _citeste_svarint(tab, i)
			rand += d
			for _ in range(3):
				_, i = _citeste_varint(tab, i)
		elif cod == 13:
			d, i = _citeste_svarint(tab, i)
			rand += d
		elif cod >= 10:
			rand += cod - 10
			i += 2
		else:
			i += 1
		rez.append((n, rand))
	return rez


def tabela_fara_coloane(intrari, prima):
	"""tabela cu aceleasi randuri, fara coloane (forma 13, ca -X no_debug_ranges), unind unitatile vecine de pe acelasi rand"""
	unite = []
	for n, r in intrari:
		if unite and unite[-1][1] == r:
			unite[-1][0] += n
		else:
			unite.append([n, r])
	out, rand = bytearray(), prima
	for n, r in unite:
		while n > 0:
			k = min(n, 8)
			n -= k
			if r is None:
				out.append(0x80 | (15 << 3) | (k - 1))
			else:
				out.append(0x80 | (13 << 3) | (k - 1))
				d = r - rand
				_varint(((-d) << 1) | 1 if d < 0 else d << 1, out)
				rand = r
	return bytes(out)


def cod_fara_coloane(co):
	"""acelasi cod (instructiuni, constante, nume, docstringuri, randuri) fara coloanele din urmele erorilor; verificat
	pe fiecare cod: co_lines() identic si acelasi rand pentru fiecare instructiune"""
	import types
	consts = tuple(cod_fara_coloane(c) if isinstance(c, types.CodeType) else c for c in co.co_consts)
	nou = co.replace(co_linetable=tabela_fara_coloane(linii_pozitii(co.co_linetable, co.co_firstlineno),
		co.co_firstlineno), co_consts=consts)
	if list(nou.co_lines()) != list(co.co_lines()) or \
			[p[0] for p in nou.co_positions()] != [p[0] for p in co.co_positions()]:
		raise ValueError('randurile s-ar schimba in %s (%s)' % (co.co_name, co.co_filename))
	return nou


def pyc_compacte(rad):
	"""toate .pyc-urile din usr/lib (biblioteca Python fara sursa, site-packages, enigma2): corpul pastrat, antetul de 16
	octeti pastrat, tabela de pozitii fara coloane. Numai cu Python-ul de aceeasi versiune (acelasi numar magic): altfel
	marshal n-ar citi corect."""
	import importlib.util
	import marshal
	n = inainte = dupa = 0
	magic_rau = []
	for d, ds, fs in os.walk(os.path.join(rad, 'usr', 'lib')):
		ds.sort()
		for f in sorted(fs):
			p = os.path.join(d, f)
			if not f.endswith('.pyc') or os.path.islink(p):
				continue
			with open(p, 'rb') as h:
				date = h.read()
			if date[:4] != importlib.util.MAGIC_NUMBER:
				magic_rau.append(os.path.relpath(p, rad))
				continue
			nou = date[:16] + marshal.dumps(cod_fara_coloane(marshal.loads(date[16:])))
			inainte += len(date)
			if len(nou) < len(date):
				st = os.stat(p)
				with open(p + '.dnm', 'wb') as h:
					h.write(nou)
				os.chmod(p + '.dnm', stat.S_IMODE(st.st_mode))
				os.replace(p + '.dnm', p)
				n += 1
			dupa += min(len(nou), len(date))
	if magic_rau:
		raise ValueError('%d .pyc au alt numar magic decat Python-ul de constructie %s (de pilda %s)' % (
			len(magic_rau), sys.version.split()[0], magic_rau[0]))
	return {'pyc_compactate': n, 'octeti_inainte': inainte, 'octeti_dupa': dupa, 'python': sys.version.split()[0]}


def _mo_intrari(date):
	"""[(cheie, traducere)] in ordinea din fisier; None daca nu e un .mo simplu (revizia 0, little endian)"""
	if len(date) < 28 or struct.unpack('<I', date[:4])[0] != 0x950412de or struct.unpack('<I', date[4:8])[0] != 0:
		return None
	n, o1, o2 = struct.unpack('<3I', date[8:20])
	rez = []
	for i in range(n):
		l1, p1 = struct.unpack('<2I', date[o1 + 8 * i:o1 + 8 * i + 8])
		l2, p2 = struct.unpack('<2I', date[o2 + 8 * i:o2 + 8 * i + 8])
		rez.append((date[p1:p1 + l1], date[p2:p2 + l2]))
	return rez


def _mo_scrie(intrari):
	"""un .mo revizia 0 fara tabela de dispersie (gettext din Python si din libc cauta binar in cheile sortate)"""
	n = len(intrari)
	ok = 28 + 16 * n
	chei, val, tk, tv = bytearray(), bytearray(), [], []
	for k, v in intrari:
		tk.append(struct.pack('<2I', len(k), ok + len(chei)))
		chei += k + b'\0'
	ov = ok + len(chei)
	for k, v in intrari:
		tv.append(struct.pack('<2I', len(v), ov + len(val)))
		val += v + b'\0'
	return struct.pack('<7I', 0x950412de, 0, n, 28, 28 + 8 * n, 0, 0) + b''.join(tk) + b''.join(tv) + bytes(chei) + bytes(val)


def mo_fara_identice(cale):
	"""scoate din catalog intrarile simple a caror traducere e chiar textul (gettext da oricum textul cand nu-l gaseste:
	in ro.mo al imaginii 15.314 din 17.913, textele fiind scrise in romana). Raman antetul, formele de plural si
	contextele. Verificat: pentru fiecare cheie veche, catalogul nou da aceeasi traducere."""
	import gettext
	import io
	with open(cale, 'rb') as h:
		date = h.read()
	intrari = _mo_intrari(date)
	if intrari is None:
		return None
	pastrate = [(k, v) for k, v in intrari if not (k and k == v and b'\0' not in k and b'\x04' not in k)]
	if len(pastrate) == len(intrari):
		return 0
	nou = _mo_scrie(pastrate)
	vechi_t = gettext.GNUTranslations(io.BytesIO(date))
	nou_t = gettext.GNUTranslations(io.BytesIO(nou))
	if vechi_t._info != nou_t._info:
		raise ValueError('antetul catalogului s-ar schimba: %s' % cale)
	for k, v in vechi_t._catalog.items():
		if nou_t._catalog.get(k, k if isinstance(k, str) else None) != v:
			raise ValueError('traducerea s-ar schimba in %s: %r' % (cale, k))
	if set(nou_t._catalog) - set(vechi_t._catalog):
		raise ValueError('chei noi in %s' % cale)
	st = os.stat(cale)
	with open(cale + '.dnm', 'wb') as h:
		h.write(nou)
	os.chmod(cale + '.dnm', stat.S_IMODE(st.st_mode))
	os.replace(cale + '.dnm', cale)
	return len(date) - len(nou)


def compacteaza(rad):
	"""DNM1312A: .mo fara intrarile identice + .pyc fara coloane (fara nicio schimbare de purtare)"""
	import glob
	mo, octeti_mo = {}, 0
	# numai cataloagele enigma2, cate unul pe limba: un catalog de plugin (RadioOnline, DabTerestru) cauta in enigma2.mo ce
	# nu are, iar Tools/HdsLocaleCompat leaga in lant mai multe cataloage ale aceleiasi limbi (pt_BR -> pt); acolo o intrare
	# identica scoasa ar lasa sa treaca traducerea din catalogul urmator
	for p in sorted(glob.glob(os.path.join(rad, 'usr/share/enigma2/po/*/LC_MESSAGES/enigma2.mo'))):
		if not os.path.islink(p):
			c = mo_fara_identice(p)
			if c:
				mo[os.path.relpath(p, rad).replace(os.sep, '/')] = c
				octeti_mo += c
	rez = {'mo': mo, 'octeti_mo': octeti_mo}
	rez.update(pyc_compacte(rad))
	return rez


# ---------------------------------------------------------------- partitia root

def _elf_dinamic(cale):
	"""(interpretorul, [NEEDED]) pentru un ELF de 32 de biti little-endian (MIPS al receptorului)"""
	with open(cale, 'rb') as f:
		date = f.read()
	if date[:4] != b'\x7fELF' or date[4] != 1 or date[5] != 1:
		raise ValueError('%s nu e ELF32 LE' % cale)
	e_phoff, = struct.unpack_from('<I', date, 0x1c)
	e_phentsize, e_phnum = struct.unpack_from('<HH', date, 0x2a)
	interp, dinamic, incarcari = None, None, []
	for i in range(e_phnum):
		p_type, p_offset, p_vaddr, _pa, p_filesz, _m, _fl, _al = struct.unpack_from('<8I', date, e_phoff + i * e_phentsize)
		if p_type == 3:
			interp = date[p_offset:p_offset + p_filesz].rstrip(b'\0').decode()
		elif p_type == 2:
			dinamic = (p_offset, p_filesz)
		elif p_type == 1:
			incarcari.append((p_vaddr, p_offset, p_filesz))
	needed, strtab = [], None
	if dinamic:
		off, sz = dinamic
		intrari = []
		for j in range(0, sz, 8):
			tag, val = struct.unpack_from('<iI', date, off + j)
			if tag == 0:
				break
			intrari.append((tag, val))
		for tag, val in intrari:
			if tag == 5:
				for va, po, fs in incarcari:
					if va <= val < va + fs:
						strtab = po + (val - va)
		if strtab is not None:
			for tag, val in intrari:
				if tag == 1:
					s = date[strtab + val:date.index(b'\0', strtab + val)].decode()
					needed.append(s)
	return interp, needed


def _rezolva_in(rad, cale_abs):
	"""calea reala in radacina, urmand legaturile (absolute fata de radacina)"""
	cale = cale_abs
	for _ in range(40):
		p = _sub(rad, cale)
		if os.path.islink(p):
			t = os.readlink(p)
			cale = t if t.startswith('/') else os.path.normpath(os.path.join(os.path.dirname(cale), t))
			continue
		return cale if os.path.exists(p) else None
	return None


def _copiaza_cu_legaturi(rad, etapa, cale_abs):
	"""copiaza cale_abs din radacina in etapa, cu legaturile simbolice pe drum"""
	cale = cale_abs
	for _ in range(40):
		p = _sub(rad, cale)
		d = _sub(etapa, cale)
		os.makedirs(os.path.dirname(d), exist_ok=True)
		if os.path.islink(p):
			t = os.readlink(p)
			if not os.path.lexists(d):
				os.symlink(t, d)
			cale = t if t.startswith('/') else os.path.normpath(os.path.join(os.path.dirname(cale), t))
			continue
		if not os.path.lexists(d):
			shutil.copy2(p, d)
		return cale
	raise ValueError('prea multe legaturi la %s' % cale_abs)


def etapa(rad, et, init, mksquashfs, bloc_kib=256, toti_root=False, versiune=None):
	if os.path.exists(et):
		shutil.rmtree(et)
	os.makedirs(et)
	for d in ('bin', 'sbin', 'lib', 'dev', 'proc', 'sys', 'tmp', 'hds/jos', 'hds/rad', 'hds/scriibil'):
		os.makedirs(os.path.join(et, d), exist_ok=True)
	bb = _rezolva_in(rad, '/bin/busybox.nosuid') or _rezolva_in(rad, '/bin/busybox')
	if not bb:
		raise ValueError('radacina fara busybox')
	# apleturile chemate de files/hds-pornire-nand ($BB <aplet>): numele lor stau in tabela din binar, separate prin 0
	with open(_sub(rad, bb), 'rb') as f:
		binar = f.read()
	lipsa = [a for a in APLETE_PORNIRE if b'\0' + a.encode() + b'\0' not in binar]
	if lipsa:
		raise ValueError('busybox-ul %s n-are apleturile pornirii: %s' % (bb, ' '.join(lipsa)))
	shutil.copy2(_sub(rad, bb), os.path.join(et, 'bin/busybox'))
	os.chmod(os.path.join(et, 'bin/busybox'), 0o755)
	for applet in ('sh',):
		os.symlink('busybox', os.path.join(et, 'bin', applet))
	# bibliotecile lui busybox (glibc), cautate ca ld.so: /lib, /usr/lib
	copiate, coada = [], [bb]
	vazute = set()
	while coada:
		c = coada.pop()
		if c in vazute:
			continue
		vazute.add(c)
		interp, needed = _elf_dinamic(_sub(rad, c))
		if interp:
			real = _copiaza_cu_legaturi(rad, et, interp)
			copiate.append(interp)
			coada.append(real)
		for n in needed:
			for loc in ('/lib', '/usr/lib'):
				if os.path.lexists(_sub(rad, loc + '/' + n)):
					real = _copiaza_cu_legaturi(rad, et, loc + '/' + n)
					copiate.append(loc + '/' + n)
					coada.append(real)
					break
			else:
				raise ValueError('biblioteca %s a lui busybox lipseste' % n)
	shutil.copy2(init, os.path.join(et, 'sbin/init'))
	os.chmod(os.path.join(et, 'sbin/init'), 0o755)
	with open(init, 'rb') as f:
		if b'\r' in f.read():
			raise ValueError('hds-pornire-nand are sfarsit de rand CRLF')
	if versiune:
		with open(os.path.join(et, 'hds/versiune'), 'w') as f:
			f.write(versiune.strip() + '\n')
	sq = os.path.join(et, 'hds/sistem.sqsh')
	cmd = [mksquashfs, rad, sq, '-noappend', '-no-progress', '-quiet', '-comp', 'xz', '-b', str(bloc_kib * 1024),
		'-no-xattrs', '-wildcards', '-e', 'boot/*']
	if toti_root:
		cmd.append('-all-root')
	subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
	marimi = {}
	for d, ds, fs in os.walk(et):
		for f in fs:
			p = os.path.join(d, f)
			if not os.path.islink(p):
				marimi[os.path.relpath(p, et)] = os.path.getsize(p)
	return {'squashfs': os.path.getsize(sq), 'bloc_kib': bloc_kib, 'busybox': bb, 'biblioteci': sorted(set(copiate)),
		'pornire_octeti': sum(v for k, v in marimi.items() if k != os.path.join('hds', 'sistem.sqsh'))}


def jffs2(mkfs, dosar, iesire):
	subprocess.run([mkfs, '--root=' + dosar, '--disable-compressor=lzo', '--compression-mode=size', '-e', '0x4000',
		'-n', '-l', '--output=' + iesire], check=True)
	return {'jffs2': os.path.getsize(iesire)}


def poarta(root_jffs2, sqsh=None, limita=LIMITA_ROOT):
	n = os.path.getsize(root_jffs2)
	rez = {'root_jffs2': n, 'limita': limita, 'partitie': PARTITIE_ROOT, 'root_mib': round(n / M, 2),
		'scriibil_aproximativ_mib': round((PARTITIE_ROOT - n) / M, 2)}
	if sqsh:
		rez['squashfs'] = os.path.getsize(sqsh)
		rez['squashfs_mib'] = round(rez['squashfs'] / M, 2)
	if n > limita:
		raise ValueError('radacina JFFS2 are %.2f MiB, peste limita de %.0f MiB' % (n / M, limita / M))
	if PARTITIE_ROOT - n < SCRIIBIL_MINIM:
		raise ValueError('raman sub %d MiB scriibili' % (SCRIIBIL_MINIM // M))
	return rez


def root(rad, et, iesire, init, mksquashfs, mkfs, blocuri, toti_root=False, versiune=None, limita=LIMITA_ROOT):
	"""partitia root intreaga: etapa + JFFS2 + poarta, cu blocul squashfs cel mai mic care incape (256 KiB citeste
	mai repede pe procesorul de 400 MHz; 512 si 1024 KiB comprima mai bine)"""
	incercari = []
	for b in blocuri:
		e = etapa(rad, et, init, mksquashfs, b, toti_root, versiune)
		j = jffs2(mkfs, et, iesire)
		incercari.append({'bloc_kib': b, 'squashfs': e['squashfs'], 'jffs2': j['jffs2']})
		try:
			p = poarta(iesire, os.path.join(et, 'hds/sistem.sqsh'), limita)
		except ValueError as err:
			ultima = str(err)
			continue
		p.update(e)
		p['incercari'] = incercari
		return p
	raise ValueError('%s (incercat blocurile %s KiB: %s)' % (ultima, ', '.join(str(b) for b in blocuri), ', '.join(
		'%d KiB -> %.2f MiB' % (i['bloc_kib'], i['jffs2'] / M) for i in incercari)))


# ---------------------------------------------------------------- linia de comanda

def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	sp = ap.add_subparsers(dest='cmd', required=True)
	a = sp.add_parser('scoate')
	a.add_argument('--stick', action='store_true')
	a.add_argument('radacina')
	a.add_argument('lista')
	a = sp.add_parser('importuri')
	a.add_argument('radacina')
	a.add_argument('lista', nargs='?')
	a = sp.add_parser('fara-py')
	a.add_argument('radacina')
	a.add_argument('lista', nargs='?')
	a = sp.add_parser('fisiere')
	a.add_argument('radacina')
	a.add_argument('lista')
	a.add_argument('--fara-cerere', action='store_true', help='o cale fara potrivire nu opreste')
	a = sp.add_parser('pyc')
	a.add_argument('radacina')
	a = sp.add_parser('compacteaza')
	a.add_argument('radacina')
	a = sp.add_parser('tine')
	a.add_argument('radacina')
	a = sp.add_parser('etapa')
	a.add_argument('radacina')
	a.add_argument('etapa')
	a.add_argument('--init', required=True)
	a.add_argument('--mksquashfs', default='mksquashfs')
	a.add_argument('--bloc-kib', type=int, default=256)
	a.add_argument('--toti-root', action='store_true', help='numai pe PC, fara pseudo')
	a.add_argument('--versiune')
	a = sp.add_parser('jffs2')
	a.add_argument('dosar')
	a.add_argument('iesire')
	a.add_argument('--mkfs', default='mkfs.jffs2')
	a = sp.add_parser('poarta')
	a.add_argument('root_jffs2')
	a.add_argument('--sqsh')
	a.add_argument('--limita-mib', type=float, default=LIMITA_ROOT / M)
	a = sp.add_parser('root')
	a.add_argument('radacina')
	a.add_argument('etapa')
	a.add_argument('iesire')
	a.add_argument('--init', required=True)
	a.add_argument('--mksquashfs', default='mksquashfs')
	a.add_argument('--mkfs', default='mkfs.jffs2')
	a.add_argument('--blocuri-kib', default='256,512,1024')
	a.add_argument('--toti-root', action='store_true', help='numai pe PC, fara pseudo')
	a.add_argument('--versiune')
	a.add_argument('--limita-mib', type=float, default=LIMITA_ROOT / M)
	for p in sp.choices.values():
		p.add_argument('--raport')
	x = ap.parse_args(argv)
	try:
		if x.cmd == 'scoate':
			rez = scoate(x.radacina, x.lista, stick=x.stick)
			if x.stick:
				stick_roots(x.radacina, rez)
		elif x.cmd == 'importuri':
			rez = importuri(x.radacina, x.lista)
		elif x.cmd == 'fara-py':
			rez = fara_py(x.radacina, x.lista)
		elif x.cmd == 'fisiere':
			rez = fisiere(x.radacina, x.lista, not x.fara_cerere)
		elif x.cmd == 'pyc':
			rez = pyc_fara_coloane(x.radacina)
		elif x.cmd == 'compacteaza':
			rez = compacteaza(x.radacina)
		elif x.cmd == 'tine':
			rez = tine(x.radacina)
		elif x.cmd == 'etapa':
			rez = etapa(x.radacina, x.etapa, x.init, x.mksquashfs, x.bloc_kib, x.toti_root, x.versiune)
		elif x.cmd == 'jffs2':
			rez = jffs2(x.mkfs, x.dosar, x.iesire)
		elif x.cmd == 'root':
			rez = root(x.radacina, x.etapa, x.iesire, x.init, x.mksquashfs, x.mkfs,
				[int(b) for b in x.blocuri_kib.split(',') if b], x.toti_root, x.versiune, int(x.limita_mib * M))
		else:
			rez = poarta(x.root_jffs2, x.sqsh, int(x.limita_mib * M))
	except (ValueError, OSError, subprocess.CalledProcessError) as e:
		print('RAU DM500HD nand-mica (%s): %s' % (x.cmd, e), file=sys.stderr)
		return 1
	if x.raport:
		with open(x.raport, 'w', encoding='utf-8') as f:
			json.dump(rez, f, indent=1, ensure_ascii=False)
	if x.cmd == 'importuri' and rez['lipsa']:
		print('RAU DM500HD nand-mica (importuri): la pornire lipsesc ' + ', '.join(
			'%s (din %s)' % (k, v[0]) for k, v in rez['lipsa'].items()), file=sys.stderr)
		return 1
	scurt = {k: v for k, v in rez.items() if not isinstance(v, (list, dict)) or len(v) < 12}
	print(json.dumps(scurt, ensure_ascii=False)[:2000])
	return 0


if __name__ == '__main__':
	sys.exit(main())
