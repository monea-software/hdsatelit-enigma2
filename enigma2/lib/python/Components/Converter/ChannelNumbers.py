# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Canalele RF terestre pe planurile publice european si australian."""
import math

# Centrele VHF publicate de ACMA; 9A are un loc separat in numerotare.
_AU_VHF={'6':177500000,'7':184500000,'8':191500000,'9':198500000,
	'9A':205500000,'10':212500000,'11':219500000,'12':226500000}
_EU={str(n):177500000+(n-5)*7000000 for n in range(5,13)}
_EU.update({str(n):474000000+(n-21)*8000000 for n in range(21,70)})
_AU=dict(_AU_VHF)
_AU.update({str(n):529500000+(n-28)*7000000 for n in range(28,70)})


def _hz(value):
	try:
		if isinstance(value,bool):return None
		if isinstance(value,str) and value.strip().lower().endswith('mhz'):
			number=float(value.strip()[:-3].strip())*1000000
		else:
			number=float(value)
		return number if math.isfinite(number) and 0<number<1000000000000 else None
	except (ValueError,TypeError,OverflowError):
		return None


class ChannelNumbers:
	def getTunerDescription(self,nim):
		try:
			from Components.NimManager import nimmanager
			value=nimmanager.getTerrestrialDescription(nim)
			return value if isinstance(value,str) else ''
		except (ImportError,AttributeError,KeyError,IndexError,TypeError,ValueError,RuntimeError):
			return ''

	def _plan(self,nim):
		description=self.getTunerDescription(nim).lower()
		if 'australia' in description:return _AU
		if 'europe' in description and 'dvb-t' in description:return _EU
		return {}

	def supportedChannels(self,nim):
		return bool(self._plan(nim))

	def getMHz(self,frequency):
		value=_hz(frequency)
		if value is None:return None
		if isinstance(frequency,str) and frequency.strip().lower().endswith('mhz'):
			return frequency.strip()[:-3].strip()
		return value/1000000.0

	def getChannelNumber(self,frequency,nim):
		value=_hz(frequency);plan=self._plan(nim)
		if value is None or not plan:return ''
		key,center=min(plan.items(),key=lambda item:(abs(value-item[1]),-item[1]))
		# Nu traversa golurile dintre benzi sau marginile lor. Marcajele sunt
		# abateri de peste jumatate de MHz, contractul etichetei istorice.
		width=7000000 if center<230000000 or plan is _AU else 8000000
		if not center-width/2<=value<center+width/2:return ''
		delta=value-center
		return key+('+' if delta>500000 else '-' if delta< -500000 else '')

	def channel2frequency(self,channel,nim):
		if isinstance(channel,bool):return None
		if isinstance(channel,(int,float)):
			if not math.isfinite(channel) or channel!=int(channel):return None
			key=str(int(channel))
		else:
			key=str(channel).strip().upper()
		return self._plan(nim).get(key)


channelnumbers=ChannelNumbers()
