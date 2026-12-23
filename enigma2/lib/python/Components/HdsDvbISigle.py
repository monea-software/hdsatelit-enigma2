# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Service logo signaled by the DVB-I list, without download in the parser."""
from urllib.parse import urljoin, urlsplit



def comprimaPng(date):
	"""Recompress only large, already validated PNGs, without changing pixels."""
	if len(date) < 512 * 1024 or not date.startswith(b'\x89PNG\r\n\x1a\n'):
		return date
	import struct
	import zlib
	poz, bucati, comprimat = 8, [], []
	while poz + 12 <= len(date):
		n = struct.unpack('>I', date[poz:poz + 4])[0]
		tip = date[poz + 4:poz + 8]
		b = date[poz + 8:poz + 8 + n]
		bucati.append((tip, b))
		if tip == b'IDAT':
			comprimat.append(b)
		poz += n + 12
	try:
		d = zlib.decompressobj()
		pixeli = d.decompress(b''.join(comprimat), 5 * 1024 * 1024)
		if not d.eof or d.unconsumed_tail:
			return date
		mic = zlib.compress(pixeli, 6)
	except zlib.error:
		return date
	if len(mic) >= sum(len(b) for b in comprimat) * .9:
		return date
	rez, pus = [date[:8]], False
	for tip, b in bucati:
		if tip == b'IDAT':
			if pus:
				continue
			b, pus = mic, True
		rez.append(struct.pack('>I', len(b)) + tip + b + struct.pack('>I', zlib.crc32(tip + b) & 0xffffffff))
	return b''.join(rez)


def _nume(el):
	return el.tag.rsplit('}', 1)[-1]


def din_element(serviciu, instanta, baza):
	for parinte in (instanta, serviciu):
		if parinte is None:
			continue
		for related in parinte:
			if _nume(related) != 'RelatedMaterial':
				continue
			if not any(_nume(e) == 'HowRelated' and
				e.get('href', '').startswith('urn:dvb:metadata:cs:HowRelatedCS:') and
				e.get('href', '').endswith(':1001.2') for e in related.iter()):
				continue
			for el in related.iter():
				if _nume(el).lower() != 'mediauri' or el.get('contentType', '').lower() not in ('image/png', 'image/jpeg'):
					continue
				url = urljoin(baza, (el.text or '').strip())
				try:
					p = urlsplit(url)
					if p.scheme in ('http', 'https') and p.hostname and not p.username and not p.password and len(url) <= 2048:
						return url
				except ValueError:
					pass
	return ''
