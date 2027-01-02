# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Statistici TCP ale playerului. Firul nu atinge obiecte enigma, interfata nu asteapta citirea."""
from collections import deque
import os
import socket
import stat
import struct
import threading
import time
from urllib.parse import urlsplit


def _socluri(pid):
	"""Inode-urile soclurilor procesului, nu traficul total al receptorului."""
	dosar = "/proc/%s/fd" % pid
	rez = {}
	for fd in os.listdir(dosar):
		try:
			tinta = os.readlink(dosar + "/" + fd)
			if tinta.startswith("socket:["):
				rez[int(tinta[8:-1])] = int(fd)
		except (OSError, ValueError):
			continue
	return rez


def _tcp(familie, inoduri):
	"""Linux inet_diag_req_v2: TCP stabilit, atribut INET_DIAG_INFO (struct tcp_info)."""
	cerere = struct.pack("=BBBBI48x", familie, socket.IPPROTO_TCP, 2, 0, 2)
	with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 4) as diag:
		diag.settimeout(0.2)
		diag.sendto(struct.pack("=IHHII", 16 + len(cerere), 20, 0x301, 1, 0) + cerere, (0, 0))
		for _ in range(32):
			buf = diag.recv(65536)
			i = 0
			while i + 16 <= len(buf):
				n, tip = struct.unpack_from("=IH", buf, i)
				if n < 16 or i + n > len(buf) or tip in (2, 3):
					return
				m = buf[i + 16:i + n]
				i += (n + 3) & ~3
				if tip != 20 or len(m) < 72:
					continue
				coada, _, _, inode = struct.unpack_from("=4I", m, 56)
				if inode not in inoduri:
					continue
				ip = socket.inet_ntop(familie, m[24:28 if familie == socket.AF_INET else 40])
				j = 72
				while j + 4 <= len(m):
					lung, fel = struct.unpack_from("=HH", m, j)
					if lung < 4 or j + lung > len(m):
						break
					if fel == 2 and lung >= 76:
						rtt = struct.unpack_from("=I", m, j + 4 + 68)[0]
						# Nucleele vechi nu dau tcpi_bytes_received.
						octeti = struct.unpack_from("=Q", m, j + 4 + 128)[0] if lung >= 140 else None
						yield inode, ip, rtt, octeti, coada
					j += (lung + 3) & ~3


def _acelasi(fd, inode):
	"""The number still belongs to the socket found in the list (a device can have the same inode number: the kind counts too)."""
	st = os.fstat(fd)
	return stat.S_ISSOCK(st.st_mode) and st.st_ino == inode


def _intern(socluri, gazde):
	"""Citeste o copie temporara a descriptorului, inclusiv fara modulul inet_diag."""
	import fcntl
	import termios
	rez = {}
	for inode, fd in socluri.items():
		copy = -1
		try:
			# On a zap the sockets of the old channel close meanwhile and their numbers go to other files, also to audio0 and video0.
			# socket.fromfd() left its copy open when the number was no longer a socket: the decoder stayed taken until a restart of
			# the interface. Look before the copy, look again on it, and close it on every way out.
			if not _acelasi(fd, inode):
				continue
			copy = os.dup(fd)
			if not _acelasi(copy, inode):
				continue
			# SOCK_NONBLOCK here only tells Python to leave the mode alone: with a default timeout set by an extension it would change the connection of the player too
			with socket.socket(type=socket.SOCK_STREAM | socket.SOCK_NONBLOCK, proto=0, fileno=copy) as s:
				copy = -1
				peer = s.getpeername()
				if not isinstance(peer, tuple) or peer[0].removeprefix("::ffff:") not in gazde:
					continue
				info = s.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 144)
				if len(info) < 72 or info[0] != 1:
					continue
				rtt = struct.unpack_from("=I", info, 68)[0]
				octeti = struct.unpack_from("=Q", info, 128)[0] if len(info) >= 136 else None
				coada = struct.unpack("=I", fcntl.ioctl(s, termios.FIONREAD, bytes(4)))[0]
				rez[inode] = (rtt, octeti, coada)
		except (OSError, ValueError, AttributeError):
			continue
		finally:
			if copy >= 0:
				os.close(copy)
	return rez


def _citeste(pid, gazde):
	socluri = _socluri(pid)
	if pid == "self":
		return _intern(socluri, gazde)
	rez = {}
	for familie in (socket.AF_INET, socket.AF_INET6):
		try:
			for inode, ip, rtt, octeti, coada in _tcp(familie, socluri):
				ip = ip.removeprefix("::ffff:")
				if not ip.startswith("127.") and ip != "::1":
					rez[inode] = (rtt, octeti, coada)
		except OSError:
			continue
	return rez


def _gazde(host, lista):
	"""Pentru playerul intern se aleg numai serverele din URL sau manifestul generat de imagine."""
	nume = set()
	if lista:
		import re
		with open(lista, "rb") as f:
			for url in re.findall(rb'https?://[^/\s"<>]+', f.read(65536)):
				nume.add(urlsplit(url.decode("ascii", "ignore")).hostname)
	elif host:
		nume.add(urlsplit("//" + host).hostname)
	ips = set()
	for nume_gazda in sorted(filter(None, nume))[:4]:
		try:
			for a in socket.getaddrinfo(nume_gazda, None, type=socket.SOCK_STREAM):
				ips.add(a[4][0])
		except (OSError, UnicodeError):
			continue
	return {ip for ip in ips if not ip.startswith("127.") and ip != "::1"}


def _diferenta(vechi, noi, secunde):
	if not noi:
		return {}
	rtt = [r for r, _, _ in noi.values() if r]
	d = {"coada_kb": sum(q for _, _, q in noi.values()) // 1024}
	if rtt:
		d["raspuns_ms"] = max(1, round(min(rtt) / 1000.0))
	if 0.3 <= secunde <= 3:
		delta = [n - vechi[k][1] for k, (_, n, _) in noi.items()
			if k in vechi and n is not None and vechi[k][1] is not None and n >= vechi[k][1]]
		if delta:
			d["viteza"] = round(sum(delta) * 8 / secunde)
	return d


# O singura cerere curenta, fara coada de canale dupa zap rapid.
_cerere = _rezultat = _fir = None


def _ruleaza():
	global _rezultat
	ultima, vechi, t = None, {}, 0
	fereastra = deque(maxlen=5)
	while True:
		cheie, pid, host, lista, cerut = _cerere
		if time.monotonic() - cerut > 2.5:
			return
		try:
			if ultima != (cheie, pid):
				ips = _gazde(host, lista) if pid == "self" else set()
				ultima, vechi = (cheie, pid), {}
				fereastra.clear()
			if _cerere[:2] != ultima:
				continue
			noi = _citeste(pid, ips)
			acum = time.monotonic()
			if _cerere[:2] != ultima:
				continue
			d = _diferenta(vechi, noi, acum - t)
			# Segmentele HLS sosesc in rafale. Nu afisam valoarea de varf drept debitul canalului.
			if "viteza" in d:
				fereastra.append((acum, d["viteza"], acum - t))
			while fereastra and acum - fereastra[0][0] > 5:
				fereastra.popleft()
			if fereastra:
				d["viteza"] = round(sum(b * dt for _, b, dt in fereastra) / sum(dt for _, _, dt in fereastra))
			_rezultat = (cheie, pid, acum, d)
			vechi, t = noi, acum
		except (OSError, ValueError, AttributeError, ImportError):
			vechi = {}
			fereastra.clear()
		time.sleep(1)


def masuratori(cheie, pid, host, lista=None):
	global _cerere, _fir
	if not pid or not hasattr(socket, "AF_NETLINK"):
		return {}
	acum = time.monotonic()
	_cerere = (cheie, pid, host, lista, acum)
	if _fir is None or not _fir.is_alive():
		_fir = threading.Thread(target=_ruleaza, name="HdsBaraFlux", daemon=True)
		_fir.start()
	r = _rezultat
	return r[3] if r and r[:2] == (cheie, pid) and acum - r[2] < 2.5 else {}
