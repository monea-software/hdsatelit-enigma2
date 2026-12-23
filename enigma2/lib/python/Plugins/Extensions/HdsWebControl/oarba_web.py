# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# oarba_web.py: 'Blind scan on satellite' in the web interface (HdsWebControl), counterpart of the screen on
# TV (Menu > Scan > Satelit > Blind scan, Screens/ScanerOarba.py).
#
# Same scan as on TV, from the same code (Components/HdsCautareOarba.py): a single scan on the receiver,
# started from here or from the remote, with the same choices (band, polarizations, minimum rate), same
# progress and same list (each known transponder of the satellite with 'found' / 'scanning', new ones with
# 'new'), then 'Scan channels' (ServiceScan on TV, as for other scans).
#
# As on TV, the list no longer mixes what the scan found with what was
# in the satellite list: while the scan is running, only carriers found so far (the newest at the top, with the
# system) and the timer in the Duration box; at the end, sections New (with "keep" checkmark, factory set), Already
# in list, Failed to tune (after 'Scan channels') and From list, not found, each with a counter.
#
# Routes (common gate of HdsJsonResource; anything that changes something requires
#   cookie, POST, same origin and CSRF header): GET /api/blind choices, preview
#   and scan state POST /api/blind-start?band=&polarizations=&steps=&rata_min=
#   starts the scan (on TV and its screen) POST /api/blind-stop stops it
#   cleanly (after the current band piece) POST /api/blind-scan
#   'Scan channels' on TV POST /api/blind-keep?key=&yes=1|0 0.8.0 (AMR4): a new
#                                                         carrier from the report is kept or not (goes
#                                                         or not to 'Scan
#   channels'); same choice as Blue on TV POST /api/blind-tv
#   opens the screen on TV GET /blind page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread, like the program (eConsoleAppContainer); state reading
# is small. The file imports nothing from enigma2 on load: PC probes provide the brain (O) and their session.


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


CHEI_CERERE = ("banda", "polarizari", "trepte", "rata_min", "golire", "curata", "manual", "intervale",
                "frecventa_min", "frecventa_max", "rata_max")
# 0.7.7 (WLD, Wlad forum 948 #2359): selected satellite, like the "Satelit" row on the TV; choices come from antenna()
# (satellites reachable without moving the antenna), not from HdsCautareOarba.CHOICES, and do not enter RECENT
CHEIE_POZITIE = "pozitie"


def _o(O=None):
	if O is not None:
		return O
	from Components import HdsCautareOarba
	return HdsCautareOarba


def _jurnal(text):
	print("[HdsWebControl] oarba: %s" % text)


def _in_standby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def _antena(O, sesiune, pozitie=None):
	try:
		return O.antena(sesiune) if pozitie is None else O.antena(sesiune, pozitie)
	except Exception as eroare:
		_jurnal("antena: %s" % eroare)
		return {"motiv": _t("Nu pot citi setările tunerului de satelit."), "osc": None, "nume": "", "motor": False,
			"sateliti": [], "pozitie": None, "slot": None}


def _pozitie_ceruta(argumente):
	"""Satellite selected in the page (?position=, orbital position in tenths of a degree) -> (good, position): (True, None)
	when missing or empty (the one the antenna is on), (False, None) when not a number."""
	v = (argumente or {}).get(CHEIE_POZITIE)
	if v is None or v == "":
		return True, None
	try:
		return True, int(v)
	except (TypeError, ValueError):
		return False, None


def _optiuni_satelit(a):
	"""[(value, name)] for the "Satelit" select: same choices as on the TV; "" = the one the antenna is on."""
	return [("" if p is None else str(p), nume) for p, nume, _slot in (a.get("alegeri") or [])]


def stare(sesiune=None, O=None, argumente=None):
	"""What the page shows: choices (values of last use, overridden by valid ones from the request,
	only for preview: nothing is saved), preview, and scan status."""
	O = _o(O)
	a = _antena(O, sesiune, _pozitie_ceruta(argumente)[1])
	valori = dict(O.ULTIMELE)
	for cheie, v in (argumente or {}).items():
		if cheie in CHEI_CERERE and O.valoare_buna(cheie, v):
			valori[cheie] = v
	doua = O.are_doua_benzi(a.get("osc"))
	campuri = []
	optiuni = _optiuni_satelit(a)
	if len(optiuni) > 1:
		campuri.append({"cheie": CHEIE_POZITIE, "eticheta": _t("Satelit"), "optiuni": optiuni})
		valori[CHEIE_POZITIE] = "" if a.get("pozitie") is None else str(a.get("pozitie"))
	if doua:
		campuri.append({"cheie": "banda", "eticheta": _t("Banda"), "optiuni": O.alegeri_traduse("banda")})
	# BSC0512A: like on the TV, on a circular satellite the row says left/right (same values)
	alegeri_pol = getattr(O, "alegeri_polarizari", None)
	optiuni_pol = alegeri_pol(a) if alegeri_pol is not None else O.alegeri_traduse("polarizari")
	campuri.append({"cheie": "polarizari", "eticheta": _t("Polarizările"), "optiuni": optiuni_pol})
	campuri.append({"cheie": "frecventa_min", "eticheta": _t("Frecvență de la (MHz)"), "text": True, "max": 40000})
	campuri.append({"cheie": "frecventa_max", "eticheta": _t("Frecvență până la (MHz)"), "text": True, "max": 40000})
	campuri.append({"cheie": "manual", "eticheta": _t("Intervale manuale"), "optiuni": O.alegeri_traduse("manual")})
	campuri.append({"cheie": "intervale", "eticheta": _t("Frecvențe start-stop (MHz)"), "text": True})
	campuri.append({"cheie": "curata", "eticheta": _t("Căutare oarbă curată, fără catalog"), "optiuni": O.alegeri_traduse("curata")})
	campuri.append({"cheie": "trepte", "eticheta": _t("Treptele căutării"), "optiuni": O.alegeri_traduse("trepte")})
	campuri.append({"cheie": "rata_min", "eticheta": _t("Rata minimă"), "optiuni": O.alegeri_traduse("rata_min")})
	campuri.append({"cheie": "rata_max", "eticheta": _t("Rata până la (kS/s)"), "text": True, "max": 70000})
	campuri.append({"cheie": "golire", "eticheta": _t("Golire înainte de căutare"), "optiuni": O.alegeri_traduse("golire")})
	c = O.cautare()
	return {"result": True, "satelit": O.text_satelit(a), "motiv": a.get("motiv") or "", "motor": bool(a.get("motor")),
		"campuri": campuri, "valori": valori, "previzualizare": O.text_previzualizare(a, valori),
		"standby": _in_standby(), "cautare": c.stare(), "casete": _casete(O, c), "instalare": _instalare(O)}


def _instalare(O):
	"""0.7.7 (BSC): fetching the Vu+ program (Vu+ Solo SE, at first scan), same as on the TV: {phase, in_curs, error,
	text}; text = step with elapsed time or, after a failure, what failed (HdsCautareOarba.InstalareVuplus.status)."""
	try:
		return O.instalare_vuplus().stare()
	except Exception as eroare:
		_jurnal("instalarea programului Vu+: %r" % (eroare,))
		return {"faza": "nimic", "in_curs": False, "eroare": False, "text": ""}


def _casete(O, c):
	"""DSG2: scan boxes, same as on the TV (HdsCautareOarba.boxes): [{key, digit, label, sub}]."""
	try:
		return [{"cheie": k, "cifra": num, "eticheta": cap, "sub": sub} for k, num, cap, sub in O.casete(c.stare())]
	except Exception as eroare:
		_jurnal("casetele: %r" % (eroare,))
		return []


def _alta_scanare(sesiune):
	"""Refusal text when another scan is open on the TV (ServiceScan or DVB-T2 / DAB+), otherwise None."""
	try:
		from . import scanare_web as W
	except ImportError:
		return None
	try:
		if W._dialogScanare(sesiune)[0] is not None or W._dialogFluxuri(sesiune)[0] is not None:
			return _t("O altă scanare e deschisă pe televizor. Așteaptă să se termine sau închide-o, apoi încearcă din "
				"nou.")
	except Exception as eroare:
		_jurnal("ferestrele de scanare: %s" % eroare)
	return None


def _deschide_ecranul(sesiune):
	"""Scan screen on the TV (if not already in front); not in standby."""
	if sesiune is None or _in_standby():
		return False
	try:
		from Screens.ScanerOarba import ScanerOarba
		if isinstance(getattr(sesiune, "current_dialog", None), ScanerOarba):
			return True
		return sesiune.open(ScanerOarba) is not None
	except Exception as eroare:
		_jurnal("ecranul pe televizor: %s" % eroare)
		return False


def porneste(argumente, sesiune=None, O=None):
	O = _o(O)
	config = dict(O.ULTIMELE)
	for cheie in CHEI_CERERE:
		v = argumente.get(cheie)
		if v is None or (v == "" and cheie not in ("intervale", "frecventa_min", "frecventa_max", "rata_max")):
			continue
		if not O.valoare_buna(cheie, v):
			return {"result": False, "message": _t("Valoare necunoscută pentru %s.") % cheie}
		config[cheie] = v
	if sesiune is None:
		return {"result": False, "message": _t("Interfața web nu are încă legătura cu ecranul receptorului. Așteaptă "
			"pornirea completă a receptorului sau repornește-l, apoi încearcă din nou.")}
	refuz = _alta_scanare(sesiune)
	if refuz:
		return {"result": False, "message": refuz}
	# selected satellite: only one from the current choices (those shown in the page and on the TV)
	bun, pozitie = _pozitie_ceruta(argumente)
	if pozitie is not None and pozitie not in [p for p, _n, _s in (_antena(O, sesiune).get("alegeri") or [])]:
		bun = False
	if not bun:
		return {"result": False, "message": _t("Valoare necunoscută pentru %s.") % _t("Satelit"),
			"stare": stare(sesiune, O)}
	O.ULTIMELE.update(config)
	cerere = O.cerere_din(config)
	if pozitie is not None:
		cerere["pozitie"] = pozitie
	refuz = O.porneste_pe_receptor(sesiune, cerere)
	if refuz:
		st = stare(sesiune, O)
		if st["instalare"]["in_curs"]:
			# Vu+ program is being fetched now (Solo SE): not an error; the step with elapsed time is visible in the status row
			return {"result": True, "message": _t("Programul Vu+ pentru căutarea oarbă se instalează. Căutarea pornește "
				"singură după instalare."), "stare": st}
		return {"result": False, "message": refuz, "stare": st}
	pe_tv = _deschide_ecranul(sesiune)
	_jurnal("cautare oarba pornita din web (%s)" % ", ".join("%s=%s" % x for x in sorted(dict(config,
		pozitie=pozitie).items())))
	text = _t("Căutarea a pornit.")
	if not pe_tv:
		text += " " + _t("Televizorul nu o arată acum (receptorul e în standby sau ecranul nu s-a deschis), dar merge.")
	return {"result": True, "message": text, "stare": stare(sesiune, O)}


def opreste(sesiune=None, O=None):
	O = _o(O)
	if not O.cautare().opreste():
		return {"result": False, "message": _t("Nicio căutare oarbă în curs."), "stare": stare(sesiune, O)}
	return {"result": True, "message": _t("Căutarea se oprește după bucata de bandă în curs."),
		"stare": stare(sesiune, O)}


def pastreaza(argumente, sesiune=None, O=None):
	"""0.8.0 (AMR4): checkmark of a new carrier from the report (key = HdsCautareOarba.cheie_tp, yes = 1 keep, 0 no)."""
	O = _o(O)
	cheie = (argumente or {}).get("cheie") or ""
	da = (argumente or {}).get("da")
	if da not in ("0", "1"):
		return {"result": False, "message": _t("Valoare necunoscută pentru %s.") % "da", "stare": stare(sesiune, O)}
	c = O.cautare()
	if c.pastreaza(cheie, da == "1"):
		return {"result": True, "message": "", "stare": stare(sesiune, O)}
	ales = [r for s in (c.stare().get("sectiuni") or []) if s.get("cheie") == "noi" for r in s.get("randuri") or []
		if r.get("cheie") == cheie]
	if ales and ales[0].get("pastrat") == (da == "1"):
		return {"result": True, "message": "", "stare": stare(sesiune, O)}
	return {"result": False, "message": _t("Alegerea se poate schimba numai după căutare, la transponderele noi."),
		"stare": stare(sesiune, O)}


def argumente_alegere(request):
	"""0.8.0 (AMR4): the key and checkmark from the /api/blind-keep request, as text."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ("cheie", "da"):
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def scaneaza(sesiune=None, O=None):
	O = _o(O)
	if sesiune is None:
		return {"result": False, "message": _t("Interfața web nu are încă legătura cu ecranul receptorului.")}
	if _in_standby():
		return {"result": False, "message": _t("Receptorul este în standby. Pornește-l din telecomandă, apoi încearcă "
			"din nou.")}
	refuz = _alta_scanare(sesiune) or O.scaneaza_canalele(sesiune)
	if refuz:
		return {"result": False, "message": refuz, "stare": stare(sesiune, O)}
	return {"result": True, "message": _t("Scanarea canalelor a pornit pe televizor. Rezultatul se vede pe pagina "
		"Scanare și antenă."), "stare": stare(sesiune, O)}


def televizor(sesiune=None, O=None):
	O = _o(O)
	if _in_standby():
		return {"result": False, "message": _t("Receptorul este în standby. Pornește-l din telecomandă, apoi încearcă "
			"din nou.")}
	if not _deschide_ecranul(sesiune):
		return {"result": False, "message": _t("Ecranul nu s-a deschis pe televizor. Detalii în jurnalul receptorului.")}
	return {"result": True, "message": _t("S-a deschis pe televizor: %s.") % _t("Căutare oarbă pe satelit")}


def _sb(SB=None):
	if SB is not None:
		return SB
	from Components import HdsSatbaseContributii
	return HdsSatbaseContributii


def satbase(SB=None):
	"""0.7.8 (SBT): the SatBase card of the page (pair of the screen on the TV): checkmark, what leaves, row about name
	(seen here, so the tester id can leave), contributions of this receiver (from cache; refreshed on a thread)."""
	SB = _sb(SB)
	d, se_incarca = SB.contributii()
	return {"result": True, "trimite": SB.trimite_pornit(), "se_incarca": bool(se_incarca and d is None),
		"randuri": SB.randuri_contributii(d), "adresa": SB.ADRESA_SATBASE, "lista": SB.stare_lista()}


def satbase_pune(request_args, SB=None):
	SB = _sb(SB)
	def arg(nume):
		v = (request_args.get(nume.encode("ascii")) or request_args.get(nume) or [b""])[0]
		return v.decode("ascii", "replace") if isinstance(v, bytes) else v
	if arg("lista_acum") or arg("lista_automat") or arg("lista_perioada"):
		acum, automat, perioada = arg("lista_acum"), arg("lista_automat"), arg("lista_perioada")
		if acum == "1" and not automat and not perioada:
			SB.actualizeaza_lista(fortat=True)
		elif not acum and automat in ("0", "1") and perioada in ("zilnic", "saptamanal"):
			SB.pune_lista(automat == "1", perioada)
		else:
			return {"result": False, "message": _t("Cerere greșită.")}
		return dict(satbase(SB), message=_t("Salvat."))
	v = (request_args.get(b"trimite") or request_args.get("trimite") or [b""])[0]
	if isinstance(v, bytes):
		v = v.decode("ascii", "replace")
	if v not in ("0", "1"):
		return {"result": False, "message": _t("Cerere greșită.")}
	SB.pune_trimite(v == "1")
	if v == "1":
		SB.trimite_pe_fir()
	return dict(satbase(SB), message=_t("Salvat."))



def argumente(request):
	"""Known request arguments as text: {key: text}, no token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in CHEI_CERERE and cheie != CHEIE_POZITIE:
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def avansata(date=None, profil=''):
	import json
	from Components import HdsOarbaAvansata as A
	try:
		if date:
			A.salveaza(json.loads(date), profil or None)
		return {'result': True, 'date': A.citeste(), 'profiluri': A.profiluri(), 'message': _t('Configurația este salvată.') if date else ''}
	except (ValueError, KeyError, TypeError, OSError):
		return {'result': False, 'message': _t('Verifică plajele și filtrele căutării.')}


def rute(baza, resource, sesiune=None, O=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; `sesiune`
	returns the enigma2 session held by plugin.py."""

	def _sesiune():
		try:
			return sesiune() if callable(sesiune) else sesiune
		except Exception:
			return None

	def _cu_eroare(self, request, f):
		try:
			return self._raspunde(request, f())
		except Exception as eroare:
			_jurnal("cererea: %s" % eroare)
			return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class StareResource(baza):
		"""GET /api/blind: read-only."""

		def render_GET(self, request):
			return _cu_eroare(self, request, lambda: stare(_sesiune(), O, argumente(request)))

	class PornesteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return _cu_eroare(self, request, lambda: porneste(argumente(request), _sesiune(), O))

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class AvansataResource(baza):
		schimbaCeva = False

		def render_GET(self, request):
			return _cu_eroare(self, request, lambda: avansata())

	class AvansataPuneResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			args = getattr(request, 'args', {}) or {}
			def text(key):
				v = (args.get(key.encode(), args.get(key, [b''])) or [b''])[0]
				return v.decode('utf-8') if isinstance(v, bytes) else str(v)
			return _cu_eroare(self, request, lambda: avansata(text('date'), text('profil')))

	class OpresteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return _cu_eroare(self, request, lambda: opreste(_sesiune(), O))

		def render_GET(self, request):
			return self.render_POST(request)

	class ScaneazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return _cu_eroare(self, request, lambda: scaneaza(_sesiune(), O))

		def render_GET(self, request):
			return self.render_POST(request)

	class PastreazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return _cu_eroare(self, request, lambda: pastreaza(argumente_alegere(request), _sesiune(), O))

		def render_GET(self, request):
			return self.render_POST(request)

	class TelevizorResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return _cu_eroare(self, request, lambda: televizor(_sesiune(), O))

		def render_GET(self, request):
			return self.render_POST(request)

	class SatbaseResource(baza):
		"""GET /api/blind-satbase: read-only (with cookie the GET passes; schimbaCeva remains False)."""

		def render_GET(self, request):
			return _cu_eroare(self, request, lambda: satbase())

	class SatbasePuneResource(baza):
		"""POST /api/blind-satbase-apply?send=1|0: checkmark (from browser: POST, same origin, CSRF header)."""
		schimbaCeva = True

		def render_POST(self, request):
			return _cu_eroare(self, request, lambda: satbase_pune(getattr(request, "args", None) or {}))

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PaginaResource(resource.Resource):
		"""GET /blind: page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"blind-advanced": AvansataResource(),
		b"blind-advanced-apply": AvansataPuneResource(),
		b"blind": StareResource(),
		b"blind-start": PornesteResource(),
		b"blind-stop": OpresteResource(),
		b"blind-scan": ScaneazaResource(),
		b"blind-keep": PastreazaResource(),
		b"blind-tv": TelevizorResource(),
		b"blind-satbase": SatbaseResource(),
		b"blind-satbase-apply": SatbasePuneResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /watchdog and /dabt2."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from the TV to the screen (meniu_web.drumHtml); without packet (PC tests) it remains 'Menu'."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return (_traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina)
		.replace("__DRUM__", _drumMeniu("hds_satelit_oarba")))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Căutare oarbă pe satelit</title>
<style>__STIL_COMUN__
  main{max-width:860px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 10px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .acum{font-size:1rem;line-height:1.45;margin:0;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .butoane{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 0;}
  button{background:#242a33;color:var(--text);border:1px solid var(--bordura);border-radius:8px;padding:10px 14px;min-height:44px;font:inherit;cursor:pointer;}
  button.principal{background:var(--accent);border-color:var(--accent);}
  button:disabled{opacity:.5;cursor:default;}
  .rand{display:grid;grid-template-columns:1fr minmax(150px,280px);gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand select,.rand input{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;}
  .bara{height:10px;border-radius:5px;background:#0f1216;border:1px solid var(--bordura);overflow:hidden;margin:10px 0 0;}
  .bara div{height:100%;width:0;background:var(--accent);transition:width .4s;}
  table{width:100%;border-collapse:collapse;margin:10px 0 0;font-size:.92rem;}
  th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--bordura);}
  th{color:var(--text-slab);font-weight:600;}
  td.numar{text-align:right;font-variant-numeric:tabular-nums;}
  .gasit{color:var(--text);}
  .nou{color:var(--galben);font-weight:600;}
  .cunoscut,.negasit,.neverificat{color:var(--text-slab);}
  tr.sectiune td{color:var(--text);font-weight:700;padding-top:14px;}
  td label{display:inline-flex;align-items:center;gap:6px;cursor:pointer;}
  td input[type=checkbox]{width:18px;height:18px;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  /* DSG2: casetele cautarii, ca pe televizor */
  .casete{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:10px;margin:0 0 12px;}
  .caseta{background:rgba(255,255,255,.04);border:1px solid var(--bordura);border-radius:10px;padding:10px 14px;}
  .caseta .e{color:var(--text-slab);font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;}
  .caseta .v{font-size:1.7rem;font-weight:700;color:#9fb4ff;font-variant-numeric:tabular-nums;}
  .caseta .s{color:#5dde96;font-size:.88rem;}
  @media (max-width:560px){ .rand{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Căutare oarbă pe satelit</h1>
<p class="mesaj" id="incarcare">Se citește starea...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <p class="acum" id="randSatelit">Satelit: <b id="satelit"></b></p>
    <div id="campuri"></div>
    <details id="avansata"><summary>Plaje și filtre</summary>
      <label><input id="avActiv" type="checkbox">Folosește plajele și filtrele</label>
      <nav class="butoane"><button type="button" id="filaPlaje">Plaje</button><button type="button" id="filaFiltre">Filtre</button></nav>
      <div id="avPlaje"><table><thead><tr><th>De la (MHz)</th><th>Până la (MHz)</th><th>Plajă activă</th><th></th></tr></thead><tbody id="plajeRanduri"></tbody></table>
        <select id="avPreset"><option value="c">Banda C 3400–4200</option><option value="ku_jos">Ku jos 10700–11700</option><option value="ku_sus">Ku sus 11700–12750</option><option value="personal">Personalizat</option></select>
        <button type="button" id="avAdauga">Adaugă plajă</button></div>
      <div id="avFiltre" class="ascuns">
        <label>Rata minimă (kS/s)<input id="avMin" type="number" min="100" max="45000"></label>
        <label>Rata maximă (kS/s)<input id="avMax" type="number" min="100" max="70000"></label>
        <label>Pas (MHz): 1, 2, 4, 5, 8, 10 sau propriu<input id="avPas" type="number" min="1" max="100" list="pasiOarba"></label><datalist id="pasiOarba"><option value="1"><option value="2"><option value="4"><option value="5"><option value="8"><option value="10"></datalist>
        <label>Modul căutării<select id="avMod"><option value="rapid">Rapid</option><option value="precizie">Precizie mare</option><option value="inteligent">Inteligent</option></select></label>
        <div id="avPolarizari"></div><div id="avSisteme"></div>
        <label><input type="checkbox" id="avDubluri">Fără dubluri</label>
      </div>
      <div class="butoane"><button type="button" id="avSalveaza">Salvează</button><input id="avNume" maxlength="64" placeholder="Numele configurației"><button type="button" id="avProfil">Salvează configurația cu nume</button><select id="avIncarca"></select><button type="button" id="avCiteste">Încarcă</button></div>
      <p class="nota" id="avMesaj" role="status"></p>
    </details>
    <p class="nota" id="previzualizare"></p>
    <div class="butoane">
      <button type="button" class="principal" id="cauta">Caută acum</button>
      <button type="button" id="opreste">Oprește căutarea</button>
      <button type="button" id="scaneaza">Scanează canalele</button>
      <button type="button" id="televizor">Deschide pe televizor</button>
    </div>
    <p class="nota">Pe televizor: <span>__DRUM__</span>.</p>
  </section>
  <section class="card">
    <div class="casete ascuns" id="casete"></div>
    <p class="acum" id="stare" role="status"></p>
    <div class="bara"><div id="progres"></div></div>
    <table id="tabel" class="ascuns">
      <thead><tr><th>Frecvența (MHz)</th><th>Polarizarea</th><th>Rata (kSym/s)</th><th>Sistemul</th><th>Starea</th></tr></thead>
      <tbody id="randuri"></tbody>
    </table>
  </section>
  <section class="card" id="satbase">
    <div class="rand"><label for="sbListaAutomat">Actualizez automat lista sateliților de pe SatBase</label><select id="sbListaAutomat"><option value="0">Nu</option><option value="1">Da</option></select></div>
    <div class="rand"><label for="sbListaPerioada">Perioada actualizării listei</label><select id="sbListaPerioada"><option value="saptamanal">Săptămânal</option><option value="zilnic">Zilnic</option></select></div>
    <p class="nota">Descarci lista publică fără să trimiți date. Se adaugă numai noutățile, cu copie înainte; alegerile și ștergerile tale rămân.</p>
    <div class="butoane"><button type="button" id="sbListaAcum">Actualizează lista sateliților de pe SatBase</button></div>
    <p id="sbListaStare" class="nota" role="status"></p>
    <div class="rand"><label for="sbTrimite">Trimit ce găsesc la SatBase</label><select id="sbTrimite"><option value="1">Da</option><option value="0">Nu</option></select></div>
    <p class="nota">Ajuți lista comună de frecvențe pentru toți. Pleacă numai frecvențele găsite și țara, fără date despre tine. Dacă ești beta tester și ți-ai dat numele, el apare pe SatBase la ce trimiți primul sau corectezi; altfel contribuția e anonimă.</p>
    <p class="acum"><b>Contribuțiile mele la SatBase</b></p>
    <div id="sbRanduri" class="nota">Se încarcă...</div>
    <div class="butoane"><a id="sbAdresa" href="https://satbase.hdsatelit.com/" target="_blank" rel="noopener"><button type="button">SatBase în navigator</button></a></div>
  </section>
  <p class="mesaj" id="mesaj" role="status"></p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var S = {semn: "", urmarire: null, valori: {}};
function $(id){ return document.getElementById(id); }
function el(tag, cls, text){ var e = document.createElement(tag); if(cls){ e.className = cls; } if(text !== undefined){ e.textContent = text; } return e; }
function arata(e, da){ e.classList.toggle("ascuns", !da); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function deseneazaCampurile(d){
  var cutie = $("campuri");
  var semn = JSON.stringify(d.campuri);
  if(cutie.dataset.semn === semn){
    d.campuri.forEach(function(c){ var s = $("c_" + c.cheie); if(s && s.checkValidity() && document.activeElement !== s){ s.value = d.valori[c.cheie]; } });
    return;
  }
  cutie.dataset.semn = semn;
  cutie.textContent = "";
  d.campuri.forEach(function(c){
    var r = el("div", "rand"), l = el("label", "", c.eticheta), s = el(c.text ? "input" : "select");
    s.id = "c_" + c.cheie; l.htmlFor = s.id;
    if(c.max){ s.type = "number"; s.min = c.cheie === "rata_max" ? 100 : 1; s.max = c.max; s.placeholder = "Oricare"; }
    else if(c.text){ s.type = "text"; s.maxLength = 2048; }
    else { c.optiuni.forEach(function(o){ var x = el("option", "", o[1]); x.value = o[0]; s.appendChild(x); }); }
    s.value = d.valori[c.cheie];
    r.appendChild(l); r.appendChild(s); cutie.appendChild(r);
  });
}
function deseneaza(d){
  $("satelit").textContent = d.cautare.satelit || d.satelit;
  // 0.7.7: cu selectul "Satelit" (comutator DiSEqC), randul de sus spune numai pe ce satelit a fost cautarea aratata
  var cuSelect = d.campuri.some(function(k){ return k.cheie === "pozitie"; });
  arata($("randSatelit"), !cuSelect || d.cautare.faza !== "nimic");
  deseneazaCampurile(d);
  $("previzualizare").textContent = d.previzualizare;
  var c = d.cautare;
  var ins = d.instalare || {};
  var cuInstalare = !c.in_curs && !!ins.text;
  $("stare").textContent = cuInstalare ? ins.text : (c.text || "");
  $("stare").classList.toggle("eroare", cuInstalare && !!ins.eroare);
  var cs = $("casete"); cs.textContent = "";
  (d.casete || []).forEach(function(k){
    var x = el("div", "caseta"); x.id = "c_" + k.cheie;
    x.appendChild(el("div", "e", k.eticheta)); x.appendChild(el("div", "v", k.cifra));
    if(k.sub){ x.appendChild(el("div", "s", k.sub)); }
    cs.appendChild(x);
  });
  arata(cs, (d.casete || []).length > 0);
  $("progres").style.width = (c.faza === "nimic" ? 0 : c.procent) + "%";
  $("cauta").disabled = c.in_curs || !!ins.in_curs || !!d.motiv;
  $("opreste").disabled = !c.in_curs || c.faza === "opreste";
  $("scaneaza").disabled = !c.poate_scana || d.standby;
  $("televizor").disabled = d.standby;
  Array.prototype.forEach.call(document.querySelectorAll("#campuri select,#campuri input"), function(s){ s.disabled = c.in_curs; });
  // 0.8.0 (AMR4): cat merge cautarea numai ce s-a gasit (cea mai noua sus); la sfarsit sectiunile, fiecare cu
  // numaratoarea, iar la cele noi bifa (se pastreaza sau nu la 'Scanează canalele')
  var sectiuni = (c.sectiuni && c.sectiuni.length) ? c.sectiuni : [{cheie: "gasite", titlu: "", randuri: c.gasite_acum || []}];
  var semn = JSON.stringify(sectiuni);
  if(semn !== S.semn){
    S.semn = semn;
    var corp = $("randuri"); corp.textContent = "";
    var n = 0;
    sectiuni.forEach(function(s){
      if(s.titlu && (s.randuri.length || s.cheie === "noi" || s.cheie === "in_lista" || s.cheie === "incarcate")){
        var cap = el("tr", "sectiune"), td = el("td", "", s.titlu);
        td.colSpan = 5; cap.appendChild(td); corp.appendChild(cap); n++;
      }
      s.randuri.forEach(function(r){
        var tr = el("tr", r.stare);
        tr.appendChild(el("td", "numar", String(r.mhz)));
        tr.appendChild(el("td", "", r.pol));
        tr.appendChild(el("td", "numar", String(r.ksym)));
        tr.appendChild(el("td", "", r.sistem || ""));
        var st = el("td");
        if(r.alege){
          var l = el("label"), b = el("input");
          b.type = "checkbox"; b.checked = !!r.pastrat; b.dataset.cheie = r.cheie;
          b.addEventListener("change", function(){ pastreaza(this.dataset.cheie, this.checked); });
          l.appendChild(b); l.appendChild(document.createTextNode(r.text_pastrat)); st.appendChild(l);
        } else {
          st.textContent = s.cheie === "in_lista" || s.cheie === "cazute" || s.cheie === "incarcate" ? "" : r.text_stare;
        }
        tr.appendChild(st);
        corp.appendChild(tr); n++;
      });
    });
    arata($("tabel"), n > 0);
  }
  if((c.in_curs || ins.in_curs) && !S.urmarire){ S.urmarire = setTimeout(function(){ S.urmarire = null; citeste(); }, 1500); }
  // 0.8.0 (AMR4): si dupa sfarsit, mai rar: alegerea facuta pe televizor si cazutele de dupa 'Scanează canalele' apar singure
  else if((c.faza === "gata" || c.faza === "oprit") && !S.urmarire){ S.urmarire = setTimeout(function(){ S.urmarire = null; citeste(); }, 4000); }
}
function alese(){
  var q = new URLSearchParams();
  Array.prototype.forEach.call(document.querySelectorAll("#campuri select,#campuri input"), function(s){ q.set(s.id.slice(2), s.value); });
  return q;
}
function citeste(){
  return cerere("/api/blind?" + alese().toString()).then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi starea."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    deseneaza(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function trimite(cale, q, text){
  mesaj(text || "Se trimite...");
  return cerere(cale, "POST", q || new URLSearchParams()).then(function(d){
    mesaj(d.message, !d.result);
    if(d.stare){ deseneaza(d.stare); }
    return d;
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function pastreaza(cheie, da){
  var q = new URLSearchParams(); q.set("cheie", cheie); q.set("da", da ? "1" : "0");
  S.semn = "";
  trimite("/api/blind-keep", q, " ");
}
$("cauta").addEventListener("click", function(){
  var invalid = document.querySelector("#campuri input:invalid");
  if(invalid){ invalid.reportValidity(); return; }
  if(avDate){avPune(false).then(function(r){if(r.result){trimite("/api/blind-start", alese(), "Se pornește căutarea...");}});}
  else{trimite("/api/blind-start", alese(), "Se pornește căutarea...");}
});
$("opreste").addEventListener("click", function(){ trimite("/api/blind-stop", null, "Se oprește..."); });
$("scaneaza").addEventListener("click", function(){ trimite("/api/blind-scan", null, "Se pornește scanarea canalelor..."); });
$("televizor").addEventListener("click", function(){ trimite("/api/blind-tv", null, "Se deschide pe televizor..."); });
// o alegere schimbata: numai previzualizarea (cat dureaza, cate treceri); se salveaza abia la 'Caută acum'
document.addEventListener("change", function(e){
  if(e.target && e.target.id && e.target.id.indexOf("c_") === 0 && e.target.reportValidity()){ citeste(); }
});
function deseneazaSatbase(d){
  if(!d || !d.result){ return; }
  if(d.lista){
    if(document.activeElement !== $("sbListaAutomat")){ $("sbListaAutomat").value = d.lista.automat ? "1" : "0"; }
    if(document.activeElement !== $("sbListaPerioada")){ $("sbListaPerioada").value = d.lista.perioada; }
    $("sbListaStare").textContent = d.lista.mesaj;
    $("sbListaAcum").disabled = !!d.lista.in_curs;
  }
  if(document.activeElement !== $("sbTrimite")){ $("sbTrimite").value = d.trimite ? "1" : "0"; }
  var r = $("sbRanduri"); r.textContent = "";
  (d.randuri || []).forEach(function(t){ r.appendChild(el("div", "", t)); });
  if(d.se_incarca || (d.lista && d.lista.in_curs)){ setTimeout(citesteSatbase, 1500); }
}
function citesteSatbase(){ return cerere("/api/blind-satbase").then(deseneazaSatbase).catch(function(){}); }
$("sbTrimite").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("trimite", $("sbTrimite").value);
  cerere("/api/blind-satbase-apply", "POST", q).then(function(d){ mesaj(d.message, !d.result); deseneazaSatbase(d); }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
function puneLista(acum){
  var q = new URLSearchParams();
  if(acum){ q.set("lista_acum", "1"); }
  else { q.set("lista_automat", $("sbListaAutomat").value); q.set("lista_perioada", $("sbListaPerioada").value); }
  cerere("/api/blind-satbase-apply", "POST", q).then(function(d){ mesaj(d.message, !d.result); deseneazaSatbase(d); }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
$("sbListaAcum").addEventListener("click", function(){ puneLista(true); });
$("sbListaAutomat").addEventListener("change", function(){ puneLista(false); });
$("sbListaPerioada").addEventListener("change", function(){ puneLista(false); });
citeste();
citesteSatbase();
var avDate, avProfiluri = {};
function avRand(p){
  var tr=el("tr");
  ["de_la","pana_la","activ"].forEach(function(k){var td=el("td"),x=el("input");x.type=k==="activ"?"checkbox":"number";x.dataset.cheie=k;if(k==="activ"){x.checked=p[k];}else{x.value=p[k];x.min=1000;x.max=30000;}td.appendChild(x);tr.appendChild(td);});
  var td=el("td"),b=el("button","","Șterge");b.type="button";b.onclick=function(){tr.remove();};td.appendChild(b);tr.appendChild(td);$("plajeRanduri").appendChild(tr);
}
function avBife(id,values,selected){$(id).textContent="";values.forEach(function(v){var l=el("label"),x=el("input");x.type="checkbox";x.value=v[0];x.checked=selected.indexOf(v[0])>=0;l.appendChild(x);l.appendChild(document.createTextNode(v[1]));$(id).appendChild(l);});}
function avDesen(d){
 avDate=d;$("avActiv").checked=d.activ;$("plajeRanduri").textContent="";d.plaje.forEach(avRand);
 $("avMin").value=d.rata_min;$("avMax").value=d.rata_max;$("avPas").value=d.pas;$("avMod").value=d.mod;$("avDubluri").checked=d.fara_dubluri;
 avBife("avPolarizari",[["H","H"],["V","V"],["L","L"],["R","R"]],d.polarizari);avBife("avSisteme",[[0,"DVB-S"],[1,"DVB-S2"],[2,"DVB-S2X"]],d.sisteme);
}
function avCitire(){
 return {activ:$("avActiv").checked,plaje:Array.from($("plajeRanduri").rows).map(function(tr){var p={};tr.querySelectorAll("input").forEach(function(x){p[x.dataset.cheie]=x.type==="checkbox"?x.checked:Number(x.value);});return p;}),rata_min:Number($("avMin").value),rata_max:Number($("avMax").value),pas:Number($("avPas").value),mod:$("avMod").value,fara_dubluri:$("avDubluri").checked,polarizari:Array.from($("avPolarizari").querySelectorAll("input:checked")).map(function(x){return x.value;}),sisteme:Array.from($("avSisteme").querySelectorAll("input:checked")).map(function(x){return Number(x.value);})};
}
function avRaspuns(r){$("avMesaj").textContent=r.message||"";if(r.result){avProfiluri=r.profiluri;$("avIncarca").textContent="";Object.keys(avProfiluri).sort().forEach(function(n){var x=el("option","",n);x.value=n;$("avIncarca").appendChild(x);});}}
function avPune(profile){var q=new URLSearchParams();q.set("date",JSON.stringify(avCitire()));if(profile){q.set("profil",$("avNume").value);}return cerere("/api/blind-advanced-apply","POST",q).then(function(r){avRaspuns(r);return r;});}
$("filaPlaje").onclick=function(){arata($("avPlaje"),true);arata($("avFiltre"),false);};$("filaFiltre").onclick=function(){arata($("avPlaje"),false);arata($("avFiltre"),true);};
$("avAdauga").onclick=function(){var p={c:[3400,4200],ku_jos:[10700,11700],ku_sus:[11700,12750],personal:[3400,4200]}[$("avPreset").value];if($("plajeRanduri").rows.length<32){avRand({de_la:p[0],pana_la:p[1],activ:true});}};
$("avSalveaza").onclick=function(){avPune(false);};$("avProfil").onclick=function(){avPune(true);};$("avCiteste").onclick=function(){var d=avProfiluri[$("avIncarca").value];if(d){avDesen(d);}};
cerere("/api/blind-advanced").then(function(r){avRaspuns(r);if(r.result){avDesen(r.date);}});
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts from above, translated on request into the receiver's language (traducere_pagini.py). A new or changed
# text in the template is also written here (web page text test requires it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_('Adaugă plajă'),
		N_('Banda C 3400–4200'),
		N_('De la (MHz)'),
		N_('Filtre'),
		N_('Folosește plajele și filtrele'),
		N_('Fără dubluri'),
		N_('Inteligent'),
		N_('Ku jos 10700–11700'),
		N_('Ku sus 11700–12750'),
		N_('Modul căutării'),
		N_('Numele configurației'),
		N_('Pas (MHz): 1, 2, 4, 5, 8, 10 sau propriu'),
		N_('Personalizat'),
		N_('Plaje'),
		N_('Plaje și filtre'),
		N_('Plajă activă'),
		N_('Precizie mare'),
		N_('Până la (MHz)'),
		N_('Rapid'),
		N_('Rata maximă (kS/s)'),
		N_('Rata minimă (kS/s)'),
		N_('Salvează'),
		N_('Salvează configurația cu nume'),
		N_('Încarcă'),
		N_("Căutare oarbă pe satelit"),
		N_("Se citește starea..."),
		N_("Satelit: <b id=\"satelit\"></b>"),
		N_("Caută acum"),
		N_("Oprește căutarea"),
		N_("Scanează canalele"),
		N_("Deschide pe televizor"),
		N_("Pe televizor: <span>__DRUM__</span>."),
		N_("Frecvența (MHz)"),
		N_("Polarizarea"),
		N_("Rata (kSym/s)"),
		N_("Sistemul"),
		N_("Starea"),
		N_("Trimit ce găsesc la SatBase"),
		N_("Actualizez automat lista sateliților de pe SatBase"),
		N_("Perioada actualizării listei"), N_("Săptămânal"), N_("Zilnic"),
		N_("Actualizează lista sateliților de pe SatBase"),
		N_("Descarci lista publică fără să trimiți date. Se adaugă numai noutățile, cu copie înainte; alegerile și ștergerile tale rămân."),
		N_("Da"), N_("Nu"), N_("Contribuțiile mele la SatBase"),
		N_("SatBase în navigator"), N_("Se încarcă..."),
		N_("Ajuți lista comună de frecvențe pentru toți. Pleacă numai frecvențele găsite și țara, fără date despre tine. Dacă ești beta tester și ți-ai dat numele, el apare pe SatBase la ce trimiți primul sau corectezi; altfel contribuția e anonimă."),
	),
	"js": (
		N_("Oricare"), N_("Șterge"),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Receptorul nu a putut citi starea."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Receptorul nu răspunde."),
		N_("Se pornește căutarea..."),
		N_("Se oprește..."),
		N_("Se pornește scanarea canalelor..."),
		N_("Se deschide pe televizor..."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
