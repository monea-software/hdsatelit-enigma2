# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Renaming a bouquet directly from the bouquet list (0.7.6, RBC).

Why (Pete29871, LinuxSat 164155 #970561, Octagon SF8008, 15.11.2026): renaming a bouquet was only in
MENU > Editor > MENU on bouquet > Rename bouquet, hard to find. Now: in the bouquet list, MENU on bouquet >
Rename bouquet (Screens/ChannelSelection.py, ChannelContextMenu), keyboard with current name, OK, done. In web:
"Rename bouquet" button next to the chosen list on /channels (HdsWebControl/canale_web.py).

How it works (rule 1f: a keyboard, nothing to confirm; the new name seen in the list is the confirmation):
- same function as channel editor: Components/HdsEditorCanale.Session.redenumeste_buchet (cleaned name,
  TV/Radio sign kept, Favorites as in editor), opened on a thread with deschide_fundal, then
  salveaza_fundal (backup, atomic write, bouquet reload without reboot) and close; like
  Components/HdsBucheteOrfane.pune_inapoi;
- name unchanged: nothing to save, session closes;
- bouquets rebuilt by other image modules (automatically): entry not shown, web says why;
- list opened in editor (web interface) or editor busy: editor text (Busy) reaches the user, nothing
  changed.

File imports nothing from enigma2 on load: PC test gives a fake editor via `editor=`
(tests/test_rbc_redenumire_buchet_075.py)."""

import builtins
import re

# Own id_client: with the same who and id_client, deschide_fundal would silently close the editor opened on the TV
ID_CLIENT = "hds-redenumire-buchet"
_FROM = re.compile(r'FROM BOUQUET "([^"/]{1,250})"')
# same name as editor (HdsEditorCanaleDate._FILE_NAME) and import (HdsImportSurse.TIPAR_BUCHET, 0.7.7): only
# user bouquets, from userbouquet files, and with diacritics, space or & in name (written here too: file
# imports no other modules on load)
MAX_OCTETI_NUME = 250
_TIPAR_NUME = re.compile('^userbouquet\\.[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]+'
	'\\.(tv|radio)\\Z')


class _NumeBuchet(object):
	"""_NAME: match(name) like a re pattern (None or the match), with length counted in UTF-8 bytes."""

	def match(self, nume):
		if not isinstance(nume, str):
			return None
		m = _TIPAR_NUME.match(nume)
		if m is None or len(nume.encode("utf-8")) > MAX_OCTETI_NUME:
			return None
		return m


_NUME = _NumeBuchet()

# last rename (for the web page, which asks again until ready): status = working | done | error
STARE = {"fel": "", "buchet": "", "nume": "", "mesaj": ""}


def _(text):
	"""enigma2 translation (gettext put in builtins at boot); on PC, in tests, the Romanian text."""
	tradu = getattr(builtins, "_", None)
	return tradu(text) if callable(tradu) else text


def _jurnal(text):
	print("[HdsRedenumireBuchet] %s" % text)


def fisier_din_ref(ref_text):
	"""Bouquet file (userbouquet.x.tv) from its reference in the bouquet list, or "" for anything else
	(bouquets.tv root, satellites, providers, rows put by the image)."""
	m = _FROM.search(ref_text or "")
	if not m:
		return ""
	f = m.group(1)
	return f if _NUME.match(f) else ""


def _mesaj(e):
	f = getattr(e, "mesaj", None)
	if callable(f):
		try:
			return f() or ""
		except Exception:
			pass
	return str(e)


def _editor():
	try:
		from Components import HdsEditorCanale as E
	except ImportError:
		import HdsEditorCanale as E
	return E


def automat(fisier, editor=None):
	"""Editor text when bouquet is rebuilt by another image module (DAB+ / DVB-T2, DVB-I, last scan:
	HdsEditorCanale.buchet_automat), otherwise "". A new name would be lost there: entry doesn't show, and web says it."""
	try:
		E = editor if editor is not None else _editor()
		f = getattr(E, "buchet_automat", None)
		return (f(fisier) or "") if f is not None else ""
	except Exception as e:
		_jurnal("buchet_automat: %r" % (e,))
		return ""


def redenumeste(fisier, nume, la_gata=None, la_eroare=None, editor=None, director=None, sateliti=None):
	"""New bouquet name `fisier`, via channel editor, on a thread. la_gata(name) after save (name = None
	when name was same and nothing written) or la_eroare(text), on enigma2 thread. -> True if started, False
	if editor is busy or request is bad (la_eroare already received text)."""
	E = editor if editor is not None else _editor()
	nume = (nume or "").strip()
	STARE.update(fel="lucreaza", buchet=fisier or "", nume=nume, mesaj="")

	def eroare(e):
		text = e if isinstance(e, str) else _mesaj(e)
		_jurnal("redenumirea %s: %r" % (fisier, text))
		STARE.update(fel="eroare", mesaj=text)
		if la_eroare is not None:
			la_eroare(text)

	def gata(rez):
		STARE.update(fel="gata", nume=rez or nume, mesaj="")
		if la_gata is not None:
			la_gata(rez)

	if not _NUME.match(fisier or ""):
		eroare(_("Buchetul nu e bun."))
		return False
	if not nume:
		eroare(_("Numele nu poate fi gol."))
		return False

	def inchide(s):
		try:
			s.inchide()
		except Exception as e:
			_jurnal("inchiderea sesiunii: %r" % (e,))

	def deschis(s):
		try:
			# bouquet deleted in the meantime: Error("Bouquet no longer exists.") from editor
			rez = s.redenumeste_buchet(fisier, nume)
			if rez is None:
				inchide(s)
				gata(None)
				return

			def salvat(copie):
				inchide(s)
				_jurnal("redenumit: %s" % fisier)
				gata(rez)

			def nesalvat(e):
				inchide(s)
				eroare(e)

			s.salveaza_fundal(salvat, nesalvat)
		except Exception as e:
			inchide(s)
			eroare(e)

	k = {"id_client": ID_CLIENT}
	if director is not None:
		k["director"] = director
	if sateliti is not None:
		k["sateliti"] = sateliti
	try:
		E.deschide_fundal(E.TV, _("Redenumește buchetul"), deschis, eroare, **k)
	except Exception as e:
		eroare(e)
		return False
	return True
