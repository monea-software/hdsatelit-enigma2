# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Isolated HDS catalog reader. Standard library only, no E2 dependencies.

Protocol 1 uses length-prefixed UTF-8 JSON (uint32 big endian, up to 32768 bytes)
and 2048-character text fragments. The reader never writes files. Only the
build-time --index operation writes a seek table next to the installed catalog.
"""
import json
import os
import struct
import sys
import time

MESAJ_MAX = 32768
FISIER_MAX = 128 * 1024 * 1024
FRAGMENT = 2048


def amprenta(cale):
	s = os.stat(cale)
	return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def cheie_build(build):
	if not isinstance(build, str) or not build.isascii() or not build.isdigit():
		return None
	if len(build) == 16:
		return int(build[0]), int(build[1]), int(build[2]), int(build[3]), build[4:]
	if len(build) == 19:
		return int(build[0]), int(build[1:3]), int(build[3:5]), int(build[5:7]), build[7:]
	return None


def catalog(cale):
	"""Citirea, parsarea, validarea si sortarea raman exclusiv in acest proces."""
	try:
		with open(cale, 'rb') as f:
			if os.fstat(f.fileno()).st_size > FISIER_MAX:
				raise ValueError('catalog prea mare')
			brut = f.read(FISIER_MAX + 1)
		if len(brut) > FISIER_MAX:
			raise ValueError('catalog prea mare')
		date = json.loads(brut.decode('utf-8'))
	except (OSError, UnicodeError, ValueError, RecursionError):
		return []
	if not isinstance(date, dict) or not isinstance(date.get('versiuni'), list):
		return []
	rez = []
	for v in date['versiuni']:
		if not isinstance(v, dict) or cheie_build(v.get('build')) is None:
			continue
		if not isinstance(v.get('versiune'), str) or not v['versiune'] or not isinstance(v.get('intrari'), list):
			continue
		intrari = []
		for x in v['intrari']:
			if not isinstance(x, dict) or x.get('fel') not in ('nou', 'reparat', 'imbunatatit'):
				continue
			if any(not isinstance(x.get(k), str) or not x[k].strip() for k in ('ro', 'en')):
				continue
			intrari.append(dict((k, t) for k, t in x.items() if isinstance(t, str)))
		rez.append({'versiune': v['versiune'], 'build': v['build'],
			'data': v.get('data') if isinstance(v.get('data'), str) else '', 'intrari': intrari})
	rez.sort(key=lambda v: cheie_build(v['build']), reverse=True)
	return rez


def scrie(iesire, mesaj):
	brut = json.dumps(mesaj, ensure_ascii=True, separators=(',', ':')).encode('ascii')
	if len(brut) > MESAJ_MAX:
		raise ValueError('mesaj prea mare')
	iesire.write(struct.pack('!I', len(brut)))
	iesire.write(brut)


def camp(iesire, cheie, valoare):
	# Inclusiv cheile necunoscute ale intrarilor sunt pastrate fara mesaje mari.
	if len(cheie) <= FRAGMENT and len(valoare) <= FRAGMENT:
		scrie(iesire, ['valoare', cheie, valoare])
		return
	scrie(iesire, ['camp'])
	for fel, text in (('cheie', cheie), ('text', valoare)):
		for i in range(0, len(text), FRAGMENT):
			scrie(iesire, [fel, text[i:i + FRAGMENT]])
	scrie(iesire, ['sfarsit_camp'])


def indexeaza(cale):
	"""Build a tiny seek table for the installed JSON. No duplicate translations."""
	import hashlib
	import re
	with open(cale, 'rb') as f:
		raw = f.read()
	rows = catalog(cale)
	decoded = raw.decode('utf-8')
	decoder = json.JSONDecoder()
	starts = re.finditer(r'"intrari"\s*:\s*\[\s*', decoded)
	blocks = {}
	pos = offset = 0
	for v, start in zip(json.loads(decoded)['versiuni'], starts):
		cursor = start.end()
		parts = []
		for i, entry in enumerate(v['intrari']):
			value, end = decoder.raw_decode(decoded, cursor)
			if value != entry:
				raise ValueError('Invalid journal entry')
			if i % 24 == 0:
				pos, offset = cursor, offset + len(decoded[pos:cursor].encode('utf-8'))
				begin = offset
			if i % 24 == 23 or i + 1 == len(v['intrari']):
				pos, offset = end, offset + len(decoded[pos:end].encode('utf-8'))
				parts.append((begin, offset - begin, hashlib.sha256(raw[begin:offset]).hexdigest()))
			cursor = end + re.match(r'\s*,?\s*', decoded[end:end + 1024]).end()
		blocks[v['build']] = parts
	meta = [dict(v, intrari=len(v['intrari']), parts=blocks[v['build']]) for v in rows]
	with open(cale + '.idx', 'w', encoding='utf-8') as f:
		json.dump([len(raw), meta], f, separators=(',', ':'))


def main():
	if len(sys.argv) == 3 and sys.argv[1] == '--index':
		indexeaza(sys.argv[2])
		return 0
	try:
		os.nice(19)
	except (AttributeError, OSError):
		pass
	if os.name == 'nt':
		# Windows: procesul este lansat deja cu BELOW_NORMAL_PRIORITY_CLASS.
		import msvcrt
		msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
		msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
	intrare, iesire = sys.stdin.buffer, sys.stdout.buffer
	antet = intrare.read(4)
	if len(antet) != 4:
		return 2
	lungime = struct.unpack('!I', antet)[0]
	if not 0 < lungime <= 8192:
		return 2
	cerere = json.loads(intrare.read(lungime).decode('utf-8'))
	if set(cerere) != {'protocol', 'id', 'cale'} or cerere['protocol'] != 1:
		return 2
	cale, ident = cerere['cale'], cerere['id']
	if not isinstance(cale, str) or len(cale) > 4096 or not os.path.isabs(cale):
		return 2
	if not isinstance(ident, str) or len(ident) > 64:
		return 2
	inceput = time.monotonic()
	try:
		semn = amprenta(cale)
	except OSError:
		semn = None
	date = catalog(cale) if semn is not None else []
	scrie(iesire, ['inceput', 1, ident, os.getpid(), semn])
	for v in date:
		scrie(iesire, ['versiune'])
		for k in ('versiune', 'build', 'data'):
			camp(iesire, k, v[k])
		for x in v['intrari']:
			scrie(iesire, ['intrare'])
			for k, t in x.items():
				camp(iesire, k, t)
			scrie(iesire, ['sfarsit_intrare'])
		scrie(iesire, ['sfarsit_versiune'])
	scrie(iesire, ['gata', ident, len(date), sum(len(v['intrari']) for v in date),
		time.monotonic() - inceput])
	iesire.flush()
	return 0


if __name__ == '__main__':
	try:
		sys.exit(main())
	except Exception:
		sys.exit(2)
