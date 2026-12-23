# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.HTMLComponent import HTMLComponent
from Components.GUIComponent import GUIComponent
from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Components.NimManager import nimmanager
from ServiceReference import ServiceReference
from enigma import eListboxPythonMultiContent, eListbox, iServiceInformation, eServiceCenter
from Tools.Transponder import ConvertToHumanReadable
import os
# HDSatelit: the rows of the four pages (Service, PIDs, Multiplex, Tuner state) and their formatting are in
# Components/HdsInformatiiCanal.py, the same for this screen and for the /channel-information web page
# (Plugins/Extensions/HdsWebControl/canal_info_web.py). The list drawing, getReceiverConnectionInfo and receiver name remain
# here, passed to the component as arguments.
from Components import HdsInformatiiCanal as H
# HDSatelit: row font is set from code, so it follows Text size via Components/HdsMarireText (marimeCod,
# inaltimeCod: with increased text, the row and text boxes grow with the font; at 100 % the same numbers)
from Components import HdsMarireText as MT

RT_HALIGN_LEFT = 0

TYPE_TEXT = H.TYPE_TEXT
TYPE_VALUE_HEX = H.TYPE_VALUE_HEX
TYPE_VALUE_DEC = H.TYPE_VALUE_DEC
TYPE_VALUE_HEX_DEC = H.TYPE_VALUE_HEX_DEC
TYPE_SLIDER = 4

to_unsigned = H.to_unsigned

def _scaraRanduri():
	"""(sx, sy, sf, font): rows are written on 1920x1080 (skin HDSatelit); under a skin with a different resolution
	they are multiplied by screen size (skin.factorHds), with HD font Satelit (skin.fontHds). On 1920x1080 with HDSatelit:
	(1.0, 1.0, 1.0, "Regular"), so the same numbers as before."""
	try:
		import skin
		sx, sy, sf = skin.factorHds()
		return sx, sy, sf, skin.fontHds("Regular")
	except Exception:
		return 1.0, 1.0, 1.0, "Regular"

def _culoareSkin(nume):
	"""DSG2: color `nume` from HD skin Satelit (number 0xRRGGBB), None on another skin: there the rows remain as they were."""
	try:
		from Components import HdsTemaTv
		if not HdsTemaTv.skinImaginii():
			return None
		import skin
		c = skin.colorNames.get(nume)
		if c is None:
			return None
		v = c.argb()
		return v & 0xFFFFFF if (v >> 24) == 0 else v
	except Exception:
		return None


def _linieRand():
	"""DSG2: thin line above a row (between two rows with label), as in theme boxes; None on another skin."""
	c = _culoareSkin("hdsTrack")
	if c is None:
		return None
	sx, sy = _scaraRanduri()[:2]
	return (eListboxPythonMultiContent.TYPE_TEXT, int(round(16 * sx)), 0, int(round(1680 * sx)), max(1, int(round(sy))), 0,
		RT_HALIGN_LEFT, "", None, None, c, c)


def ServiceInfoListEntry(a, b, valueType=TYPE_TEXT, param=4):
	b = H.formateaza(b, valueType, param)
	# HDSatelit: columns on 1920x1080, multiplied by screen size
	sx, sy = _scaraRanduri()[:2]
	def x(v):
		return int(round(v * sx))
	def y(v):
		return MT.inaltimeCod(int(round(v * sy)))

	# HDSatelit: first element is the row (label, value), not None: eListbox moves the page only on selectable
	# rows, and a row starting with None is unselectable (as in Screens/Information.py); selection is not visible
	# (selectionDisabled in skin)
	if not a:
		return [
			(a, b),
			(eListboxPythonMultiContent.TYPE_TEXT, x(16), y(4), x(1680), y(40), 0, RT_HALIGN_LEFT, b)
		]
	return [
		(a, b),
		(eListboxPythonMultiContent.TYPE_TEXT, x(16), y(4), x(450), y(40), 0, RT_HALIGN_LEFT, a),
		(eListboxPythonMultiContent.TYPE_TEXT, x(480), y(4), x(1200), y(40), 0, RT_HALIGN_LEFT, b)
	]


def ServiceInfoListEntries(a, b, valueType=TYPE_TEXT, param=4):
	"""List rows for a value: one wider than its column (a long IPTV address) continues on the rows below, with
	an empty label, instead of being cut at the edge (measured with list font, Regular 28, scaled like it)."""
	b = H.formateaza(b, valueType, param)
	try:
		from Components import HdsInformatiiTabel as T
		sx, _sy, sf, font = _scaraRanduri()
		bucati = T.rupt(b, int(round((1680 if not a else 1200) * sx)), font, MT.marimeCod(max(1, int(round(28 * sf)))))
	except Exception as e:
		print("[ServiceInfo] ruperea valorii: %r" % (e,))
		bucati = [b]
	# continuation: under the value (label is a space, so still in the value column), or across the full width without label
	return [ServiceInfoListEntry(a, bucati[0])] + [ServiceInfoListEntry(" " if a else "", x) for x in bucati[1:]]

class ServiceInfoList(HTMLComponent, GUIComponent):
	def __init__(self, source):
		GUIComponent.__init__(self)
		self.l = eListboxPythonMultiContent()
		self.list = source
		self.l.setList(self.list)
		_sx, sy, sf, font = _scaraRanduri()
		self.l.setFont(0, MT.fontCod(font, max(1, int(round(28 * sf)))))
		self.rand = MT.inaltimeCod(max(1, int(round(48 * sy))))
		self.l.setItemHeight(self.rand)

	GUI_WIDGET = eListbox

	def postWidgetCreate(self, instance):
		self.instance.setContent(self.l)

	def applySkin(self, desktop, parent):
		ret = GUIComponent.applySkin(self, desktop, parent)
		# itemHeight from skin (48) would put the row back: with increased text it remains what is calculated here
		MT.randuriCod(self, self.rand)
		return ret

TYPE_SERVICE_INFO = 1
TYPE_TRANSPONDER_INFO = 2

def getReceiverConnectionInfo():
	"""
	Check the connection status between the PC emulator and the physical receiver (Amiko Viper 4K
	V20). Returns a dictionary with connection status, receiver address, and active tuners.
	"""
	is_pc_emu = not os.path.exists("/proc/stb/info/model") or bool(os.environ.get("HDS_DECODOR")) or bool(os.environ.get("HDS_TUNER"))
	hds_tuner = os.environ.get("HDS_TUNER") or os.environ.get("HDS_RECEPTOR")
	hds_sloturi = os.environ.get("HDS_TUNER_SLOTURI") or os.environ.get("HDS_RECEPTOR_SLOTURI")
	cheie_path = os.environ.get("HDS_TUNER_CHEIE_FISIER", "/dev/shm/hds/cheie.json")
	cheie_ok = os.path.exists(cheie_path)

	jurnal_path = os.environ.get("HDS_TUNER_JURNAL", "/iesire/dvbfals.log")
	log_connected = False
	adresa_jurnal = ""
	connected_tuners = []
	if os.path.exists(jurnal_path):
		try:
			with open(jurnal_path, "r", encoding="utf-8", errors="ignore") as f:
				for line in f:
					if "legat si autentificat la" in line:
						log_connected = True
						# receiver address written in log after "to"
						rest = line.split("legat si autentificat la", 1)[1].split()
						adresa_jurnal = rest[0].strip(",;") if rest else adresa_jurnal
					if "tuner 0 = slot 0" in line:
						t_name = _("Tuner A (Satelit DVB-S2X)")
						if t_name not in connected_tuners:
							connected_tuners.append(t_name)
					if "tuner 1 = slot 1" in line:
						t_name = _("Tuner B (Cablu/Terestru DVB-C/T2)")
						if t_name not in connected_tuners:
							connected_tuners.append(t_name)
		except Exception:
			pass

	is_connected = bool(hds_tuner and cheie_ok) or log_connected
	receiver_target = hds_tuner or (adresa_jurnal if is_connected else "")
	if not connected_tuners and is_connected:
		# EPG (0.7.7): tuner names are visible in Tuner state (Taken tuners), so they go through translation; texts searched
		# in the emulator log ("connected and authenticated to", "tuner 0 = slot 0") remain as written
		connected_tuners = [_("Tuner A (Satelit DVB-S2X)"), _("Tuner B (Cablu/Terestru DVB-C/T2)")]

	return {
		"is_pc_emu": is_pc_emu,
		"is_connected": is_connected,
		"receiver_target": receiver_target,
		"slots": hds_sloturi or "0,1",
		"connected_tuners": connected_tuners
	}

class ServiceInfo(Screen):
	def __init__(self, session, serviceref=None):
		Screen.__init__(self, session)
		self.skinName = ["ServiceInfo", "ServiceInfoSimple"]
		self.setTitle(_("Channel Information"))

		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"],
		{
			"ok": self.close,
			"cancel": self.close,
			"red": self.information,
			"green": self.pids,
			"yellow": self.transponder,
			"blue": self.tuner
		}, -1)
		# Up, Down, Left, Right page the list (CH+ and CH- page through the list, from C++); held down they go
		# further, key release does nothing (otherwise the log writes "unknown action")
		directii = {"up": self.paginaSus, "down": self.paginaJos, "left": self.paginaSus, "right": self.paginaJos}
		for s in ("up", "down", "left", "right"):
			directii[s + "Repeated"] = directii[s]
			directii[s + "Up"] = self._nimic
		self["directii"] = ActionMap(["DirectionActions"], directii, -1)

		self.serviceref = serviceref
		if serviceref:
			self.type = TYPE_TRANSPONDER_INFO
			self["red"] = Label()
			self["green"] = Label()
			self["yellow"] = Label()
			self["blue"] = Label()
			self["key_red"] = self["red"]
			self["key_green"] = self["green"]
			self["key_yellow"] = self["yellow"]
			self["key_blue"] = self["blue"]
			info = eServiceCenter.getInstance().info(serviceref)
			self.transponder_info = info and info.getInfoObject(serviceref, iServiceInformation.sTransponderData)
			self.info = None
			self.feinfo = None
		else:
			self.type = TYPE_SERVICE_INFO
			red_text = _("Service")
			green_text = _("PID-uri")
			yellow_text = _("Multiplex")
			blue_text = _("Tuner status")
			self["red"] = Label(red_text)
			self["green"] = Label(green_text)
			self["yellow"] = Label(yellow_text)
			self["blue"] = Label(blue_text)
			self["key_red"] = self["red"]
			self["key_green"] = self["green"]
			self["key_yellow"] = self["yellow"]
			self["key_blue"] = self["blue"]
			service = session.nav.getCurrentService()
			if service is not None:
				self.info = service.info()
				self.feinfo = service.frontendInfo()
			else:
				self.info = None
				self.feinfo = None

		tlist = [ ]
		self["infolist"] = ServiceInfoList(tlist)
		self.onShown.append(self.information)

	def information(self):
		if self.type == TYPE_SERVICE_INFO:
			name, refstr = H.numeSiReferinta(self.session.nav.getCurrentlyPlayingServiceReference(), ServiceReference)
			self.fillList(H.randuriServiciu(self.info, iServiceInformation, name, refstr) +
				H.randuriFlux(self.session.nav.getCurrentService(), self.session.nav.getCurrentlyPlayingServiceReference()))
		else:
			if self.transponder_info:
				Labels = self.getTransponderLabels(self.transponder_info)
				self.fillList(Labels)

	def pids(self):
		if self.type == TYPE_SERVICE_INFO:
			self.fillList(H.randuriPid(self.info, iServiceInformation))

	def transponder(self):
		if self.type != TYPE_SERVICE_INFO:
			return
		# live playback data, then transponder from channel list, then service info
		flux = H.randuriFlux(self.session.nav.getCurrentService(), self.session.nav.getCurrentlyPlayingServiceReference())
		frontendData = {} if flux else H.dateFrontend(self.feinfo, self.session.nav.getCurrentlyPlayingServiceReference(), self.info,
			eServiceCenter.getInstance(), iServiceInformation)
		Labels = self.getTransponderLabels(frontendData)
		self.fillList(Labels)

	def getTransponderLabels(self, frontendDataOrg):
		# LAN0112A: opened from channel list (MENU > channel info), reference is of the selected channel, not the played one
		ref = getattr(self, "serviceref", None) or self.session.nav.getCurrentlyPlayingServiceReference()
		refstr = ref.toString() if ref else ""
		return H.randuriTransponder(frontendDataOrg, refstr, getReceiverConnectionInfo(), ConvertToHumanReadable)

	def tuner(self):
		if self.type != TYPE_SERVICE_INFO:
			return
		flux = H.randuriFlux(self.session.nav.getCurrentService(), self.session.nav.getCurrentlyPlayingServiceReference())
		if flux:
			self.fillList(flux)
			return
		rec_info = getReceiverConnectionInfo()
		mod_receptie = ""
		if not rec_info["is_pc_emu"]:
			# On physical receiver: receiver and tuner chip names were fixed ("Amiko
			# Viper 4K V20", "AVL6261C"/"SI2168") -- on a second receiver it would have shown incorrectly. Real
			# detection: about.getReceiverName() for receiver name, nimmanager.getNimDescription()
			# (in component) for tuner chips.
			from Components.About import about as _about_info
			mod_receptie = _("Direct pe receptorul %s") % _about_info.getReceiverName()
		Labels = H.randuriTuner(rec_info, self.feinfo, self.session.nav.getCurrentlyPlayingServiceReference(),
			eServiceCenter.getInstance(), iServiceInformation, nimmanager, mod_receptie)
		self.fillList(Labels)

	def fillList(self, Labels):
		tlist = [ ]
		# DSG2: on HD skin Satelit the label has the label color (hdsLabel), the value remains in text color, and a thin line
		# between two rows with label (not at the top of the list, not at the continuation of a long value), as in
		# theme boxes; on another skin the rows are the previous ones
		linie = _linieRand()
		culoare = _culoareSkin("hdsLabel")
		dinainte = False

		for item in Labels:
			if item[1] is None:
				continue
			value = item[1]
			prefix = (item[0] + ":") if item[0] else ""
			inceput = len(tlist)
			if len(item) < 4:
				tlist.extend(ServiceInfoListEntries(prefix, value, item[2]))
			else:
				tlist.extend(ServiceInfoListEntries(prefix, value, item[2], item[3]))
			if culoare is not None and prefix:
				for k in range(inceput, len(tlist)):
					if len(tlist[k]) == 3 and len(tlist[k][1]) == 8:
						tlist[k] = [tlist[k][0], tuple(tlist[k][1]) + (culoare, culoare), tlist[k][2]]
			if linie is not None and prefix and dinainte and inceput < len(tlist):
				tlist[inceput] = list(tlist[inceput]) + [linie]
			dinainte = bool(prefix)

		self["infolist"].l.setList(tlist)
		# each page (Red, Green, Yellow, Blue) starts at the top, not where the previous one left off
		if self["infolist"].instance is not None:
			self["infolist"].instance.moveSelectionTo(0)

	def _nimic(self):
		pass

	def _muta(self, cum):
		lista = self["infolist"].instance
		if lista is not None:
			lista.moveSelection(cum)

	def paginaSus(self):
		self._muta(eListbox.pageUp)

	def paginaJos(self):
		self._muta(eListbox.pageDown)

	def getHdrText(self):
		return H.textHdr(self.info, iServiceInformation)

	def getServiceInfoValue(self, what):
		return H.valoare(self.info, what)
