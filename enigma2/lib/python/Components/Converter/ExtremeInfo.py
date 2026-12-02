# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Contractul temelor pentru acces, transponder si numarul canalului, din date proprii."""
from types import SimpleNamespace
from Components.Converter.HdsAccesTema import AccesTema
from Components.Converter import HdsCommon as C
from Components.Converter.HdsConvertoareStraine import transponder
from Components.Element import cached

# Gruparile istorice pentru pictograme sunt prefixe numerice, nu nume de sisteme.
_PREFIXE={'Beta':23,'Bis':38,'Bul':85,'Conax':11,'Crw':13,'Dream':74,'Ird':6,
	'Nagra':24,'Nds':9,'Seca':1,'Via':5}


def _prefix(value):
	try:
		if isinstance(value,bool):
			return None
		n=int(value,16) if isinstance(value,str) else int(value)
		return n if 0<=n<=255 else None
	except (ValueError,TypeError,OverflowError):
		return None


class ExtremeInfo(AccesTema):
	def __init__(self,token):
		AccesTema.__init__(self,token or 'EcmInfo')

	def getCrypt(self,value):
		reader,_data,_active,caids=self._date()
		prefix=_prefix(value)
		return reader is not None and reader.crypted() and prefix is not None and any(n//256==prefix for n in caids)
	def getEcm(self,value):
		_reader,_data,active,_caids=self._date()
		prefix=_prefix(value)
		return active>0 and prefix is not None and active//256==prefix
	def getFta(self):
		reader,_data,_active,_caids=self._date()
		if reader is None:
			return False
		from enigma import iServiceInformation as I
		return reader.info().getInfo(I.sIsCrypted)==0
	def getCrd(self):
		return self._mod(self._date()[1])=='Crd'
	def getNet(self):
		return self._mod(self._date()[1])=='Net'
	def getEmu(self):
		return self._mod(self._date()[1])=='Emu'

	@cached
	def getBoolean(self):
		for suffix,active in (('Crypt',False),('Ecm',True)):
			if self.fel.endswith(suffix):
				prefix=_PREFIXE.get(self.fel[:-len(suffix)])
				return (self.getEcm(prefix) if active else self.getCrypt(prefix)) if prefix is not None else False
		if self.fel=='Fta':
			return self.getFta()
		return AccesTema.getBoolean(self)
	boolean=property(getBoolean)

	def getTunerInfo(self,service):
		data=transponder(SimpleNamespace(service=service))
		kind=C.tp_kind(data)
		if not kind or C.to_mhz(data.get('frequency')) is None:
			return ''
		if self.fel!='TunerInfoBP':
			return C.tp_line(data,kind)
		rows=[]
		if kind=='s':
			place=C.sat_full(C.ival(data,'orbital_position'))
			if place:rows.append('Satellite: '+place)
		rows.append('Frequency: '+C.freq_long(data,kind))
		if kind in ('s','c'):
			sr=C.symbol_rate(data)
			if sr:rows.append('Symbolrate: '+sr)
		fec=C.fec_text(data,kind)
		if fec:rows.append('FEC: '+fec)
		return '\n'.join(rows)

	def getServiceNumber(self,name,ref):
		from Components.Converter.HdsInfo import numar_canal
		n=numar_canal(self.source,ref)
		return str(n) if n>0 else ''

	def getLists(self):
		from enigma import eServiceCenter,eServiceReference
		from Components.Converter.HdsInfo import _radacini,MAX_NUMARATE
		center=eServiceCenter.getInstance();names=[]
		for root in _radacini(eServiceReference):
			listing=center.list(root)
			if listing is not None:
				entries=listing.getContent('N',False) or []
				names.extend(str(n) for n in entries[:max(0,MAX_NUMARATE-len(names))])
		return names

	def getCamName(self):
		return self.CamName()
	def getCaidInfo(self):
		return self.CaidTxtList()
	def getEcmCamInfo(self):
		reader,data,active,_caids=self._date()
		if reader is None:
			return ''
		fields=self._campuri(reader,data,active)
		return C.join([fields.get('S',''),fields.get('C',''),fields.get('T',''),fields.get('O',''),fields.get('R','')]) if fields else C.access_head(reader)
	def getecminfo(self):
		return self.ecmfile()

	def parseEcmInfoLine(self,line):
		from Components.HdsEcm import desface
		data=desface(line)
		for name,fmt in [('caid','%04X'),('pid','%04X'),('prov','%06X')]:
			if name in data:
				return fmt%data[name]
		if 'protocol' in data:
			return data['protocol']
		if 'ms' in data:
			return str(data['ms'])
		return None
	def parseInfoLine(self,line):
		return self.parseEcmInfoLine(line)

	@cached
	def getText(self):
		if self._gol or self._inchis:
			return ''
		if self.fel in ('TunerInfo','TunerInfoBP'):
			return self.getTunerInfo(getattr(self.source,'service',None))
		if self.fel=='Number':
			reader=C.Reader(self.source,None)
			return self.getServiceNumber('',reader.sref()) if reader.info() is not None else ''
		if self.fel=='Mgcamd':
			return self.getEcmCamInfo()
		return AccesTema.getText(self)
	text=property(getText)
