# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# The detached panel has the same vertical bounds as both scan windows.
# Use opaque widgets so a shorter update always clears the old glyphs.
from Screens.Screen import Screen
from Components.Label import Label
from Tools.ScaledSkin import scaledSkin

SKIN = """<screen name="HdsPanouCautare" position="1336,40" size="560,1000" flags="wfNoBorder" zPosition="2" backgroundColor="#0010162A">
	<eLabel position="0,0" size="560,4" backgroundColor="#009FB4FF" />
	<widget name="titlu" position="28,16" size="504,76" font="Regular;32" foregroundColor="#00FFFFFF" backgroundColor="#0010162A" valign="center" />
	<eLabel position="28,98" size="504,2" backgroundColor="#00374460" />
	<widget name="text_nivel" position="28,120" size="504,58" font="Regular;32" foregroundColor="#00FFFFFF" backgroundColor="#0010162A" valign="center" />
	<widget name="bara_nivel" position="28,184" size="504,24" foregroundColor="#009FB4FF" backgroundColor="#002A3350" />
	<widget name="text_calitate" position="28,236" size="504,58" font="Regular;32" foregroundColor="#00FFFFFF" backgroundColor="#0010162A" valign="center" />
	<widget name="bara_calitate" position="28,300" size="504,24" foregroundColor="#0060D394" backgroundColor="#002A3350" />
	<widget name="stare" position="28,340" size="504,60" font="Regular;26" foregroundColor="#00FFD080" backgroundColor="#0010162A" valign="center" />
	<eLabel position="28,414" size="504,2" backgroundColor="#00374460" />
	<widget name="tipuri" position="28,446" size="504,80" font="Regular;32" foregroundColor="#00FFFFFF" backgroundColor="#0010162A" valign="center" />
	<widget name="video" position="28,530" size="504,124" font="Regular;26" foregroundColor="#00C9D2E3" backgroundColor="#0010162A" valign="center" />
	<eLabel position="28,680" size="504,2" backgroundColor="#00374460" />
	<widget name="acces" position="28,702" size="504,90" font="Regular;30" foregroundColor="#00FFFFFF" backgroundColor="#0010162A" valign="center" />
	<widget name="nou" position="28,794" size="504,66" font="Regular;30" foregroundColor="#0060D394" backgroundColor="#0010162A" valign="center" />
	<widget name="date" position="28,870" size="504,116" font="Regular;25" foregroundColor="#00C9D2E3" backgroundColor="#0010162A" valign="center" />
</screen>"""

CHEI = ("titlu", "text_nivel", "text_calitate", "stare", "tipuri", "video", "acces", "nou", "date")


def texte_panou(semnal, numarare, gata=False):
	"""Publish meter values independently of localized text. None means pending,
	False is an explicit tune failure. The completed scan has no live signal."""
	t = dict.fromkeys(CHEI, "")
	t["titlu"] = _("Canale găsite") if gata else _("Transponderul de acum")
	t["nivel"] = t["calitate"] = None
	t["semnal"] = ""
	if not gata:
		if semnal is None:
			t["semnal"] = _("Semnal: se acordă...")
			t["stare"] = _("Se acordează") + "..."
		elif not semnal[2]:
			t["stare"] = t["semnal"] = _("Fără semnal")
		else:
			t["nivel"], t["calitate"] = semnal[:2]
			t["semnal"] = _("Semnal %d%% · Calitate %d%%") % semnal[:2]
	# Show the AV distribution in the summary instead of stale tuner readings.
	n = numarare or {"tv": 0, "radio": 0, "date": 0, "liber": 0, "codat": 0, "nou": None}
	if gata:
		total = n["tv"] + n["radio"]
		tv = round(100 * n["tv"] / total) if total else 0
		meters = ((_("TV"), tv), (_("Radio"), 100 - tv if total else 0))
	else:
		meters = ((_("Semnal"), t["nivel"]), (_("Calitate"), t["calitate"]))
	for key, (label, value) in zip(("nivel", "calitate"), meters):
		t["text_" + key] = label if value is None else "%s  %d%%" % (label, value)
		t["bara_" + key] = value or 0
	if n:
		t["tipuri"] = _("TV %d · Radio %d") % (n.get("tv", 0), n.get("radio", 0))
		try:
			from Components.HdsCautareTv import text_codecuri
			t["video"] = text_codecuri(n, scurt=True, randuri=True)
		except ImportError:
			pass
		t["acces"] = _("Liber %d · Codat %d") % (n["liber"], n["codat"])
		if n.get("nou") is not None:
			t["nou"] = _("Noi: %d") % n["nou"]
		if n.get("date"):
			t["date"] = _("Servicii de date (ascunse din listă): %d") % n["date"]
	return t


class HdsPanouCautare(Screen):
	def __init__(self, session):
		from Components.ProgressBar import ProgressBar
		self.skin = scaledSkin(SKIN, 1920)
		Screen.__init__(self, session)
		self.skinName = "HdsPanouCautare"
		for k in CHEI:
			self[k] = Label("")
		for k in ("bara_nivel", "bara_calitate"):
			self[k] = ProgressBar()

	def pune(self, texte):
		for k in CHEI:
			text = texte.get(k, "")
			if self[k].getText() != text:
				self[k].setText(text)
		for k in ("bara_nivel", "bara_calitate"):
			if self[k].getValue() != texte[k]:
				self[k].setValue(texte[k])
