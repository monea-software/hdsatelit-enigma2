# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Converter and renderer names that the image provides without its own file (classes from HdsConvertoareStraine.py and
# Renderer/HdsRandatoareStraine.py: CryptoInfo, VAudioInfo, ChannelNumber, Cover...) are always visible at import, not only under an
# external theme: a plugin with skin in code or with "from Components.Converter.CryptoInfo import CryptoInfo" works even under HD
# Satelit theme, as in OE-Alliance images.
#
# The finder stays at the end of sys.meta_path: a real file (of the image or brought by a theme) always passes first, so a theme
# package that brings the same name installs without conflict and remains its own. It only answers for
# Components.Converter.<Name> and Components.Renderer.<Name>, only when our module has a class with that name, written in it and
# derived from Converter / Renderer. The module with classes loads only at the first name that is not a file.
import sys

_MODULE = {"Components.Converter": "HdsConvertoareStraine", "Components.Renderer": "HdsRandatoareStraine"}
_BAZE = {"Components.Converter": ("Components.Converter.Converter", "Converter"), "Components.Renderer": ("Components.Renderer.Renderer", "Renderer")}
# Inventory of own classes, without importing the modules that implement
# them. An absent name must not load all converters or renderers.
_NUME = {
	'Components.Converter': frozenset((
		'CaidInfo2', 'EGDescr', 'EGVpn', 'EMCEventName', 'Status',
		'ExtraInfo', 'MMTemp', 'eCryptoInfo', 'qatAccess', 'qatEcmInfo', 'qatReceiverInfo', 'qatRouteInfo', 'qatServiceInfoEX', 'qatServiceName2',
		'AXBlueBlinkingClock', 'AXBlueCPUInfo', 'AXBlueCryptInfo', 'AXBlueEmuInfo', 'AXBluePrimeTime',
		'AXBlueReceiverInfo', 'AXBlueRefString', 'AXBlueSTBinfo', 'AXBlueServiceInfo', 'AXBlueServiceName',
		'AXBlueServiceNameEventNobile', 'AglareServiceInfoEX', 'AnalogClock', 'ClientsStreaming', 'ClockToText',
		'ConditionalShowHide', 'ConfigEntryTestVisible', 'ConverterRotator', 'CpuUsage', 'CryptoInfo',
		'E2MDBEventInfo', 'EMCClockToText', 'EventInfo', 'EventName', 'EventName2',
		'EMCMovieInfo', 'EMCServiceTime', 'EventRating', 'FNCpiLayInfo', 'FNCpuUge',
		'MetrixHDServiceTime', 'MetrixHDSTBinfo', 'XionHDFServiceInfo',
		'EventTime', 'ExtendedServiceInfo', 'FhromaExtra', 'FrontendInfo', 'GeminiEvent', 'HddSleepingState',
		'HddState', 'LayoutInfo', 'MSNWeather', 'MXRouteInfo', 'MaggyEventName',
		'MetrixHDChannelCryptoInfo', 'MetrixHDRefString', 'MetrixMenuDescription', 'MovieInfo', 'MovieReference', 'NitroAccess',
		'NitroBase', 'NitroCPU', 'NitroExtra', 'NitroFHDReceiverInfo', 'NitroMSNWeather',
		'NitroSpace', 'NitroTemp', 'OAWeather', 'XWeather', 'PaxCaidDisplay', 'PaxRefString',
		'PinguServiceInfo', 'PliExtraInfo', 'PumServiceInfos', 'RaedQuickServName2', 'RdsInfo',
		'ReceiverInfo', 'RotorPosition', 'RouteInfo', 'SCServicePosition', 'ServiceInfo',
		'ServiceInfoEX', 'ServiceName', 'ServiceName2', 'ServiceOrbitalPosition', 'StreamInfo',
		'TemplatedMultiContent', 'TextCase', 'TransponderInfo', 'TunerInfo', 'VAudioInfo',
		'VNetSpeedInfo', 'VServiceInfo', 'YWeather', 'pCaidInfo2', 'pliCaidDisplay',
		'xtraInfo',
	)),
	'Components.Renderer': frozenset((
		'ScrollLabel', 'iBackdrop', 'zInfoEvents',
		'qatNxtEvnt', 'qatRunningText', 'xtraNxtEvnt',
		'AXBlueEmptyEpg', 'AXBlueNextEvents', 'AXBluePrimeTime', 'AXBlueRunningText', 'AXBlueVolume',
		'AnalogClockLCD', 'AudioIcon', 'Bhclock', 'ChannelNumber', 'CiModuleControl',
		'AglarePosterX', 'Cover', 'EGPoster', 'EGPosterVod', 'MSNWeatherPixmap', 'MaggyRunningText', 'NextEpgInfo',
		'iPosterX', 'MetrixHDXPicon',
		'NextEvents', 'NitroCI', 'NitroFHDRun', 'NitroPiconUni', 'NitroRoll',
		'OAWeatherPixmap', 'XWeatherPixmap', 'PiconBg', 'PosterX', 'RatingIconLabel', 'Rectangle',
		'RegularLabel', 'RunningText', 'SingleEpgList', 'VRunningText', 'VVolumeText',
		'VideoSize', 'Volume2Text', 'VolumeText', 'xtraBackdrop', 'xtraBanner',
		'xtraNextEvents', 'xtraParental', 'xtraPoster', 'xtraStar', 'xtraStar2', 'xtraLogo',
	)),
}
# packages whose module could not be loaded: no further attempts (plugins often ask for names that do not exist).
_CAZUTE = set()


def clasaNoastra(pachet, nume):
	"""Class provided by our module for package.name, or None (foreign name, hidden, or module cannot be loaded)."""
	modul = _MODULE.get(pachet)
	if (modul is None or pachet in _CAZUTE or not nume or not nume[0].isalpha() or nume == modul or nume.startswith("Hds")
			or (pachet in _NUME and nume not in _NUME[pachet])):
		return None
	import importlib
	try:
		sursa = importlib.import_module(pachet + "." + modul)
		baza = getattr(importlib.import_module(_BAZE[pachet][0]), _BAZE[pachet][1])
		clasa = getattr(sursa, nume, None)
	except Exception as e:
		_CAZUTE.add(pachet)
		print("[Components] %s.%s: %s (numele OE-Alliance fara fisier nu se mai cauta)" % (pachet, nume, e))
		return None
	if isinstance(clasa, type) and issubclass(clasa, baza) and clasa.__module__ == sursa.__name__:
		return clasa
	return None


class NumeOea(object):
	"""Finder at the end of sys.meta_path (see header)."""

	@classmethod
	def find_spec(cls, name, path=None, target=None):
		pachet, _p, nume = name.rpartition(".")
		if pachet not in _MODULE or clasaNoastra(pachet, nume) is None:
			return None
		from importlib.machinery import ModuleSpec
		return ModuleSpec(name, cls)

	@classmethod
	def create_module(cls, spec):
		return None

	@classmethod
	def exec_module(cls, modul):
		pachet, _p, nume = modul.__name__.rpartition(".")
		clasa = clasaNoastra(pachet, nume)
		if clasa is None:
			raise ImportError("No module named %s" % modul.__name__)
		setattr(modul, nume, clasa)
		# module-level names of the OE-Alliance file, kept by our class as attributes (TOT batch, 12.11.2026): "from
		# Components.Converter.PliExtraInfo import codec_data" (4 skins from OE-Alliance feeds); a class can also request others
		# via _moduleName = ("name", ...).
		for extra in ("codec_data",) + tuple(getattr(clasa, "_numeDeModul", ())):
			if extra in clasa.__dict__:
				setattr(modul, extra, clasa.__dict__[extra])


def porneste():
	if NumeOea not in sys.meta_path:
		sys.meta_path.append(NumeOea)


porneste()
