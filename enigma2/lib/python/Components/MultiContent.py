from enigma import eListboxPythonMultiContent, RT_HALIGN_LEFT, RT_VALIGN_TOP
from gettext import gettext as _

def MultiContentTemplateColor(n): return 0xff000000 | n

def _i(valoare):
	"""o impartire in Python 3 da numar cu virgula; lista cere intregi"""
	return int(valoare) if isinstance(valoare, float) else valoare

def _c(culoare):
	"""O culoare data ca text ("#00ff0000" sau numele unei culori din tema), cum o primesc si alte imagini, devine numarul
	cerut de desenarea listei; numerele si None raman cum sunt. O culoare pe care tema n-o stie: None (culoarea listei)."""
	if not isinstance(culoare, str):
		return culoare
	if len(culoare) in (7, 9) and culoare.startswith('#'):
		try:
			valoare = int(culoare[1:], 16)
			if 0 <= valoare <= 0x7fffffff:
				# Lista cere deja numarul ARGB, fara un gRGB temporar pentru fiecare celula.
				return valoare
		except ValueError:
			pass
	try:
		from skin import parseColor
		return parseColor(culoare).argb()
	except Exception as e:
		print("[MultiContent] culoarea %r nu se poate citi: %s" % (culoare, e))
		return None

# cornerRadius, cornerEdges, textBColor, textBWidth: le dau temele si pluginurile externe; desenarea din imagine nu le stie
# inca, sunt primite si lasate deoparte, iar tuplul trimis listei e acelasi ca fara ele
def MultiContentEntryText(pos = (0, 0), size = (0, 0), font = 0, flags = RT_HALIGN_LEFT | RT_VALIGN_TOP, text = "", color = None, color_sel = None, backcolor = None, backcolor_sel = None, border_width = None, border_color = None, cornerRadius = None, cornerEdges = None, textBColor = None, textBWidth = None):
	return (eListboxPythonMultiContent.TYPE_TEXT, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), font, flags, text, _c(color), _c(color_sel), _c(backcolor), _c(backcolor_sel), border_width, _c(border_color))

# scale_flags este numele cerut de pluginuri pentru aceleasi fanioane ale pozelor din lista.
def MultiContentEntryPixmap(pos = (0, 0), size = (0, 0), png = None, backcolor = None, backcolor_sel = None, flags = 0, scale_flags = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PIXMAP, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), png, _c(backcolor), _c(backcolor_sel), flags if scale_flags is None else flags | scale_flags)

def MultiContentEntryPixmapAlphaTest(pos = (0, 0), size = (0, 0), png = None, backcolor = None, backcolor_sel = None, flags = 0, scale_flags = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), png, _c(backcolor), _c(backcolor_sel), flags if scale_flags is None else flags | scale_flags)

def MultiContentEntryPixmapAlphaBlend(pos = (0, 0), size = (0, 0), png = None, backcolor = None, backcolor_sel = None, flags = 0, scale_flags = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PIXMAP_ALPHABLEND, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), png, _c(backcolor), _c(backcolor_sel), flags if scale_flags is None else flags | scale_flags)

def MultiContentEntryRectangle(pos = (0, 0), size = (0, 0), backgroundColor = None, backgroundColorSelected = None, borderWidth = None, borderColor = None, borderColorSelected = None, cornerRadius = 0, cornerEdges = 15):
	"""Un dreptunghi plin, cu chenar: un text gol. Colturile rotunjite nu se deseneaza."""
	return (eListboxPythonMultiContent.TYPE_TEXT, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), 0, RT_HALIGN_LEFT | RT_VALIGN_TOP, "", None, None, _c(backgroundColor), _c(backgroundColorSelected), borderWidth, _c(borderColor))

# Bara de progres din lista. Argumentele, in ordine, si tuplul sunt ale OE-Alliance, adica ce citeste desenarea listei
# (lib/gui/elistboxcontent.cpp, TYPE_PROGRESS): x, y, latimea, inaltimea, procentul, chenarul, apoi foreColor,
# foreColorSelected, backColor, backColorSelected. Fara foreColorSelected, pluginurile care il dau cadeau la fiecare rand
# (TypeError), iar culorile date dupa nume ajungeau pe locul vecinului. borderColor, borderColorSelected, culorile
# degradeului si colturile le dau pluginurile scrise pentru alte imagini: primite si lasate deoparte, ca la text.
def MultiContentEntryProgress(pos = (0, 0), size = (0, 0), percent = None, borderWidth = None, foreColor = None, foreColorSelected = None, backColor = None, backColorSelected = None, borderColor = None, borderColorSelected = None, startColor = None, midColor = None, endColor = None, startColorSelected = None, midColorSelected = None, endColorSelected = None, cornerRadius = None, cornerEdges = None):
	return (eListboxPythonMultiContent.TYPE_PROGRESS, _i(pos[0]), _i(pos[1]), _i(size[0]), _i(size[1]), _i(percent), _i(borderWidth), _c(foreColor), _c(foreColorSelected), _c(backColor), _c(backColorSelected))

# Bara de progres umpluta cu o poza (TYPE_PROGRESS_PIXMAP), ca in OE-Alliance: dupa procent vine poza, apoi ca mai sus.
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
