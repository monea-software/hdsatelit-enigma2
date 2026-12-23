# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel-by-channel collection: passing through all services in lamedb (TV and radio), started one by one, so that collection
during viewing (Components/HdsCulegereCanale.py) notes in the unique base everything that is found only when the channel is
actually running: image (width, height, progressive, frames, codec), access (CAIDs, ECM PIDs), PIDs, and tracks.
On screen and in web the name is "Detailed scan"; in code it remains collection (files, classes, keys, state,
CHEIE_PAZNIC), so that settings and resumption do not break.

WHAT THE MODULE DOES (in the base it notes the usual collection, with its threshold and write budget; the pass requires
a single write, at the end, like "Update tracks"):
  plan satellite services from lamedb (HdsIndexCanale.citeste_lamedb: same exclusions as the search list, without hidden
              services and T2-MI / ETI carriers), chosen by position (all or one) and access (all or only FTA), in the
              order of position and transponder: from the current position towards the closer end of the arc, then towards
              the other (the antenna passes through each position only once); on transponder first TV, then radio, by
              SID. Streams (DAB+ and DVB-T2 via relay, internet) are not in lamedb and do not enter. unknowns channels
  whose PMT and access the base does not know, and for TV the image (height, or only the codec for an encrypted channel);
              the filter is done once, at boot, from the base rows. judgment when the channel
  is ready (judeca_note, after collection notes; judeca_vazut, after what is seen from outside, for the night program of
              images without this module), with a term on the channel and patience for the motor; "no signal"
              skips the whole transponder. resumption
  the state (next channel key, counters, transponders without signal, averages) in a small file, written rarely and
              atomically; a stopped pass continues from the same channel with the same choices and the same lamedb.
  estimation remaining seconds: channels remaining per slice (averages measured in the pass) and motor moves (the model
              of Components/HdsMotorViteza.py: T = t0 + degrees / speed).
  texts same for screen (Screens/HdsCulegereTotala.py) and web page (HdsWebControl/culegere_canale_web.py).

The top part is clean (no enigma): it is tested on PC
and also used by the night program started separately on the receiver. The pass on the
receiver (Pass, with eTimer, navigation, key listener) is lower, with late imports.
"""

from __future__ import absolute_import

import json
import os
import time

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

try:
	from Components import HdsIndexCanale as X
	from Components import HdsBazaCanale as B
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsIndexCanale as X
	import HdsBazaCanale as B

# collection times during viewing (Components/HdsCulegereCanale.py: LINISTE_MS, VIDEO_MS, VIDEO_PORNIRE_MS)
LINISTE_S = 2.5
VIDEO_S = 1.5
VIDEO_PORNIRE_S = 6.0
# over collection times: note falls at their end, on the enigma2 thread, after other events.
MARJA_S = 1.0

# channel deadlines, from its startup (plus motor patience).
TERMEN_ZAP_S = 4.0          # played reference is not the requested one (night program): channel did not start.
TERMEN_PMT_S = 12.0         # no PMT: no signal (or no service on transponder, when signal is caught).
SEMNAL_MIN_S = 5.0          # "no signal" reported by the image is believed only after this long (normal tuning takes under a second).
TERMEN_IMAGINE_S = 10.0     # Free TV without any frame at this many seconds after PMT: no image.
MOTOR_MARJA_S = 10.0
MOTOR_MAX_S = 120.0

# startup averages (seconds per channel), replaced by those measured in the pass.
MEDIE_TV_S = 8.0
MEDIE_RADIO_S = 5.0
PONDERE_MEDIE = 0.1
# motor model when there is no file (same assumptions as HdsMotorViteza).
MOTOR_T0_S = 2.0
MOTOR_VITEZA = 1.2

# state: written rarely (atomically), at most every this many channels or seconds, and on shutdown.
CALE_STARE = "/etc/enigma2/hds-culegere-canale.json"
FEL_STARE = "hds-culegere-canale"
SCRIERE_CANALE = 100
SCRIERE_S = 600
MAX_STARE = 256 * 1024
MAX_TP_FARA_SEMNAL = 4000
MAX_LAMEDB = 32 * 1024 * 1024

# results of a channel.
CULES = "cules"                 # everything that can be noted (image for TV).
CRIPTAT = "criptat"             # encrypted channel not decoded: access and codec.
FARA_IMAGINE = "fara_imagine"   # Free TV without frames (data channel, image stopped).
FARA_SEMNAL = "fara_semnal"     # transponder not caught; remaining channels on it are skipped.
FARA_DATE = "fara_date"         # signal caught, but service is not on transponder (PMT missing).
REFUZAT = "refuzat"             # channel did not start (e.g., parental control).
SARIT = "sarit"                 # skipped without starting (protected, or transponder without signal).
REZULTATE = (CULES, CRIPTAT, FARA_IMAGINE, FARA_SEMNAL, FARA_DATE, REFUZAT, SARIT)

# why the pass stopped.
GATA = "gata"
OPRIT_TASTA = "tasta"
OPRIT_CERUT = "cerut"
OPRIT_INREGISTRARE = "inregistrare"
OPRIT_STANDBY = "standby"
OPRIT_ALT_CANAL = "alt_canal"
OPRIT_ORA = "ora"
OPRIT_EROARE = "eroare"


def _(text):
	"""Image translation (builtins._); on PC and in the night program, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated on display."""
	return text


def _jurnal(text):
	print("[HdsCulegereTotala] %s" % text)


def _monoton():
	return getattr(time, "monotonic", time.time)()


# ---------------------------------------------------------------- services from lamedb

class Serviciu(object):
	"""A satellite service from lamedb, with what the plan needs."""
	__slots__ = ("ref", "cheie", "nume", "radio", "poz", "tp", "sid", "frecventa", "pol", "criptat")

	def __init__(self, ref, cheie, nume, radio, poz, tp, sid, frecventa=0, pol=0, criptat=False):
		self.ref = ref
		self.cheie = cheie
		self.nume = nume
		self.radio = radio
		self.poz = poz
		self.tp = tp            # (ns, tsid, onid)
		self.sid = sid
		self.frecventa = frecventa
		self.pol = pol
		self.criptat = criptat

	def cheie_tp(self):
		return "%x:%x:%x" % self.tp


def frecvente_lamedb(text):
	"""{(ns, tsid, onid): (frequency kHz, polarization)} for satellite transponders from lamedb (format 4 or 5: "s
	frequency:sr:pol:fec:position:..."). A row that is not understood is skipped."""
	rez = {}
	randuri = text.split("\n")
	n = len(randuri)
	i = 0
	while i < n and randuri[i].strip() != "transponders":
		i += 1
	i += 1
	while i + 1 < n and randuri[i].strip() != "end":
		cheie = randuri[i].strip().split(":")
		date = randuri[i + 1].strip()
		if date.startswith("s ") and len(cheie) >= 3:
			try:
				tp = (int(cheie[0], 16), int(cheie[1], 16), int(cheie[2], 16))
				campuri = date[2:].split(":")
				rez[tp] = (int(campuri[0]), int(campuri[2]))
			except (ValueError, IndexError):
				pass
		i += 1
		while i < n and randuri[i].strip() not in ("/", "end"):
			i += 1
		if i < n and randuri[i].strip() == "/":
			i += 1
	return rez


def servicii_din_lamedb(text):
	"""lamedb text -> [Service] satellite (TV and radio), without hidden ones and without stream carriers."""
	frecvente = frecvente_lamedb(text)
	rez = []
	for c in X.citeste_lamedb(text):
		if not isinstance(c.poz, int) or not c.cheie_mas:
			continue
		try:
			sid, ns, tsid, onid = [int(p, 16) for p in c.cheie_mas.split(":")]
		except ValueError:
			continue
		f, pol = frecvente.get((ns, tsid, onid), (0, 0))
		rez.append(Serviciu(c.ref, c.cheie_mas, c.nume, c.tip == "radio", c.poz, (ns, tsid, onid), sid, f, pol,
			c.acces == "criptat"))
	return rez


def citeste_lamedb(cale=None):
	"""(text, signature [mtime, size]) of lamedb, or ("", None)."""
	cale = cale or os.path.join(X.DIRECTOR, "lamedb")
	try:
		st = os.stat(cale)
		with open(cale, "rb") as f:
			text = text_lista(f.read(MAX_LAMEDB))
	except (IOError, OSError):
		return "", None
	return text, [int(st.st_mtime), int(st.st_size)]


# ---------------------------------------------------------------- selection and order

def grade_semnate(poz):
	"""Orbital position (tenths, 0-3599) -> signed tenths, east positive (30.0W = -300)."""
	return poz if poz <= 1800 else poz - 3600


def pozitii(servicii):
	"""[(position, channels)] from west to east."""
	numar = {}
	for s in servicii:
		numar[s.poz] = numar.get(s.poz, 0) + 1
	return sorted(numar.items(), key=lambda e: grade_semnate(e[0]))


def alege(servicii, pozitie=None, numai_fta=False):
	"""Services of a position (None = all) and, on request, only those without CAIDs in lamedb."""
	return [s for s in servicii if (pozitie is None or s.poz == pozitie) and not (numai_fta and s.criptat)]


def ordinea_pozitiilor(pozitii_, poz_start=None):
	"""Positions in order of pass: from the current one toward the closer end of the arc, then toward the
	other. Antenna path is (distance to closer end) + (arc length), the shortest that passes through all."""
	sortate = sorted(set(pozitii_), key=grade_semnate)
	if not sortate or poz_start is None:
		return sortate
	s0 = grade_semnate(poz_start)
	vest = [p for p in sortate if grade_semnate(p) <= s0]
	est = [p for p in sortate if grade_semnate(p) > s0]
	vest.reverse()
	if not est or not vest:
		return vest + est
	if s0 - grade_semnate(vest[-1]) <= grade_semnate(est[-1]) - s0:
		return vest + est
	# east end is closer: first toward east (current position, if it has channels, remains first).
	acum = [p for p in vest if p == poz_start]
	return acum + est + [p for p in vest if p != poz_start]


def ordoneaza(servicii, poz_start=None):
	"""Plan: positions in order of pass, then transponders by frequency and polarization, then TV before
	radio, by SID."""
	rang = dict((p, i) for i, p in enumerate(ordinea_pozitiilor([s.poz for s in servicii], poz_start)))
	return sorted(servicii, key=lambda s: (rang.get(s.poz, 0), s.frecventa, s.pol, s.tp, s.radio, s.sid))


# ---------------------------------------------------------------- what the database knows

def cunoscut(rec, radio):
	"""Database knows everything a viewing can bring: PMT and access; for TV also the image (height, or only the codec for an
	encrypted channel). rec = unpacked database row (HdsBazaCanale.BazaCanale.search) or None."""
	if not rec:
		return False
	pmt = B.valoare_grupa(rec, "pmt")
	ca = B.valoare_grupa(rec, "ca")
	if not pmt or not ca:
		return False
	if radio:
		return True
	vd = B.valoare_grupa(rec, "vd")
	if not isinstance(vd, list) or len(vd) < 7:
		return False
	if isinstance(vd[1], int) and vd[1] > 0:
		return True
	return bool(ca[0] == 1 and vd[6])


def criptat_in_baza(baza, cheie):
	"""Database noted the channel as encrypted (ca group, first field 1)."""
	try:
		ca = B.valoare_grupa(baza.cauta(cheie), "ca")
	except Exception:
		return False
	return isinstance(ca, list) and bool(ca) and ca[0] == 1


def necunoscute(baza, servicii):
	"""Services that the base does not know (known). Rows are unpacked only for keys that have the text of the requested
	groups (chei_cu, wide choice, without unpacking): the rest are unknown without any reading."""
	cu_pmt = set(baza.chei_cu(("pmt",)))
	rez = []
	for s in servicii:
		if s.cheie not in cu_pmt:
			rez.append(s)
			continue
		if not cunoscut(baza.cauta(s.cheie), s.radio):
			rez.append(s)
	return rez


# ---------------------------------------------------------------- judgment on channel

class Observatie(object):
	"""What is known about the channel currently started. Times are of the pass's monotonic clock."""
	__slots__ = ("t0", "radio", "rabdare", "t_ref", "t_pmt", "criptat", "t_imagine", "inaltime", "fara_semnal",
		"vd_notat", "vd_inaltime")

	def __init__(self, t0, radio, rabdare=0.0):
		self.t0 = t0
		self.radio = radio
		self.rabdare = rabdare      # extra seconds for a motor move.
		self.t_ref = None           # when the played channel became the requested one.
		self.t_pmt = None           # when the PMT was seen (or collection note).
		self.criptat = None         # True / False / None (unknown).
		self.t_imagine = None       # when the image started flowing (new frames).
		self.inaltime = 0
		self.fara_semnal = None     # True / False / None: what the image says about the signal.
		self.vd_notat = False       # collection note on vd group (any value).
		self.vd_inaltime = 0        # height from vd note.


def _fara_pmt(o, acum):
	"""Judgment while PMT is missing: no signal, no data or nothing yet."""
	trecut = acum - o.t0
	if o.fara_semnal and trecut >= SEMNAL_MIN_S + o.rabdare:
		return FARA_SEMNAL
	if trecut >= TERMEN_PMT_S + o.rabdare:
		return FARA_DATE if o.fara_semnal is False else FARA_SEMNAL
	return None


def judeca_note(o, acum, asteapta_imagine=True):
	"""On the receiver, after collection notes on the channel key (HdsCulegereCanale.listen): None = not yet. PMT and
	access are noted together; image in vd note. Encrypted undecoded: collection notes the codec at VIDEO_PORNIRE_S after
	startup or, when the base already knows the height, nothing; so ready at vd note or after that time. asteapta_imagine=
	False (decoder did not give image on any free channel): a free TV is judged like an encrypted one."""
	if o.t_pmt is None:
		return _fara_pmt(o, acum)
	if o.radio:
		return CULES
	if o.vd_inaltime > 0:
		return CULES
	# after PMT antenna arrived: motor patience no longer matters.
	if o.criptat or not asteapta_imagine:
		if o.vd_notat or acum - o.t0 >= VIDEO_PORNIRE_S + MARJA_S:
			return CRIPTAT if o.criptat else FARA_IMAGINE
		return None
	if acum - o.t_pmt >= TERMEN_IMAGINE_S:
		return FARA_IMAGINE
	return None


def judeca_vazut(o, acum, imagine_min_s=0.0, asteapta_imagine=True):
	"""From outside the image (night program): collection notes at its own times, so it waits for the times plus MARJA_S
	after the signs seen. PMT is not seen from outside (tracks and access come first from the channel memory): t_pmt
	is signal capture plus a repetition of the PMT, placed by the caller. New frames = image; CAIDs = encrypted.
	imagine_min_s: earliest after startup for an image. asteapta_imagine=False (decoder does not give image on any
	channel): a free TV is judged like an encrypted one, at VIDEO_PORNIRE_S, when collection notes the codec."""
	trecut = acum - o.t0
	if o.t_ref is None:
		return REFUZAT if trecut >= TERMEN_ZAP_S else None
	if o.t_pmt is None:
		return _fara_pmt(o, acum)
	if acum - o.t_pmt < LINISTE_S + MARJA_S:
		return None
	if o.radio:
		return CULES
	if o.t_imagine is not None and o.inaltime > 0:
		if acum - o.t_imagine >= VIDEO_S + MARJA_S and trecut >= imagine_min_s:
			return CULES
		return None
	if o.criptat or not asteapta_imagine:
		if trecut >= VIDEO_PORNIRE_S + MARJA_S:
			return CRIPTAT if o.criptat else FARA_IMAGINE
		return None
	if acum - o.t_pmt >= TERMEN_IMAGINE_S:
		return FARA_IMAGINE
	return None


# ---------------------------------------------------------------- engine and estimation

def model_motor(esantioane=None):
	"""Move time model {t0, speed} from measured moves (HdsMotorViteza.fit), or assumptions."""
	if esantioane:
		try:
			try:
				from Components import HdsMotorViteza as V
			except ImportError:
				import HdsMotorViteza as V
			m = V.potriveste(esantioane)
			v = m["viteza"]
			return {"t0": float(m["t0"]), "viteza": (float(v["est"]) + float(v["vest"])) / 2.0}
		except Exception as e:
			_jurnal("modelul motorului: %s" % e)
	return {"t0": MOTOR_T0_S, "viteza": MOTOR_VITEZA}


def secunde_mutare(de_la, la, model=None):
	"""How long antenna move takes between two positions (tenths): t0 + degrees / speed; 0 on the same position."""
	if de_la is None or la is None or de_la == la:
		return 0.0
	model = model or model_motor()
	grade = abs(grade_semnate(la) - grade_semnate(de_la)) / 10.0
	return model["t0"] + grade / max(0.1, model["viteza"])


def rabdare_motor(de_la, la, motor, model=None):
	"""Extra seconds on the first channel of another position (predicted move plus a margin, at most MOTOR_MAX_S)."""
	if not motor or de_la == la:
		return 0.0
	if de_la is None:
		# starting position is unknown: at most a path from one end to the other.
		return MOTOR_MAX_S / 2
	return min(MOTOR_MAX_S, secunde_mutare(de_la, la, model) + MOTOR_MARJA_S)


def secunde_ramase(servicii, medii=None, motor=False, model=None, poz_acum=None):
	"""Estimation for remaining services (in plan order): averages by type and motor moves."""
	medii = medii or {}
	tv = float(medii.get("tv") or MEDIE_TV_S)
	radio = float(medii.get("radio") or MEDIE_RADIO_S)
	total = 0.0
	poz = poz_acum
	for s in servicii:
		if motor and s.poz != poz:
			total += secunde_mutare(poz, s.poz, model) if poz is not None else 0.0
		poz = s.poz
		total += radio if s.radio else tv
	return total


def actualizeaza_media(medii, radio, secunde):
	"""Average by type, weighted on last channels (without motor moves)."""
	cheie = "radio" if radio else "tv"
	vechi = medii.get(cheie)
	medii[cheie] = secunde if vechi is None else vechi + PONDERE_MEDIE * (secunde - vechi)
	return medii


# ---------------------------------------------------------------- texts (screen and web page)

TITLU = N_("Scanare detaliată")
DESCRIERE = N_("Receptorul pornește pe rând fiecare canal din listă și notează ce se află numai când canalul chiar "
	"rulează: rezoluția, cadrele pe secundă, codarea imaginii, accesul (liber sau criptat), PID-urile și pistele de "
	"sunet și subtitrare. Cât merge, televizorul e ocupat: imaginea se schimbă singură. Orice tastă de pe telecomandă "
	"oprește scanarea detaliată, iar receptorul revine la canalul de dinainte. Data viitoare scanarea detaliată "
	"continuă de unde a rămas.")
T_SATELITI = N_("Sateliți")
T_TOTI = N_("Toți")
T_CANALE = N_("Canale")
T_TOATE = N_("Toate")
T_NUMAI_FTA = N_("Numai cele libere (FTA)")
T_CARE = N_("Care canale")
T_NECUNOSCUTE = N_("Numai cele nescanate încă")
T_DIN_NOU = N_("Toate, din nou")
T_PLAN = N_("De scanat: %s, cam %s.")
T_PLAN_MOTOR = N_("Antena se rotește pe rând la %s.")
T_NIMIC = N_("Nimic de scanat cu aceste alegeri.")
T_RELUARE = N_("Ultima scanare detaliată s-a oprit la canalul %d din %d. Poți continua de acolo sau o poți lua de "
	"la capăt.")
T_DE_LA_CAPAT = N_("De la capăt")
T_PORNESTE = N_("Pornește")
T_CONTINUA = N_("Continuă")
T_OPRESTE = N_("Oprește")
T_MERGE = N_("Canalul %d din %d")
T_RAMAS = N_("rămas cam %s")
T_NUMARATORI = N_("scanate %d, criptate %d, fără semnal %d")
T_INDICIU = N_("Orice tastă oprește scanarea detaliată și revine la canalul de dinainte.")
T_ROTIRE = N_("Antena se rotește spre %s")
T_GATA = N_("Scanarea detaliată s-a terminat.")
T_OPRIT = N_("Scanarea detaliată s-a oprit la canalul %d din %d. Data viitoare continuă de acolo.")
T_REZULTAT = N_("Scanate: %d. Criptate (accesul și codarea): %d. Fără imagine: %d. Fără semnal: %d. Sărite: %d.")
T_MOTIV = {
	OPRIT_TASTA: N_("Ai apăsat o tastă."),
	OPRIT_CERUT: N_("Oprită la cerere."),
	OPRIT_INREGISTRARE: N_("Începe o înregistrare."),
	OPRIT_STANDBY: N_("Receptorul a intrat în standby."),
	OPRIT_ALT_CANAL: N_("Altcineva a schimbat canalul."),
	OPRIT_ORA: N_("A venit ora de oprire."),
	OPRIT_EROARE: N_("O eroare pe receptor."),
}
T_MERGE_DEJA = N_("Scanarea detaliată merge deja.")
T_INREGISTRARE_ACUM = N_("În timpul unei înregistrări nu se poate: tunerul e ocupat.")
T_INREGISTRARE_CURAND = N_("O înregistrare începe în curând. Pornește scanarea detaliată după ea.")
T_ACTUALIZARE = N_("Acum merge citirea pistelor. Pornește scanarea detaliată după ea.")
T_STANDBY = N_("Receptorul e în standby. Pornește-l întâi.")
T_FARA_LAMEDB = N_("Lista de canale nu se poate citi.")
T_PORNITA = N_("Scanarea detaliată a pornit pe televizor.")
T_NIMIC_NU_MERGE = N_("Nicio scanare detaliată nu merge acum.")
T_OPRIT_WEB = N_("Oprită. Receptorul revine la canalul de dinainte.")


def text_durata(secunde):
	""""45 minutes", "3 hours and 20 minutes"; under a minute, "one minute"."""
	m = int(round(max(0.0, secunde) / 60.0))
	if m <= 1:
		return _("un minut")
	if m < 60:
		return X.ngettext("%d minut", "%d minute", m) % m
	ore, m = divmod(m, 60)
	t_ore = X.ngettext("%d oră", "%d ore", ore) % ore
	if not m:
		return t_ore
	return _("%s și %s") % (t_ore, X.ngettext("%d minut", "%d minute", m) % m)


def text_plan(servicii, secunde, motor=False):
	"""What is collected and how long it takes, for screen and web."""
	if not servicii:
		return _(T_NIMIC)
	text = _(T_PLAN) % (X.text_numar(len(servicii)), text_durata(secunde))
	if motor:
		poz = []
		for s in servicii:
			if s.poz not in poz:
				poz.append(s.poz)
		if len(poz) > 1:
			text += u" " + _(T_PLAN_MOTOR) % (X.ngettext("%d poziție", "%d poziții", len(poz)) % len(poz))
	return text


def texte_mers(stare):
	"""(channel row, details row) while pass is running: same on TV and in web."""
	if stare.get("rotire"):
		linie = _(T_ROTIRE) % stare.get("pozitie", u"")
	else:
		linie = u" · ".join(x for x in (_(T_MERGE) % (stare.get("pas", 0), stare.get("total", 0)),
			stare.get("canal", u""), stare.get("pozitie", u"")) if x)
	n = stare.get("numar") or {}
	detalii = u" · ".join(x for x in (_(T_RAMAS) % stare["ramas"] if stare.get("ramas") else u"",
		_(T_NUMARATORI) % (n.get(CULES, 0), n.get(CRIPTAT, 0), n.get(FARA_SEMNAL, 0))) if x)
	return linie, detalii


def text_rezultat(stare):
	"""End of a pass: what stopped and counters."""
	n = stare.get("numar") or {}
	randuri = []
	motiv = stare.get("motiv")
	if motiv == GATA:
		randuri.append(_(T_GATA))
	else:
		randuri.append(_(T_OPRIT) % (stare.get("pas") or stare.get("facute", 0), stare.get("total", 0)))
		if motiv in T_MOTIV:
			randuri.append(_(T_MOTIV[motiv]))
	randuri.append(_(T_REZULTAT) % (n.get(CULES, 0), n.get(CRIPTAT, 0), n.get(FARA_IMAGINE, 0), n.get(FARA_SEMNAL, 0),
		n.get(SARIT, 0) + n.get(REFUZAT, 0) + n.get(FARA_DATE, 0)))
	return u"\n".join(randuri)


# ---------------------------------------------------------------- status (resumption)

def stare_goala(optiuni, semn, poz_start):
	return {"fel": FEL_STARE, "v": 1, "optiuni": dict(optiuni), "semn": semn, "poz_start": poz_start,
		"urmatorul": None, "facute": 0, "total": 0, "numar": dict((r, 0) for r in REZULTATE), "fara_semnal_tp": [],
		"medii": {}, "lucrat_s": 0.0, "inceput": 0, "actualizat": 0, "motiv": None, "activ": False}


def citeste_stare(cale=None):
	"""State written, or None (missing, broken, other type)."""
	cale = cale or CALE_STARE
	try:
		with open(cale, "rb") as f:
			date = f.read(MAX_STARE + 1)
	except (IOError, OSError):
		return None
	if len(date) > MAX_STARE:
		return None
	try:
		d = json.loads(date.decode("utf-8"))
	except (ValueError, UnicodeDecodeError, RecursionError):
		return None
	if not isinstance(d, dict) or d.get("fel") != FEL_STARE or d.get("v") != 1:
		return None
	return d


def scrie_stare(d, cale=None):
	"""Atomic: .new, fsync, os.replace. Do not discard; -> True if written."""
	cale = cale or CALE_STARE
	nou = cale + ".nou"
	try:
		date = json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
		if len(date) > MAX_STARE:
			d = dict(d)
			d["fara_semnal_tp"] = list(d.get("fara_semnal_tp") or [])[-MAX_TP_FARA_SEMNAL // 4:]
			date = json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except Exception as e:
		_jurnal("starea nu s-a putut scrie: %s" % e)
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def se_poate_relua(stare, optiuni, semn):
	"""Same choices, same lamedb and an unfinished pass: stopped (reason written) or interrupted without managing to
	write the reason (power, interface restart, kill -9: state written on the way has reason None)."""
	return bool(stare) and stare.get("optiuni") == dict(optiuni) and stare.get("semn") == semn and \
		bool(stare.get("urmatorul")) and stare.get("motiv") != GATA


def plan_complet(servicii_toate, optiuni, poz_start=None, baza=None, stare=None):
	"""{"rest": remaining plan, "i0": index of the first channel in the whole plan, "total", "whole"}. The whole plan is the
	order of all chosen services; a resumption starts from the `urmatorul` key of the state. The unknown filter and
	transponders without signal of the resumption apply only to the rest."""
	alese = alege(servicii_toate, optiuni.get("pozitie"), bool(optiuni.get("fta")))
	if optiuni.get("fta") and baza is not None:
		# lamedb keeps CAIDs only when scanning saw them in SDT; access noted in database completes them (rows without
		# ca group are not unpacked).
		cu_ca = set(baza.chei_cu(("ca",)))
		alese = [s for s in alese if s.cheie not in cu_ca or not criptat_in_baza(baza, s.cheie)]
	intreg = ordoneaza(alese, poz_start)
	i0 = 0
	if stare and stare.get("urmatorul"):
		for i, s in enumerate(intreg):
			if s.cheie == stare["urmatorul"]:
				i0 = i
				break
	rest = intreg[i0:]
	if stare:
		fara = set(stare.get("fara_semnal_tp") or ())
		if fara:
			rest = [s for s in rest if s.cheie_tp() not in fara]
	if optiuni.get("necunoscute") and baza is not None:
		rest = necunoscute(baza, rest)
	return {"rest": rest, "i0": i0, "total": len(intreg), "intreg": intreg}


def plan(servicii_toate, optiuni, poz_start=None, baza=None, stare=None):
	"""(remaining plan, i0, total of the entire plan), as plan_complet."""
	p = plan_complet(servicii_toate, optiuni, poz_start, baza, stare)
	return p["rest"], p["i0"], p["total"]


# ---------------------------------------------------------------- on receiver (enigma2; late imports)

TIC_MS = 400
VERIFICARI_S = 30.0             # recordings, track reading
INREGISTRARE_INAINTE_S = 300    # a recording starting in this many seconds stops the pass.
PAZNIC_REINNOIRE_S = 3600.0     # the "busy" sign of the watchdog is taken again (HdsPaznic forgets it after 6 hours)
TASTE_DUPA_PORNIRE_S = 1.5      # releasing the key that started the pass does not stop it.
ZAP_ASTEPTARE_S = 2.0           # after playService, a different channel played than the requested one means the user changed the channel.
PROBA_DECODOR = 4               # free TV channels without image, without any seen: decoder is considered without image.
CHEIE_PAZNIC = "culegere-canale"

_LAMEDB = {"semn": None, "servicii": []}
_RULARE = {"trecere": None, "ultima": None}


def _cheie_ref(ref):
	return X.cheie_din_ref(ref or "") or ""


def semnatura_lamedb(cale=None):
	cale = cale or os.path.join(X.DIRECTOR, "lamedb")
	try:
		st = os.stat(cale)
	except OSError:
		return None
	return [int(st.st_mtime), int(st.st_size)]


def servicii_curente(cale=None):
	"""(services, signature) from lamedb, read again only when changed (size, date)."""
	semn = semnatura_lamedb(cale)
	if semn is None:
		return [], None
	if semn != _LAMEDB["semn"]:
		text, semn = citeste_lamedb(cale)
		_LAMEDB["servicii"] = servicii_din_lamedb(text) if text else []
		_LAMEDB["semn"] = semn
	return _LAMEDB["servicii"], _LAMEDB["semn"]


def optiuni_implicite():
	return {"pozitie": None, "fta": False, "necunoscute": True}


def optiuni_din(pozitie=None, fta=False, necunoscute=True):
	"""Choices as dict (same form as in state file, so resume recognizes them)."""
	try:
		pozitie = int(pozitie) if pozitie not in (None, "", "toti") else None
	except (TypeError, ValueError):
		pozitie = None
	if pozitie is not None and not 0 <= pozitie < 3600:
		pozitie = None
	return {"pozitie": pozitie, "fta": bool(fta), "necunoscute": bool(necunoscute)}


def alegeri_pozitii(servicii):
	"""[(None, "All (N)"), (position, "19.2°E (N)"), ...] from west to east, for screen and web."""
	rez = [(None, u"%s (%d)" % (_(T_TOTI), len(servicii)))]
	for p, n in pozitii(servicii):
		rez.append((p, u"%s (%d)" % (X.text_pozitie(p), n)))
	return rez


class Receptor(object):
	"""What the pass touches on the receiver (navigation, signal, standby, recordings, keys, watchdog,
	collection notes), in one place; tests on PC give a false one."""

	def __init__(self, nav):
		self.nav = nav

	def ceas(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def ref_curent(self):
		try:
			r = self.nav.getCurrentlyPlayingServiceReference()
			return r.toString() if r is not None else ""
		except Exception:
			return ""

	def ref_obiect(self):
		try:
			return self.nav.getCurrentlyPlayingServiceReference()
		except Exception:
			return None

	def porneste_ref(self, ref, din_nou=False):
		"""ref: text or eServiceReference. Without code question: protected channels are skipped before. din_nou: and when it is the very
		channel being played (Navigation.playService would ignore the request, and collection would no longer note anything)."""
		try:
			if isinstance(ref, str):
				from enigma import eServiceReference
				ref = eServiceReference(ref)
			try:
				self.nav.playService(ref, checkParentalControl=False, forceRestart=din_nou)
			except TypeError:
				self.nav.playService(ref)
		except Exception as e:
			_jurnal("pornirea canalului: %s" % e)

	def semnal_prins(self):
		"""True / False by tuner state of the played channel; None when unknown."""
		try:
			service = self.nav.getCurrentService()
			fe = service.frontendInfo() if service is not None else None
			d = fe.getFrontendStatus() if fe is not None else None
		except Exception:
			return None
		if not d:
			return None
		stare = str(d.get("tuner_state") or "").upper()
		if stare == "LOCKED":
			return True
		if stare in ("FAILED", "LOSTLOCK"):
			return False
		prins = d.get("tuner_locked")
		return None if prins is None else bool(prins)

	def standby(self):
		try:
			from Screens import Standby
			return Standby.inStandby is not None
		except Exception:
			return False

	def inregistrare_acum(self):
		try:
			return bool(self.nav.getRecordings())
		except Exception:
			return False

	def inregistrare(self):
		"""True when a recording is running or starting (or changing the channel) in INREGISTRARE_INAINTE_S."""
		if self.inregistrare_acum():
			return True
		try:
			from Components import HdsMotorTuner
			s = HdsMotorTuner.secundePanaLaInregistrare()
			return s is not None and s <= INREGISTRARE_INAINTE_S
		except Exception:
			return False

	def actualizare_pistelor(self):
		""""Update tracks" (Screens/HdsCautareCanale.py) now works."""
		try:
			from Screens import HdsCautareCanale
			return HdsCautareCanale._actualizare.get("ecran") is not None
		except Exception:
			return False

	def protejat(self, ref):
		"""Channel is under parental control (then it does not start: it would ask for the code)."""
		try:
			from Components.config import config
			pc = config.ParentalControl
			if not (pc.configured.value and pc.servicepinactive.value):
				return False
		except Exception:
			return False
		try:
			from Components.ParentalControl import parentalControl
			from enigma import eServiceReference
			return parentalControl.getProtectionLevel(eServiceReference(ref).toCompareString()) != -1
		except Exception:
			return True

	def paznic(self, da):
		try:
			from Components import HdsPaznic
		except ImportError:
			return
		HdsPaznic.liber(CHEIE_PAZNIC)
		if da:
			HdsPaznic.ocupat(CHEIE_PAZNIC, HdsPaznic.MOTIV_PISTE, HdsPaznic.DURATA_PISTE_S)

	def asculta_note(self, functie, da):
		try:
			from Components import HdsCulegereCanale as C
		except ImportError:
			return
		(C.asculta if da else C.nu_mai_asculta)(functie)

	def culegerea_merge(self):
		try:
			from Components import HdsCulegereCanale as C
			return C.activ()
		except Exception:
			return False

	def taste(self, functie, da):
		try:
			from enigma import eActionMap
			if da:
				eActionMap.getInstance().bindAction("", -0x7FFFFFFF, functie)
			else:
				eActionMap.getInstance().unbindAction("", functie)
		except Exception as e:
			_jurnal("tastele: %s" % e)

	def motor(self):
		try:
			from Components import HdsPisteCanale
			return HdsPisteCanale.are_motor()
		except Exception:
			return False

	def refuz_pozitie(self, poz):
		"""(type, translated text) for the satellite pos toward which the antenna is not rotating now: ("loc", ...) USALS
		motor with antenna location not set, ("horizon", ...) satellite below horizon from set location; otherwise (None, None).
		Same gate as NimManager (these satellites do not reach the core) and as black screen (Components/HdsEcranNegru.py)."""
		try:
			from Components import HdsLocul
			if HdsLocul.blocatDeLoc(poz):
				return "loc", _(HdsLocul.MESAJ_FARA_LOC)
			if HdsLocul.blocatDeOrizont(poz):
				return "orizont", HdsLocul.textSubOrizont(poz)
		except Exception as e:
			_jurnal("locul antenei: %s" % e)
		return None, None

	def model_motor(self):
		try:
			from Components import HdsMotorViteza
			for v in HdsMotorViteza.calibrare().sloturi.values():
				if v.get("esantioane"):
					return model_motor(v["esantioane"])
		except Exception as e:
			_jurnal("viteza motorului: %s" % e)
		return model_motor()

	def pozitie(self):
		"""Current antenna position: the one known by core for motor, otherwise of the played channel; None."""
		try:
			from Components import HdsMotorTuner
			sec = HdsMotorTuner.controlSec()
			for slot, _nume in HdsMotorTuner.tunereCuMotor():
				p = int(sec.hdsKnownRotorPosition(slot))
				if 0 <= p < 3600:
					return p
		except Exception:
			pass
		k = _cheie_ref(self.ref_curent()).split(":")
		if len(k) == 4:
			try:
				p = int(k[1], 16) >> 16
				return p if 0 < p < 3600 else None
			except ValueError:
				return None
		return None

	def baza(self):
		return B.baza()

	def salveaza_baza(self):
		"""Database write at the end of the pass (reason UPDATE: no threshold, counted in daily budget)."""
		try:
			b = B.baza_existenta()
			if b is not None:
				b.salveaza(B.ACTUALIZARE)
		except Exception as e:
			_jurnal("scrierea bazei: %s" % e)


def plan_receptor(optiuni, de_la_capat=False, receptor=None, cale_stare=None, cale_lamedb=None):
	"""Plan for screen, web, and startup: {rest, i0, total, whole, state, resume, sign, poz_start, motor, model,
	seconds, text, text_reluare, services}."""
	servicii, semn = servicii_curente(cale_lamedb)
	stare = None if de_la_capat else citeste_stare(cale_stare)
	relua = se_poate_relua(stare, optiuni, semn)
	poz_start = stare.get("poz_start") if relua else (receptor.pozitie() if receptor is not None else None)
	baza = receptor.baza() if receptor is not None and (optiuni.get("necunoscute") or optiuni.get("fta")) else None
	p = plan_complet(servicii, optiuni, poz_start, baza, stare if relua else None)
	motor = receptor.motor() if receptor is not None else False
	model = receptor.model_motor() if receptor is not None and motor else model_motor()
	medii = (stare.get("medii") or {}) if relua else {}
	secunde = secunde_ramase(p["rest"], medii, motor, model, poz_start)
	p.update({"stare": stare, "relua": relua, "semn": semn, "poz_start": poz_start, "motor": motor, "model": model,
		"secunde": secunde, "servicii": servicii, "text": text_plan(p["rest"], secunde, motor),
		"text_reluare": (_(T_RELUARE) % (p["i0"] + 1, p["total"])) if relua else u""})
	return p


def poarta_motor(servicii, refuz_pozitie):
	"""(services to try, refusal text or None) for plan `servicii`, before startup (assistance 289712: Detailed
	scan of 1 h 40 min, all "no signal", with USALS motor and location unset; assistance AS12, 14.11 01:25: satellites
	below horizon from location). refuz_pozitie(pos) -> (type, text), as Receiver.refuz_pozitie:
	  - a satellite of the plan requires antenna location, not set: does not start at all (location text, OK = his choice);
	  - satellites below the horizon from the set location are removed from the plan (the kernel does not rotate the antenna towards them); if
	    nothing remains, it does not start (text of the
	first). Without motor, refuz_pozitie gives (None, None) everywhere and the plan remains whole."""
	refuzuri = {}
	for s in servicii:
		if s.poz not in refuzuri:
			refuzuri[s.poz] = refuz_pozitie(s.poz) or (None, None)
	for poz in sorted(refuzuri, key=lambda p: p - 3600 if p > 1800 else p):
		if refuzuri[poz][0] == "loc":
			return [], refuzuri[poz][1]
	rest = [s for s in servicii if refuzuri[s.poz][0] is None]
	if servicii and not rest:
		return [], refuzuri[servicii[0].poz][1]
	return rest, None


def motiv_refuz(receptor):
	"""Text (untranslated) for which the pass cannot start now, or None."""
	if _RULARE["trecere"] is not None:
		return T_MERGE_DEJA
	if receptor.standby():
		return T_STANDBY
	if receptor.actualizare_pistelor():
		return T_ACTUALIZARE
	if receptor.inregistrare_acum():
		return T_INREGISTRARE_ACUM
	if receptor.inregistrare():
		return T_INREGISTRARE_CURAND
	return None


def porneste(nav, optiuni, de_la_capat=False, la_pas=None, la_sfarsit=None, receptor=None, cale_stare=None,
		cale_lamedb=None):
	"""-> (pass, None) or (None, translated text for human)."""
	receptor = receptor or Receptor(nav)
	motiv = motiv_refuz(receptor)
	if motiv:
		return None, _(motiv)
	info = plan_receptor(optiuni, de_la_capat, receptor, cale_stare, cale_lamedb)
	if info["semn"] is None:
		return None, _(T_FARA_LAMEDB)
	if not info["rest"]:
		return None, _(T_NIMIC)
	rest, refuz = poarta_motor(info["rest"], getattr(receptor, "refuz_pozitie", lambda poz: (None, None)))
	if refuz:
		return None, refuz
	if len(rest) != len(info["rest"]):
		_jurnal("scosi %d de canale de pe satelitii sub orizont din locul antenei" % (len(info["rest"]) - len(rest)))
		info["rest"] = rest
	t = Trecere(receptor, info, optiuni, la_pas, la_sfarsit, cale_stare)
	_RULARE["trecere"] = t
	t.porneste()
	return t, None


def opreste(motiv=OPRIT_CERUT):
	t = _RULARE["trecere"]
	if t is None:
		return False
	t.opreste(motiv)
	return True


def in_curs():
	return _RULARE["trecere"] is not None


def stare_rulare():
	"""Pass in progress (state()), otherwise last one, with result text; None if none since startup."""
	t = _RULARE["trecere"]
	if t is not None:
		return t.stare()
	return _RULARE["ultima"]


class Trecere(object):
	"""Pass on the receiver: starts channels one by one and moves on after judeca_note. Stops at a key, at a recording
	(which is running or starting soon), at standby, at another channel set by someone else, at "Update tracks" or on
	demand; at the end it puts back the previous channel (only over the channel set by it) and writes the state."""

	def __init__(self, receptor, info, optiuni, la_pas=None, la_sfarsit=None, cale_stare=None,
			ceasornic=None):
		self.r = receptor
		self.rest = list(info["rest"])
		self.total = info["total"]
		self.ordine = dict((s.cheie, i) for i, s in enumerate(info["intreg"]))
		self.motor, self.model = info["motor"], info["model"]
		self.poz = info["poz_start"]
		self.la_pas = la_pas
		self.la_sfarsit = la_sfarsit
		self.cale_stare = cale_stare
		self.ceasornic = ceasornic or _monoton
		if info["relua"]:
			st = info["stare"]
		else:
			st = stare_goala(optiuni, info["semn"], info["poz_start"])
		st["total"] = self.total
		st["motiv"] = None
		st["activ"] = True
		st["inceput"] = int(time.time())
		if not isinstance(st.get("medii"), dict):
			st["medii"] = {}
		numar = st.get("numar") if isinstance(st.get("numar"), dict) else {}
		st["numar"] = dict((r, int(numar.get(r, 0) or 0)) for r in REZULTATE)
		self.st = st
		self.fara_tp = set(st.get("fara_semnal_tp") or ())
		self.tacute = {}
		self.k = -1
		self.s = None
		self.o = None
		self.gata = False
		self.original = None
		self.pornit_la = 0.0
		self.ultima_verificare = 0.0
		self.paznic_la = 0.0
		self.ultima_scriere = 0.0
		self.facute_acum = 0
		self.imagini = 0
		self.fara_imagine_libere = 0
		self.asteapta_imagine = True
		self.ceas = receptor.ceas(self._tic)
		self.ceasOprire = receptor.ceas(self._oprireDinTasta)

	# ---- start and stop
	def porneste(self):
		self.pornit_la = self.ceasornic()
		self.ultima_scriere = self.pornit_la
		self.ultima_verificare = self.pornit_la
		self.original = self.r.ref_obiect()
		self.r.paznic(True)
		self.paznic_la = self.pornit_la
		self.r.asculta_note(self._nota, True)
		self.r.taste(self._tasta, True)
		_jurnal("pornita: %d canale de pornit din %d, pozitia de plecare %s, motor %s, culegerea %s" % (
			len(self.rest), self.total, self.poz, self.motor, self.r.culegerea_merge()))
		self._urmatorul()
		if not self.gata:
			self.ceas.start(TIC_MS, False)

	def opreste(self, motiv=OPRIT_CERUT):
		self._termina(motiv, True)

	def _tasta(self, key, flag):
		# C++ call (eActionMap) for any key: nothing difficult here, the stop comes from its own clock
		try:
			if flag == 0 and not self.gata and self.ceasornic() - self.pornit_la >= TASTE_DUPA_PORNIRE_S:
				self.ceasOprire.start(0, True)
		except Exception:
			pass
		return 0

	def _oprireDinTasta(self):
		self._termina(OPRIT_TASTA, True)

	def _termina(self, motiv, pune_inapoi):
		if self.gata:
			return
		self.gata = True
		self.ceas.stop()
		self.r.taste(self._tasta, False)
		self.r.asculta_note(self._nota, False)
		self.r.paznic(False)
		if pune_inapoi and self.original is not None and self.s is not None and \
				_cheie_ref(self.r.ref_curent()) == self.s.cheie:
			self.r.porneste_ref(self.original)
		if motiv == GATA:
			self.st["urmatorul"] = None
		self.st["motiv"] = motiv
		self.st["activ"] = False
		self.st["actualizat"] = int(time.time())
		scrie_stare(self.st, self.cale_stare)
		# a single database write at the end of the pass (like "Update tracks"): without it, what was collected after the last threshold
		# would be lost during a power failure; it only writes the usual collection along the way, at its threshold
		self.r.salveaza_baza()
		stare = self.stare()
		stare["text"] = text_rezultat(stare)
		_RULARE["ultima"] = stare
		if _RULARE["trecere"] is self:
			_RULARE["trecere"] = None
		_jurnal("sfarsit: %s, %d canale acum, %s" % (motiv, self.facute_acum, self.st["numar"]))
		if self.la_sfarsit is not None:
			try:
				self.la_sfarsit(stare)
			except Exception as e:
				_jurnal("la sfarsit: %s" % e)

	# ---- channels
	def _urmatorul(self):
		while not self.gata:
			self.k += 1
			if self.k >= len(self.rest):
				self._termina(GATA, True)
				return
			s = self.rest[self.k]
			self.st["urmatorul"] = s.cheie
			self.st["facute"] = self.ordine.get(s.cheie, 0)
			if s.cheie_tp() in self.fara_tp or self.r.protejat(s.ref):
				self.st["numar"][SARIT] += 1
				continue
			rabdare = rabdare_motor(self.poz, s.poz, self.motor, self.model)
			self.s = s
			self.o = Observatie(self.ceasornic(), s.radio, rabdare)
			self.r.porneste_ref(s.ref, din_nou=True)
			self._anunta()
			return

	def _nota(self, k, grupe):
		o, s = self.o, self.s
		if o is None or s is None or k != s.cheie or self.gata:
			return
		if "pmt" in grupe and o.t_pmt is None:
			o.t_pmt = self.ceasornic()
		ca = grupe.get("ca")
		if isinstance(ca, (list, tuple)) and ca:
			o.criptat = ca[0] == 1
		vd = grupe.get("vd")
		if isinstance(vd, (list, tuple)) and len(vd) > 1:
			o.vd_notat = True
			if isinstance(vd[1], int) and vd[1] > 0:
				o.vd_inaltime = vd[1]

	def _tic(self):
		try:
			self._pas()
		except Exception as e:
			_jurnal("pasul: %s" % e)
			self._termina(OPRIT_EROARE, True)

	def _pas(self):
		if self.gata or self.o is None:
			return
		acum = self.ceasornic()
		o, s = self.o, self.s
		if self.r.standby():
			self._termina(OPRIT_STANDBY, False)
			return
		if acum - o.t0 >= ZAP_ASTEPTARE_S and _cheie_ref(self.r.ref_curent()) != s.cheie:
			self._termina(OPRIT_ALT_CANAL, False)
			return
		if acum - self.ultima_verificare >= VERIFICARI_S:
			self.ultima_verificare = acum
			if self.r.inregistrare():
				self._termina(OPRIT_INREGISTRARE, True)
				return
			if self.r.actualizare_pistelor():
				self._termina(OPRIT_CERUT, False)
				return
		if acum - self.paznic_la >= PAZNIC_REINNOIRE_S:
			self.paznic_la = acum
			self.r.paznic(True)
		prins = self.r.semnal_prins()
		if prins is True:
			o.fara_semnal = False
		elif prins is False and o.t_pmt is None and acum - o.t0 >= SEMNAL_MIN_S + o.rabdare:
			o.fara_semnal = True
		r = judeca_note(o, acum, self.asteapta_imagine)
		if r is not None:
			self._rezultat(r, acum)
		elif self.la_pas is not None and int(acum * 1000 / TIC_MS) % 5 == 0:
			self._anunta()

	def _rezultat(self, r, acum):
		o, s = self.o, self.s
		durata = acum - o.t0
		self.st["numar"][r] += 1
		if r == FARA_SEMNAL:
			tp = s.cheie_tp()
			# a silent channel only matters when the tuner state was known (otherwise silence says nothing about the transponder)
			if o.fara_semnal is not None:
				self.tacute[tp] = self.tacute.get(tp, 0) + 1
			if o.fara_semnal or self.tacute.get(tp, 0) >= 2:
				self.fara_tp.add(tp)
				self.st["fara_semnal_tp"] = sorted(self.fara_tp)[-MAX_TP_FARA_SEMNAL:]
		if not o.rabdare and r in (CULES, CRIPTAT, FARA_IMAGINE):
			actualizeaza_media(self.st["medii"], s.radio, durata)
		if not s.radio and not o.criptat and o.t_pmt is not None:
			if r == CULES:
				self.imagini += 1
				if not self.asteapta_imagine:
					_jurnal("decodorul da iar imagine")
				self.asteapta_imagine = True
			elif r == FARA_IMAGINE and self.imagini == 0:
				self.fara_imagine_libere += 1
				if self.asteapta_imagine and self.fara_imagine_libere >= PROBA_DECODOR:
					self.asteapta_imagine = False
					_jurnal("decodorul nu da imagine pe niciun canal liber (%d); TV liber judecat la codec" %
						self.fara_imagine_libere)
		self.facute_acum += 1
		self.st["lucrat_s"] = float(self.st.get("lucrat_s") or 0) + durata
		self.poz = s.poz
		self.st["urmatorul"] = self.rest[self.k + 1].cheie if self.k + 1 < len(self.rest) else None
		if self.facute_acum % SCRIERE_CANALE == 0 or acum - self.ultima_scriere >= SCRIERE_S:
			self.ultima_scriere = acum
			self.st["actualizat"] = int(time.time())
			scrie_stare(self.st, self.cale_stare)
		self._urmatorul()

	# ---- status for screen and web
	def ramase_s(self):
		ramase = self.rest[self.k + 1:] if self.k >= 0 else self.rest
		curent = 0.0
		if self.s is not None and self.o is not None and not self.gata:
			curent = max(0.0, (MEDIE_RADIO_S if self.s.radio else MEDIE_TV_S) - (self.ceasornic() - self.o.t0))
		return secunde_ramase(ramase, self.st.get("medii"), self.motor, self.model, self.poz) + curent

	def stare(self):
		s, o = self.s, self.o
		ramas = self.ramase_s() if not self.gata else 0.0
		rotire = bool(o is not None and o.rabdare and o.t_pmt is None and not self.gata)
		return {
			"activ": not self.gata,
			"pas": int(self.st.get("facute", 0)) + 1,
			"total": self.total,
			"facute": int(self.st.get("facute", 0)) + (1 if self.gata and self.st.get("motiv") == GATA else 0),
			"canal": s.nume if s is not None else u"",
			"pozitie": X.text_pozitie(s.poz) if s is not None else u"",
			"radio": bool(s.radio) if s is not None else False,
			"rotire": rotire,
			"ramas_s": int(ramas),
			"ramas": text_durata(ramas) if not self.gata else u"",
			"numar": dict(self.st["numar"]),
			"motiv": self.st.get("motiv"),
			"acum": self.facute_acum,
		}

	def _anunta(self):
		if self.la_pas is not None:
			try:
				self.la_pas(self.stare())
			except Exception as e:
				_jurnal("progres: %s" % e)
