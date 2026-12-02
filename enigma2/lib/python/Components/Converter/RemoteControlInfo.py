# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Datele dispozitivului de intrare conectat, prin API-ul nativ Dreambox."""
from Components.Converter.Converter import Converter
from Components.Element import cached

BATTERY_LOW_LEVEL=20

class RemoteControlInfo(Converter):
	def __init__(self,token):
		Converter.__init__(self,token)
		if token not in ('Battery','BatteryLow','Connected','Name','Signal'):
			raise ValueError('Informatie de telecomanda necunoscuta: %s'%token)
		self.type=token
		self.manager=None
		self._notificari=[]
		self._inchis=False
		try:
			from enigma import eInputDeviceManager
			self.manager=eInputDeviceManager.getInstance()
			for name,callback in [('getDeviceListChanged',self.deviceListChanged),('getDeviceStateChanged',self.deviceStateChanged)]:
				notificari=getattr(self.manager,name)()
				notificari.append(callback);self._notificari.append((notificari,callback))
		except (ImportError,AttributeError,RuntimeError):
			self._dezleaga();self.manager=None

	def _dezleaga(self):
		for notificari,callback in self._notificari:
			if callback in notificari:
				notificari.remove(callback)
		self._notificari=[]
	def destroy(self):
		self._inchis=True;self._dezleaga();self.manager=None
		Converter.destroy(self)
	def deviceListChanged(self,*args):
		if not self._inchis:
			self.changed((self.CHANGED_ALL,))
	def deviceStateChanged(self,address,state):
		self.deviceListChanged()
	def getDevice(self):
		try:
			if self._inchis or self.manager is None or not self.manager.available():
				return None
			devices=self.manager.getConnectedDevices()
			return devices[0] if devices else None
		except (AttributeError,RuntimeError,ReferenceError):
			return None

	@staticmethod
	def _citeste(device,name,implicit=None):
		try:
			return getattr(device,name)()
		except (AttributeError,RuntimeError,ReferenceError):
			return implicit

	def _baterie(self,device):
		if device is None:
			return 0
		level=self._citeste(device,'batteryLevel',0)
		return level if isinstance(level,int) and not isinstance(level,bool) and 0<level<=100 else 0

	@cached
	def getText(self):
		device=self.getDevice()
		if device is None:
			return ''
		if self.type=='Name':
			return str(self._citeste(device,'name','') or '')
		if self.type=='Signal':
			level=self._citeste(device,'rssi')
			return '%d dBm'%level if isinstance(level,int) and not isinstance(level,bool) else ''
		if self.type=='Battery':
			level=self._baterie(device)
			return '%d%%'%level if level else ''
		return ''
	text=property(getText)

	@cached
	def getValue(self):
		return self._baterie(self.getDevice()) if self.type=='Battery' else 0
	value=property(getValue)
	range=100

	@cached
	def getBoolean(self):
		device=self.getDevice()
		if self.type=='Connected':
			return device is not None
		if self.type=='BatteryLow':
			return 0<self._baterie(device)<BATTERY_LOW_LEVEL
		return False
	boolean=property(getBoolean)
