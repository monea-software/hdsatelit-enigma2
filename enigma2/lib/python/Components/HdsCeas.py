# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCeas.py: ceasul receptorului (NTP, ora din transponder, fake-hwclock).
#
# De ce: fara ceas hardware, ceasul pleca la fiecare pornire de la o ora veche si ramanea asa (ore in urma).
#   - Receptorul nu are ceas hardware (RTC): la pornire ora vine din /etc/fake-hwclock.data, adica ultima ora salvata. Ea se
#     salva numai la oprirea curata (rc0/rc6), iar dupa o scoatere din priza ramanea ora de la construirea imaginii.
#   - NTP nu mergea deloc: nimic nu il pornea, iar ecranul „Data si ora” chema `ntpdate`, care nu e in imagine.
#   - Ora din transponder nu muta ceasul: lib/dvb/dvbtime.cpp credea buna ora din fake-hwclock (e dupa 2004) si salva
#     diferenta drept „corectie”. Reparat in C++ (m_time_confirmed, hdsConfirmTime).
#
# Ce face acest modul:
#   1. Setarile (config.hds_time; aceleasi chei ca in vechiul Screens/Time.py, ca setarile salvate sa ramana):
#        sync_mode  „auto” (implicit): Internet (NTP), iar cat NTP nu a reusit in ultimele NTP_RECENT_S secunde, ora din
#                   transponder; „ntp”: numai Internet; „dvb”: numai transponderul. „manual” (vechi, nu facea nimic) nu
#                   mai exista: o valoare salvata „manual” devine „auto” (ConfigSelection.setValue).
#        ntp_server serverul NTP.
#   2. Sincronizarea NTP la pornire si periodic, FARA sa opreasca pornirea: procesul (ntpdate daca exista, altfel ntpd din
#      BusyBox cu -n -q) ruleaza prin eConsoleAppContainer, adica in afara firului principal, si e oprit dupa
#      TIMP_MAXIM_NTP_S secunde (plasa: ntpd -q din BusyBox se opreste singur cu SIGALRM, adica codul 142, cand serverul
#      nu raspunde in 10 s; networking/ntpd.c, alarm(10)). Fara retea: incercari din ce in ce mai rare (INCERCARI_S), apoi
#      la 15 minute; dupa o reusita, la DUPA_SUCCES_S. Dupa o incercare nereusita urmatoarea merge la alt server
#      (serverIncercare: serverul ales, apoi SERVERE_REZERVA, pe rand); dupa o reusita iar serverul ales (0.7.8, GBT:
#      asistenta 751207, Germania, ro.pool.ntp.org fara raspuns de trei ori la rand dupa pornire).
#   7. Dupa o oprire brusca (0.7.8, GBT): hds-jurnal lasa in SEMN_OPRIRE_BRUSCA (RAM) ora ultimului semn de viata de
#      dinainte (ultimul rand al interfetei si al jurnalului sistemului). La prima ora sigura a pornirii, randOprireBrusca
#      scrie in hds-caderi.log cat a stat receptorul fara nucleu pornit: pana la pornirea nucleului (ora sigura minus
#      uptime). Dupa reset ceasul pornirii vine din fake-hwclock, deci abia acum se poate socoti; o repornire a placii
#      (ceasul de garda, nucleul) revine in 1-2 minute, o pauza mai lunga inseamna curentul oprit, butonul de pornire sau o
#      pornire oprita inainte de nucleu (asistenta 751207: 5 reporniri dure intr-o ora, fara nicio urma).
#   3. Dupa o reusita: C++ afla ca ora e buna (eDVBLocalTimeHandler.hdsConfirmTime: primul transponder nu o mai muta,
#      EPG-ul afla), ora se salveaza in fake-hwclock, iar in „auto” ora din transponder se opreste cat NTP e proaspat.
#   4. fake-hwclock salvat periodic (SALVARE_S), dupa fiecare sincronizare si la iesirea enigma2 (mytest.py), numai cand
#      ora e sigura (vezi mai jos), in formatul scriptului din OE (`date -u '+%Y-%m-%d %H:%M:%S'`), atomic (.nou + fsync
#      + rename). Fara „force” nu se scrie o ora mai veche decat cea salvata (ca `fake-hwclock save`); ora sigura se
#      scrie oricum.
#   5. Starea pentru ecranul „Data si ora” (Screens/Time.py) si pagina web /clock (HdsWebControl/ceas_web.py).
#   6. A treia sursa, ora prin HTTPS de la serverul nostru (din 0.7.6, CLK; greseala 1265: un Ustym 4K PRO a ramas cu ~4 h
#      48 min in urma, fara NTP si fara satelit): dupa FIECARE incercare NTP nereusita, cat ora nu e sigura si sursa e
#      "auto" sau "ntp", o cerere HEAD catre ADRESA_HTTPS (feedul nostru), pe un fir. Din antetul Date al raspunsului
#      (orice cod HTTP, si 403/404 il au) plus jumatate din timpul dus-intors se afla ora serverului. Peste PRAG_HTTPS_S
#      ceasul se muta (time.clock_settime); peste sau sub prag, ora devine sigura ca dupa NTP (hdsConfirmTime, ora sigura
#      salvata), deci reincercarile se opresc singure. Nicio setare noua si niciun temporizator in plus: cel mult o
#      cerere pe incercare NTP nereusita (pasii INCERCARI_S, apoi la 15 minute), niciuna dupa ce ora e sigura.
#      Certificatul: ca ora sa poata fi citita si cu ceasul gresit cu ani, contextul (contextHttps) verifica lantul si
#      numele serverului, dar nu si datele de valabilitate (X509_V_FLAG_NO_CHECK_TIME din OpenSSL, numai pentru cererea
#      asta). Cand steagul nu se poate pune, sursa nu se foloseste deloc (niciodata fara verificare).
#      Ora din transponder ramane pornita in "auto" (ora HTTPS are pasul de o secunda; transponderul o potriveste,
#      lib/dvb/dvbtime.cpp, POTRIVIRE).
#
# Ora sigura si ora provizorie: ora de la UN SINGUR transponder e PROVIZORIE (lib/dvb/dvbtime.cpp,
# hdsceas::decide); devine SIGURA numai prin NTP, RTC sau doua multiplexuri diferite de acord. De aici:
#   - fake-hwclock (si ORA SIGURA SALVATA, CALE_ORA_SIGURA, citita de C++ la pornire drept limita de jos) se scriu NUMAI
#     cand ora e sigura: periodic, la iesire si pe loc la trecerea la ora sigura (semnalul m_timeUpdated). Cat ora e
#     provizorie nu se scrie nimic. Imaginea nu mai are scriptul de oprire /etc/rc0.d si rc6.d/K25fake-hwclock, care
#     scria orice ora (meta-local, fake-hwclock.bbappend), deci salvarile de aici sunt singurele. Ora sigura se scrie
#     „fortat” (e mai buna decat orice ora salvata inainte, chiar din viitor, de exemplu una pusa cu mana cu
#     `fake-hwclock save` sau ramasa de la o imagine mai veche).
#   - starea (provizorie, sigura si de unde) se vede pe ecranul „Data si ora” si in /clock.
#
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC il folosesc direct.

import calendar
import os
import re
import time
import threading
import _thread

CALE_FAKE_HWCLOCK = "/etc/fake-hwclock.data"
CALE_ORA_SIGURA = "/etc/hds-ora-sigura.data"   # aceeasi cale ca HDS_ORA_SIGURA din lib/dvb/dvbtime.cpp
FORMAT_FAKE_HWCLOCK = "%Y-%m-%d %H:%M:%S"

# starile orei, ca in lib/dvb/dvbtime.h (hdsceas::Stare, eDVBLocalTimeHandler.hdsTimeState())
NECUNOSCUTA, SALVATA, PROVIZORIE, SIGURA_INTERNET, SIGURA_TRANSPONDERE, SIGURA_RTC = range(6)
NUME_STARI = ("necunoscuta", "salvata", "provizorie", "sigura_internet", "sigura_transpondere", "sigura_rtc")

PROGRAME_NTPDATE = ("/usr/bin/ntpdate", "/usr/sbin/ntpdate")
PROGRAME_NTPD = ("/usr/sbin/ntpd", "/usr/bin/ntpd", "/sbin/ntpd", "/bin/ntpd")

PRIMA_INCERCARE_S = 0            # reteaua este deja pornita; reluarile acopera legatura intarziata
INCERCARI_S = (20, 40, 80, 160, 300, 600, 900)   # dupa esecuri la rand; apoi la fiecare 900 s
DUPA_SUCCES_S = 3600             # sincronizarea periodica
NTP_RECENT_S = 3 * 3600          # in „auto”, ora din transponder sta oprita cat ultima reusita NTP e mai noua de atat
TIMP_MAXIM_NTP_S = 30            # procesul NTP se opreste dupa atat
COD_NTP_FARA_RASPUNS = 142       # ntpd -q din BusyBox: SIGALRM (128 + 14) dupa 10 s fara niciun raspuns
NTP_FARA_RASPUNS_S = 10
# dupa o incercare nereusita, pe rand (serverul ales ramane primul si revine dupa o reusita)
SERVERE_REZERVA = ("pool.ntp.org", "time.cloudflare.com", "time.google.com")
SEMN_OPRIRE_BRUSCA = "/var/run/hds-oprire-brusca"   # scris de hds-jurnal (stratul) dupa o oprire necurata
CADERI = "/home/root/logs/hds-caderi.log"
SALVARE_S = 30 * 60              # fake-hwclock salvat periodic
SALVARE_OPRIRE_S = 2.0           # discul blocat nu tine firul care inchide interfata

MODURI = ("auto", "ntp", "dvb")
MOD_IMPLICIT = "auto"


def N_(text):
	"""Marcaj de catalog, tradus de ConfigSelection sau de pagina web la afisare."""
	return text


SERVERE = (
	("ro.pool.ntp.org", N_("ro.pool.ntp.org (România)")),
	("europe.pool.ntp.org", N_("europe.pool.ntp.org (Europa)")),
	("pool.ntp.org", N_("pool.ntp.org (Global)")),
	("time.cloudflare.com", "time.cloudflare.com"),
	("time.google.com", "time.google.com"),
)
SERVER_IMPLICIT = "ro.pool.ntp.org"

# a treia sursa: ora din antetul Date al serverului nostru (punctul 6 din cap)
ADRESA_HTTPS = "https://stb.hdsatelit.com/feed/"
GAZDA_HTTPS = "stb.hdsatelit.com"
PROGRAM_HTTPS = "https"          # ultima["program"] / https["program"]: ora a venit prin HTTPS, nu prin NTP
AGENT_HTTPS = "hdsatelit-receptor/1"   # ca HdsLoculInternet.AGENT
PRAG_HTTPS_S = 120               # ceasul se muta numai peste atat (ca hdsceas::TOLERANTA_S din lib/dvb/dvbtime.h)
TIMP_CERERE_HTTPS_S = 10
DUS_INTORS_MAXIM_S = 10          # un raspuns mai lent nu da o ora destul de buna
X509_V_FLAG_NO_CHECK_TIME = 0x200000   # OpenSSL >= 1.1.0: lantul si numele verificate, datele de valabilitate nu


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCeas] %s" % text)


def textMod(mod):
	return {
		"auto": _("Internet, apoi transponder"),
		"ntp": _("Numai Internet (NTP)"),
		"dvb": _("Numai transponder (satelit, cablu)"),
	}.get(mod, mod)


def alegeriMod():
	return [(m, textMod(m)) for m in MODURI]


def serverValid(server):
	"""Un nume de gazda sau o adresa, fara nimic altceva: merge ca un singur argument, fara interpretor de comenzi."""
	import re
	return bool(server) and re.match(r"^[A-Za-z0-9][A-Za-z0-9.:\-]{0,252}$", server) is not None


def initConfig():
	"""config.hds_time.sync_mode si .ntp_server (aceleasi chei ca inainte). Se poate chema de oricate ori."""
	from Components.config import config
	if "hds_time" in config.content.items:
		return
	from Components.config import ConfigSubsection, ConfigSelection, ConfigYesNo
	config.hds_time = ConfigSubsection()
	config.hds_time.sync_mode = ConfigSelection(default=MOD_IMPLICIT, choices=alegeriMod())
	config.hds_time.ntp_server = ConfigSelection(default=SERVER_IMPLICIT, choices=list(SERVERE))
	config.hds_time.ntp_tara = ConfigYesNo(default=False)
	config.hds_time.ora_12 = ConfigYesNo(default=False)


def serverTara(tara):
	"""Pool regional dintr-un cod ISO; fara tara verificata se foloseste pool-ul global."""
	if isinstance(tara, str) and len(tara) == 2 and tara.isascii() and tara.isalpha():
		return tara.lower() + ".pool.ntp.org"
	return "pool.ntp.org"


def taraNtp():
	"""Numai raspunsuri deja primite la geolocalizare; nu porneste cereri sau citiri de disc."""
	try:
		from Components import HdsLimbaTara
		tara = HdsLimbaTara.stare().get("tara")
		if tara:
			return tara
	except (ImportError, AttributeError):
		pass
	try:
		import json
		from Components import HdsFusTara
		raspuns = HdsFusTara.stare().get("raspuns")
		if raspuns and raspuns[0] == 200:
			return json.loads(raspuns[1]).get("tara", "")
	except (ImportError, AttributeError, ValueError, TypeError):
		pass
	return ""


def _config():
	from Components.config import config
	initConfig()
	return config.hds_time


# ---------------------------------------------------------------- fake-hwclock

def salveazaCeas(acum=None, cale=None, forteaza=False):
	"""Scrie ora de acum (UTC) in fake-hwclock, in formatul scriptului din OE, atomic. Fara `forteaza` nu scrie o ora
	mai veche decat cea deja salvata (ca `fake-hwclock save`: ora salvata e limita de jos a orei reale la urmatoarea
	pornire). Intoarce (scris, motiv)."""
	cale = cale or CALE_FAKE_HWCLOCK
	acum = time.time() if acum is None else acum
	text = time.strftime(FORMAT_FAKE_HWCLOCK, time.gmtime(acum))
	if not forteaza:
		vechi = citesteCeasSalvat(cale)
		if vechi is not None and vechi > acum:
			return False, "ora salvata (%s) e dupa ora de acum" % time.strftime(FORMAT_FAKE_HWCLOCK, time.gmtime(vechi))
	nou = cale + ".nou"
	try:
		with open(nou, "w") as f:
			f.write(text + "\n")
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except (OSError, IOError) as e:
		try:
			os.remove(nou)
		except OSError:
			pass
		return False, str(e)
	try:
		fd = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except (OSError, AttributeError):
		pass
	return True, text


def citesteCeasSalvat(cale=None):
	"""Ora din fake-hwclock (secunde UTC) sau None."""
	import calendar
	cale = cale or CALE_FAKE_HWCLOCK
	try:
		with open(cale, "r") as f:
			text = f.read(64).strip()
		return calendar.timegm(time.strptime(text, FORMAT_FAKE_HWCLOCK))
	except (OSError, IOError, ValueError):
		return None


# ---------------------------------------------------------------- sincronizarea

def comandaNtp(server, exista=None):
	"""argv pentru eConsoleAppContainer.execute (programul, argv0, argumente) sau None cand nu exista niciun program.
	ntpdate: -b muta ceasul dintr-o data, -u port neprivilegiat, -t 5 secunde pe raspuns. ntpd din BusyBox: -n in
	prim-plan, -q iese dupa ce a pus ora (la o diferenta mare o muta dintr-o data), -p serverul."""
	exista = exista or (lambda cale: os.access(cale, os.X_OK))
	for p in PROGRAME_NTPDATE:
		if exista(p):
			return (p, p, "-b", "-u", "-t", "5", server)
	for p in PROGRAME_NTPD:
		if exista(p):
			return (p, p, "-n", "-q", "-p", server)
	return None


def contextHttps(ssl_=None):
	"""Contextul TLS al cererii de ora: certificatul cerut, lantul pana la o autoritate cunoscuta si numele serverului
	verificate, NUMAI datele de valabilitate nu (ceasul de verificat e chiar cel gresit). Arunca cand steagul nu se poate
	pune: atunci sursa HTTPS nu se foloseste (nu exista cale fara verificare)."""
	if ssl_ is None:
		import ssl as ssl_
	ctx = ssl_.create_default_context()
	ctx.check_hostname = True
	ctx.verify_mode = ssl_.CERT_REQUIRED
	ctx.verify_flags = ctx.verify_flags | X509_V_FLAG_NO_CHECK_TIME
	if not (int(ctx.verify_flags) & X509_V_FLAG_NO_CHECK_TIME) or not ctx.check_hostname or \
			ctx.verify_mode != ssl_.CERT_REQUIRED:
		raise ValueError("verificarea fara data nu se poate pune")
	return ctx


def dataDinAntet(text):
	"""Antetul HTTP Date (RFC 7231, de pilda "Sun, 15 Nov 2026 08:43:12 GMT") in secunde UTC, sau None."""
	if not text:
		return None
	try:
		from email.utils import parsedate_tz, mktime_tz
		t = parsedate_tz(str(text).strip())
		return None if t is None else int(mktime_tz(t))
	except (TypeError, ValueError, OverflowError):
		return None


# motivele nereusitei, pentru om (ecranul "Data si ora", /clock)
def _motivHttps(cod):
	return {
		"context": _("Certificatul nu se poate verifica pe acest receptor fără oră."),
		"certificat": _("Certificatul serverului nu a trecut verificarea."),
		"retea": _("Serverul HD Satelit nu a răspuns (fără rețea sau fără acces la Internet)."),
		"lent": _("Serverul HD Satelit a răspuns prea încet pentru o oră exactă."),
		"fara_data": _("Răspunsul serverului nu are ora."),
		"ceas": _("Ceasul receptorului nu a putut fi mutat."),
	}.get(cod, cod)


def citesteDataHttps(adresa=None, timp=TIMP_CERERE_HTTPS_S, mono=None, deschide=None, context=None):
	"""Blocanta, numai pe fir. O cerere HEAD; -> {"ok": True, "ora_server": ..., "mono": ..., "dus_intors": ...}
	(ora serverului la clipa `mono` a ceasului monoton, cand a sosit raspunsul) sau {"ok": False, "cod": ..., "detaliu": ...}.
	Antetul Date are pasul de o secunda (ora serverului e in [Date, Date + 1)): mijlocul, plus jumatate din dus-intors."""
	mono = mono or time.monotonic
	adresa = adresa or ADRESA_HTTPS
	try:
		ctx = context if context is not None else contextHttps()
	except Exception as e:
		return {"ok": False, "cod": "context", "detaliu": "%s: %s" % (type(e).__name__, e)}
	try:
		from urllib.request import Request, urlopen
		from urllib.error import HTTPError
	except ImportError:  # Python 2, numai pe PC
		from urllib2 import Request, urlopen, HTTPError
	if deschide is None:
		def deschide(cerere, timp_, ctx_):
			return urlopen(cerere, timeout=timp_, context=ctx_)
	cerere = Request(adresa, headers={"User-Agent": AGENT_HTTPS, "Accept-Encoding": "identity"})
	cerere.get_method = lambda: "HEAD"
	m0 = mono()
	try:
		r = deschide(cerere, timp, ctx)
		try:
			antet = r.headers.get("Date")
		finally:
			r.close()
	except HTTPError as e:
		# 3xx ramas, 403, 404, 5xx: raspunsul serverului are tot antetul Date
		antet = e.headers.get("Date") if getattr(e, "headers", None) is not None else None
	except Exception as e:
		fel = None
		try:
			from Components import HdsCeasHttps
			fel = HdsCeasHttps.felCertificat(e)
		except Exception:
			fel = "certificat" if "certif" in str(e).lower() else None
		return {"ok": False, "cod": "certificat" if fel else "retea", "detaliu": "%s: %s" % (type(e).__name__, e)}
	m1 = mono()
	dus_intors = m1 - m0
	if dus_intors > DUS_INTORS_MAXIM_S:
		return {"ok": False, "cod": "lent", "detaliu": "%.1f s" % dus_intors}
	data = dataDinAntet(antet)
	if data is None:
		return {"ok": False, "cod": "fara_data", "detaliu": repr(antet)[:80]}
	return {"ok": True, "ora_server": data + 0.5 + dus_intors / 2.0, "mono": m1, "dus_intors": dus_intors}


def oraPornirii(cale="/run/hds-ceas-pornire.json", boot="/proc/sys/kernel/random/boot_id", mono=None, perete=None):
	"""Numai confirmarea acestei porniri, inca proaspata si potrivita cu ceasul actual."""
	import json
	try:
		with open(cale) as f:
			r = json.load(f)
		with open(boot) as f:
			identitate = f.read().strip()
		varsta = (time.monotonic() if mono is None else mono) - float(r["mono"])
		acum = time.time() if perete is None else perete
		if r.get("boot") == identitate and r.get("sursa") in ("ntp", "https") and 0 <= varsta <= 120 and \
				abs(acum - float(r["ora"]) - varsta) <= 2:
			return r
	except (OSError, ValueError, TypeError, KeyError):
		pass
	return None


def puneCeas(secunde):
	"""Muta ceasul sistemului (CLOCK_REALTIME) la `secunde` UTC. Arunca la esec."""
	time.clock_settime(time.CLOCK_REALTIME, float(secunde))


def _firNou(functie):
	import threading
	t = threading.Thread(target=functie, name="HdsCeasHttps")
	t.daemon = True
	t.start()


def _peFirulPrincipal(functie):
	import threading
	principal = getattr(threading, "main_thread", None)
	if principal is not None and threading.current_thread() is principal():
		functie()
		return
	from twisted.internet import reactor
	reactor.callFromThread(functie)


class Executor(object):
	"""porneste(argv, la_final) -> obiect cu opreste(); la_final(cod) vine pe firul enigma2. Fara interpretor de comenzi."""

	def porneste(self, argv, la_final):
		from enigma import eConsoleAppContainer
		c = eConsoleAppContainer()

		def inchis(cod):
			del c.appClosed[:]
			la_final(cod)

		c.appClosed.append(inchis)
		if c.execute(*argv):
			del c.appClosed[:]
			return None
		return c


def _timerEnigma():
	from enigma import eTimer
	return eTimer()


def _handler():
	try:
		from enigma import eDVBLocalTimeHandler
		return eDVBLocalTimeHandler.getInstance()
	except Exception:
		return None


def stareOra(h):
	"""Starea orei din C++ (NECUNOSCUTA .. SIGURA_RTC) sau None cand nu se poate afla."""
	if h is None:
		return None
	try:
		cod = int(h.hdsTimeState())
		return cod if 0 <= cod < len(NUME_STARI) else None
	except Exception:
		return None


def oraSigura(h):
	"""Ora e sigura (NTP, doua transpondere sau RTC)? Fara raspuns de la C++: nu (nu se scrie nimic)."""
	cod = stareOra(h)
	if cod is not None:
		return cod >= SIGURA_INTERNET
	try:
		return h is not None and bool(h.hdsTimeConfirmed())
	except Exception:
		return False


_lacatOrdine = threading.Lock()
_lacatSalvare = threading.Lock()
_serieSalvare = 0
_ultimeleSalvari = {}
_cereriSalvare = {}
_salvareInCurs = False


def _ordineSalvare():
	global _serieSalvare
	with _lacatOrdine:
		_serieSalvare += 1
		return _serieSalvare


def salveazaOraSigura(acum=None, cale_ceas=None, cale_sigura=None, _ordine=None):
	"""Ora de acum, stiuta sigura, in fake-hwclock (ceasul de la pornire) si in CALE_ORA_SIGURA (limita de jos a lui
	C++ la pornire), amandoua „fortat”. Intoarce (scris, motiv)."""
	acum = time.time() if acum is None else acum
	cheie = (cale_ceas or CALE_FAKE_HWCLOCK, cale_sigura or CALE_ORA_SIGURA)
	ordine = _ordineSalvare() if _ordine is None else _ordine
	with _lacatSalvare:
		if ordine < _ultimeleSalvari.get(cheie, -1):
			return True, "inlocuita de o salvare mai noua"
		if cheie not in _ultimeleSalvari and len(_ultimeleSalvari) >= 64:
			_ultimeleSalvari.pop(next(iter(_ultimeleSalvari)))
		_ultimeleSalvari[cheie] = ordine
		scris1, motiv1 = salveazaCeas(acum, cheie[0], forteaza=True)
		scris2, motiv2 = salveazaCeas(acum, cheie[1], forteaza=True)
		if scris1 and scris2:
			return True, motiv1
		return False, motiv1 if not scris1 else motiv2


def salveazaOraInFundal(acum, cale_ceas, cale_sigura):
	"""O singura scriere activa; cererile repetate pastreaza ultima ora confirmata."""
	global _serieSalvare, _salvareInCurs
	cheie = (cale_ceas, cale_sigura)
	with _lacatOrdine:
		if cheie not in _cereriSalvare and len(_cereriSalvare) >= 8:
			return False
		_serieSalvare += 1
		_cereriSalvare[cheie] = (acum, _serieSalvare)
		if not _salvareInCurs:
			_salvareInCurs = True
			try:
				_thread.start_new_thread(_scrieOreleInFundal, ())
			except Exception:
				_salvareInCurs = False
				return False
	return True


def _scrieOreleInFundal():
	global _salvareInCurs
	while True:
		with _lacatOrdine:
			if not _cereriSalvare:
				_salvareInCurs = False
				return
			cheie = next(iter(_cereriSalvare))
			acum, ordine = _cereriSalvare.pop(cheie)
		try:
			scris, motiv = salveazaOraSigura(acum, *cheie, _ordine=ordine)
			if not scris:
				_jurnal("salvarea pe fir: fake-hwclock nesalvat: %s" % motiv)
		except Exception as eroare:
			_jurnal("salvarea pe fir: %s" % type(eroare).__name__)


_salvareOprire = [None]


def salveazaLaOprire(acum=None, cale_ceas=None, cale_sigura=None, suport=None):
	"""Salvarea finala are termen; fisierele vechi raman pana la inlocuirea atomica."""
	import threading
	suport = _salvareOprire if suport is None else suport
	stare = suport[0]
	if stare is None:
		# Starea orei si valoarea ei sunt deja citite pe firul interfetei.
		argumente = (time.time() if acum is None else acum, cale_ceas, cale_sigura)
		rezultat = [False]

		def scrie():
			try:
				scris, motiv = salveazaOraSigura(*argumente)
				rezultat[0] = scris
				if not scris:
					_jurnal("la oprire: fake-hwclock nesalvat: %s" % motiv)
			except Exception as e:
				_jurnal("la oprire: salvarea ceasului: %r" % (e,))

		fir = threading.Thread(target=scrie, name="HdsCeas-oprire", daemon=True)
		try:
			fir.start()
		except RuntimeError as e:
			_jurnal("la oprire: firul salvarii ceasului nu a pornit: %s" % e)
			return False
		stare = (fir, rezultat)
		suport[0] = stare
	fir, rezultat = stare
	fir.join(SALVARE_OPRIRE_S)
	if fir.is_alive():
		_jurnal("la oprire: discul inca asteapta salvarea ceasului dupa %.1f s; continua inchiderea" % SALVARE_OPRIRE_S)
	return rezultat[0]


# ---------------------------------------------------------------- oprirea brusca de dinainte (punctul 7 din cap)

PRAG_REPORNIRE_PLACA_S = 120     # ceasul de garda (60 s fara hranire) plus pornirea pana la nucleu
_LUNI = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def citesteUptime(cale="/proc/uptime"):
	"""Secundele de la pornirea nucleului sau None."""
	try:
		with open(cale) as f:
			return float(f.read().split()[0])
	except (IOError, OSError, ValueError, IndexError):
		return None


def oraIso(text):
	"""2026-11-17T14:00:49Z (randurile interfetei, UTC) -> secunde, sau None."""
	try:
		return calendar.timegm(time.strptime((text or "").strip(), "%Y-%m-%dT%H:%M:%SZ"))
	except (ValueError, OverflowError):
		return None


def oraSyslog(text, acum):
	"""Nov 17 15:00:53 (jurnalul sistemului: ora locala, fara an) -> secunde, sau None. Anul celui de acum; anul trecut
	cand ar iesi mai tarziu de o zi de acum (oprirea din decembrie, ora sigura in ianuarie)."""
	m = re.match(r"^([A-Z][a-z]{2}) +(\d{1,2}) (\d\d):(\d\d):(\d\d)$", (text or "").strip())
	if not m or m.group(1) not in _LUNI:
		return None
	luna = _LUNI.index(m.group(1)) + 1
	an = time.localtime(acum).tm_year
	for a in (an, an - 1):
		try:
			t = time.mktime((a, luna, int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), 0, 0, -1))
		except (ValueError, OverflowError):
			return None
		if t <= acum + 86400:
			return t
	return None


def citesteSemnOprire(cale):
	"""Semnul lui hds-jurnal (randuri cheie=valoare: interfata=, messages=) ca dictionar, sau None cand lipseste."""
	try:
		with open(cale) as f:
			text = f.read(4096)
	except (IOError, OSError):
		return None
	d = {}
	for rand in text.splitlines():
		if "=" in rand:
			k, v = rand.split("=", 1)
			d[k.strip()] = v.strip()
	return d


def randOprireBrusca(acum, uptime, semn):
	"""Textul randului din hds-caderi.log (fara ora din fata) sau None cand nu se poate socoti. acum = ora sigura,
	uptime = secundele nucleului, semn = citesteSemnOprire."""
	if not semn or uptime is None or uptime < 0:
		return None
	interfata = oraIso(semn.get("interfata"))
	messages = oraSyslog(semn.get("messages"), acum)
	ultime = [t for t in (interfata, messages) if t is not None]
	if not ultime:
		return None
	ultim = max(ultime)
	pornire = acum - uptime
	pauza = int(round(pornire - ultim))
	surse = []
	if interfata is not None:
		surse.append("interfata %s UTC" % time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(interfata)))
	if messages is not None:
		surse.append("jurnalul sistemului %s UTC" % time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(messages)))
	# numai un indiciu: ora ultimului semn poate fi cu pana la ~30 s inaintea opririi (randuri nescrise inca pe disc)
	if pauza < 0:
		fel = "ora ultimului semn e dupa pornire, deci ceasul de atunci mergea inainte: pauza nu se poate socoti"
	elif pauza <= PRAG_REPORNIRE_PLACA_S:
		fel = ("indiciu: se potriveste cu o repornire a placii (ceasul de garda, nucleul sau o repornire ceruta fara oprirea "
			"curata)")
	else:
		fel = ("indiciu: mai lung decat o repornire a placii, deci mai degraba curentul oprit, butonul de pornire sau o "
			"pornire oprita inainte de nucleu")
	return ("oprirea brusca de dinainte: %d s fara nucleu pornit, de la ultimul semn de viata (%s) pana la pornirea "
		"nucleului (%s UTC = ora sigura de acum minus uptime %d s; daca ceasul de atunci era in urma, pauza e mai mica); %s"
		% (pauza, ", ".join(surse), time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(pornire)), int(uptime), fel))


def scrieOprireBrusca(acum, semn=SEMN_OPRIRE_BRUSCA, caderi=CADERI, uptime=citesteUptime):
	"""La prima ora sigura a pornirii: daca hds-jurnal a lasat semnul opririi bruste, randul in hds-caderi.log si
	semnul sters (o singura data, si cand nu se poate socoti). Intoarce textul scris sau None."""
	d = citesteSemnOprire(semn)
	if d is None:
		return None
	text = randOprireBrusca(acum, uptime(), d)
	try:
		os.remove(semn)
	except OSError:
		pass
	if not text:
		return None
	with open(caderi, "a") as f:
		f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(acum)), text))
	return text


class Sincronizator(object):
	def __init__(self, fabrica_timer=None, executor=None, mono=None, perete=None, handler=None, cale_ceas=None,
			exista=None, config=None, cale_sigura=None, citeste_data_https=None, pune_ceas=None, fir=None, pe_fir=None):
		# a treia sursa (HTTPS): cererea (pe fir), mutarea ceasului, firul si intoarcerea pe firul enigma2
		self.citeste_data_https = citeste_data_https or citesteDataHttps
		self.pune_ceas = pune_ceas or puneCeas
		self.fir = fir or _firNou
		self.pe_fir = pe_fir or _peFirulPrincipal
		self.https_in_curs = False
		# oprirea brusca de dinainte (punctul 7 din cap); caile si uptime-ul se schimba numai in probe
		self.semn_oprire = SEMN_OPRIRE_BRUSCA
		self.caderi = CADERI
		self.uptime = citesteUptime
		self.https = {"rezultat": "niciuna", "ora": 0, "program": PROGRAM_HTTPS, "server": GAZDA_HTTPS, "pas_s": 0.0,
			"motiv": "", "detaliu": "", "mutat": False}
		self.fabrica_timer = fabrica_timer or _timerEnigma
		self.executor = executor or Executor()
		self.mono = mono or time.monotonic
		self.perete = perete or time.time
		self._handler = handler
		self.cale_ceas = cale_ceas or CALE_FAKE_HWCLOCK
		# langa fake-hwclock (pe receptor: /etc/hds-ora-sigura.data, CALE_ORA_SIGURA)
		self.cale_sigura = cale_sigura or os.path.join(os.path.dirname(self.cale_ceas) or ".",
			os.path.basename(CALE_ORA_SIGURA))
		self.exista = exista
		self._cfg = config
		self.proces = None
		self.inceput = None          # (perete, mono) la pornirea procesului
		self.expirat = False
		self.esecuri = 0
		self.ntp_reusit_mono = None
		self.dvb_pornit = None
		self.stare_vazuta = None     # ultima stare a orei vazuta (pentru salvarea pe loc la trecerea la ora sigura)
		self.nesalvat_scris = None   # starea pentru care s-a scris deja „nesalvat” in jurnal
		self.in_confirmare = False
		self.ultima = {"rezultat": "niciuna", "ora": 0, "server": "", "program": "", "pas_s": 0.0, "motiv": ""}
		self.timerNtp = self.fabrica_timer()
		self.timerNtp.callback.append(self.sincronizeaza)
		self.timerLimita = self.fabrica_timer()
		self.timerLimita.callback.append(self._limita)
		self.timerSalvare = self.fabrica_timer()
		self.timerSalvare.callback.append(self._salvarePeriodica)
		self.timerSursa = self.fabrica_timer()
		self.timerSursa.callback.append(self.aplicaSursa)
		self.timerSursa.callback.append(self.verificaStare)

	# ---- setari ----

	def cfg(self):
		return self._cfg if self._cfg is not None else _config()

	def mod(self):
		v = self.cfg().sync_mode.value
		return v if v in MODURI else MOD_IMPLICIT

	def server(self):
		if bool(getattr(getattr(self.cfg(), "ntp_tara", None), "value", False)):
			return serverTara(taraNtp())
		return (self.cfg().ntp_server.value or "").strip()

	def serverIncercare(self):
		"""Serverul incercarii de acum: cel ales; dupa esecuri la rand, pe rand si SERVERE_REZERVA (fara cel ales), apoi
		iar cel ales. Dupa o reusita (esecuri = 0) iar cel ales. Nicio setare noua: omul isi vede serverul ales ca inainte."""
		ales = self.server()
		lista = [ales] + [x for x in SERVERE_REZERVA if x != ales]
		return lista[self.esecuri % len(lista)]

	def handler(self):
		return self._handler if self._handler is not None else _handler()

	# ---- pornire ----

	def porneste(self):
		c = self.cfg()
		try:
			c.sync_mode.addNotifier(self._modSchimbat, initial_call=False)
			c.ntp_server.addNotifier(self._serverSchimbat, initial_call=False)
			if hasattr(c, "ntp_tara"):
				c.ntp_tara.addNotifier(self._serverSchimbat, initial_call=False)
		except (AttributeError, TypeError):
			pass
		self.aplicaSursa()
		if self.mod() in ("auto", "ntp"):
			r = oraPornirii(mono=self.mono(), perete=self.perete())
			if r is not None:
				h = self.handler()
				if h is not None and hasattr(h, "hdsConfirmTime"):
					h.hdsConfirmTime()
				if r["sursa"] == "ntp":
					self.ntp_reusit_mono = self.mono()
					self._rezultat("reusit", self.server(), "ntpd", "")
				else:
					self._rezultatHttps("reusit")
				self.aplicaSursa()
			self.timerNtp.start((DUPA_SUCCES_S if r is not None else PRIMA_INCERCARE_S) * 1000, True)
		self.timerSalvare.start(SALVARE_S * 1000, False)
		# in „auto”, ora din transponder porneste singura cand NTP nu mai e proaspat; tot aici, starea orei (rezerva
		# pentru semnalul de mai jos)
		self.timerSursa.start(10 * 60 * 1000, False)
		# trecerea la ora sigura (doua transpondere, NTP) se salveaza pe loc: C++ trimite m_timeUpdated
		h = self.handler()
		try:
			h.m_timeUpdated.get().append(self._laOraNoua)
		except Exception as e:
			_jurnal("m_timeUpdated: %r" % (e,))
		self.verificaStare()
		# La pornire nu asteptam expirarea UDP pentru a incerca si ora HTTPS.
		self._dupaEsecNtp()
		_jurnal("pornit: sursa %s, server %s, ora %s" % (self.mod(), self.server(), self.numeStare()))

	def _modSchimbat(self, element=None):
		self.aplicaSursa()
		self.timerNtp.stop()
		if self.mod() in ("auto", "ntp") and self.proces is None:
			self.timerNtp.start(1000, True)

	def _serverSchimbat(self, element=None):
		self._modSchimbat()

	def ntpProaspat(self):
		return self.ntp_reusit_mono is not None and self.mono() - self.ntp_reusit_mono < NTP_RECENT_S

	def aplicaSursa(self):
		"""Ora din transponder: pornita in „dvb”, oprita in „ntp”; in „auto” pornita cat NTP nu a reusit de curand."""
		mod = self.mod()
		dvb = mod == "dvb" or (mod == "auto" and not self.ntpProaspat())
		h = self.handler()
		if h is not None:
			try:
				h.setUseDVBTime(dvb)
			except Exception as e:
				_jurnal("setUseDVBTime: %r" % (e,))
		if dvb != self.dvb_pornit:
			_jurnal("ora din transponder %s" % ("pornita" if dvb else "oprita"))
		self.dvb_pornit = dvb

	# ---- NTP ----

	def inCurs(self):
		return self.proces is not None

	def sincronizeaza(self):
		"""O incercare NTP acum (si din „Sincronizeaza acum”). Intoarce (pornit, mesaj)."""
		if self.proces is not None:
			return True, _("Sincronizarea este deja în curs.")
		if self.mod() == "dvb":
			return False, _("Sursa aleasă este numai transponderul: ora se ia la acordul pe un canal.")
		if not serverValid(self.server()):
			self._rezultat("esuat", self.server(), "", _("Numele serverului NTP nu este valid."))
			return False, self.ultima["motiv"]
		server = self.serverIncercare()
		argv = comandaNtp(server, self.exista)
		if argv is None:
			self._rezultat("esuat", server, "", _("Imaginea nu are niciun program NTP (ntpdate sau ntpd)."))
			self._programeaza(False)
			self._dupaEsecNtp()
			return False, self.ultima["motiv"]
		self.timerNtp.stop()
		self.expirat = False
		self.inceput = (self.perete(), self.mono(), server, os.path.basename(argv[0]))
		proces = self.executor.porneste(argv, self._laSfarsit)
		if proces is None:
			self.inceput = None
			self._rezultat("esuat", server, os.path.basename(argv[0]), _("Programul NTP nu a pornit."))
			self._programeaza(False)
			self._dupaEsecNtp()
			return False, self.ultima["motiv"]
		self.proces = proces
		self.timerLimita.start(TIMP_MAXIM_NTP_S * 1000, True)
		return True, _("Se sincronizează ora cu %s.") % server

	def _limita(self):
		"""Procesul NTP a trecut de TIMP_MAXIM_NTP_S (plasa: ntpd -q din BusyBox iese singur dupa 10 s, ntpdate dupa -t).
		eConsoleAppContainer.kill() (lib/base/console.cpp) inchide tevile inainte ca procesul sa iasa, deci nu mai trimite
		niciodata appClosed si nici nu face waitpid (proces zombi): ar ramane „in curs” pe veci, fara reincercari. De aceea:
		  1. SIGKILL direct procesului (grupului lui, ca in console.cpp), cu tevile deschise: tevile se inchid, containerul
		     face waitpid si trimite appClosed, iar _laSfarsit ruleaza pe calea obisnuita (fara zombi);
		  2. daca appClosed nu vine in 5 s (sau pid-ul nu se stie), kill() pe container si _laSfarsit(-1) chemat de aici.
		Un appClosed intarziat dupa pasul 2 nu mai face nimic (_laSfarsit iese cand inceput e None)."""
		if self.proces is None:
			return
		if not self.expirat:
			self.expirat = True
			try:
				pid = int(self.proces.getPID())
			except Exception:
				pid = -1
			if pid > 0:
				import signal
				sigkill = getattr(signal, "SIGKILL", 9)
				try:
					os.killpg(pid, sigkill)
				except (OSError, AttributeError):
					try:
						os.kill(pid, sigkill)
					except OSError as e:
						_jurnal("SIGKILL procesului NTP %d: %s" % (pid, e))
				self.timerLimita.start(5000, True)
				return
		try:
			self.proces.kill()
		except Exception as e:
			_jurnal("oprirea procesului NTP: %r" % (e,))
		self._laSfarsit(-1)

	def _laSfarsit(self, cod):
		self.timerLimita.stop()
		self.proces = None
		inceput = self.inceput
		self.inceput = None
		if inceput is None:
			return
		p0, m0, server, program = inceput
		pas = (self.perete() - p0) - (self.mono() - m0)
		if cod == 0 and not self.expirat:
			self.ntp_reusit_mono = self.mono()
			self._rezultat("reusit", server, program, "", pas)
			h = self.handler()
			if h is not None and hasattr(h, "hdsConfirmTime"):
				self.in_confirmare = True     # m_timeUpdated vine chiar din hdsConfirmTime: salvarea e mai jos, o data
				try:
					h.hdsConfirmTime()
				except Exception as e:
					_jurnal("hdsConfirmTime: %r" % (e,))
				finally:
					self.in_confirmare = False
			# ora NTP e sigura: fake-hwclock si ora sigura salvata, „fortat”
			self._salveazaSigur("NTP")
			self.stare_vazuta = stareOra(h)
			self._oprireBrusca()
			self.aplicaSursa()
			_jurnal("NTP reusit (%s, %s), ceasul mutat cu %.1f s" % (server, program, pas if abs(pas) >= 0.05 else 0.0))
			self._programeaza(True)
			# internetul merge: fusul orar dupa internet, daca nu s-a aflat inca la pornire (o data pe pornire, numai cat omul
			# nu l-a ales; Components/HdsFusTara.py)
			try:
				from Components import HdsFusTara
				HdsFusTara.dupaNtp()
			except Exception as e:
				_jurnal("fusul dupa NTP: %r" % (e,))
			# si locul antenei dupa internet, daca nu s-a aflat la pornire (Components/HdsLoculInternet.py, LOC2)
			try:
				from Components import HdsLoculInternet
				HdsLoculInternet.dupaNtp()
			except Exception as e:
				_jurnal("locul dupa NTP: %r" % (e,))
		else:
			fara_raspuns = cod == COD_NTP_FARA_RASPUNS and program == "ntpd"
			if self.expirat or fara_raspuns:
				motiv = _("Serverul nu a răspuns în %d de secunde (fără rețea sau fără acces la Internet).") % (
					TIMP_MAXIM_NTP_S if self.expirat else NTP_FARA_RASPUNS_S)
			else:
				motiv = _("Programul NTP a ieșit cu codul %s.") % cod
			self._rezultat("esuat", server, program, motiv)
			_jurnal("NTP nereusit (%s, %s): %s" % (server, program, "timp depasit" if self.expirat else
				("fara raspuns in %d s (cod %s)" % (NTP_FARA_RASPUNS_S, cod) if fara_raspuns else "cod %s" % cod)))
			self._programeaza(False)
			self._dupaEsecNtp()

	# ---- a treia sursa: ora prin HTTPS de la serverul nostru (punctul 6 din cap) ----

	def _dupaEsecNtp(self):
		"""Dupa o incercare NTP nereusita: o cerere HEAD pe un fir, numai cat ora nu e sigura, sursa e "auto" sau "ntp"
		si nu merge deja una. -> True daca a pornit-o."""
		if self.mod() not in ("auto", "ntp") or self.https_in_curs or self.oraSigura():
			return False
		self.https_in_curs = True
		citeste = self.citeste_data_https

		def lucru():
			try:
				r = citeste()
			except Exception as e:
				r = {"ok": False, "cod": "retea", "detaliu": "%s: %s" % (type(e).__name__, e)}
			try:
				self.pe_fir(lambda: self._dupaHttps(r))
			except Exception as e:
				self.https_in_curs = False
				_jurnal("ora prin HTTPS: intoarcerea pe firul enigma2: %r" % (e,))

		try:
			self.fir(lucru)
		except Exception as e:
			self.https_in_curs = False
			_jurnal("ora prin HTTPS: firul nu a pornit: %r" % (e,))
			return False
		return True

	def _rezultatHttps(self, rezultat, motiv="", detaliu="", pas=0.0, mutat=False):
		self.https = {"rezultat": rezultat, "ora": self.perete(), "program": PROGRAM_HTTPS, "server": GAZDA_HTTPS,
			"pas_s": pas, "motiv": motiv, "detaliu": detaliu, "mutat": mutat}

	def _dupaHttps(self, r):
		"""Pe firul enigma2, cu raspunsul cererii HEAD."""
		self.https_in_curs = False
		r = r or {}
		if not r.get("ok"):
			cod = r.get("cod") or "retea"
			self._rezultatHttps("esuat", _motivHttps(cod), r.get("detaliu") or "")
			_jurnal("ora prin HTTPS (%s) nereusita: %s (%s)" % (GAZDA_HTTPS, cod, r.get("detaliu") or ""))
			return False
		# intre timp NTP a pornit din nou sau ora a devenit sigura (NTP, doua transpondere): raspunsul nu mai trebuie
		# (sau omul a ales intre timp numai transponderul)
		if self.mod() not in ("auto", "ntp"):
			_jurnal("ora prin HTTPS lasata: sursa aleasa e numai transponderul")
			return False
		if self.proces is not None or self.oraSigura():
			_jurnal("ora prin HTTPS lasata: %s" % ("NTP lucreaza" if self.proces is not None else "ora e deja sigura"))
			return False
		ora_server = r["ora_server"] + (self.mono() - r["mono"])
		pas = ora_server - self.perete()
		mutat = abs(pas) > PRAG_HTTPS_S
		if mutat:
			try:
				self.pune_ceas(ora_server)
			except Exception as e:
				self._rezultatHttps("esuat", _motivHttps("ceas"), "%s: %s" % (type(e).__name__, e))
				_jurnal("ora prin HTTPS: ceasul nu a putut fi mutat cu %.0f s: %r" % (pas, e))
				return False
		h = self.handler()
		if h is not None and hasattr(h, "hdsConfirmTime"):
			self.in_confirmare = True     # m_timeUpdated vine chiar din hdsConfirmTime: salvarea e mai jos, o data
			try:
				h.hdsConfirmTime()
			except Exception as e:
				_jurnal("hdsConfirmTime: %r" % (e,))
			finally:
				self.in_confirmare = False
		self._salveazaSigur("HTTPS")
		self.stare_vazuta = stareOra(h)
		self._oprireBrusca()
		self._rezultatHttps("reusit", pas=pas, mutat=mutat)
		if mutat:
			_jurnal("ora prin HTTPS (%s, sursa a treia, NTP nereusit): ceasul mutat cu %.0f s (dus-intors %.2f s)" % (
				GAZDA_HTTPS, pas, r.get("dus_intors", 0.0)))
		else:
			_jurnal("ora prin HTTPS (%s, sursa a treia, NTP nereusit): ceasul se potriveste (%.1f s, sub pragul de %d s), "
				"nemutat; ora sigura" % (GAZDA_HTTPS, pas, PRAG_HTTPS_S))
		self.aplicaSursa()
		try:
			from Components import HdsFusTara
			HdsFusTara.dupaNtp()
		except Exception as e:
			_jurnal("fusul dupa HTTPS: %r" % (e,))
		try:
			from Components import HdsLoculInternet
			HdsLoculInternet.dupaNtp()
		except Exception as e:
			_jurnal("locul dupa HTTPS: %r" % (e,))
		return True

	def _rezultat(self, rezultat, server, program, motiv, pas=0.0):
		self.ultima = {"rezultat": rezultat, "ora": self.perete(), "server": server, "program": program, "pas_s": pas,
			"motiv": motiv}

	def _programeaza(self, reusit):
		if self.mod() not in ("auto", "ntp"):
			return
		if reusit:
			self.esecuri = 0
			secunde = DUPA_SUCCES_S
		else:
			secunde = INCERCARI_S[min(self.esecuri, len(INCERCARI_S) - 1)]
			self.esecuri += 1
		self.timerNtp.start(secunde * 1000, True)

	# ---- fake-hwclock (numai ora sigura) ----

	def stareCod(self):
		return stareOra(self.handler())

	def numeStare(self):
		cod = self.stareCod()
		return NUME_STARI[cod] if cod is not None else "necunoscuta (fara C++)"

	def oraSigura(self):
		return oraSigura(self.handler())

	def _salveazaSigur(self, cand):
		"""Programeaza ora sigura pe lucrator; starea C++ si ceasul se citesc pe interfata."""
		pornit = salveazaOraInFundal(self.perete(), self.cale_ceas, self.cale_sigura)
		if not pornit:
			_jurnal("%s: salvarea ceasului pe fir se reia la urmatoarea confirmare" % cand)
		self.nesalvat_scris = None
		return pornit

	def _nesalvat(self, cand):
		"""Ora nu e sigura: nu se scrie nimic; un rand in jurnal o data pe stare."""
		cod = self.stareCod()
		if self.nesalvat_scris != cod:
			self.nesalvat_scris = cod
			_jurnal("%s: fake-hwclock nescris, ora nu e sigura (%s)" % (cand, self.numeStare()))

	def verificaStare(self):
		"""La trecerea la ora sigura (sau la schimbarea sursei ei), ora se salveaza pe loc."""
		cod = self.stareCod()
		inainte = self.stare_vazuta
		self.stare_vazuta = cod
		if cod is not None and cod >= SIGURA_INTERNET and cod != inainte:
			_jurnal("ora sigura (%s): salvata" % NUME_STARI[cod])
			self._salveazaSigur("trecerea la ora sigura")
			self._oprireBrusca()

	def _oprireBrusca(self):
		"""La ora sigura: randul opririi bruste de dinainte in hds-caderi.log, o data (semnul din RAM se sterge)."""
		try:
			scris = scrieOprireBrusca(self.perete(), semn=self.semn_oprire, caderi=self.caderi, uptime=self.uptime)
			if scris:
				_jurnal(scris)
		except Exception as e:
			_jurnal("oprirea brusca de dinainte: %r" % (e,))

	def _laOraNoua(self):
		"""Din C++ (m_timeUpdated), pe firul enigma2, dupa ce ceasul sau starea lui s-a schimbat."""
		if self.in_confirmare:
			return
		try:
			self.verificaStare()
		except Exception as e:
			_jurnal("verificaStare: %r" % (e,))

	def _salvarePeriodica(self):
		if self.oraSigura():
			self._salveazaSigur("salvarea periodica")
		else:
			self._nesalvat("salvarea periodica")

	def laOprire(self):
		for t in (self.timerNtp, self.timerLimita, self.timerSalvare, self.timerSursa):
			try:
				t.stop()
			except Exception:
				pass
		if self.proces is not None:
			try:
				self.proces.kill()
			except Exception:
				pass
		if self.oraSigura():
			if not hasattr(self, "_salvareLaOprire"):
				self._salvareLaOprire = [None]
			if salveazaLaOprire(self.perete(), self.cale_ceas, self.cale_sigura, self._salvareLaOprire):
				_jurnal("la oprire: ora sigura salvata (%s)" % self.numeStare())
		else:
			self.nesalvat_scris = None
			self._nesalvat("la oprire")

	# ---- starea, pentru ecran si web ----

	def stare(self):
		h = self.handler()
		cod = stareOra(h)
		confirmata = None
		if cod is not None:
			confirmata = cod >= SIGURA_INTERNET
		else:
			try:
				if h is not None and hasattr(h, "hdsTimeConfirmed"):
					confirmata = bool(h.hdsTimeConfirmed())
			except Exception:
				confirmata = None
		u = dict(self.ultima)
		hs = dict(self.https)
		salvat = citesteCeasSalvat(self.cale_ceas)
		# randul HTTPS sta langa cel NTP in ultima_text (ecranul "Data si ora", /clock si asistenta il arata fara alt camp)
		ultima_text = textUltima(u, self.perete())
		text_https = textHttps(hs, self.perete())
		if text_https:
			ultima_text = ultima_text + " " + text_https
		return {
			"mod": self.mod(),
			"mod_text": textMod(self.mod()),
			"server": self.cfg().ntp_server.value,
			"server_tara": bool(getattr(getattr(self.cfg(), "ntp_tara", None), "value", False)),
			"server_efectiv": self.server(),
			"in_curs": self.inCurs(),
			"confirmata": confirmata,
			"stare_cod": cod,
			"stare_ceas": NUME_STARI[cod] if cod is not None else "",
			"transponder_pornit": bool(self.dvb_pornit),
			"ultima": u,
			"ultima_text": ultima_text,
			"sursa_text": textSursa(cod, u, hs),
			"https": hs,
			"https_text": text_https,
			"https_in_curs": self.https_in_curs,
			"salvat": salvat or 0,
			"sigura_salvata": citesteCeasSalvat(self.cale_sigura) or 0,
			"esecuri": self.esecuri,
			# fusul orar dupa internet (Components/HdsFusTara.py), ca asistenta sa vada daca s-a aflat si de ce nu
			"fus_automat": fusAutomat(),
			"fus_motiv": _motivFus(),
		}


def textDurataScurta(secunde):
	secunde = abs(int(round(secunde)))
	if secunde < 60:
		return _("%d s") % secunde
	minute = secunde // 60
	if minute < 60:
		return _("%d min") % minute
	ore, minute = divmod(minute, 60)
	if ore < 48:
		return _("%d h %d min") % (ore, minute)
	return _("%d zile") % (ore // 24)


def textUltima(u, acum):
	if u.get("rezultat") == "niciuna":
		return _("Încă nicio sincronizare prin Internet de la pornire.")
	cand = time.strftime("%H:%M", time.localtime(u.get("ora") or acum))
	if u.get("rezultat") == "reusit":
		pas = u.get("pas_s") or 0.0
		text = _("Sincronizat prin Internet la %s (%s).") % (cand, u.get("server", ""))
		if abs(pas) >= 1:
			text += " " + (_("Ceasul a fost mutat înainte cu %s.") if pas > 0 else _("Ceasul a fost mutat înapoi cu %s.")) % \
				textDurataScurta(pas)
		return text
	return _("Ultima încercare prin Internet, la %s, nu a reușit: %s") % (cand, u.get("motiv", ""))


def textHttps(hs, acum):
	"""Randul celei de-a treia surse (ora prin HTTPS de la serverul nostru) sau "" cand nu s-a cerut inca."""
	if not hs or hs.get("rezultat") not in ("reusit", "esuat"):
		return ""
	cand = time.strftime("%H:%M", time.localtime(hs.get("ora") or acum))
	if hs.get("rezultat") == "reusit":
		pas = hs.get("pas_s") or 0.0
		if hs.get("mutat"):
			return (_("Ora luată prin HTTPS de la serverul HD Satelit la %s: ceasul a fost mutat înainte cu %s.") if pas > 0
				else _("Ora luată prin HTTPS de la serverul HD Satelit la %s: ceasul a fost mutat înapoi cu %s.")) % (
				cand, textDurataScurta(pas))
		return _("Ora verificată prin HTTPS cu serverul HD Satelit la %s: ceasul era bun.") % cand
	return _("Ora prin HTTPS de la serverul HD Satelit, la %s, nu a reușit: %s") % (cand, hs.get("motiv", ""))


def textStare(cod):
	"""Starea orei pe ecranul „Data si ora” si in /clock."""
	if cod == SIGURA_RTC:
		return _("Ora sigură (ceasul receptorului)")
	if cod == SIGURA_TRANSPONDERE:
		return _("Ora sigură (două transpondere)")
	if cod == SIGURA_INTERNET:
		return _("Ora sigură (Internet)")
	if cod == PROVIZORIE:
		return _("Ora provizorie (de la un transponder)")
	if cod == SALVATA:
		return _("Ora nu este încă sigură: vine din ultima oră salvată. Primul canal o pune provizoriu, iar Internetul "
			"sau un al doilea transponder o confirmă.")
	if cod == NECUNOSCUTA:
		return _("Ora nu este cunoscută încă: se ia de la primul canal sau prin Internet.")
	return ""


def _dinHttps(u, hs):
	"""Ora sigura vine din HTTPS (ultima confirmare), nu din NTP?"""
	if not hs or hs.get("rezultat") != "reusit":
		return False
	return not (u.get("rezultat") == "reusit" and (u.get("ora") or 0) >= (hs.get("ora") or 0))


def textSursa(cod, u, hs=None):
	if cod == SIGURA_INTERNET and _dinHttps(u, hs):
		return _("Ora sigură (Internet, prin HTTPS de la serverul HD Satelit)")
	if cod is not None:
		return textStare(cod)
	if _dinHttps(u, hs):                 # fara C++ (probe pe PC)
		return _("Ora sigură (Internet, prin HTTPS de la serverul HD Satelit)")
	if u.get("rezultat") == "reusit":    # fara C++ (probe pe PC): numai ce stie Python
		return textStare(SIGURA_INTERNET)
	return ""


# ---------------------------------------------------------------- obiectul unic si ce cheama mytest.py, ecranul si web-ul

_unic = [None]


def sincronizator():
	if _unic[0] is None:
		_unic[0] = Sincronizator()
	return _unic[0]


def porneste():
	"""Din mytest.py, dupa pornirea sesiunii."""
	initConfig()
	sincronizator().porneste()


def laOprire():
	"""Din mytest.py, dupa iesirea din bucla principala. Ora se salveaza numai cand e sigura."""
	if _unic[0] is not None:
		_unic[0].laOprire()
	elif oraSigura(_handler()):
		salveazaLaOprire()
	else:
		_jurnal("la oprire: fake-hwclock nescris, ora nu e sigura")


def stare():
	return sincronizator().stare()


def sincronizeazaAcum():
	return sincronizator().sincronizeaza()


# ---------------------------------------------------------------- fusul orar (acelasi ca in ecranul „Data si ora”)

def fusuri():
	"""Numele fusurilor orare, ca in ecranul „Data si ora” (config.timezone.val, din /etc/timezone.xml)."""
	try:
		from Components.config import config
		return [c for c in config.timezone.val.choices if c]
	except Exception:
		return []


def fusCurent():
	try:
		from Components.config import config
		return config.timezone.val.value
	except Exception:
		return ""


def fusAutomat():
	"""True cat fusul orar se afla dupa internet (config.timezone.automat, Components/HdsFusTara.py)"""
	try:
		from Components import HdsFusTara
		return HdsFusTara.automat()
	except Exception:
		return True


def _motivFus():
	"""ce a facut aflarea fusului la pornirea aceasta (motivul ales sau de ce nu s-a aflat)"""
	try:
		from Components import HdsFusTara
		s = HdsFusTara.stare()
		return ("%s: %s" % (s["fus"], s["motiv"])) if s["fus"] else (s["motiv"] or s["stare"])
	except Exception:
		return ""


def textFus():
	"""randul de stare al fusului, pentru ecran si web"""
	try:
		from Components import HdsFusTara
		return HdsFusTara.textStare()
	except Exception:
		return ""


def seteaza(mod=None, server=None, fus=None, fus_automat=None, server_tara=None, ora_12=None):
	"""Schimba si salveaza setarile ceasului (web). Intoarce (reusit, mesaj). O valoare straina nu schimba nimic.
	Un fus ales de om ramane (config.timezone.automat Nu); fus_automat True il intoarce la cel aflat dupa internet."""
	from Components.config import config, configfile
	c = _config()
	if mod is not None and mod not in MODURI:
		return False, _("Sursa aleasă nu este una din cele permise.")
	if server is not None and server not in [s[0] for s in SERVERE]:
		return False, _("Serverul NTP ales nu este unul din cele permise.")
	if server_tara is not None and not isinstance(server_tara, bool):
		return False, _("Invalid choice for the regional NTP server.")
	if ora_12 is not None and not isinstance(ora_12, bool):
		return False, _("Alegerea pentru ceasul de 12 ore nu este validă.")
	if fus is not None:
		lista = fusuri()
		if fus not in lista:
			return False, _("Fusul orar ales nu există pe acest receptor.")
	if fus_automat is not None and not isinstance(fus_automat, bool):
		return False, _("Alegerea pentru fusul orar după internet nu este una din cele permise.")
	if fus is not None and fus != config.timezone.val.value:
		config.timezone.val.value = fus      # notificarea din SetupDevices il aplica pe loc
		config.timezone.val.save()
		if not fus_automat:
			from Components import HdsFusTara
			HdsFusTara.omulAAles()
	if server is not None and server != c.ntp_server.value:
		c.ntp_server.value = server
		c.ntp_server.save()
	if server_tara is not None:
		c.ntp_tara.value = server_tara
		c.ntp_tara.save()
	if ora_12 is not None:
		c.ora_12.value = ora_12
		c.ora_12.save()
	if mod is not None and mod != c.sync_mode.value:
		c.sync_mode.value = mod
		c.sync_mode.save()
	if fus_automat is not None:
		from Components import HdsFusTara
		el = config.timezone.content.items.get("automat")
		if el is not None and bool(el.value) != fus_automat:
			el.value = fus_automat
			el.save()
			if fus_automat:
				HdsFusTara.porneste()
	configfile.save()
	return True, _("Salvat.")
