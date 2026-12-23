# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAccesSsh.py: receiver login via FTP (vsftpd), SSH, SFTP (dropbear) and Telnet, as root. Single logic for the
# receiver screen (Screens/HdsAccesSsh.py, Settings > Network & Connections > Receiver password) and for the
# web page /ssh-access (Plugins/Extensions/HdsWebControl/acces_ssh_web.py).
#
# No password on the home network. From the factory, root enters directly from home (FTP,
# SSH, SFTP, Telnet); where a program strictly requires a password, any password works (even empty, 1234, admin, root, pass):
# PAM lets any password pass from home addresses. Only if the user wants, they set A SINGLE password (any text, no
# conditions, no second entry) and check where required: web interface, FTP, Telnet and SSH, access module interfaces,
# other web interfaces (Components/HdsParolaLocala.py, choice and rules per service). After saving, the password is not shown
# anywhere: the screen and page only say "set"/"not set". While typing it, the user sees it in plain text (on-screen
# keyboard usually, text field on the page). From outside the home, the password is not accepted at all (SSH only with
# key, FTP refused, Telnet closed by hds-telnet-poarta), as before.
#
# Root's password: only /usr/sbin/hds-ssh-parola (hdsatelit-ssh package) sets it: at first boot a random one (the user doesn't see
# it and doesn't need it: it's not requested at home, not accepted from outside), then the one set by the user (set command,
# password on stdin). Only the hash enters /etc/shadow; the text stays in /etc/hdsatelit-ssh/parola (0600), from where the access
# module password is written and with which the web interface verifies; it is not shown anywhere. FTP:
# the server (vsftpd, port 21, only IPv4) is in the image from the vsftpd package; the screen talks about FTP only while something
# is listening on port 21 (/proc/net/tcp).
#
# Keys: /home/root/.ssh/authorized_keys (0700 folder, 0600 file, written atomically). Only full public keys are accepted,
# without options in front: ssh-ed25519, ssh-rsa of at least MIN_BITI_RSA bits, ecdsa-sha2-nistp256/384/521 and physical
# sk-* keys; the base64 blob is unpacked and the type inside must be the one written in front. "---- BEGIN SSH2
# PUBLIC KEY ----" blocks are also accepted (PuTTYgen). A private key pasted by mistake is refused with a specific
# message and is not kept anywhere. Lines we don't understand (keys with options added manually via ssh, comments)
# remain in the file untouched. The fingerprint is that of ssh-keygen -l: SHA256, base64 without "=".
# On stick: hdsatelit/ssh folder (uppercase or lowercase doesn't matter) on any mount from /media, /run/media,
# /autofs or /mnt, with authorized_keys and *.pub files; read only on request.
#
# Rewriting authorized_keys (adding, deleting) works on bytes: lines we don't touch remain byte by byte, regardless
# of length and encoding. A file larger than MAX_FISIER_CHEI is not rewritten at all (message, no
# truncation).
#
# THREAD: status() reads a few small files (runs on thread enigma2); keys are unpacked again only when
# authorized_keys has changed (inode, size, time). Everything that writes or starts a program (password, checkboxes,
# keys, stick) goes through JOBS: one thread at a time, common to the TV and web page, and the screen and page
# read the result from status(). The file imports nothing from enigma2 on load: PC tests change ROOT,
# PROGRAM_PAROLA and INTERPRET.

import base64
import binascii
import hashlib
import os
import re
import struct
import subprocess
import threading
import time

# PC tests: root directory where work is done (empty on receiver), password program, and its interpreter (on
# PC, Git's sh)
RADACINA = ""
PROGRAM_PAROLA = "/usr/sbin/hds-ssh-parola"
INTERPRET = ()

CALE_PAROLA = "/etc/hdsatelit-ssh/parola"
# the hash set along with the plain text (hds-ssh-parola): text is shown only as long as /etc/shadow has it
CALE_HASH = "/etc/hdsatelit-ssh/hash"
CALE_SEMN = "/etc/hdsatelit-ssh/facuta"
# the mark left by hds-ssh-parola when the first-boot password could not be set (deleted on first success)
CALE_EROARE = "/etc/hdsatelit-ssh/eroare"
CALE_SHADOW = "/etc/shadow"
CALE_SSH = "/home/root/.ssh"
CALE_CHEI = "/home/root/.ssh/authorized_keys"
CALE_REGULA = "/etc/security/hds-ssh-retea-locala.conf"
CALE_REGULA_FTP = "/etc/security/hds-ftp-retea-locala.conf"
CALE_DROPBEAR = "/etc/default/dropbear"
CALE_PAM = "/etc/pam.d/dropbear"
CALE_COMMON_AUTH = "/etc/pam.d/common-auth"
CALE_JURNAL = "/home/root/logs/hds-ssh.log"
CALE_MONTARI = "/proc/mounts"
CALE_FTP = "/usr/sbin/vsftpd"
CALE_FTP_CONF = "/etc/vsftpd.conf"
CALE_PAM_FTP = "/etc/pam.d/vsftpd"
CALE_RETELE = "/etc/security/hds-ssh-retele-locale.conf"
# kernel IPv4 TCP sockets: FTP works when something is listening on port 21 (0015, state 0A)
CALE_TCP = "/proc/net/tcp"
PORT_FTP = 21

# key folder on the USB stick, from the mount root
DOSAR_STICK = ("hdsatelit", "ssh")
# where USB stick and disk mounts are searched
LOCURI_MONTARE = ("/media/", "/run/media/", "/autofs/", "/mnt/")
FS_FARA_DISC = ("tmpfs", "ramfs", "devtmpfs", "proc", "sysfs", "overlay", "squashfs", "nfs", "nfs4", "cifs", "smb3")

# home network addresses (private IPv4, link-local, loopback; IPv6 link-local and unique local; IPv4 via IPv6
# sockets), for passwordless entry from home (Components/HdsParolaLocala.py)
RETELE_LOCALE = (
	"127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
	"::1", "fe80::/10", "fc00::/7",
	"::ffff:127.0.0.0/104", "::ffff:10.0.0.0/104", "::ffff:172.16.0.0/108", "::ffff:192.168.0.0/112",
	"::ffff:169.254.0.0/112",
)

# received types and their names on the screen
TIPURI = {
	"ssh-ed25519": "Ed25519",
	"ssh-rsa": "RSA",
	"ecdsa-sha2-nistp256": "ECDSA",
	"ecdsa-sha2-nistp384": "ECDSA",
	"ecdsa-sha2-nistp521": "ECDSA",
	"sk-ssh-ed25519@openssh.com": "Ed25519-SK",
	"sk-ecdsa-sha2-nistp256@openssh.com": "ECDSA-SK",
}
TIPURI_VECHI = ("ssh-dss",)
MIN_BITI_RSA = 2048
MAX_CHEI = 50
MAX_RAND = 16384
MAX_TEXT = 65536
# larger authorized_keys is not rewritten (adding and deleting refuse with a message)
MAX_FISIER_CHEI = 1048576
MAX_COMENTARIU = 80
# key comment in the list row and in the delete prompt (fingerprint should remain in the row even at 130% font size)
MAX_COMENTARIU_RAND = 16
MAX_FISIERE_STICK = 20
MAX_FISIER_STICK = 65536
# how long the password program waits at most (openssl rand waits for the kernel generator only at startup)
TIMP_PROGRAM_S = 60
# user-set password: any text on a line (Components/HdsParolaLocala.MAX_PAROLA; excluding 4-64 signs)
MAX_PAROLA = 256

_B64 = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
# "nullok" (not "nullok_secure", which pam_unix 1.7.1 does not recognize) on the pam_unix line in common-auth
_NULLOK = re.compile(r"^\s*auth\s.*\bpam_unix\.so\b.*\bnullok\b", re.M)


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _cale(cale):
	return RADACINA + cale


def _citeste(cale, maxim=MAX_TEXT):
	"""Text of a file (UTF-8, at most `maxim` bytes) or None if missing or unreadable."""
	try:
		with open(_cale(cale), "rb") as f:
			date = f.read(maxim + 1)
	except (OSError, IOError):
		return None
	return date[:maxim].decode("utf-8", "replace")


def _citesteOcteti(cale, maxim):
	"""(file bytes, prea_mare): (b"", False) if missing; with prea_mare true, bytes are not provided."""
	try:
		with open(_cale(cale), "rb") as f:
			date = f.read(maxim + 1)
	except (OSError, IOError):
		return b"", False
	if len(date) > maxim:
		return b"", True
	return date, False


def _scrieAtomic(cale, date, mod):
	"""Writes `date` (text or bytes) to a temporary file in the same folder, fsync, then replaces `cale` (os.replace):
	during a power failure, either the old or the new file remains, never a truncated one. O_BINARY: on PC (tests) os.open
	writes differently in text mode and would add CRLF."""
	if not isinstance(date, bytes):
		date = date.encode("utf-8")
	tinta = _cale(cale)
	tmp = tinta + ".nou"
	fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), mod)
	try:
		os.write(fd, date)
		os.fsync(fd)
	finally:
		os.close(fd)
	os.chmod(tmp, mod)
	os.replace(tmp, tinta)


# ---------------------------------------------------------------- keys


def amprenta(blob):
	"""SHA256 fingerprint of the key, as in ssh-keygen -l (base64 without "=")."""
	return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")


def _sir(date, poz):
	"""An SSH string (4-byte length, then bytes) from `poz`: (bytes, position after)."""
	if poz + 4 > len(date):
		raise ValueError("scurt")
	n = struct.unpack(">I", date[poz:poz + 4])[0]
	poz += 4
	if n > len(date) - poz:
		raise ValueError("scurt")
	return date[poz:poz + n], poz + n


def analizeazaBlob(tip, blob):
	"""Bit count of the key from a blob, if the blob is a full public key of type `tip`; otherwise ValueError
	with a human-readable reason."""
	stricata = _("Cheia e stricată (textul de după tip nu e o cheie întreagă).")
	try:
		interior, poz = _sir(blob, 0)
		if interior != tip.encode("ascii"):
			raise ValueError(_("Tipul scris în fața cheii nu se potrivește cu cheia."))
		if tip in ("ssh-ed25519", "sk-ssh-ed25519@openssh.com"):
			pub, poz = _sir(blob, poz)
			if len(pub) != 32:
				raise ValueError(stricata)
			biti = 256
		elif tip == "ssh-rsa":
			e, poz = _sir(blob, poz)
			n, poz = _sir(blob, poz)
			if not e or not n:
				raise ValueError(stricata)
			biti = int(binascii.hexlify(n), 16).bit_length()
			if biti < MIN_BITI_RSA:
				raise ValueError(_("Cheia RSA are %d de biți. Receptorul primește numai chei RSA de cel puțin %d de biți.") % (biti, MIN_BITI_RSA))
		else:
			curba, poz = _sir(blob, poz)
			asteptata = {"ecdsa-sha2-nistp256": b"nistp256", "ecdsa-sha2-nistp384": b"nistp384",
				"ecdsa-sha2-nistp521": b"nistp521", "sk-ecdsa-sha2-nistp256@openssh.com": b"nistp256"}[tip]
			if curba != asteptata:
				raise ValueError(stricata)
			punct, poz = _sir(blob, poz)
			if not punct or punct[0:1] != b"\x04":
				raise ValueError(stricata)
			biti = {b"nistp256": 256, b"nistp384": 384, b"nistp521": 521}[curba]
		if tip.startswith("sk-"):
			_aplicatie, poz = _sir(blob, poz)
		if poz != len(blob):
			raise ValueError(stricata)
	except (struct.error, KeyError):
		raise ValueError(stricata)
	except ValueError as eroare:
		if str(eroare) == "scurt":
			raise ValueError(stricata)
		raise
	return biti


def _comentariu(text):
	"""Key comment, only with printable characters, shortened to MAX_COMENTARIU."""
	curat = "".join(c if (c.isprintable() and c not in "\r\n\t") else " " for c in text)
	curat = " ".join(curat.split())
	return curat[:MAX_COMENTARIU]


def _desfaCheie(tip, b64):
	if not _B64.match(b64) or len(b64) % 4:
		raise ValueError(_("Cheia e stricată (textul de după tip nu e o cheie întreagă)."))
	try:
		blob = base64.b64decode(b64.encode("ascii"))
	except (binascii.Error, ValueError):
		raise ValueError(_("Cheia e stricată (textul de după tip nu e o cheie întreagă)."))
	return blob, analizeazaBlob(tip, blob)


def analizeazaRand(rand, cuOptiuni=False):
	"""Key from a authorized_keys row, as a dictionary (type, nume_tip, blob, b64, bits, comment, fingerprint,
	options), or ValueError with the reason. Without `cuOptiuni`, the type must be the first word (added
	from screen, web, or stick); with it, the first word that is a known type (existing rows, manually added)."""
	rand = rand.strip()
	if len(rand) > MAX_RAND:
		raise ValueError(_("Rândul e prea lung pentru o cheie publică."))
	parti = rand.split()
	if not parti:
		raise ValueError(_("Rândul e gol."))
	start = None
	for i, p in enumerate(parti):
		if p in TIPURI:
			start = i
			break
		if p in TIPURI_VECHI:
			raise ValueError(_("Cheile DSA nu mai sunt primite: sunt prea slabe. Fă o cheie Ed25519."))
		if not cuOptiuni:
			break
	if start is None:
		if not cuOptiuni and len(parti) > 1 and parti[1] in TIPURI:
			raise ValueError(_("Rândul are opțiuni în fața cheii. Pune numai cheia publică, așa cum e în fișierul .pub."))
		raise ValueError(_("Nu e o cheie publică SSH. Cheia începe cu ssh-ed25519, ssh-rsa sau ecdsa-sha2-."))
	if len(parti) < start + 2:
		raise ValueError(_("Cheia e stricată (textul de după tip nu e o cheie întreagă)."))
	tip, b64 = parti[start], parti[start + 1]
	blob, biti = _desfaCheie(tip, b64)
	return {
		"tip": tip,
		"nume_tip": TIPURI[tip],
		"blob": blob,
		"b64": b64,
		"biti": biti,
		"comentariu": _comentariu(" ".join(parti[start + 2:])),
		"amprenta": amprenta(blob),
		"optiuni": start > 0,
	}


def _esteCheiePrivata(text):
	return ("PRIVATE KEY-----" in text) or ("PuTTY-User-Key-File" in text)


def randuriDinText(text):
	"""Key rows from pasted text or a file: SSH2 blocks (RFC 4716, PuTTYgen) become a "type base64
	comment" row; empty lines and comments (#) are skipped. Returns a list of (row, None) or
	(short text, reason) for what cannot be read."""
	rez = []
	linii = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
	i = 0
	while i < len(linii):
		linie = linii[i].strip()
		i += 1
		if not linie or linie.startswith("#"):
			continue
		if linie.startswith("---- BEGIN SSH2 PUBLIC KEY"):
			comentariu = ""
			corp = []
			antet = True
			inchis = False
			while i < len(linii):
				l2 = linii[i].strip()
				i += 1
				if l2.startswith("---- END SSH2 PUBLIC KEY"):
					inchis = True
					break
				if antet and ":" in l2 and not _B64.match(l2):
					cheie, _sep, valoare = l2.partition(":")
					while valoare.endswith("\\") and i < len(linii):
						valoare = valoare[:-1] + linii[i].strip()
						i += 1
					if cheie.strip().lower() == "comment":
						comentariu = valoare.strip().strip('"')
					continue
				antet = False
				corp.append(l2)
			b64 = "".join(corp)
			if not inchis or not b64:
				rez.append(("---- BEGIN SSH2 PUBLIC KEY ----", _("Blocul cheii SSH2 nu e întreg.")))
				continue
			try:
				blob = base64.b64decode(b64.encode("ascii"))
				tip = _sir(blob, 0)[0].decode("ascii")
			except (binascii.Error, ValueError, UnicodeDecodeError):
				rez.append(("---- BEGIN SSH2 PUBLIC KEY ----", _("Cheia e stricată (textul de după tip nu e o cheie întreagă).")))
				continue
			rez.append(("%s %s %s" % (tip, b64, comentariu), None))
			continue
		rez.append((linie, None))
	return rez


# last read of authorized_keys: (path, inode, size, time in ns) and the result; stare() requests it every second
# while the screen is open, and decoding 50 keys would take tens of ms on the receiver
_CHEI_CITITE = {"semn": None, "rez": ([], 0)}


def citesteChei():
	"""(keys understood from authorized_keys, number of misunderstood rows)."""
	cale = _cale(CALE_CHEI)
	try:
		st = os.stat(cale)
		semn = (cale, st.st_ino, st.st_size, st.st_mtime_ns)
	except OSError:
		semn = None
	if semn is not None and semn == _CHEI_CITITE["semn"]:
		chei, alte = _CHEI_CITITE["rez"]
		return list(chei), alte
	date, _prea_mare = _citesteOcteti(CALE_CHEI, MAX_FISIER_CHEI)
	chei = []
	alte = 0
	for rand in date.decode("utf-8", "replace").splitlines():
		r = rand.strip()
		if not r or r.startswith("#"):
			continue
		try:
			chei.append(analizeazaRand(r, cuOptiuni=True))
		except ValueError:
			alte += 1
	_CHEI_CITITE["semn"] = semn
	_CHEI_CITITE["rez"] = (chei, alte)
	return list(chei), alte


def _randuriChei():
	"""authorized_keys rows as bytes, without line endings (a "\\r" remains part of the row), or None if the
	file is larger than MAX_FISIER_CHEI."""
	date, prea_mare = _citesteOcteti(CALE_CHEI, MAX_FISIER_CHEI)
	if prea_mare:
		return None
	randuri = date.split(b"\n")
	if randuri and randuri[-1] == b"":
		randuri.pop()
	return randuri


def _cheieDinOcteti(rand):
	"""Key from an existing row (bytes, any encoding in comment) or None."""
	try:
		return analizeazaRand(rand.decode("utf-8", "replace"), cuOptiuni=True)
	except ValueError:
		return None


def _textPreaMare():
	return _("Fișierul cheilor de pe receptor e prea mare (peste 1 MB). Scoate prin SSH cheile vechi din el.")


def _pregatesteDosar():
	dosar = _cale(CALE_SSH)
	if not os.path.isdir(dosar):
		os.makedirs(dosar, 0o700)
	os.chmod(dosar, 0o700)


def _scrieChei(randuri):
	"""Writes rows (bytes, no line ending) to authorized_keys."""
	_pregatesteDosar()
	_scrieAtomic(CALE_CHEI, b"".join(r + b"\n" for r in randuri), 0o600)


def adaugaChei(text, sursa=""):
	"""Adds keys from `text` (pasted in web, read from stick). Returns (success, message, details); details contain
	"added", "already" (fingerprints), and "rejected" (short row, reason) lists."""
	detalii = {"adaugate": [], "deja": [], "respinse": []}
	if not text or not text.strip():
		return False, _("Nu ai dat nicio cheie."), detalii
	if len(text) > MAX_TEXT:
		return False, _("Textul e prea lung pentru câteva chei publice."), detalii
	if _esteCheiePrivata(text):
		return False, _("Ai dat o cheie privată. Pune cheia publică (fișierul .pub). Cheia privată rămâne numai la tine."), detalii
	vechi = _randuriChei()
	if vechi is None:
		return False, _textPreaMare(), detalii
	existente = {}
	for r in vechi:
		c = _cheieDinOcteti(r)
		if c is not None:
			existente[c["blob"]] = c["amprenta"]
	noi = []
	for rand, motiv in randuriDinText(text):
		scurt = rand if len(rand) <= 60 else rand[:57] + "..."
		if motiv:
			detalii["respinse"].append((scurt, motiv))
			continue
		try:
			c = analizeazaRand(rand)
		except ValueError as eroare:
			detalii["respinse"].append((scurt, str(eroare)))
			continue
		if c["blob"] in existente:
			detalii["deja"].append(c["amprenta"])
			continue
		if len(existente) >= MAX_CHEI:
			detalii["respinse"].append((scurt, _("Receptorul are deja %d de chei, cât primește cel mult.") % MAX_CHEI))
			continue
		existente[c["blob"]] = c["amprenta"]
		linie = "%s %s" % (c["tip"], c["b64"])
		comentariu = c["comentariu"] or sursa
		if comentariu:
			linie += " " + comentariu
		noi.append(linie.encode("utf-8"))
		detalii["adaugate"].append(c["amprenta"])
	if noi:
		_scrieChei(vechi + noi)
	mesaj = _("Chei adăugate: %d. Erau deja: %d. Refuzate: %d.") % (
		len(detalii["adaugate"]), len(detalii["deja"]), len(detalii["respinse"]))
	if detalii["respinse"]:
		mesaj += " " + detalii["respinse"][0][1]
	return bool(noi) or (bool(detalii["deja"]) and not detalii["respinse"]), mesaj, detalii


def stergeCheie(amprenta_cheii):
	"""Removes the row(s) with the given fingerprint from authorized_keys; others remain byte-for-byte."""
	vechi = _randuriChei()
	if vechi is None:
		return False, _textPreaMare()
	ramase = []
	scoase = 0
	for r in vechi:
		c = _cheieDinOcteti(r)
		if c is not None and c["amprenta"] == amprenta_cheii:
			scoase += 1
			continue
		ramase.append(r)
	if not scoase:
		return False, _("Cheia nu mai era pe receptor.")
	_scrieChei(ramase)
	return True, _("Cheia a fost ștearsă. Calculatorul cu această cheie intră de acum numai cu parola.")


# ---------------------------------------------------------------- stick


def _montari():
	lista = []
	text = _citeste(CALE_MONTARI) or ""
	for linie in text.splitlines():
		parti = linie.split()
		if len(parti) >= 3:
			lista.append((parti[1].replace("\\040", " "), parti[2]))
	return lista


def _intrareFaraMajuscule(dosar, nume):
	"""Path of entry `nume` in `dosar`, case-insensitive (FAT and ext4 sticks alike)."""
	try:
		for intrare in os.listdir(dosar):
			if intrare.lower() == nume:
				return os.path.join(dosar, intrare)
	except OSError:
		pass
	return None


def dosareStick():
	"""hdsatelit/ssh folders found on USB stick and disk mounts."""
	gasite = []
	for punct, fel in _montari():
		if fel in FS_FARA_DISC or not any(punct.startswith(loc) for loc in LOCURI_MONTARE):
			continue
		cale = _cale(punct)
		for nume in DOSAR_STICK:
			cale = _intrareFaraMajuscule(cale, nume) if cale else None
		if cale and os.path.isdir(cale) and cale not in gasite:
			gasite.append(cale)
	return gasite


def fisiereStick():
	"""(path, text) for authorized_keys and *.pub from hdsatelit/ssh folders, at most MAX_FISIERE_STICK."""
	rez = []
	for dosar in dosareStick():
		try:
			nume = sorted(os.listdir(dosar))
		except OSError:
			continue
		for n in nume:
			if n.lower() != "authorized_keys" and not n.lower().endswith(".pub"):
				continue
			cale = os.path.join(dosar, n)
			if not os.path.isfile(cale) or len(rez) >= MAX_FISIERE_STICK:
				continue
			try:
				with open(cale, "rb") as f:
					date = f.read(MAX_FISIER_STICK + 1)
			except (OSError, IOError):
				continue
			if len(date) > MAX_FISIER_STICK:
				continue
			rez.append((cale, date.decode("utf-8", "replace")))
	return rez


def adaugaDePeStick():
	fisiere = fisiereStick()
	if not fisiere:
		return False, _("Pe stick nu am găsit dosarul hdsatelit/ssh cu chei. Pune în el fișierul authorized_keys sau cheile tale .pub.")
	text = "\n".join(t for _c, t in fisiere)
	if _esteCheiePrivata(text):
		return False, _("Pe stick e o cheie privată. Lasă pe stick numai cheile publice (.pub). Cheia privată rămâne numai la tine.")
	reusit, mesaj, _d = adaugaChei(text, sursa="stick")
	return reusit, _("De pe stick, fișiere citite: %d.") % len(fisiere) + " " + mesaj


# ---------------------------------------------------------------- parola


def felParola():
	"""Status of root's password in /etc/shadow, excluding hash: set | locked | empty | missing."""
	text = _citeste(CALE_SHADOW)
	if text is None:
		return "lipsa"
	for linie in text.splitlines():
		parti = linie.split(":")
		if parti[0] == "root" and len(parti) > 1:
			camp = parti[1]
			if camp == "":
				return "goala"
			if camp[:1] in ("!", "*"):
				return "blocata"
			return "pusa"
	return "lipsa"


def _hashRoot():
	"""Root's password field in /etc/shadow (the hash), only for matching with CALE_HASH; "" if missing."""
	for linie in (_citeste(CALE_SHADOW) or "").splitlines():
		parti = linie.split(":")
		if parti[0] == "root" and len(parti) > 1:
			return parti[1]
	return ""


def parolaAlta():
	"""True when plain text is on the receiver, but /etc/shadow no longer has the hash set along with it (password changed
	via another path, e.g., passwd). Without the hash file (older receivers), the text is trusted."""
	if not os.path.isfile(_cale(CALE_PAROLA)):
		return False
	tinut = _citeste(CALE_HASH, 512)
	if tinut is None:
		return False
	return tinut.strip() != _hashRoot()


def _programParola(comanda, intrare=None):
	"""Starts hds-ssh-parola with `comanda` (and `intrare` on stdin, never in the command line): (exit code, last
	error line); code -1 when the program is missing, did not finish in time, or did not start."""
	if not os.access(PROGRAM_PAROLA, os.X_OK):
		return -1, _("Lipsește programul care face parola (hds-ssh-parola).")
	mediu = dict(os.environ)
	if RADACINA:
		mediu["HDS_SSH_RADACINA"] = RADACINA
	try:
		p = subprocess.run(list(INTERPRET) + [PROGRAM_PAROLA, comanda],
			input=(intrare + "\n").encode("utf-8") if intrare is not None else None,
			stdin=subprocess.DEVNULL if intrare is None else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
			timeout=TIMP_PROGRAM_S, env=mediu)
	except subprocess.TimeoutExpired:
		return -1, _("Programul parolei nu a terminat la timp.")
	except OSError as eroare:
		return -1, str(eroare)
	eroare = p.stderr.decode("utf-8", "replace").strip().splitlines()
	return p.returncode, (eroare[-1] if eroare else "")


def ftpPornit():
	"""True when something is listening on the FTP port (21) on IPv4: the image's FTP server is running."""
	cauta = ":%04X" % PORT_FTP
	for linie in (_citeste(CALE_TCP, 262144) or "").splitlines()[1:]:
		parti = linie.split()
		if len(parti) > 3 and parti[1].endswith(cauta) and parti[3] == "0A":
			return True
	return False


def nullokInPam():
	"""True if common-auth allows pam_unix to accept an empty password (nullok)."""
	return bool(_NULLOK.search(_citeste(CALE_COMMON_AUTH) or ""))


def dropbearFaraDovada():
	"""True if dropbear is started with -B (login without any proof for accounts with empty password)."""
	text = _citeste(CALE_DROPBEAR) or ""
	for linie in text.splitlines():
		if linie.startswith("DROPBEAR_EXTRA_ARGS="):
			for a in linie.split("=", 1)[1].replace('"', " ").split():
				if a.startswith("-") and not a.startswith("--") and "B" in a:
					return True
	return False


# ---------------------------------------------------------------- tasks (one thread at a time)


class Lucrari(object):
	"""Runs one job (function that returns (success, message, ...)) on a separate thread. `sincron` runs it
	immediately (PC tests)."""

	def __init__(self):
		self._lacat = threading.Lock()
		self._curenta = None
		self._ultima = None
		self._numar = 0
		self.sincron = False

	def porneste(self, nume, functie, *argumente):
		"""Number of the started job, or None if one is already running."""
		with self._lacat:
			if self._curenta is not None:
				return None
			self._numar += 1
			numar = self._numar
			self._curenta = {"id": numar, "nume": nume}
		if self.sincron:
			self._ruleaza(numar, nume, functie, argumente)
		else:
			fir = threading.Thread(target=self._ruleaza, args=(numar, nume, functie, argumente), name="HdsAccesSsh-" + nume)
			fir.daemon = True
			fir.start()
		return numar

	def _ruleaza(self, numar, nume, functie, argumente):
		try:
			rez = functie(*argumente)
			reusit, mesaj = bool(rez[0]), rez[1]
		except Exception as eroare:
			reusit, mesaj = False, _("Eroare pe receptor: %s") % eroare
		with self._lacat:
			self._ultima = {"id": numar, "nume": nume, "reusit": reusit, "mesaj": mesaj, "ora": time.time()}
			self._curenta = None

	def stare(self):
		with self._lacat:
			return {
				"lucreaza": self._curenta["nume"] if self._curenta else None,
				"ultima": dict(self._ultima) if self._ultima else None,
			}


LUCRARI = Lucrari()

# job names and their functions, same on TV and web
LUCRARE_PUNE = "pune-parola"
LUCRARE_STERGE_PAROLA = "sterge-parola"
LUCRARE_UNDE = "unde"
LUCRARE_CHEI = "adauga-chei"
LUCRARE_STICK = "stick"
LUCRARE_STERGE = "sterge-cheie"


def _parolaLocala():
	from Components import HdsParolaLocala
	return HdsParolaLocala


def motivParola(text):
	"""Why text cannot be set as a password, or "": any text works (even "123"), only empty and newline do not."""
	return _parolaLocala().motivParola(text)


def textRegula(pornit):
	"""SSH (and Telnet) rule for settings copy (Components/HdsCopieSetari.py): enabled = passwordless from home.
	Same text as HdsParolaLocala.aplicaReguli."""
	return _parolaLocala().textRegula(bool(pornit), "SSH, SFTP si Telnet")


def pornestePuneParola(text, unde=None):
	return LUCRARI.porneste(LUCRARE_PUNE, _parolaLocala().puneParola, text, unde)


def pornesteStergeParola():
	return LUCRARI.porneste(LUCRARE_STERGE_PAROLA, _parolaLocala().stergeParola)


def pornesteUnde(unde):
	return LUCRARI.porneste(LUCRARE_UNDE, _parolaLocala().seteazaUnde, list(unde))


def pornesteAdaugaChei(text):
	return LUCRARI.porneste(LUCRARE_CHEI, adaugaChei, text)


def pornesteStick():
	return LUCRARI.porneste(LUCRARE_STICK, adaugaDePeStick)


def pornesteSterge(amprenta_cheii):
	return LUCRARI.porneste(LUCRARE_STERGE, stergeCheie, amprenta_cheii)


def textLucrare(nume):
	return {
		LUCRARE_PUNE: _("Se pune parola..."),
		LUCRARE_STERGE_PAROLA: _("Se șterge parola..."),
		LUCRARE_UNDE: _("Se salvează..."),
		LUCRARE_CHEI: _("Se adaugă cheile..."),
		LUCRARE_STICK: _("Se citesc cheile de pe stick..."),
		LUCRARE_STERGE: _("Se șterge cheia..."),
	}.get(nume, _("Se lucrează..."))


# ---------------------------------------------------------------- status and texts


def stare():
	"""Everything the screen and web page show, without password and without hash."""
	chei, alte = citesteChei()
	P = _parolaLocala()
	a = P.alegere()
	pusa = P.parolaPusa(a)
	return {
		"fel_parola": felParola(),
		"parola_pusa": pusa,
		"parola": P.parolaSalvata(a),
		"unde": [s for s in P.SERVICII if s in a["unde"]],
		"ftp": ftpPornit(),
		"program": os.access(PROGRAM_PAROLA, os.X_OK),
		"chei": [dict((k, v) for k, v in c.items() if k not in ("blob", "b64")) for c in chei],
		"randuri_necunoscute": alte,
		"fara_dovada": dropbearFaraDovada(),
		"nullok": nullokInPam(),
		"lucrare": LUCRARI.stare(),
	}


def _goalaDeschisa(s):
	"""root without password and something that accepts it: dropbear -B or nullok in common-auth."""
	return s["fel_parola"] == "goala" and bool(s.get("fara_dovada") or s.get("nullok"))


def textParola(s):
	"""Text below the password: where it is currently requested (Components/HdsParolaLocala.textStare)."""
	return _parolaLocala().textStare()


def textParolaScurt(s):
	return s.get("parola") or _parolaLocala().textParola()


def textAlarme(s):
	"""Unusual settings file states (root without password accepted by PAM, dropbear with -B). Passwordless entry from home is
	not an alarm: that's how it comes from the factory (from outside the home, entry is only with a key)."""
	alarme = []
	if _goalaDeschisa(s):
		alarme.append(_("Atenție: root nu are parolă și oricine din rețea intră pe receptor."))
	if s.get("fara_dovada") and not _goalaDeschisa(s):
		alarme.append(_("Atenție: serverul SSH e pornit cu -B și primește conturi fără parolă."))
	return alarme


def textEticheta(s):
	"""The row above the password."""
	return _("Parola din rețeaua de acasă: una singură, pentru tot, numai dacă vrei")


def textUnde(serviciu):
	"""Name of a checkbox (Components/HdsParolaLocala.TXT_SERVICII)."""
	return _(dict(_parolaLocala().TXT_SERVICII).get(serviciu, serviciu))


def textChei(s):
	"""Row with the number of keys, same on TV and web."""
	n = len(s["chei"])
	if n:
		return _("Chei SSH pe receptor: %d. Calculatoarele cu aceste chei intră fără parolă.") % n
	return _("Chei SSH pe receptor: niciuna.")


def textCum(adresa, ftp=False):
	"""Connection type row: FTP and SFTP at the receiver address (when FTP works) and SSH command; user is root, and at
	home, without a password set, any password works (including empty)."""
	if not adresa:
		return _("Adresa receptorului în rețea nu e cunoscută.")
	if ftp:
		return _("FTP, SFTP, Telnet: %s, utilizatorul root · SSH: ssh root@%s") % (adresa, adresa)
	return _("Te conectezi de pe calculator cu: ssh root@%s sau telnet %s") % (adresa, adresa)


def _comentariuScurt(c):
	"""Key comment of at most MAX_COMENTARIU_RAND characters; a longer one keeps the beginning and end (usually
	the computer name and what distinguishes two keys), with "..." in between."""
	comentariu = c.get("comentariu") or ""
	if len(comentariu) > MAX_COMENTARIU_RAND:
		sfarsit = MAX_COMENTARIU_RAND // 2
		comentariu = comentariu[:MAX_COMENTARIU_RAND - 1 - sfarsit] + "…" + comentariu[-sfarsit:]
	return comentariu


def _amprentaScurta(c):
	"""Fingerprint start: "SHA256:" and 8 characters."""
	return c["amprenta"][:15] + "…"


def numeCheie(c):
	"""Key in a few words: type (with bits for RSA) and shortened comment, or fingerprint start."""
	nume = "%s %d" % (c["nume_tip"], c["biti"]) if c["nume_tip"] == "RSA" else c["nume_tip"]
	comentariu = _comentariuScurt(c)
	if comentariu:
		return "%s „%s”" % (nume, comentariu)
	return "%s %s" % (nume, _amprentaScurta(c))


def textCheie(c):
	"""One key per line: type, bits, shortened comment, and fingerprint start."""
	nume = "%s %d" % (c["nume_tip"], c["biti"]) if c["nume_tip"] == "RSA" else c["nume_tip"]
	parti = [nume]
	comentariu = _comentariuScurt(c)
	if comentariu:
		parti.append("„%s”" % comentariu)
	parti.append(_amprentaScurta(c))
	return " ".join(parti)


def adresaLocala():
	"""Receiver IPv4 address on the network (of the interface with the default route), without sending anything, or ""."""
	import socket
	s = None
	try:
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		s.connect(("192.0.2.1", 9))
		return s.getsockname()[0]
	except (OSError, socket.error):
		return ""
	finally:
		if s is not None:
			s.close()


def paginiBrute(cu_text=True):
	"""(title, path, text) for "Raw text": dropbear and PAM settings, FTP server settings (when in the
	image), home networks, option rule, keys, and log. Never /etc/shadow, the password file, or its hash.
	Without `cu_text` only titles and paths (list from the web page)."""
	pagini = []
	for titlu, cale in (
			(_("Pornirea serverului SSH"), CALE_DROPBEAR),
			(_("Verificarea parolei (PAM)"), CALE_PAM),
			(_("Serverul FTP"), CALE_FTP_CONF),
			(_("Verificarea parolei FTP (PAM)"), CALE_PAM_FTP),
			(_("Rețeaua de acasă"), CALE_RETELE),
			(_("Parola în rețeaua de acasă: SSH, SFTP și Telnet"), CALE_REGULA),
			(_("Parola în rețeaua de acasă: FTP"), CALE_REGULA_FTP),
			(_("Cheile SSH"), CALE_CHEI),
			(_("Jurnalul parolei"), CALE_JURNAL)):
		if cale in (CALE_FTP_CONF, CALE_PAM_FTP, CALE_REGULA_FTP) and not os.path.isfile(_cale(CALE_FTP)):
			continue
		if not cu_text:
			pagini.append((titlu, cale, ""))
			continue
		text = _citeste(cale)
		if text is None:
			text = _("(fișierul nu există)")
		elif cale == CALE_JURNAL:
			text = "\n".join(text.splitlines()[-40:])
		pagini.append((titlu, cale, text))
	return pagini
