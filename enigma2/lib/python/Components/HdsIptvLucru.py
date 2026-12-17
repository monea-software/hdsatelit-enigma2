# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvLucru: aduce listele in fundal si le pune in lista de canale, fara repornire. Aceeasi coada pentru ecranul de pe
# televizor (Screens/IptvSetup.py), pentru pagina web /iptv si pentru improspatarea zilnica.
#
# FIRELE: un singur fir de lucru, cate o sursa pe rand: reteaua, citirea listei si scrierea fisierelor. Pe firul enigma2 ramane
# numai legarea in bouquets.tv si reincarcarea buchetelor, la capat, cerute de un eTimer care se uita la rezultat (tragere:
# reactor.callFromThread nu trezeste prompt bucla imaginii). Lista veche ramane cat timp cea noua nu e gata; o eroare nu sterge
# nimic. Buchetele se reincarca numai daca s-a schimbat ceva si nu cat timp e deschis Editorul de canale.
#
# Fara enigma2 (probele de pe PC) lucrarile se pot rula direct cu lucreaza().

import os
import sys
import threading
import time

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C

INTERVAL_S = 24 * 3600
PRIMA_DUPA_PORNIRE_S = 90
PAS_S = 60              # de cat ori se uita ceasul zilnic daca a venit vremea, in secunde (ceasul receptorului poate sari)
PAUZE_DUPA_ESEC_S = (15 * 60, 3600, 3 * 3600)   # o improspatare cazuta se reia dupa atat (prima, a doua, apoi mereu a treia), nu peste 24 h:
                                                # serverele mari mai tac cateva zeci de secunde, iar lista si ghidul ramaneau vechi zile intregi
_REFACERE = "*refacere"  # in coada: numai buchetele din nou, dupa o stergere

_lacat = threading.Lock()
_coada = []
_automate = set()
_atasare_ceruta = False
_fir = None
_in_lucru = None
_rezultate = []         # [(sursa_id, mesaj sau "", schimbat)]
_ultimele = {}          # sursa_id -> mesajul ultimei incercari ("" = a mers): pagina web il citeste dupa ce s-a terminat
_de_incarcat = False
_ascultatori = []
_ceas = None
_ceas_zilnic = None
_ceas_surse = None
_surse_prezente = False
_erori_redare = []
_pornit = None          # time.monotonic() la porneste(): ghidul se cere o data dupa fiecare pornire a interfetei
_ghid_cerut = set()     # sursele al caror ghid s-a cerut de la pornire (direct sau dupa lista)
_motive = {}            # sursa_id -> motivul ultimei incercari cazute (motivCod), pentru ecranul si pagina web


def N_(text):
	return text


# VOD0112A (asistenta AS346, 01.12.2026, SF8008 0.8.0): trei surse noi au cazut si jurnalul spunea numai "EroareIptv", iar
# utilizatorul vedea doar "Serverul nu raspunde". Acum jurnalul are codul si felul caderii, fara adresa si fara datele de acces,
# iar ecranul si pagina web adauga motivul cand il stim (raspunsul HTTP, numele negasit, tacerea serverului).
T_MOTIV_ADRESA = N_("Motivul: serverul a răspuns cu codul %d, adresa nu mai există. Cere adresa nouă de la furnizor.")
T_MOTIV_COD = N_("Motivul: serverul a răspuns cu codul %d.")
T_MOTIV_DNS = N_("Motivul: numele serverului nu se găsește (DNS). Verifică adresa scrisă.")
T_MOTIV_TIMEOUT = N_("Motivul: serverul nu a răspuns la timp.")
T_MOTIV_REFUZAT = N_("Motivul: serverul a refuzat legătura. Verifică portul din adresă.")
T_MOTIV_INCHIS = N_("Motivul: serverul a închis legătura înainte să răspundă.")


def motivCod(e):
	"""Motivul unei EroareIptv, fara adresa si fara datele de acces: ("http", cod), ("dns",), ("timeout",), ("refuzat",), ("inchis",),
	("ssl",), ("format",), ("retea", felul exceptiei) sau ()."""
	cod = getattr(e, "cod", 0) or 0
	if cod:
		return ("http", int(cod))
	if getattr(e, "dns", False):
		return ("dns",)
	retea = getattr(e, "retea", "") or ""
	if retea in ("timeout", "refuzat", "inchis", "ssl"):
		return (retea,)
	if getattr(e, "mesaj", "") in (C.E_NU_E_LISTA, C.E_NU_E_CONT, C.E_NU_E_PORTAL, C.E_FARA_CANALE):
		return ("format",)
	return ("retea", retea) if retea else ()


def _ascii(text):
	import unicodedata
	return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def textJurnal(e):
	"""Randul din jurnal al unei surse cazute: felul, motivul si mesajul (fara diacritice), fara adresa."""
	m = motivCod(e)
	if not m:
		motiv = "fara alt motiv"
	elif m[0] == "http":
		motiv = "cod HTTP %d" % m[1]
	elif m[0] == "retea":
		motiv = "retea %s" % m[1]
	else:
		motiv = m[0]
	return "%s, %s, mesaj: %s" % (type(e).__name__, motiv, _ascii(getattr(e, "mesaj", "")))


def textMotiv(sursa_id, traduce=lambda x: x):
	"""Motivul ultimei caderi a sursei, tradus, pentru omul care a adaugat-o sau a schimbat-o; "" cand nu stim mai mult decat mesajul."""
	m = _motive.get(sursa_id) or ()
	if not m:
		return ""
	if m[0] == "http":
		return traduce(T_MOTIV_ADRESA if m[1] in (404, 410) else T_MOTIV_COD) % m[1]
	text = _TEXTE_MOTIV.get(m[0])
	# ssl, format, retea: mesajul de deasupra spune deja tot ce stim
	return traduce(text) if text else ""


_TEXTE_MOTIV = {"dns": T_MOTIV_DNS, "timeout": T_MOTIV_TIMEOUT, "refuzat": T_MOTIV_REFUZAT, "inchis": T_MOTIV_INCHIS}


def textPentruOm(sursa_id, mesaj, traduce=lambda x: x):
	"""Mesajul unei incercari cazute (tradus), cu motivul pe randul urmator cand il stim."""
	if not mesaj:
		return ""
	motiv = textMotiv(sursa_id, traduce)
	return traduce(mesaj) + ("\n" + motiv if motiv else "")


def eroareRedare(sid, mesaj, al_sursei=True):
	"""Omul afla de ce n-a pornit canalul; pe cartela sursei ramane numai ce e al sursei, un canal scos nu strica toata lista."""
	if al_sursei:
		I.actualizeazaSursa(sid, eroare=mesaj)
	with _lacat:
		if mesaj not in _erori_redare:
			_erori_redare.append(mesaj)
	trezeste()


# ------------------------------------------------------------------ trezirea firului enigma2 (PRF0212C)
# Pana la 0.8.0 ceasul _laTic (400 ms) mergea cat timp exista surse IPTV, si fara nimic de facut: 2,5 treziri pe secunda
# ale firului principal pe .129, cu televizorul pornit. Acum ceasul merge numai cat e ceva de facut (o lucrare, rezultatele
# ei, o reincarcare amanata, ghidul de anuntat sau de importat); ce vine din alte fire (o eroare de redare, ghidul gata)
# trezeste firul enigma2 printr-un pipe urmarit de eSocketNotifier (reactor.callFromThread nu trezeste prompt bucla
# imaginii, vezi capul fisierului), iar trezirea porneste ceasul. Fara pipe (probele, o eroare la facerea lui) ceasul
# merge ca inainte, cat exista surse.
_trezire = None   # (citire, scriere, notificator), facut pe firul enigma2


def trezeste():
	"""De pe orice fir: _laTic ruleaza curand pe firul enigma2, iar ceasul lui porneste."""
	t = _trezire
	if t is None:
		return
	try:
		os.write(t[1], b"x")
	except OSError:
		pass


def _pregatesteTrezirea():
	"""Pe firul enigma2, o singura data."""
	global _trezire
	if _trezire is not None or threading.current_thread() is not threading.main_thread():
		return
	try:
		from enigma import eSocketNotifier
	except ImportError:
		return
	try:
		citire, scriere = os.pipe()
		os.set_blocking(citire, False)
		os.set_blocking(scriere, False)
		notificator = eSocketNotifier(citire, 1)
		notificator.callback.append(_peTrezire)
	except Exception as e:
		_jurnal("fara pipe de trezire (%s): ceasul merge cat exista surse" % type(e).__name__)
		return
	_trezire = (citire, scriere, notificator)


def _peTrezire(evenimente=None):
	try:
		while os.read(_trezire[0], 256):
			pass
	except OSError:
		pass
	_pornesteCeasul()
	_laTic()


def _ghidPePrincipal():
	"""Ghidul are ceva de facut pe firul enigma2 (anuntul dupa un import, loturi in asteptare)."""
	try:
		from Components import HdsIptvEpg
		return HdsIptvEpg.areDeLucratPePrincipal()
	except (ImportError, AttributeError):
		return False


def _jurnal(text):
	print("[HdsIptvLucru] %s" % text)


def lucreaza(sursa_id, automat=False):
	"""O lucrare: aduce canalele sursei si scrie fisierele. Ruleaza pe firul de lucru, nu pe firul enigma2. -> (mesaj de eroare
	sau "", s-au schimbat buchetele)."""
	if sursa_id == _REFACERE:
		return "", _inLista() and I.scrieBuchete()
	s = I.sursa(sursa_id)
	if s is None:
		return "", False
	if s.get("neconectata"):
		# Numai o cerere explicita pentru aceasta sursa activeaza actualizarea zilnica.
		I.actualizeazaSursa(sursa_id, neconectata=False)
		s["neconectata"] = False
	# Only a new source or an explicit refresh may attach a missing root.
	initial = _inLista()
	if automat and not initial:
		return None, False
	def publish():
		global _atasare_ceruta
		nonlocal initial
		if initial and not _inLista():
			return False
		changed = I.scrieBuchete()
		if not initial and os.path.isfile(os.path.join(I.DIRECTOR, I.BUCHET_RADACINA)):
			with _lacat:
				_atasare_ceruta = True
			initial = True
			return True
		return changed
	def live_gata(canale):
		global _de_incarcat
		with I._LACAT:
			I.scrieCanale(sursa_id, I.pastreazaDinBuchete(sursa_id, canale))
			I.actualizeazaSursa(sursa_id, nou=False, canale=len(canale), eroare="")
			s["nou"] = False
			schimbat = publish()
		with _lacat:
			_de_incarcat = _de_incarcat or schimbat
		_jurnal("sursa %s: %d canale TV salvate, catalogul continua" % (sursa_id, len(canale)))
	try:
		try:
			from Components.config import config
			live_intai = bool(config.usage.hds_iptv_live_intai.value)
		except Exception:
			live_intai = False
		canale, info = C.aduce(s, canale_gata=live_gata) if live_intai and s.get("fel") == "m3u" else C.aduce(s)
	except C.EroareIptv as e:
		_jurnal("sursa %s: %s" % (sursa_id, textJurnal(e)))
		_motive[sursa_id] = motivCod(e)
		with I._LACAT:
			return (None, False) if _portalSchimbat(s) else _aEsuat(s, e.pentruOm(), e.expira)
	except Exception as e:
		# felul, nu textul: textul poate cuprinde adresa
		_jurnal("sursa %s: %s" % (sursa_id, type(e).__name__))
		_motive.pop(sursa_id, None)
		with I._LACAT:
			return (None, False) if _portalSchimbat(s) else _aEsuat(s, C.E_NU_RASPUNDE)
	_motive.pop(sursa_id, None)
	with I._LACAT:
		if _portalSchimbat(s):
			return None, False
		I.scrieCanale(sursa_id, I.pastreazaDinBuchete(sursa_id, canale))
		del canale
		C.cerePiconuri(s)
		catalog = info.pop("catalog", None)
		if catalog is not None:
			I.scrieCatalog(sursa_id, catalog)
		I.actualizeazaSursa(sursa_id, eroare="", ora=I.acum(), ora_incercare=I.acum(), nou=False, esecuri=0, **info)
	return "", publish()


def _portalSchimbat(s):
	"""Raspunsul inceput cu alte date nu rescrie canalele sau eroarea contului nou."""
	if s.get("fel") != "stalker":
		return False
	acum = I.sursa(s["id"]) or {}
	return _datePortal(s) != _datePortal(acum)


def _datePortal(s):
	return tuple(s.get(k) or "" for k in ("portal", "mac", "user_agent", "referer", "x_user_agent", "stb_type"))


def _aEsuat(s, mesaj, expira=0):
	"""O sursa abia scrisa care n-a mers niciodata nu ramane in lista: omul vede de ce si corecteaza. Una care a mers isi pastreaza
	canalele si arata eroarea."""
	if s.get("nou"):
		I.stergeSursa(s["id"])
		return mesaj, False
	info = {"expira": expira} if expira else {}
	esecuri = int(s.get("esecuri") or 0) + 1
	pauza = PAUZE_DUPA_ESEC_S[min(esecuri, len(PAUZE_DUPA_ESEC_S)) - 1]
	# ceasul zilnic reia sursa cand ora_incercare are INTERVAL_S in urma; o punem asa incat sa vina dupa pauza
	I.actualizeazaSursa(s["id"], eroare=mesaj, ora_incercare=I.acum() - INTERVAL_S + pauza, esecuri=esecuri, **info)
	return mesaj, False


def _bucla():
	global _fir, _in_lucru, _de_incarcat
	while True:
		with _lacat:
			if not _coada:
				_fir = None
				_in_lucru = None
				return
			_in_lucru = _coada.pop(0)
			automat = _in_lucru in _automate
			_automate.discard(_in_lucru)
		inceput = I.sursa(_in_lucru)
		mesaj, schimbat = lucreaza(_in_lucru, automat=True) if automat else lucreaza(_in_lucru)
		if mesaj is None:
			continue
		with I._LACAT:
			acum = I.sursa(_in_lucru)
			if inceput and acum and _portalSchimbat(inceput):
				with _lacat:
					_de_incarcat = _de_incarcat or schimbat
				continue
			with _lacat:
				_rezultate.append((_in_lucru, mesaj, schimbat))
				_ultimele[_in_lucru] = mesaj
				if schimbat:
					_de_incarcat = True
			trezeste()
		if not mesaj and _in_lucru != _REFACERE:
			s = I.sursa(_in_lucru)
			if s:
				try:
					from Components import HdsIptvEpg, HdsIptvSigle
					HdsIptvEpg.cere(s, None)
					HdsIptvSigle.cere(s, I.citesteCanale(s["id"]))
				except Exception as e:
					_jurnal("sigle/ghid: %s" % type(e).__name__)


def _pornesteFirul():
	global _fir
	with _lacat:
		if _fir is not None:
			return
		_fir = threading.Thread(target=_bucla, name="HdsIptvLucru")
		_fir.daemon = True
		_fir.start()


def inLucru(sursa_id=None):
	"""Se lucreaza acum (la sursa data, sau la oricare)."""
	with _lacat:
		if sursa_id is None:
			return _in_lucru is not None or bool(_coada)
		return _in_lucru == sursa_id or sursa_id in _coada


def cere(sursa_id, din_nou=False, automat=False):
	"""Sursa intra in coada, o singura data. Rezultatul il afla ascultatorii. din_nou: si daca tocmai se lucreaza la ea, fiindca ce se aduce
	acum a pornit cu setarile de dinainte."""
	with _lacat:
		if (din_nou or sursa_id != _in_lucru) and sursa_id not in _coada:
			_coada.append(sursa_id)
			if automat:
				_automate.add(sursa_id)
		if not automat:
			_automate.discard(sursa_id)
	_pornesteFirul()
	_pornesteCeasul()


def ultimulMesaj(sursa_id):
	return _ultimele.get(sursa_id, "")


def adaugaSiCere(s):
	"""Sursa scrisa de om: in lista, iar firul de lucru aduce canalele. -> sursa, sau None cand lista e plina."""
	with I._LACAT:
		veche = I.sursa(s["id"])
		portal_schimbat = bool(veche and s.get("fel") == "stalker" and _datePortal(veche) != _datePortal(s))
		if veche is None:
			s = dict(s, nou=True)
		rez = I.adaugaSursa(s)
		if rez is not None:
			C.reiaPortal(s)
			if portal_schimbat:
				with _lacat:
					_rezultate[:] = [r for r in _rezultate if r[0] != rez["id"]]
					_ultimele.pop(rez["id"], None)
	if rez is not None:
		if threading.current_thread() is threading.main_thread():
			_dupaAdaugare(rez["id"], portal_schimbat)
		else:
			from twisted.internet import reactor
			reactor.callFromThread(_dupaAdaugare, rez["id"], portal_schimbat)
	return rez


def _dupaAdaugare(sursa_id, portal_schimbat):
	"""Ceasurile si pornirea lucrului raman pe firul interfetei."""
	pornesteCeasulZilnic()
	if portal_schimbat:
		cere(sursa_id, din_nou=True)
	else:
		cere(sursa_id)


def verificaPlayerePortaluri():
	"""VOD0112A: canalele portalurilor Stalker au in buchete playerul de acum (HdsIptvSurse.playerBuchet: 5002 cat ServiceApp e
	incarcat si optiunea e Da). Dupa o pornire a interfetei in care ServiceApp a venit sau a plecat, buchetele se scriu din nou
	(numai ce s-a schimbat). Numai citiri: surse.json si capetele buchetelor portalului. -> True daca s-au cerut buchetele din nou."""
	for s in I.citesteSurse():
		if s.get("fel") != "stalker":
			continue
		acum = I.playerInBuchete(s)
		if acum is not None and acum != I.playerBuchet(s):
			_jurnal("portalul %s: buchetele din nou cu playerul %s" % (s["id"], I.playerBuchet(s)))
			cere(_REFACERE, din_nou=True)
			return True
	return False


def playerePortaluriSchimbate(*_argumente):
	"""Optiunea "Portalurile Stalker prin playerul 5002" s-a schimbat (UsageConfig, notificare): buchetele portalurilor din nou."""
	try:
		verificaPlayerePortaluri()
	except Exception as e:
		_jurnal("playerul portalurilor: %s" % type(e).__name__)


def cereToate():
	for s in I.citesteSurse():
		if not s.get("neconectata"):
			cere(s["id"])


def asculta(functie):
	if functie not in _ascultatori:
		_ascultatori.append(functie)


def nuAsculta(functie):
	if functie in _ascultatori:
		_ascultatori.remove(functie)


# ------------------------------------------------------------------ pe firul enigma2

def _editorDeschis():
	"""Editorul de canale tine in memorie buchetele citite: o reincarcare acum i-ar strica lista. Se asteapta inchiderea lui."""
	try:
		from Screens.InfoBar import InfoBar
		sesiune = InfoBar.instance.session
		ecrane = [sesiune.current_dialog] + [d[0] for d in sesiune.dialog_stack]
		return any(type(e).__name__.startswith("HdsEditorCanale") for e in ecrane if e is not None)
	except Exception:
		return False


def reincarca():
	"""Buchetele din nou in nucleu si indexul cautarii la zi. Pe firul enigma2."""
	global _atasare_ceruta
	with _lacat:
		attach = _atasare_ceruta
		_atasare_ceruta = False
	try:
		# A pending native reload must not undo an intervening removal in the editor.
		exists = os.path.isfile(os.path.join(I.DIRECTOR, I.BUCHET_RADACINA))
		if (attach and exists) or (not exists and not I.areSurse()):
			I.leagaIndex()
		from enigma import eDVBDB
		inceput = time.monotonic()
		eDVBDB.getInstance().reloadBouquets()
		_jurnal("buchetele reincarcate, %d ms" % ((time.monotonic() - inceput) * 1000))
	except Exception as e:
		_jurnal("reincarcarea: %s" % type(e).__name__)


def timpCitire(text):
	"""Cat sta fereastra de eroare: 12 s, sau mai mult la un text lung (cam 15 semne pe secunda), cel mult 25 s."""
	return max(12, min(25, len(text or "") // 15))


def _laTic():
	global _de_incarcat, _surse_prezente
	try:
		from Components import HdsIptvEpg
		HdsIptvEpg.notifica()
	except (ImportError, AttributeError):
		pass
	with _lacat:
		erori = list(_erori_redare)
		del _erori_redare[:]
		rezultate = list(_rezultate)
		del _rezultate[:]
		incarc = _de_incarcat and not _editorDeschis()
		if incarc:
			_de_incarcat = False
		gata = _in_lucru is None and not _coada and not _de_incarcat
	if incarc:
		reincarca()
	if erori:
		try:
			from Screens.InfoBar import InfoBar
			from Screens.MessageBox import MessageBox
			text = _(erori[0])
			# 0.7.7 (IPX): textul lung (de pilda conexiunile ocupate, ~300 de semne) sta mai mult, ca sa se poata citi; OK il inchide oricand
			InfoBar.instance.session.open(MessageBox, text, MessageBox.TYPE_ERROR, timeout=timpCitire(text))
		except Exception:
			pass
	if rezultate:
		try:
			from Components import HdsIptvAdrese
			if I.areSurse():
				HdsIptvAdrese.porneste()
		except Exception as e:
			_jurnal("adresa locala: %s" % type(e).__name__)
	for sursa_id, mesaj, schimbat in rezultate:
		for f in list(_ascultatori):
			try:
				f(sursa_id, mesaj, schimbat)
			except Exception as e:
				_jurnal("ascultator: %s" % type(e).__name__)
	if gata and not rezultate and _ceas is not None and not _ghidPePrincipal():
		if not I.areSurse():
			_surse_prezente = False
			_ceas.stop()
		elif _trezire is not None:
			# nimic de facut: ceasul porneste din nou la cere(), la trezire (eroare de redare, ghid gata) sau la paza listei
			_ceas.stop()


def _pornesteCeasul():
	global _ceas
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _ceas is None:
		_ceas = eTimer()
		_ceas.callback.append(_laTic)
	_pregatesteTrezirea()
	_ceas.start(400, False)
	if _ceas_zilnic is None and I.areSurse():
		pornesteCeasulZilnic()


def stergeSiReface(sursa_id):
	"""Sterge o sursa si reface buchetele pe firul de lucru; canalele ei dispar din 'IPTV'. -> True daca era."""
	if not I.stergeSursa(sursa_id):
		return False
	cere(_REFACERE)
	return True


def aplicaAscunse(sursa_id, ascunse):
	"""Omul a ales ce grupe se vad: lista de canale se reface pe loc din ce e pe disc, apoi, daca reapare ceva sau daca lista fusese
	taiata la plafon, se aduce din nou, ca sa intre ce nu era acolo."""
	s = I.sursa(sursa_id)
	if s is None:
		return False
	vechi = set(s.get("ascunse") or ())
	ascunse = set(ascunse)
	if ascunse == vechi:
		return True
	I.actualizeazaSursa(sursa_id, ascunse=sorted(ascunse))
	cere(_REFACERE, True)
	if vechi - ascunse or s.get("taiate"):
		cere(sursa_id, True)
	return True


def _zilnic():
	"""Fiecare sursa o data pe zi, dupa ceasul receptorului (se uita o data pe minut). Ghidul TV sta in memoria interfetei si nu
	trece de o repornire a ei, iar el vine numai dupa lista: cand lista nu e de adus, ghidul se cere singur, o data, la
	PRIMA_DUPA_PORNIRE_S dupa pornire (altfel ramanea gol pana la improspatarea de a doua zi)."""
	acum = time.time()
	if not _inLista():
		I.scriePorniri()
		return
	for s in I.citesteSurse():
		if s.get("neconectata"):
			continue
		ultima = s.get("ora_incercare") or 0
		if not 0 <= acum - ultima < INTERVAL_S:
			cere(s["id"], automat=True)
			_ghid_cerut.add(s["id"])
		elif s["id"] not in _ghid_cerut and _pornit is not None and time.monotonic() - _pornit >= PRIMA_DUPA_PORNIRE_S:
			_ghid_cerut.add(s["id"])
			if not I.optiune("ghid_pornire"):
				continue
			try:
				from Components import HdsIptvEpg
				# PRF0112C: dupa o repornire a interfetei ghidul vine intai din copia lui (HdsIptvEpg._reiaCopia)
				HdsIptvEpg.cere(dict(s, _din_copie=True), None)
			except Exception as e:
				_jurnal("ghid: %s" % type(e).__name__)
	# timpii de pornire tinuti in memorie: pe disc cel mult o data la HdsIptvSurse.SCRIERE_PORNIRI_S
	I.scriePorniri()
	# cautarea canalelor 4K reale, o data pe saptamana, cand omul nu se uita la un canal de internet (Components/HdsIptv4K.py)
	if _pornit is not None and time.monotonic() - _pornit >= 2 * PRIMA_DUPA_PORNIRE_S:
		try:
			from Components import HdsIptv4K as K
			if not _in_lucru and not _coada and K.deRulat() and not K.omulSeUita():
				K.porneste()
		except Exception as e:
			_jurnal("4K: %s" % type(e).__name__)
	try:
		pazaListei()
	except Exception as e:
		_jurnal("paza listei: %s" % type(e).__name__)


# An absent file or index entry is a deletion, not a repair request.
LINISTE_S = 30


def _inLista():
	return I.radacinaInLista()


def _modul(nume):
	"""Un modul al imaginii numai daca e deja incarcat (importul sau editorul nu pot lucra fara el); nimic nou incarcat."""
	return sys.modules.get(nume)


def _listaInLucru():
	"""Importul imaginii (si listele de pe internet, prin zavorul lui) sau editorul de canale, pe televizor sau in web."""
	imp = _modul("Components.HdsImportSurse")
	try:
		if imp is not None and imp.ocupat():
			return True
	except Exception:
		pass
	ed = _modul("Components.HdsEditorCanale")
	try:
		if ed is not None and ed.sesiune() is not None:
			return True
	except Exception:
		pass
	return _editorDeschis()


def radacinaStricata(cale):
	"""EDC1312A (13.12.2026, EDT0712A C1/C6): radacina IPTV trecuta printr-un editor de pe PC. dreamboxEDIT nu stie buchete in
	buchete: arunca toate randurile FROM BOUQUET "subbouquet.hdsiptv_*" si lasa numai #NAME si marcajele surselor (IPTV gol).
	E-Channelizer le pastreaza, dar muta marcajele surselor sus, toate odata (grupele nu mai stau sub sursa lor). Imaginea
	scrie fiecare marcaj de sursa urmat de grupele ei, iar cu o singura grupa canalele stau direct in radacina. Ca ce scrie
	imaginea singura sa nu para stricat (surse fara canale, o sursa cu toate grupele goale): „fara grupe” numai cu grupe ramase
	pe disc (scrieBuchete le sterge pe cele nefolosite; editorul le lasa orfane), „mutate sus” numai cu un marcaj care are numele
	in randul SERVICE (imaginea il scrie gol, cu numele numai in #DESCRIPTION; editoarele il pun acolo). -> motivul (text scurt
	pentru jurnal) sau "" cand radacina e in forma imaginii."""
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape") as f:
			toate = [r.strip() for r in f]
	except (IOError, OSError):
		return ""
	nume = next((r[6:].strip() for r in toate if r.startswith("#NAME ")), None)
	randuri = [r for r in toate if r.startswith("#SERVICE")]
	grupe = canale = marcaje = 0
	despartite = False   # o grupa intre doua marcaje: sursele stau fiecare cu grupele ei
	grupa_dupa_marcaj = False
	numite = False       # un marcaj cu numele in randul SERVICE: rescris de altcineva decat imaginea
	# EDC1312A-3 (13.12.2026, proba cu E-Channelizer adevarat pe .133): E-Channelizer pastreaza grupele, dar scoate toate
	# #DESCRIPTION de dupa ele (numele grupelor) si pune in #NAME numele luat din bouquets.tv. Imaginea scrie mereu
	# „#NAME IPTV” si fiecare grupa cu #DESCRIPTION (_rand), deci grupe fara niciun nume = rescrisa de editor.
	cu_nume = sum(1 for i, r in enumerate(toate) if r.startswith("#SERVICE") and "FROM BOUQUET" in r
		and i + 1 < len(toate) and toate[i + 1].startswith("#DESCRIPTION"))
	for r in randuri:
		ref = r[8:].lstrip(": ")
		if "FROM BOUQUET" in ref:
			grupe += 1
			grupa_dupa_marcaj = grupa_dupa_marcaj or bool(marcaje)
		elif ref.startswith("1:64:"):
			despartite = despartite or grupa_dupa_marcaj
			marcaje += 1
			numite = numite or bool(":".join(ref.split(":")[11:]).strip())
		else:
			canale += 1
	if not grupe and not canale:
		try:
			orfane = any(n.startswith(I.PREFIX_GRUPA) for n in os.listdir(os.path.dirname(cale) or "."))
		except OSError:
			orfane = False
		return "fara grupe" if orfane else ""
	if marcaje >= 2 and grupe and not canale and not despartite and numite:
		return "marcajele surselor mutate sus"
	if grupe and not cu_nume:
		return "grupele fara nume"
	if grupe and nume is not None and nume != I.NUME_RADACINA:
		return "alt nume al radacinii"
	return ""


def pazaListei():
	"""Clean a dangling description only while the managed root is still present."""
	global _de_incarcat
	if not I.areSurse() or not _inLista() or _listaInLucru():
		return ""
	with _lacat:
		if _in_lucru is not None or _coada or _de_incarcat:
			return ""
	try:
		if time.time() - os.stat(os.path.join(I.DIRECTOR, "bouquets.tv")).st_mtime < LINISTE_S:
			return ""
		if I.curataDescriereaIndexului():
			with _lacat:
				_de_incarcat = True
			_pornesteCeasul()
			return "legare"
	except OSError:
		pass
	return ""


def porneste():
	"""Memoria buchetelor; cu surse, si adresa locala si ceasul zilnic."""
	global _ceas_zilnic, _pornit, _surse_prezente
	_pornesteCeasulSurse()
	_pornit = time.monotonic()
	I.pornesteMemoriaOm()
	C.pornestePiconuri()
	try:
		I.scoateSetarileVechi()
	except Exception as e:
		_jurnal("setarile vechi: %s" % type(e).__name__)
	# adresele puse de om in /etc/enigma2/iptv.txt (prin FTP) se iau singure, si cand nu e inca nicio sursa
	try:
		from Components import HdsIptvFisier
		HdsIptvFisier.porneste()
	except Exception as e:
		_jurnal("fisierul cu adrese: %s" % type(e).__name__)
	if not I.areSurse(verifica=True):
		return
	try:
		I.reparaDrepturi()
	except OSError as e:
		_jurnal("drepturile dosarului: %s" % type(e).__name__)
	from Components import HdsIptvAdrese
	HdsIptvAdrese.porneste()
	_pornesteCeasul()
	pornesteCeasulZilnic()
	_surse_prezente = True
	# dupa pluginuri (mytest.py le citeste inainte): ServiceApp incarcat sau nu, playerul portalurilor Stalker din buchete
	playerePortaluriSchimbate()


def _verificaSurse():
	"""Descopera si un fisier pus din afara dupa pornirea fara surse."""
	I.verificaSurseFundal()
	_aplicaPrezentaSurse()


def _aplicaPrezentaSurse():
	global _surse_prezente
	prezente = I.areSurse()
	if prezente and not _surse_prezente:
		try:
			from Components import HdsIptvAdrese
			HdsIptvAdrese.porneste()
			_pornesteCeasul()
			pornesteCeasulZilnic()
		except Exception as e:
			_jurnal("prezenta surselor: %s" % type(e).__name__)
			return
	_surse_prezente = prezente


def _pornesteCeasulSurse():
	global _ceas_surse
	if _ceas_surse is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		return
	_ceas_surse = eTimer()
	_ceas_surse.callback.append(_verificaSurse)
	_ceas_surse.start(30000, False)


def pornesteCeasulZilnic():
	global _ceas_zilnic
	if _ceas_zilnic is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		return
	_ceas_zilnic = eTimer()
	_ceas_zilnic.callback.append(_zilnic)
	_ceas_zilnic.start(PAS_S * 1000, False)
