# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Image bouquet protection and index recovery tools.

At boot and when opening the list, HdsReparaBuchete searches for and recovers
user bouquets on a thread, with a copy before writing. Does not request
re-import. Editor tools and copy reading maintain the same contracts here.
Image-generated bouquets remain under the care of the modules that manage them.
"""

import builtins
import hashlib
import json
import os
import re
import sys
import tarfile
import time

DIRECTOR = "/etc/enigma2"
FISIER_STARE = "hds_buchete_orfane.json"
DOSAR_COPII = "hds-copii-canale"
DOSAR_LOCURI = "hds_locuri"
COPII_RADACINA = ("bouquets.tv.bak", "bouquets.radio.bak", "bouquets.tv.orig", "bouquets.radio.orig",
	"bouquets.tv~", "bouquets.radio~")
ID_NOTITA = "hds_buchete_orfane"
ID_CLIENT = "hds-orfane"
MAX_COPII_CITITE = 10

# bouquets created and linked by the image (each module links them itself when started; those left out are not lost)
PROPRII = frozenset(("userbouquet.favourites.tv", "userbouquet.favourites.radio",
	"userbouquet.LastScanned.tv", "userbouquet.LastScanned.radio"))
PREFIX_PROPRII = "userbouquet.hds"           # hdsdvbi, hds_dvbi, hds_dab, hds_abertis, hds_t2, hdsiptv

_FROM = re.compile(r'FROM BOUQUET "([^"/]{1,250})"')
# image bouquets (tracked, protection below): ASCII name. What is proposed to the user (search, ale_omului) is judged
# from 0.7.7 (UTF) with the import and editor rule (_nume_sigur, below): including names with diacritics, spaces, or
# &, which the editor now reads.
_NUME = re.compile(r"^userbouquet\.[A-Za-z0-9_.\-]{1,108}\.(tv|radio)\Z")


def _(text):
	"""enigma2 translation (gettext put in builtins at boot); on PC, in tests, the Romanian text."""
	tradu = getattr(builtins, "_", None)
	return tradu(text) if callable(tradu) else text


class _FormaSimpla(str):
	"""Plural without Components/HdsPlural (on PC): % puts the number only where the form has it."""

	def __mod__(self, n):
		return self.replace("%d", str(n))


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural, as in HdsEditorCanale); the name is the one known by xgettext."""
	try:
		try:
			from Components import HdsPlural as P
		except ImportError:
			import HdsPlural as P
		return P.ngettext(unu, multe, n)
	except Exception:
		return _FormaSimpla(unu if n == 1 else multe)


def _jurnal(text):
	print("[HdsBucheteOrfane] %s" % text)


def _citeste(cale):
	try:
		with open(cale, "rb") as f:
			return f.read().decode("utf-8", "replace")
	except (IOError, OSError):
		return None


def trimiteri(text):
	"""Bouquet files to which a bouquet points (the #SERVICE lines with FROM BOUQUET), in their order."""
	rez = []
	for rand in (text or "").splitlines():
		if rand.startswith("#SERVICE"):
			m = _FROM.search(rand)
			if m:
				rez.append(m.group(1))
	return rez


def _locuri_extensii(director):
	"""Bouquets and extension location prefixes (Components/HdsLocuriLista: links the extension at boot)."""
	buchete, prefixe = set(), []
	dosar = os.path.join(director, DOSAR_LOCURI)
	try:
		nume = os.listdir(dosar)
	except OSError:
		return buchete, prefixe
	for f in nume:
		if not f.endswith(".json"):
			continue
		try:
			d = json.loads(_citeste(os.path.join(dosar, f)) or "{}")
		except ValueError:
			continue
		if isinstance(d, dict):
			if isinstance(d.get("buchet"), str):
				buchete.add(d["buchet"])
			if isinstance(d.get("prefix"), str) and d["prefix"]:
				prefixe.append(d["prefix"])
	return buchete, prefixe


def e_propriu(fisier, locuri=None):
	"""True for image bouquets and extension location bouquets (not counted, not put back from here)."""
	if fisier in PROPRII or fisier.startswith(PREFIX_PROPRII):
		return True
	if locuri:
		buchete, prefixe = locuri
		if fisier in buchete or any(fisier.startswith(p) for p in prefixe):
			return True
	return False


def cauta(director=DIRECTOR):
	"""What is missing from the list. -> dict: orphans (list of files in order to be placed), empty (roots, tv / radio,
	which have only image bouquets), aproape_gol (at least one is like this), legate_om (how many user bouquets
	are in roots). Each root is judged alone: an installer that deleted only bouquets.tv leaves radio intact, and
	lost TV bouquets must be found anyway. On a healthy receiver it stops after roots and folder names."""
	locuri = _locuri_extensii(director)
	radacini = {}
	for mod in ("tv", "radio"):
		radacini[mod] = trimiteri(_citeste(os.path.join(director, "bouquets." + mod)))
	legate = set(radacini["tv"]) | set(radacini["radio"])

	def ale_omului(refs):
		return [f for f in refs if f.startswith("userbouquet.") and not e_propriu(f, locuri)]

	goale = [mod for mod in ("tv", "radio") if not ale_omului(radacini[mod])]
	rez = {"orfane": [], "goale": goale, "aproape_gol": bool(goale), "legate_om": len(set(ale_omului(legate)))}
	if not goale:
		return rez
	try:
		nume = sorted(os.listdir(director))
	except OSError:
		return rez
	candidati = [f for f in nume if _nume_sigur(f) and f not in legate and not e_propriu(f, locuri)
		and f.rsplit(".", 1)[1] in goale]
	if not candidati:
		return rez
	# a bouquet sent from a linked bouquet (sub-bouquet) is visible; one sent from another candidate comes with it.
	vazute, coada = set(), list(legate)
	while coada:
		f = coada.pop()
		if f in vazute:
			continue
		vazute.add(f)
		coada.extend(trimiteri(_citeste(os.path.join(director, f))))
	ramasi = [f for f in candidati if f not in vazute]
	copii = set()
	for f in ramasi:
		for t in trimiteri(_citeste(os.path.join(director, f))):
			if t != f:
				copii.add(t)
	orfane = [f for f in ramasi if f not in copii]
	rez["orfane"] = ordine(orfane, director)
	return rez


def _copii_radacina(director):
	"""Root texts from copies, from the newest: [(text bouquets.tv, text bouquets.radio)]."""
	surse = []
	for f in COPII_RADACINA:
		cale = os.path.join(director, f)
		try:
			surse.append((os.path.getmtime(cale), "fisier", cale))
		except OSError:
			pass
	dosar = os.path.join(director, DOSAR_COPII)
	try:
		for f in os.listdir(dosar):
			if f.endswith(".tar.gz"):
				cale = os.path.join(dosar, f)
				surse.append((os.path.getmtime(cale), "tar", cale))
	except OSError:
		pass
	surse.sort(key=lambda s: s[0], reverse=True)
	for _cand, fel, cale in surse[:MAX_COPII_CITITE]:
		if fel == "fisier":
			yield _citeste(cale) or ""
			continue
		try:
			with tarfile.open(cale, "r:gz") as t:
				texte = []
				for m in ("bouquets.tv", "bouquets.radio"):
					try:
						fo = t.extractfile(m)
						texte.append(fo.read().decode("utf-8", "replace") if fo else "")
					except KeyError:
						texte.append("")
				yield "\n".join(texte)
		except Exception as e:
			_jurnal("copia %s: %s" % (os.path.basename(cale), e))


def ordine(fisiere, director=DIRECTOR):
	"""Files in the order from the newest list copy in which at least one appears; the rest by name. TV before
	radio does not matter: each enters its own root."""
	fisiere = list(fisiere)
	de_pus = set(fisiere)
	if not de_pus:
		return []
	for text in _copii_radacina(director):
		inainte = [f for f in trimiteri(text) if f in de_pus]
		if inainte:
			vazute = set()
			rez = []
			for f in inainte:
				if f not in vazute:
					vazute.add(f)
					rez.append(f)
			return rez + sorted(f for f in fisiere if f not in vazute)
	return sorted(fisiere)


def ale_omului(nelegate_ids, director=DIRECTOR):
	"""For the "Put back all" button in the editor: from the session's unlinked bouquets, only user bouquets remain
	(without image ones and without sub-bouquets). Cheap (only hds_locuri): good for the number on the button."""
	locuri = _locuri_extensii(director)
	return [f for f in nelegate_ids if _nume_sigur(f) and not e_propriu(f, locuri)]


def din_editor(nelegate_ids, director=DIRECTOR):
	"""ale_omului, in the order from copies (reads copies: only when putting back, not at every draw)."""
	return ordine(ale_omului(nelegate_ids, director), director)


# ---------------------------------------------------------------- remembered

def semnatura(fisiere):
	return hashlib.sha1("\n".join(sorted(fisiere)).encode("utf-8")).hexdigest()


def refuzat(fisiere, director=DIRECTOR):
	"""True if the user has already said No for these exact lists."""
	try:
		d = json.loads(_citeste(os.path.join(director, FISIER_STARE)) or "{}")
	except ValueError:
		return False
	return isinstance(d, dict) and d.get("refuzat") == semnatura(fisiere)


def tine_minte_refuzul(fisiere, director=DIRECTOR):
	cale = os.path.join(director, FISIER_STARE)
	nou = cale + ".nou"
	try:
		with open(nou, "w") as f:
			json.dump({"refuzat": semnatura(fisiere), "cate": len(fisiere)}, f)
		os.replace(nou, cale)
		return True
	except (IOError, OSError) as e:
		_jurnal("nu s-a putut tine minte: %s" % e)
		return False


def de_propus(director=DIRECTOR):
	"""List to be put back, if the user must be asked now; otherwise []."""
	rez = cauta(director)
	orfane = rez["orfane"]
	if not orfane or not rez["aproape_gol"] or refuzat(orfane, director):
		return []
	return orfane


# ---------------------------------------------------------------- putting back (via channel editor)

def pune_inapoi(fisiere, la_gata=None, la_eroare=None, director=DIRECTOR, sateliti=None):
	"""Opens the editor session on a thread, links bouquets in a single step, saves (copy, write, reload).
	la_gata(n) / la_eroare(text) on the enigma2 thread. False if the editor is busy (nothing changed)."""
	try:
		from Components import HdsEditorCanale as E
	except ImportError:
		import HdsEditorCanale as E

	def eroare(e):
		_jurnal("punerea inapoi: %r" % (e,))
		if la_eroare is not None:
			la_eroare(str(e))

	def deschis(s):
		try:
			nelegate = set(b.id for b in s.nelegate())
			ids = [f for f in fisiere if f in nelegate]
			n = s.leaga_toate(ids)
			if not n:
				s.inchide()
				if la_gata is not None:
					la_gata(0)
				return

			def salvat(copie):
				try:
					s.inchide()
				except Exception as e:
					_jurnal("inchiderea sesiunii: %r" % (e,))
				_jurnal("puse inapoi: %d" % n)
				if la_gata is not None:
					la_gata(n)

			def nesalvat(e):
				try:
					s.inchide()
				except Exception:
					pass
				eroare(e)

			s.salveaza_fundal(salvat, nesalvat, _("înainte de punerea înapoi a listelor"))
		except Exception as e:
			try:
				s.inchide()
			except Exception:
				pass
			eroare(e)

	try:
		# Own id_client: with the same who and id_client, deschide_fundal would silently close the editor opened on the TV
		E.deschide_fundal(E.TV, _("Liste regăsite"), deschis, eroare, id_client=ID_CLIENT, director=director,
			sateliti=sateliti)
	except E.Ocupat as e:
		_jurnal("editorul e ocupat: %s" % e)
		return False
	return True


# ---------------------------------------------------------------- boot window

def texte(n):
	"""(title, question) in the interface language."""
	return (_("Liste de canale care nu se văd"),
		ngettext("Am găsit %d listă de canale care nu se vede. O pun înapoi?",
			"Am găsit %d liste de canale care nu se văd. Le pun înapoi?", n) % n)


def _nepotrivit(session):
	"""True if now is not the time: standby or a film underneath (as in Components/HdsCautaSetariAnunt)."""
	try:
		from Screens import Standby
		if Standby.inStandby:
			return True
	except Exception:
		pass
	try:
		stiva = getattr(session, "dialog_stack", None) or []
		dedesubt = stiva[-1][0] if stiva else None
		if dedesubt is not None and any(c.__name__ == "MoviePlayer" for c in type(dedesubt).__mro__):
			return True
	except Exception:
		pass
	return False


def _trezitDeCeas():
	try:
		from Tools.StbHardware import getFPWasTimerWakeup
		return bool(getFPWasTimerWakeup())
	except Exception:
		return False


AMANAT = "amanat"


def _ecran(fisiere):
	from Screens.MessageBox import MessageBox
	from enigma import eTimer

	class HdsBucheteOrfane(MessageBox):
		def __init__(self, session):
			titlu, text = texte(len(fisiere))
			MessageBox.__init__(self, session, text, type=MessageBox.TYPE_YESNO, titlu=titlu)
			self._amana = _nepotrivit(session)
			self._ceas = eTimer()
			self._ceas.callback.append(self._inchideAmanat)
			self.onShown.append(self._verifica)

		def _verifica(self):
			if self._amana:
				self._ceas.start(0, True)

		def _inchideAmanat(self):
			self.close(AMANAT)

	return HdsBucheteOrfane


def _rezultat(fisiere, raspuns, director=DIRECTOR):
	"""Closing the window: Yes = put back; No / EXIT = remembered; postponed = asked at next boot."""
	if raspuns == AMANAT:
		_jurnal("amanat pana la pornirea urmatoare (standby sau film)")
		return
	if not raspuns:
		tine_minte_refuzul(fisiere, director)
		return

	def gata(n):
		try:
			from Tools.Notifications import AddNotification
			from Screens.MessageBox import MessageBox
			AddNotification(MessageBox, ngettext("Am pus înapoi %d listă de canale.",
				"Am pus înapoi %d liste de canale.", n) % n, type=MessageBox.TYPE_INFO, timeout=6)
		except Exception as e:
			_jurnal("mesajul de gata: %s" % e)

	def eroare(text):
		try:
			from Tools.Notifications import AddNotification
			from Screens.MessageBox import MessageBox
			AddNotification(MessageBox, _("Listele nu s-au putut pune înapoi: %s") % text, type=MessageBox.TYPE_ERROR)
		except Exception as e:
			_jurnal("mesajul de eroare: %s" % e)

	if not pune_inapoi(fisiere, gata, eroare, director):
		_jurnal("editorul de canale e deschis: intrebarea ramane pentru pornirea urmatoare")


PAS_RELUARE_MS = 10000
RELUARI_MAX = 12
# [retries, clock]: at module level, so the retry eTimer is not collected by the garbage collector (otherwise it is held only by the clock
# -> recover -> clock circle, after the gate queue has left the function).
_RELUARI = [0, None]


def porneste(session, director=DIRECTOR):
	"""Starts automatic recovery and protection, without reading bouquets in the interface."""
	pornestePaza(director)

	def recupereaza():
		try:
			try:
				from Components import HdsReparaBuchete
			except ImportError:
				import HdsReparaBuchete
			try:
				pornita = HdsReparaBuchete.cerere(director)
			except ImportError:
				# Without Enigma2 (PC tools), the same synchronous engine.
				HdsReparaBuchete.repara(director)
				return
			if pornita is False:
				# list reservation is taken (bouquet protection, channel editor, an import): one more time after
				# PAS_RELUARE_MS, at most RELUARI_MAX times; before, the request came at boot, when no one held it.
				_RELUARI[0] += 1
				if _RELUARI[0] <= RELUARI_MAX:
					_jurnal("recuperarea buchetelor: lista e ocupata, reiau peste %d s" % (PAS_RELUARE_MS // 1000))
					from enigma import eTimer
					if _RELUARI[1] is None:
						_RELUARI[1] = eTimer()
						_RELUARI[1].callback.append(recupereaza)
					_RELUARI[1].start(PAS_RELUARE_MS, True)
				else:
					_jurnal("recuperarea buchetelor: lista a ramas ocupata, ramane pentru pornirea urmatoare")
		except Exception as e:
			_jurnal("recuperarea buchetelor: %s" % type(e).__name__)
	# PRF0312A (03.12.2026): on .129 (821 files in /etc/enigma2) the recovery thread went through all names and
	# bouquets even while the first screen was being made (2428 name checks, Python lock held the whole time). Now it starts
	# after the boot gate (Components/HdsDateFundal.py); its question comes anyway after the other boot messages.
	try:
		from Components import HdsDateFundal
		def pregateste():
			# Only definitions at import. Reservation and request remain on GUI.
			from Components import HdsReparaBuchete, HdsImportSurse
		callback = recupereaza
		if hasattr(HdsDateFundal, "PornirePregatita"):
			callback = HdsDateFundal.PornirePregatita(pregateste, lambda _rezultat: recupereaza())
		HdsDateFundal.dupaPornire(callback, "HdsReparaBuchete")
	except ImportError:
		recupereaza()
	return False


# ---------------------------------------------------------------- protecting image bouquets after a foreign list
# 0.7.7 (AST2): a channel list put by another program deletes /etc/enigma2/*.tv and *.radio and keeps at most the
# bouquets with 'http'. IPTV puts itself back (Components/HdsIptvLucru.pazaListei), DVB-I TV and Online Radio at interface
# boot (HdsDvbI, HdsLocuriLista); DVB-T2 and DAB+ from satellite, Abertis 30W and DVB-I radio do not, and their rule
# remains: a bouquet removed by the user does not return. Sign of a foreign list: suddenly none of the tracked
# bouquets are linked AND the rest of the list has changed (a bouquet that puts itself back is missing, or the other rows are
# no longer those from the last view); then all are linked back, at the end of their root (and DVB-I TV, Online Radio,
# if missing), with the missing files put back from the copy kept here. The user who removes image bouquets (any, any
# number, from any menu) does not touch the rest of the list: it remains as they chose. Channel editor or import
# seen working between two views: still the user's choice.
DOSAR_PAZA = "hds_buchete_imagine"   # next to lists; it is not *.tv / *.radio, so a foreign list does not delete it.
FISIER_PAZA = "stare.json"
INDEXURI = ("bouquets.tv", "bouquets.radio")
SINGURE = frozenset(("userbouquet.hdsiptv.tv", "userbouquet.hdsdvbi.tv"))   # link themselves back (see above).
FARA_COPIE = frozenset(("userbouquet.hdsiptv.tv",))   # IPTV is rebuilt from its channels, not from a copy.
LINISTE_S = 30           # roots unchanged by that much: foreign list finished writing.
PAS_PAZA_S = 60
MAX_COPIE = 4 * 1024 * 1024
MAX_LA_RAND = 3          # Consecutive link errors or loops: a program constantly rewrites the list, memory
                         # full; clock stops until reboot.
_PAZA = {"ceas": None, "director": DIRECTOR, "ultima": None, "omul": False, "la_rand": 0, "erori": 0}


def urmarit(fisier):
	"""Image bouquets that do not restore themselves: foreign list marker and what links back."""
	return fisier.startswith(PREFIX_PROPRII) and fisier not in SINGURE and bool(_NUME.match(fisier))


def randuri_legate(director=DIRECTOR):
	"""{(root, file): #SERVICE line} for all references in bouquets.tv and bouquets.radio."""
	rez = {}
	for index in INDEXURI:
		for rand in (_citeste(os.path.join(director, index)) or "").splitlines():
			if rand.startswith("#SERVICE"):
				m = _FROM.search(rand)
				if m:
					rez.setdefault((index, m.group(1)), rand.rstrip("\r\n"))
	return rez


def citeste_paza(director=DIRECTOR):
	try:
		d = json.loads(_citeste(os.path.join(director, DOSAR_PAZA, FISIER_PAZA)) or "")
	except ValueError:
		return {}
	return d if isinstance(d, dict) else {}


def _scrie_atomic(cale, octeti):
	nou = cale + ".nou"
	with open(nou, "wb") as f:
		f.write(octeti)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _semn(cale):
	try:
		st = os.stat(cale)
	except OSError:
		return None
	return [st.st_size, st.st_mtime_ns]


def _tine_minte(director, legate, vechi, acum):
	"""Current state: lines of tracked and self-restoring bouquets, and a copy of each file (written
	only when the file has changed). On disk only when something changed. -> True if written."""
	locuri = _locuri_extensii(director)[0]
	urm, sing, altele = [], [], []
	for (index, f), rand in legate.items():          # In root order: this is how they link back.
		if urmarit(f) or f in SINGURE or f in locuri:
			if not os.path.isfile(os.path.join(director, f)):
				continue
			(urm if urmarit(f) else sing).append([index, f, rand])
		else:
			altele.append([index, f])
	altele.sort()
	dosar = os.path.join(director, DOSAR_PAZA)
	semne_vechi = vechi.get("semne") or {}
	semne = {}
	scris = False
	for _index, f, _rand in urm + sing:
		if f in FARA_COPIE or f in semne:
			continue
		cale = os.path.join(director, f)
		semn = _semn(cale)
		if semn is None or semn[0] > MAX_COPIE:
			continue
		semne[f] = semn
		copie = os.path.join(dosar, f)
		if semne_vechi.get(f) != semn or not os.path.isfile(copie):
			with open(cale, "rb") as g:
				date = g.read()
			os.makedirs(dosar, exist_ok=True)
			_scrie_atomic(copie, date)
			scris = True
	for f in semne_vechi:
		if f not in semne:
			try:
				os.remove(os.path.join(dosar, f))
				scris = True
			except OSError:
				pass
	nou = {"urmarite": urm, "singure": sing, "altele": altele, "semne": semne}
	if not scris and all(vechi.get(k) == v for k, v in nou.items()):
		return False
	nou["cand"] = acum
	os.makedirs(dosar, exist_ok=True)
	_scrie_atomic(os.path.join(dosar, FISIER_PAZA), json.dumps(nou, ensure_ascii=False, sort_keys=True).encode("utf-8"))
	return True


def _leaga_la_loc(director, randuri):
	"""lines: [[root, file, line]]. Missing file comes from copy; missing line is added to its root queue,
	with its line ending. -> files linked now."""
	dosar = os.path.join(director, DOSAR_PAZA)
	de_adaugat = {}
	for index, f, rand in randuri:
		cale = os.path.join(director, f)
		if not os.path.isfile(cale):
			try:
				with open(os.path.join(dosar, f), "rb") as g:
					_scrie_atomic(cale, g.read())
			except (IOError, OSError):
				_jurnal("%s lipseste si nu are copie: nu se leaga" % f)
				continue
		de_adaugat.setdefault(index, []).append((f, rand))
	puse = []
	for index in INDEXURI:
		lista = de_adaugat.get(index)
		if not lista:
			continue
		cale = os.path.join(director, index)
		text = _citeste(cale)
		if text is None:
			text = "#NAME %s\n" % ("Bouquets (Radio)" if index.endswith(".radio") else "Bouquets (TV)")
		are = set(trimiteri(text))
		lipsa = [(f, rand) for f, rand in lista if f not in are]
		if not lipsa:
			continue
		capat = "\r\n" if "\r\n" in text else "\n"
		if text and not text.endswith("\n"):
			text += capat
		text += "".join(rand + capat for _f, rand in lipsa)
		_scrie_atomic(cale, text.encode("utf-8"))
		puse.extend(f for f, _rand in lipsa)
	return puse


def editorul_a_salvat_dupa(cand, director=DIRECTOR):
	"""The channel editor makes a copy of the list at every save (Components/HdsEditorCanale.fa_copie): is it newer
	than `cand`?"""
	if cand is None:
		return False
	dosar = os.path.join(director, DOSAR_COPII)
	try:
		nume = os.listdir(dosar)
	except OSError:
		return False
	for n in nume:
		try:
			if os.stat(os.path.join(dosar, n)).st_mtime > cand:
				return True
		except OSError:
			continue
	return False


def _fara_ultima_scanare(randuri):
	# A scan can add or remove both Last Scanned links between two checks.
	# That alone does not mean another program replaced the user's list.
	automate = (["bouquets.tv", "userbouquet.LastScanned.tv"], ["bouquets.radio", "userbouquet.LastScanned.radio"])
	return [r for r in randuri if r not in automate]


def pazeste(director=DIRECTOR, acum=None, omul=False):
	"""A look (on the enigma2 thread, from the one-minute clock). human: editor or import worked since the
	last look. -> (result, linked files): "wait" (list still writing), "placed" (foreign list: linked back),
	"human" or "one" (missing remains, new state remembered), "" (nothing to do)."""
	acum = time.time() if acum is None else acum
	for index in INDEXURI:
		semn = _semn(os.path.join(director, index))
		if semn is not None and acum - semn[1] / 1e9 < LINISTE_S:
			return "asteapta", []
	legate = randuri_legate(director)
	vechi = citeste_paza(director)
	urm = [r for r in (vechi.get("urmarite") or []) if isinstance(r, list) and len(r) == 3]
	rezultat, puse = "", []
	lista_straina = False
	if urm and not any((r[0], r[1]) in legate for r in urm):
		sing_lipsa = [r for r in (vechi.get("singure") or []) if isinstance(r, list) and len(r) == 3
			and (r[0], r[1]) not in legate]
		locuri = _locuri_extensii(director)[0]
		altele = sorted([i, f] for (i, f) in legate if not (urmarit(f) or f in SINGURE or f in locuri))
		restul_schimbat = bool(sing_lipsa) or ("altele" in vechi and
			_fara_ultima_scanare(vechi["altele"] or []) != _fara_ultima_scanare(altele))
		if omul:
			rezultat = "omul"
		elif not restul_schimbat:
			rezultat = "unul"
		else:
			lista_straina = True
			puse = _leaga_la_loc(director, urm + [r for r in sing_lipsa if r[1] not in FARA_COPIE])
			rezultat = "pus" if puse else "unul"
			legate = randuri_legate(director)
	if rezultat != "pus":
		_dvbiScoaseDeOm(director, legate, vechi)
	# BTS1212J: External editor does not call removeBouquet: we keep the same choice for DVB-I
	# before replacing the snapshot, including when only TV is missing. Merging NEU1212A with EDC1312A (_dvbiRemovedByHuman,
	# above): without human, the removed line with the remaining file is not a deletion (different path, EDC1312A C2);
	# with human (editor or import worked), even the self-removed line is the human's choice (BTS1212J).
	stiute = urm + [r for r in (vechi.get("singure") or []) if isinstance(r, list) and len(r) == 3]
	lipsa_dvbi = [r[1] for r in stiute if r[1] in ("userbouquet.hdsdvbi.tv", "userbouquet.hdsdvbi.radio")
		and (r[0], r[1]) not in legate and (omul or not os.path.exists(os.path.join(director, r[1])))]
	if lipsa_dvbi:
		locuri = _locuri_extensii(director)[0]
		altele = sorted([i, f] for (i, f) in legate if not (urmarit(f) or f in SINGURE or f in locuri))
		deliberat = omul or (not lista_straina and vechi.get("altele") == altele and (
			rezultat == "unul" or any((r[0], r[1]) in legate for r in urm)))
		if deliberat:
			from Components import HdsDvbISetari
			cale = os.path.join(director, "hdsdvbi.scoasa")
			for fisier in lipsa_dvbi:
				HdsDvbISetari.scoasaDeOm(fisier, cale=cale)
				if HdsDvbISetari.felBuchet(fisier) not in HdsDvbISetari.listeScoase(cale):
					raise IOError(_("Semnul listei DVB-I scoase nu s-a putut salva"))
	try:
		agatate(director, legate, omul=omul)
	except (IOError, OSError, ValueError) as e:
		_jurnal("canalele fara serviciu din buchetele omului: %s" % e)
	_tine_minte(director, legate, vechi, acum)
	return rezultat, puse


def _dvbiScoaseDeOm(director, legate, vechi):
	"""EDC1312A (13.12.2026, EDT0712A C2): DVB-I TV or Radio deleted from a PC editor (line from bouquets.* and file, as dreamboxEDIT
	and E-Channelizer remove them), without a foreign list being placed over the entire list: it is the human's choice, like deletion
	from the image list. It is remembered in hdsdvbi.removed, otherwise DVB-I reloading (or boot) would put it back. Only when
	the rest of the list (human bouquets, "others") is unchanged from the last look: a list placed over the entire list (different
	program, different image) also changes the rest, and then DVB-I links itself back, as before. -> files."""
	scoase = []
	if "altele" not in vechi:
		return scoase
	locuri = _locuri_extensii(director)[0]
	if vechi.get("altele") != sorted([i, f] for (i, f) in legate if not (urmarit(f) or f in SINGURE or f in locuri)):
		return scoase
	for r in (vechi.get("urmarite") or []) + (vechi.get("singure") or []):
		if not (isinstance(r, list) and len(r) == 3 and str(r[1]).startswith("userbouquet.hdsdvbi.")):
			continue
		if (r[0], r[1]) in legate or os.path.exists(os.path.join(director, r[1])):
			continue
		try:
			from Components import HdsDvbISetari
			if HdsDvbISetari.scoasaDeOm(r[1], os.path.join(director, "hdsdvbi.scoasa")):
				scoase.append(r[1])
		except Exception as e:
			_jurnal("DVB-I scos de om: %s" % e)
	if scoase:
		_jurnal("DVB-I sters din lista pe calculator: nu se mai pune singur la loc: %s" % ", ".join(scoase))
	return scoase


FISIER_AGATATE = "agatate.json"


def servicii_lamedb(director=DIRECTOR):
	"""{(sid, ns, tsid, onid)} from the services section of lamedb (format 4, the one the kernel reads), or None without file."""
	text = _citeste(os.path.join(director, "lamedb"))
	if text is None:
		return None
	rez = set()
	in_servicii = False
	randuri = text.split("\n")
	i = 0
	while i < len(randuri):
		r = randuri[i].strip()
		if r == "services":
			in_servicii = True
		elif r == "end":
			in_servicii = False
		elif in_servicii and r.count(":") >= 3:
			try:
				parti = r.split(":")
				rez.add((int(parti[0], 16), int(parti[1], 16), int(parti[2], 16), int(parti[3], 16)))
			except ValueError:
				pass
			i += 3
			continue
		i += 1
	return rez


def _cheie_dvb(rand):
	"""#SERVICE line of a DVB channel (1:0:type:sid:tsid:onid:ns:..., without address) -> (sid, ns, tsid, onid), otherwise None."""
	ref = rand[8:].lstrip(": ").strip() if rand.startswith("#SERVICE") else ""
	parti = ref.split(":")
	if len(parti) < 10 or parti[0] != "1" or parti[1] != "0" or ":".join(parti[10:]).strip():
		return None
	try:
		return (int(parti[3], 16), int(parti[6], 16), int(parti[4], 16), int(parti[5], 16))
	except ValueError:
		return None


def _ref_curat(rand):
	return ":".join(rand[8:].lstrip(": ").strip().split(":")[:10]).upper()


def _randuri_agatate(text, servicii):
	"""[[reference of the previous line or "", SERVICE line, DESCRIPTION line or ""]] for DVB channels in the bouquet that have
	no service in lamedb."""
	randuri = [r.rstrip("\r") for r in text.split("\n")]
	rez = []
	inainte = ""
	for i, r in enumerate(randuri):
		if not r.startswith("#SERVICE"):
			continue
		k = _cheie_dvb(r)
		if k is not None and k not in servicii:
			desc = randuri[i + 1] if i + 1 < len(randuri) and randuri[i + 1].startswith("#DESCRIPTION") else ""
			rez.append([inainte, r, desc])
		inainte = _ref_curat(r)
	return rez


def _pune_agatate(text, lipsa):
	"""Restore missing lines (with DESCRIPTION) after their preceding line, otherwise after #NAME, with the file's
	line ending. -> new text."""
	capat = "\r\n" if "\r\n" in text else "\n"
	randuri = [r.rstrip("\r") for r in text.split("\n")]
	if randuri and randuri[-1] == "":
		randuri.pop()
	for inainte, rand, desc in lipsa:
		loc = None
		if inainte:
			for i, r in enumerate(randuri):
				if r.startswith("#SERVICE") and _ref_curat(r) == inainte:
					loc = i + 1
					if loc < len(randuri) and randuri[loc].startswith("#DESCRIPTION"):
						loc += 1
					break
		if loc is None:
			loc = 1 if randuri and randuri[0].startswith("#NAME") else 0
		randuri[loc:loc] = [rand] + ([desc] if desc else [])
	return capat.join(randuri) + capat


def agatate(director=DIRECTOR, legate=None, omul=False):
	"""EDC1312A-3 (13.12.2026, test with real dreamboxEDIT and E-Channelizer on .133): a channel from favorites (or another user
	bouquet) whose service is missing from lamedb (DVB-T / cable search with "delete before" removes services, but not lines from
	favorites: scan.cpp, as in openATV) is discarded by both editors upon saving, even with "Delete unknown favorites" unchecked in
	E-Channelizer; the user doesn't even see it in the editor, so they didn't delete it. The guard remembers these lines and, when
	a PC program has rewritten the list (the bouquet changed and with it its root, bouquets.tv/radio: a deletion made by the user
	on the receiver writes only the bouquet), it puts them back in their place. The channel returns when a search finds the
	service again. user: image editor or import worked (there the user sees and deletes the lines themselves): nothing placed. ->
	files where something was placed."""
	legate = randuri_legate(director) if legate is None else legate
	dosar = os.path.join(director, DOSAR_PAZA)
	cale_stare = os.path.join(dosar, FISIER_AGATATE)
	try:
		vechi = json.loads(_citeste(cale_stare) or "{}")
	except ValueError:
		vechi = {}
	if not isinstance(vechi, dict):
		vechi = {}
	locuri = _locuri_extensii(director)[0]
	fisiere = sorted(set((i, f) for (i, f) in legate if not (urmarit(f) or f in SINGURE or f in locuri)))
	semne_index = dict((i, _semn(os.path.join(director, i))) for i in INDEXURI)
	vechi_buchete = vechi.get("buchete") or {}
	vechi_index = vechi.get("index") or {}
	nou = {"index": semne_index, "buchete": {}}
	servicii = None
	puse = []
	for index, f in fisiere:
		cale = os.path.join(director, f)
		semn = _semn(cale)
		if semn is None or semn[0] > MAX_COPIE:
			continue
		v = vechi_buchete.get(f)
		if isinstance(v, dict) and v.get("semn") == semn:
			nou["buchete"][f] = v
			continue
		try:
			with open(cale, "rb") as g:
				text = g.read().decode("utf-8", "surrogateescape")
		except (IOError, OSError):
			continue
		if servicii is None:
			servicii = servicii_lamedb(director)
			if servicii is None:
				return puse
		if not omul and isinstance(v, dict) and v.get("randuri") and vechi_index.get(index) != semne_index.get(index):
			are = set(_ref_curat(r) for r in text.split("\n") if r.startswith("#SERVICE"))
			lipsa = [x for x in v["randuri"] if isinstance(x, list) and len(x) == 3 and _ref_curat(x[1]) not in are
				and _cheie_dvb(x[1]) is not None and _cheie_dvb(x[1]) not in servicii]
			if lipsa:
				text = _pune_agatate(text, lipsa)
				_scrie_atomic(cale, text.encode("utf-8", "surrogateescape"))
				semn = _semn(cale)
				puse.append(f)
				_jurnal("%s rescris de un program de pe PC: %d canale fara serviciu in lamedb puse la loc" % (f, len(lipsa)))
		randuri = _randuri_agatate(text, servicii)
		nou["buchete"][f] = {"semn": semn, "randuri": randuri}
	if nou != vechi:
		os.makedirs(dosar, exist_ok=True)
		_scrie_atomic(cale_stare, json.dumps(nou, sort_keys=True).encode("ascii"))
	if puse:
		_PAZA["locuri_puse"] = True
	return puse


def _ocupat():
	"""Image import (and internet lists, via its lock) or channel editor is working now. Only already
	loaded modules: without them, neither can work."""
	imp = sys.modules.get("Components.HdsImportSurse")
	try:
		if imp is not None and imp.ocupat():
			return True
	except Exception:
		pass
	ed = sys.modules.get("Components.HdsEditorCanale")
	try:
		if ed is not None and ed.sesiune() is not None:
			return True
	except Exception:
		pass
	ib = sys.modules.get("Screens.InfoBar")
	try:
		sesiune = ib.InfoBar.instance.session
		ecrane = [sesiune.current_dialog] + [d[0] for d in sesiune.dialog_stack]
		return any(type(e).__name__.startswith("HdsEditorCanale") for e in ecrane if e is not None)
	except Exception:
		return False


# Complete channel lists, independent of the editor and import histories.
_DOSAR_LISTE = "hds-liste-auto"
_ARHIVA = re.compile(r"(\d{19})-([0-9a-f]{64})\.zip\Z")
_IMPORT = re.compile(r"hds-backup-setari-(\d{8}_\d{6})(?:-\d+)?\Z")
_LIMITA_LISTA = 64 * 1024 * 1024
_DVBI = ("userbouquet.hdsdvbi.tv", "userbouquet.hdsdvbi.radio")
_OFERTA = None


def _fisier_lista(nume):
	return (nume in INDEXURI or nume in ("lamedb", "lamedb5") or _nume_sigur(nume)
		or (nume.startswith(("alternatives.", "subbouquet.")) and _nume_sigur("userbouquet." + nume.split(".", 1)[1])))


def _inventar(director):
	from Components import HdsReparaBuchete as R
	return {n: R._semn(os.path.join(director, n)) for n in os.listdir(director) if _fisier_lista(n)}


def _citeste_lista(director, semne):
	from Components import HdsReparaBuchete as R
	if sum(s[2] for s in semne.values()) > _LIMITA_LISTA:
		raise ValueError("channel list too large")
	date = {n: R._citeste(os.path.join(director, n)) for n in semne}
	if _inventar(director) != semne:
		raise OSError("channel list changed")
	return date


def _amprenta(date):
	h = hashlib.sha256()
	for n in sorted(date):
		h.update(n.encode("utf-8") + b"\0" + hashlib.sha256(date[n]).digest())
	return h.hexdigest()


def _goala(date):
	from Components.HdsEditorCanaleDate import citeste_lamedb
	for n in ("lamedb", "lamedb5"):
		if date.get(n) and citeste_lamedb(date[n]).servicii:
			return False
	for n, continut in date.items():
		if n in _DVBI or n in ("lamedb", "lamedb5"):
			continue
		if n in INDEXURI:
			for rand in continut.decode("utf-8", "replace").splitlines():
				if rand.startswith("#SERVICE") and not any('FROM BOUQUET "%s"' % f in rand
						for f in _DVBI + ("userbouquet.favourites.tv", "userbouquet.favourites.radio")):
					return False
		elif b"#SERVICE" in continut:
			return False
	return True


def _are_satelit(date):
	from Components.HdsEditorCanaleDate import citeste_lamedb
	if not date.get("lamedb") or not date.get("bouquets.tv", b"").startswith(b"#"):
		return False
	db = citeste_lamedb(date["lamedb"])
	if db.versiune not in (3, 4):
		return False
	sat = {k for k, tp in db.transpondere.items() if tp.fel == "s"}
	return any(s.tp_cheie in sat for s in db.servicii.values())


def _dosar_liste(director):
	cale = os.path.join(director, _DOSAR_LISTE)
	if os.path.islink(cale):
		raise OSError("invalid backup directory")
	return cale


def _arhive(dosar):
	return sorted((n for n in os.listdir(dosar) if _ARHIVA.fullmatch(n)), reverse=True) if os.path.isdir(dosar) else []


def _salveaza_lista(director, date, semne):
	import shutil
	import tempfile
	import zipfile
	dosar = _dosar_liste(director)
	os.makedirs(dosar, mode=0o700, exist_ok=True)
	vechi = _arhive(dosar)
	amprenta = _amprenta(date)
	refuz = os.path.join(dosar, "refuz")
	if os.path.isfile(refuz):
		os.unlink(refuz)
	if vechi and _ARHIVA.fullmatch(vechi[0])[2] == amprenta:
		return
	if shutil.disk_usage(dosar).free < sum(map(len, date.values())) + 2 * 1024 * 1024:
		raise OSError("not enough space for channel backup")
	nume = "%019d-%s.zip" % (time.time_ns(), amprenta)
	with tempfile.NamedTemporaryFile(dir=dosar, delete=False) as f:
		tmp = f.name
	try:
		with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
			for n, continut in date.items():
				z.writestr(n, continut)
		with open(tmp, "r+b") as f:
			os.fsync(f.fileno())
		if _inventar(director) != semne:
			raise OSError("channel list changed during backup")
		os.replace(tmp, os.path.join(dosar, nume))
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)
	for n in vechi[2:]:
		os.unlink(os.path.join(dosar, n))


def _copii_lista(director):
	dosar = _dosar_liste(director)
	for n in _arhive(dosar):
		yield int(_ARHIVA.fullmatch(n)[1]) / 1e9, os.path.join(dosar, n)
	for n in os.listdir(director):
		m = _IMPORT.fullmatch(n)
		if m:
			try:
				yield time.mktime(time.strptime(m[1], "%Y%m%d_%H%M%S")), os.path.join(director, n)
			except (ValueError, OverflowError):
				continue


def _deschide_lista(cale):
	import zipfile
	if os.path.islink(cale):
		raise ValueError("invalid backup")
	if os.path.isdir(cale):
		date = _citeste_lista(cale, _inventar(cale))
	else:
		with zipfile.ZipFile(cale) as z:
			if sum(m.file_size for m in z.infolist()) > _LIMITA_LISTA or not all(_fisier_lista(n) for n in z.namelist()):
				raise ValueError("invalid archive")
			date = {n: z.read(n) for n in z.namelist()}
		if _amprenta(date) != _ARHIVA.fullmatch(os.path.basename(cale))[2]:
			raise ValueError("invalid checksum")
	return date


def verifica_lista(director, pornire=False):
	"""Called under the import reservation, off the UI thread."""
	try:
		semne = _inventar(director)
		if not pornire and _PAZA.get("inventar") == (director, semne):
			return
		date = _citeste_lista(director, semne)
		if _are_satelit(date):
			_salveaza_lista(director, date, semne)
		elif pornire and _goala(date):
			for cand, cale in sorted(_copii_lista(director), reverse=True):
				try:
					copie = _deschide_lista(cale)
					if not _are_satelit(copie):
						continue
					cheie = _amprenta(copie)
					if _citeste(os.path.join(_dosar_liste(director), "refuz")) == cheie:
						return
					return director, cale, cheie, cand, semne
				except Exception as e:
					_jurnal("channel backup: %s" % type(e).__name__)
		_PAZA["inventar"] = director, semne
	except Exception as e:
		_jurnal("channel snapshot: %s" % type(e).__name__)


def _restaureaza_lista(oferta):
	from Components import HdsReparaBuchete as R
	director, cale, cheie, _cand, semne = oferta
	copie = _deschide_lista(cale)
	if _amprenta(copie) != cheie:
		raise OSError("backup changed")

	def verifica():
		if _inventar(director) != semne:
			raise OSError("channel list changed")

	verifica()
	date = _citeste_lista(director, semne)
	if not _goala(date):
		raise OSError("channel list no longer empty")
	# Preserve the current online channels even if the snapshot predates DVB-I.
	for n in _DVBI:
		if n in date:
			copie[n] = date[n]
			index = "bouquets." + n.rsplit(".", 1)[1]
			if n.encode() not in copie.get(index, b""):
				for rand in date.get(index, b"").splitlines():
					if rand.startswith(b"#SERVICE") and n.encode() in rand:
						copie[index] = copie.get(index, b"").rstrip(b"\n") + b"\n" + rand + b"\n"
	plan = {n: v for n, v in copie.items() if date.get(n) != v}
	if "lamedb5" in date and "lamedb5" not in copie:
		plan["lamedb5"] = None
	# Publish the indexes last. Roll back our writes if another installer
	# touched any other channel file while the restore was in progress.
	plan = dict(sorted(plan.items(), key=lambda p: p[0] in INDEXURI))
	initiale = {n: semne.get(n) for n in plan}

	def confirma(scrise):
		asteptat = {**semne, **scrise}
		if _inventar(director) != {n: s for n, s in asteptat.items() if s is not None}:
			raise OSError("channel list changed during restore")

	salvare = R._scrie_schimbari(plan, date, initiale, verifica, director, revalideaza=confirma)
	return {"schimbate": list(plan), "copie": salvare, "lista_restaurata": True}


def oferta_web():
	if not _OFERTA:
		return {}
	data = time.strftime("%d.%m.%Y %H:%M", time.localtime(_OFERTA[3]))
	return {"copie_lista": _OFERTA[2],
		"intrebare_lista": _("Lista de canale prin satelit e goală. Pun la loc lista din %s?") % data}


def raspunde_copie(cheie, da):
	global _OFERTA
	from Components import HdsReparaBuchete as R
	if not _OFERTA or cheie != _OFERTA[2]:
		return False
	oferta = _OFERTA
	if da:
		def gata(rez):
			if rez is None:
				_eroare_lista(R.mesaj_web())

		if not R._porneste(lambda: _restaureaza_lista(oferta), gata,
				eroare=_("Nu am putut pune la loc lista de canale. Verifică lista și încearcă din nou.")):
			return False
	else:
		try:
			dosar = _dosar_liste(oferta[0])
			os.makedirs(dosar, mode=0o700, exist_ok=True)
			_scrie_atomic(os.path.join(dosar, "refuz"), cheie.encode("ascii"))
		except OSError as e:
			_jurnal("channel backup refusal: %s" % type(e).__name__)
	_OFERTA = None
	dialog = _PAZA.pop("dialog_lista", None)
	if dialog is not None and dialog.session.current_dialog is dialog:
		dialog.close(AMANAT)
	return True


def _eroare_lista(text):
	from Tools.Notifications import AddNotification
	from Screens.MessageBox import MessageBox
	AddNotification(MessageBox, text, type=MessageBox.TYPE_ERROR, timeout=10)


def intreaba_copie(oferta):
	global _OFERTA
	_OFERTA = oferta
	if not oferta or _trezitDeCeas():
		return
	from Tools.Notifications import AddNotificationWithCallback
	from Screens.MessageBox import MessageBox
	from enigma import eTimer
	cheie = oferta[2]

	class ListaGoala(MessageBox):
		def __init__(self, session):
			MessageBox.__init__(self, session, text, type=MessageBox.TYPE_YESNO, default=False)
			self._ceas = eTimer()
			self._ceas.callback.append(self._amana)
			self.onShown.append(self._verifica)

		def _verifica(self):
			if _OFERTA is not oferta or _nepotrivit(self.session):
				self._ceas.start(0, True)
			else:
				_PAZA["dialog_lista"] = self

		def _amana(self):
			self.close(AMANAT)

	def raspuns(alegere):
		if _OFERTA is oferta:
			_PAZA.pop("dialog_lista", None)
			if alegere not in (AMANAT, None) and not raspunde_copie(cheie, alegere is True):
				_eroare_lista(_("Lista de canale este în lucru. Încearcă din nou peste câteva secunde."))

	text = oferta_web()["intrebare_lista"]
	AddNotificationWithCallback(raspuns, ListaGoala)


def _privirePaza(director, acum, ultima, omul):
	omul = omul or editorul_a_salvat_dupa(ultima, director)
	rezultat, puse = pazeste(director, acum, omul)
	if rezultat != "asteapta":
		try:
			from Components import HdsLocuriLista
			dosar = os.path.join(director, DOSAR_LOCURI)
			if HdsLocuriLista.radaciniEditate(dosar=dosar, director=director, acum=acum):
				_PAZA["locuri_puse"] = True
			HdsLocuriLista.grupeLipsa(dosar=dosar, director=director)
		except Exception as e:
			_jurnal("grupele goale ale locurilor: %s" % e)
		# BQI1912A: a list written by a PC editor (dreamboxEDIT, E-Channelizer, WinSCP) brought to UTF-8; reload below
		try:
			from Components import HdsReparaBuchete
			utf8 = HdsReparaBuchete.liste_in_utf8(director)
			if utf8:
				_PAZA["utf8"] = utf8
		except ImportError:
			pass
		verifica_lista(director)
	return acum, rezultat, puse


def laMinut():
	"""Guard clock: wait while import or editor works (and remember that the human worked), then guard."""
	director = _PAZA["director"]
	try:
		if _ocupat():
			_PAZA["omul"] = True
			return ""
		acum = time.time()
		return _incheiePaza(_privirePaza(director, acum, _PAZA["ultima"], _PAZA["omul"]))
	except Exception as e:
		return _eroarePaza(e)


def _incheiePaza(privire):
	acum, rezultat, puse = privire
	try:
		_PAZA["erori"] = 0
		if rezultat == "asteapta":
			return rezultat
		_PAZA["omul"] = False
		_PAZA["ultima"] = acum
		_PAZA["la_rand"] = _PAZA["la_rand"] + 1 if rezultat == "pus" else 0
		utf8 = _PAZA.pop("utf8", None)
		if utf8:
			from Components import HdsReparaBuchete
			HdsReparaBuchete.reincarca_utf8(utf8)
		if _PAZA.pop("locuri_puse", False) and rezultat != "pus":
			try:
				from enigma import eDVBDB
				eDVBDB.getInstance().reloadBouquets()
			except ImportError:
				pass
		if rezultat == "pus":
			_jurnal("lista de canale schimbata de alt program: buchetele imaginii legate la loc: %s" % ", ".join(puse))
			try:
				from enigma import eDVBDB
				eDVBDB.getInstance().reloadBouquets()
			except ImportError:
				pass
			if _PAZA["la_rand"] >= MAX_LA_RAND:
				_opresteCeasul("alt program rescrie lista in fiecare minut")
		return rezultat
	except Exception as e:
		return _eroarePaza(e)


def _eroarePaza(e):
	_jurnal("paza buchetelor imaginii: %s" % e)
	_PAZA["erori"] += 1
	if _PAZA["erori"] >= MAX_LA_RAND:
		_opresteCeasul("erori la rand")
	return ""


def laMinutFundal():
	"""A single disk look; result and reload remain on the interface."""
	if _PAZA.get("lucru") is not None:
		return ""
	from Components import HdsReparaBuchete
	if _ocupat() or HdsReparaBuchete._editor_ocupat():
		_PAZA["omul"] = True
		return ""
	try:
		from Components import HdsImportSurse
		from enigma import eTimer
		import _thread
		if not HdsImportSurse.ocupa():
			_PAZA["omul"] = True
			return ""
		cutie = []
		_PAZA["lucru"] = cutie
		_PAZA["rezervare"] = HdsImportSurse
		args = (_PAZA["director"], time.time(), _PAZA["ultima"], _PAZA["omul"])
		configurati = HdsReparaBuchete.sateliti_configurati()

		def lucru():
			try:
				privire = _privirePaza(*args)
				if privire[1] != "asteapta":
					_PAZA["sateliti"] = HdsReparaBuchete.propunere_sateliti(args[0], configurati)
				cutie.append((True, privire))
			except Exception as eroare:
				cutie.append((False, eroare))

		ceas = eTimer()
		_PAZA["preluare"] = ceas
		ceas.callback.append(_preiaPaza)
		ceas.start(100, False)
		_thread.start_new_thread(lucru, ())
	except Exception as eroare:
		_elibereazaPaza()
		_eroarePaza(eroare)
	return ""


def _elibereazaPaza():
	ceas = _PAZA.pop("preluare", None)
	try:
		if ceas is not None:
			ceas.stop()
	finally:
		rezervare = _PAZA.pop("rezervare", None)
		if rezervare is not None:
			rezervare.elibereaza()
		_PAZA["lucru"] = None


def _preiaPaza():
	cutie = _PAZA.get("lucru")
	if not cutie:
		return ""
	ok, rezultat = cutie[0]
	try:
		stare = _incheiePaza(rezultat) if ok else _eroarePaza(rezultat)
	finally:
		_elibereazaPaza()
	if "sateliti" in _PAZA:
		from Components import HdsReparaBuchete
		HdsReparaBuchete.arata_sateliti(_PAZA.pop("sateliti"))
	return stare


def _opresteCeasul(motiv):
	_jurnal("paza buchetelor imaginii oprita pana la repornire: %s" % motiv)
	try:
		if _PAZA["ceas"] is not None:
			_PAZA["ceas"].stop()
	except Exception:
		pass


def pornestePaza(director=DIRECTOR):
	"""Guard's one-minute clock, once. Do not discard."""
	_PAZA["director"] = director
	_PAZA["pornire"] = director
	if _PAZA["ceas"] is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		return
	try:
		_PAZA["ceas"] = eTimer()
		_PAZA["ceas"].callback.append(laMinutFundal)
		_PAZA["ceas"].start(PAS_PAZA_S * 1000, False)
	except Exception as e:
		_jurnal("ceasul pazei: %s" % e)


# ---------------------------------------------------------------- rows without file from index (0.7.7, BQN)
# Import up to 0.7.7 (and lists from the internet, through it) took only bouquets with ASCII names: those with
# diacritics, space or & in the file name (Türksat 42E, TurkmenÄlem 52E, CiefpSettings IPTV Bosna, Amos 3 & Dror 1)
# remained outside, and their row remained in bouquets.tv, without file (assistance 365893). At every interface boot
# (start) the index reconciles with the files, only for rows that point to a userbouquet without a file:
# - if there is a single file on disk not linked anywhere with the same name written differently (NFC or NFD, UTF-8 read as cp437 or
#   latin-1, latin-1 bytes), the file takes the name from the line: the bouquet returns to its place in the list;
# - otherwise the row is removed, only when its name is one that the old import didn't take (error sign); an ASCII row without
#   a file can belong to a plugin that writes its file later, so it remains. An unlinked
# file without a row requesting it remains as is: that's how the import leaves it for the previous list and the editor for what
# the user removes. Image bouquets and extension locations are not touched; neither while the import or editor works, nor while
# an index is still being written (LINISTE_S).
_NUME_VECHI = re.compile(r"^userbouquet\.[A-Za-z0-9_.@+-]{1,120}\.(tv|radio)$")    # import up to 0.7.6 same
# rule as HdsImportSurse.TIPAR_BUCHET (also written here: the file does not import other modules on load)
_NUME_SIGUR = re.compile('^userbouquet\\.[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]+'
	'\\.(tv|radio)\\Z')
MAX_OCTETI_NUME = 250
_FROM_RAND = re.compile(r'FROM BOUQUET "([^"]*)"')


def _t(text):
	"""Text good for logging: bytes that are not UTF-8 (surrogates) written with backslashreplace, not an error."""
	return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _nume_sigur(nume):
	return bool(_NUME_SIGUR.match(nume)) and len(nume.encode("utf-8")) <= MAX_OCTETI_NUME


def forma_numelui(nume):
	"""Name brought to a single writing: bytes that are not UTF-8 read as latin-1, UTF-8 read incorrectly as cp437 or latin-1
	turned back, then NFC. Two names with the same form are the same name written differently."""
	import unicodedata
	b = nume.encode("utf-8", "surrogateescape")
	try:
		s = b.decode("utf-8")
	except UnicodeDecodeError:
		s = b.decode("latin-1")
	for cod in ("cp437", "latin-1"):
		try:
			intors = s.encode(cod).decode("utf-8")
		except (UnicodeEncodeError, UnicodeDecodeError):
			continue
		if intors != s:
			s = intors
			break
	return unicodedata.normalize("NFC", s)


def _nume_rand(rand):
	if not rand.startswith("#SERVICE"):
		return None
	m = _FROM_RAND.search(rand)
	return m.group(1) if m else None


def _exista(director, nume):
	"""File exists, with the name from the line or decoded as in the kernel (%xx, lib/service/service.cpp)."""
	if os.path.isfile(os.path.join(director, nume)):
		return True
	if "%" in nume:
		decodat = re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), nume)
		return os.path.isfile(os.path.join(director, decodat))
	return False


def _legate_toate(director, radacini):
	"""All files to which something linked points: roots and, step by step, the bouquets within them."""
	vazute, coada = set(), list(radacini)
	while coada:
		f = coada.pop()
		if f in vazute or "/" in f:
			continue
		vazute.add(f)
		coada.extend(trimiteri(_citeste(os.path.join(director, f))))
	return vazute


def impaca_indexul(director=DIRECTOR, acum=None):
	"""Lines from bouquets.tv / bouquets.radio that point to a userbouquet without a file (see above). -> (linked,
	removed): names of files restored (renamed after the line) and of removed lines. After a change, the list reloads
	without reboot (eDVBDB.reloadBouquets). Do not discard."""
	try:
		return _impaca(director, time.time() if acum is None else acum)
	except Exception as e:
		_jurnal("impacarea indexului: %r" % (e,))
		return [], []


def _impaca(director, acum):
	for index in INDEXURI:
		semn = _semn(os.path.join(director, index))
		if semn is not None and acum - semn[1] / 1e9 < LINISTE_S:
			_jurnal("un index e inca in scriere: impacarea ramane pentru pornirea urmatoare")
			return [], []
	if _ocupat():
		return [], []
	locuri = _locuri_extensii(director)
	texte, lipsa, radacini = {}, [], []
	for index in INDEXURI:
		try:
			with open(os.path.join(director, index), "rb") as f:
				text = f.read().decode("utf-8", "surrogateescape")
		except (IOError, OSError):
			continue
		texte[index] = text
		for rand in text.split("\n"):
			nume = _nume_rand(rand)
			if not nume:
				continue
			radacini.append(nume)
			if (nume.startswith("userbouquet.") and "/" not in nume and not e_propriu(nume, locuri)
					and (index, nume) not in lipsa and not _exista(director, nume)):
				lipsa.append((index, nume))
	if not lipsa:
		return [], []
	# files on disk by name form (name only: cheap)
	pe_forma = {}
	try:
		nume_disc = os.listdir(director)
	except OSError:
		nume_disc = []
	for f in nume_disc:
		if f.startswith("userbouquet.") and f.endswith((".tv", ".radio")) and not e_propriu(f, locuri):
			pe_forma.setdefault(forma_numelui(f), []).append(f)
	legate_toate = None
	de_legat, de_scos = [], {}
	for index, nume in lipsa:
		candidati = [f for f in pe_forma.get(forma_numelui(nume), []) if f != nume
			and os.path.isfile(os.path.join(director, f))]
		if candidati and legate_toate is None:
			legate_toate = _legate_toate(director, radacini)
		candidati = [f for f in candidati if f not in (legate_toate or ())]
		if len(candidati) == 1 and _nume_sigur(nume):
			de_legat.append((candidati[0], nume))
		elif len(candidati) > 1:
			_jurnal("%s: mai multe fisiere cu acelasi nume scris altfel (%s), randul ramane" % (_t(nume), _t(", ".join(candidati))))
		elif not _NUME_VECHI.match(nume):
			de_scos.setdefault(index, set()).add(nume)
	legate = []
	for vechi, nou in de_legat:
		if nou in legate or os.path.exists(os.path.join(director, nou)):
			continue
		try:
			os.rename(os.path.join(director, vechi), os.path.join(director, nou))
			legate.append(nou)
		except OSError as e:
			_jurnal("%s nu s-a putut pune la loc: %s" % (_t(nou), _t(str(e))))
	scoase = []
	for index, nume_scoase in de_scos.items():
		randuri = texte[index].split("\n")
		ramase = [r for r in randuri if _nume_rand(r) not in nume_scoase]
		if len(ramase) == len(randuri):
			continue
		try:
			_scrie_atomic(os.path.join(director, index), "\n".join(ramase).encode("utf-8", "surrogateescape"))
			scoase.extend(sorted(nume_scoase))
		except (IOError, OSError) as e:
			_jurnal("%s: %s" % (index, e))
	if legate:
		_jurnal("buchete puse la loc (fisierul avea numele scris altfel): %s" % _t(", ".join(legate)))
	if scoase:
		_jurnal("randuri scoase din index (buchetul nu are fisier, importul vechi nu-l lua): %s" % _t(", ".join(scoase)))
	if legate or scoase:
		try:
			from enigma import eDVBDB
			eDVBDB.getInstance().reloadBouquets()
		except ImportError:
			pass
	return legate, scoase
