# Modificat de moneasoftware.com si hdsatelit.com, 2026
# Facut dupa enigma2 OE-Alliance, lib/python/Components/SkinIcon.py (clasa SkinIcon si loadSkinIcon); GNU General
# Public License, versiunea 2. Ale noastre: nativ, culoare, pictograma, fontPictograme si rezerva skin_default.
"""List icons drawn in Python, as in OE-Alliance (same import path, Components.SkinIcon).

A skin that requests icons from its font (or from the image's enigma2icons) writes in <parameters>:
  <parameter name="FileListNativeIcons" value="1"/> (ChoiceList: ChoiceListNative, keyboard: VirtualKeyboardNative) <parameter
  name="FileListIcon_movie" value="59765,accent,accent"/> (code, color, color on the selected row; optional colors) and
<alias name="FileListIcons" font="enigma2icons" size="31"/> for the font. Without these parameters (our skins and old ones)
the lists draw the previous pictures, unchanged.
"""
from enigma import RT_HALIGN_CENTER, RT_VALIGN_CENTER

from Components.MultiContent import MultiContentEntryText
from Tools.Directories import SCOPE_CURRENT_SKIN, resolveFilename, fileExists

try:
	from enigma import RT_BLEND
except ImportError:
	RT_BLEND = 0


def _parametri():
	try:
		from skin import parameters
		return parameters
	except ImportError:
		return {}


def nativ(cheie):
	"""True when the skin requests drawing from the font: `cheie` = ChoiceListNative, FileListNativeIcons, MovieListNativeIcons,
	VirtualKeyboardNative"""
	valoare = _parametri().get(cheie, 0)
	return isinstance(valoare, int) and valoare != 0


def culoare(valoare):
	"""a color from parameters: a number (#.. or 0x..) remains; a name is searched in the skin colors; otherwise None (list
	color). Alpha FF would be read by the list as "template color", so it is removed (as _skinColor from FileList)."""
	if valoare is None:
		return None
	if isinstance(valoare, str):
		try:
			import skin
			c = skin.colorNames.get(valoare)
			valoare = c.argb() if c is not None else None
		except Exception:
			valoare = None
		if valoare is None:
			return None
	if not isinstance(valoare, int):
		return None
	return valoare & 0xFFFFFF if (valoare >> 24) & 0xFF == 0xFF else valoare


def codBun(cod):
	return isinstance(cod, int) and 0 < cod <= 0x10FFFF and not 0xD800 <= cod <= 0xDFFF


class SkinIcon:
	"""A list icon from a font; skins that do not request it receive the pictures further."""

	def __init__(self, codepoint, color=None, selectedColor=None):
		self.text = chr(codepoint)
		self.color = culoare(color)
		self.selectedColor = culoare(selectedColor) if selectedColor is not None else self.color

	def entry(self, pos, size, font):
		return MultiContentEntryText(pos=pos, size=size, font=font, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER | RT_BLEND,
			text=self.text, color=self.color, color_sel=self.selectedColor)


def pictograma(componenta, nume, cheieNativ=None):
	"""SkinIcon for <component>Icon_<name> when the skin requests drawing from the font (<component>NativeIcons, or `cheieNativ`);
	otherwise None"""
	if not nativ(cheieNativ or componenta + "NativeIcons"):
		return None
	valoare = _parametri().get("%sIcon_%s" % (componenta, nume))
	valori = valoare if isinstance(valoare, (tuple, list)) else (valoare,)
	if 1 <= len(valori) <= 3 and codBun(valori[0]):
		return SkinIcon(*valori)
	return None


def loadSkinIcon(component, name, filename):
	"""as in OE-Alliance: SkinIcon when the skin requests it, otherwise picture `filename` (path relative to the skin folder, like
	"icons/folder.png"; for us also under skin_default/); None when it is not even a picture"""
	icon = pictograma(component, name)
	if icon is not None:
		return icon
	for cale in (filename, "skin_default/" + filename):
		fisier = resolveFilename(SCOPE_CURRENT_SKIN, cale)
		if fileExists(fisier):
			try:
				from Tools.LoadPixmap import LoadPixmap
				return LoadPixmap(fisier, cached=True)
			except Exception:
				return None
	return None


def fontPictograme(alias, marime, maxim=None):
	"""gFont for icons: <alias name=`alias`> of the skin (font and size), otherwise enigma2icons at `marime`; at most `maxim`
	(the box in which it is drawn). The letter size chosen by the user (FontSetup) applies the same as for the list text."""
	from skin import getListFont
	try:
		from skin import fonts
		a = fonts.get(alias)
		familie, m = (a[0] or "enigma2icons", int(a[1]) or marime) if a else ("enigma2icons", marime)
	except Exception:
		familie, m = "enigma2icons", marime
	if maxim:
		m = min(m, maxim)
	return getListFont("", (familie, max(1, int(m))))[0]
