# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Copia dubla a unui plugin pusa de panouri si pluginul nostru suprascris de o copie fara pachet (TODO 15.11 11:00, SAB).

Masurat pe SF8008 23387c6f (rapoartele 931156, 989445, 309130): un panou a pus a doua copie ServiceApp, facuta pentru alta
imagine, intai chiar peste dosarul pachetului nostru (Plugins/SystemPlugins/ServiceApp, raportul 989445: nu se mai incarca,
libuchardet.so.0 lipsa), apoi in Plugins/Extensions/ServiceApp (raportul 309130: cade la import, iar ServiceApp-ul nostru din
SystemPlugins merge). Omul primea la fiecare pornire raportul de eroare si fereastra pluginurilor care nu se deschid.

1. COPIA DUBLA (copieDubla): un dosar de plugin care cade la import si nu e al niciunui pachet opkg, cand acelasi nume in alta
   categorie (Extensions / SystemPlugins) e al unui pachet instalat. Se arata in Extensii ca „copie dubla, straina”, fara raport
   si fara fereastra la pornire, cu „Sterge copia” dintr-o apasare (televizor si pagina web /extensii). Stergerea verifica din
   nou acelasi lucru chiar inainte (stergeCopia): numai un dosar fara pachet, cu pereche intr-un pachet.
2. PACHETUL NOSTRU SUPRASCRIS (pornestePunereaLaLoc): un dosar de plugin care cade la import si e al unui pachet instalat din
   feedul HD Satelit, cu versiunea din feed egala cu cea instalata, se pune la loc din feedul semnat: opkg update, apoi
   `opkg install --force-reinstall <pachet>` pe un fir separat, fara nimic pe ecran, iar dupa reusita repornirea interfetei e
   ceruta ca dupa o actualizare (singura in standby). opkg nu tine sume ale fisierelor in lista unui pachet (numai caile), deci
   nu se poate afla dinainte ca fisierele au fost schimbate: reinstalarea se incearca O SINGURA DATA pe versiunea pachetului
   (semnul SEMN, pe flash), ca o greseala adevarata a pachetului sa nu fie reinstalata la fiecare pornire. Fara retea sau cu
   opkg ocupat se reincearca la pornirea urmatoare. Cand feedul are alta versiune, actualizarea o face Actualizari, nu asta.

Modulul nu importa nimic din enigma2 la incarcare; probele de pe PC dau dosarele, starea si functiile."""

import json
import os
import shutil
import threading



def _(text):
    """Traducerea mesajelor la folosire; uneltele PC pastreaza sursa."""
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
	except ImportError:   # probe pe PC
		from HdsPluginExtern import dosarePachete
	return dosarePachete()


def copieDubla(categorie, nume, dosare=None):
	"""Dosarul bun ("SystemPlugins/ServiceApp") cand categorie/nume nu e al niciunui pachet, iar acelasi nume in alta
	categorie e al unui pachet opkg instalat; altfel "". Nu arunca."""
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
	"""Sterge dosarul copiei duble (cale = Plugins/<categorie>/<nume>), dupa ce verifica din nou ca e copie dubla.
	(True, "") sau (False, motivul tehnic). Nu arunca."""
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
	"""Dupa stergerea copiei: randul ei iese din lista pluginurilor care nu se deschid (PluginComponent.erori)."""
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
	"""Televizorul si pagina web: copia stearsa si randul ei scos. (True, text) sau (False, text) pentru utilizator."""
	ok, motiv = stergeCopia(cale)
	if not ok:
		return False, _("The copy could not be deleted: %s") % motiv
	uitaEroarea(cale, plugins)
	return True, _("The copy was deleted.")


# ---------------------------------------------------------------- pachetul nostru suprascris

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
	"""Versiunea cea mai noua a pachetului cand e intr-un feed HD Satelit, altfel None (HdsModuleLipsa.provenienta)."""
	try:
		from Components import HdsModuleLipsa as M
	except ImportError:
		import HdsModuleLipsa as M
	versiune, _motiv = M.provenienta(pachet)
	return versiune


def pachetDePusLaLoc(categorie, nume, dosare=None, instalat=None, din_feed=None, semn=None):
	"""(pachet, versiune) de reinstalat pentru dosarul categorie/nume care a cazut la import, sau None: dosarul e al unui
	pachet instalat, feedul nostru are aceeasi versiune si reinstalarea ei nu s-a incercat. Nu arunca."""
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
	"""Pe firul lucrarii: opkg update, versiunea din feed verificata din nou, apoi install --force-reinstall. Intoarce
	'gata', 'alta versiune in feed: <v>', 'fara opkg' sau 'cod <n>: <ultimele randuri>'."""
	try:
		from Components import HdsModulNepornit as N
		from Components import HdsReinstalare as R
		from Components.HdsPazaScripturi import _argumenteUpdate
	except ImportError:   # probe pe PC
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
	"""opkg nu lucreaza si receptorul are ruta implicita (aceleasi conditii ca HdsPazaScripturi)."""
	try:
		from Components import HdsPazaScripturi as Z
	except ImportError:
		import HdsPazaScripturi as Z
	return not Z.opkg_lucreaza(sistem) and Z.are_retea(sistem)


def _dupa(categorie, nume, pachet, rezultat, eroare, cere=None):
	"""Pe firul enigma2: randul in jurnal si, dupa reusita, repornirea interfetei ceruta ca dupa o actualizare."""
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
	"""PluginComponent, cand dosarul categorie/nume cade la import: punerea la loc din feedul semnat, o singura data pe
	versiune (vezi sus). Intoarce pachetul trimis la reinstalare sau None. Nu arunca."""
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
			_lucrare["obiect"] = obiect   # tinut in viata pana la sfarsit (eTimer-ul lucrarii)
		return pachet
	except Exception as e:
		_lucrare["obiect"] = None
		_jurnal("punerea la loc %s/%s: %r" % (categorie, nume, e))
		return None
