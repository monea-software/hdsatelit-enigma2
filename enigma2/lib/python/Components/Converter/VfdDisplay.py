# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Numarul si ceasul afisajului frontal, cu faze determinate de timp."""
import time
from Components.Converter.Converter import Converter
from Components.Converter.HdsAccesTema import _BATAI
from Components.Element import cached


def _config_value(path):
	try:
		from Components.config import config
		return config.getResolvedKey(path)
	except (AttributeError,KeyError,TypeError):
		return None


class VfdDisplay(Converter):
	def __init__(self,tokens):
		Converter.__init__(self,tokens)
		self.type=[s.strip().lower() for s in str(tokens or '').split(';') if s.strip()]
		self.delay=5000
		self._config=[s for s in str(tokens or '').split(';') if s.strip().startswith('config.')]
		for value in self.type:
			if value.isdigit():
				self.delay=max(0,min(int(value),86400))*1000
		self.loop=self.delay if 'loop' in self.type else -1
		self.num=0;self.showclock=0
		self.hour='%I' if '12h' in self.type else '%H'
		self._de_la=None;self._referinta=None;self._gol=False;self._inchis=False

	def _mod(self):
		flags=set(self.type)
		for path in self._config:
			value=str(_config_value(path.strip()) or '').lower()
			if value in ('nothing','number','time','clock'):
				flags.difference_update(('nothing','number','time','clock'))
				flags.add('clock' if value=='time' else value)
		if 'nothing' in flags:return 'nothing',flags
		if 'clock' in flags and 'number' not in flags:return 'clock',flags
		if 'number' in flags and 'clock' not in flags:return 'number',flags
		now=time.monotonic()
		elapsed=max(0,now-self._de_la) if self._de_la is not None else 0
		period=self.delay/1000.0
		clock=elapsed>=period if period>0 else True
		if 'loop' in flags and period>0:
			clock=int(elapsed/period)%2==1
		return ('clock' if clock else 'number'),flags

	def _cheie(self):
		ref=getattr(self.source,'serviceref',None)
		if ref is not None and hasattr(ref,'toString'):
			return ref.toString()
		return None

	def _inceput(self):
		ref=self._cheie()
		if self._de_la is None or ref!=self._referinta:
			self._referinta=ref;self._de_la=time.monotonic()

	@cached
	def getText(self):
		if self._gol or self._inchis:return ''
		self._inceput()
		mode,flags=self._mod()
		if mode=='nothing':return '    '
		value=getattr(self.source,'text',None)
		if isinstance(value,str):
			if not value.strip():return '    '
			return value.rjust(4) if 'nozero' in flags else value.zfill(4)
		if mode=='number':
			ref=getattr(self.source,'serviceref',None)
			try:
				self.num=int(ref.getChannelNum() or 0) if ref is not None else 0
			except (AttributeError,TypeError,ValueError,RuntimeError):
				self.num=0
			if self.num<=0:
				from Components.Converter.HdsCommon import Reader
				if Reader(self.source,None).info() is not None:
					from Components.Converter.HdsInfo import numar_canal
					self.num=numar_canal(self.source,self._cheie())
			self.showclock=0
			if self.num<=0:return '    '
			value=str(self.num)
			return value.rjust(4) if 'nozero' in flags else value.zfill(4)
		clock=time.localtime(time.time())
		hour=clock.tm_hour
		if '12h' in flags:hour=(hour%12) or 12
		hours=str(hour).rjust(2) if 'nozero' in flags else '%02d'%hour
		colon=':' if 'noblink' in flags or clock.tm_sec%2==0 else ''
		self.showclock=3 if colon else 2
		return '%s%s%02d'%(hours,colon,clock.tm_min)
	text=property(getText)

	def changed(self,what):
		if self._inchis:return
		if what[0]!=self.CHANGED_POLL:
			self._gol=what[0]==self.CHANGED_CLEAR
			if self._gol:
				self._de_la=None;self._referinta=None
			if not self._gol:self._inceput()
		Converter.changed(self,what)
	def doSuspend(self,suspended):
		if suspended or self._inchis:
			_BATAI.scoate(self)
		else:
			_BATAI.adauga(self)
			self.changed((self.CHANGED_POLL,))
	def destroy(self):
		self._inchis=True;_BATAI.scoate(self)
		Converter.destroy(self)
