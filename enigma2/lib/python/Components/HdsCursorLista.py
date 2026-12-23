# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCursorLista.py - rows of a list placed again without the cursor jumping to the first row.
#
# At the List source (Components/Sources/List.py) each setList reaches Renderer/Listbox.changed, which puts the content
# again in eListbox (setContent -> entryReset with cursor home, lib/gui/elistbox.cpp): the cursor moves to the first row.
# Settings screens that rebuild their rows after a change (LEFT, RIGHT, OK) place them via pune_randurile, and the cursor
# remains where it was:
#   - on the row with the same key (rows can appear or disappear, so the row number is not enough);
#   - if the row is no longer in the list, on its closest neighbor that remained (first the one below);
#   - otherwise on the same row number, at most the last
# one. It works the same with MenuList (moveToIndex) and ConfigList (setCurrentIndex), which alone keep only the row number.
#
# The List source behavior does not change: other screens (e.g., channel list when changing folder) rely on
# returning to the first row. No enigma here, so it can be tested on PC.


def cheie_implicita(rand):
	"""The second value of the row (label, key, ...), like in scanners and HD Satelit settings screens; a row with
	a single value has its key, and a row that is not a tuple is its own key."""
	if isinstance(rand, (tuple, list)):
		if len(rand) > 1:
			return rand[1]
		return rand[0] if rand else None
	return rand


def _functia_cheii(cheie):
	"""key: None (cheie_implicita), a function row -> key or key position in tuple."""
	if cheie is None:
		return cheie_implicita
	if callable(cheie):
		return cheie
	return lambda rand, pozitie=cheie: rand[pozitie]


def _cheia(f, rand):
	try:
		return f(rand)
	except Exception:
		return None


def _cea_mai_apropiata(chei, cheie, index):
	"""Position in keys equal to key, the closest to index (keys can be at multiple rows); None if it is not
	there."""
	if cheie is None:
		return None
	pozitii = [i for i, c in enumerate(chei) if c is not None and c == cheie]
	if not pozitii:
		return None
	return min(pozitii, key=lambda i: (abs(i - index), i))


def pozitia_noua(vechi, noi, index, cheie=None):
	"""The new row where the cursor that was on row index from the old one should stay. None when there is nothing to
	put: the new list is empty or the cursor is unknown (list without window yet)."""
	if not noi or index is None:
		return None
	try:
		index = int(index)
	except (TypeError, ValueError):
		return None
	if index < 0:
		index = 0
	f = _functia_cheii(cheie)
	chei_noi = [_cheia(f, r) for r in noi]
	vechi = list(vechi or [])
	if index < len(vechi):
		chei_vechi = [_cheia(f, r) for r in vechi]
		gasit = _cea_mai_apropiata(chei_noi, chei_vechi[index], index)
		if gasit is not None:
			return gasit
		# row is gone: its neighbors, further and further away, first the one below
		for pas in range(1, len(vechi)):
			for j in (index + pas, index - pas):
				if 0 <= j < len(vechi):
					gasit = _cea_mai_apropiata(chei_noi, chei_vechi[j], index)
					if gasit is not None:
						return gasit
	return min(index, len(noi) - 1)


def _index_curent(lista):
	"""Cursor row: List source (getIndex, None without window), MenuList (getSelectionIndex), ConfigList
	(getCurrentIndex)."""
	for nume in ("getIndex", "getSelectionIndex", "getCurrentIndex"):
		f = getattr(lista, nume, None)
		if f is not None:
			try:
				return f()
			except Exception:
				return None
	return None


def _pune_index(lista, index):
	for nume in ("setIndex", "moveToIndex", "setCurrentIndex"):
		f = getattr(lista, nume, None)
		if f is not None:
			f(index)
			return


def pune_randurile(lista, randuri, cheie=None):
	"""Puts rows in the list (List source, MenuList, or ConfigList) and leaves the cursor on the row it was on
	(see pozitia_noua). rows must be a new list, not the old one changed in place: from the old one, the key of the
	row under the cursor is found. Returns the put row, or None when none was put."""
	vechi = getattr(lista, "list", None)
	vechi = list(vechi) if (vechi is not None and vechi is not randuri) else []
	index = _index_curent(lista)
	lista.setList(randuri)
	nou = pozitia_noua(vechi, randuri, index, cheie)
	if nou is not None:
		_pune_index(lista, nou)
	return nou
