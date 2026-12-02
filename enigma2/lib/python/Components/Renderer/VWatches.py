# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Acul numeric al temelor, pe canvasul propriu comun."""
import math
from enigma import eRect
from Components.Renderer.EGclock import EGclock

class VWatches(EGclock):
	def setValue(self,value):
		try:
			value=float(value)
			if not math.isfinite(value):
				raise ValueError('Pozitie nefinita')
			self._valoare=value%60
		except (ValueError,TypeError,OverflowError):
			self._valoare=0
		self._activ=True
		self._deseneaza()
	value=property(EGclock.getValue,setValue)
	numval=property(EGclock.getValue,setValue)
	fColor=property(lambda self:self._culoare,lambda self,value:self._puneCuloare('_culoare',value))
	bColor=property(lambda self:self._fond,lambda self,value:self._puneCuloare('_fond',value))

	def _puneCuloare(self,name,value):
		setattr(self,name,value)
		self._ultima=None
		self._deseneaza()

	def calculate(self,w,r,m):
		position,radius,center=float(w),float(r),float(m)
		if not all(math.isfinite(n) for n in (position,radius,center)):
			raise ValueError('Geometrie nefinita')
		angle=math.tau*(position%60)/60
		return center+radius*math.sin(angle),center-radius*math.cos(angle)

	def hand(self):
		self._deseneaza()

	def draw_line(self,x0,y0,x1,y1):
		if self.instance is None or not self._activ:
			return
		points=tuple(float(n) for n in (x0,y0,x1,y1))
		if not all(math.isfinite(n) for n in points):
			return
		size=self.instance.size();w,h=size.width(),size.height()
		if not (0<w<=2048 and 0<h<=2048 and w*h<=1024*1024):
			return
		x0,y0,x1,y1=(max(0,min((w-1) if i%2==0 else (h-1),n)) for i,n in enumerate(points))
		try:
			self.instance.drawLine(x0,y0,x1,y1,float(self._grosime),self._culoare)
		except AttributeError:
			steps=max(1,math.ceil(max(abs(x1-x0),abs(y1-y0))))
			for i in range(steps+1):
				x=round(x0+(x1-x0)*i/steps);y=round(y0+(y1-y0)*i/steps)
				self.instance.fillRect(eRect(x,y,min(self._grosime,w-x),min(self._grosime,h-y)),self._culoare)
