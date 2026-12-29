#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""compara-rootfs-sf8008.py: rootfs-ul imaginii pentru Octagon SF8008 (masina sf8008, lotul imagine-060-sf8008) fata
de ce ruleaza azi un V20: imaginea 0.6.0 V20 (A) plus pachetele actualizarii publicate a carei versiune e imaginea SF8008
(feed-060/actualizare-<N>: enigma2-hdsatelit si hdsatelit-skin). Criteriul si pasul 8c al lantului -060 pentru SF8008,
facut dupa compara-rootfs-v10.py (aceleasi feluri, aceeasi logica; alte constante ale masinii: arhivele si fisierele
stratului meta-octagon, numele, arhitectura sf8008, prefixul octagon-). compara-rootfs-v10.py ramane neschimbat pentru V10.
SF8008 e alta masina (alt strat al producatorului, meta-octagon; alt nucleu, linux-octagon) si alta versiune a codului
(0.6.6 in loc de 0.6.0). Numai citire (arhivele si pachetele se citesc in memorie). Felurile, fisier cu fisier:
  EGAL         acelasi fel, drepturi, proprietar, tinta si SHA-256 ca in A;
  NUME         continutul din B = cel din A cu numele schimbat (viper4kv20 -> sf8008, "Amiko Viper 4K V20" -> "Octagon
               SF8008 4K UHD", u57 ca intreg cuvant -> sf8008) si, numai in fisierele de versiune ale imaginii (feedul,
               os-release, issue), 0.6.0 -> versiunea SF8008;
  REGULI       etc/hdsatelit-model: randurile din regulile modelului (--reguli) plus version=;
  ACTUALIZARE  un fisier al lui enigma2-hdsatelit sau hdsatelit-skin = fisierul din pachetul actualizarii (--actualizare);
               scos de actualizare = era in A, nu mai e nici in pachetul actualizarii, nici in B;
  REVIZIE      (numai cu --revizie <AI>..<SI>, echipa octagon-r1: arhiva r1 = codul actualizarii plus comiterile reviziei)
               un fisier al lui enigma2-hdsatelit altul decat in pachetul actualizarii, nou sau scos, NUMAI daca sursa
               lui din hdsatelit-image e schimbata intre AI si SI (lib/python/X.py -> X.py si X.pyc, po/<l>.po ->
               enigma2.mo, data/X -> usr/share/enigma2/X, tools/enigma2.sh.in -> usr/bin/enigma2.sh, mytest.py;
               etc/image-version la orice comitere noua: data comiterii e in version=); pachetul enigma2-hdsatelit are
               atunci versiunea <versiune>+git0+<SI, 10 semne>-r0;
  MASINA_E2    un program sau o biblioteca ELF a lui enigma2-hdsatelit, construit(a) pentru sf8008
               (--with-boxtype=sf8008, -DHDS_FARA_MEMORIE_ES=1): altul decat al pachetului u57 al actualizarii;
  PRODUCATOR   un fisier al unui pachet octagon-* = fisierul din arhivele producatorului (--arhive, verificate de
               bitbake pe SHA-256) sau din stratul meta-octagon (--meta-octagon), cu schimbarile noastre stiute
               (flash-apploader si tntfs scoase; libMali.so cu soname-ul pus de reteta);
  MASINA       un fisier al unui pachet construit pe masina (Architecture sf8008 in B / u57 in A): nucleul, modulele lui,
               pachetele MACHINE_ARCH; numarat pe pachet;
  PACHET       fisierele unui pachet care e numai intr-una din imagini, cu motivul din --explicatii; fisierele unui
               pachet cu aceeasi versiune construit din nou peste o biblioteca a masinii (fel R in explicatii); legaturile
               etc/rc?.d facute la constructie catre scriptul unui pachet al producatorului sau explicat;
  UPX          un program comprimat cu UPX (clasa upx-compress) care, desfacut cu upx-native al constructiei, e fisierul
               din A;
  GENERAT      fisierele facute la constructia rootfs-ului din ce e instalat (ld.so.cache, modules.* ale nucleului);
  CONSTRUIRE   fisierele facute la fiecare constructie a rootfs-ului, cu ora ei;
  CONTURI      etc/passwd, etc/group, etc/shadow, etc/gshadow (revizia r4): randurile lui A, neschimbate si in aceeasi
               ordine, plus numai conturile de sistem noi numite in explicatii (felul U, de pilda ftp al lui vsftpd),
               fara parola si fara shell de logare; conturile de sistem renumerotate de useradd numai cand sunt numite
               (felul N), cu restul randului neschimbat;
  ALTFEL       orice alta diferenta: cod de iesire 1.
Si pe pachete (var/lib/opkg/status): fiecare pachet numai in A, numai in B sau cu alta versiune trebuie sa aiba o
explicatie (fisierul --explicatii: "<A|B|V|R> <expresie pe numele pachetului> | <motiv>"; conturile noi:
"U <expresie pe numele contului> | <motiv>"), altfel ALTFEL.
Folosire (WSL): python3 compara-rootfs-sf8008.py <rootfs A (V20 0.6.0)> <rootfs B (SF8008)> --actualizare <feed-060/actualizare-6>
    --reguli <hdsatelit-modele/sf8008> --arhive ~/oe/build-enviroment/sources --meta-octagon <strat meta-octagon>
    --explicatii <explicatii-rootfs-sf8008.txt> [--iesire <raport>]   (explicatiile: "<fel> <expresie> | <motiv>", cu " | " intre ele)
Lotul imagine-060-sf8008m: --masina sf8008m (Octagon SF8008 MINI 4K, acelasi strat meta-octagon) schimba numai
constantele masinii: arhivele Mini (sf8008m-hiko, -hilib, -libreader, -partitions; cele ale familiei cipului raman),
modules-load.d/_sf8008m.conf, fara tabelele de taste Bluetooth (numai pe sf8008), numele (sf8008m, "Octagon SF8008 MINI
4K") si arhitectura masinii (sf8008m). Fara --masina (sau cu sf8008) totul ramane ca pentru SF8008, ca mai inainte.
"""
import argparse
import collections
import glob
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile

CONSTRUIRE = ('etc/timestamp', 'etc/version', 'etc/fake-hwclock.data')
# fisierele facute la constructia rootfs-ului din ce e instalat (bibliotecile, modulele nucleului): pe alta masina, alte
# biblioteci si alt nucleu, deci alt continut
GENERATE = ('etc/ld.so.cache', 'lib/modules/4.4.35/modules.alias', 'lib/modules/4.4.35/modules.alias.bin',
	'lib/modules/4.4.35/modules.builtin.bin', 'lib/modules/4.4.35/modules.dep', 'lib/modules/4.4.35/modules.dep.bin',
	'lib/modules/4.4.35/modules.symbols', 'lib/modules/4.4.35/modules.symbols.bin', 'lib/modules/4.4.35/modules.builtin',
	'lib/modules/4.4.35/modules.order', 'lib/modules/4.4.35/modules.devname', 'lib/modules/4.4.35/modules.softdep',
	'lib/modules/4.4.35/modules.builtin.alias.bin', 'lib/modules/4.4.35/modules.builtin.modinfo')
# fisierele cu versiunea imaginii (DISTRO_VERSION) in continut: feedul si numele sistemului
VERSIUNE_IN = re.compile(r'^(etc/opkg/hdsatelit-feed\.conf|etc/os-release|usr/lib/os-release|etc/issue(\.net)?)$')
OPKG = re.compile(r'^(var/lib/opkg/|usr/lib/package\.lst$|etc/opkg/|usr/share/hdsatelit/licente/lista\.json$)')
# arhivele producatorului pentru sf8008 (SRCDATE din retetele meta-octagon la OE-Alliance 967608e7; aceleasi sume ca in
# lotul imagine-060-sf8008, drivere-v20-sf8008.md, anexa) si unde ajung
ARHIVE_SF8008 = {
	'octagon-dvb-modules-sf8008': ('sf8008-hiko-20240104.zip', 'lib/modules/4.4.35/extra/'),
	'octagon-libs-sf8008': ('sf8008-hilib-20191011.tar.gz', 'usr/lib/'),
	'octagon-opengl-hisi3798mv200': ('hisi3798mv200-opengl-20180301.tar.gz', 'usr/lib/'),
	'octagon-showiframe-hisi3798mv200': ('hisi3798mv200-showiframe-20180301.tar.gz', 'usr/bin/'),
	'octagon-hihalt-hisi3798mv200': ('hisi3798mv200-hihalt-20200601.tar.gz', 'usr/bin/'),
	'octagon-reader-sf8008': ('sf8008-libreader-20230802.tar.gz', 'usr/bin/'),
	'octagon-partitions-sf8008': ('sf8008-partitions-20221111.zip', 'usr/share/'),
	'octagon-blindscan-hisi3798mv200': ('octagon-hisi3798mv200-blindscan-20190305.zip', 'usr/bin/'),
}
# fisierele din stratul meta-octagon (retetele le instaleaza din files/), cu locul din rootfs
META_SF8008 = {
	'etc/init.d/octagon-loadmodules': 'recipes-drivers/octagon-loadmodules-hisi3798mv200/octagon-loadmodules-hisi3798mv200.sh',
	'etc/init.d/octagon-libreader': 'recipes-drivers/octagon-libreader-hisi3798mv200/octagon-libreader-hisi3798mv200.sh',
	'etc/modules-load.d/_sf8008.conf': 'recipes-drivers/octagon-dvb-modules-sf8008/modules',
	'etc/init.d/suspend': 'recipes-bsp/files/suspend.sh',
	'usr/lib/libjpeg.so.62.2.0': 'recipes-graphics/files/libjpeg.so.62.2.0',
	'etc/keymap/Vendor_0508_Product_0110.kl': 'recipes-bluetooth/octagon-bluetooth-keymaps/Vendor_0508_Product_0110.kl',
	'etc/keymap/Vendor_0525_Product_0001.kl': 'recipes-bluetooth/octagon-bluetooth-keymaps/Vendor_0525_Product_0001.kl',
}
# lotul imagine-060-sf8008m: SF8008 MINI (masina sf8008m). Arhivele pe masina din retetele meta-octagon sf8008m (aceleasi
# sume ca in lotul imagine-060-sf8008, unelte/aduce_si_compara_sf8008m.sh); cele ale familiei cipului sunt aceleasi
ARHIVE_SF8008M = dict(ARHIVE_SF8008)
for p_ in ('octagon-dvb-modules-sf8008', 'octagon-libs-sf8008', 'octagon-reader-sf8008', 'octagon-partitions-sf8008'):
	del ARHIVE_SF8008M[p_]
ARHIVE_SF8008M.update({
	'octagon-dvb-modules-sf8008m': ('sf8008m-hiko-20221108.zip', 'lib/modules/4.4.35/extra/'),
	'octagon-libs-sf8008m': ('sf8008m-hilib-20190917.tar.gz', 'usr/lib/'),
	'octagon-reader-sf8008m': ('sf8008m-libreader-20221220.tar.gz', 'usr/bin/'),
	'octagon-partitions-sf8008m': ('sf8008m-partitions-20201218.zip', 'usr/share/'),
})
# fara tabelele de taste Bluetooth (octagon-bluetooth-keymaps e cerut numai pe sf8008, octagon-hisi.inc)
META_SF8008M = {k: v for k, v in META_SF8008.items() if not k.startswith(('etc/keymap/', 'etc/modules-load.d/'))}
META_SF8008M['etc/modules-load.d/_sf8008m.conf'] = 'recipes-drivers/octagon-dvb-modules-sf8008m/modules'
MASINI = {
	'sf8008': {'arhive': ARHIVE_SF8008, 'meta': META_SF8008, 'nume': b'Octagon SF8008 4K UHD', 'eticheta': 'SF8008'},
	'sf8008m': {'arhive': ARHIVE_SF8008M, 'meta': META_SF8008M, 'nume': b'Octagon SF8008 MINI 4K', 'eticheta': 'SF8008 MINI'},
}
ARHIVE, META_AMIKO = ARHIVE_SF8008, META_SF8008


def citeste(cale):
	"""{nume: (fel, mod, uid, gid, tinta, sha256, continut pentru fisierele mici)}"""
	r = {}
	with tarfile.open(cale, 'r:*') as t:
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


# fisierele de configurare (conffiles) ale pachetelor actualizarii, adunate de ipk()
CONFFILES_UPD = set()


def ipk(cale):
	"""(control, {cale: (fel, sha256, primii octeti)}) dintr-un .ipk (ar cu control.tar.* si data.tar.*)"""
	b = open(cale, 'rb').read()
	if not b.startswith(b'!<arch>\n'):
		raise SystemExit('%s nu e o arhiva ar' % cale)
	i, membri = 8, {}
	while i < len(b):
		nume = b[i:i + 16].decode().strip().rstrip('/')
		marime = int(b[i + 48:i + 58].decode().strip())
		membri[nume] = b[i + 60:i + 60 + marime]
		i += 60 + marime + (marime & 1)
	ctl, fis = '', {}
	for nume, date in membri.items():
		if nume.startswith('control.tar'):
			with tarfile.open(fileobj=io.BytesIO(date), mode='r:*') as t:
				for m in t:
					if m.name.endswith('control') and m.isfile():
						ctl = t.extractfile(m).read().decode('utf-8', 'replace')
					elif m.name.endswith('conffiles') and m.isfile():
						CONFFILES_UPD.update(l.strip().lstrip('/') for l in t.extractfile(m).read().decode('utf-8', 'replace').splitlines() if l.strip())
		elif nume.startswith('data.tar'):
			with tarfile.open(fileobj=io.BytesIO(date), mode='r:*') as t:
				for m in t:
					n = m.name[2:] if m.name.startswith('./') else m.name
					n = n.rstrip('/')
					if not n or n == '.':
						continue
					if m.isfile():
						d = t.extractfile(m).read()
						fis[n] = ('f', hashlib.sha256(d).hexdigest(), d[:4])
					else:
						fis[n] = ('l' if m.issym() else 'd', m.linkname, b'')
	return ctl, fis


def arhiva(cale):
	"""{nume de baza: sha256} pentru fisierele unei arhive zip sau tar.gz a producatorului"""
	r = {}
	if cale.endswith('.zip'):
		with zipfile.ZipFile(cale) as z:
			for i in z.infolist():
				if not i.is_dir():
					r.setdefault(os.path.basename(i.filename), set()).add(hashlib.sha256(z.read(i)).hexdigest())
	else:
		with tarfile.open(cale, 'r:*') as t:
			for m in t:
				if m.isfile():
					r.setdefault(os.path.basename(m.name), set()).add(hashlib.sha256(t.extractfile(m).read()).hexdigest())
	return r


def stare(R):
	"""{pachet: {camp: valoare}} din var/lib/opkg/status"""
	r = {}
	st = R.get('var/lib/opkg/status')
	if st and st[6] is not None:
		for bloc in st[6].decode('utf-8', 'replace').split('\n\n'):
			c = dict(l.split(': ', 1) for l in bloc.splitlines() if ': ' in l and not l.startswith(' '))
			if 'Package' in c:
				r[c['Package']] = c
	return r


def proprietari(R):
	fis = {}
	for n, v in R.items():
		m = re.fullmatch(r'var/lib/opkg/info/(.+)\.list', n)
		if m and v[6] is not None:
			for l in v[6].decode('utf-8', 'replace').splitlines():
				c = l.split('\t')[0].strip().lstrip('/')
				if c:
					fis[c] = m.group(1)
	return fis


# fisierele conturilor (revizia r4: useradd-ul unui pachet nou, de pilda ftp al lui vsftpd, adauga un cont de sistem)
CONTURI_FIS = ('etc/passwd', 'etc/group', 'etc/shadow', 'etc/gshadow')


def conturi_explicate(fis, a, b, permise, renumerotate=()):
	"""(numele noi sau renumerotate, motivul caderii sau ''): B trebuie sa fie A, rand cu rand si in aceeasi ordine, plus
	randuri numai pentru numele potrivite de permise (expresiile felului U); contul nou e de sistem si fara logare: in
	passwd x, uid 100-999 si shell /bin/false sau nologin; in group x; in shadow si gshadow parola !, * sau x. Un cont
	vechi poate avea alt uid/gid (useradd da conturilor de sistem numerele de sus in jos, in ordinea instalarii, deci un
	cont nou le muta pe cele de dupa el) numai daca e numit de renumerotate (felul N), restul randului neschimbat, iar
	numarul ramane de sistem (100-999)"""
	la = a.decode('utf-8', 'replace').splitlines()
	lb = b.decode('utf-8', 'replace').splitlines()
	nume_a = [l.split(':', 1)[0] for l in la]
	vechi = [l for l in lb if l.split(':', 1)[0] in set(nume_a)]
	noi = [l for l in lb if l.split(':', 1)[0] not in set(nume_a)]
	if [l.split(':', 1)[0] for l in vechi] != nume_a:
		return [], 'randurile lui A scoase sau mutate'
	numar = {'etc/passwd': (2, 3), 'etc/group': (2,)}.get(fis, ())
	mutate = []
	for x, y in zip(la, vechi):
		if x == y:
			continue
		cx, cy = x.split(':'), y.split(':')
		if not (any(rx.match(cx[0]) for rx in renumerotate) and numar and len(cx) == len(cy)
				and all(cx[i] == cy[i] for i in range(len(cx)) if i not in numar)
				and all(cy[i].isdigit() and 100 <= int(cy[i]) <= 999 and cx[i].isdigit() and 100 <= int(cx[i]) <= 999 for i in numar)):
			return [], 'randul contului %s schimbat' % cx[0]
		mutate.append('%s %s->%s' % (cx[0], cx[2], cy[2]))
	for l in noi:
		c = l.split(':')
		if not any(rx.match(c[0]) for rx in permise):
			return [], 'cont nou neexplicat: %s' % c[0]
		if fis == 'etc/passwd' and not (len(c) == 7 and c[1] == 'x' and c[2].isdigit() and 100 <= int(c[2]) <= 999 and
				c[6] in ('/bin/false', '/sbin/nologin', '/usr/sbin/nologin')):
			return [], 'contul %s nu e de sistem sau are shell de logare' % c[0]
		if fis == 'etc/group' and not (len(c) == 4 and c[1] == 'x'):
			return [], 'grupul %s altfel' % c[0]
		if fis in ('etc/shadow', 'etc/gshadow') and not (len(c) >= 2 and c[1] in ('!', '*', '!*', '!!', 'x')):
			return [], 'contul %s are parola' % c[0]
	return [l.split(':', 1)[0] + ' (nou)' for l in noi] + ['%s (renumerotat)' % m for m in mutate], ''


def cai_revizie(depozit, interval):
	"""(caile din rootfs ale lui enigma2-hdsatelit pe care le schimba comiterile intervalului AI..SI, sursele fara loc
	in rootfs): din git diff --name-only, cu potrivirile din docstring; sursele C/C++ dau programele ELF (MASINA_E2)"""
	ai, _s, si = interval.partition('..')
	if not ai or not si:
		raise SystemExit('--revizie trebuie sa fie <comiterea actualizarii>..<comiterea reviziei>')
	g = ['git', '-c', 'safe.directory=*', '-C', depozit]
	for c in (ai, si):
		if subprocess.run(g + ['cat-file', '-e', c + '^{commit}'], capture_output=True).returncode != 0:
			raise SystemExit('--revizie: comiterea %s nu e in %s' % (c, depozit))
	if subprocess.run(g + ['merge-base', '--is-ancestor', ai, si], capture_output=True).returncode != 0:
		raise SystemExit('--revizie: %s nu e stramosul lui %s' % (ai, si))
	r = subprocess.run(g + ['diff', '--no-renames', '--name-only', ai, si], capture_output=True, text=True)
	if r.returncode != 0:
		raise SystemExit('--revizie: git diff a cazut: %s' % r.stderr.strip())
	cai, fara = set(), []
	surse = [l for l in r.stdout.splitlines() if l.strip()]
	if surse:
		cai.add('etc/image-version')
	for f in surse:
		if (f.startswith('lib/python/') and not f.endswith(('/Makefile.am', '/Makefile.in'))) or f == 'mytest.py':
			rel = f[len('lib/python/'):] if f.startswith('lib/python/') else f
			cai.add('usr/lib/enigma2/python/' + rel)
			if rel.endswith('.py'):
				cai.add('usr/lib/enigma2/python/' + rel + 'c')
		elif re.fullmatch(r'po/[A-Za-z_]+\.po', f):
			cai.add('usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo' % f[3:-3])
		elif f.startswith('data/') and not f.endswith(('Makefile.am', 'Makefile.in')):
			cai.add('usr/share/enigma2/' + f[len('data/'):])
		elif f == 'tools/enigma2.sh.in':
			cai.add('usr/bin/enigma2.sh')
		elif re.fullmatch(r'tools/[A-Za-z0-9_.-]+\.(sh\.in|py)', f):
			# programele din tools/ puse de Makefile.am in ${bindir} (de pilda hds-rezerva.sh, hds-rezerva-ecran.py)
			cai.add('usr/bin/' + (f[len('tools/'):-3] if f.endswith('.in') else f[len('tools/'):]))
		elif not re.search(r'\.(cpp|c|h|hpp|i)$|(^|/)Makefile\.am$|^configure\.ac$', f):
			fara.append(f)
	return cai, fara, surse


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument('a')
	ap.add_argument('b')
	ap.add_argument('--actualizare', required=True)
	ap.add_argument('--reguli', required=True)
	ap.add_argument('--arhive', required=True)
	ap.add_argument('--meta-octagon', dest='meta_amiko', required=True)
	ap.add_argument('--explicatii', required=True)
	ap.add_argument('--versiune', default=os.environ.get('HDS_VERSIUNE', '0.6.6'))
	ap.add_argument('--iesire', default='')
	ap.add_argument('--masina', default='sf8008', choices=sorted(MASINI))
	ap.add_argument('--revizie', default='', help='<AI>..<SI> in hdsatelit-image: comiterile reviziei (HDS_REVIZIE)')
	ap.add_argument('--git-imagine', default='$HDS_RADACINA/hdsatelit-image')
	x = ap.parse_args()
	global ARHIVE, META_AMIKO
	ARHIVE, META_AMIKO = MASINI[x.masina]['arhive'], MASINI[x.masina]['meta']
	MAS, NUME_B, ET_B = x.masina, MASINI[x.masina]['nume'], MASINI[x.masina]['eticheta']
	rand = []

	def scrie(s=''):
		rand.append(s)
		print(s)

	def schimba(date, versiune=False):
		date = date.replace(b'Amiko Viper 4K V20', NUME_B).replace(b'viper4kv20', MAS.encode())
		date = re.sub(rb'(?<![A-Za-z0-9_])u57(?![A-Za-z0-9_])', MAS.encode(), date)
		if versiune:
			date = date.replace(b'0.6.0', x.versiune.encode())
		return date

	scrie('Rootfs A (V20 0.6.0): %s' % x.a)
	scrie('Rootfs B (%s, %s): %s' % (ET_B, x.versiune, x.b))
	A, B = citeste(x.a), citeste(x.b)
	scrie('intrari: A %d, B %d' % (len(A), len(B)))
	sa, sb = stare(A), stare(B)
	fa, fb = proprietari(A), proprietari(B)
	# pachetele actualizarii
	upd, upd_fis = {}, {}
	for r, _d, fs in os.walk(x.actualizare):
		for f in fs:
			if f.endswith('.ipk'):
				ctl, fis = ipk(os.path.join(r, f))
				c = dict(l.split(': ', 1) for l in ctl.splitlines() if ': ' in l)
				upd[c['Package']] = c.get('Version', '')
				for k, v in fis.items():
					upd_fis[k] = (c['Package'], v)
	scrie('actualizarea %s: %s' % (x.actualizare, ', '.join('%s %s' % kv for kv in sorted(upd.items()))))
	rev_cai, rev_vers = set(), None
	if x.revizie:
		rev_cai, rev_fara, rev_surse = cai_revizie(x.git_imagine, x.revizie)
		rev_si = x.revizie.partition('..')[2]
		r_ = subprocess.run(['git', '-c', 'safe.directory=*', '-C', x.git_imagine, 'rev-parse', rev_si + '^{commit}'],
			capture_output=True, text=True)
		rev_vers = '%s+git0+%s-r0' % (x.versiune, r_.stdout.strip()[:10])
		scrie('revizia %s: %d surse schimbate, %d cai in rootfs; enigma2-hdsatelit asteptat %s' % (
			x.revizie, len(rev_surse), len(rev_cai), rev_vers))
		for f in rev_fara:
			scrie('   sursa fara loc stiut in rootfs (orice fisier schimbat de ea ar iesi ALTFEL): %s' % f)
	# fisierele producatorului
	prod = {}
	for pachet, (nume, unde) in ARHIVE.items():
		cale = os.path.join(x.arhive, nume)
		prod[pachet] = arhiva(cale) if os.path.exists(cale) else None
	meta = {}
	for k, rel in META_AMIKO.items():
		c = os.path.join(x.meta_amiko, rel)
		if os.path.exists(c):
			meta[k] = hashlib.sha256(open(c, 'rb').read()).hexdigest()
	# explicatiile pe pachete
	expl = []
	for l in open(x.explicatii, encoding='utf-8'):
		l = l.rstrip('\n')
		if not l.strip() or l.startswith('#'):
			continue
		cap, _s, motiv = l.partition(' | ')
		fel, rx = cap.split(None, 1)
		expl.append((fel, re.compile(r'^(?:%s)$' % rx.strip()), motiv.strip()))

	# felul F (revizia r2): un fisier al producatorului pe care il schimba stratul nostru, cu md5-ul de dupa schimbare
	# ("F <cale> <md5> | motiv"); numai acel continut e primit
	peticite = {}
	for f_, rx_, motiv_ in expl:
		if f_ == 'F':
			c_, _sp, m_ = rx_.pattern[4:-2].partition(' ')
			peticite[c_] = (m_.strip(), motiv_)

	def explicat(fel, pachet):
		for f, rx, motiv in expl:
			if f == fel and rx.match(pachet):
				return motiv
		return None

	feluri = collections.OrderedDict((k, []) for k in ('PACHETE', 'NUME', 'REGULI', 'ACTUALIZARE', 'REVIZIE', 'MASINA_E2', 'PRODUCATOR',
		'MASINA', 'PACHET', 'CONTURI', 'UPX', 'GENERAT', 'CONSTRUIRE', 'ALTFEL'))
	pe_pachet = collections.Counter()
	# 1. pachetele
	nume_a = {p: p.replace('viper4kv20', MAS) for p in sa}
	for p in sorted(set(sa) | set(sb)):
		va, vb = sa.get(p, {}).get('Version'), sb.get(p, {}).get('Version')
		if p in upd:
			if rev_vers and p == 'enigma2-hdsatelit' and vb == rev_vers:
				feluri['PACHETE'].append('%s: %s (revizia %s; actualizarea: %s; in A %s)' % (p, vb, x.revizie, upd[p], va))
				continue
			if vb != upd[p] and not (p == 'hdsatelit-skin' and upd[p].startswith(vb or '-')):
				feluri['ALTFEL'].append('pachetul %s: %s in B, %s in actualizare' % (p, vb, upd[p]))
			else:
				feluri['PACHETE'].append('%s: %s (actualizarea: %s; in A %s)' % (p, vb, upd[p], va))
			continue
		if va is not None and vb is not None:
			if va == vb:
				continue
			ma = sa[p].get('Architecture') == 'u57' and sb[p].get('Architecture') == MAS
			m = explicat('V', p)
			if m or ma:
				feluri['PACHETE'].append('%s: %s -> %s (%s)' % (p, va, vb, m or 'pachet al masinii, construit din nou'))
			else:
				feluri['ALTFEL'].append('pachetul %s: %s in A, %s in B, fara explicatie' % (p, va, vb))
		elif vb is None:
			m = explicat('A', p)
			(feluri['PACHETE'] if m else feluri['ALTFEL']).append('%s: numai in A (%s)%s' % (
				p, va, ', ' + m if m else ', fara explicatie'))
		else:
			m = explicat('B', p)
			(feluri['PACHETE'] if m else feluri['ALTFEL']).append('%s: numai in B (%s)%s' % (
				p, vb, ', ' + m if m else ', fara explicatie'))
	def rc_explicat(n, R, fis, fel):
		"""o legatura etc/rc?.d/[SK]NNnume facuta la constructia rootfs-ului (fara pachet) catre scriptul unui pachet
		al producatorului sau explicat (fel A sau B)"""
		m = re.fullmatch(r'etc/rc[0-6S]\.d/[SK]\d\d(.+)', n)
		if not m or R[n][0] != 'l':
			return False
		p = fis.get('etc/init.d/' + m.group(1), '')
		return bool(p) and (p.startswith(('octagon-', 'dinobot-')) or bool(explicat(fel, p)))

	upx = next(iter(sorted(glob.glob(os.path.expanduser(
		'~/oe/build-enviroment/builds/*/*/tmp/sysroots-components/x86_64/upx-native/usr/bin/upx')))), '')

	def upx_egal(nb, sha_a):
		"""True cand B[nb] e comprimat cu UPX si, desfacut cu upx-native al constructiei, are SHA-256 al fisierului din A"""
		if not upx or not os.path.exists(upx):
			return False
		date = None
		with tarfile.open(x.b, 'r:*') as t:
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

	# textele licentelor numite in lista.json a fiecarei imagini (id-urile texte/<id>.gz)
	def texte_lista(R):
		v = R.get('usr/share/hdsatelit/licente/lista.json')
		return set('usr/share/hdsatelit/licente/texte/%s.gz' % i.decode() for i in re.findall(rb'"([0-9a-f]{16,64})"', v[6] or b'')) \
			if v and v[6] else set()
	lic_a, lic_b = texte_lista(A), texte_lista(B)
	# 2. fisierele din B
	egale = 0
	vazute_a = set()
	reguli = dict(l.split('=', 1) for l in open(x.reguli, encoding='utf-8').read().splitlines() if '=' in l and not l.startswith('#'))
	for nb in sorted(B):
		vb_ = B[nb]
		pb = fb.get(nb, '')
		na = nb
		va_ = A.get(na)
		vazute_a.add(na)
		if nb in CONSTRUIRE:
			feluri['CONSTRUIRE'].append(nb)
			continue
		if pb in upd:
			u = upd_fis.get(nb)
			if pb == 'enigma2-hdsatelit' and rev_cai and ((nb in rev_cai and vb_[0] == 'f' and (u is None or u[1][0] != 'f' or u[1][1] != vb_[5])) or (vb_[0] == 'd' and u is None and any(c.startswith(nb + '/') for c in rev_cai))):
				feluri['REVIZIE'].append(nb + (' (nou)' if u is None else ''))
				continue
			if u is None:
				feluri['ALTFEL'].append('%s (%s): nu e in pachetul actualizarii' % (nb, pb))
			elif vb_[0] == 'f' and u[1][0] == 'f' and u[1][1] == vb_[5]:
				feluri['ACTUALIZARE'].append(nb)
			elif vb_[0] in 'ld' and u[1][0] == vb_[0] and (vb_[0] == 'd' or u[1][1] == vb_[4]):
				egale += 1
			elif pb == 'enigma2-hdsatelit' and vb_[0] == 'f' and vb_[6] is not None and vb_[6][:4] == b'\x7fELF' and u[1][2] == b'\x7fELF':
				feluri['MASINA_E2'].append(nb)
			elif pb == 'enigma2-hdsatelit' and vb_[0] == 'f' and vb_[6] is None and u[1][2] == b'\x7fELF':
				feluri['MASINA_E2'].append(nb + ' (mare)')
			elif nb in CONFFILES_UPD and va_ is not None and va_[:4] == vb_[:4] and va_[5] == vb_[5]:
				# revizia r4: un fisier de configurare (conffiles) al unui pachet de sistem al actualizarii, schimbat de reteta
				# imaginii (de pilda etc/default/dropbear cu -R): ramas ca in A, cum il pastreaza opkg pe un V20 actualizat
				feluri['ACTUALIZARE'].append('%s (fisier de configurare al lui %s, ca in A)' % (nb, pb))
			else:
				feluri['ALTFEL'].append('%s (%s): altul decat in pachetul actualizarii' % (nb, pb))
			continue
		if pb.startswith('octagon-'):
			b_ = os.path.basename(nb)
			sume = prod.get(pb)
			if vb_[0] != 'f':
				egale += 1 if va_ and va_[:5] == vb_[:5] else 0
				feluri['PRODUCATOR'].append('%s (%s, %s)' % (nb, pb, 'legatura' if vb_[0] == 'l' else 'dosar'))
			elif nb in meta and meta[nb] == vb_[5]:
				feluri['PRODUCATOR'].append('%s (%s, = stratul meta-octagon)' % (nb, pb))
			elif sume is not None and vb_[5] in sume.get(b_, set()):
				feluri['PRODUCATOR'].append('%s (%s, = arhiva %s)' % (nb, pb, ARHIVE[pb][0]))
			elif pb == 'octagon-opengl-hisi3798mv200' and b_ == 'libMali.so' and vb_[6] is not None and b'libMali.so' in vb_[6]:
				feluri['PRODUCATOR'].append('%s (%s, soname pus de reteta cu patchelf --set-soname libMali.so)' % (nb, pb))
			elif nb in peticite and vb_[6] is not None and hashlib.md5(vb_[6]).hexdigest() == peticite[nb][0]:
				feluri['PRODUCATOR'].append('%s (%s, schimbat de stratul nostru: %s)' % (nb, pb, peticite[nb][1]))
			elif pb == 'octagon-buildimage' and b_ == 'mkupdate':
				feluri['PRODUCATOR'].append('%s (%s, programul din buildimage.zip al stratului meta-octagon)' % (nb, pb))
			else:
				feluri['ALTFEL'].append('%s (%s): nu e fisierul producatorului' % (nb, pb))
			continue
		if nb == 'etc/hdsatelit-model':
			rb = dict(l.split('=', 1) for l in vb_[6].decode().splitlines() if '=' in l and not l.startswith('#'))
			bune = all(rb.get(k) == v for k, v in reguli.items()) and rb.get('version') == x.versiune and \
				set(rb) == set(reguli) | {'version'}
			(feluri['REGULI'] if bune else feluri['ALTFEL']).append('%s: %s' % (nb, ' '.join(
				'%s=%s' % (k, rb[k]) for k in ('machine', 'boxtype', 'kernel_name', 'rootfs_name', 'version', 'confirmat') if k in rb)))
			continue
		if nb in CONTURI_FIS and va_ is not None and va_[0] == vb_[0] == 'f' and va_[1:4] == vb_[1:4] and \
				va_[6] is not None and vb_[6] is not None and va_[5] != vb_[5]:
			noi_, rau_ = conturi_explicate(nb, va_[6], vb_[6], [rx for f, rx, _m in expl if f == 'U'],
				[rx for f, rx, _m in expl if f == 'N'])
			if rau_ or not noi_:
				feluri['ALTFEL'].append('%s: %s' % (nb, rau_ or 'continut diferit, fara conturi noi'))
			else:
				feluri['CONTURI'].append('%s: %s (%s)' % (nb, ', '.join(noi_), '; '.join(
					m for f, rx, m in expl if f in 'UN' and any(rx.match(n.split()[0]) for n in noi_))))
			continue
		if nb == 'var/lib/opkg/status':
			continue
		if va_ is not None and va_[:5] == vb_[:5] and va_[5] == vb_[5]:
			egale += 1
			continue
		if va_ is not None and va_[0] == vb_[0] and va_[6] is not None and vb_[6] is not None and \
				schimba(va_[6], bool(VERSIUNE_IN.match(nb))) == vb_[6]:
			feluri['NUME'].append(nb)
			continue
		if va_ is not None and va_[0] == vb_[0] == 'l' and schimba(va_[4].encode()).decode() == vb_[4]:
			feluri['NUME'].append(nb + ' (legatura)')
			continue
		arh = sb.get(pb, {}).get('Architecture')
		if arh == MAS:
			feluri['MASINA'].append(nb); pe_pachet[pb] += 1
			continue
		if nb in GENERATE:
			feluri['GENERAT'].append(nb)
			continue
		if not pb and va_ is None and rc_explicat(nb, B, fb, 'B'):
			feluri['PACHET'].append('%s (legatura de pornire a unui pachet explicat)' % nb)
			continue
		if pb and va_ is not None and sa.get(pb, {}).get('Version') == sb.get(pb, {}).get('Version') and explicat('R', pb):
			feluri['PACHET'].append('%s (%s, aceeasi versiune construita din nou: %s)' % (nb, pb, explicat('R', pb)))
			pe_pachet[pb] += 1
			continue
		if va_ is not None and va_[5] and vb_[0] == 'f' and upx_egal(nb, va_[5]):
			feluri['UPX'].append('%s (%s): comprimat cu UPX, desfacut = A' % (nb, pb))
			continue
		if pb and pb not in sa and explicat('B', pb):
			feluri['PACHET'].append('%s (%s, numai in B)' % (nb, pb)); pe_pachet[pb] += 1
			continue
		if pb and pb in sa and sa[pb].get('Version') != sb.get(pb, {}).get('Version') and explicat('V', pb):
			feluri['PACHET'].append('%s (%s, alta versiune)' % (nb, pb)); pe_pachet[pb] += 1
			continue
		if not pb and va_ is None and vb_[0] == 'd':
			feluri['PACHET'].append('%s (dosar fara pachet, numai in B)' % nb)
			continue
		if OPKG.match(nb):
			feluri['PACHET'].append('%s (lista pachetelor imaginii)' % nb)
			continue
		if not pb and nb.startswith('usr/share/hdsatelit/licente/texte/') and nb.endswith('.gz') and nb in lic_b:
			# textele licentelor, facute de hds-licente.bbclass la constructie (fara pachet): pe SF8008 si textele
			# pachetelor masinii (octagon-*, libsdl ...); fiecare trebuie sa fie numit in lista.json a lui B
			feluri['PACHET'].append('%s (textul unei licente din lista.json)' % nb)
			continue
		feluri['ALTFEL'].append('%s (%s, %s): %s' % (nb, pb or 'fara pachet', arh or '?',
			'numai in B' if va_ is None else 'continut diferit'))
	# 3. fisierele numai in A
	for na in sorted(set(A) - vazute_a):
		pa = fa.get(na, '')
		arh = sa.get(pa, {}).get('Architecture')
		if pa in upd:
			if na not in upd_fis:
				feluri['ACTUALIZARE'].append('%s (scos de actualizare)' % na)
			elif pa == 'enigma2-hdsatelit' and na in rev_cai:
				feluri['REVIZIE'].append('%s (scos de revizie)' % na)
			else:
				feluri['ALTFEL'].append('%s (%s): in actualizare, dar nu in B' % (na, pa))
		elif arh == 'u57':
			feluri['MASINA'].append('%s (%s, numai in A)' % (na, pa)); pe_pachet[pa] += 1
		elif pa and pa not in sb and explicat('A', pa):
			feluri['PACHET'].append('%s (%s, numai in A)' % (na, pa)); pe_pachet[pa] += 1
		elif OPKG.match(na):
			feluri['PACHET'].append('%s (lista pachetelor imaginii)' % na)
		elif na in GENERATE:
			feluri['GENERAT'].append(na + ' (numai in A)')
		elif not pa and rc_explicat(na, A, fa, 'A'):
			feluri['PACHET'].append('%s (legatura de pornire a unui pachet explicat, numai in A)' % na)
		elif not pa and na.startswith('usr/share/hdsatelit/licente/texte/') and na.endswith('.gz') and na in lic_a:
			feluri['PACHET'].append('%s (textul unei licente din lista.json a lui A)' % na)
		elif not pa and A[na][0] == 'd':
			feluri['PACHET'].append('%s (dosar fara pachet, numai in A)' % na)
		else:
			feluri['ALTFEL'].append('%s: numai in A (%s)' % (na, pa or 'fara pachet'))
	scrie('egale (fel, drepturi, proprietar, tinta, SHA-256): %d' % egale)
	for k, v in feluri.items():
		scrie('%s: %d' % (k, len(v)))
		lim = 400 if k in ('PACHETE', 'ALTFEL', 'NUME', 'REGULI', 'PRODUCATOR', 'MASINA_E2') else 60
		for s in v[:lim]:
			scrie('   ' + s)
		if len(v) > lim:
			scrie('   ... (%d in plus)' % (len(v) - lim))
	scrie('pe pachet (MASINA, PACHET): %s' % ', '.join('%s %d' % kv for kv in sorted(pe_pachet.items())))
	rezultat = 'BUN' if not feluri['ALTFEL'] else 'DIFERENTE NEEXPLICATE: %d' % len(feluri['ALTFEL'])
	scrie('REZULTAT: %s' % rezultat)
	if x.iesire:
		open(x.iesire, 'w', encoding='utf-8', newline='\n').write('\n'.join(rand) + '\n')
	sys.exit(0 if not feluri['ALTFEL'] else 1)


if __name__ == '__main__':
	main()
