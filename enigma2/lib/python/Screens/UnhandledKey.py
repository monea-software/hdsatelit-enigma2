# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import ePoint, eSize
from .Screen import Screen
from Components.Label import Label
from Components.Pixmap import Pixmap


class UnhandledKey(Screen):
	"""Sign shown for two seconds when the pressed key does nothing on the current screen (InfoBarGenerics.InfoBarUnhandledKey); it does
	not take focus (it is a session dialog, as before)."""

	def __init__(self, session):
		Screen.__init__(self, session)
		self["UnhandledKeyPixmap"] = Pixmap()
		# HDSatelit: instead of a square without explanation, our themes also write why nothing happened. The label is the panel itself (the background and rounded corners from the theme); a theme that does not have it (foreign themes: only
		# picture) remains as it was.
		self["UnhandledKeyText"] = Label(_("Tastă nefolosită în acest ecran"))
		self.onLayoutFinish.append(self.potrivesteLatimea)

	def potrivesteLatimea(self):
		"""Panel as wide as the text in the chosen language (from 380 to 730 px at 1080p): the label shrinks to its text
		including padding and the window with it, and the right margin remains where the theme placed it. Text longer than
		the theme label remains in the label (nothing goes off-screen)."""
		eticheta = self["UnhandledKeyText"]
		if eticheta.instance is None or self.instance is None:
			return
		if eticheta.skinAttributes is None:
			# theme has no label: nothing extra besides its picture
			eticheta.hide()
			return
		e = eticheta.instance
		latimeTema = e.size().width()
		latime = min(latimeTema, e.calculateSize().width() + 2)
		minus = latimeTema - latime
		if minus <= 0:
			return
		inaltime = e.size().height()
		e.resize(eSize(latime, inaltime))
		fereastra = self.instance
		loc, marime = fereastra.position(), fereastra.size()
		fereastra.move(ePoint(loc.x() + minus, loc.y()))
		fereastra.resize(eSize(marime.width() - minus, marime.height()))
