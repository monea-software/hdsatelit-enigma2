# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSamba.py: "Network sharing (Samba)" setting (Settings > Network and Internet, hds_samba section from setup.xml; in web
# the Samba card from the /network page, retea_web.py). 0.7.5/0.7.6, MA9 and SMB, TODO 15.11 06:20 (tfrc, TODO 09.11 17:30).
#
# What it does: receiver folders are visible from the computer or phone in the house, like \\hdsatelit.local\Harddisk.
#   - Yes/No (config.usage.hds_samba, factory No) and folder (config.usage.hds_samba_dosar, factory /media/hdd).
#   - Enabled = works without further steps (rule 1f): if Samba server is missing, it installs itself from image
#     feed (opkg update, opkg install samba; wsdd2 comes with it, so receiver appears in Network on Windows);
#     default folder; network name is receiver name (hdsatelit.local, second hdsatelit2.local).
#   - Selected disk not mounted (/media/hdd empty on internal memory): shares /media (all sticks and disks), not the
#     empty folder on internal memory, and reports status.
#   - Password: same as for FTP (Components/HdsParolaLocala.py, "FTP and Samba" checkbox). When the user set their receiver
#     password and it is requested for FTP, Samba requests it too (root user). Otherwise, root has an empty password and the
#     folder also accepts guests (Kodi, VLC, Android). Windows 11 24H2 no longer accepts guests, so root is written there and
#     the password field remains empty; the status shows exactly what is written. No one is accepted from outside the house
#     (hosts allow with home networks, same as for SSH: HdsAccesSsh.RETELE_LOCALE).
#
# The samba package (OE-Alliance, read from .ipk 4.25.0-r2): smb.conf includes distro/smb-global.conf (which includes
# distro/smb-shares.conf, with [Root] = / and [Harddisk] = /media/hdd for root), then smb-shares.conf, created by
# /etc/init.d/samba at start and reload from /etc/samba/shares/*.conf. The script DELETES a file from shares/ that does not
# have a single "path =" line with an existing folder, so here: one file per section, one path, rewritten at each application.
# Sections with the same name merge in Samba (later values win), so [Root] and [Harddisk] from the package stop (available
# = no) when the user has chosen another folder, and the chosen folder replaces their values. Password:
# /etc/samba/private/smbpasswd (passdb smbpasswd), written here directly, 0600: NT hash (MD4 on UTF-16LE, from
# Components/HdsReteaSmb.md4); the password does not pass through any program, it is not written to the log. Stopped: smbd
# stopped, removed from startup (update-rc.d -f samba remove; a package update puts it back, so at interface startup it
# is stopped again) and root account disabled in smbpasswd.
#
# THREAD: the setting notifier takes values on the enigma2 thread and starts the application on a
# separate thread, after ASTEPTARE_S (left/right on TV does not install on every press); one thread at a
# time (_LOCK). The file imports nothing from enigma2 on load: PC tests change ROOT and PROGRAMS.

import os
import subprocess
import threading
import time

RADACINA = ""
CAI = {
	"init": "/etc/init.d/samba",
	"smbd": "/usr/sbin/smbd",
	"shares": "/etc/samba/shares",
	"smbpasswd": "/etc/samba/private/smbpasswd",
	"hostname": "/etc/hostname",
	"proc": "/proc",
	"jurnal_opkg": "/tmp/hds-samba-opkg.log",
}
PROGRAME = {
	"opkg": "/usr/bin/opkg",
	"update-rc.d": "/usr/sbin/update-rc.d",
	"sh": "/bin/sh",
}
PACHET = "samba"
PREFIX = "hdsatelit"
TIMP_UPDATE_S = 180
TIMP_INSTALARE_S = 900
TIMP_INIT_S = 60
ASTEPTARE_S = 2.0

# folders user chooses from: (path, network name, choice text)
DOSAR_IMPLICIT = "/media/hdd"
DOSAR_REZERVA = "/media"


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated on display."""
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


DOSARE = (
	(DOSAR_IMPLICIT, "Harddisk", N_("Discul (/media/hdd)")),
	(DOSAR_REZERVA, "Media", N_("Toate stickurile și discurile (/media)")),
	("/", "Root", N_("Tot receptorul (/)")),
)
# sections placed by package in distro/smb-shares.conf: (name, folder)
SECTIUNI_PACHET = (("Root", "/"), ("Harddisk", DOSAR_IMPLICIT))

T_OPRITA = N_("Oprită: dosarele receptorului nu se văd în rețea.")
T_INSTALEZ = N_("Se instalează Samba din feedul imaginii...")
T_PORNESC = N_("Se pornește...")
T_PORNITA = N_("Pornită. În Windows scrie în bara de adrese din Explorer: %s")
T_ALTE = N_("Pe telefon sau televizor (VLC, Kodi) și pe Mac: %s")
T_FARA_PAROLA = N_("Utilizator: root. Parola: lasă câmpul gol.")
T_CU_PAROLA = N_("Utilizator: root. Parola: parola receptorului (Setări > Rețea > Parola receptorului).")
T_REZERVA = N_("Discul nu e montat: se partajează /media, cu toate stickurile și discurile.")
T_ALTFEL = N_("Serverul Samba rulează, pornit și făcut în afara acestei setări. Alege Da ca să-l facă receptorul.")
T_NU_RULEAZA = N_("Setarea e pornită, dar serverul Samba nu rulează.")
T_LIPSA_FEED = N_("Samba nu e încă în feedul acestei imagini. Încearcă după următoarea actualizare.")
T_NEINSTALAT = N_("Samba nu s-a instalat. Verifică legătura la internet, apoi alege din nou Da.")
T_OPKG_OCUPAT = N_("Altă instalare rulează acum. Samba se instalează la următoarea alegere sau pornire.")
T_FARA_OPKG = N_("Instalarea pachetelor nu este disponibilă în această imagine.")


def _jurnal(text):
	print("[HdsSamba] %s" % text)


def _cale(cale):
	return RADACINA + cale if RADACINA else cale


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
		os.makedirs(dosar, 0o755)
	nou = tinta + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mod)
	with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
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


def _sterge(cale):
	try:
		os.remove(_cale(cale))
		return True
	except OSError:
		return False


# ---------------------------------------------------------------- what is on the receiver

def instalat():
	"""True when Samba server is installed (smbd and its startup script)."""
	return os.path.isfile(_cale(CAI["smbd"])) and os.path.isfile(_cale(CAI["init"]))


def ruleaza():
	"""True when an smbd process is running (/proc/<pid>/comm)."""
	proc = _cale(CAI["proc"])
	try:
		nume = os.listdir(proc)
	except OSError:
		return False
	for pid in nume:
		if not pid.isdigit():
			continue
		try:
			with open(os.path.join(proc, pid, "comm"), "rb") as f:
				if f.read(32).strip() == b"smbd":
					return True
		except (IOError, OSError):
			continue
	return False


def numeGazda():
	"""Receiver network name (/etc/hostname), factory hdsatelit."""
	text = (_citeste(CAI["hostname"], 256) or "").strip().split("\n")[0].strip()
	ok = text and all(c.isalnum() or c in "-." for c in text) and len(text) <= 63
	return text if ok else "hdsatelit"


def _montat(cale):
	"""True when folder is (or leads to) a mount point: /media/hdd without disk is an empty folder on internal memory."""
	reala = os.path.realpath(_cale(cale))
	if RADACINA:
		# on PC: mounting is imitated with .mounted file in folder
		return os.path.isdir(reala) and os.path.exists(os.path.join(reala, ".montat"))
	return os.path.ismount(reala)


def dosarEfectiv(ales):
	"""(shared folder, network name, reserve): chosen folder, or /media when chosen disk is not mounted."""
	for cale, nume, _text in DOSARE:
		if cale == ales:
			break
	else:
		ales, nume = DOSAR_IMPLICIT, "Harddisk"
	if ales in ("/", DOSAR_REZERVA):
		return ales, nume, False
	if _montat(ales):
		return ales, nume, False
	return DOSAR_REZERVA, "Media", True


# ---------------------------------------------------------------- parola

def parolaSamba():
	"""(password text, required): receiver password when set and required for FTP ("FTP and Samba" checkbox), otherwise
	("", False): root with empty password, and folder accepts guests."""
	try:
		from Components import HdsParolaLocala as P
	except ImportError:
		return "", False
	try:
		if not P.ceruta(P.FTP):
			return "", False
		text = (P._citeste(P.CALE_PAROLA, P.MAX_PAROLA + 8) or "").rstrip("\r\n")
	except Exception as eroare:
		_jurnal("parola receptorului: %s" % eroare.__class__.__name__)
		return "", False
	if not text:
		return "", False
	return text, True


def cuParola():
	"""True when Samba requires receiver password (set and required for FTP). Only remembered reads (runs on enigma2 thread)."""
	try:
		from Components import HdsParolaLocala as P
		return bool(P.ceruta(P.FTP))
	except Exception:
		return False


def hashNt(parola):
	"""NT hash (MD4 on UTF-16LE), uppercase, as in smbpasswd."""
	from Components.HdsReteaSmb import md4
	return md4((parola or "").encode("utf-16-le")).hex().upper()


def randSmbpasswd(parola, activ=True, cand=None):
	"""The root entry in smbpasswd: flags (11 characters in brackets). U = regular account, D = disabled."""
	steaguri = ("U" if activ else "DU").ljust(11)
	return "root:0:%s:%s:[%s]:LCT-%08X:\n" % ("X" * 32, hashNt(parola), steaguri, int(cand if cand is not None else time.time()))


def scrieSmbpasswd(parola, activ=True):
	"""Writes root line in smbpasswd (0600); accounts added by user with smbpasswd remain. True if successful."""
	altele = [r for r in (_citeste(CAI["smbpasswd"], 1 << 20) or "").splitlines(True)
		if r.strip() and not r.startswith("root:")]
	altele = [r.rstrip("\r\n") + "\n" for r in altele]
	try:
		_scrieAtomic(CAI["smbpasswd"], "".join(altele) + randSmbpasswd(parola, activ), 0o600)
		return True
	except (IOError, OSError) as eroare:
		_jurnal("smbpasswd nu se poate scrie: %s" % eroare.__class__.__name__)
		return False


# ---------------------------------------------------------------- shared folders

def hostsAllow():
	try:
		from Components.HdsAccesSsh import RETELE_LOCALE
	except ImportError:
		RETELE_LOCALE = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "::1",
			"fe80::/10", "fc00::/7")
	return " ".join(RETELE_LOCALE)


def textSectiune(nume, cale, cu_parola):
	"""Shared folder section. Values set here replace those from package (same section)."""
	randuri = [
		"# Scris de receptor (Setari > Retea > Partajare in retea). Se rescrie la fiecare schimbare.",
		"[%s]" % nume,
		"\tcomment = HD Satelit",
		"\tpath = %s" % cale,
		"\tavailable = yes",
		"\tbrowseable = yes",
		"\tread only = no",
		"\tforce user = root",
		"\tforce create mode = 0644",
		"\tforce directory mode = 0755",
		"\twide links = yes",
		"\tfollow symlinks = yes",
		"\thosts allow = %s" % hostsAllow(),
	]
	if cu_parola:
		randuri += ["\tguest ok = no", "\tvalid users = root"]
	else:
		# no password: root with empty password and guests (valid users empty = anyone who entered)
		randuri += ["\tguest ok = yes", "\tvalid users ="]
	return "\n".join(randuri) + "\n"


def textOprita(nume, cale):
	"""A disabled section of the package (different folder selected)."""
	return ("# Scris de receptor: sectiunea pachetului oprita, omul a ales alt dosar.\n"
		"[%s]\n\tpath = %s\n\tavailable = no\n" % (nume, cale))


def fisierSectiune(nume):
	return "%s/%s-%s.conf" % (CAI["shares"], PREFIX, nume.lower())


def fisiereleNoastre():
	"""Files written by us in /etc/samba/shares (names start with PREFIX)."""
	dosar = _cale(CAI["shares"])
	try:
		return sorted("%s/%s" % (CAI["shares"], n) for n in os.listdir(dosar)
			if n.startswith(PREFIX + "-") and n.endswith(".conf"))
	except OSError:
		return []


def scrieSectiuni(ales, cu_parola):
	"""Writes shared folder and stops package sections that are not it. (folder, name, reserve)."""
	cale, nume, rezerva = dosarEfectiv(ales)
	dorite = {fisierSectiune(nume): textSectiune(nume, cale, cu_parola)}
	for n, c in SECTIUNI_PACHET:
		if n != nume:
			dorite[fisierSectiune(n)] = textOprita(n, c)
	for f in fisiereleNoastre():
		if f not in dorite:
			_sterge(f)
	for f, text in dorite.items():
		if _citeste(f) != text:
			_scrieAtomic(f, text, 0o644)
	return cale, nume, rezerva


def scoateSectiuni():
	"""Disabled: shared folder removed; package sections remain stopped (if smbd starts anyway)."""
	for f in fisiereleNoastre():
		_sterge(f)
	for n, c in SECTIUNI_PACHET:
		_scrieAtomic(fisierSectiune(n), textOprita(n, c), 0o644)


# ---------------------------------------------------------------- programs

def _ruleaza(argv, termen, iesire=None):
	"""(code, None); -1 program missing, -2 deadline passed."""
	try:
		p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=iesire or subprocess.DEVNULL,
			stderr=subprocess.STDOUT if iesire else subprocess.DEVNULL, close_fds=True)
	except OSError:
		return -1
	try:
		return p.wait(termen)
	except subprocess.TimeoutExpired:
		try:
			p.kill()
			p.wait(5)
		except Exception:
			pass
		return -2


def _init(comanda):
	return _ruleaza([PROGRAME["sh"], _cale(CAI["init"]), comanda], TIMP_INIT_S)


def _laPornire(da):
	program = PROGRAME["update-rc.d"]
	if not os.path.isfile(_cale(program)) and not RADACINA:
		return -1
	argv = [program, PACHET, "defaults"] if da else [program, "-f", PACHET, "remove"]
	return _ruleaza(argv, TIMP_INIT_S)


def _opkgOcupat():
	try:
		from Components.HdsActualizari import opkg_ocupat
		return bool(opkg_ocupat("/"))
	except Exception:
		return False


def instaleaza():
	"""opkg update, then opkg install samba. (success, empty message or reason for user)."""
	if not os.path.isfile(_cale(PROGRAME["opkg"])) and not RADACINA:
		return False, T_FARA_OPKG
	if _opkgOcupat():
		return False, T_OPKG_OCUPAT
	try:
		fd = os.open(_cale(CAI["jurnal_opkg"]), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
			0o600)
		iesire = os.fdopen(fd, "wb")
	except OSError:
		iesire = None
	try:
		_jurnal("opkg update, apoi opkg install %s" % PACHET)
		_ruleaza([PROGRAME["opkg"]] + _argumenteUpdate(), TIMP_UPDATE_S, iesire)
		from Components.HdsPachete import cu_lista
		cod = cu_lista([PROGRAME["opkg"], "install", PACHET], lambda a: _ruleaza(a, TIMP_INSTALARE_S, iesire), RADACINA or "/")         # COR2412A
	finally:
		if iesire is not None:
			iesire.close()
	# 0.7.9 (BLD8): packages downloaded by opkg reside in /var/cache/opkg, in RAM; deleted after installation.
	try:
		from Components import HdsCuratenie
		HdsCuratenie.golesteCacheOpkgDupa([PROGRAME["opkg"], "install", PACHET])
	except Exception:
		pass
	if cod == 0 and instalat():
		return True, ""
	return False, motivInstalare(_citeste(CAI["jurnal_opkg"], 262144) or "")


def motivInstalare(jurnal_opkg):
	"""Reason for user from opkg log: package missing from feed or other (internet)."""
	text = (jurnal_opkg or "")[-8192:].lower()
	if "unknown package" in text or "cannot find package" in text or "no packages installed" in text:
		return T_LIPSA_FEED
	return T_NEINSTALAT


# ---------------------------------------------------------------- applying

_ZAVOR = threading.Lock()
_STARE = {"lucru": "", "eroare": "", "rezerva": False, "dosar": "", "nume": "", "cu_parola": False}
_CEAS = [None]


def aplica(da, ales=DOSAR_IMPLICIT):
	"""Applies choice (on separate thread: can install from feed). Returns status (dict)."""
	with _ZAVOR:
		_STARE["eroare"] = ""
		if not da:
			_STARE["lucru"] = ""
			if instalat():
				_init("stop")
				_laPornire(False)
				parola, _c = parolaSamba()
				scrieSmbpasswd(parola, activ=False)
				scoateSectiuni()
			_jurnal("oprita")
			return dict(_STARE)
		if not instalat():
			_STARE["lucru"] = T_INSTALEZ
			ok, motiv = instaleaza()
			if not ok:
				_STARE["lucru"], _STARE["eroare"] = "", motiv
				_jurnal("instalarea nu a mers")
				return dict(_STARE)
		_STARE["lucru"] = T_PORNESC
		parola, cu_parola = parolaSamba()
		scrieSmbpasswd(parola, activ=True)
		cale, nume, rezerva = scrieSectiuni(ales, cu_parola)
		_STARE.update(dosar=cale, nume=nume, rezerva=rezerva, cu_parola=cu_parola)
		_laPornire(True)
		_init("restart" if ruleaza() else "start")
		_STARE["lucru"] = ""
		_jurnal("pornita: %s ca %s, %s" % (cale, nume, "cu parola" if cu_parola else "fara parola"))
		return dict(_STARE)


def aplicaParola():
	"""Receiver password changed (HdsParolaLocala.aplicaTot): smbpasswd and folder rewritten, then reload, on separate
	thread. Without Samba installed or running, does nothing."""
	if not instalat():
		return False
	ales = _ALES[0]
	if ales is None:
		return False
	da, dosar = ales

	def lucreaza():
		with _ZAVOR:
			parola, cu_parola = parolaSamba()
			scrieSmbpasswd(parola, activ=da)
			if da:
				cale, nume, rezerva = scrieSectiuni(dosar, cu_parola)
				_STARE.update(dosar=cale, nume=nume, rezerva=rezerva, cu_parola=cu_parola)
				if ruleaza():
					_init("reload")
	_porneste(lucreaza)
	return True


def _porneste(functie, *argumente):
	t = threading.Thread(target=functie, args=argumente, name="HdsSamba")
	t.daemon = True
	t.start()
	return t


# last choice taken on enigma2 thread: (yes, folder)
_ALES = [None]


def programeaza(da, ales):
	"""User choice (taken on thread enigma2): applied after ASTEPTARE_S, only the last one."""
	_ALES[0] = (bool(da), ales)
	if _CEAS[0] is not None:
		_CEAS[0].cancel()
	ceas = threading.Timer(ASTEPTARE_S, aplica, (bool(da), ales))
	ceas.daemon = True
	_CEAS[0] = ceas
	if da and not instalat():
		_STARE["lucru"] = T_INSTALEZ
	ceas.start()


def laPornire(da, ales, atinsa=True):
	"""At interface boot: enabled, but missing or stopped, brought to choice; disabled, but smbd running
	(package update put it at boot), stopped. Setting untouched by user (Factory No, unsaved) touches nothing:
	whoever installed and configured Samba themselves before 0.7.6 keeps it that way, with their passwords."""
	if not atinsa:
		_ALES[0] = None
		return None
	_ALES[0] = (bool(da), ales)
	if da or (instalat() and ruleaza()):
		_porneste(aplica, bool(da), ales)
	return None


# ---------------------------------------------------------------- status for screen and web

def adresa(nume=None):
	"""\\\\<host>.local\\<name>"""
	return "\\\\%s.local\\%s" % (numeGazda(), nume or _STARE.get("nume") or "Harddisk")


def adresaSmb(nume=None):
	return "smb://%s.local/%s" % (numeGazda(), nume or _STARE.get("nume") or "Harddisk")


def stare(da=None, ales=None):
	"""{"started", "installed", "running", "address", "adresa_smb", "cu_parola", "reserve", "work", "error", "lines"}."""
	if da is None or ales is None:
		da, ales = _ALES[0] or (False, DOSAR_IMPLICIT)
	inst = instalat()
	merge = inst and ruleaza()
	_cale_ef, nume, rezerva = dosarEfectiv(ales)
	cu_parola = cuParola() if da else False
	rez = {"pornita": bool(da), "instalat": inst, "ruleaza": merge, "adresa": adresa(nume), "adresa_smb": adresaSmb(nume),
		"cu_parola": cu_parola, "rezerva": rezerva, "lucru": _t(_STARE["lucru"]) if _STARE["lucru"] else "",
		"eroare": _t(_STARE["eroare"]) if _STARE["eroare"] else ""}
	rez["linii"] = linii(rez)
	return rez


def linii(s):
	"""Status lines, translated: same on TV and web."""
	if not s["pornita"]:
		return [_t(T_ALTFEL)] if s["ruleaza"] else [_t(T_OPRITA)]
	if s["lucru"]:
		return [s["lucru"]]
	if s["eroare"]:
		return [s["eroare"]]
	if not s["ruleaza"]:
		return [_t(T_NU_RULEAZA)]
	rez = [_t(T_PORNITA) % s["adresa"], _t(T_CU_PAROLA) if s["cu_parola"] else _t(T_FARA_PAROLA)]
	if s["rezerva"]:
		rez.append(_t(T_REZERVA))
	rez.append(_t(T_ALTE) % s["adresa_smb"])
	return rez


# ---------------------------------------------------------------- settings

def _schimbat(element=None):
	try:
		from Components.config import config
		u = config.usage
		alegere = (bool(u.hds_samba.value), u.hds_samba_dosar.value)
		# screen save calls notifier even without change: same choice, no error, not applied again
		if alegere == _ALES[0] and not _STARE["eroare"]:
			return
		programeaza(*alegere)
	except Exception as eroare:
		_jurnal("aplicarea setarii: %s" % eroare)


def _stareSetare():
	return stare()["linii"]


def initConfig():
	"""From InitUsageConfig: config.usage.hds_samba (Yes/No, factory No) and config.usage.hds_samba_dosar; a change
	from the screen or web applies itself ("Cancel" puts the saved value back, with its application). Then the saved
	choice is applied once (laPornire)."""
	from Components.config import config, ConfigYesNo, ConfigSelection
	config.usage.hds_samba = ConfigYesNo(default=False)
	config.usage.hds_samba_dosar = ConfigSelection(default=DOSAR_IMPLICIT, choices=[(c, _t(t)) for c, _n, t in DOSARE])
	for element in (config.usage.hds_samba, config.usage.hds_samba_dosar):
		# Not chosen by user is also written (otherwise looks untouched at next boot)
		element.save_forced = True
		element.callNotifiersOnSaveAndCancel = True
		element.addNotifier(_schimbat, initial_call=False)
		element.hdsStare = _stareSetare   # current status in the settings screen (Screens/Setup.py)
	try:
		atinsa = config.usage.hds_samba.saved_value is not None or config.usage.hds_samba_dosar.saved_value is not None
		laPornire(bool(config.usage.hds_samba.value), config.usage.hds_samba_dosar.value, atinsa)
	except Exception as eroare:
		_jurnal("aplicarea la pornire: %s" % eroare)


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]
