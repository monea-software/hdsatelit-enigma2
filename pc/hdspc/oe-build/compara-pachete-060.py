#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""compara-pachete-060.py: CRITERIUL imaginii 0.6.0 (pasul 8b din toata-constructia-060.sh), inainte de stick.

Imaginea 0.6.0 = ce ruleaza pe .122 (0.5.9 = imaginea 0.5.0 + actualizarile 1-9 din feed-050) plus numai versiunea
0.6.0. Se compara lista pachetelor din rootfs (nume si versiune, din var/lib/opkg/status al arhivei) cu
`opkg list-installed` luat de pe .122 (numai citire, fisierul dat cu --opkg-122). Diferentele ASTEPTATE, fiecare
verificata, nu numai numita:
  - enigma2-hdsatelit: 0.6.0+git0+<comiterea imaginii> fata de 0.5.9+git0+f78a148c8d; trece numai daca comiterea
    imaginii e f78a148c (proba, cu peticul versiunii) sau un urmas al ei care schimba fata de f78a148c NUMAI
    configure.ac si data/jurnal-versiuni.json (comiterea versiunii);
  - hdsatelit-skin: 0.1.0-r0 in imagine fata de 0.1.0-r0.hds<N> pe .122 (PKGR pus de confului actualizarii N);
    trece numai daca skinul (receptor/skin/src/usr) de la comiterea uneltelor din SURSA-060.txt e acelasi cu cel de la
    comiterea uneltelor actualizarii de pe .122 (ae221f4c, HDS_UNELTE_122);
  - ce depinde de DISTRO_VERSION (feedul, os-release, image-version): pachetele lor isi pastreaza versiunea (0.6.0 se
    vede in continut, nu in numele versiunii), deci aici nu apar; daca apar, se spun;
  - pachetele puse de mana pe .122 si care NU intra in imagine: emulatoarele enigma2-plugin-softcams-oscam si
    enigma2-plugin-softcams-oscam-emu (lista PE_MANA de mai jos).
  - pe alta masina (--masina, implicit HDS_MASINA sau u57; V40: u571, lotul imagine-060-v40): pachetele producatorului au
    alt nume si alta data (dinobot-<x>-u571 in imagine fata de dinobot-<x>-u57 pe .122, MASINA_PERECHI); perechea e
    explicata numai daca versiunea din imagine e cea de pe .122 cu data arhivei masinii (SRCDATE din retetele OE: la
    u571 20210727) in locul datei u57, aceeasi parte de dupa ea (-r2.hds1, -r3.hds1...).
Orice alta diferenta (pachet lipsa, pachet in plus, alta versiune) e NEEXPLICATA: codul de iesire 1, stickul nu se face.
In plus (numai raport, nu opreste, afara de skin): continutul pachetelor actualizarii de pe .122 (--feed, implicit
feed-050/actualizare-9) fata de fisierele lor din rootfs, cu md5 (la enigma2-hdsatelit se asteapta diferente in
etc/image-version, jurnalul versiunilor si binarul enigma2, care poarta versiunea); fisierele skinului trebuie sa fie
egale. Si md5-urile citite pe .122 (--md5-122) fata de rootfs, de stiut (skin.xml de pe .122 il rescrie paleta aleasa).
Folosire (WSL): python3 compara-pachete-060.py <rootfs.tar.bz2> --opkg-122 <opkg-122.txt> --sha <comiterea imaginii>
    [--sursa <meta-local-060/SURSA-060.txt>] [--feed <feed-050/actualizare-9>] [--md5-122 <fisier>] [--iesire <raport>]
"""
import argparse
import bz2
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile

RI = '$HDS_RADACINA/hdsatelit-image'
RU = '$HDS_RADACINA/hdsatelit-unelte'
C122 = 'f78a148c8d681b5af9128081881ea52256a0d1be'        # enigma2-hdsatelit de pe .122 (0.5.9)
U122 = os.environ.get('HDS_UNELTE_122', 'ae221f4c02ee69109ed3b3ddc7ba8a79e324e4f8')   # uneltele actualizarii 9
PE_MANA = {
	'enigma2-plugin-softcams-oscam': 'emulator pus de mana pe .122 (copia in copii-receptor-161/emulatoare-20261023); nu intra in imagine',
	'enigma2-plugin-softcams-oscam-emu': 'emulator pus de mana pe .122 (copia in copii-receptor-161/emulatoare-20261023); nu intra in imagine',
}
# fisierele lui enigma2-hdsatelit care poarta versiunea (difera de 0.5.9 chiar la aceeasi comitere)
E2_VERSIUNE = ('etc/image-version', 'usr/share/enigma2/jurnal-versiuni.json', 'usr/bin/enigma2')
# pachetele producatorului cu masina in nume (pe .122: masina u57) si data arhivei pe fiecare masina (SRCDATE din
# meta-dinobot la OE-Alliance 967608e7: dinobot-dvb-modules-<masina>.bb, dinobot-libs-..., dinobot-showiframe-...,
# dinobot-hihalt-...)
MASINA_PERECHI = ('dinobot-dvb-modules', 'dinobot-libs', 'dinobot-showiframe', 'dinobot-hihalt')
MASINA_DATE = {
	'u57': {'dinobot-dvb-modules': '20211209', 'dinobot-libs': '20210604', 'dinobot-showiframe': '20210604',
		'dinobot-hihalt': '20210604'},
	'u571': {'dinobot-dvb-modules': '20210727', 'dinobot-libs': '20210727', 'dinobot-showiframe': '20210727',
		'dinobot-hihalt': '20210727'},
}


def git(rep, *arg):
	r = subprocess.run(['git', '-c', 'safe.directory=' + rep, '-C', rep] + list(arg), capture_output=True, text=True)
	return r.returncode, r.stdout.strip()


def citeste_opkg_122(cale):
	p = {}
	for l in open(cale, encoding='utf-8', errors='replace'):
		l = l.rstrip('\n')
		if ' - ' not in l:
			continue
		n, v = l.split(' - ', 1)
		p[n.strip()] = v.split(' - ')[0].strip()
	return p


def desfa_ipk(cale):
	"""{cale: md5} din data.tar.* al unui .ipk (arhiva ar)"""
	d = open(cale, 'rb').read()
	if not d.startswith(b'!<arch>\n'):
		return None
	i = 8
	while i + 60 <= len(d):
		nume = d[i:i + 16].decode(errors='replace').strip().rstrip('/')
		marime = int(d[i + 48:i + 58].decode().strip())
		corp = d[i + 60:i + 60 + marime]
		i += 60 + marime + (marime & 1)
		if nume.startswith('data.tar'):
			t = tarfile.open(fileobj=io.BytesIO(corp), mode='r:*')
			rez = {}
			for m in t.getmembers():
				if m.isfile():
					rez[m.name.lstrip('./')] = hashlib.md5(t.extractfile(m).read()).hexdigest()
			return rez
	return None


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument('rootfs')
	ap.add_argument('--opkg-122', required=True)
	ap.add_argument('--sha', required=True, help='comiterea hdsatelit-image din care e construita imaginea')
	ap.add_argument('--sursa', default=os.path.expanduser('~/oe/build-enviroment/meta-local-060/SURSA-060.txt'))
	ap.add_argument('--feed', default='$HDS_RADACINA/copii-receptor-161/feed-050/actualizare-9')
	ap.add_argument('--md5-122', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
		'lucru-sesiune', 'pilot-26-09', 'imagine-060', 'md5-122-20261023.txt'))
	ap.add_argument('--iesire', default='')
	ap.add_argument('--masina', default=os.environ.get('HDS_MASINA', 'u57'),
		help='masina OE a imaginii (u57; la V40 u571): pachetele producatorului cu masina in nume')
	a = ap.parse_args()
	if a.masina not in MASINA_DATE:
		print('OPRIT: masina %s necunoscuta (stiu %s)' % (a.masina, ', '.join(sorted(MASINA_DATE))))
		return 2
	rand = []

	def scrie(x=''):
		rand.append(x); print(x)
	neexplicate = []

	scrie('CRITERIUL 0.6.0: pachetele din %s fata de .122 (%s)' % (a.rootfs, a.opkg_122))
	brut = open(a.rootfs, 'rb').read()
	scrie('rootfs md5 %s' % hashlib.md5(brut).hexdigest())
	t = tarfile.open(fileobj=io.BytesIO(bz2.decompress(brut)), mode='r:')
	del brut
	membri = {m.name.lstrip('./').rstrip('/'): m for m in t.getmembers()}

	def citeste(k):
		m = membri.get(k)
		f = t.extractfile(m) if m is not None and m.isfile() else None
		return f.read() if f else b''
	img = {}
	for bloc in citeste('var/lib/opkg/status').decode(errors='replace').split('\n\n'):
		c = dict(l.split(': ', 1) for l in bloc.splitlines() if ': ' in l and not l.startswith(' '))
		if 'Package' in c and 'installed' in c.get('Status', ''):
			img[c['Package']] = c.get('Version', '')
	r122 = citeste_opkg_122(a.opkg_122)
	scrie('pachete: %d in imagine, %d pe .122' % (len(img), len(r122)))
	if not img or not r122:
		scrie('OPRIT: o lista e goala'); return 2
	# comiterile
	rc, sha = git(RI, 'rev-parse', '--verify', a.sha + '^{commit}')
	if rc:
		scrie('OPRIT: comiterea %s nu exista in hdsatelit-image' % a.sha); return 2
	c10 = sha[:10]
	su = ''
	try:
		m_ = re.search(r'(?m)^hdsatelit-unelte: ([0-9a-f]{40}) ', open(a.sursa, encoding='utf-8').read())
		su = m_.group(1) if m_ else ''
	except OSError:
		pass
	scrie('imaginea: %s; uneltele (SURSA-060.txt): %s' % (sha, su or 'NECITITE'))

	def e2_explicat(vi, v122):
		if vi != '0.6.0+git0+%s-r0' % c10:
			return None
		if v122 != '0.5.9+git0+%s-r0' % C122[:10]:
			return None
		if sha == C122:
			return 'aceeasi comitere %s ca pe .122; versiunea 0.6.0 din peticul de proba' % C122[:10]
		rc_, _ = git(RI, 'merge-base', '--is-ancestor', C122, sha)
		rc2, fis = git(RI, 'diff', '--name-only', C122, sha)
		if rc_ == 0 and rc2 == 0 and sorted(fis.split()) == ['configure.ac', 'data/jurnal-versiuni.json']:
			return 'comiterea versiunii %s, dupa %s, schimba numai configure.ac si jurnalul versiunilor' % (c10, C122[:10])
		return None

	def skin_explicat(vi, v122):
		if vi != '0.1.0-r0' or not re.fullmatch(r'0\.1\.0-r0\.hds\d+', v122):
			return None
		if not su:
			return None
		rc_, _ = git(RU, 'diff', '--quiet', U122, su, '--', 'receptor/skin/src/usr')
		if rc_ == 0:
			return 'PKGR %s pus de confului actualizarii; skinul de la %s = cel de la %s (actualizarea de pe .122)' % (
				v122.split('-', 1)[1], su[:8], U122[:8])
		return None
	EXPLICA = {'enigma2-hdsatelit': e2_explicat, 'hdsatelit-skin': skin_explicat}
	# pe alta masina: perechea dinobot-<x>-<masina> (imaginea) / dinobot-<x>-u57 (.122) se compara ca un singur rand
	pereche = {}
	if a.masina != 'u57':
		for baza in MASINA_PERECHI:
			pi, p1 = '%s-%s' % (baza, a.masina), '%s-u57' % baza
			if pi in img and p1 in r122 and p1 not in img and pi not in r122:
				pereche[pi] = p1

		def masina_explicat(baza, vi, v1):
			d57, dm = MASINA_DATE['u57'][baza], MASINA_DATE[a.masina][baza]
			if v1.count(d57) == 1 and vi == v1.replace(d57, dm):
				return 'pachetul producatorului pentru masina %s (arhiva %s), pereche cu %s-u57 %s de pe .122' % (
					a.masina, dm, baza, v1)
			return None
		scrie('masina %s: perechi de pachete ale producatorului: %s' % (a.masina, ', '.join(
			'%s / %s' % (x, y) for x, y in sorted(pereche.items())) or 'niciuna'))
	scrie('')
	scrie('%-48s %-40s %-40s %s' % ('pachetul', 'imaginea 0.6.0', '.122 (0.5.9)', 'verdict'))
	egale = 0
	for p in sorted(set(img) | set(r122)):
		if p in pereche.values():
			continue
		vi, v1 = img.get(p), r122.get(p)
		if p in pereche:
			v1 = r122.get(pereche[p])
			baza = p[:-len('-' + a.masina)]
			ex = masina_explicat(baza, vi, v1)
			if ex:
				v = 'explicat: ' + ex
			else:
				v = 'NEEXPLICAT'
				neexplicate.append(p)
			scrie('%-48s %-40s %-40s %s' % (p + ' / ' + pereche[p], vi or '-', v1 or '-', v))
			continue
		if vi is not None and vi == v1:
			egale += 1
			continue
		if vi is None and p in PE_MANA:
			v = 'explicat: ' + PE_MANA[p]
		elif vi is not None and v1 is not None and p in EXPLICA and EXPLICA[p](vi, v1):
			v = 'explicat: ' + EXPLICA[p](vi, v1)
		else:
			v = 'NEEXPLICAT'
			neexplicate.append(p)
		scrie('%-48s %-40s %-40s %s' % (p, vi or '-', v1 or '-', v))
	scrie('egale (nume si versiune): %d; diferite: %d, din care neexplicate: %d' % (
		egale, len(set(img) | set(r122)) - len(pereche) - egale, len(neexplicate)))
	# continutul pachetelor actualizarii de pe .122 fata de rootfs
	scrie('')
	scrie('continutul pachetelor din %s fata de rootfs (md5 pe fisier):' % a.feed)
	skin_rau = 0
	for rad, _, fis in sorted(os.walk(a.feed)):
		for f in sorted(fis):
			if not f.endswith('.ipk'):
				continue
			pk = f.split('_', 1)[0]
			con = desfa_ipk(os.path.join(rad, f))
			if con is None:
				scrie('   %s: nu se poate desface' % f)
				continue
			eg, dif = 0, []
			for k, m in sorted(con.items()):
				if hashlib.md5(citeste(k)).hexdigest() == m:
					eg += 1
				else:
					dif.append(k)
			ast = [k for k in dif if pk == 'enigma2-hdsatelit' and (k in E2_VERSIUNE)]
			alte = [k for k in dif if k not in ast]
			scrie('   %-36s %4d fisiere: %4d egale, %d diferite%s%s' % (
				pk, len(con), eg, len(dif), (' (%d asteptate: versiunea)' % len(ast)) if ast else '',
				(': ' + ' '.join(alte[:6]) + (' ...' if len(alte) > 6 else '')) if alte else ''))
			if pk == 'hdsatelit-skin' and dif:
				skin_rau += len(dif)
	if skin_rau:
		scrie('NEEXPLICAT: %d fisiere ale skinului difera de pachetul de pe .122' % skin_rau)
		neexplicate.append('hdsatelit-skin (continut)')
	# md5-urile citite pe .122
	scrie('')
	scrie('md5 citite pe .122 (%s) fata de rootfs, de stiut:' % a.md5_122)
	try:
		for l in open(a.md5_122, encoding='utf-8'):
			p_ = l.split()
			if len(p_) == 2:
				k = p_[1].lstrip('/')
				m = membri.get(k)
				while m is not None and m.issym():
					k = os.path.normpath(os.path.join(os.path.dirname(k), m.linkname)).lstrip('/') if not m.linkname.startswith('/') else m.linkname.lstrip('/')
					m = membri.get(k)
				h = hashlib.md5(citeste(k)).hexdigest()
				scrie('   %-48s %s' % (p_[1], 'egal' if h == p_[0] else 'diferit' + (
					' (asteptat: versiunea)' if p_[1].lstrip('/') in E2_VERSIUNE else ' (skin.xml: paleta aleasa pe .122 rescrie <colors>)'
					if p_[1].endswith('skin.xml') else '')))
	except OSError:
		scrie('   fisierul nu se poate citi')
	scrie('')
	scrie('REZULTAT: %s' % ('BUN, toate diferentele explicate' if not neexplicate else
		'OPRIT, %d diferente neexplicate: %s' % (len(neexplicate), ' '.join(neexplicate))))
	if a.iesire:
		with open(a.iesire, 'w', encoding='utf-8') as f:
			f.write('\n'.join(rand) + '\n')
	return 1 if neexplicate else 0


if __name__ == '__main__':
	sys.exit(main())
