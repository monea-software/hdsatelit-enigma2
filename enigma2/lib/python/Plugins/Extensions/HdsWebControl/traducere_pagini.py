# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# traducere_pagini.py: web interface pages in the receiver's language (HdsWebControl).
#
# Page templates (module PAGE constants, HTML with <script>) are written in Romanian. Each module provides their texts in TEXTE_PAGINA
# = {"html": (N_("..."), ...), "js": (N_("..."), ...)}, marked for xgettext (po/Makefile.am), and traduce(template,
# texts) replaces each ENTIRE found text with its translation (_ function of enigma2, language chosen on
# receiver):
#   - html: text between two tags (with formatting tags inside: b, i, a, code, br, span...) and values of
#     attributes title, placeholder, aria-label and alt; spaces between words match anyway, so a text written on
#     multiple lines in the template is a single msgid, with simple spaces;
#   - js: strings between quotes ("..." or '...') from <script>, whole (spaces at ends remain in place);
#   - <html lang="ro"> receives the receiver's language.
# A piece of a longer text is not touched, and an untranslated text remains as is: in Romanian the page comes out unchanged,
# byte by byte. The result is remembered on (language, template), so a page is translated only once per language.
# The template is translated BEFORE __CONFIG__, __COMMON_STYLE__ and other replacements (texts with __KEYS__ remain
# whole).
#
# The file imports nothing from enigma2 on load (PC tests provide their language and translation).

import html
import re

_SCRIPT = re.compile(r"(<script\b[^>]*>)(.*?)(</script>)", re.S | re.I)
_STIL = re.compile(r"(<style\b[^>]*>.*?</style>)", re.S | re.I)
_ATRIBUTE = "title|placeholder|aria-label|alt"
_LANG = '<html lang="ro">'
MAX_CACHE = 300
_CACHE = {}


def _gettext(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def limba():
	"""Receiver language code (e.g., "de" from "de_DE"); "ro" without readable language (PC probes)."""
	try:
		from Components.Language import language
		cod = (language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		cod = ""
	if 2 <= len(cod) <= 3 and cod.isalpha():
		return cod
	return "ro"


def _model(text):
	"""Expression of a msgid: its words, with any spaces between them."""
	return r"\s+".join(re.escape(p) for p in text.split())


def _sir_js(text):
	"""Translation placed in a JS string between "..." or '...' (and in <script>: without "</")."""
	return (text.replace("\\", "\\\\").replace('"', '\\"').replace("'", "\\'").replace("\n", "\\n")
		.replace("\r", "").replace("</", "<\\/"))


def _text_html(msgid, tradus):
	# a msgid with tags or entities has the translation written the same way (verified when placing in po); otherwise it is escaped
	if "<" in msgid or "&" in msgid:
		return tradus
	return html.escape(tradus, quote=False)


def _atribut(msgid, tradus):
	if "&" in msgid:
		return tradus.replace('"', "&quot;")
	return html.escape(tradus, quote=True)


def _harta(texte, traducere):
	"""{msgid: translation} only for texts that change."""
	rez = {}
	for m in texte or ():
		t = traducere(m)
		if t and t != m:
			rez[m] = t
	return rez


def _alternative(harta, model):
	return "|".join(model(m) for m in sorted(harta, key=len, reverse=True))


# Matching without the huge expression (TJB, 15.11.2026). Previously, each page compiled an alternation with ALL translated
# texts of the module (hundreds of msgids; on PC 0,3 s for panel, 96% expression compilation), on the interface thread,
# at the first opening of each page in each language other than Romanian: on a mips receiver (Solo SE) 6,5 s and 60 s
# in re._parse <- render_GET. Now the text between tags, attribute value, and JS string is searched in the map (dictionary);
# texts with tags inside are matched word by word, after the beginning of the first word. The result is the same, byte by byte
# (probe test_tjb_traducere_pagini_075 compares with the old matching on all pages, in multiple languages).
_ATRIBUT_ORICE = re.compile(r'(\b(?:%s)=")([^"]*)(")' % _ATRIBUTE)
_GHILIMELE = re.compile(r"[\"']")


def _cu_etichete(harta):
	"""Texts with tags inside (the only ones that cross a "<"), after the beginning of the first word (at most 8 characters):
	{start: [(order, words, msgid)]}; order = place in the old alternation (long ones first). None without them."""
	rez = {}
	for ordinea, m in enumerate(sorted(harta, key=len, reverse=True)):
		if "<" not in m:
			continue
		cuvinte = m.split()
		if cuvinte:
			rez.setdefault(cuvinte[0][:8], []).append((ordinea, cuvinte, m))
	return rez or None


def _potriveste_cuvinte(text, p, cuvinte):
	"""End of the old match from p (spaces, words linked by spaces, spaces, then "<"), or -1."""
	n = len(text)
	i = p
	while i < n and text[i].isspace():
		i += 1
	ultim = len(cuvinte) - 1
	for k, c in enumerate(cuvinte):
		if not text.startswith(c, i):
			return -1
		i += len(c)
		if k < ultim:
			j = i
			while j < n and text[j].isspace():
				j += 1
			if j == i:
				return -1
			i = j
	while i < n and text[i].isspace():
		i += 1
	return i if i < n and text[i] == "<" else -1


def _cu_etichete_la(text, p, etichete):
	"""(end, msgid) for the first text with tags (in the order of the old alternation) that matches from p."""
	i = p
	n = len(text)
	while i < n and text[i].isspace():
		i += 1
	candidati = []
	for k in range(1, 9):
		candidati.extend(etichete.get(text[i:i + k], ()))
	for _ordinea, cuvinte, m in sorted(candidati, key=lambda x: x[0]):
		e = _potriveste_cuvinte(text, p, cuvinte)
		if e >= 0:
			return e, m
	return None


def _unitati(text, harta, etichete):
	"""Whole texts between ">" and "<" (spaces inside are arbitrary) replaced with the translation, like the old alternation:
	after each ">" first texts with tags, then the text until the first "<"; after a match the search continues from its
	end, otherwise from the next ">" (and one in the middle of the text)."""
	rez = []
	copiat = 0
	i = text.find(">")
	while i >= 0:
		p = i + 1
		if etichete is not None:
			gasit = _cu_etichete_la(text, p, etichete)
			if gasit:
				e, _m = gasit
				bucata = text[p:e]
				cheie = " ".join(bucata.split())
				fara_inceput = bucata.lstrip()
				inainte = bucata[:len(bucata) - len(fara_inceput)]
				dupa = fara_inceput[len(fara_inceput.rstrip()):]
				rez.append(text[copiat:p])
				rez.append(inainte + _text_html(cheie, harta[cheie]) + dupa)
				copiat = e
				i = text.find(">", e)
				continue
		e = text.find("<", p)
		if e < 0:
			break
		bucata = text[p:e]
		cheie = " ".join(bucata.split())
		if cheie and cheie in harta:
			fara_inceput = bucata.lstrip()
			inainte = bucata[:len(bucata) - len(fara_inceput)]
			dupa = fara_inceput[len(fara_inceput.rstrip()):]
			rez.append(text[copiat:p])
			rez.append(inainte + _text_html(cheie, harta[cheie]) + dupa)
			copiat = e
			i = text.find(">", e)
			continue
		i = text.find(">", p)
	rez.append(text[copiat:])
	return "".join(rez)


def _html(text, harta):
	if not harta:
		return text
	etichete = _cu_etichete(harta)

	def a(m):
		valoare = m.group(2)
		# like the old alternation: whole value, without spaces at ends (msgid words linked by \s+)
		if not valoare or valoare[0].isspace() or valoare[-1].isspace():
			return m.group(0)
		cheie = " ".join(valoare.split())
		if cheie not in harta:
			return m.group(0)
		return m.group(1) + _atribut(cheie, harta[cheie]) + m.group(3)

	bucati = _STIL.split(text)
	for i in range(0, len(bucati), 2):          # odd pieces are <style>...</style>, remain as they are
		bucati[i] = _ATRIBUT_ORICE.sub(a, _unitati(bucati[i], harta, etichete))
	return "".join(bucati)


def _js(text, harta):
	"""Strings "..." and '...' that are a whole msgid (with any number of spaces at ends), like the old alternation: from each
	quote, until the next of the same kind; after a match the search continues from after it, otherwise from the next sign."""
	if not harta:
		return text
	dupa_miez = {}
	for ordinea, m in enumerate(sorted(harta, key=len, reverse=True)):
		dupa_miez.setdefault(m.strip(), []).append((ordinea, m))
	rez = []
	copiat = 0
	g = _GHILIMELE.search(text)
	while g:
		i = g.start()
		q = text[i]
		e = text.find(q, i + 1)
		gasit = None
		if e >= 0:
			continut = text[i + 1:e]
			miez = continut.strip()
			inceput = continut[:len(continut) - len(continut.lstrip())]
			sfarsit = continut[len(continut.rstrip()):]
			# like the old alternation: (\s*) from the beginning as long as possible, then msgids in their order (long ones first)
			bune = []
			for ordinea, m in (dupa_miez.get(miez, ()) if miez else ()):
				a = m[:len(m) - len(m.lstrip())]
				b = m[len(m.rstrip()):]
				if inceput.endswith(a) and sfarsit.startswith(b):
					bune.append((len(a), ordinea, m, a, b))
			if bune:
				_la, _o, m, a, b = min(bune)
				gasit = q + inceput[:len(inceput) - len(a)] + _sir_js(harta[m]) + sfarsit[len(b):] + q
		if gasit is not None:
			rez.append(text[copiat:i])
			rez.append(gasit)
			copiat = e + 1
			g = _GHILIMELE.search(text, copiat)
		else:
			g = _GHILIMELE.search(text, i + 1)
	rez.append(text[copiat:])
	return "".join(rez)


def tradu(sablon, texte, fel="pagina", traducere=None, cod="ro"):
	"""Translated template (without remembering). `fel`: "page" (HTML with <script>) or "js" (JS code only)."""
	traducere = traducere or _gettext
	texte = texte or {}
	harta_js = _harta(texte.get("js"), traducere)
	if fel == "js":
		return _js(sablon, harta_js)
	harta_html = _harta(texte.get("html"), traducere)
	rez = []
	poz = 0
	for m in _SCRIPT.finditer(sablon):
		rez.append(_html(sablon[poz:m.start()], harta_html))
		rez.append(m.group(1) + _js(m.group(2), harta_js) + m.group(3))
		poz = m.end()
	rez.append(_html(sablon[poz:], harta_html))
	text = "".join(rez)
	# lang changes only when the page actually has translated texts (without catalog it remains Romanian)
	if cod != "ro" and (harta_html or harta_js) and _LANG in text:
		text = text.replace(_LANG, '<html lang="%s">' % cod, 1)
	return text


def traduce(sablon, texte, fel="pagina"):
	"""Template in receiver language, remembered on (language, template)."""
	cod = limba()
	cheie = (cod, fel, sablon)
	rez = _CACHE.get(cheie)
	if rez is None:
		try:
			rez = tradu(sablon, texte, fel, _gettext, cod)
		except Exception as e:
			# an untranslated page is better than a missing one
			print("[HdsWebControl] traducerea paginii: %r" % (e,))
			rez = sablon
		if len(_CACHE) >= MAX_CACHE:
			_CACHE.clear()
		_CACHE[cheie] = rez
	return rez
