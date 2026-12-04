# Modificat de moneasoftware.com si hdsatelit.com, 2026
from enigma import eRCInput, getPrevAsciiCode
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ActionMap import NumberActionMap
from Components.Label import Label
from Components.Input import Input
from Tools.BoundFunction import boundFunction
from time import time

class InputBox(Screen):
	def __init__(self, session, title = "", windowTitle = _("Input"), useableChars = None, **kwargs):
		Screen.__init__(self, session)

		self["text"] = Label(title)
		self["input"] = Input(**kwargs)
		from Components.HdsAsistentaControl import campSecret
		self.hdsCampSecret = bool(self["input"].type == Input.PIN or campSecret(eticheta=title + " " + windowTitle))
		self["input"].hdsSecret = self.hdsCampSecret
		self["input"].hdsSession = session
		self.onShown.append(boundFunction(self.setTitle, windowTitle))
		if useableChars is not None:
			self["input"].setUseableChars(useableChars)

		self["actions"] = NumberActionMap(["WizardActions", "InputBoxActions", "InputAsciiActions", "KeyboardInputActions"], 
		{
			"gotAsciiCode": self.gotAsciiCode,
			"ok": self.go,
			"back": self.cancel,
			"left": self.keyLeft,
			"right": self.keyRight,
			"home": self.keyHome,
			"end": self.keyEnd,
			"deleteForward": self.keyDelete,
			"deleteBackward": self.keyBackspace,
			"tab": self.keyTab,
			"toggleOverwrite": self.keyInsert,
			"1": self.keyNumberGlobal,
			"2": self.keyNumberGlobal,
			"3": self.keyNumberGlobal,
			"4": self.keyNumberGlobal,
			"5": self.keyNumberGlobal,
			"6": self.keyNumberGlobal,
			"7": self.keyNumberGlobal,
			"8": self.keyNumberGlobal,
			"9": self.keyNumberGlobal,
			"0": self.keyNumberGlobal
		}, -1)

		if self["input"].type == Input.TEXT:
			self.onExecBegin.append(self.setKeyboardModeAscii)
			# HDSatelit: tasta TEXT deschide tastatura de pe ecran cu textul de acum (OK ramane confirmarea casetei);
			# scrierea cu cifrele, ca la SMS, ramane
			from Components.ActionMap import ActionMap
			self["VirtualKB"] = ActionMap(["VirtualKeyboardActions"], {"showVirtualKeyboard": self.keyText}, -2)
		else:
			self.onExecBegin.append(self.setKeyboardModeNone)

	def gotAsciiCode(self):
		self["input"].handleAscii(getPrevAsciiCode())

	def keyText(self):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		self.session.openWithCallback(self._dinTastatura, VirtualKeyBoard, title=self["text"].getText(),
			text=self["input"].getText(), hdsSecret=self.hdsCampSecret)

	def _dinTastatura(self, text=None):
		if text is not None:
			self["input"].setText(text)
			try:
				self["input"].end()
			except Exception:
				pass

	def keyLeft(self):
		self["input"].left()

	def keyRight(self):
		self["input"].right()

	def keyNumberGlobal(self, number):
		self["input"].number(number)

	def keyDelete(self):
		self["input"].delete()

	def go(self):
		self.close(self["input"].getText())

	def cancel(self):
		self.close(None)

	def keyHome(self):
		self["input"].home()

	def keyEnd(self):
		self["input"].end()

	def keyBackspace(self):
		self["input"].deleteBackward()

	def keyTab(self):
		self["input"].tab()

	def keyInsert(self):
		self["input"].toggleOverwrite()

class PinInput(InputBox):
	def __init__(self, session, service = "", triesEntry = None, pinList = [], *args, **kwargs):
		InputBox.__init__(self, session = session, text="    ", maxSize=True, type=Input.PIN, *args, **kwargs)
		
		self.waitTime = 15
		
		self.triesEntry = triesEntry
		
		self.pinList = pinList
		self["service"] = Label(service)
		
		if self.getTries() == 0:
			if (self.triesEntry.time.value + (self.waitTime * 60)) > time():
				remaining = (self.triesEntry.time.value + (self.waitTime * 60)) - time()
				remainingMinutes = int(remaining // 60)
				remainingSeconds = int(remaining % 60)
				self.onFirstExecBegin.append(boundFunction(self.session.openWithCallback, self.closePinCancel, MessageBox, _("You have to wait %s!") % (str(remainingMinutes) + " " + _("minutes") + ", " + str(remainingSeconds) + " " + _("seconds")), MessageBox.TYPE_ERROR))
			else:
				self.setTries(3)

		self["tries"] = Label("")
		self.onShown.append(self.showTries)
		self._hdsCasute()

	def _hdsCasute(self):
		"""THM0212A: cu tema Simplu PIN-ul se scrie in patru casute (macheta 10-tastatura-pin; skin_simplu.xml le pune in
		locul campului): fiecare casuta arata cifra ei, vizibila ca in campul de pana acum, iar cea in care se scrie are
		chenarul de accent. Casutele sunt marcate ca secrete (hdsSecret), ca si campul, deci asistenta nu le vede cifrele.
		Alt numar de cifre decat patru sau alta tema: campul de pana acum, neschimbat."""
		self.hdsCasute = False
		try:
			from Components.HdsTemaTv import esteSimplu
			if not esteSimplu() or len(self["input"].Text) != 4:
				return
		except Exception:
			return
		self.hdsCasute = True
		for i in range(4):
			casuta = Label("")
			casuta.hdsSecret = True
			self["casuta%d" % i] = casuta
		camp = self["input"]
		actualizeaza = camp.update

		def update():
			actualizeaza()
			self._hdsUmpleCasute()
		camp.update = update
		self.onLayoutFinish.append(self._hdsArataCasute)

	def _hdsArataCasute(self):
		if self["casuta0"].instance is None:
			# skinul nu are casutele (alta tema peste Simplu): campul ramane
			return
		self["input"].hide()
		self._hdsUmpleCasute()

	def _hdsUmpleCasute(self):
		if not getattr(self, "hdsCasute", False) or self["casuta0"].instance is None:
			return
		camp = self["input"]
		text = camp.Text
		try:
			from enigma import getDesktop
			grosime = max(1, int(round(2 * getDesktop(0).size().height() / 1080.0)))
		except Exception:
			grosime = 2
		for i in range(4):
			casuta = self["casuta%d" % i]
			cifra = text[i] if i < len(text) else " "
			casuta.setText("" if cifra == " " else cifra)
			if casuta.instance is not None:
				casuta.instance.setWidgetBorderWidth(grosime if i == camp.currPos else 0)

	def gotAsciiCode(self):
		if self["input"].currPos == len(self["input"]) - 1:
			InputBox.gotAsciiCode(self)
			self.go()
		else:
			InputBox.gotAsciiCode(self)

	def keyNumberGlobal(self, number):
		if self["input"].currPos == len(self["input"]) - 1:
			InputBox.keyNumberGlobal(self, number)
			self.go()
		else:
			InputBox.keyNumberGlobal(self, number)
		
	def checkPin(self, pin):
		if pin is not None and pin.find(" ") == -1 and int(pin) in self.pinList:
			return True
		return False
		
	def go(self):
		self.triesEntry.time.value = int(time())
		self.triesEntry.time.save()
		if self.checkPin(self["input"].getText()):
			self.setTries(3)
			self.closePinCorrect()
		else:
			self.keyHome()
			self.decTries()
			if self.getTries() == 0:
				self.closePinWrong()
			else:
				pass
	
	def closePinWrong(self, *args):
		print("args:", args)
		self.close(False)
		
	def closePinCorrect(self, *args):
		self.close(True)
		
	def closePinCancel(self, *args):
		self.close(None)
			
	def cancel(self):
		self.closePinCancel()
		
	def getTries(self):
		return self.triesEntry.tries.value

	def decTries(self):
		self.setTries(self.triesEntry.tries.value - 1)
		self.showTries()
		
	def setTries(self, tries):
		self.triesEntry.tries.value = tries
		self.triesEntry.tries.save()
				
	def showTries(self):
		self["tries"].setText(_("Tries left:") + " " + str(self.getTries()))
