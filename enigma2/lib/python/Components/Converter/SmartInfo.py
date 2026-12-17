# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Datele reale ale transponderului, cu numele satelitului din imagine."""
from Components.Converter.Converter import Converter
from Components.Converter import HdsCommon as C
from Components.Converter.HdsConvertoareStraine import transponder
from Components.Element import cached
from enigma import iServiceInformation


def _pozitie(date):
	if not isinstance(date,dict) or C.tp_kind(date)!='s':
		return ''
	value=date.get('orbital_position')
	if isinstance(value,bool) or not isinstance(value,int) or not 0<=value<=3600:
		return ''
	degrees=(3600-value if value>1800 else value)/10.0
	return '%g%s'%(degrees,'W' if value>1800 else 'E')


class SmartInfo(Converter):
	EXPERTINFO=0
	def __init__(self,tokens):
		Converter.__init__(self,tokens)
		self.type=self.EXPERTINFO
		self.satNames={}
		self._gol=False

	def readSatXml(self):
		# acelasi fisier si aceleasi pozitii ca nucleul; recitit cand fisierul se schimba (HdsCommon._load_sat_xml)
		names=C._load_sat_xml()
		self.satNames.clear()
		for pos,name in names.items():
			key=_pozitie({'tuner_type':'DVB-S','orbital_position':pos})
			if key:
				self.satNames[key]=C._clean_sat(name)
		return dict(self.satNames)

	def getOrbitalPosition(self,info):
		try:
			return _pozitie(info.getInfoObject(iServiceInformation.sTransponderData)) if info is not None else ''
		except (AttributeError,RuntimeError,TypeError):
			return ''

	@cached
	def getText(self):
		if self._gol:
			return ''
		date=transponder(self.source)
		kind=C.tp_kind(date)
		if not kind or C.to_mhz(date.get('frequency')) is None:
			return ''
		return C.tp_line(date,kind)
	text=property(getText)

	def changed(self,what):
		self._gol=what[0]==self.CHANGED_CLEAR
		Converter.changed(self,what)
