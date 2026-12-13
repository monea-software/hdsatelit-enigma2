# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Inventar local, separat de sursele IPTV. Nicio adresa de flux nu paraseste cititorul."""
import os
import re
import stat
import threading
import time
from urllib.parse import unquote

T_TITLU = "Buchete IPTV existente"
T_ZERO = "Nu ai surse în aplicație. Buchetele importate rămân în Favorite."
T_GOL = "Nu am găsit buchete cu servicii IPTV în Favorite."
T_CITESTE = "Se caută buchetele IPTV din Favorite..."
T_LIMITA = "Unele buchete nu au putut fi verificate complet. Le poți deschide din Favorite."
T_DESCHIDE = "OK: deschide buchetul din Favorite."
MAX_INDEX = 1024 * 1024
MAX_BUCHET = 16 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_FISIERE = 512
MAX_RAND = 8192
_FISIER = re.compile(r'^(?:userbouquet|subbouquet)\.[^/\\:\x00-\x1f"\x7f]+\.(?:tv|radio)$', re.UNICODE)
_LEGATURA = re.compile(r'^#SERVICE\s+1:7:[^\r\n]*?FROM BOUQUET "([^"]+)" ORDER BY bouquet\s*$')
_SCHEMA = re.compile(r'^(?:https?|rtsp|rtmp|rtmps|udp|rtp|mms)://', re.I)


def numePublic(text):
	# Un nume poate fi chiar o adresa. Nu o aratam si nu o pastram in vedere.
	text = " ".join(str(text).split())[:256]
	text = re.sub(r'(?i)\b(?:https?|rtsp|rtmp|rtmps|udp|rtp|mms)(?::|%3a)\S+', '[...]', text)
	# O referinta malformata cu ':' necodificat poate lasa numai coada userinfo drept nume.
	return re.sub(r'\S+@\S+/\S+', '[...]', text)


def caleIP(cale):
	return bool(_SCHEMA.match(unquote(cale or '')))


def referinta(fisier, tip):
	if tip not in ('tv', 'radio') or not _FISIER.fullmatch(fisier) or not fisier.endswith('.' + tip):
		raise ValueError('buchet invalid')
	return '1:7:%s:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % ('2' if tip == 'radio' else '1', fisier)


class Inventar:
	"""stare() nu face I/O. Un singur fir verifica semnele si publica o vedere completa."""
	def __init__(self, director='/etc/enigma2', interval=2.0):
		self.director = director
		self.interval = interval
		self._lacat = threading.Lock()
		self._fir = None
		self._urmator = 0
		self._gata = False
		self._randuri = ()
		self._incomplet = False
		self._versiune = 0
		self._semne = None
		self._memorie = {}

	def stare(self):
		with self._lacat:
			if (self._fir is None or not self._fir.is_alive()) and time.monotonic() >= self._urmator:
				self._urmator = time.monotonic() + self.interval
				self._fir = threading.Thread(target=self._lucru, name='HdsIptvBuchete', daemon=True)
				self._fir.start()
			return dict(buchete=[dict(r) for r in self._randuri], gata=self._gata,
				incomplet=self._incomplet, versiune=self._versiune)

	def _semn(self, fisier):
		try:
			st = os.lstat(os.path.join(self.director, fisier))
			if not stat.S_ISREG(st.st_mode):
				return None
			return st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino
		except OSError:
			return None

	def _randuriFisier(self, fisier, maxim, buget):
		cale = os.path.join(self.director, fisier)
		if self._semn(fisier) is None:
			raise OSError('fisier indisponibil')
		fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
		if not stat.S_ISREG(os.fstat(fd).st_mode):
			os.close(fd)
			raise OSError('fisier neregulat')
		with os.fdopen(fd, 'rb') as f:
			total = 0
			while True:
				rand = f.readline(min(MAX_RAND + 1, maxim - total + 1))
				if not rand:
					break
				total += len(rand)
				buget[0] -= len(rand)
				if len(rand) > MAX_RAND or total > maxim or buget[0] < 0:
					raise ValueError('limita citirii')
				yield rand.decode('utf-8', 'replace').rstrip('\r\n')

	def _buchet(self, fisier, tip, buget):
		semn = self._semn(fisier)
		vechi = self._memorie.get(fisier)
		if vechi and vechi[0] == semn:
			return vechi[1], vechi[2]
		nume, ip, alte, incomplet = '', 0, 0, False
		try:
			for nr, rand in enumerate(self._randuriFisier(fisier, MAX_BUCHET, buget)):
				if nr and nr % 256 == 0:
					time.sleep(.001)
				if rand.startswith('#NAME '):
					nume = numePublic(rand[6:])
				elif rand.startswith('#SERVICE '):
					p = rand[9:].split(':', 10)
					try:
						if len(p) != 11 or any(not re.fullmatch('[0-9a-fA-F]+', x) for x in p[:10]):
							raise ValueError()
						flags = int(p[1])
						if flags & 64:
							continue
						cale = unquote(p[10].split(':', 1)[0])
						if not flags & 1 and _SCHEMA.match(cale):
							ip += 1
						else:
							alte += 1
					except (ValueError, TypeError):
						incomplet = True
		except (OSError, ValueError):
			incomplet = True
		if semn != self._semn(fisier):
			raise RuntimeError('buchet schimbat')
		rand = dict(fisier=fisier, tip=tip, nume=nume or numePublic(fisier), ip=ip, mixt=bool(alte)) if ip else None
		# O citire taiata de buget se reia la urmatoarea verificare.
		if not incomplet:
			self._memorie[fisier] = semn, rand, incomplet
		return rand, incomplet

	def _lucru(self):
		try:
			buget, randuri, vazute, incomplet, semne = [MAX_TOTAL], [], set(), False, {}
			for tip in ('tv', 'radio'):
				index = 'bouquets.' + tip
				semne[index] = self._semn(index)
				if semne[index] is None:
					continue
				try:
					for rand in self._randuriFisier(index, MAX_INDEX, buget):
						if not rand.startswith('#SERVICE'):
							continue
						m = _LEGATURA.fullmatch(rand)
						fisier = m.group(1) if m else ''
						if not _FISIER.fullmatch(fisier) or not fisier.endswith('.' + tip):
							incomplet = True
							continue
						if fisier in vazute:
							continue
						if len(vazute) >= MAX_FISIERE:
							raise ValueError('limita buchetelor')
						vazute.add(fisier)
						semne[fisier] = self._semn(fisier)
						b, taiat = self._buchet(fisier, tip, buget)
						incomplet |= taiat
						if b:
							randuri.append(b)
				except (OSError, ValueError):
					incomplet = True
			if any(self._semn(f) != s for f, s in semne.items()):
				return
			self._memorie = {f: v for f, v in self._memorie.items() if f in vazute}
			with self._lacat:
				semn = tuple(semne.items())
				if semn != self._semne or tuple(randuri) != self._randuri or incomplet != self._incomplet or not self._gata:
					self._versiune += 1
				self._semne = semn
				self._randuri, self._incomplet, self._gata = tuple(randuri), incomplet, True
		except Exception:
			# Nici continut, nici nume de fisiere/adrese in jurnal.
			with self._lacat:
				self._incomplet = True


_inventar = None


def stare():
	global _inventar
	if _inventar is None:
		_inventar = Inventar()
	return _inventar.stare()
