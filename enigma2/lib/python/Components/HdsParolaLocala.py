# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsParolaLocala.py: home network password, only one and only if the user wants it.
#
# No password or code between the user's computer or phone and the
# receiver in the home network. Only if the user wants, they set ONE password (any text, and "123", no length rules,
# no re-entry) and check where it applies. Not set by default. From outside the home network, everything
# remains as before (nothing is weakened there).
#
# Form (second opinion): no separate On/Off row. "Password: not set" means no password is required
# at home; the user enters one once and it applies everywhere (All checkbox); then they can uncheck. "Clear
# password" turns it off, without asking.
#
# Where it applies (SERVICES):
#   web receiver web interface, phone apps (their /web, /api routes) and web files ftp FTP server (vsftpd):
#   /etc/security/hds-ftp-retea-locala.conf, read by /etc/pam.d/vsftpd; and network sharing (Samba, Components/HdsSamba.py):
#              root with user password, otherwise empty password ssh SSH, SFTP and Telnet:
#   /etc/security/hds-ssh-retea-locala.conf, read by /etc/pam.d/dropbear and /usr/sbin/hds-telnet-poarta
#              modules access module web
#   interfaces ([webif] section in their config: httpuser, httppwd) plugins other web interfaces of installed
#   plugins that have their own password setting (config.<plugin>.auth) Without a check (or without a password
# set), the service remains without a password in the home network: where a program strictly requires a user
# and password, root works with any password (and empty, 1234, admin, root, pass): PAM lets any password
# pass from home addresses (pam_permit per "-" rule), and the web interface checks nothing.
#
# The password itself is the root password: /usr/sbin/hds-ssh-parola sets it (set command, text on stdin), so it is the same
# for SSH, FTP, Telnet, web and modules. The hash is stored on disk in /etc/shadow and the text in /etc/hdsatelit-ssh/parola
# (0600), from which the access module password is written and used for web verification. The text is no longer shown anywhere:
# after saving, the screen and page only say "set" / "not set".
#
# User choice: CALE_ALEGERE (JSON, 0600): {"set": bool, "where": [...]}. "set" says the password in /etc/shadow was
# written by the user (in this screen or, before 0.7.3, chosen when "No password in local network" was turned off); the
# random password made at first boot does not count: the user doesn't know it.
#
# The file imports nothing from enigma2 at load: PC tests change ROOT.

import json
import os
import time

RADACINA = ""

CALE_ALEGERE = "/etc/hdsatelit-ssh/parola-locala.json"
CALE_PAROLA = "/etc/hdsatelit-ssh/parola"
CALE_REGULA_SSH = "/etc/security/hds-ssh-retea-locala.conf"
CALE_REGULA_FTP = "/etc/security/hds-ftp-retea-locala.conf"

WEB = "web"
FTP = "ftp"
SSH = "ssh"
MODULE = "module"
PLUGINURI = "pluginuri"
SERVICII = (WEB, FTP, SSH, MODULE, PLUGINURI)

# password text is accepted as is, just without a newline (password stays on one line in files and chpasswd)
MAX_PAROLA = 256


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, NameError):
		return text


def N_(text):
	return text


def _cale(cale):
	return RADACINA + cale if RADACINA else cale


# ---------------------------------------------------------------- addresses from the home network


def _ipv4(text):
	parti = text.split(".")
	if len(parti) != 4:
		return None
	octeti = []
	for p in parti:
		if not p or len(p) > 3 or any(c not in "0123456789" for c in p):
			return None
		v = int(p)
		if v > 255:
			return None
		octeti.append(v)
	return octeti


def esteAdresaLocala(adresa):
	"""True for a home network address: 127/8, 10/8, 172.16/12, 192.168/16, 169.254/16 (and written as IPv6,
	::ffff:a.b.c.d), ::1, fe80::/10, fc00::/7 (thus also fd00::/8). Not 100.64/10 (carrier NAT, addresses shared between
	subscribers) and no public address. Without the ipaddress module (separate package, not in image)."""
	if not adresa:
		return False
	a = str(adresa).strip().lower()
	if a.startswith("[") and a.endswith("]"):
		a = a[1:-1]
	a = a.split("%", 1)[0]  # zona IPv6 (fe80::1%eth0)
	if a.startswith("::ffff:"):
		a = a[len("::ffff:"):]
	o = _ipv4(a)
	if o is not None:
		return (o[0] in (10, 127) or (o[0] == 172 and 16 <= o[1] <= 31) or (o[0] == 192 and o[1] == 168)
			or (o[0] == 169 and o[1] == 254))
	if ":" not in a or any(c not in "0123456789abcdef:" for c in a):
		return False
	if a == "::1":
		return True
	primul = a.split(":", 1)[0]
	if not primul or len(primul) > 4:
		return False
	v = int(primul, 16)
	return (v & 0xffc0) == 0xfe80 or (v & 0xfe00) == 0xfc00


# ---------------------------------------------------------------- user choice


def _citeste(cale, maxim=65536):
	try:
		with open(_cale(cale), "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return None


def _scrieAtomic(cale, text, mod):
	tinta = _cale(cale)
	dosar = os.path.dirname(tinta)
	if dosar and not os.path.isdir(dosar):
		os.makedirs(dosar, 0o700)
	nou = tinta + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mod)
	with os.fdopen(fd, "w", encoding="utf-8") as f:
		f.write(text)
		f.flush()
		try:
			os.fsync(f.fileno())
		except OSError:
			pass
	try:
		os.chmod(nou, mod)
	except OSError:
		pass
	os.replace(nou, tinta)


def _regulaLibera(cale):
	"""True when the pam_access rules file has a "-" rule (entry without password from home); None when missing."""
	text = _citeste(cale)
	if text is None:
		return None
	return any(l.startswith("-") for l in text.splitlines())


def _dinFabrica():
	"""Choice from before the file. On a receiver updated from an old version: whoever turned off "No password in local
	network" (rule without "-") had chosen their password and saw it on screen, so they know it: password remains required
	for SSH and FTP, as before. Otherwise (factory): not set, with All checkbox ready for when the user sets it."""
	if _regulaLibera(CALE_REGULA_SSH) is False:
		return {"pusa": True, "unde": [SSH, FTP]}
	return {"pusa": False, "unde": list(SERVICII)}


# Choice is read from disk once (and again only when ROOT changes, in tests). Web interface asks at every
# request, on the enigma2 thread, where the disk is not touched for it (not even a stat). Only this process
# writes it (_salveaza: TV and web interface are both in enigma2), and the settings copy is restored before
# the interface starts. Whoever writes the file from outside (tests, tools) calls uitaAlegerea().
_ALEGERE = {"semn": None, "a": None}
# if the password in /etc/shadow is still the user's (parolaPusa): remembered for at most one minute, so a web request
# doesn't read /etc/shadow; a password changed by other means (passwd) is seen after at most one minute
_PUSA = {"semn": None, "cand": 0.0, "pusa": None}
PUSA_TINUTA = 60.0


def alegere():
	"""{"pusa": bool, "unde": [services]}, from memory after the first read (see _ALEGERE)."""
	if _ALEGERE["a"] is None or _ALEGERE["semn"] != RADACINA:
		_ALEGERE["semn"], _ALEGERE["a"] = RADACINA, _alegereDePeDisc()
	a = _ALEGERE["a"]
	return {"pusa": a["pusa"], "unde": list(a["unde"])}


def uitaAlegerea():
	"""Choice and password status are read again from disk on the next query (after an external write)."""
	_ALEGERE["a"] = None
	_PUSA["pusa"] = None


def _alegereDePeDisc():
	text = _citeste(CALE_ALEGERE)
	if text is None:
		return _dinFabrica()
	try:
		d = json.loads(text)
	except ValueError:
		return _dinFabrica()
	if not isinstance(d, dict):
		return _dinFabrica()
	unde = [s for s in SERVICII if s in (d.get("unde") or [])]
	return {"pusa": bool(d.get("pusa")), "unde": unde}


def _salveaza(a):
	nou = {"pusa": bool(a["pusa"]), "unde": [s for s in SERVICII if s in a["unde"]]}
	uitaAlegerea()
	_scrieAtomic(CALE_ALEGERE, json.dumps(nou, sort_keys=True) + "\n", 0o600)
	_ALEGERE["semn"], _ALEGERE["a"] = RADACINA, nou


def parolaPusa(a=None):
	"""True when the user has set their password and it is still the root password (not changed by other means, e.g., with passwd)."""
	a = alegere() if a is None else a
	if not a["pusa"]:
		return False
	acum = time.monotonic()
	if _PUSA["pusa"] is not None and _PUSA["semn"] == RADACINA and 0 <= acum - _PUSA["cand"] < PUSA_TINUTA:
		return _PUSA["pusa"]
	try:
		from Components import HdsAccesSsh as A
	except ImportError:
		return True
	pusa = A.felParola() == "pusa" and not A.parolaAlta()
	_PUSA["semn"], _PUSA["cand"], _PUSA["pusa"] = RADACINA, acum, pusa
	return pusa


def ceruta(serviciu):
	"""True when the service requires the user's password in the home network (password set and checked there)."""
	a = alegere()
	return serviciu in a["unde"] and parolaPusa(a)


def verifica(parola):
	"""True when `parola` is the user's password. Compared with the text kept on the receiver (in constant time); when
	text is missing, with root's hash from /etc/shadow (crypt). Without password set: False (nothing to verify)."""
	if not isinstance(parola, str) or "\n" in parola or "\x00" in parola or len(parola) > MAX_PAROLA:
		return False
	if not parolaPusa():
		return False
	import hmac
	text = _citeste(CALE_PAROLA, MAX_PAROLA + 8)
	if text is not None:
		return hmac.compare_digest(text.rstrip("\r\n").encode("utf-8"), parola.encode("utf-8"))
	try:
		import crypt
		for linie in (_citeste("/etc/shadow") or "").splitlines():
			campuri = linie.split(":")
			if campuri[0] == "root" and len(campuri) > 1 and campuri[1][:1] not in ("", "!", "*"):
				facut = crypt.crypt(parola, campuri[1])
				return bool(facut) and hmac.compare_digest(facut, campuri[1])
	except Exception:
		return False
	return False


def motivParola(text):
	"""Why text cannot be set as password, or "". Any text works (even "123"); only empty and newline do not, because the
	password stays on a single line."""
	if not text:
		return _("Scrie parola.")
	if "\n" in text or "\r" in text or "\x00" in text:
		return _("Parola nu poate avea rând nou.")
	# hash program limit (openssl passwd -6 takes at most 256 bytes; a letter with diacritics has 2)
	if len(text.encode("utf-8")) > MAX_PAROLA:
		return _("Parola are prea multe semne: cel mult %d.") % MAX_PAROLA
	return ""


# ---------------------------------------------------------------- applying to service files


def textRegula(liber, nume):
	"""Service pam_access rules: "-" here means entry without password from home (see /etc/pam.d/*), "+ :
	ALL : ALL" password verification for everyone else."""
	from Components.HdsAccesSsh import RETELE_LOCALE
	if liber:
		return ("# %s: fara parola in reteaua de acasa (Setari > Retea > Parola receptorului).\n"
			"# Regula - lasa root sa intre fara parola de la adresele din reteaua de acasa; din afara casei se cere.\n"
			"- : root : %s\n+ : ALL : ALL\n" % (nume, " ".join(RETELE_LOCALE)))
	return ("# %s: cu parola omului si in reteaua de acasa (Setari > Retea > Parola receptorului).\n"
		"+ : ALL : ALL\n" % nume)


def aplicaReguli(a=None):
	"""Writes SSH (and Telnet) and FTP rules based on choice. Returns True if both succeeded."""
	a = alegere() if a is None else a
	pusa = parolaPusa(a)
	bine = True
	for serviciu, cale, nume in ((SSH, CALE_REGULA_SSH, "SSH, SFTP si Telnet"), (FTP, CALE_REGULA_FTP, "FTP")):
		liber = not (pusa and serviciu in a["unde"])
		try:
			_scrieAtomic(cale, textRegula(liber, nume), 0o644)
		except (IOError, OSError):
			bine = False
			continue
		if _regulaLibera(cale) is not liber:
			bine = False
	return bine


def aplicaModule(a=None):
	"""Access module web interfaces: with checkmark, httpuser = root and httppwd = user password in [webif]; without it,
	the lines written by us are removed (those manually added by the user remain). Applies at the next module start."""
	a = alegere() if a is None else a
	parola = None
	if MODULE in a["unde"] and parolaPusa(a):
		parola = (_citeste(CALE_PAROLA, MAX_PAROLA + 8) or "").rstrip("\r\n") or None
	try:
		from Components import HdsModuleAcces as M
		return M.puneParolaWeb(parola)
	except Exception as eroare:
		print("[HdsParolaLocala] interfetele modulelor de acces: %s" % eroare)
		return False


CALE_PLUGINURI = "/etc/hdsatelit-ssh/parola-locala-pluginuri.json"


def aplicaPluginuri(a=None):
	"""Other plugin web interfaces that have their own password setting (config.<Plugin>.auth, with root password). With checkmark
	it starts; without it, it stops ONLY where we started it (list in CALE_PLUGINURI): a password set by the user directly in the
	plugin remains, and with it their protection for access from outside the home. On PC (without enigma2) it does nothing."""
	a = alegere() if a is None else a
	cere = PLUGINURI in a["unde"] and parolaPusa(a)
	try:
		from Components.config import config, configfile
	except ImportError:
		return False
	try:
		puse = json.loads(_citeste(CALE_PLUGINURI) or "[]")
		puse = [x for x in puse if isinstance(x, str)] if isinstance(puse, list) else []
	except ValueError:
		puse = []
	noi = list(puse)
	schimbat = False
	for nume in list(getattr(config, "content", None) and config.content.items or []):
		if not nume[:1].isupper():
			continue
		sectiune = getattr(config, nume, None)
		auth = getattr(getattr(sectiune, "content", None), "items", {}).get("auth")
		if auth is None or not isinstance(getattr(auth, "value", None), bool):
			continue
		if cere and not auth.value:
			auth.value = True
			auth.save()
			schimbat = True
			noi.append(nume)
		elif not cere and auth.value and nume in puse:
			auth.value = False
			auth.save()
			schimbat = True
			noi.remove(nume)
	if schimbat:
		configfile.save()
	if noi != puse:
		try:
			_scrieAtomic(CALE_PLUGINURI, json.dumps(sorted(set(noi))) + "\n", 0o600)
		except (IOError, OSError):
			return False
	return True


def aplicaTot(a=None):
	a = alegere() if a is None else a
	bine = aplicaReguli(a)
	aplicaModule(a)
	aplicaPluginuri(a)
	# network sharing (Samba) requires password along with FTP: smbpasswd and folder rewritten (Components/HdsSamba.py)
	try:
		from Components import HdsSamba
		HdsSamba.aplicaParola()
	except Exception as eroare:
		print("[HdsParolaLocala] Samba: %s" % eroare)
	return bine


def puneParola(parola, unde=None):
	"""User writes password (first time or other): (success, message). First time it applies everywhere (All checkbox), then
	chosen checkboxes remain. `unde`: new checkboxes (None: previous ones)."""
	from Components import HdsAccesSsh as A
	motiv = motivParola(parola)
	if motiv:
		return False, motiv
	a = alegere()
	prima = not parolaPusa(a)
	cod, eroare = A._programParola("pune", parola)
	if cod == 2:
		return False, _("Programul parolei de pe receptor e vechi și nu primește o parolă aleasă. Actualizează "
			"receptorul, apoi încearcă din nou.")
	if cod != 0:
		return False, _("Parola nu s-a putut pune.") + (" (%s)" % eroare if eroare else "")
	a["pusa"] = True
	if unde is not None:
		a["unde"] = [s for s in SERVICII if s in unde]
	elif prima or not a["unde"]:
		a["unde"] = list(SERVICII)
	try:
		_salveaza(a)
	except (IOError, OSError):
		return False, _("Setarea nu s-a putut salva.")
	if not aplicaTot(a):
		return False, _("Parola e pusă, dar regulile pentru SSH și FTP nu s-au putut scrie.")
	return True, _("Parola e pusă. În rețeaua de acasă se cere numai unde e bifată.")


def seteazaUnde(unde):
	"""Checkboxes: where the set password is required. Without any checkbox, the password remains set but is not required anywhere."""
	a = alegere()
	a["unde"] = [s for s in SERVICII if s in (unde or [])]
	try:
		_salveaza(a)
	except (IOError, OSError):
		return False, _("Setarea nu s-a putut salva.")
	if not aplicaTot(a):
		return False, _("Setarea e salvată, dar regulile pentru SSH și FTP nu s-au putut scrie.")
	return True, _("Salvat.")


def stergeParola():
	"""Back to "not set": no password required at home. Text kept on receiver is deleted (hds-ssh-parola hides);
	hash in /etc/shadow remains (password is not accepted from outside anyway, and at home PAM allows anything).
	Checkboxes remain ready for next time."""
	from Components import HdsAccesSsh as A
	a = alegere()
	a["pusa"] = False
	try:
		_salveaza(a)
	except (IOError, OSError):
		return False, _("Setarea nu s-a putut salva.")
	bine = aplicaTot(a)
	A._programParola("ascunde")
	if not bine:
		return False, _("Parola e ștearsă, dar regulile pentru SSH și FTP nu s-au putut scrie.")
	return True, _("Parola e ștearsă. În rețeaua de acasă nu se mai cere nicio parolă.")


# ---------------------------------------------------------------- texts (same on TV and web)

TXT_SERVICII = (
	(WEB, N_("Interfața web și aplicațiile de telefon")),
	(FTP, N_("FTP și Samba")),
	(SSH, N_("Telnet și SSH")),
	(MODULE, N_("Interfețele web ale modulelor de acces")),
	(PLUGINURI, N_("Alte interfețe web (pluginuri)")),
)


# short location names, for the row below the password (two rows even at 130% font size)
TXT_SERVICII_SCURT = (
	(WEB, N_("interfața web")),
	(FTP, N_("FTP și Samba")),
	(SSH, N_("Telnet și SSH")),
	(MODULE, N_("modulele de acces")),
	(PLUGINURI, N_("pluginuri")),
)


def textStare(a=None):
	"""A short row (at most two rows on screen): where the password is required now."""
	a = alegere() if a is None else a
	if not parolaPusa(a) or not a["unde"]:
		return _("În casă nu se cere nicio parolă. Unde un program cere neapărat una, merge root cu orice parolă.")
	if all(s in a["unde"] for s in SERVICII):
		return _("Parola ta se cere în casă peste tot.")
	return _("Parola ta se cere în casă la: %s.") % ", ".join(
		_(t) for s, t in TXT_SERVICII_SCURT if s in a["unde"])


def parolaSalvata(a=None):
	"""Existing password text, without changing service verification."""
	if not parolaPusa(a):
		return ""
	return (_citeste(CALE_PAROLA, MAX_PAROLA + 8) or "").rstrip("\r\n")


def textParola(a=None):
	return parolaSalvata(a) or (_("Parola existentă nu are textul salvat.") if parolaPusa(a) else _("Fără parolă"))
