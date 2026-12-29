#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""compara-rootfs-modele.py: doua rootfs.tar.bz2 ale aceleiasi imagini, fisier cu fisier (lotul imagine-060-v30).

Cu el se arata ca imaginea pentru alt model din aceeasi masina (V30 pe u57) e imaginea V20 cu alt nume, ca la imaginile
publice ale altor echipe, si ca o constructie V20 refacuta din stratul nou e aceeasi cu 0.6.0. Numai citire: arhivele se
citesc pe rand (fara desfacere pe disc), fiecare intrare cu felul, drepturile, proprietarul, tinta legaturii si SHA-256.

Felurile diferentelor:
  NUME       continutul din B = continutul din A cu numele modelului schimbat (viper4kv20 -> <model>, "Amiko Viper 4K
             V20" -> numele modelului); se asteapta numai la alt model;
  REGULI     etc/hdsatelit-model: aceleasi randuri, cu numele schimbat, plus upd_path= si confirmat=nu ale modelului;
  STARE      var/lib/opkg/status: acelasi continut fara Installed-Time (ora instalarii in rootfs), cu numele schimbat si cu
             sumele md5 ale fisierelor de configurare (Conffiles) din felul NUME luate din B;
  CONSTRUIRE fisierele facute la fiecare constructie a rootfs-ului (--construire, implicit lista de mai jos), care
             poarta ora constructiei;
  ALTFEL     orice alta diferenta, si orice fisier numai intr-una din arhive: cod de iesire 1.
Folosire (WSL sau PC): python3 compara-rootfs-modele.py <rootfs A (V20 0.6.0)> <rootfs B> --model <MACHINEBUILD al lui B>
    [--model-a viper4kv20] [--construire <cale> ...] [--iesire <raport>]
"""
import argparse
import hashlib
import re
import sys
import tarfile

NUME = {'viper4kv20': 'Amiko Viper 4K V20', 'viper4kv30': 'Amiko Viper 4K V30', 'viper4kv40': 'Amiko Viper 4K V40'}
# facute la do_rootfs, cu ora constructiei (rootfs-postcommands: /etc/timestamp, /etc/version; fake-hwclock: ora salvata)
CONSTRUIRE = ('etc/timestamp', 'etc/version', 'etc/fake-hwclock.data')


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


def schimba_numele(date, model_a, model_b):
	if model_a == model_b:
		return date
	date = date.replace(NUME[model_a].encode(), NUME[model_b].encode())
	return date.replace(model_a.encode(), model_b.encode())


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument('a')
	ap.add_argument('b')
	ap.add_argument('--model', required=True, help='MACHINEBUILD al lui B')
	ap.add_argument('--model-a', default='viper4kv20')
	ap.add_argument('--construire', nargs='*', default=list(CONSTRUIRE))
	ap.add_argument('--iesire', default='')
	x = ap.parse_args()
	if x.model not in NUME or x.model_a not in NUME:
		sys.exit('model necunoscut (stiu %s)' % ', '.join(sorted(NUME)))
	rand = []

	def scrie(s=''):
		rand.append(s)
		print(s)
	scrie('Rootfs A (%s): %s' % (x.model_a, x.a))
	scrie('Rootfs B (%s): %s' % (x.model, x.b))
	A, B = citeste(x.a), citeste(x.b)
	scrie('intrari: A %d, B %d' % (len(A), len(B)))
	feluri = {'NUME': [], 'REGULI': [], 'STARE': [], 'CONSTRUIRE': [], 'ALTFEL': []}
	stare = None
	egale = 0
	for n in sorted(set(A) | set(B)):
		if n not in A or n not in B:
			feluri['ALTFEL'].append('%s: numai in %s' % (n, 'A' if n in A else 'B'))
			continue
		fa, fb = A[n], B[n]
		if fa[:5] != fb[:5]:
			# felul, drepturile, proprietarul sau tinta legaturii
			ta = schimba_numele(fa[4].encode(), x.model_a, x.model).decode()
			if fa[:4] == fb[:4] and ta == fb[4]:
				feluri['NUME'].append('%s (legatura)' % n)
			else:
				feluri['ALTFEL'].append('%s: %r fata de %r' % (n, fa[:5], fb[:5]))
			continue
		if fa[5] == fb[5]:
			egale += 1
			continue
		if n in x.construire:
			feluri['CONSTRUIRE'].append(n)
			continue
		if fa[6] is None or fb[6] is None:
			feluri['ALTFEL'].append('%s: fisier mare diferit' % n)
			continue
		ca = schimba_numele(fa[6], x.model_a, x.model)
		cb = fb[6]
		if n == 'etc/hdsatelit-model':
			ra = [l for l in ca.decode('utf-8', 'replace').splitlines()]
			rb = [l for l in cb.decode('utf-8', 'replace').splitlines()]
			extra = [l for l in rb if l not in ra]
			lipsa = [l for l in ra if l not in rb]
			bune = all(re.fullmatch(r'upd_path=/amiko/[a-z0-9]+|confirmat=nu', l) for l in extra)
			if not lipsa and bune and [l for l in rb if l in ra] == ra:
				feluri['REGULI'].append('%s: in plus %s' % (n, ', '.join(extra) or 'nimic'))
			else:
				feluri['ALTFEL'].append('%s: lipsesc %r, in plus %r' % (n, lipsa, extra))
			continue
		if n == 'var/lib/opkg/status':
			stare = (ca, cb)   # se hotaraste dupa bucla, cand se stiu fisierele de felul NUME
			continue
		if ca == cb:
			feluri['NUME'].append(n)
		else:
			feluri['ALTFEL'].append('%s: continut diferit' % n)
	if stare is not None:
		ca, cb = (re.sub(rb'(?m)^Installed-Time: [0-9]+\n', b'', s) for s in stare)
		schimbate = []
		for nume in feluri['NUME']:
			if A[nume][6] is not None and B[nume][6] is not None:
				va, vb = hashlib.md5(A[nume][6]).hexdigest().encode(), hashlib.md5(B[nume][6]).hexdigest().encode()
				rand_a = b' /' + nume.encode() + b' ' + va + b'\n'
				if rand_a in ca:
					ca = ca.replace(rand_a, b' /' + nume.encode() + b' ' + vb + b'\n')
					schimbate.append(nume)
		if ca == cb:
			feluri['STARE'].append('var/lib/opkg/status (fara Installed-Time%s%s)' % (
				', cu numele schimbat' if x.model != x.model_a else '',
				'; Conffiles cu md5 noi la ' + ', '.join(schimbate) if schimbate else ''))
		else:
			feluri['ALTFEL'].append('var/lib/opkg/status: difera si fara Installed-Time si sumele fisierelor de nume')
	scrie('egale (fel, drepturi, proprietar, tinta, SHA-256): %d' % egale)
	for k in ('NUME', 'REGULI', 'STARE', 'CONSTRUIRE', 'ALTFEL'):
		scrie('%s: %d' % (k, len(feluri[k])))
		for s in feluri[k]:
			scrie('   ' + s)
	if x.model == x.model_a and feluri['NUME']:
		feluri['ALTFEL'] += ['(acelasi model, dar diferente de nume) ' + s for s in feluri['NUME']]
	rezultat = 'BUN' if not feluri['ALTFEL'] else 'DIFERENTE NEEXPLICATE: %d' % len(feluri['ALTFEL'])
	scrie('REZULTAT: %s' % rezultat)
	if x.iesire:
		open(x.iesire, 'w', encoding='utf-8', newline='\n').write('\n'.join(rand) + '\n')
	sys.exit(0 if not feluri['ALTFEL'] else 1)


if __name__ == '__main__':
	main()
