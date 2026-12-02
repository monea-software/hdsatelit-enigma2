# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Masuratorile sursei si timpul ei, in unitatile cerute de temele numerice."""
import math
import time
from Components.Converter.Converter import Converter
from Components.Element import cached

class VExtraNumText(Converter):
	SNRNUM, AGCNUM, BERNUM, STEP, SNRTEXT, AGCTEXT, LOCK, SLOT_NUMBER, SECHAND, MINHAND, HOURHAND = range(11)
	_TIPURI = dict(SnrNum=SNRNUM,AgcNum=AGCNUM,BerNum=BERNUM,Step=STEP,SnrText=SNRTEXT,
		AgcText=AGCTEXT,NUMBER=SLOT_NUMBER,secHand=SECHAND,minHand=MINHAND,hourHand=HOURHAND)
	def __init__(self, token):
		Converter.__init__(self,token)
		if token not in self._TIPURI:
			raise ValueError("Tip numeric necunoscut: %s" % token)
		self.type=self._TIPURI[token]

	def _date(self):
		if self.type in (self.SNRNUM,self.SNRTEXT,self.AGCNUM,self.AGCTEXT,self.BERNUM,self.SLOT_NUMBER):
			field={self.SNRNUM:'snr',self.SNRTEXT:'snr',self.AGCNUM:'agc',self.AGCTEXT:'agc',
				self.BERNUM:'ber',self.SLOT_NUMBER:'slot_number'}[self.type]
			value=getattr(self.source,field,None)
			if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
				return None
			if self.type in (self.BERNUM,self.SLOT_NUMBER):
				return min(int(value),320000) if self.type==self.BERNUM else int(value)
			return min(value,65536)*100.0/65536
		stamp=getattr(self.source,'time',None)
		if stamp is None:
			return None
		try:
			clock=time.localtime(stamp)
		except (ValueError,TypeError,OverflowError,OSError):
			return None
		if self.type==self.STEP:
			return clock.tm_sec%10
		if self.type==self.SECHAND:
			return clock.tm_sec
		if self.type==self.MINHAND:
			return clock.tm_min
		return (clock.tm_hour%12)*5+clock.tm_min/12.0

	@cached
	def getValue(self):
		value=self._date()
		return value if value is not None else 0
	value=property(getValue)

	@cached
	def getText(self):
		value=self._date()
		if value is None:
			return 'N/A' if self.type in (self.SNRTEXT,self.AGCTEXT) else ''
		if self.type in (self.SNRTEXT,self.AGCTEXT):
			return '%d %%'%int(value)
		return str(int(value)) if value==int(value) else '%g'%value
	text=property(getText)
