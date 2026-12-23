# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Standard names of screen elements, expected by entire foreign skins (OEA8, 0.7.4).

A skin written for other Enigma2 images places elements with names that the screen creates in Python (e.g., <widget
name="chosenletter"> in MovieSelection, <widget name="icon" pixmaps="..."> in MessageBox). When our screen does not have the
name, the skin element is not drawn and the log writes "component ... not found". These names are placed here, with the
same type of component (Label, Pixmap, MultiPixmap, StaticText), ONLY when a skin other than HD Satelit is chosen and ONLY if the
screen does not already have the name: under our skins nothing changes (not even "skin is missing element" in the log).
"""


def temaStraina():
	"""True when the interface started with a skin other than HD Satelit (skin.altSkinActiv)."""
	try:
		import skin
		return bool(skin.altSkinActiv())
	except Exception:
		return False


def adauga(ecran, nume, fabrica, ascuns=False):
	"""screen[name] = factory(), under a foreign skin, if the screen does not have the name; returns the placed component or None."""
	if not temaStraina() or nume in ecran:
		return None
	try:
		componenta = fabrica()
	except Exception as e:
		print("[HdsNumeStandard] %s: %s" % (nume, e))
		return None
	ecran[nume] = componenta
	if ascuns:
		try:
			componenta.hide()
		except Exception:
			pass
	return componenta
