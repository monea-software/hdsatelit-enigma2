# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Headless runtime smoke, before eMain or receiver devices are initialized."""
import os
from pathlib import Path
import xml.etree.ElementTree as ET


def run():
	import enigma
	import eBaseImpl
	import eConsoleImpl
	enigma.eTimer = eBaseImpl.eTimer
	enigma.eSocketNotifier = eBaseImpl.eSocketNotifier
	enigma.eConsoleAppContainer = eConsoleImpl.eConsoleAppContainer
	from Components import HdsPazaModel, HdsCopieSetari, HdsVideoContinut
	root = Path(os.environ["HDS_SMOKE_ROOT"])
	for name in ("eLabel", "eTimer", "eSubtitleWidget", "eServiceCenter"):
		assert hasattr(enigma, name), name
	assert enigma.eSubtitleWidget.getWebText(None) == ""
	assert not HdsPazaModel.reguliValide({})
	assert HdsCopieSetari._normalizat("../outside") is None
	assert HdsVideoContinut.chooseMode([], [], 1080, 1, 25000, lambda mode: ("", "")) is None
	for name, expected in (("menu.xml", "menuxml"), ("setup.xml", "setupxml")):
		path = root / "usr/share/enigma2" / name
		assert ET.parse(path).getroot().tag == expected, name
	return 0
