#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""compara-rootfs-masina.py: rootfs-ul imaginii pentru alt model pe ALTA masina fata de 0.6.0 V20 (lotul imagine-060-v40).

V40 (viper4kv40) e construit pe masina u571, V20 pe u57: acelasi cod al imaginii, alte pachete ale producatorului si
pachetele masinii (MACHINE_ARCH) construite din nou. Cu el se arata ce difera si de ce, fisier cu fisier; numai citire
(arhivele se citesc pe rand, fara desfacere pe disc). Felurile:
  NUME        continutul din B = cel din A cu numele schimbat: modelul (viper4kv20 -> <model>, "Amiko Viper 4K V20" ->
              numele modelului) si masina (u57 -> <masina>, ca intreg cuvant), in fisierele de nume si ale lui opkg (si
              datele arhivelor producatorului, numai in fisierele lui opkg: versiunile pachetelor lui);
  REGULI      etc/hdsatelit-model: aceleasi randuri cu numele schimbat, machine=<masina>, boxtype din regulile modelului,
              plus upd_path= si confirmat=nu;
  STARE       var/lib/opkg/status: pachet cu pachet, la fel dupa aceleasi schimbari de nume, fara Installed-Time si fara
              sumele md5 ale fisierelor de configurare;
  PRODUCATOR  un fisier al unui pachet al producatorului (dinobot-<x>-<masina>): trebuie sa fie EXACT fisierul din arhiva
              producatorului pentru masina (--arhive: DL_DIR, arhivele verificate de bitbake pe SHA-256), cu schimbarile
              noastre stiute (tntfs.ko scos, randul lui scos din load, timerTask.py al nostru);
  STARE       si Installed-Size altul, dar numai la pachetele cu fisiere explicate mai sus (NUME, PRODUCATOR, MASINA, UPX);
  MASINA      un fisier al unui pachet construit pe masina (Architecture: <masina> in status): construit din nou pentru
              masina (de pilda enigma2 cu --with-boxtype=<masina>), deci altfel; se numara pe pachet, nu se poate
              verifica pe octeti;
  UPX         un program comprimat cu UPX in B (clasa upx-compress a stratului OE-Alliance, de pilda iproute2), care,
              desfacut cu upx-native al constructiei (upx -d), e octet cu octet fisierul din A (in 0.6.0 V20 acelasi
              pachet venise din sstate necomprimat);
  CONSTRUIRE  fisierele facute la fiecare constructie a rootfs-ului, cu ora ei;
  ALTFEL      orice alta diferenta (un fisier al unui pachet care nu e al masinii, un fisier numai intr-una din arhive
              care nu se explica prin nume): cod de iesire 1.
Folosire (WSL): python3 compara-rootfs-masina.py <rootfs A (V20 0.6.0)> <rootfs B> --model viper4kv40 --masina u571
    --reguli <hdsatelit-modele/viper4kv40> --arhive ~/oe/build-enviroment/sources [--iesire <raport>]
"""
import argparse
import glob
import subprocess
import tempfile
import collections
import hashlib
import io
import os
import re
import sys
import tarfile
import zipfile

NUME = {'viper4kv20': 'Amiko Viper 4K V20', 'viper4kv30': 'Amiko Viper 4K V30', 'viper4kv40': 'Amiko Viper 4K V40'}
CONSTRUIRE = ('etc/timestamp', 'etc/version', 'etc/fake-hwclock.data')
# arhivele producatorului (SRCDATE din retetele meta-dinobot la OE-Alliance 967608e7) si unde ajung fisierele lor
ARHIVE = {
	'u57': {'drivere': 'u57-drivers-4.4.35-20211209.tar.gz', 'libs': 'u57-libs-20210604.zip',
		'showiframe': 'u57-showiframe-20210604.tar.gz', 'hihalt': 'u57-hihalt-20210604.tar.gz'},
	'u571': {'drivere': 'u571-drivers-4.4.35-20210727.tar.gz', 'libs': 'u571-libs-20210727.zip',
		'showiframe': 'u571-showiframe-20210727.tar.gz', 'hihalt': 'u571-hihalt-20210727.tar.gz'},
}
DATE = {'u57': ('20211209', '20210604'), 'u571': ('20210727',)}
PACHETE_PRODUCATOR = ('dinobot-dvb-modules', 'dinobot-libs', 'dinobot-showiframe', 'dinobot-hihalt')
# fisierele lui opkg (si lista pachetelor imaginii), unde se schimba si datele arhivelor producatorului
OPKG = re.compile(r'^(var/lib/opkg/|usr/lib/package\.lst$|etc/opkg/|usr/share/hdsatelit/licente/lista\.json$)')


def citeste(cale):
	"""{nume: (fel, mod, uid, gid, tinta, sha256, continut pentru fisierele mici)}"""
	r = {}
	with tarfile.open(cale, 'r:bz2') as t:
		for m in t:
			n = m.name[2:] if m.name.startswith('./') else m.name
			n = n.rstrip('/')
			if not n or n == '.':
				continue
			fel = 'f' if m.isfile() else 'd' if m.isdir() else 'l' if m.issym() else 'h' if m.islnk() else 'a'
			sha = mic = None
			if m.isfile():
				date = t.extractfile(m).read()
				sha = hashlib.sha256(date).hexdigest()
				if len(date) <= 4 * 1024 * 1024:
					mic = date
			r[n] = (fel, m.mode, m.uid, m.gid, m.linkname if fel in 'lh' else '', sha, mic)
	return r


def arhive_producator(dosar, masina):
	"""{cale in rootfs: sha256} din arhivele producatorului pentru masina, cu schimbarile noastre stiute: tntfs.ko scos,
	load fara randul lui insmod tntfs.ko, timerTask.py inlocuit (nu se compara)"""
	a = ARHIVE[masina]
	r = {}

	def pune(cale, date):
		r[cale] = hashlib.sha256(date).hexdigest()
	with tarfile.open(os.path.join(dosar, a['drivere']), 'r:gz') as t:
		for m in t:
			if not m.isfile():
				continue
			b = os.path.basename(m.name)
			d = t.extractfile(m).read()
			if b == 'tntfs.ko':
				continue
			if b == 'komession':
				pune('usr/bin/komession', d)
			elif b == 'load':
				rand = d.split(b'\n')
				if rand.count(b'insmod tntfs.ko') != 1:
					raise SystemExit('load din %s nu are exact un rand insmod tntfs.ko' % a['drivere'])
				pune('lib/modules/4.4.35/extra/load', b'\n'.join(x for x in rand if x != b'insmod tntfs.ko'))
			else:
				pune('lib/modules/4.4.35/extra/' + b, d)
	with zipfile.ZipFile(os.path.join(dosar, a['libs'])) as z:
		for i in z.infolist():
			if i.is_dir() or not i.filename.startswith('hilib/'):
				continue
			pune('usr/lib/' + os.path.basename(i.filename), z.read(i))
	for cheie, unde in (('showiframe', 'usr/bin/'), ('hihalt', 'usr/bin/')):
		with tarfile.open(os.path.join(dosar, a[cheie]), 'r:gz') as t:
			for m in t:
				if m.isfile() and os.path.basename(m.name) != 'timerTask.py':
					pune(unde + os.path.basename(m.name), t.extractfile(m).read())
	return r


def proprietari(R):
	"""{fisier: pachet} din var/lib/opkg/info/*.list si {pachet: arhitectura} din var/lib/opkg/status"""
	fis = {}
	for n, v in R.items():
		m = re.fullmatch(r'var/lib/opkg/info/(.+)\.list', n)
		if m and v[6] is not None:
			for l in v[6].decode('utf-8', 'replace').splitlines():
				c = l.split('\t')[0].strip().lstrip('/')
				if c:
					fis[c] = m.group(1)
	arh = {}
	st = R.get('var/lib/opkg/status')
	if st and st[6] is not None:
		for bloc in st[6].decode('utf-8', 'replace').split('\n\n'):
			c = dict(l.split(': ', 1) for l in bloc.splitlines() if ': ' in l and not l.startswith(' '))
			if 'Package' in c:
				arh[c['Package']] = c.get('Architecture', '')
	return fis, arh


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument('a')
	ap.add_argument('b')
	ap.add_argument('--model', required=True, help='MACHINEBUILD al lui B')
	ap.add_argument('--model-a', default='viper4kv20')
	ap.add_argument('--masina', required=True, help='MACHINE al lui B (u571)')
	ap.add_argument('--masina-a', default='u57')
	ap.add_argument('--reguli', required=True, help='hdsatelit-modele/<model> din copia stratului')
	ap.add_argument('--arhive', required=True, help='dosarul cu arhivele producatorului (DL_DIR)')
	ap.add_argument('--iesire', default='')
	ap.add_argument('--upx', default='', help='upx-native (implicit cel din ~/oe/build-enviroment/builds/*/*/tmp/sysroots-components)')
	x = ap.parse_args()
	if x.model not in NUME or x.model_a not in NUME or x.masina not in ARHIVE or x.masina_a not in ARHIVE:
		sys.exit('model sau masina necunoscuta')
	if x.masina == x.masina_a:
		sys.exit('aceeasi masina: foloseste compara-rootfs-modele.py')
	rand = []

	def scrie(s=''):
		rand.append(s)
		print(s)

	def schimba(date, opkg):
		date = date.replace(NUME[x.model_a].encode(), NUME[x.model].encode()).replace(x.model_a.encode(), x.model.encode())
		date = re.sub(rb'(?<![A-Za-z0-9_])' + re.escape(x.masina_a.encode()) + rb'(?![A-Za-z0-9_])', x.masina.encode(), date)
		if opkg:
			for d in DATE[x.masina_a]:
				date = date.replace(d.encode(), DATE[x.masina][0].encode())
		return date

	def nume_in_a(n):
		"""calea din A pentru o cale din B (numele pachetelor producatorului si ale modelului in fisierele lui opkg)"""
		m = n.replace(x.model, x.model_a)
		m = re.sub(r'-%s(?=\.)' % re.escape(x.masina), '-' + x.masina_a, m) if m.startswith('var/lib/opkg/info/') else m
		return m

	scrie('Rootfs A (%s, masina %s): %s' % (x.model_a, x.masina_a, x.a))
	scrie('Rootfs B (%s, masina %s): %s' % (x.model, x.masina, x.b))
	A, B = citeste(x.a), citeste(x.b)
	scrie('intrari: A %d, B %d' % (len(A), len(B)))
	prod = arhive_producator(x.arhive, x.masina)
	scrie('fisierele producatorului pentru %s din arhive (%s): %d' % (x.masina, x.arhive, len(prod)))
	fis_b, arh_b = proprietari(B)
	fis_a, arh_a = proprietari(A)
	pachete_prod = set('%s-%s' % (p, x.masina) for p in PACHETE_PRODUCATOR)
	feluri = collections.OrderedDict((k, []) for k in ('NUME', 'REGULI', 'STARE', 'PRODUCATOR', 'MASINA', 'UPX', 'CONSTRUIRE', 'ALTFEL'))
	pe_pachet = collections.Counter()
	explicate = set()   # pachetele cu fisiere explicate (NUME, PRODUCATOR, MASINA, UPX): Installed-Size poate diferi
	stare = None
	upx = x.upx or next(iter(sorted(glob.glob(os.path.expanduser(
		'~/oe/build-enviroment/builds/*/*/tmp/sysroots-components/x86_64/upx-native/usr/bin/upx')))), '')

	def upx_egal(nb, sha_a):
		"""True cand B[nb] e comprimat cu UPX si, desfacut, are SHA-256 al fisierului din A"""
		if not upx or not os.path.exists(upx):
			return False
		date = None
		with tarfile.open(x.b, 'r:bz2') as t:
			for m in t:
				n = m.name[2:] if m.name.startswith('./') else m.name
				if n == nb and m.isfile():
					date = t.extractfile(m).read()
					break
		if date is None or b'UPX!' not in date:
			return False
		with tempfile.TemporaryDirectory() as d:
			i, o = os.path.join(d, 'i'), os.path.join(d, 'o')
			open(i, 'wb').write(date)
			if subprocess.run([upx, '-d', '-q', '-o', o, i], capture_output=True).returncode != 0:
				return False
			return hashlib.sha256(open(o, 'rb').read()).hexdigest() == sha_a
	egale = 0
	vazute_a = set()
	for nb in sorted(B):
		na = nume_in_a(nb)
		vazute_a.add(na)
		fb = B[nb]
		fa = A.get(na)
		pb = fis_b.get(nb, '')
		if fa is None:
			# fisier nou: numai daca e al unui pachet al producatorului (si din arhiva) sau al masinii
			if pb in pachete_prod and fb[5] is not None and prod.get(nb) == fb[5]:
				feluri['PRODUCATOR'].append('%s (%s, numai in B, = arhiva)' % (nb, pb)); explicate.add(pb)
			elif arh_b.get(pb) == x.masina:
				feluri['MASINA'].append('%s (%s, numai in B)' % (nb, pb)); pe_pachet[pb] += 1; explicate.add(pb)
			else:
				feluri['ALTFEL'].append('%s: numai in B (%s)' % (nb, pb or 'fara pachet'))
			continue
		if fa[:4] != fb[:4]:
			feluri['ALTFEL'].append('%s: fel/drepturi/proprietar %r fata de %r' % (nb, fa[:4], fb[:4]))
			continue
		if fa[0] in 'lh':
			if fa[4] == fb[4] or schimba(fa[4].encode(), False).decode() == fb[4]:
				egale += 1 if fa[4] == fb[4] else 0
				if fa[4] != fb[4]:
					feluri['NUME'].append('%s (legatura)' % nb)
			else:
				feluri['ALTFEL'].append('%s: legatura %r fata de %r' % (nb, fa[4], fb[4]))
			continue
		if fa[5] == fb[5] and na == nb:
			egale += 1
			continue
		if nb in CONSTRUIRE:
			feluri['CONSTRUIRE'].append(nb)
			continue
		if pb in pachete_prod:
			if prod.get(nb) == fb[5]:
				feluri['PRODUCATOR'].append('%s (%s, = arhiva %s)' % (nb, pb, 'identic cu A' if fa[5] == fb[5] else 'altul decat A'))
				explicate.add(pb)
			elif nb == 'usr/bin/timerTask.py' and fa[5] == fb[5]:
				egale += 1
			else:
				feluri['ALTFEL'].append('%s (%s): nu e fisierul din arhiva producatorului' % (nb, pb))
			continue
		if nb == 'etc/hdsatelit-model':
			ra = dict(l.split('=', 1) for l in schimba(fa[6], False).decode().splitlines() if '=' in l and not l.startswith('#'))
			rb = dict(l.split('=', 1) for l in fb[6].decode().splitlines() if '=' in l and not l.startswith('#'))
			rr = dict(l.split('=', 1) for l in open(x.reguli, encoding='utf-8').read().splitlines() if '=' in l and not l.startswith('#'))
			ra['boxtype'] = rr.get('boxtype')
			plus = sorted(set(rb) - set(ra))
			bune = (all(rb[k] == ra[k] for k in ra if k in rb) and set(ra) <= set(rb) and set(plus) <= {'upd_path', 'confirmat'}
				and rb.get('confirmat') == 'nu' and rb.get('upd_path') == rr.get('upd_path') and rb.get('machine') == x.masina)
			(feluri['REGULI'] if bune else feluri['ALTFEL']).append('%s: boxtype=%s, machine=%s, in plus %s' % (
				nb, rb.get('boxtype'), rb.get('machine'), ', '.join('%s=%s' % (k, rb[k]) for k in plus)))
			continue
		if nb == 'var/lib/opkg/status':
			stare = (nb, fa, fb)   # se hotaraste dupa bucla, cand se stiu pachetele cu fisiere explicate
			continue
		if fa[6] is not None and fb[6] is not None and schimba(fa[6], bool(OPKG.match(nb))) == fb[6]:
			feluri['NUME'].append(nb + ('' if na == nb else ' (din %s)' % na))
			explicate.add(pb)
			continue
		if arh_b.get(pb) == x.masina or (pb and arh_b.get(pb) is None and arh_a.get(fis_a.get(na, '')) == x.masina_a):
			feluri['MASINA'].append('%s (%s)' % (nb, pb)); pe_pachet[pb] += 1
			explicate.add(pb)
			continue
		if fa[5] and upx_egal(nb, fa[5]):
			feluri['UPX'].append('%s (%s, %s): comprimat cu UPX, desfacut = A' % (nb, pb, arh_b.get(pb, '?')))
			explicate.add(pb)
			continue
		feluri['ALTFEL'].append('%s (%s, %s): continut diferit' % (nb, pb or 'fara pachet', arh_b.get(pb, '?')))
	for na in sorted(set(A) - vazute_a):
		pa = fis_a.get(na, '')
		if na.endswith('/tntfs.ko') or (pa.startswith('dinobot-') and pa.endswith('-' + x.masina_a) and na.startswith('var/lib/opkg/info/')):
			feluri['ALTFEL'].append('%s: numai in A (%s)' % (na, pa))
		elif arh_a.get(pa) == x.masina_a:
			feluri['MASINA'].append('%s (%s, numai in A)' % (na, pa)); pe_pachet[pa] += 1
		else:
			feluri['ALTFEL'].append('%s: numai in A (%s)' % (na, pa or 'fara pachet'))
	if stare is not None:
		nb, fa, fb = stare

		def blocuri(date):
			r = {}
			for bloc in date.decode('utf-8', 'replace').split('\n\n'):
				l = [s for s in bloc.splitlines() if not s.startswith('Installed-Time: ')]
				l = [re.sub(r'^( /\S+) [0-9a-f]{32}$', r'\1', s) for s in l]
				p = [s for s in l if s.startswith('Package: ')]
				if p:
					r[p[0][9:]] = l
			return r
		ba, bb = blocuri(schimba(fa[6], True)), blocuri(fb[6])
		fara_marime = lambda l: [s for s in (l or []) if not s.startswith('Installed-Size: ')]
		dif = sorted(k for k in set(ba) | set(bb) if ba.get(k) != bb.get(k))
		def camp(bloc, nume):
			v = [s.split(': ', 1)[1] for s in (bloc or []) if s.startswith(nume + ': ')]
			return v[0] if v else ''

		def din_explicat(k):
			"""un pachet fara fisiere (de pilda kernel-image-<ver>) a carui marime e chiar a unui pachet explicat de care
			depinde (kernel-image-uimage-<ver>)"""
			dep = [re.split(r'\s', d.strip())[0] for d in camp(bb.get(k), 'Depends').split(',') if d.strip()]
			return any(d in explicate and camp(bb.get(d), 'Installed-Size') == camp(bb.get(k), 'Installed-Size') for d in dep)
		marime = [k for k in dif if (k in explicate or din_explicat(k)) and fara_marime(ba.get(k)) == fara_marime(bb.get(k))]
		rau = [k for k in dif if k not in marime]
		if not rau:
			feluri['STARE'].append('%s: %d pachete, la fel dupa nume, masina si datele producatorului (fara Installed-Time '
				'si md5-urile Conffiles)%s' % (nb, len(bb), '; Installed-Size altul la %d pachete cu fisiere explicate: %s' % (
				len(marime), ', '.join(marime)) if marime else ''))
		else:
			feluri['ALTFEL'].append('%s: %d pachete altfel: %s' % (nb, len(rau), ', '.join(rau[:12])))
	scrie('egale (fel, drepturi, proprietar, tinta, SHA-256): %d' % egale)
	for k, v in feluri.items():
		scrie('%s: %d' % (k, len(v)))
		for s in v:
			scrie('   ' + s)
		if k == 'MASINA' and pe_pachet:
			scrie('   pe pachet (construite din nou pentru masina %s): %s' % (x.masina, ', '.join(
				'%s %d' % (p, n) for p, n in sorted(pe_pachet.items()))))
	rezultat = 'BUN' if not feluri['ALTFEL'] else 'DIFERENTE NEEXPLICATE: %d' % len(feluri['ALTFEL'])
	scrie('REZULTAT: %s' % rezultat)
	if x.iesire:
		open(x.iesire, 'w', encoding='utf-8', newline='\n').write('\n'.join(rand) + '\n')
	sys.exit(0 if not feluri['ALTFEL'] else 1)


if __name__ == '__main__':
	main()
