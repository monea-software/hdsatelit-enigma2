# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The menus of the image without the rows that cannot work in an Android application (plugin-proba/ascunse.json, "menu": entryID: why). The row stays in menu.xml and
asks for something the application does not have, as the rows of the image do for a fan or a display (requires=): so it is hidden by the image itself in the menus, in
"Search in menu", in the lists of the keys and in the web interface.
  from meniu import ascunde;  new = ascunde(bytes of menu.xml)"""
import json
import os
import re

ASCUNSE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin-proba", "ascunse.json")
LIPSA = "HdsReceptor"		# SystemInfo never has it here


def ascunde(xml, spune=print):
	with open(ASCUNSE, encoding="utf-8") as f:
		randuri = json.load(f)["menu"]
	t, fara = xml.decode("utf-8"), []
	for r in randuri:
		def cere(m):
			e = re.sub(r'\srequires="[^"]*"', "", m.group(0))
			return re.sub(r"^<(item|menu)\b", r'<\1 requires="%s"' % LIPSA, e)
		t, n = re.subn(r'<(?:item|menu)\b[^>]*\bentryID="%s"[^>]*>' % re.escape(r), cere, t)
		if not n:
			fara.append(r)
	spune("menu: %d rows hidden%s" % (len(randuri) - len(fara), "; not in this image: " + ", ".join(fara) if fara else ""))
	return t.encode("utf-8")
