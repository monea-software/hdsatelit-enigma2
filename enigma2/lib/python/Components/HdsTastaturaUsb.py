# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTastaturaUsb.py: keyboard plugged directly into the receiver (USB, wireless keyboard receiver, Bluetooth).
# lib/driver/rcinput.cpp recognizes it by name ("keyboard") or by keys (A, Z and Space) and does not take it exclusively,
# so letters and numbers arrive as text through the console (/dev/tty0, with console keymap) where it is written:
# settings screens (ConfigList), searches, text box and on-screen keyboard (kmAscii). Keys not on the remote
# control get their meaning from the remote control in eRCMapper (lib/driver/rcmapper.cpp, keyboardDefault),
# and keys that are also on the remote (arrows, numbers, volume, Mute...) work as from the remote. The layout below
# (LAYOUT) is the same as the C++ table (tests/test_mouse_usb.py compares them).
#
# The on-screen keyboard (Screens/VirtualKeyBoard.py) no longer shows its keys when opened from the keyboard or when typing
# into it with the keyboard: only the text field remains (Enter = done, Esc = cancel, Backspace = delete). A remote control
# arrow brings the keys back. Enter on a text field in settings no longer opens the on-screen keyboard: text is
# written directly into the field (Components/ConfigList.py).

# Linux codes (linux/input.h)
KEY_ESC, KEY_BACKSPACE, KEY_ENTER, KEY_SPACE, KEY_KPENTER, KEY_COMPOSE = 1, 14, 28, 57, 96, 127
KEY_F1, KEY_F2, KEY_F3, KEY_F4, KEY_F5, KEY_F6, KEY_F7 = 59, 60, 61, 62, 63, 64, 65
KEY_KPMINUS, KEY_KPPLUS = 74, 78
KEY_KP = {82: 11, 79: 2, 80: 3, 81: 4, 75: 5, 76: 6, 77: 7, 71: 8, 72: 9, 73: 10}   # KP0..KP9 -> KEY_0..KEY_9
KEY_OK, KEY_EXIT, KEY_MENU, KEY_INFO, KEY_EPG = 352, 174, 139, 358, 365
KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE = 398, 399, 400, 401
KEY_VOLUMEUP, KEY_VOLUMEDOWN = 115, 114

# (keyboard key, remote key; when typing text, remote key or None = keyboard key remains)
ASEZARE = (
	(KEY_ENTER, KEY_OK, KEY_OK),
	(KEY_KPENTER, KEY_OK, KEY_OK),
	(KEY_ESC, KEY_EXIT, KEY_EXIT),
	(KEY_BACKSPACE, KEY_EXIT, None),        # when typing text, Backspace deletes
	(KEY_SPACE, KEY_OK, None),              # when typing text, Space is a space
	(KEY_F1, KEY_RED, KEY_RED),
	(KEY_F2, KEY_GREEN, KEY_GREEN),
	(KEY_F3, KEY_YELLOW, KEY_YELLOW),
	(KEY_F4, KEY_BLUE, KEY_BLUE),
	(KEY_F5, KEY_MENU, KEY_MENU),
	(KEY_COMPOSE, KEY_MENU, KEY_MENU),      # menu key next to the right Ctrl
	(KEY_F6, KEY_INFO, KEY_INFO),
	(KEY_F7, KEY_EPG, KEY_EPG),
	(KEY_KPPLUS, KEY_VOLUMEUP, None),
	(KEY_KPMINUS, KEY_VOLUMEDOWN, None),
) + tuple((kp, cifra, None) for kp, cifra in sorted(KEY_KP.items()))


def sens(cod, scrieText=False):
	"""Remote key for a keyboard key not on the remote (or None), like keyboardDefault in C++."""
	for tasta, telecomanda, laText in ASEZARE:
		if tasta == cod:
			return laText if scrieText else telecomanda
	return None


def dinTastatura():
	"""Last key pressed (or last character) came from a keyboard (eRCMapper.lastKeyFromKeyboard). False
	for remote, panel, web page, mouse and with an older enigma2 binary."""
	try:
		from enigma import eRCMapper
		m = eRCMapper.getInstance()
		return bool(m is not None and hasattr(m, "lastKeyFromKeyboard") and m.lastKeyFromKeyboard())
	except Exception:
		return False
