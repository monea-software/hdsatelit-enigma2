from Screens.Screen import Screen

from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.ScrollLabel import ScrollLabel

class TextBox(Screen):
	def __init__(self, session, text = "", title = None, widget = None, skinName = None, label = None, skin_name = None, **altele):
		# HDSatelit: arguments from other images (plugins written for them): title = window title, skinName/skin_name = screen
		# name from skin; label or widget = text element name (OE-Alliance; WanIP requests it as "AboutScrollLabel" and reads it by
		# name). With a name other than "text", the theme's TextBox screen is no longer taken as fallback (it has the "text" element).
		Screen.__init__(self, session)
		element = widget or label or "text"
		nume = skinName or skin_name
		if nume:
			self.skinName = (nume if isinstance(nume, list) else [nume]) + (["TextBox"] if element == "text" else [])
		self.text = text
		self[element] = ScrollLabel(self.text)
		if title:
			self.setTitle(title)
		
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], 
				{
					"cancel": self.cancel,
					"ok": self.ok,
					"up": self[element].pageUp,
					"down": self[element].pageDown,
				}, -1)
		
	def ok(self):
		self.close()
	
	def cancel(self):
		self.close()
