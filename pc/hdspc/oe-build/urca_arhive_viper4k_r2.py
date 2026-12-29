#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""urca_arhive_viper4k_r2.py: urca arhiva FINALA r2 pentru Amiko Viper 4K V10 pe VPS:
/var/www/stb/descarcari/amiko-viper-4k-v10/<zip> si SHA256SUMS.
Verifica marimea si sha256 local, scp in .part, sha256sum pe server, mv atomic, permisiuni 644,
actualizare SHA256SUMS si verificare prin curl HTTPS.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

sys.path.insert(0, r'$HDS_RADACINA/hdsatelit-unelte\unelte\stb')
from publica_liste import VPS, SSH_O  # noqa: E402

IDENT = 'amiko-viper-4k-v10'
PUB = r'$HDS_RADACINA/copii-receptor-161\imagine-060-v10-r2\public'
RAD = '/var/www/stb/descarcari'
SITE = 'https://stb.hdsatelit.com/descarcari'


def sha(cale):
	h = hashlib.sha256()
	with open(cale, 'rb') as f:
		for b in iter(lambda: f.read(1 << 20), b''):
			h.update(b)
	return h.hexdigest()


def ssh(cmd):
	r = subprocess.run(['ssh'] + SSH_O + [VPS, cmd], capture_output=True, text=True)
	return r.returncode, r.stdout.strip(), r.stderr.strip()


def scp(local, dest):
	r = subprocess.run(['scp', '-q'] + SSH_O + [local, '%s:%s' % (VPS, dest)], capture_output=True, text=True)
	if r.returncode != 0:
		raise SystemExit('scp a cazut (%s): %s' % (dest, r.stderr.strip()))


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument('--chiar', action='store_true')
	x = ap.parse_args()

	info_path = os.path.join(PUB, 'info.json')
	if not os.path.exists(info_path):
		raise SystemExit('info.json nu exista in %s' % PUB)
	info = json.load(open(info_path, encoding='utf-8'))
	zipn, marime, suma = info['fisier'], info['marime'], info['sha256']
	print('== viper4k: %s, %d o, sha256 %s' % (zipn, marime, suma))
	if info.get('proba'):
		raise SystemExit('info.json are "proba": arhiva probei nu se publica')
	if info.get('revizie') != 'r2' or not zipn.startswith('hdsatelit-0.6.8-r2-viper4k-') or not zipn.endswith('.zip'):
		raise SystemExit('info.json nu e al arhivei r2 pentru viper4k: %s' % zipn)
	z = os.path.join(PUB, zipn)
	if not os.path.exists(z) or os.path.getsize(z) != marime or sha(z) != suma:
		raise SystemExit('zip-ul nu are marimea sau suma din info.json')
	ss = open(os.path.join(PUB, 'SHA256SUMS'), encoding='utf-8').read()
	if ss != '%s  %s\n' % (suma, zipn):
		raise SystemExit('SHA256SUMS nu e randul zip-ului')
	print('   local: marimea si suma bune; SHA256SUMS bun')

	d = '%s/%s' % (RAD, IDENT)
	c, o, e = ssh('ls -la %s 2>&1' % d)
	print('   pe server acum (%s):\n      %s' % (d, o.replace('\n', '\n      ')))
	if not x.chiar:
		print('   USCAT: s-ar urca %s si SHA256SUMS in %s' % (zipn, d))
		return

	c, o, e = ssh('install -d -o root -g root -m 755 %s' % d)
	if c:
		raise SystemExit('install -d: %s' % e)
	scp(z, '%s/%s.part' % (d, zipn))
	c, o, e = ssh('sha256sum %s/%s.part' % (d, zipn))
	if c or o.split()[0] != suma:
		raise SystemExit('suma pe server alta: %s %s' % (o, e))
	c, o, e = ssh('cd %s && mv -f %s.part %s && chown root:root %s && chmod 644 %s' % (d, zipn, zipn, zipn, zipn))
	if c:
		raise SystemExit('mv: %s' % e)
	c, vechi, e = ssh('cd %s && cat SHA256SUMS 2>/dev/null; echo; ls -1' % d)
	parti = vechi.split('\n\n', 1)
	pe_server = set(parti[1].split()) if len(parti) > 1 else set()
	alte = [l for l in parti[0].splitlines() if len(l.split()) == 2 and l.split()[1] != zipn and l.split()[1] in pe_server]
	ss_nou = os.path.join(os.environ.get('TEMP', '.'), 'r2-SHA256SUMS-viper4k')
	open(ss_nou, 'w', newline='\n').write(ss + ''.join(l + '\n' for l in alte))
	if alte:
		print('   SHA256SUMS pastreaza si: %s' % ', '.join(l.split()[1] for l in alte))
	scp(ss_nou, '%s/SHA256SUMS.part' % d)
	os.remove(ss_nou)
	c, o, e = ssh('cd %s && mv -f SHA256SUMS.part SHA256SUMS && chown root:root SHA256SUMS && chmod 644 SHA256SUMS && sha256sum -c SHA256SUMS' % d)
	print('   pe server: %s' % (o or e))
	if c:
		raise SystemExit('sha256sum -c pe server a cazut')
	u = '%s/%s/%s' % (SITE, IDENT, zipn)
	r = subprocess.run(['curl', '-sI', '-H', 'Cache-Control: no-cache', u], capture_output=True, text=True)
	ant = dict(l.split(': ', 1) for l in r.stdout.replace('\r', '').splitlines()[1:] if ': ' in l)
	ant = {k.lower(): v for k, v in ant.items()}
	prim = (r.stdout.splitlines() or [''])[0].strip()
	print('   %s: %s, %s, Content-Length %s' % (u, prim, ant.get('content-type'), ant.get('content-length')))
	if ' 200' not in prim or int(ant.get('content-length') or 0) != marime:
		raise SystemExit('https nu da arhiva intreaga')
	r = subprocess.run(['curl', '-s', '%s/%s/SHA256SUMS' % (SITE, IDENT)], capture_output=True, text=True)
	print('   SHA256SUMS prin https:\n%s' % r.stdout.strip())


if __name__ == '__main__':
	main()
