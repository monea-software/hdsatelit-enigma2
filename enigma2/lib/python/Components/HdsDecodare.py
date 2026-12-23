# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDecodare.py: "Decode later" recordings (common logic for TV and web interface).
#
# A recording marked this way is not given to the conditional access module: packets reach the disk encrypted,
# unchanged, along with ECM PIDs from PMT, EIT and TDT (lib/service/servicedvbrecord.cpp, setDecodareMaiTarziu).
# Next to the file, <recording>.ts.hdsdecodare is written (key=value rows, ASCII): version, state (encrypted until
# decoding), ecm=kept, service, program, pmt_pid, caid (systems), ecm_pid (PID:CAID pairs), pid_inregistrate,
# pe_televizor_la_pornire (1: same service was on TV at startup, so the driver linked its key to the
# recording channels too: part of the file may already be clear). The decoding program reads it and updates it.
#
# HIDDEN UNTIL DECODING PROGRAM: the choice (recording window, general setting, web page, /api/timeradd), the mark
# in the movie list and the startup message appear and apply only if the decoding program exists on the
# receiver (CALE_PROGRAM); without it everything behaves as before, and a marked timer is recorded decrypted.
# Manually started recording (REC, Screens/InfoBarGenerics.py) always remains "Decode now".
#
# The file imports nothing from enigma2 on load (PC tests load it directly).

import os

# decoding program (its batch puts it here); without it the choice does not exist
CALE_PROGRAM = "/usr/bin/hds-decodare"
# recording sidecar file (lib/service/servicedvbrecord.cpp, scrieDecodare)
SUFIX = ".hdsdecodare"
# state written at recording; the decoding program changes it to STARE_DECODAT (or deletes the file) at the end
STARE_CRIPTAT = "criptat"
STARE_DECODAT = "decodat"
# choice values (config.recording.hds_decodare, timers.xml, web page, /api/timeradd)
ACUM = "acum"
MAI_TARZIU = "maitarziu"
# at most this many bytes are read from the sidecar file
MAX_FISIER = 8192


def N_(text):
	"""Marks text for xgettext; translation is done at usage."""
	return text


def _(text):
	try:
		import builtins
		return builtins.__dict__.get("_", lambda s: s)(text)
	except Exception:
		return text


TXT_RAND = N_("Decriptarea")
TXT_ACUM = N_("Decriptează acum")
TXT_MAI_TARZIU = N_("Decodează mai târziu")
TXT_AJUTOR = N_("Decriptează acum: înregistrarea se decriptează cât se înregistrează, ca până acum. Decodează mai "
	"târziu: se salvează criptată, cu tot ce trebuie pentru decodare, iar receptorul o decodează mai târziu, când e în "
	"așteptare. Contează numai la canalele criptate.")
TXT_SEMN = N_("Se decodează mai târziu")
TXT_PORNIRE = N_("Înregistrarea aceasta e încă criptată: se decodează mai târziu, când receptorul e în așteptare. O "
	"poți porni după decodare.")


def exista(cale=None):
	"""Decoding program is on the receiver (an executable file)."""
	return os.access(cale or CALE_PROGRAM, os.X_OK) and os.path.isfile(cale or CALE_PROGRAM)


def alegeri():
	"""[(value, translated text)] for choice in recording window and settings."""
	return [(ACUM, _(TXT_ACUM)), (MAI_TARZIU, _(TXT_MAI_TARZIU))]


def implicit(config=None):
	"""New timer choice: True only with decoding program and general setting on "later"."""
	if not exista():
		return False
	try:
		if config is None:
			from Components.config import config
		return config.recording.hds_decodare.value == MAI_TARZIU
	except (AttributeError, KeyError, ImportError):
		return False


def seAplica(t):
	"""Timer `t` is recorded encrypted: marked, not just toggle, decoding program exists."""
	return bool(getattr(t, "hdsDecodareMaiTarziu", False)) and not getattr(t, "justplay", False) and exista()


def dinCerere(text):
	"""Value from web or applications: True (later), False (now) or None (missing or unknown)."""
	text = (text or "").strip().lower()
	if text in (MAI_TARZIU, "mai_tarziu", "1"):
		return True
	if text in (ACUM, "0"):
		return False
	return None


def text(mai_tarziu):
	return MAI_TARZIU if mai_tarziu else ACUM


def caleDisc(cale):
	"""Path of a service (UTF-8 text given by enigma2) as a filename for Python (enigma2 runs with C locale: a name
	with diacritics passes through its bytes), like Screens/MovieSelection.caleDisc."""
	try:
		return os.fsdecode(cale.encode("utf-8", "surrogateescape"))
	except (UnicodeError, AttributeError):
		return cale


def fisierAlaturat(cale_ts):
	return cale_ts + SUFIX


def citeste(cale_ts):
	"""{key: value} from recording's sidecar file, or None if missing or unreadable."""
	try:
		with open(fisierAlaturat(cale_ts), "rb") as f:
			date = f.read(MAX_FISIER)
	except (OSError, IOError, TypeError, ValueError):
		return None
	rez = {}
	for rand in date.decode("ascii", "replace").splitlines():
		rand = rand.strip()
		if not rand or rand.startswith("#") or "=" not in rand:
			continue
		cheie, valoare = rand.split("=", 1)
		rez[cheie.strip()] = valoare.strip()
	return rez


def deDecodat(cale_ts):
	"""Recording `cale_ts` awaits decoding: program exists, sidecar file exists and state is not "decoded". Without
	program: False (everything as before)."""
	if not cale_ts or not exista():
		return False
	date = citeste(cale_ts)
	return date is not None and date.get("stare", STARE_CRIPTAT) != STARE_DECODAT


def peTelevizor(ref_televizor, ref_inregistrare):
	"""Same service (references compared without name and path) is on TV."""
	def cheie(ref):
		if ref is None:
			return None
		try:
			text_ref = ref.toCompareString() if hasattr(ref, "toCompareString") else str(ref)
		except Exception:
			return None
		parti = text_ref.split(":")
		return ":".join(x.upper() for x in parti[:10]) if len(parti) >= 10 else None
	a, b = cheie(ref_televizor), cheie(ref_inregistrare)
	return a is not None and a == b


def aplica(serviciu_inregistrare, pe_televizor=False):
	"""Mark the recording (iRecordableService.setDecodareMaiTarziu): True if the service received the sign."""
	pune = getattr(serviciu_inregistrare, "setDecodareMaiTarziu", None)
	if pune is None:
		return False
	try:
		return pune(True, bool(pe_televizor)) == 0
	except Exception as eroare:
		print("[HdsDecodare] setDecodareMaiTarziu: %s" % eroare)
		return False
