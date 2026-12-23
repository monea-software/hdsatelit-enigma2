# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# acces_extern.py: stream addresses for external players on the home network (VLC, Kodi with PVR IPTV Simple, later
# Emby), used by M3U playlists downloaded from the web interface (tv_web.py: POST /api/tv-m3u, stream GET
# /tv-external/<key>/<channel>.ts).
#
# WHY A KEY IN THE ADDRESS: an external player does not send the browser cookie or the CSRF header, and the general
# API token (which opens the entire API) is not allowed to reach a file. Each playlist therefore receives its own
# key, which opens ONLY the stream of channels in that playlist, nothing else (no command, no setting).
#
# SECURITATEA:
# - who: only from the local network (same gate as the whole server), and only those who have the playlist file;
# - what: stream of channels in the playlist; nothing else. Same limits as transmission to browser (how many sessions
#   at once, driver memory guard, TV and recordings have priority), and with "Allow transmission" off it does not work;
# - how long: channel playlist DURATA_CANAL_S (7 days), exported playlist DURATA_LISTA_S (30 days); "on-device"
#   keys (for a server like Emby, which needs addresses that do not expire) have duration 0 = until revocation;
# - on disk only key fingerprint (sha256), not the key: copied settings file does not give working addresses;
# - any key is revoked from the TV page in the browser; at most MAX_CHEI keys (the oldest one exits); a wrong key does not
#   say if it exists or not.
#
# DEVICE KEYS (aparate_web.py): a device in the house that keeps a long-term channel
# list (a player with an IPTV list, a media server, a TV with an IPTV app) receives a "device" key, with a human-given name.
# The key does not expire; its addresses are /tv-external/<key>/channels.m3u, /tv-external/<key>/ghid.xml,
# /tv-external/<key>/logo/<name>.png and the stream of any TV channel (None channels). `sursa` says where the list
# comes from (all TV channels, a bouquet, a satellite or the filter from /channels) and is read again at every request. At
# most MAX_APARATE devices (the MAX_APARATE+1-th is refused with the reason); when MAX_CHEI is full, the oldest key that
# is NOT a device key exits (a device never disappears silently). The last use of a device is written to disk at most
# once every FOLOSIT_SALVARE_S (the device list shows it even after restart, without writes at every request). The secret
# of a device key is not kept either: addresses are shown only once, upon addition.
#
# THREAD: everything on the enigma2 thread, short calls; file writing only at creation and revocation. The file imports
# nothing from enigma2.

import binascii
import hashlib
import hmac
import io
import json
import os
import re
import time

FISIER = "/etc/enigma2/hds-acces-flux.json"
DURATA_CANAL_S = 7 * 86400
DURATA_LISTA_S = 30 * 86400
MAX_CHEI = 64
MAX_CANALE = 50000
MAX_REFERINTE_CHEI = 100000  # all playlists together; maximum two complete exports of 50.000
MAX_APARATE = 16
MAX_NUME_APARAT = 40
FOLOSIT_SALVARE_S = 3600
FELURI = ("canal", "lista", "aparat")
_RE_CHEIE = re.compile(r"^([0-9a-f]{8})([A-Za-z0-9_-]{24,64})$")
_RE_NUME_FISIER = re.compile(r"[^A-Za-z0-9._-]+")


def _t(text):
	"""Translation enigma2 (builtins._) at use, as in tv_web.py; on PC, without it, text as is."""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _amprenta(secret):
	return hashlib.sha256(secret.encode("ascii")).hexdigest()


class Cheie(object):
	__slots__ = ("id", "amprenta", "fel", "canale", "nume", "proprietar", "proprietar_nume", "creat", "expira", "folosit",
		"sursa", "folosit_salvat")

	def __init__(self, id_, amprenta, fel, canale, nume, proprietar, proprietar_nume, creat, expira, sursa=None,
			folosit=0):
		self.id = id_
		self.amprenta = amprenta
		self.fel = fel
		self.canale = canale            # reference list, or None = any channel (device key)
		self.nume = nume
		self.proprietar = proprietar    # key of the browser that created it ("b:<id>" or "l:<address>")
		self.proprietar_nume = proprietar_nume
		self.creat = creat
		self.expira = expira            # 0 = until revocation
		self.sursa = sursa              # only for devices: where its list comes from (aparate_web.py), with "label"
		self.folosit = folosit          # last use (for devices and on disk, at most once every FOLOSIT_SALVARE_S)
		self.folosit_salvat = folosit   # what is on disk

	def dict(self):
		d = {"id": self.id, "amprenta": self.amprenta, "fel": self.fel, "canale": self.canale, "nume": self.nume,
			"proprietar": self.proprietar, "proprietar_nume": self.proprietar_nume, "creat": int(self.creat),
			"expira": int(self.expira)}
		if self.fel == "aparat":
			d["sursa"] = self.sursa
			d["folosit"] = int(self.folosit)
		return d

	def descriere(self):
		"""For page: without fingerprint and without full channel list."""
		d = {"id": self.id, "fel": self.fel, "nume": self.nume, "canale": len(self.canale) if self.canale is not None else None,
			"browser": self.proprietar_nume, "creat": int(self.creat), "expira": int(self.expira), "folosit": int(self.folosit)}
		if self.fel == "aparat":
			d["sursa"] = (self.sursa or {}).get("eticheta") or ""
		return d


class Magazin(object):
	def __init__(self, cale=FISIER, ceas=time.time, aleator=os.urandom):
		self._cale = cale
		self._ceas = ceas
		self._aleator = aleator
		self._chei = None
		self._coada_salvari = None
		self._generatie_salvare = 0
		self._salvat = 0
		self._esuat = 0
		self._confirmat = 0
		self._ultima_salvare = None

	# ------------------------------------------------------------ disk
	def _incarca(self):
		if self._chei is not None:
			return
		self._chei = {}
		try:
			with io.open(self._cale, encoding="utf-8") as f:
				date = json.load(f)
		except (IOError, OSError, ValueError):
			return
		for d in (date.get("chei") or [])[:MAX_CHEI] if isinstance(date, dict) else []:
			try:
				sursa = d.get("sursa")
				c = Cheie(str(d["id"]), str(d["amprenta"]), str(d["fel"]), d.get("canale"), str(d.get("nume") or ""),
					str(d.get("proprietar") or ""), str(d.get("proprietar_nume") or ""), float(d.get("creat") or 0),
					float(d.get("expira") or 0), sursa if isinstance(sursa, dict) else None, float(d.get("folosit") or 0))
			except (KeyError, TypeError, ValueError):
				continue
			if c.fel in FELURI and re.match(r"^[0-9a-f]{8}$", c.id) and (c.canale is None or isinstance(c.canale, list)):
				self._chei[c.id] = c

	def _salveaza(self):
		self._confirma_salvari()
		date = {"versiune": 1, "chei": [c.dict() for c in self._chei.values()]}
		self._generatie_salvare += 1
		generatie = self._generatie_salvare
		# From the large list, ALL saves for this store pass through the same thread. The queue holds at most
		# the last photo; the current write finishes before it. There is no concurrent synchronous writer.
		if self._coada_salvari is not None or any(len(c.canale or ()) > 2000 for c in self._chei.values()):
			import queue
			if self._coada_salvari is None:
				import threading
				self._coada_salvari = queue.Queue(maxsize=1)
				fir = threading.Thread(target=self._scrie_coada, name="HdsWebPlaylisturi", daemon=True)
				try:
					fir.start()
				except Exception:
					self._coada_salvari = None
					self._esuat = generatie
					return False
			try:
				self._coada_salvari.put_nowait((generatie, date))
			except queue.Full:
				try:
					self._coada_salvari.get_nowait()
					self._coada_salvari.task_done()
				except queue.Empty:
					pass
				self._coada_salvari.put_nowait((generatie, date))
			return True
		ok = self._scrie_date(date)
		if ok:
			self._salvat = generatie
			self._ultima_salvare = (generatie, date)
			self._confirma_salvari()
		else:
			self._esuat = generatie
		return ok

	def _scrie_date(self, date):
		import tempfile
		nou = None
		try:
			fd, nou = tempfile.mkstemp(prefix=".hds-flux-", dir=os.path.dirname(self._cale) or ".")
			with io.open(fd, "w", encoding="utf-8") as f:
				json.dump(date, f, ensure_ascii=False)
			os.chmod(nou, 0o600)
			os.replace(nou, self._cale)
			return True
		except (IOError, OSError) as e:
			print("[HdsWebControl] acces_extern: nu pot scrie %s: %s" % (self._cale, e))
			return False
		finally:
			if nou and os.path.exists(nou):
				try:
					os.remove(nou)
				except OSError:
					pass

	def _scrie_coada(self):
		while True:
			generatie, date = self._coada_salvari.get()
			try:
				if self._scrie_date(date):
					self._ultima_salvare = (generatie, date)
					self._salvat = generatie
				else:
					self._esuat = generatie
			except Exception:
				self._esuat = generatie
				print("[HdsWebControl] acces_extern: salvarea playlisturilor nu a reusit")
			finally:
				self._coada_salvari.task_done()

	def _confirma_salvari(self):
		x = self._ultima_salvare
		if x is None or x[0] <= self._confirmat:
			return
		self._confirmat = x[0]
		for d in x[1]["chei"]:
			c = (self._chei or {}).get(d["id"])
			if c is not None:
				c.folosit_salvat = max(c.folosit_salvat, d.get("folosit", 0))

	def stare_salvare(self, generatie):
		"""True after writing the requested photo (or a newer one), False on error, None while working."""
		self._confirma_salvari()
		if self._salvat >= generatie:
			return True
		return False if self._esuat >= generatie else None

	# ------------------------------------------------------------ keys
	def curata(self):
		self._incarca()
		acum = self._ceas()
		vechi = [i for i, c in self._chei.items() if c.expira and c.expira <= acum]
		for i in vechi:
			del self._chei[i]
		return bool(vechi)

	def creeaza(self, fel, canale, proprietar, proprietar_nume, nume, durata_s=None, sursa=None):
		"""-> (key text for address, Key). `canale` = list of references (cleaned by caller) or None only for
		type "device" (`sursa` = where its list comes from; creeazaAparat verifies name and limit)."""
		if fel not in FELURI:
			raise ValueError("fel necunoscut")
		if fel != "aparat" and not canale:
			raise ValueError("fara canale")
		self._incarca()
		self.curata()
		while len(self._chei) >= MAX_CHEI:
			# oldest key that is not a device key (devices have their limit, MAX_APARATE < MAX_CHEI)
			altele = [c for c in self._chei.values() if c.fel != "aparat"] or list(self._chei.values())
			cea_veche = min(altele, key=lambda c: c.creat)
			del self._chei[cea_veche.id]
		id_ = binascii.hexlify(self._aleator(4)).decode("ascii")
		while id_ in self._chei:
			id_ = binascii.hexlify(self._aleator(4)).decode("ascii")
		secret = binascii.b2a_base64(self._aleator(18)).decode("ascii").strip().replace("+", "-").replace("/", "_")
		if durata_s is None:
			durata_s = DURATA_CANAL_S if fel == "canal" else (DURATA_LISTA_S if fel == "lista" else 0)
		acum = self._ceas()
		c = Cheie(id_, _amprenta(secret), fel, list(canale)[:MAX_CANALE] if canale is not None else None,
			(nume or "")[:80], proprietar or "", (proprietar_nume or "")[:60], acum, acum + durata_s if durata_s else 0,
			dict(sursa) if (fel == "aparat" and isinstance(sursa, dict)) else None)
		self._chei[id_] = c
		while sum(len(x.canale or ()) for x in self._chei.values()) > MAX_REFERINTE_CHEI:
			altele = [x for x in self._chei.values() if x.id != id_ and x.fel != "aparat"]
			if not altele:
				break
			del self._chei[min(altele, key=lambda x: x.creat).id]
		self._salveaza()
		return id_ + secret, c

	def verifica(self, text, ref, noteaza=True):
		"""-> (Key, None) if `text` is a valid key that opens the `ref` channel (cleaned reference), otherwise
		(None, reason). The reason does not disclose if the key exists. note=False (HEAD request from a player): no usage
		time, as it starts nothing."""
		m = _RE_CHEIE.match(text or "")
		if not m:
			return None, _t("Adresa nu e bună.")
		self._incarca()
		c = self._chei.get(m.group(1))
		if c is None or not hmac.compare_digest(c.amprenta, _amprenta(m.group(2))):
			return None, _t("Adresa nu e bună sau a fost revocată.")
		if c.expira and c.expira <= self._ceas():
			return None, _t("Adresa a expirat. Descarcă din nou playlistul din interfața web a receptorului.")
		if c.canale is not None and ref not in c.canale:
			return None, _t("Canalul nu e în acest playlist.")
		if noteaza:
			self._noteaza(c)
		return c, None

	def _noteaza(self, c):
		"""Last use: in memory always; on disk only for devices, at most once every FOLOSIT_SALVARE_S."""
		self._confirma_salvari()
		c.folosit = self._ceas()
		if c.fel == "aparat" and c.folosit - c.folosit_salvat >= FOLOSIT_SALVARE_S:
			self._salveaza()

	# ------------------------------------------------------------ devices
	def aparat(self, id_):
		self._incarca()
		c = self._chei.get(str(id_ or ""))
		return c if (c is not None and c.fel == "aparat") else None

	def _numeOcupat(self, nume, afara_de=None):
		cheie = nume.casefold()
		return any(c.fel == "aparat" and c.id != afara_de and c.nume.casefold() == cheie for c in self._chei.values())

	def creeazaAparat(self, nume, sursa, proprietar, proprietar_nume):
		"""Key of a device in the house. -> (key text, Key, None) or (None, None, reason for the user)."""
		nume = curataNume(nume)
		if not nume:
			return None, None, _t("Scrie un nume pentru aparat.")
		if not isinstance(sursa, dict) or not sursa.get("fel"):
			return None, None, _t("Alege canalele aparatului.")
		self._incarca()
		if sum(1 for c in self._chei.values() if c.fel == "aparat") >= MAX_APARATE:
			return None, None, _t("Sunt deja %d aparate. Revocă unul pe care nu-l mai folosești.") % MAX_APARATE
		if self._numeOcupat(nume):
			return None, None, _t("Un aparat cu acest nume există deja. Alege alt nume.")
		text, c = self.creeaza("aparat", None, proprietar, proprietar_nume, nume, durata_s=0, sursa=sursa)
		return text, c, None

	def redenumeste(self, id_, nume):
		"""Devices only. -> (True, None) or (False, reason)."""
		c = self.aparat(id_)
		if c is None:
			return False, _t("Aparatul nu mai există.")
		nume = curataNume(nume)
		if not nume:
			return False, _t("Scrie un nume pentru aparat.")
		if self._numeOcupat(nume, afara_de=c.id):
			return False, _t("Un aparat cu acest nume există deja. Alege alt nume.")
		c.nume = nume
		self._salveaza()
		return True, None

	def verificaAparat(self, text, noteaza=True):
		"""-> (Key, None) if `text` is a device key, otherwise (None, reason); a channel or list key receives the same
		reason as an incorrect one (to avoid revealing which keys exist). note=False (HEAD): no usage time."""
		m = _RE_CHEIE.match(text or "")
		if not m:
			return None, _t("Adresa nu e bună.")
		self._incarca()
		c = self._chei.get(m.group(1))
		if c is None or c.fel != "aparat" or not hmac.compare_digest(c.amprenta, _amprenta(m.group(2))):
			return None, _t("Adresa nu e bună sau a fost revocată.")
		if noteaza:
			self._noteaza(c)
		return c, None

	def aparate(self):
		self._incarca()
		return [c.descriere() for c in sorted((c for c in self._chei.values() if c.fel == "aparat"),
			key=lambda c: (c.nume.casefold(), c.creat))]

	def revoca(self, id_):
		self._incarca()
		if self._chei.pop(str(id_ or ""), None) is None:
			return False
		self._salveaza()
		return True

	def revocaAleProprietarului(self, proprietar):
		self._incarca()
		ale = [i for i, c in self._chei.items() if c.proprietar == proprietar]
		for i in ale:
			del self._chei[i]
		if ale:
			self._salveaza()
		return len(ale)

	def lista(self, cu_aparate=True):
		self._incarca()
		self.curata()
		return [c.descriere() for c in sorted(self._chei.values(), key=lambda c: -c.creat)
			if cu_aparate or c.fel != "aparat"]


def curataNume(text, maxim=MAX_NUME_APARAT):
	"""A device name given by the user: no control characters, spaces trimmed, at most `maximum` characters."""
	text = "".join(ch for ch in str(text or "") if ch >= " " and not ("\x7f" <= ch <= "\x9f"))
	return " ".join(text.split())[:maxim].strip()


# ---------------------------------------------------------------- addresses and M3U file

def codCanal(ref):
	"""Reference in address: ':' -> '_' (letters, digits and '_'). Reverse: refDinCod."""
	return ref.replace(":", "_")


def refDinCod(cod):
	if not cod or not re.match(r"^[0-9A-Fa-f_]{10,96}$", cod):
		return None
	return cod.replace("_", ":")


_RE_GAZDA = re.compile(r"^(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]{1,253})(:[0-9]{1,5})?$")


def gazdaBuna(gazda):
	return bool(gazda) and bool(_RE_GAZDA.match(gazda))


def adresaFlux(gazda, cheie_text, ref):
	return "http://%s/tv-external/%s/%s.ts" % (gazda, cheie_text, codCanal(ref))


_RE_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _curataText(text, maxim=120):
	"""Names and groups for M3U: no control characters, no commas (players truncate the line at the last one), and no quotes."""
	text = _RE_CONTROL.sub("", text or "")
	return text.replace(",", " ").replace('"', "'").strip()[:maxim]


def textM3u(gazda, cheie_text, canale, grup=""):
	"""`canale` = [(ref, name)]. #EXTM3U, then for each channel #EXTINF with name and group, and address."""
	grup = _curataText(grup, 80)
	randuri = ["#EXTM3U"]
	for ref, nume in canale:
		nume = _curataText(nume) or ref
		extra = (' group-title="%s"' % grup) if grup else ""
		randuri.append('#EXTINF:-1 tvg-id="%s" tvg-name="%s"%s,%s' % (codCanal(ref), nume, extra, nume))
		randuri.append(adresaFlux(gazda, cheie_text, ref))
	return "\n".join(randuri) + "\n"


_DIACRITICE = {"ă": "a", "â": "a", "î": "i", "ș": "s", "ş": "s", "ț": "t", "ţ": "t", "Ă": "A", "Â": "A", "Î": "I",
	"Ș": "S", "Ş": "S", "Ț": "T", "Ţ": "T", "ä": "a", "ö": "o", "ü": "u", "Ä": "A", "Ö": "O", "Ü": "U", "ß": "ss",
	"°": ""}


def numeFisier(parti, implicit="hdsatelit"):
	"""Filename from parts (channel, satellite, filters): ASCII letters, digits, '.', '-', '_', with .m3u."""
	bucati = []
	for p in parti:
		text = "".join(_DIACRITICE.get(ch, ch) for ch in (p or ""))
		text = _RE_NUME_FISIER.sub("-", text).strip("-._")
		if text:
			bucati.append(text)
	nume = "-".join(bucati)[:100].strip("-._") or implicit
	return nume + ".m3u"


_MAGAZIN = []


def magazin():
	if not _MAGAZIN:
		_MAGAZIN.append(Magazin())
	return _MAGAZIN[0]
