# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Double copy of a plugin placed by panels and our plugin overwritten by a non-package copy (TODO 15.11 11:00, SAB).

Measured on SF8008 23387c6f (reports 931156, 989445, 309130): a panel placed a second ServiceApp copy, made for another
image, first right over our package folder (Plugins/SystemPlugins/ServiceApp, report 989445: no longer loads,
libuchardet.so.0 missing), then in Plugins/Extensions/ServiceApp (report 309130: crashes on import, while our ServiceApp
in SystemPlugins works). The user received the error report and the non-opening plugins window at every boot.

1. DOUBLE COPY (copieDubla): a plugin folder that crashes on import and belongs to no opkg package, when the same name in another
   category (Extensions / SystemPlugins) belongs to an installed package. It is shown in Extensions as "double, foreign copy", without
   a report and without a window at boot, with "Delete copy" in one press (TV and web page /extensions). Deletion verifies the
   same thing again right before (stergeCopia): only a folder without a package, with a pair in a package.
2. OUR OVERWRITTEN PACKAGE (pornestePunereaLaLoc): a plugin folder that crashes on import and belongs to a package installed
   from the HD Satelit feed, with the feed version equal to the installed one, is restored from the signed feed: opkg
   update, then `opkg install --force-reinstall <package>` on a separate thread, with nothing on screen, and after success,
   interface restart is requested as after an update (only in standby). opkg does not keep file sums in a package list (only
   paths), so it cannot be known in advance that files have been changed: reinstallation is attempted ONLY ONCE per package
   version (SEMN sign, on flash), so a true package bug is not reinstalled at every boot. Without network or with opkg
   busy, it is retried at the next boot. When the feed has another version, the update is handled by Updates, not this.

The module imports nothing from enigma2 on load; PC tests provide folders, state, and functions."""

import json
import os
import shutil
import threading



def _(text):
    """Translation of messages upon use; PC tools keep the source."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)

FELURI = ("Extensions", "SystemPlugins")
DOSAR_PLUGINURI = "/usr/lib/enigma2/python/Plugins"
SEMN = "/var/lib/hds-pluginuri-puse-la-loc.json"
TERMEN_UPDATE_S = 300
TERMEN_INSTALARE_S = 600
_lucrare = {"obiect": None}
_lacat = threading.Lock()


def _jurnal(text):
	print("[HdsPluginDublu] %s" % text)


def _dosare(dosare=None):
	if dosare is not None:
		return dosare
	try:
		from Components.HdsPluginExtern import dosarePachete
	except ImportError:   # probes on PC
		from HdsPluginExtern import dosarePachete
	return dosarePachete()


def copieDubla(categorie, nume, dosare=None):
	"""The good folder ("SystemPlugins/ServiceApp") when category/name belongs to no package, and the same name in another category
	belongs to an installed opkg package; otherwise "". Do not raise."""
	try:
		d = _dosare(dosare)
		if (categorie + "/" + nume) in d:
			return ""
		for alta in FELURI:
			if alta != categorie and (alta + "/" + nume) in d:
				return alta + "/" + nume
	except Exception as e:
		_jurnal("copia dubla %s/%s: %r" % (categorie, nume, e))
	return ""


def stergeCopia(cale, dosare=None, radacina=DOSAR_PLUGINURI):
	"""Delete the double copy folder (path = Plugins/<category>/<name>), after verifying again that it is a double copy.
	(True, "") or (False, technical reason). Do not raise."""
	try:
		cale = os.path.normpath(cale or "")
		categorie, nume = os.path.basename(os.path.dirname(cale)), os.path.basename(cale)
		if categorie not in FELURI or not nume or os.path.normpath(os.path.join(radacina, categorie, nume)) != cale:
			return False, _("nu e un dosar de plugin: %s") % cale
		bun = copieDubla(categorie, nume, dosare)
		if not bun:
			return False, _("%s/%s nu mai e copie dubla") % (categorie, nume)
		if os.path.islink(cale):
			os.unlink(cale)
		else:
			shutil.rmtree(cale)
		_jurnal("copia dubla %s/%s stearsa (pluginul bun e %s)" % (categorie, nume, bun))
		return True, ""
	except Exception as e:
		_jurnal("stergerea copiei %s: %r" % (cale, e))
		return False, str(e)


def uitaEroarea(cale, plugins=None):
	"""After deleting the copy: its row exits the list of non-opening plugins (PluginComponent.erori)."""
	try:
		if plugins is None:
			from Components.PluginComponent import plugins
		cale = os.path.normpath(cale or "")
		for cheie, e in list(getattr(plugins, "erori", {}).items()):
			if os.path.normpath(e.get("path") or "") == cale:
				del plugins.erori[cheie]
	except Exception as e:
		_jurnal("lista erorilor dupa stergerea %s: %r" % (cale, e))


def sterge(cale, plugins=None):
	"""TV and web page: the deleted copy and its row removed. (True, text) or (False, text) for the user."""
	ok, motiv = stergeCopia(cale)
	if not ok:
		return False, _("The copy could not be deleted: %s") % motiv
	uitaEroarea(cale, plugins)
	return True, _("The copy was deleted.")


# ---------------------------------------------------------------- our overwritten package

def _citesteSemn(cale=None):
	try:
		with open(cale or SEMN, encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else {}
	except (IOError, OSError, ValueError):
		return {}


def _scrieSemn(d, cale=None):
	cale = cale or SEMN
	try:
		tmp = cale + ".nou"
		with open(tmp, "w", encoding="utf-8") as f:
			json.dump(d, f, ensure_ascii=False, sort_keys=True)
		os.replace(tmp, cale)
		return True
	except (IOError, OSError) as e:
		_jurnal("semnul %s: %s" % (cale, e))
		return False


def _instalat(pachet):
	try:
		from Components.HdsPluginExtern import statusOpkg
	except ImportError:
		from HdsPluginExtern import statusOpkg
	return statusOpkg().get(pachet)


def _dinFeed(pachet):
	"""The newest package version when it is in an HD Satelit feed, otherwise None (HdsModuleLipsa.provenienta)."""
	try:
		from Components import HdsModuleLipsa as M
	except ImportError:
		import HdsModuleLipsa as M
	versiune, _motiv = M.provenienta(pachet)
	return versiune


def pachetDePusLaLoc(categorie, nume, dosare=None, instalat=None, din_feed=None, semn=None):
	"""(package, version) to reinstall for the category/name folder that crashed on import, or None: the folder belongs to an
	installed package, our feed has the same version and its reinstallation has not been attempted. Do not raise."""
	try:
		pachet = _dosare(dosare).get(categorie + "/" + nume)
		if not pachet:
			return None
		versiune = (instalat or _instalat)(pachet)
		if not versiune:
			return None
		if (din_feed or _dinFeed)(pachet) != versiune:
			return None
		if _citesteSemn(semn).get(pachet) == versiune:
			return None
		return pachet, versiune
	except Exception as e:
		_jurnal("pachetul dosarului %s/%s: %r" % (categorie, nume, e))
		return None


def reinstaleaza(rad, pachet, versiune, ruleaza=None, din_feed=None, opkg=None):
	"""On the work thread: opkg update, feed version verified again, then install --force-reinstall. Returns
	'done', 'other version in feed: <v>', 'no opkg' or 'code <n>: <last lines>'."""
	try:
		from Components import HdsModulNepornit as N
		from Components import HdsReinstalare as R
		from Components.HdsPazaScripturi import _argumenteUpdate
	except ImportError:   # probes on PC
		import HdsModulNepornit as N
		import HdsReinstalare as R
		from HdsPazaScripturi import _argumenteUpdate
	ruleaza = ruleaza or N._ruleaza
	comanda = R._opkg(rad, opkg)
	if comanda is None:
		return "fara opkg"
	cod, iesire = ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S)
	if cod != 0:
		_jurnal("opkg update: cod %s (%s)" % (cod, N._scurt(iesire)))
	acum = (din_feed or _dinFeed)(pachet)
	if acum != versiune:
		return "alta versiune in feed: %s" % acum
	cod, iesire = ruleaza(comanda + ["install", "--force-reinstall", pachet], TERMEN_INSTALARE_S)
	return "gata" if cod == 0 else "cod %s: %s" % (cod, N._scurt(iesire))


def _sistem():
	try:
		from Components.HdsInterfeteCam import Sistem
	except ImportError:
		from HdsInterfeteCam import Sistem
	return Sistem()


def _poateAcum(sistem):
	"""opkg is not working and the receiver has a default route (same conditions as HdsPazaScripturi)."""
	try:
		from Components import HdsPazaScripturi as Z
	except ImportError:
		import HdsPazaScripturi as Z
	return not Z.opkg_lucreaza(sistem) and Z.are_retea(sistem)


def _dupa(categorie, nume, pachet, rezultat, eroare, cere=None):
	"""On the enigma2 thread: row in log and, after success, interface restart requested as after an update."""
	_lucrare["obiect"] = None
	if eroare:
		_jurnal("punerea la loc a %s: %s" % (pachet, eroare))
		return
	_jurnal("%s/%s cadea la import: %s pus la loc din feedul HD Satelit: %s" % (categorie, nume, pachet, rezultat))
	if rezultat != "gata":
		return
	try:
		if cere is None:
			from Components.HdsActualizari import cere_repornirea_imaginii as cere
		cere("plugin pus la loc din feed: %s/%s" % (categorie, nume))
	except Exception as e:
		_jurnal("repornirea ceruta: %r" % (e,))


def pornestePunereaLaLoc(categorie, nume, dosare=None, instalat=None, din_feed=None, semn=None, sistem=None,
		lucrare=None, ruleaza=None, opkg=None, cere=None):
	"""PluginComponent, when the category/name folder crashes on import: restoration from the signed feed, once per version
	(see above). Returns the package sent for reinstallation or None. Do not raise."""
	try:
		with _lacat:
			if _lucrare["obiect"] is not None:
				return None
			ales = pachetDePusLaLoc(categorie, nume, dosare, instalat, din_feed, semn)
			if ales is None:
				return None
			pachet, versiune = ales
			sistem = sistem or _sistem()
			if not _poateAcum(sistem):
				_jurnal("%s/%s cade la import, %s %s se pune la loc la pornirea urmatoare (opkg ocupat sau fara retea)"
					% (categorie, nume, pachet, versiune))
				return None
			d = _citesteSemn(semn)
			d[pachet] = versiune
			if not _scrieSemn(d, semn):
				return None
			_jurnal("%s/%s cade la import si e al pachetului %s %s din feedul HD Satelit: il reinstalez (o data pe versiune)"
				% (categorie, nume, pachet, versiune))
			if lucrare is None:
				from Components.HdsImportSurse import Lucrare as lucrare
			rad = getattr(sistem, "radacina", "/") or "/"
			_lucrare["obiect"] = True
		obiect = lucrare(lambda: reinstaleaza(rad, pachet, versiune, ruleaza, din_feed, opkg),
			lambda r, e: _dupa(categorie, nume, pachet, r, e, cere))
		if _lucrare["obiect"] is True:
			_lucrare["obiect"] = obiect   # kept alive until the end (the work eTimer)
		return pachet
	except Exception as e:
		_lucrare["obiect"] = None
		_jurnal("punerea la loc %s/%s: %r" % (categorie, nume, e))
		return None
