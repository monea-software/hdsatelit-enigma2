# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImportAltaImagine.py: la prima pornire a imaginii, cand nu e nicio copie HD Satelit de pus la loc, canalele si
# setarile din copia altei imagini Enigma2, numai dupa o intrebare.
#
# Drumul:
#   1. tools/enigma2.sh.in ruleaza Components/HdsCopieSetari.py pornire inainte de enigma2. La prima pornire a unei
#      imagini proaspat scrise (fara settings si fara semnul "gata" al trusei), cand dupa asteptarea stick-ului nu e
#      nicio copie HD Satelit a acestui model, pornire() scrie aici starea CAUTA (marcheaza_cautarea), fara alta
#      cautare: pornirea receptorului nu se lungeste.
#   2. Dupa pornirea sesiunii (HdsCopieSetari.porneste -> porneste): cautarea surselor a importului existent
#      (HdsImportSurse.porneste_cautarea, pe firul ei; aceeasi stare ca ecranul "Import canale și setări" si pagina
#      web /import). Se alege prima sursa buna (alege_sursa): pe un stick sau un disc, cu lista de canale, nu o copie
#      HD Satelit (sub hdsatelit/: pe aceea o pune la loc pornire(), cand e a acestui model). Fara asa ceva: starea
#      NIMIC, nimic pe ecran.
#   3. Cu o sursa: starea INTREBARE si intrebarea pe televizor, prin coada de notificari (se deschide cand InfoBar e
#      in fata, deci dupa asistentul de pornire si dupa meniul pe care il deschide), cu "Da" ales; aceeasi intrebare
#      in web (pagina /import si banda de pe prima pagina). Raspunsul dat intr-o parte inchide intrebarea din cealalta.
#      Nu (si EXIT, care la caseta de mesaj inseamna Nu) = starea NU: nu se mai intreaba, importul ramane in meniu.
#      Fara raspuns (interfata repornita inainte), la urmatoarea pornire a interfetei se cauta si se intreaba din nou.
#   4. Da = importul existent (HdsImportSurse.porneste_importul) cu alegerile primei porniri (ALEGERI_PRIMA):
#      canalele si buchetele, setarile antenei, inregistrarile programate, piconurile si setarile generale sigure
#      (Components/HdsImportExtra.CHEI_SIGURE; limba ramane cea din asistent), cele pe care copia le are; reteaua si
#      Wi-Fi-ul numai cand receptorul nu are deja o retea care merge (retea_merge: reteaua din asistent nu se strica);
#      modulele de acces (fisierele lor copiate ca atare, pachetele instalate din nou, modulul ales);
#      pluginurile numai cu oferta. Skinul nu se aduce. Copia de siguranta, arhivele, limitele si lista alba sunt ale
#      importului.
#   5. La capat: starea GATA cu rezumatul (ce s-a adus, cu numere, si ce nu), aratat o data pe televizor si in web;
#      apoi, pe televizor, oferta pluginurilor (cate unul, cu intrebarea de la Extensii) si, cand setarile
#      asteapta repornirea interfetei, intrebarea daca o reporneste acum. In web oferta e in rezumat.
#   6. 0.7.7: starea NIMIC nu mai e definitiva cat timp omul nu are canale (are_canale): un stick sau un disc montat mai
#      tarziu (harddiskmanager, "add") si fiecare pornire a interfetei reiau aceeasi cautare (reia_cautarea), deci copia
#      de pe stickul pus dupa prima pornire, sau cu receptorul oprit, aduce intrebarea; fara copie: NIMIC, fara mesaj.
#      Cautarea vede si locurile altor imagini din memoria receptorului (HdsImportSurse.surse_memorie, mediul "memorie").
# Starea sta in /home/root/hds-restaurare/alta-imagine.json (dosarul restaurarii HD Satelit, in afara /etc/enigma2:
# o resetare la valorile din fabrica nu o aduce inapoi), scrisa atomic: starea, numere si calea copiei, fara valori din
# settings. Variabila HDS_RADACINA e numai pentru probe, ca la HdsCopieSetari.
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC il folosesc direct.

import json
import os
import re
import time

# acelasi dosar ca HdsCopieSetari.DOSAR_RESTAURARE (un test le compara)
DOSAR_RESTAURARE = "home/root/hds-restaurare"
FISIER_STARE = "alta-imagine.json"
MAX_STARE = 64 * 1024
CALE_ETC = "/etc/enigma2"

CAUTA = "cauta"            # prima pornire fara copie HD Satelit: de cautat dupa pornirea sesiunii
INTREBARE = "intrebare"    # sursa gasita, intrebarea deschisa pe televizor si in web
DA = "da"                  # raspunsul a fost Da, importul lucreaza
GATA = "gata"              # importul s-a terminat; rezumatul e in stare
NU = "nu"                  # raspunsul a fost Nu: nu se mai intreaba
NIMIC = "nimic"            # cautarea nu a gasit nicio copie a altei imagini
STARI = (CAUTA, INTREBARE, DA, GATA, NU, NIMIC)
DESCHISE = (CAUTA, INTREBARE)

# "memorie": locul altei imagini din memoria receptorului (pornire multipla), gasit fara stick (HdsImportSurse)
MEDII_BUNE = ("stick", "disc", "memorie")
# copiile HD Satelit stau pe mediu sub HdsCopieSetari.DOSAR_PE_MEDIU ("hdsatelit/copii-setari")
PREFIX_COPII_HDS = "hdsatelit/"
# rețeaua numai cand receptorul nu are deja una care merge (retea_merge); pluginurile numai cu oferta; modulele de
# acces: fisierele copiate ca atare si pachetele instalate din nou (HdsImportExtra.importa_acces, regula din 31.10.2026)
ALEGERI_PRIMA = {"canale": True, "tunere": True, "temporizatoare": True, "retea": True, "picon": True,
	"generale": True, "acces": True, "pachete": True}
MAX_TEXT_SURSA = 70
# tipurile de serviciu radio din lamedb (al cincilea camp al randului serviciului): 2 = radio, 10 = radio AAC
TIPURI_RADIO = (2, 10)
TIPAR_BUCHET_INDEX = re.compile(r'^#SERVICE\s+1:7:\d+:.*FROM BOUQUET "', re.I)
TIPAR_TIMER = re.compile(r"<timer[\s>/]")
PREFIX_BUCHET_IMAGINE = "userbouquet.hds_"   # acelasi ca HdsImportSurse.PREFIX_BUCHET_IMAGINE (un test le compara)
# Omul "are canale" (are_canale): servicii in lamedb puse de el (scanare, liste, import), nu de imagine. Imaginea scrie
# singura numai purtatorii releului (Hds/DabT2/lamedb.py: FURNIZOR, FURNIZORI, FURNIZOR_ABERTIS) si buchetele ei
# (userbouquet.hds*: DAB+, DVB-T2, IPTV, DVB-I).
FURNIZORI_IMAGINE = ("HDSatelit T2-MI", "HDSatelit ETI", u"Abertis 30\u00b0W")
PREFIX_BUCHETE_IMAGINE = "userbouquet.hds"
TIPAR_SERVICIU_BUCHET = re.compile(r"^#SERVICE\s+(?!1:64:)(?!1:7:)\S")   # fara etichete si fara trimiteri la buchete
LINISTE_DISC_MS = 5000   # dupa ultimul anunt de stick montat (un stick are mai multe partitii), apoi cautarea


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsImportAltaImagine] %s" % text)


# ---------------------------------------------------------------- starea pe disc

def radacina(rad=None):
	if rad:
		return rad
	return os.environ.get("HDS_RADACINA") or "/"


def cale_stare(rad=None):
	return os.path.join(radacina(rad), *(DOSAR_RESTAURARE.split("/") + [FISIER_STARE]))


def citeste_starea(rad=None):
	"""Starea din fisier ({"stare", "cand", "sursa", "rezumat", ...}); {} cand lipseste sau nu se poate citi."""
	try:
		with open(cale_stare(rad), "rb") as f:
			date = f.read(MAX_STARE + 1)
	except (OSError, IOError):
		return {}
	if len(date) > MAX_STARE:
		return {}
	try:
		st = json.loads(date.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return {}
	if not isinstance(st, dict) or st.get("stare") not in STARI:
		return {}
	return st


def scrie_starea(st, rad=None):
	"""Scrie starea atomic (.nou, fsync, os.replace), drepturi 0600. True daca a mers."""
	cale = cale_stare(rad)
	nou = cale + ".nou"
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		date = json.dumps(st, ensure_ascii=True, sort_keys=True).encode("ascii")
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except (OSError, IOError, TypeError, ValueError) as eroare:
		_jurnal("starea nu s-a putut scrie: %s" % eroare.__class__.__name__)
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def _schimba(rad=None, **campuri):
	st = citeste_starea(rad)
	st.update(campuri)
	st["cand"] = int(time.time())
	scrie_starea(st, rad)
	return st


def marcheaza_cautarea(rad=None):
	"""Din HdsCopieSetari.pornire(), la prima pornire fara copie HD Satelit: starea CAUTA, numai daca nu s-a raspuns
	inca (Nu, Da, sau o cautare fara rezultat nu se intorc). True daca s-a scris."""
	st = citeste_starea(rad)
	if st and st.get("stare") not in DESCHISE:
		return False
	return scrie_starea({"stare": CAUTA, "cand": int(time.time())}, rad)


# ---------------------------------------------------------------- alegerea sursei

def _rel(s):
	return (s.get("rel") or "").replace("\\", "/").lstrip("/")


def sursa_potrivita(s):
	"""O sursa pentru intrebarea primei porniri: pe un stick, un disc sau in alt loc al memoriei (MEDII_BUNE), cu lista
	de canale (lamedb4 sau lamedb5 convertibil la import), nu o copie HD Satelit."""
	if not isinstance(s, dict) or s.get("mediu") not in MEDII_BUNE or not s.get("canale"):
		return False
	if not s.get("lamedb", True) and not s.get("lamedb5"):
		return False
	return not _rel(s).lower().startswith(PREFIX_COPII_HDS)


def sursa_exista(s):
	"""Copia e inca acolo. Locul altei imagini din memorie (HdsImportSurse, "memorie") e montat numai cat tine cautarea
	si importul, deci pentru el ajunge partitia; importul il monteaza din nou."""
	mem = s.get("memorie")
	if isinstance(mem, dict):
		return os.path.exists(mem.get("dispozitiv") or "")
	return os.path.exists(s.get("cale", ""))


def alege_sursa(surse):
	"""Prima sursa potrivita, in ordinea importului (stick-urile intai, pe fiecare cele mai noi intai): aceeasi pe care
	o alege si ecranul "Import canale și setări". None cand nu e niciuna."""
	for s in surse or []:
		if sursa_potrivita(s):
			return s
	return None


def alegeri_prima(sursa):
	"""Alegerile importului la prima pornire, fara cele pe care sursa nu le poate da."""
	from Components import HdsImportSurse
	return HdsImportSurse.alegeri_efective(ALEGERI_PRIMA, sursa)


# ---------------------------------------------------------------- numerele rezumatului

def numara_canale(cale):
	"""(canale TV, posturi de radio) din lamedb (formatul 4: dupa "services", cate trei randuri pe serviciu, al cincilea
	camp al primului rand e tipul). (0, 0) cand fisierul lipseste sau nu e bun."""
	tv = radio = 0
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			if not f.readline().startswith("eDVB services /"):
				return 0, 0
			in_servicii = False
			rand_serviciu = 0
			for rand in f:
				rand = rand.rstrip("\r\n")
				if not in_servicii:
					if rand == "services":
						in_servicii = True
					continue
				if rand == "end":
					break
				if rand_serviciu == 0:
					parti = rand.split(":")
					try:
						tip = int(parti[4])
					except (IndexError, ValueError):
						continue
					if tip in TIPURI_RADIO:
						radio += 1
					else:
						tv += 1
				rand_serviciu = (rand_serviciu + 1) % 3
	except (OSError, IOError):
		return 0, 0
	return tv, radio


def numara_buchete(dosar, pastrate=()):
	"""Listele de canale din bouquets.tv si bouquets.radio (randurile "FROM BOUQUET"), cum le vede omul, fara listele
	imaginii (userbouquet.hds_*: DAB+ si DVB-T2 din satelit) si fara `pastrate` (rezultatul importului,
	"buchete_pastrate": IPTV, Radio online, DVB-I, fluxurile omului), pe care importul le pastreaza, nu le aduce."""
	fara = ['"%s"' % p for p in (pastrate if isinstance(pastrate, (list, tuple)) else ()) if isinstance(p, str)]
	n = 0
	for nume in ("bouquets.tv", "bouquets.radio"):
		try:
			with open(os.path.join(dosar, nume), "r", encoding="utf-8", errors="replace") as f:
				n += sum(1 for rand in f if TIPAR_BUCHET_INDEX.match(rand.strip())
					and '"' + PREFIX_BUCHET_IMAGINE not in rand and not any(p in rand for p in fara))
		except (OSError, IOError):
			continue
	return n


def numara_temporizatoare(cale):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return len(TIPAR_TIMER.findall(f.read(8 * 1024 * 1024)))
	except (OSError, IOError):
		return 0


def are_canale(dosar_etc=None):
	"""Omul are deja canale: in lamedb un serviciu care nu e al imaginii (furnizorul lui nu e in FURNIZORI_IMAGINE), sau
	intr-un buchet al lui (nu userbouquet.hds*) un serviciu. Citirea se opreste la primul gasit (pe firul enigma2)."""
	dosar_etc = dosar_etc or CALE_ETC
	try:
		with open(os.path.join(dosar_etc, "lamedb"), "r", encoding="utf-8", errors="replace") as f:
			if f.readline().startswith("eDVB services /"):
				in_servicii = False
				rand_serviciu = 0
				for rand in f:
					rand = rand.rstrip("\r\n")
					if not in_servicii:
						in_servicii = rand == "services"
						continue
					if rand == "end":
						break
					if rand_serviciu == 2:
						furnizor = rand[2:].split(",", 1)[0] if rand.startswith("p:") else ""
						if furnizor not in FURNIZORI_IMAGINE:
							return True
					rand_serviciu = (rand_serviciu + 1) % 3
	except (OSError, IOError):
		pass
	try:
		nume = sorted(os.listdir(dosar_etc))
	except OSError:
		return False
	for n in nume:
		if not n.startswith("userbouquet.") or n.startswith(PREFIX_BUCHETE_IMAGINE) or not n.endswith((".tv", ".radio")):
			continue
		try:
			with open(os.path.join(dosar_etc, n), "r", encoding="utf-8", errors="replace") as f:
				if any(TIPAR_SERVICIU_BUCHET.match(rand.strip()) for rand in f):
					return True
		except (OSError, IOError):
			continue
	return False


def fa_rezumatul(rez, alegeri, sursa, dosar_etc=None):
	"""Rezumatul pastrat in stare (numai numere si texte de jurnal), din rezultatul importului si din fisierele scrise."""
	dosar_etc = dosar_etc or CALE_ETC
	rez = rez if isinstance(rez, dict) else {}
	setari = int(rez.get("setari") or 0)
	retea = rez.get("retea") if isinstance(rez.get("retea"), dict) else {}
	pachete = rez.get("pachete") if isinstance(rez.get("pachete"), dict) else {}
	acces = rez.get("acces") if isinstance(rez.get("acces"), dict) else {}

	def _nume(lista):
		return [str(n)[:80] for n in (lista or [])][:20]
	r = {
		"ok": bool(rez.get("ok")),
		"tv": 0, "radio": 0, "buchete": 0, "temporizatoare": 0,
		"setari": setari,
		"setari_antena": int(rez.get("setari_antena", setari) or 0) if setari else 0,
		"setari_generale": int(rez.get("setari_generale") or 0) if setari else 0,
		"note_tunere": [str(m)[:300] for m in (rez.get("note_tunere") or [])][:16] if setari else [],
		"canale_aplicate": rez.get("canale_aplicate"),
		"reincarcat": bool(rez.get("reincarcat")),
		"picon": int(rez.get("picon") or 0),
		"retea": bool(retea.get("adus")),
		"retea_intoarsa": bool(retea.get("intors")),
		"retea_lasata": bool(alegeri.get("retea_lasata")),
		"pachete_total": int(pachete.get("total") or 0),
		"pachete_oferite": [list(p)[:2] for p in (pachete.get("oferite") or [])][:60],
		"pachete_fara_lista": bool(pachete.get("fara_lista")),
		"copia_setari": bool(sursa and sursa.get("setari")),
		"copia_temporizatoare": bool(sursa and sursa.get("temporizatoare")),
		"copia_retea": bool(sursa and sursa.get("retea")),
		"copia_picon": bool(sursa and sursa.get("picon")),
		"copia_pachete": bool(sursa and sursa.get("pachete")),
		# modulele de acces: numai numere si numele pachetelor (HdsImportExtra.importa_acces)
		"acces_copiate": int(acces.get("copiate") or 0),
		"acces_puse": _nume(acces.get("puse")),
		"acces_deja": _nume(acces.get("deja")),
		"acces_lipsa": _nume(acces.get("lipsa")),
		"acces_amanate": _nume(acces.get("amanate")),
		"acces_ales": str(acces.get("ales") or "")[:80],
		"copia_acces": bool(sursa and sursa.get("acces")),
		"mesaje": [str(m)[:300] for m in (rez.get("mesaje") or [])][:16],
	}
	if rez.get("canale") and rez.get("canale_aplicate") is not False:
		if rez.get("baza_canale") != "neschimbata":
			r["tv"], r["radio"] = numara_canale(os.path.join(dosar_etc, "lamedb"))
		r["buchete"] = numara_buchete(dosar_etc, rez.get("buchete_pastrate"))
	if rez.get("temporizatoare") and alegeri.get("temporizatoare"):
		r["temporizatoare"] = numara_temporizatoare(os.path.join(dosar_etc, "timers.xml"))
	r["repornire"] = r["setari"] > 0 and r["ok"] and rez.get("canale_aplicate") is not False
	return r


# ---------------------------------------------------------------- textele

def text_sursa_scurt(s):
	"""Mediul si calea copiei (de pilda: Stick USB "X": backup/enigma2settingsbackup.tar.gz), cu calea taiata la
	stanga cand e prea lunga."""
	from Components import HdsImportSurse
	text = HdsImportSurse.text_sursa(s)
	if len(text) > MAX_TEXT_SURSA:
		text = "…" + text[-(MAX_TEXT_SURSA - 1):]
	return "%s: %s" % (s.get("mediu_nume", ""), text)


def text_intrebare(s):
	return _("Am găsit canalele și setările din altă imagine. Le aduc?") + "\n" + text_sursa_scurt(s)


def parti_rezumat(r):
	"""(ce s-a adus, ce nu): doua liste de texte scurte, aceleasi pe televizor si in web."""
	adus = []
	if r.get("tv"):
		adus.append(_("canale TV: %d") % r["tv"])
	if r.get("radio"):
		adus.append(_("posturi de radio: %d") % r["radio"])
	if r.get("buchete"):
		adus.append(_("liste de canale: %d") % r["buchete"])
	if r.get("temporizatoare"):
		adus.append(_("înregistrări programate: %d") % r["temporizatoare"])
	antena = r.get("setari_antena", r.get("setari"))
	if antena:
		adus.append(_("setările antenei (intră după repornirea interfeței)"))
	if r.get("setari_generale"):
		adus.append(_("setări generale: %d (intră după repornirea interfeței)") % r["setari_generale"])
	if r.get("retea"):
		adus.append(_("rețeaua și Wi-Fi"))
	if r.get("picon"):
		adus.append(_("piconuri: %d") % r["picon"])
	if r.get("acces_copiate"):
		adus.append(_("fișierele modulelor de acces: %d, copiate așa cum erau") % r["acces_copiate"])
	if r.get("acces_puse"):
		adus.append(_("modulele de acces, instalate din nou: %s") % ", ".join(_scurt(n) for n in r["acces_puse"]))
	if r.get("acces_ales"):
		adus.append(_("modulul ales: %s, pornit") % r["acces_ales"])
	neadus = []
	if not antena:
		neadus.append(_("setările antenei (nu sunt în copie pentru un tuner de satelit)"))
	neadus.append(_("limba (rămâne cea aleasă la pornire)"))
	if not r.get("retea"):
		if r.get("retea_lasata"):
			neadus.append(_("rețeaua și Wi-Fi (receptorul avea deja o rețea care merge)"))
		elif r.get("retea_intoarsa"):
			neadus.append(_("rețeaua și Wi-Fi (cu ele receptorul nu avea legătură; a rămas rețeaua de dinainte)"))
		elif r.get("copia_retea"):
			# reteaua e in copie, dar n-a fost aleasa (Retea si Wi-Fi: Nu): fara textul nu sunt in copie (integrare-0604)
			neadus.append(_("rețeaua și Wi-Fi"))
		else:
			neadus.append(_("rețeaua și Wi-Fi (nu sunt în copie)"))
	if not r.get("picon"):
		neadus.append(_("piconurile (nu sunt în copie; cele din dosarul picon de pe disc le arată imaginea direct de "
			"acolo)"))
	oferite = len(r.get("pachete_oferite") or ())
	if r.get("pachete_total"):
		neadus.append(_("pluginurile (în copie: %d; se pot instala acum: %d, din Meniu, Extensii)")
			% (r["pachete_total"], oferite))
	else:
		neadus.append(_("pluginurile (le pui din nou din Meniu, Extensii, din listă sau din fișier .ipk)"))
	neadus.append(_("skinul (skinurile altor imagini nu se potrivesc pe ecranele acestei imagini)"))
	if r.get("acces_lipsa"):
		neadus.append(_("modulele de acces %s (nu există în sursele de pachete ale imaginii; fișierele lor sunt "
			"copiate)") % ", ".join(_scurt(n) for n in r["acces_lipsa"]))
	if r.get("acces_amanate"):
		neadus.append(_("modulele de acces %s (se instalează singure la următoarea pornire a receptorului)")
			% ", ".join(_scurt(n) for n in r["acces_amanate"]))
	if not r.get("copia_acces") and not r.get("acces_copiate"):
		neadus.append(_("modulele de acces condiționat (nu sunt în copie)"))
	elif not r.get("acces_copiate"):
		neadus.append(_("fișierele modulelor de acces (nu s-au putut copia)"))
	return adus, neadus


def _scurt(nume):
	"""Numele aratat al unui pachet: fara enigma2-plugin-<categorie>- (HdsImportExtra.nume_scurt)."""
	try:
		from Components.HdsImportExtra import nume_scurt
	except ImportError:
		return nume
	return nume_scurt(nume)


def text_rezumat(r):
	"""Textul de pe televizor dupa import."""
	if r.get("intrerupt"):
		return _("Aducerea canalelor din altă imagine s-a oprit la o repornire a interfeței. Canalele se pot aduce "
			"oricând din Meniu, Scanare, Import canale și setări.")
	adus, neadus = parti_rezumat(r)
	if not r.get("ok") or not adus:
		randuri = [_("Fișierele copiei sunt pregătite, dar canalele nu au intrat în memoria receptorului.")
			if r.get("canale_aplicate") is False else _("Nu am adus nimic din copia altei imagini.")]
		randuri += [m for m in r.get("mesaje") or [] if m][-2:]
		randuri.append(_("Canalele se pot aduce oricând din Meniu, Scanare, Import canale și setări."))
		return "\n".join(randuri)
	return "\n".join([_("Am adus: %s.") % ", ".join(adus), _("Nu am adus: %s.") % ", ".join(neadus)]
		+ (r.get("note_tunere") or []))


def fereastra_rezumat(r):
	"""Ce primeste MessageBox pentru rezumatul de dupa import: ce s-a adus pe randuri, cu semn, iar ce nu s-a adus intr-o nota. Fraza de
	deasupra listei vine din traducerea textului intreg, taiata la locul listei."""
	adus, neadus = parti_rezumat(r)
	if r.get("intrerupt") or not r.get("ok") or not adus:
		return {"text": text_rezumat(r), "titlu": _("Canalele din altă imagine"), "fel": "avertisment"}
	semn = "\x01"
	fraza = _("Am adus: %s.") % semn
	sus = fraza.split(semn)[0].rstrip() or fraza.replace(semn, "").strip()
	nota = "\n".join([_("Nu am adus: %s.") % ", ".join(neadus)] + (r.get("note_tunere") or []))
	puncte = [t[:1].upper() + t[1:] for t in adus] + [("nota", nota)]
	return {"text": sus, "titlu": _("Canalele din altă imagine"), "fel": "succes", "puncte": puncte}


def text_repornire():
	"""textul vechi al intrebarii (pana la ANT0712A); nimic nu il mai pune"""
	return _("Setările antenei intră după repornirea interfeței. Repornesc acum?")


def text_repornire_acum():
	"""ANT0712A (cererea, fara intrebari): omul a cerut importul setarilor, deci interfata reporneste singura;
	randul acesta spune ce se intampla (acelasi text ca butonul din pagina web)"""
	return _("Interfața repornește acum, ca să intre setările antenei.")


def banda_panou(rad=None):
	"""Textul benzii de pe prima pagina a interfetei web cat timp intrebarea e deschisa, altfel textul gol."""
	try:
		st = citeste_starea(rad)
	except Exception:
		return ""
	if st.get("stare") != INTREBARE:
		return ""
	return _("Am găsit canalele și setările din altă imagine. Alege pe pagina Import canale și setări dacă le aduc.")


def stare_publica(rad=None):
	"""Ce vede pagina web /import: starea, intrebarea si sursa (numai textele), rezumatul (texte)."""
	st = citeste_starea(rad)
	stare = st.get("stare") or ""
	rez = {"stare": stare}
	s = st.get("sursa")
	if stare in (INTREBARE, DA, GATA) and isinstance(s, dict):
		try:
			from Components import HdsImportSurse
			rez["sursa"] = {"text": HdsImportSurse.text_sursa(s), "mediu_nume": s.get("mediu_nume", ""),
				"descriere": HdsImportSurse.descriere_sursa(s)}
		except Exception:
			rez["sursa"] = {"text": "", "mediu_nume": "", "descriere": ""}
	if stare == INTREBARE:
		rez["intrebare"] = _("Am găsit canalele și setările din altă imagine. Le aduc?")
		rez["ce_se_aduce"] = text_ce_se_aduce()
	if stare == GATA and isinstance(st.get("rezumat"), dict) and not st.get("vazut_web"):
		r = st["rezumat"]
		adus, neadus = parti_rezumat(r)
		rez["rezumat"] = {"ok": bool(r.get("ok")) and bool(adus), "adus": adus, "neadus": neadus,
			"text": text_rezumat(r), "repornire": bool(r.get("repornire")),
			"note": r.get("note_tunere") or [],
			"pachete": {"oferite": r.get("pachete_oferite") or [], "fara_lista": bool(r.get("pachete_fara_lista"))}}
	return rez


def text_ce_se_aduce():
	return _("Se aduc canalele și buchetele, setările antenei, înregistrările programate, piconurile, setările "
		"generale sigure și modulele de acces (fișierele lor, copiate așa cum sunt, și modulele, instalate din nou); "
		"rețeaua și Wi-Fi numai dacă receptorul nu are deja o rețea care merge. Pluginurile copiei care sunt în "
		"sursele receptorului ți le ofer apoi. Limba rămâne cea de acum, iar skinul nu se aduce.")


def text_oferta(r):
	n = len(r.get("pachete_oferite") or ())
	return _("Pluginuri din copie care se pot instala acum: %d. Le instalez? Fiecare are întrebarea lui, ca la "
		"Extensii.") % n


def retea_merge(R=None):
	"""Receptorul are acum o placă activă (legată și cu adresă) pe care trece ruta implicită: asistentul de pornire a
	făcut deja o rețea care merge, iar prima pornire nu o schimbă. Numai fișierele nucleului, fără trafic."""
	try:
		from Components import HdsRetea
		for placa in HdsRetea.adaptoare(R):
			st = HdsRetea.stareAdaptor(placa)
			if st.get("activa") and st.get("internet"):
				return True
	except Exception as eroare:
		_jurnal("starea retelei: %s" % eroare.__class__.__name__)
	return False


# ---------------------------------------------------------------- pe receptor (firul enigma2)

_SESIUNE = []    # sesiunea enigma2, pentru repornirea interfetei din raspunsul de pe televizor
_VII = []        # ceasul cautarii si importul in curs, tinute in viata pana la capat
_CLASA = []


def _clasa_intrebare():
	"""Caseta intrebarii: MessageBox cu Da/Nu, "Da" ales, care se inchide singura (fara raspuns) cand intrebarea s-a
	inchis din web. Clasa se face la prima folosire: la incarcarea fisierului nu se importa nimic din enigma2."""
	if _CLASA:
		return _CLASA[0]
	from enigma import eTimer
	from Screens.MessageBox import MessageBox

	class IntrebareAltaImagine(MessageBox):
		def __init__(self, session, sursa):
			# textul se face la deschidere, nu la capatul cautarii: intre timp omul poate alege alta limba in asistent
			MessageBox.__init__(self, session, text_intrebare(sursa), type=MessageBox.TYPE_YESNO, default=True)
			self.skinName = "MessageBox"
			self.setTitle(_("Canalele din altă imagine"))
			self._ceas = eTimer()
			try:
				self._legatura = self._ceas.timeout.connect(self._verifica)
			except AttributeError:
				self._ceas.callback.append(self._verifica)
			self._ceas.start(1000, False)
			self.onClose.append(self._ceas.stop)

		def _verifica(self):
			if citeste_starea().get("stare") != INTREBARE:
				self._ceas.stop()
				self.close(None)

	_CLASA.append(IntrebareAltaImagine)
	return IntrebareAltaImagine


def _scoate_din_coada():
	"""Intrebarea pusa in coada de notificari si inca neaparuta nu mai apare (s-a raspuns din web). Cu _CLASA goala
	nu e nimic de scos: punerea in coada (_pune_intrebarea) face intai clasa."""
	try:
		from Tools import Notifications
	except ImportError:
		return
	if not _CLASA:
		return
	for n in list(Notifications.notifications):
		if n[1] is _CLASA[0]:
			try:
				Notifications.notifications.remove(n)
			except ValueError:
				pass


def _pune_intrebarea(sursa):
	from Tools import Notifications
	_scoate_din_coada()
	Notifications.AddNotificationWithCallback(_raspuns_tv, _clasa_intrebare(), sursa)


def _raspuns_tv(da=None):
	if da is None:
		return    # inchisa din web sau la o noua cautare
	ok, mesaj = raspunde(da, "televizor")
	if not ok and mesaj:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj, MessageBox.TYPE_INFO, 10, "HdsImportAltaImagine")


def _dupa_cautare(rad=None):
	"""Pe firul enigma2, la capatul cautarii surselor: alegerea si intrebarea, sau NIMIC fara mesaj."""
	from Components import HdsImportSurse
	st = citeste_starea(rad)
	if st.get("stare") not in DESCHISE:
		return
	# Intrebarea deschisa ramane a copiei alese, chiar daca termina alta cautare.
	sursa = st.get("sursa") if st.get("stare") == INTREBARE else None
	if not isinstance(sursa, dict):
		sursa = alege_sursa(HdsImportSurse.stare().get("surse") or [])
	if sursa is None:
		_schimba(rad, stare=NIMIC, sursa=None)
		_jurnal("nicio copie a altei imagini pe stick-uri, discuri sau in alt loc al memoriei; nimic de intrebat")
		_leaga_discurile(rad)
		return
	if not scrie_starea(dict(st, stare=INTREBARE, sursa=sursa, cand=int(time.time())), rad):
		return
	_jurnal("copie a altei imagini gasita: %s (%s); intreb" % (_rel(sursa), sursa.get("mediu")))
	_pune_intrebarea(sursa)


def _porneste_cautarea(rad=None):
	"""Cautarea comuna a importului si un ceas care asteapta capatul ei (cautarea poate fi pornita si de pagina web
	sau de ecranul importului: atunci rezultatul ei e folosit la fel)."""
	from enigma import eTimer
	from Components import HdsImportSurse
	inceput = time.time()
	HdsImportSurse.porneste_cautarea()
	ceas = eTimer()
	pastrat = [ceas]

	def verifica():
		st = HdsImportSurse.stare()
		if st.get("cauta") or not st.get("cand"):
			if time.time() - inceput < 120:
				return
		ceas.stop()
		if pastrat[0] in _VII:
			_VII.remove(pastrat[0])
		try:
			_dupa_cautare(rad)
		except Exception as eroare:
			_jurnal("dupa cautare: %s" % eroare)

	try:
		pastrat.append(ceas.timeout.connect(verifica))
	except AttributeError:
		ceas.callback.append(verifica)
	_VII.append(ceas)
	ceas.start(500, False)


# ---------------------------------------------------------------- cautarea reluata (starea NIMIC, omul fara canale)

_DISC = {"legat": False, "ceas": None, "legatura": None, "rad": None}


def reia_cautarea(rad=None, motiv=""):
	"""In starea NIMIC, cat omul nu are canale (are_canale): aceeasi cautare ca la prima pornire, din nou (o sursa gasita =
	intrebarea; altfel NIMIC, fara mesaj). marcheaza_cautarea nu redeschide NIMIC; aici da. True daca a pornit."""
	if citeste_starea(rad).get("stare") != NIMIC or are_canale():
		return False
	_schimba(rad, stare=CAUTA)
	_jurnal("caut din nou copia altei imagini (%s)" % motiv)
	_porneste_cautarea(rad)
	return True


def _leaga_discurile(rad=None):
	"""Starea NIMIC: un stick sau un disc montat mai tarziu reia cautarea (_la_disc). O singura legatura pe proces."""
	_DISC["rad"] = rad
	if _DISC["legat"]:
		return
	try:
		from Components.Harddisk import harddiskmanager
		harddiskmanager.on_partition_list_change.append(_la_disc)
		_DISC["legat"] = True
	except Exception as eroare:
		_jurnal("legatura la stickuri: %s" % eroare.__class__.__name__)


def _la_disc(actiune, partitie=None):
	"""harddiskmanager.on_partition_list_change: la un stick sau disc montat ("add"), in starea NIMIC, cautarea porneste
	dupa LINISTE_DISC_MS fara alt anunt (fiecare partitie a stickului are anuntul ei). Nu arunca."""
	if actiune != "add":
		return
	try:
		if citeste_starea(_DISC["rad"]).get("stare") != NIMIC:
			return
		if _DISC["ceas"] is None:
			from enigma import eTimer
			ceas = eTimer()
			try:
				_DISC["legatura"] = ceas.timeout.connect(_dupa_liniste)
			except AttributeError:
				ceas.callback.append(_dupa_liniste)
			_DISC["ceas"] = ceas
		_DISC["ceas"].start(LINISTE_DISC_MS, True)
	except Exception as eroare:
		_jurnal("stick montat: %s" % eroare)


def _dupa_liniste():
	try:
		from Components import HdsImportSurse
		if HdsImportSurse.stare().get("cauta"):
			# o cautare pornita inainte de montarea stickului nu il vede: dupa capatul ei, inca una
			_DISC["ceas"].start(LINISTE_DISC_MS, True)
			return
		reia_cautarea(_DISC["rad"], "stick sau disc montat")
	except Exception as eroare:
		_jurnal("cautarea la stick: %s" % eroare)


def raspunde(da, de_unde="web", rad=None):
	"""Raspunsul la intrebare, de pe televizor sau din web, pe firul enigma2. (ok, mesaj)."""
	if type(da) is not bool:
		return False, _("Alege Da sau Nu pentru transferul setărilor.")
	st = citeste_starea(rad)
	if st.get("stare") != INTREBARE:
		return False, _("Întrebarea nu mai este deschisă.")
	if not da:
		if not scrie_starea(dict(st, stare=NU, cand=int(time.time())), rad):
			return False, _("Răspunsul nu s-a putut salva. Încearcă din nou.")
		_scoate_din_coada()
		_jurnal("raspunsul: nu (%s)" % de_unde)
		return True, _("Bine. Canalele se pot aduce oricând din Meniu, Scanare, Import canale și setări.")
	from Components import HdsImportSurse
	sursa = st.get("sursa")
	if not isinstance(sursa, dict) or not sursa_exista(sursa):
		r = {"ok": False, "mesaje": [_("Copia nu mai este pe stick sau pe disc.")]}
		_schimba(rad, stare=GATA, rezumat=fa_rezumatul(r, {}, sursa if isinstance(sursa, dict) else {}))
		_scoate_din_coada()
		_arata_rezumatul(rad)
		return False, _("Copia nu mai este pe stick sau pe disc.")
	if HdsImportSurse.ocupat():
		return False, _("Un import e deja în curs. Așteaptă să se termine.")
	alegeri = alegeri_prima(sursa)
	if alegeri.get("retea") and retea_merge():
		alegeri["retea"] = False
		alegeri["retea_lasata"] = True

	def la_sfarsit(rezultat):
		try:
			_dupa_import(rezultat, alegeri, sursa, rad)
		except Exception as eroare:
			_jurnal("dupa import: %s" % eroare)

	if not scrie_starea(dict(st, stare=DA, cand=int(time.time())), rad):
		return False, _("Răspunsul nu s-a putut salva. Încearcă din nou.")
	try:
		lucrare = HdsImportSurse.porneste_importul(sursa, alegeri, la_sfarsit)
	except Exception as eroare:
		_jurnal("pornirea importului: %s" % eroare.__class__.__name__)
		_schimba(rad, stare=INTREBARE)
		return False, _("Transferul nu a pornit. Încearcă din nou.")
	if lucrare is None:
		_schimba(rad, stare=INTREBARE)
		return False, _("Un import e deja în curs. Așteaptă să se termine.")
	_scoate_din_coada()
	_jurnal("raspunsul: da (%s); importul a pornit, alegeri %s" % (de_unde,
		",".join(sorted(k for k, v in alegeri.items() if v))))
	return True, _("Se aduc canalele și setările...")


def _dupa_import(rezultat, alegeri, sursa, rad=None, dosar_etc=None):
	r = fa_rezumatul(rezultat, alegeri, sursa, dosar_etc or CALE_ETC)
	_schimba(rad, stare=GATA, rezumat=r, vazut_tv=False, vazut_web=False)
	_jurnal("importul s-a terminat: ok=%s tv=%d radio=%d buchete=%d temporizatoare=%d setari=%d" % (r["ok"], r["tv"],
		r["radio"], r["buchete"], r["temporizatoare"], r["setari"]))
	if r.get("ok") and r.get("buchete", 0) > 1:
		porneste_lista_buchetelor()
	_arata_rezumatul(rad)


def porneste_lista_buchetelor():
	"""Mai multe buchete aduse: tasta albastra (Buchete) deschide lista lor, Favorite primul,
	chiar daca setarea "mai multe buchete" fusese oprita de mana. True daca setarea s-a schimbat acum."""
	try:
		from Components.config import config, configfile
		if config.usage.multibouquet.value:
			return False
		config.usage.multibouquet.value = True
		config.usage.multibouquet.save()
		configfile.save()
		_jurnal("mai multe buchete aduse: lista buchetelor pornita")
		return True
	except Exception as eroare:
		_jurnal("lista buchetelor: %s" % eroare.__class__.__name__)
		return False


def _arata_rezumatul(rad=None):
	"""Rezumatul pe televizor, o singura data; apoi, cand setarile antenei asteapta, intrebarea repornirii."""
	st = citeste_starea(rad)
	r = st.get("rezumat")
	if st.get("stare") != GATA or not isinstance(r, dict) or st.get("vazut_tv"):
		return
	_schimba(rad, vazut_tv=True)
	from Tools import Notifications
	from Screens.MessageBox import MessageBox

	def repornire(*_a):
		# ANT0712A: fara intrebarea "Repornesc acum?": un rand de cateva secunde, apoi interfata reporneste singura
		if r.get("repornire") and r.get("ok"):
			Notifications.AddNotificationWithCallback(_reporneste_dupa_rand, MessageBox, text_repornire_acum(),
				type=MessageBox.TYPE_INFO, timeout=5)

	def dupa_oferta(da=False):
		if da and _SESIUNE:
			try:
				from Plugins.Extensions.HdsImportSetari.plugin import instaleaza_pluginuri
				instaleaza_pluginuri(_SESIUNE[0], [p[0] for p in r.get("pachete_oferite") or []], repornire)
				return
			except Exception as eroare:
				_jurnal("pluginurile: %s" % eroare.__class__.__name__)
		repornire()

	def dupa(*_a):
		if r.get("ok") and r.get("pachete_oferite"):
			Notifications.AddNotificationWithCallback(dupa_oferta, MessageBox, text_oferta(r),
				type=MessageBox.TYPE_YESNO, default=True)
		else:
			repornire()

	f = fereastra_rezumat(r)
	Notifications.AddNotificationWithCallback(dupa, MessageBox, f.pop("text"), type=MessageBox.TYPE_INFO, **f)


def _dupa_intrebarea_repornirii(da=False):
	if not da or not _SESIUNE:
		return
	from Screens.Standby import TryQuitMainloop
	_SESIUNE[0].open(TryQuitMainloop, 3)


def _reporneste_dupa_rand(*_a):
	"""dupa randul "Interfața repornește acum" (OK sau cele 5 s): repornirea interfetei, fara intrebare (ANT0712A)"""
	_dupa_intrebarea_repornirii(True)


def ascunde_rezumatul_web(rad=None):
	st = citeste_starea(rad)
	if st.get("stare") == GATA:
		_schimba(rad, vazut_web=True)
	return True, ""


def porneste(session, rad=None):
	"""Din HdsCopieSetari.porneste (dupa pornirea sesiunii, din mytest.py). Nu arunca."""
	try:
		del _SESIUNE[:]
		_SESIUNE.append(session)
		st = citeste_starea(rad)
		stare = st.get("stare")
		if stare in DESCHISE:
			_porneste_cautarea(rad)
		elif stare == DA:
			# interfata s-a oprit in timpul importului: fisierele scrise raman, copia de siguranta e in /etc/enigma2
			_schimba(rad, stare=GATA, rezumat={"ok": False, "intrerupt": True}, vazut_tv=False, vazut_web=False)
			_arata_rezumatul(rad)
		elif stare == GATA:
			_arata_rezumatul(rad)
		elif stare == NIMIC and not are_canale():
			# stickul cu copia pus cu receptorul oprit nu are anunt de montare: o cautare la pornirea interfetei
			_leaga_discurile(rad)
			reia_cautarea(rad, "pornirea interfetei")
	except Exception as eroare:
		_jurnal("pornirea: %s" % eroare)
