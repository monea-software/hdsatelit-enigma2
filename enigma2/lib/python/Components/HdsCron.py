# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Editarea tabelului cron existent, comuna televizorului si paginii web."""
import builtins
import hashlib
import os
import tempfile
import threading

TABEL = "/etc/cron/crontabs/root"
_LOCK = threading.Lock()


def _(text):
	return getattr(builtins, "_", lambda value: value)(text)


def citeste(cale=None):
	cale = cale or TABEL
	try:
		with open(cale, "rb") as stream:
			data = stream.read()
	except FileNotFoundError:
		data = b""
	except OSError:
		return {"result": False, "revizie": "", "randuri": [], "message": _("Tabelul sarcinilor periodice nu poate fi citit.")}
	return {"result": True, "revizie": hashlib.sha256(data).hexdigest(),
		"randuri": data.decode("utf-8", "surrogateescape").splitlines()}


def _notifica(folder):
	# Protocolul BusyBox, fara a executa o sarcina. Daca daemonul tocmai a
	# consumat si sters inode-ul notificarii, scriem in cel nou.
	for incercare in range(5):
		with open(os.path.join(folder, "cron.update"), "ab", buffering=0) as stream:
			stream.write(b"root\n")
			if os.fstat(stream.fileno()).st_nlink:
				return
	raise OSError("cron.update")


def modifica(actiune, revizie, index=-1, rand="", cale=None):
	cale = cale or TABEL
	with _LOCK:
		try:
			stare = citeste(cale)
			if not stare["result"]:
				return stare
			if stare["revizie"] != revizie:
				return dict(stare, result=False, message=_("Sarcinile s-au schimbat între timp. Lista a fost recitită."))
			rows = list(stare["randuri"])
			index = int(index)
			if actiune not in ("adauga", "schimba", "sterge") or (actiune != "adauga" and not 0 <= index < len(rows)):
				raise ValueError("rand")
			if actiune != "sterge" and (not isinstance(rand, str) or not rand.strip() or any(c in rand for c in "\r\n\0")):
				raise ValueError("rand")
			if actiune == "adauga":
				rows.append(rand)
			elif actiune == "schimba":
				rows[index] = rand
			else:
				del rows[index]
			folder = os.path.dirname(cale)
			os.makedirs(folder, exist_ok=True)
			fd, temporary = tempfile.mkstemp(prefix=".hds-cron-", dir=folder)
			try:
				with os.fdopen(fd, "wb") as stream:
					stream.write(("\n".join(rows) + ("\n" if rows else "")).encode("utf-8", "surrogateescape"))
					stream.flush()
					os.fsync(stream.fileno())
				os.replace(temporary, cale)
			finally:
				if os.path.exists(temporary):
					os.unlink(temporary)
			try:
				_notifica(folder)
			except OSError:
				return dict(citeste(cale), result=False, message=_("Tabelul a fost salvat, dar Cron nu a primit notificarea. Redeschide lista și salvează din nou."))
			return dict(citeste(cale), message=_("Sarcinile periodice au fost salvate."))
		except (OSError, ValueError, TypeError):
			return {"result": False, "message": _("Sarcina nu a putut fi salvată. Scrie un singur rând cron și încearcă din nou.")}
