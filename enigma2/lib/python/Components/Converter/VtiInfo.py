# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""ECM, senzori si starea internetului din serviciile proprii ale imaginii."""
from Components.Converter.HdsAccesTema import AccesTema
from Components.Converter.VtiTempFan import VtiTempFan
from Components.Element import cached


def _setare(cale,implicit=False):
	try:
		from Components.config import config
		current=config
		parts=str(cale).split('.')
		if parts and parts[0]=='config':
			parts=parts[1:]
		for key in parts:
			current=getattr(current,key)
		return current.value
	except (AttributeError,KeyError,TypeError):
		return implicit


class VtiInfo(AccesTema):
	def __init__(self,token):
		if token not in ('EcmInfo','FanInfo','TempInfo','OnlineTest'):
			raise ValueError('Informatie de sistem necunoscuta: %s'%token)
		AccesTema.__init__(self,token)

	fanfile=VtiTempFan.fanfile
	tempfile=VtiTempFan.tempfile

	def pingtest(self):
		"""Foloseste numai rezultatul comun proaspat; nu porneste o verificare noua."""
		if self._inchis or self._gol:
			return False
		from Components import HdsStareRetea as R
		u=R.urmaritor()
		if u.t_tic is None or not 0<=u.ceas()-u.t_tic<2*R.TIC_MS/1000.0:
			return False
		return u.stare().get('cod')==R.OK

	@cached
	def getBoolean(self):
		return self.pingtest() if self.fel=='OnlineTest' else False
	boolean=property(getBoolean)

	@cached
	def getText(self):
		if self._inchis or self._gol:
			return ''
		if self.fel in ('FanInfo','TempInfo'):
			value=self.fanfile() if self.fel=='FanInfo' else self.tempfile()
			return (('FAN: ' if self.fel=='FanInfo' else 'TEMP: ')+value) if value else ''
		if self.fel=='EcmInfo':
			return AccesTema.getText(self)
		return ''
	text=property(getText)
