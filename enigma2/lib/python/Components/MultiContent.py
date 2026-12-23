from enigma import eListboxPythonMultiContent, RT_HALIGN_LEFT, RT_VALIGN_TOP
from gettext import gettext as _

def MultiContentTemplateColor(n): return 0xff000000 | n

def _i(valoare):
	"""a division in Python 3 gives a float; the list requires integers."""
	return int(valoare) if isinstance(valoare, float) else valoare

def _c(culoare):
	"""A color given as text ("#00ff0000" or a theme color name), as other images receive it, becomes the number
	required by list drawing; numbers and None remain as they are. A color the theme doesn't know: None (list color)."""
	if not isinstance(culoare, str):
		return culoare
	if len(culoare) in (7, 9) and culoare.startswith('#'):
		try:
			valoare = int(culoare[1:], 16)
			if 0 <= valoare <= 0x7fffffff:
				# The list already requires the ARGB number, without a temporary gRGB for each cell.
				return valoare
		except ValueError:
			pass
	try:
		from skin import parseColor
		return parseColor(culoare).argb()
	except Exception as e:
		print("[MultiContent] culoarea %r nu se poate citi: %s" % (culoare, e))
		return None

# cornerRadius, cornerEdges, textBColor, textBWidth: given by themes and external plugins; image drawing doesn't know them yet, they
# are received and set aside, and the tuple sent to the list is the same as without them.
def MultiContentEntryText(pos = (0, 0), size = (0, 0), font = 0, flags = RT_HALIGN_LEFT | RT_VALIGN_TOP, text = "", color = None, color_sel = None, backcolor = None, backcolor_sel = None, border_width = None, border_color = None, cornerRadius = None, cornerEdges = None, textBColor = None, textBWidth = None):
	x, y, w, h = pos[0], pos[1], size[0], size[1]
	if not (x.__class__ is y.__class__ is w.__class__ is h.__class__ is int):
		x, y, w, h = _i(x), _i(y), _i(w), _i(h)
	# VIT2112A: every cell of every list goes through here; whole numbers and missing colors need no conversion call
	if color is not None and color.__class__ is not int:
		color = _c(color)
	if color_sel is not None and color_sel.__class__ is not int:
		color_sel = _c(color_sel)
	if backcolor is not None and backcolor.__class__ is not int:
		backcolor = _c(backcolor)
	if backcolor_sel is not None and backcolor_sel.__class__ is not int:
		backcolor_sel = _c(backcolor_sel)
	if border_color is not None and border_color.__class__ is not int:
		border_color = _c(border_color)
	return (eListboxPythonMultiContent.TYPE_TEXT, x, y, w, h, font, flags, text, color, color_sel, backcolor, backcolor_sel, border_width, border_color)

# scale_flags is the name required by plugins for the same list image flags.
def MultiContentEntryPixmap(pos = (0, 0), size = (0, 0), png = None, backcolor = None, backcolor_sel = None, flags = 0, scale_flags = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PIXMAP, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), png, _c(backcolor), _c(backcolor_sel), flags if scale_flags is None else flags | scale_flags)

def MultiContentEntryPixmapAlphaTest(pos = (0, 0), size = (0, 0), png = None, backcolor = None, backcolor_sel = None, flags = 0, scale_flags = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), png, _c(backcolor), _c(backcolor_sel), flags if scale_flags is None else flags | scale_flags)

def MultiContentEntryPixmapAlphaBlend(pos = (0, 0), size = (0, 0), png = None, backcolor = None, backcolor_sel = None, flags = 0, scale_flags = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PIXMAP_ALPHABLEND, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), png, _c(backcolor), _c(backcolor_sel), flags if scale_flags is None else flags | scale_flags)

def MultiContentEntryRectangle(pos = (0, 0), size = (0, 0), backgroundColor = None, backgroundColorSelected = None, borderWidth = None, borderColor = None, borderColorSelected = None, cornerRadius = 0, cornerEdges = 15):
	"""A solid rectangle with a border: an empty text. Rounded corners are not drawn."""
	x, y, w, h = pos[0], pos[1], size[0], size[1]
	if not (x.__class__ is y.__class__ is w.__class__ is h.__class__ is int):
		x, y, w, h = _i(x), _i(y), _i(w), _i(h)
	if backgroundColor is not None and backgroundColor.__class__ is not int:
		backgroundColor = _c(backgroundColor)
	if backgroundColorSelected is not None and backgroundColorSelected.__class__ is not int:
		backgroundColorSelected = _c(backgroundColorSelected)
	if borderColor is not None and borderColor.__class__ is not int:
		borderColor = _c(borderColor)
	return (eListboxPythonMultiContent.TYPE_TEXT, x, y, w, h, 0, RT_HALIGN_LEFT | RT_VALIGN_TOP, "", None, None, backgroundColor, backgroundColorSelected, borderWidth, borderColor)

# Progress bar in the list. Arguments, in order, and the tuple are OE-Alliance, i.e., what list drawing reads
# (lib/gui/elistboxcontent.cpp, TYPE_PROGRESS): x, y, width, height, percentage, border, then foreColor,
# foreColorSelected, backColor, backColorSelected. Without foreColorSelected, plugins that provide it crashed at every
# row (TypeError), and colors given by name ended up in the neighbor's place. borderColor, borderColorSelected,
# gradient colors, and corners are given by plugins written for other images: received and set aside, like text.
def MultiContentEntryProgress(pos = (0, 0), size = (0, 0), percent = None, borderWidth = None, foreColor = None, foreColorSelected = None, backColor = None, backColorSelected = None, borderColor = None, borderColorSelected = None, startColor = None, midColor = None, endColor = None, startColorSelected = None, midColorSelected = None, endColorSelected = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PROGRESS, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), _i(percent), _i(borderWidth), _c(foreColor), _c(foreColorSelected), _c(backColor), _c(backColorSelected))

# Progress bar filled with an image (TYPE_PROGRESS_PIXMAP), as in OE-Alliance: after percentage comes the image, then as above.
def MultiContentEntryProgressPixmap(pos = (0, 0), size = (0, 0), percent = None, pixmap = None, borderWidth = None, foreColor = None, foreColorSelected = None, backColor = None, backColorSelected = None, borderColor = None, borderColorSelected = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PROGRESS_PIXMAP, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), _i(percent), pixmap, _i(borderWidth), _c(foreColor), _c(foreColorSelected), _c(backColor), _c(backColorSelected))


def _gradientNumber(value):
	value = _i(value)
	if not isinstance(value, int):
		raise TypeError(_("Degradeul listei cere numere întregi."))
	if not -1000000 <= value <= 1000000:
		raise ValueError(_("Valoarea pentru degradeul listei este în afara limitelor."))
	return value


def _gradientEntry(kind, pos, size, direction, colors, fullSize, cornerRadius, cornerEdges):
	# Contract HDS: x,y,w,h,direction, normal[3], selected[3], fullSize,radius,edges.
	x, y = pos
	width, height = size
	x, y, width, height, direction, fullSize, cornerRadius, cornerEdges = (
		_gradientNumber(v) for v in (x, y, width, height, direction, fullSize, cornerRadius, cornerEdges))
	if direction not in (0, 1, 2) or fullSize < 0 or cornerRadius < 0 or not 0 <= cornerEdges <= 15:
		raise ValueError(_("Geometria degradeului listei nu este validă."))
	colors = tuple(_c(c) for c in colors)
	for color in colors:
		if color is not None and (not isinstance(color, int) or not -0x80000000 <= color <= 0xffffffff):
			raise ValueError(_("Culoarea degradeului listei nu este validă."))
	native = getattr(eListboxPythonMultiContent, kind, None)
	if native is None:
		# Old binaries only: flat rectangle, without gradient, alpha blending or rounded corners.
		if not direction or width <= 0 or height <= 0:
			return MultiContentEntryRectangle((x, y), (0, 0))
		return MultiContentEntryRectangle((x, y), (width, height), colors[0],
			colors[3] if colors[3] is not None else colors[0])
	return (native, x, y, width, height, direction) + colors + (fullSize, cornerRadius, cornerEdges)


def MultiContentEntryLinearGradient(pos=(0, 0), size=(0, 0), direction=1, startColor=None, midColor=None, endColor=None, startColorSelected=None, midColorSelected=None, endColorSelected=None, fullSize=0, cornerRadius=0, cornerEdges=15):
	"""Native linear gradient. None selected stops inherit normal stops; missing middle means two colors.

	fullSize=0 spans the entry; a positive length keeps the color interval independent of clipping.
	Direction 0 and nonpositive sizes draw nothing. Old binaries use an explicitly flat rectangle.
	Colors replace destination ARGB; rounded corners select pixel centres. Positions beyond fullSize saturate at the end color.
	"""
	return _gradientEntry("TYPE_LINEAR_GRADIENT", pos, size, direction,
		(startColor, midColor, endColor, startColorSelected, midColorSelected, endColorSelected),
		fullSize, cornerRadius, cornerEdges)


def MultiContentEntryLinearGradientAlphaBlend(pos=(0, 0), size=(0, 0), direction=1, startColor=None, midColor=None, endColor=None, startColorSelected=None, midColorSelected=None, endColorSelected=None, fullSize=0, cornerRadius=0, cornerEdges=15):
	"""Same tuple contract, composited over the existing background (ARGB transparency, 0=opaque).

	Rounded edges are antialiased. Old binaries fall back to a flat rectangle without alpha blending.
	"""
	return _gradientEntry("TYPE_LINEAR_GRADIENT_ALPHABLEND", pos, size, direction,
		(startColor, midColor, endColor, startColorSelected, midColorSelected, endColorSelected),
		fullSize, cornerRadius, cornerEdges)
