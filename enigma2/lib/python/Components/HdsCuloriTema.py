# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Public color contract in text, available only when the required module is missing."""
import importlib.util
import sys

NUME_MODUL = "Components.j00zekModHex2strColor"


def Hex2strColor(rgb):
	from Tools.Hex2strColor import Hex2strColor as culoare
	return culoare(int(rgb) & 0xffffffff)


def OLD_Hex2strColor(rgb):
	# Dreambox color code: each hexadecimal digit occupies a sign from '0' to '?'.
	numar = int(rgb) & 0xffffffff
	return "\\c" + "".join(chr(48 + ((numar >> bit) & 15)) for bit in range(28, -1, -4))


def paleta():
	# RGB names and values are part of the public help contract.
	culori = (("Y", 0xffcc00), ("O", 0xffcc00), ("R", 0xff3333), ("G", 0x66ff33),
		("B", 0x33ccff), ("Gray", 0xe6e6e6), ("VeryGood", 0x009900), ("Good", 0x99ff33),
		("Moderate", 0xffff00), ("satisfactory", 0xff6600), ("Bad", 0xff0000), ("VeryBad", 0x990000))
	return {nume: Hex2strColor(rgb) for nume, rgb in culori}


class _Modul:
	@staticmethod
	def find_spec(fullname, path=None, target=None):
		if fullname == NUME_MODUL:
			return importlib.util.spec_from_loader(fullname, _Modul())
		return None


	@staticmethod
	def create_module(spec):
		return None

	@staticmethod
	def exec_module(module):
		module.Hex2strColor = Hex2strColor
		module.OLD_Hex2strColor = OLD_Hex2strColor
		module.clr = paleta()


def instaleaza():
	if not any(isinstance(f, _Modul) for f in sys.meta_path):
		# PathFinder and other loaders have the first chance to find the actual package.
		sys.meta_path.append(_Modul())
