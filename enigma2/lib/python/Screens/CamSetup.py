# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# CamSetup.py: ecranul „Module de acces condiționat” (meniul Acces condiționat), modulele de acces si serverele de
# carduri instalate pe receptor.
#   - lista = numai modulele instalate: scripturile /etc/init.d/<fel>.<x> puse de pachetele lor, plus „Niciunul”
#     (si scripturile serverelor de carduri, numai cand e instalat vreunul); niciun executabil ghicit din /usr/bin;
#     felurile le afla Components/HdsModuleAcces.py dupa forma, fara nume scrise in cod;
#   - fiecare rand spune daca modulul e ales (legatura /etc/init.d/<fel>, pornita la pornirea receptorului) si
#     daca ruleaza (din /proc, fara comenzi pornite pe firul enigma2);
#   - Verde alege si porneste, Rosu opreste, Galben reporneste, numai prin scriptul modulului, fara sa blocheze,
#     cu mesaj cand scriptul a terminat sau a cazut; niciun semnal trimis direct unui proces;
#   - Albastru (0.2.8): interfata web proprie a modulului care ruleaza, deschisa PE TELEVIZOR,
#     neschimbata, in navigatorul imaginii (Plugins/Extensions/HdsNavigator, modul cam: numai adresa ei de pe receptor,
#     127.0.0.1:<portul ei>, aflata la rulare de Components/HdsInterfeteCam.py). Aici nu se citeste si nu se schimba
#     nimic din modul (nici cititoare, nici linii): ce se poate face in pagina lui hotaraste pagina lui. Fara modul
#     pornit: un mesaj, navigatorul nu porneste. INFO deschide „Informații despre decriptare” (Screens/CamInfo.py),
#     care era inainte pe Albastru;
#   - numai cu sagetile si OK: OK pe un modul care ruleaza deschide o lista scurta (Oprește, Repornește, Interfața web,
#     Despre decriptare, si Alege cand nu e ales); pe unul oprit sau pe „Niciunul”, OK face ce face Verde;
#   - detaliile (memoria si firele procesului, in cuvinte simple) se rescriu numai cand s-a schimbat ceva, iar pagina
#     derulata cu Stanga / Dreapta ramane la citirea din 5 in 5 secunde;
#   - adresa lizibila a interfetei web sta in detaliile modulului activ. Numai httpport se citeste din configurarea
#     indicata de proces, pe un fir separat, fara proba de retea; + inseamna HTTPS;
#   - la sfarsitul detaliilor (0.7.1), Stream Relay: cate canale are lista, de unde se adauga si de ce nu raspunde
#     releul (Components/HdsStreamRelay.liniiStare), ca in pagina web Acces condiționat.
#   - la modulul care ruleaza (0.7.4, 11.11.2026), cand SoftCSA nu e gata cu el (nu stie protocolul 3 cu cuvintele
#     extinse, ca OSCam-smod): un rand ca nu descifreaza canalele ICAM si ce modul le descifreaza
#     (Components/HdsSoftCsa.randModul), acelasi ca in pagina web Acces condiționat.
# Toata logica e in Components/HdsModuleAcces.py (aceeasi o foloseste interfata web,
# HdsWebControl/acces_conditionat_web.py); ecranul doar o arata. text_rezultat si pid_de_aratat sunt folosite si de pagina web, ca textele sa fie aceleasi.
# 0.7.7 (16.11.2026; LinuxSat 164183 #970691 si #970816): la un modul care nu ruleaza, detaliile spun intr-o fraza de ce nu poate
# porni (programul lipseste, nu are drept de pornire, e pentru alt procesor, ii lipseste o biblioteca; Components/HdsModulNepornit.py),
# iar OK da ca prima alegere „Pune <modul> din feedul HD Satelit”: pachetul nostru al aceluiasi modul, instalat, ales si pornit.
# 0.7.7: sub modulele instalate ale fiecarui fel, modulele din feedurile HD Satelit care nu sunt instalate
# (Components/HdsModulNepornit.dinFeed), cate un rand "Pune <modul> din feedul HD Satelit"; OK (sau Verde) il instaleaza, il alege si
# il porneste, fara drumul prin Extensii. Detaliile randului: descrierea pachetului si versiunea.
from enigma import eTimer
import threading

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsModuleAcces
from Components import HdsInterfeteCam

REIMPROSPATARE = 5000   # ms: starea (ce ruleaza) se reciteste cat timp ecranul e deschis
# Randurile de la sfarsitul listei, numai de citit (MDA, darog69, forum 479 #2447): un modul pornit de alt program
# (HdsModuleAcces.pornite_de_alt_program) si modulul CI din fiecare slot (HdsModuleAcces.sloturi_ci). In self.randuri au
# in locul felului unul din semnele de mai jos (niciun fel nu incepe cu "*"), deci stare() da None si nicio comanda a
# modulelor nu pleaca de pe ele: OK pe randul CI deschide ecranul Common Interface, pe celalalt "Despre decriptare".
RAND_ALT = "*alt"
RAND_CI = "*ci"
# 0.7.7: randul unui modul din feed care nu e instalat (HdsModulNepornit.dinFeed); in self.randuri (RAND_FEED, pachetul)
RAND_FEED = "*feed"
RANDURI_SPECIALE = (RAND_ALT, RAND_CI, RAND_FEED)


def _nepornit(fel, sufix, sistem=None):
	"""0.7.7: de ce nu poate porni modulul (Components/HdsModulNepornit.diagnosticPeEcran), sau None"""
	if sufix is None or fel in RANDURI_SPECIALE:
		return None
	try:
		from Components import HdsModulNepornit
		return HdsModulNepornit.diagnosticPeEcran(sistem or HdsModuleAcces.SistemAcces(), fel, sufix)
	except Exception as e:
		print("[CamSetup] modulul care nu porneste: %r" % (e,))
		return None


def _dinFeed():
	"""0.7.7: modulele din feed care nu sunt instalate (Components/HdsModulNepornit.dinFeed), sau [] cand nu se pot citi"""
	try:
		from Components import HdsModulNepornit
		return HdsModulNepornit.dinFeed()
	except Exception as e:
		print("[CamSetup] modulele din feed: %r" % (e,))
		return []


def text_ci(slot, cod, nume):
	"""Randul unui slot CI (HdsModuleAcces.sloturi_ci), acelasi in ecran si in pagina web."""
	if cod == 2:
		stare = nume or _("modul pregătit")
	elif cod == 1:
		stare = _("se pornește")
	else:
		stare = _("slot oprit")
	return _("Modul CI în slotul %d: %s") % (slot + 1, stare) + "  (%s)" % _("Common Interface")


def text_alt(a):
	"""Randul unui modul pornit de alt program (HdsModuleAcces.pornite_de_alt_program)."""
	return _("Rulează acum: %s (pornit de alt program)") % a["nume"]


def detalii_alt(a):
	"""Detaliile lui, aceleasi in ecran si in pagina web: executabilul, PID-ul si cine il opreste."""
	rez = [_("Programul: %s (PID %s).") % (a["cale"], ", ".join(str(p) for p in a["pids"])),
		_("L-a pornit alt program (alt manager de module sau o comandă), nu lista de aici. "
			"Se oprește și se repornește din programul care l-a pornit.")]
	if a.get("sters"):
		# CAM0612A (AS545): programul lui a fost sters de pe disc (HdsModuleAcces.program_sters)
		rez.append(_("Programul lui a fost șters de pe receptor: merge până la repornire, apoi nu mai pornește. "
			"Alege un modul din listă ca să ai unul care pornește singur."))
	return rez


def gazda_interfata_web():
	"""Adresa din reteaua receptorului, fara cautare DNS sau conexiuni."""
	try:
		from Components.Network import iNetwork
		for adaptor in iNetwork.getConfiguredAdapters():
			ip = iNetwork.getAdapterAttribute(adaptor, 'ip')
			if iNetwork.getAdapterAttribute(adaptor, 'up') and ip and len(ip) == 4 and any(ip):
				return '.'.join(str(x) for x in ip)
	except Exception:
		pass
	import socket
	return socket.gethostname()


def randuri_interfata_web(interfata):
	"""Randurile detaliilor cu adresa interfetei web a unui modul (un element din HdsModuleAcces.interfete_web): acelasi
	text pe randul modulului din lista si pe al celui pornit de alt program."""
	adresa = '%s://%s:%d/' % (interfata['protocol'], gazda_interfata_web(), interfata['port'])
	randuri = [_("Interfața web: %s") % adresa]
	# the user and password rows only when the module's configuration sets them (an empty "Password:" row made
	# people think they need one; AS207)
	if interfata.get("utilizator"):
		randuri.append(_("Utilizator: %s") % interfata["utilizator"])
	if interfata.get("parola"):
		randuri.append(_("Parolă") + ": " + interfata["parola"])
	randuri.append(_("Deschide adresa în browserul telefonului sau al calculatorului din aceeași rețea."))
	return randuri


def randuri_panou_oprit(x):
	"""0.8.0 OSC0: randurile modulului care ruleaza fara panou web, pentru ca configurarea lui nu il are (un element din
	HdsModuleAcces.fara_panou_web): de ce adresa nu se deschide si tasta care il porneste."""
	if x.get("tip") == "dvbapi":
		return [x["mesaj"], _("Blue: enable DVB API and restart the module. Existing settings are backed up.")]
	return [_("Panoul web e oprit în configurarea modulului (%s), de aceea adresa lui nu se deschide.") % x["cale"],
		_("Albastru: pornește panoul web pe portul %d. Restul configurării rămâne la fel, iar copia veche stă lângă ea.") %
		(x.get("port") or HdsModuleAcces.PANOU_PORT)]


def _liniiStreamRelay(stari=None):
	"""Randurile Stream Relay de la sfarsitul detaliilor (0.7.1, HdsStreamRelay.liniiStare), sau [] la o eroare. Cu `stari`
	(0.7.7: modulele citite pe fir, citesteEcranul), motivul releului le ia din ele, fara alta citire a modulelor."""
	try:
		from Components import HdsStreamRelay
		if stari is not None:
			return HdsStreamRelay.stare(H=HdsModuleAcces.ModuleCitite(stari))["linii"]
		return HdsStreamRelay.liniiStare()
	except Exception as e:
		print("[CamSetup] Stream Relay: %s" % e)
		return []


def _randIcam(ruleaza):
	"""Randul ICAM al modulului care ruleaza (0.7.4, Components/HdsSoftCsa.randModul), sau "" la o eroare."""
	try:
		from Components import HdsSoftCsa
		return HdsSoftCsa.randModul(_, ruleaza)
	except Exception as e:
		print("[CamSetup] ICAM: %s" % e)
		return ""


def _vmrss(sistem, pid):
	"""VmRSS in kB din /proc/<pid>/status, sau -1 cand nu se poate citi"""
	for r in HdsModuleAcces.memorie(sistem, pid):
		parti = r.split()
		if parti[0] == "VmRSS:" and len(parti) > 1 and parti[1].isdigit():
			return int(parti[1])
	return -1


def pid_de_aratat(sistem, pids):
	"""Procesul care lucreaza, dintre cele pornite de acelasi script (HdsModuleAcces.Emulator.pids). Un emulator cu paznic
	intern are doua procese cu acelasi executabil: paznicul (mic, un fir, fara dispozitive) si copilul, care decripteaza.
	Se alege procesul care tine socketul de decriptare (HdsInterfeteCam.SOCKET_DECRIPTARE) sau un cititor de carduri /
	un dispozitiv CA; cand nu se vede niciunul (fara drept de citire in /proc/<pid>/fd), cel cu VmRSS cel mai mare;
	la egalitate, primul. None fara procese."""
	pids = list(pids or [])
	if len(pids) < 2:
		return pids[0] if pids else None
	socketuri = HdsInterfeteCam.inode_decriptare(sistem)
	for pid in pids:
		p = HdsInterfeteCam.citeste_proces(sistem, pid)
		if p is None:
			continue
		if p.socketuri & socketuri:
			return pid
		for d in p.dispozitive:
			if HdsInterfeteCam._CITITOR_CARD.match(d) or HdsInterfeteCam._CA.match(d):
				return pid
	return max(pids, key=lambda pid: _vmrss(sistem, pid))


def randuri_proces(linii):
	"""randurile din /proc/<pid>/status (HdsModuleAcces.memorie sau fisierul intreg) spuse simplu: memoria folosita
	(VmRSS, in MB rotunjiti, cel putin 1) si firele de lucru (Threads); restul randurilor nu se arata"""
	rez = []
	for r in linii:
		parti = r.split()
		if len(parti) < 2 or not parti[1].isdigit():
			continue
		if parti[0] == "VmRSS:":
			rez.append(_("Memoria folosită: %s MB") % max(1, int(round(int(parti[1]) / float(1 << 10)))))
		elif parti[0] == "Threads:":
			rez.append(_("Fire de lucru: %s") % parti[1])
	return rez


def citesteEcranul(sistem=None):
	"""0.7.7: tot ce citeste ecranul (si pagina web) la o reimprospatare, fara widgeturi si fara enigma, deci bun de
	rulat pe un fir (HdsModuleAcces.CitirePeFir): modulele pe feluri, cele pornite de alt program, memoria procesului aratat
	al fiecarui modul care ruleaza si de ce nu poate porni fiecare modul oprit. Fiecare legatura, dosar si fisier se citeste o
	singura data (HdsModuleAcces.SistemCuMemorie). Scripturile nu se pregatesc aici (HdsModuleAcces.pregateste_scripturi ramane
	pe firul enigma2)."""
	sistem = HdsModuleAcces.SistemCuMemorie(sistem or HdsModuleAcces.SistemAcces())
	stari = HdsModuleAcces.feluri_de_aratat(sistem, pregateste=False)
	alte = HdsModuleAcces.pornite_de_alt_program(sistem, stari)
	memorie, nepornit, pids, acces_local = {}, {}, {}, {}
	for st in stari:
		for e in st.emulatoare:
			acces_local[(st.fel, e.sufix)] = HdsModuleAcces.rand_acces_local(sistem, e, _)
			if e.pids:
				pid = pids[(st.fel, e.sufix)] = pid_de_aratat(sistem, e.pids)
				memorie[(st.fel, e.sufix)] = HdsModuleAcces.memorie(sistem, pid) if pid is not None else []
			else:
				nepornit[(st.fel, e.sufix)] = _nepornit(st.fel, e.sufix, sistem)
	for a in alte:
		memorie[(RAND_ALT, a["pids"][0])] = HdsModuleAcces.memorie(sistem, pid_de_aratat(sistem, a["pids"]))
	return {"stari": stari, "alte": alte, "memorie": memorie, "nepornit": nepornit, "pid": pids, "acces_local": acces_local}


def _alegere():
	"""ChoiceBox cu toate actiunile hartilor lui tratate: ChoiceBox leaga si DirectionActions, dar trateaza numai up /
	down, deci fiecare eliberare a unei sageti ar scrie „unknown action” in jurnal"""
	from .ChoiceBox import ChoiceBox

	class Alegere(ChoiceBox):
		def __init__(self, session, **k):
			ChoiceBox.__init__(self, session, **k)
			actiuni = self["actions"].actions
			for nume in ("left", "right", "upUp", "downUp", "leftUp", "rightUp", "upRepeated", "downRepeated",
					"leftRepeated", "rightRepeated"):
				actiuni.setdefault(nume, self.nimic)

		def nimic(self):
			pass
	return Alegere


def _eticheta(fel, nume, principal):
	"""numele randului: al modulelor obisnuite (felul `principal`, primul din HdsModuleAcces.feluri) fara nimic in
	fata, al serverelor de carduri cu "Server de carduri:" in fata"""
	if fel == principal:
		return nume
	return _("Server de carduri: %s") % nume


def text_rezultat(r):
	"""mesajul pentru rezultatul unei operatii (HdsModuleAcces.Operatie)"""
	nume = r.get("nume") or ""
	m = r.get("motiv")
	if m == "ales":
		text = _("%s a pornit.") % nume + " " + _("Pornește la fiecare pornire a receptorului.")
	elif m == "niciunul":
		text = _("La pornirea receptorului nu pornește niciun modul.")
	elif m == "pornit":
		text = _("%s a pornit.") % nume
	elif m == "oprit":
		text = _("%s s-a oprit.") % nume
		if r.get("ramane_ales"):
			text += " " + _("Rămâne ales: pornește din nou la pornirea receptorului.")
	elif m == "repornit":
		text = _("%s a repornit.") % nume
	elif m == "ruleaza_deja":
		text = _("%s rulează deja.") % nume
	elif m == "nimic_pornit":
		text = _("Niciun modul nu rulează.")
	elif m == "niciunul_ales":
		text = _("Nu este ales niciun modul.")
	elif m == "ocupat":
		text = _("Așteaptă să se termine comanda de acum.")
	elif m == "nu_e_legatura":
		text = _("%s nu este o legătură; alegerea nu se schimbă.") % nume
	elif m == "legatura":
		text = _("Alegerea nu s-a putut salva: %s") % (r.get("eroare") or "")
	elif m == "nu_s_a_oprit":
		text = _("%s nu s-a oprit.") % nume
	elif m == "nu_a_pornit":
		text = _("%s nu a pornit.") % nume
	elif m == "termen":
		text = _("Scriptul lui %s nu a terminat în %s secunde.") % (nume, r.get("secunde") or 0)
	else:  # necunoscut
		text = _("%s nu mai este instalat.") % nume
	if not r.get("ok") and r.get("cod") is not None:
		text += "\n" + _("Răspunsul scriptului (codul %s): %s") % (r["cod"], r.get("raspuns") or "-")
	if not r.get("ok") and r.get("diagnostic"):
		# CAM0612A (AS545): de ce nu a pornit, aceeasi fraza ca in detaliile modulului (Components/HdsModulNepornit.text)
		try:
			from Components import HdsModulNepornit
			fraza = HdsModulNepornit.text(r["diagnostic"])
			if fraza:
				text += "\n" + fraza
		except Exception as e:
			print("[CamSetup] diagnosticul rezultatului: %r" % (e,))
	return text


def _limitaPagina(w, pagina):
	"""pagina derulata, cel mult ultima pagina a unui ScrollLabel (atributul pages: None = o singura pagina)"""
	if not hasattr(w, "pages"):
		return pagina
	return max(0, min(pagina, (w.pages or 1) - 1))


def text_pas(actiune, nume):
	"""ce incepe acum o operatie (HdsModuleAcces.Operatie, la_pas): actiunea scriptului si numele modulului"""
	if actiune == "stop":
		return _("Se oprește %s...") % nume
	if actiune == "restart":
		return _("Se repornește %s...") % nume
	return _("Se pornește %s...") % nume


def _anunta_dupa_inchidere(r):
	"""rezultatul unei operatii terminate dupa ce ecranul s-a inchis: o fereastra scurta peste ce e pe ecran"""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text_rezultat(r), MessageBox.TYPE_INFO if r.get("ok") else MessageBox.TYPE_ERROR, 10,
			"HdsModuleAcces")
	except Exception as e:
		print("[CamSetup] rezultat dupa inchidere: %s (%s)" % (r.get("motiv"), e))


# 0.7.7: randul cheilor publice ale omului (Components/HdsCheiPublice.py), la coada listei, dupa modulele CI; in self.randuri
# (RAND_CHEI, None). E un rand special ca celelalte (nicio comanda a modulelor nu pleaca de pe el): OK si Verde aduc cheile,
# Galben schimba adresa de unde se aduc.
RAND_CHEI = "*chei"
RANDURI_SPECIALE = RANDURI_SPECIALE + (RAND_CHEI,)
# 0.8.0: the last row, "add your own program (OSCam or NCam)" (Components/HdsModulPropriu.py): OK searches the stick, the
# disk, /tmp and /usr/softcam on a thread, then the chosen file is copied and gets its start script (FAA7MED, forum 588)
RAND_PROPRIU = "*propriu"
RANDURI_SPECIALE = RANDURI_SPECIALE + (RAND_PROPRIU,)

RAND_SERVERE = "hds-starea-serverelor"
RANDURI_SPECIALE = RANDURI_SPECIALE + (RAND_SERVERE,)


def _propriu():
	"""Components.HdsModulPropriu, or None when it cannot be loaded (then the row does not show)"""
	try:
		from Components import HdsModulPropriu
		return HdsModulPropriu
	except Exception as e:
		print("[CamSetup] programul propriu: %r" % (e,))
		return None


def _cheiPublice():
	"""Components.HdsCheiPublice, sau None cand nu se poate incarca (atunci randul nu apare)."""
	try:
		from Components import HdsCheiPublice
		return HdsCheiPublice
	except Exception as e:
		print("[CamSetup] cheile publice: %r" % (e,))
		return None


class CamSetup(Screen):
	skin = """
	<screen name="CamSetup" position="center,center" size="1240,860" title="Module de acces condiționat">
		<widget name="lista" position="30,20" size="1180,300" font="Regular;30" itemHeight="50" scrollbarMode="showOnDemand" />
		<widget name="stare" position="30,332" size="1180,76" font="Regular;26" foregroundColor="#ffcc66" />
		<widget name="detalii" position="30,418" size="1180,352" font="Regular;24" />
		<widget source="key_red" render="Label" position="30,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="330,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="630,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget source="key_blue" render="Label" position="930,790" size="280,50" zPosition="1" font="Regular;24" halign="center" valign="center" backgroundColor="#185090" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Module de acces condiționat"))
		self["lista"] = MenuList([])
		self["stare"] = Label("")
		self["detalii"] = ScrollLabel("")
		self["key_red"] = StaticText(_("Oprește"))
		self["key_green"] = StaticText(_("Pornește"))
		self["key_yellow"] = StaticText(_("Repornește"))
		self["key_blue"] = StaticText(_("Interfața web"))

		# WizardActions si ColorActions au numai actiunile de mai jos, toate tratate: niciun „unknown action” in jurnal
		# (DirectionActions ar fi trimis si upUp, downRepeated...). Stanga/Dreapta dau pagina in detalii.
		self["actions"] = ActionMap(["WizardActions", "ColorActions"],
		{
			"ok": self.ok,
			"back": self.close,
			"up": self.sus,
			"down": self.jos,
			"left": self.paginaSus,
			"right": self.paginaJos,
			"red": self.rosu,
			"green": self.verde,
			"yellow": self.galben,
			"blue": self.albastru,
		}, -1)
		# INFO: „Informații despre decriptare”. Contextul InfobarEPGActions are numai tasta INFO (data/keymap.xml), deci
		# nicio actiune netratata.
		self["info_actions"] = ActionMap(["InfobarEPGActions"], {"showEventInfo": self.informatii}, -1)

		self.stari = []          # HdsModuleAcces.Stare, cate una pe fel aratat (primul: al modulelor obisnuite)
		self.alte = []           # HdsModuleAcces.pornite_de_alt_program: modulele pornite de alt program
		self.ci = []             # HdsModuleAcces.sloturi_ci: (slot, stare, nume)
		self.dinFeed = []        # HdsModulNepornit.dinFeed: modulele din feed care nu sunt instalate
		self.randuri = []        # (fel, sufix sau None pentru „Niciunul”), in ordinea din lista
		self.texte = []
		self.textDetalii = None     # textul aratat in detalii si randul lui: la fel = nu se rescrie (derularea ramane)
		self.randDetalii = None
		self.paginaDetalii = 0      # cate pagini s-au derulat in detalii (Stanga / Dreapta), pusa la loc dupa o rescriere
		self.operatie = None
		self.interfeteWeb = []
		self.faraPanou = []      # 0.8.0 OSC0: modulele care ruleaza fara panou web in configurare
		self.rezultatPanou = None
		self.ceasPanou = eTimer()
		self.ceasPanou.callback.append(self.verificaPanoul)
		self.rezultatWeb = None
		self.ceasWeb = eTimer()
		self.ceasWeb.callback.append(self.verificaInterfeteWeb)
		self.ceas = eTimer()
		self.ceas.callback.append(self.reimprospateaza)
		self["lista"].onSelectionChanged.append(self.arataDetalii)
		self.onLayoutFinish.append(self.porneste)
		self.onClose.append(self.laInchidere)
		# 0.7.7: mersul lucrarii „Pune <modul> din feedul HD Satelit” (pornita de aici sau din pagina web)
		try:
			from Components import HdsModulNepornit
			HdsModulNepornit.asculta(self.laInlocuire)
		except Exception as e:
			print("[CamSetup] HdsModulNepornit: %r" % (e,))
		# 0.7.7: mersul aducerii cheilor publice (pornita de aici sau din pagina web)
		self.chei = _cheiPublice()
		if self.chei is not None:
			self.chei.asculta(self.laChei)
			self.onClose.append(self.lasaChei)

	# ------------------------------------------------ starea
	def porneste(self):
		# 0.7.7: citirea modulelor merge pe un fir (citesteEcranul, HdsModuleAcces.CitirePeFir); aici, pe firul
		# enigma2, raman scripturile pregatite (cand s-a schimbat ceva in dosarul lor), sloturile CI si modulele din feed
		self.cititor = HdsModuleAcces.CitirePeFir()
		self.citita = None          # ultima citire (citesteEcranul): memoria si diagnosticul fiecarui rand, fara alte citiri
		if HdsModuleAcces.citire_pe_fir(HdsModuleAcces.SistemAcces()):
			# un modul instalat chiar inainte (din Extensii) devine indata cel ales, cand nu e ales niciunul (paza modulelor)
			HdsModuleAcces.paza_acum()
		self.reimprospateaza()
		self.ceas.start(REIMPROSPATARE, False)

	def laInchidere(self):
		try:
			from Components import HdsModulNepornit
			HdsModulNepornit.lasa(self.laInlocuire)
		except Exception:
			pass
		if getattr(self, "cititor", None) is not None:
			self.cititor.opreste()
		self.ceas.stop()
		self.ceasWeb.stop()
		del self.ceasWeb.callback[:]
		self.ceasPanou.stop()
		del self.ceasPanou.callback[:]
		del self.ceas.callback[:]
		if self.operatie is not None and not self.operatie.gata:
			self.operatie.desprinde(_anunta_dupa_inchidere)
		self.operatie = None

	def reimprospateaza(self):
		"""0.7.7: citirea (citesteEcranul) pe un fir; lista si detaliile se scriu in aplica, pe firul enigma2. Pe sistemul de proba
		(o radacina intr-un dosar, HdsModuleAcces.citire_pe_fir) totul pe loc. Cat merge o citire, alta nu porneste; daca intre
		timp a terminat o comanda a modulelor (HdsModuleAcces.generatie), rezultatul ei e vechi: se arunca si se citeste din nou."""
		if getattr(self, "cititor", None) is None:
			self.cititor = HdsModuleAcces.CitirePeFir()
		sistem = HdsModuleAcces.SistemAcces()
		self.pregatesteScripturi(sistem)
		if self.cititor.in_curs():
			return
		if not HdsModuleAcces.citire_pe_fir(sistem):
			self.aplica(self.citesteAcum(sistem))
			return
		generatie = HdsModuleAcces.generatie()
		try:
			self.cititor.porneste(lambda: (generatie, citesteEcranul(sistem)), self.dupaCitire)
		except Exception as e:
			print("[CamSetup] citirea pe fir: %r" % (e,))
			self.aplica(self.citesteAcum(sistem))
			return
		if getattr(self, "citita", None) is None and not self.texte:
			# prima citire, cu lista inca goala (de obicei sub o secunda)
			self.textCitire = _("citesc lista...")
			self["stare"].setText(self.textCitire)

	def pregatesteScripturi(self, sistem):
		"""Scripturile modulelor puse de alt manager si cele sterse de scoaterea altui pachet (HdsModuleAcces.pregateste_scripturi),
		pe firul enigma2, numai cand s-a schimbat ceva in dosarele lor (HdsModuleAcces.pregateste_la_schimbare)."""
		HdsModuleAcces.pregateste_la_schimbare(sistem)

	def citesteAcum(self, sistem):
		try:
			return citesteEcranul(sistem)
		except Exception as e:
			print("[CamSetup] citirea modulelor: %s" % e)
			return None

	def dupaCitire(self, rezultat, eroare):
		if eroare is not None:
			print("[CamSetup] citirea modulelor: %r" % (eroare,))
		if rezultat is not None and rezultat[0] != HdsModuleAcces.generatie():
			self.reimprospateaza()
			return
		self.aplica(rezultat[1] if rezultat is not None else None)

	def aplica(self, citita):
		"""Lista si detaliile din citirea `citita` (citesteEcranul; None = nu s-a putut citi), pe firul enigma2."""
		self.citita = citita
		if getattr(self, "textCitire", None):
			try:
				if self["stare"].getText() == self.textCitire:
					self["stare"].setText("")
			except Exception:
				pass
			self.textCitire = None
		self.stari = citita["stari"] if citita else []
		ales_acum = self.randCurent()
		randuri, texte = [], []
		principal = self.felPrincipal()
		self.dinFeed = _dinFeed()
		for st in self.stari:
			niciunul = st.ales_emulator() is None
			randuri.append((st.fel, None))
			texte.append(_eticheta(st.fel, _("Niciunul"), principal) + ("  (%s)" % _("ales") if niciunul else ""))
			for e in st.emulatoare:
				semne = []
				if e.ales:
					semne.append(_("ales"))
				if e.pids:
					semne.append(_("rulează"))
				elif citita and citita.get("nepornit", {}).get((st.fel, e.sufix)):
					# CAM0612A (AS545): scriptul ramas fara program (sau cu programul stricat) se vede din lista
					semne.append(_("nu poate porni"))
				elif e.ales:
					semne.append(_("oprit"))
				# numele cu versiunea reala a modulului langa el (HdsModuleAcces.versiune_modul)
				texte.append(_eticheta(st.fel, HdsModuleAcces.eticheta_modul(e), principal) +
					("  (%s)" % ", ".join(semne) if semne else ""))
				randuri.append((st.fel, e.sufix))
			for x in self.dinFeed:
				if x["fel"] == st.fel:
					from Components import HdsModulNepornit
					randuri.append((RAND_FEED, x["pachet"]))
					texte.append(_eticheta(st.fel, HdsModulNepornit.textOfertaFeed(x), principal))
		self.alte = citita["alte"] if citita else []
		self.ci = HdsModuleAcces.sloturi_ci()
		for a in self.alte:
			randuri.append((RAND_ALT, a["pids"][0]))
			texte.append(text_alt(a))
		for slot, cod, nume in self.ci:
			randuri.append((RAND_CI, slot))
			texte.append(text_ci(slot, cod, nume))
		self.adaugaRandChei(randuri, texte)
		randuri.append((RAND_SERVERE, None))
		texte.append(_("Starea serverelor"))
		MP = _propriu()
		if MP is not None:
			randuri.append((RAND_PROPRIU, None))
			texte.append(_(MP.TEXT_RAND))
		dorit = getattr(self, "randDorit", None)
		muta = dorit is not None and dorit in randuri
		if muta:
			# the module just added: the cursor goes to its row
			self.randDorit = None
			ales_acum = dorit
		if texte != self.texte or randuri != self.randuri or muta:
			self.randuri, self.texte = randuri, texte
			self["lista"].setList([(t, r) for t, r in zip(texte, randuri)])
			if ales_acum in randuri:
				self["lista"].moveToIndex(randuri.index(ales_acum))
			else:
				# la deschidere: randul celui ales
				for i, (fel, sufix) in enumerate(randuri):
					st = self.stare(fel)
					if st is not None and st.ales_emulator() is not None and st.ales_emulator().sufix == sufix:
						self["lista"].moveToIndex(i)
						break
		# Stream Relay o data pe citire, cu modulele citite deja (fara a doua citire a lor pe firul enigma2)
		self.liniiReleu = _liniiStreamRelay(self.stari) if citita else None
		self.arataDetalii()
		self.citesteInterfeteWeb()

	def citesteInterfeteWeb(self):
		"""Configurarea se citeste pe un fir; niciun widget si nicio conexiune din acel fir."""
		if self.rezultatWeb is not None:
			return
		rezultat = {}
		self.rezultatWeb = rezultat
		stari = self.stari

		def citeste():
			try:
				interfete = HdsModuleAcces.interfete_web(stari=stari)
			except Exception:
				interfete = []
			try:
				rezultat['fara'] = HdsModuleAcces.fara_panou_web(stari=stari, interfete=interfete)
			except Exception:
				rezultat['fara'] = []
			try:
				rezultat['dvbapi'] = HdsModuleAcces.fara_dvbapi(stari=stari)
			except Exception:
				rezultat['dvbapi'] = []
			rezultat['gata'] = interfete
		try:
			fir = threading.Thread(target=citeste)
			fir.daemon = True
			fir.start()
			self.ceasWeb.start(150, False)
		except Exception:
			self.rezultatWeb = None

	def verificaInterfeteWeb(self):
		rezultat = self.rezultatWeb
		if rezultat is None or 'gata' not in rezultat:
			return
		self.ceasWeb.stop()
		self.interfeteWeb = rezultat['gata']
		self.faraPanou = (rezultat.get('dvbapi') or []) + (rezultat.get('fara') or [])
		self.rezultatWeb = None
		self.arataDetalii()

	def stare(self, fel):
		for st in self.stari:
			if st.fel == fel:
				return st
		return None

	def felPrincipal(self):
		"""felul modulelor obisnuite: primul aratat (HdsModuleAcces.feluri_de_aratat il pune mereu primul)"""
		return self.stari[0].fel if self.stari else None

	def randCurent(self):
		c = self["lista"].getCurrent()
		return c[1] if c else None

	def feed(self, pachet):
		for x in self.dinFeed:
			if x["pachet"] == pachet:
				return x
		return None

	def alt(self, pid):
		for a in self.alte:
			if a["pids"][0] == pid:
				return a
		return None

	def memorieRand(self, cheie, pids):
		"""0.7.7: randurile memoriei procesului aratat al randului `cheie` ((fel, sufix) sau (RAND_ALT, pid)) din ultima citire
		(citesteEcranul), fara alte citiri la mutarea cursorului; citite acum numai cand randul nu e in ea."""
		citita = getattr(self, "citita", None)
		if citita and cheie in citita["memorie"]:
			return citita["memorie"][cheie]
		sistem = HdsModuleAcces.SistemAcces()
		pid = pid_de_aratat(sistem, pids)
		return HdsModuleAcces.memorie(sistem, pid) if pid is not None else []

	def nepornitRand(self, fel, sufix):
		"""0.7.7: de ce nu poate porni modulul randului, din ultima citire (citesteEcranul), altfel citit acum (_nepornit)."""
		citita = getattr(self, "citita", None)
		if citita and (fel, sufix) in citita["nepornit"]:
			return citita["nepornit"][(fel, sufix)]
		return _nepornit(fel, sufix)

	def arataDetaliiSpeciale(self, rand):
		"""Detaliile randurilor RAND_ALT, RAND_CI si RAND_FEED; tastele colorate nu au acolo nicio comanda a modulelor."""
		fel, cheie = rand
		self["key_blue"].setText(_("Interfața web"))
		if fel == RAND_SERVERE:
			self["key_red"].setText("")
			self["key_yellow"].setText("")
			self["key_green"].setText(_("Starea serverelor"))
			self.scrieDetalii(_("Apasă OK sau INFO: %s") % _("Despre decriptare"), rand)
			return
		if fel == RAND_CHEI:
			self.arataDetaliiChei(rand)
			return
		if fel == RAND_PROPRIU:
			self["key_red"].setText("")
			self["key_yellow"].setText("")
			self["key_green"].setText(_("Adaugă"))
			MP = _propriu()
			self.scrieDetalii(_(MP.TEXT_DETALII) if MP is not None else "", rand)
			return
		randuri = []
		if fel == RAND_FEED:
			x = self.feed(cheie)
			if x is not None:
				from Components import HdsModulNepornit
				if x["descriere"]:
					randuri.append(_("Descriere: %s") % x["descriere"])
				randuri.append("%s  %s" % (x["nume"], x["versiune"]))
				randuri.append(HdsModulNepornit.randOkFeed(x))
			self["key_green"].setText("")
		elif fel == RAND_ALT:
			a = self.alt(cheie)
			if a is not None:
				randuri += detalii_alt(a)
				randuri += ["  " + r for r in randuri_proces(self.memorieRand((RAND_ALT, cheie), a["pids"]))]
				# interfata web a modulului pornit de alt program (HdsModuleAcces.interfete_web: fel '', pid = randul lui)
				for interfata in self.interfeteWeb:
					if not interfata.get('fel') and interfata.get('pid') == a["pids"][0]:
						randuri += randuri_interfata_web(interfata)
				randuri.append(_("Apasă OK sau INFO: %s") % _("Despre decriptare"))
				st = self.stari[0] if self.stari else None
				if st is not None and st.ecm:
					randuri.append("")
					randuri.append(_("Decriptarea de acum (%s):") % HdsModuleAcces.FISIER_ECM)
					randuri += ["  " + r for r in st.ecm]
			self["key_green"].setText("")
		else:
			randuri.append(_("Modulul CI din slot are ecranul lui: %s (meniul Acces condiționat).") % _("Common Interface"))
			randuri.append(_("Apasă OK pentru el."))
			self["key_green"].setText(_("Common Interface"))
		self["key_red"].setText("")
		self["key_yellow"].setText("")
		self.scrieDetalii("\n".join(randuri), rand)

	def arataDetalii(self):
		rand = self.randCurent()
		if rand is None:
			return
		fel, sufix = rand
		if fel in RANDURI_SPECIALE:
			self.arataDetaliiSpeciale(rand)
			return
		st = self.stare(fel)
		if st is None:
			return
		self["key_red"].setText(_("Oprește"))
		self["key_yellow"].setText(_("Repornește"))
		self["key_blue"].setText(_("Interfața web"))
		e = st.emulator(sufix) if sufix is not None else None
		randuri = [_(HdsModuleAcces.TEXT_CCCAM)]
		if e is not None:
			if e.descriere:
				randuri.append(_("Descriere: %s") % e.descriere)
			potrivire = (getattr(self, 'citita', None) or {}).get('acces_local', {}).get((fel, sufix), '')
			if potrivire:
				randuri.append(potrivire)
			if e.pids:
				randuri.append(_("Rulează (PID %s).") % ", ".join(str(p) for p in e.pids))
				randuri += ["  " + r for r in randuri_proces(self.memorieRand((fel, sufix), e.pids))]
				randuri.append(_("Apasă OK pentru oprire, repornire sau informații."))
				randuri.append("INFO: " + _("Despre decriptare"))
				icam = _randIcam(True)
				if icam:
					randuri.append(icam)
				for interfata in self.interfeteWeb:
					if interfata['fel'] == fel and interfata['sufix'] == sufix:
						randuri += randuri_interfata_web(interfata)
				x = self.panouOprit(fel, sufix)
				if x is not None:
					randuri += randuri_panou_oprit(x)
					# Blue starts the web panel on this row (albastru), so the label says that
					self["key_blue"].setText(_("Enable DVB API") if x.get("tip") == "dvbapi" else _("Pornește panoul web"))
			else:
				randuri.append(_("Nu rulează."))
				# 0.7.7: de ce nu poate porni si ce se poate face dintr-o apasare (Components/HdsModulNepornit.py)
				d = self.nepornitRand(fel, sufix)
				if d:
					from Components import HdsModulNepornit
					randuri.append(HdsModulNepornit.text(d))
					randuri.append(HdsModulNepornit.randOk(sufix))
			if e.ales:
				randuri.append(_("Pornește la fiecare pornire a receptorului."))
			ales = e.ales
		else:
			if not st.emulatoare:
				randuri.append(_("Nu este instalat niciun modul de acces condiționat. După ce se instalează pachetul unui modul, acesta apare aici."))
				if st.fara_script:
					randuri.append(_("Programe fără script de pornire, care nu se pot porni de aici: %s") % ", ".join(st.fara_script))
			elif st.ales_emulator() is None:
				randuri.append(_("La pornirea receptorului nu pornește niciun modul."))
			# MDA: un modul pornit de alt program decripteaza totusi (randul lui e mai jos in lista)
			if self.alte and st.fel == self.felPrincipal():
				randuri.append(_("Rulează totuși un modul pornit de alt program: %s (rândul lui e mai jos).")
					% ", ".join(a["nume"] for a in self.alte))
			ales = st.ales_emulator() is None
		if st.ecm:
			randuri.append("")
			randuri.append(_("Decriptarea de acum (%s):") % HdsModuleAcces.FISIER_ECM)
			randuri += ["  " + r for r in st.ecm]
		# 0.7.1: Stream Relay (Components/HdsStreamRelay.liniiStare, aceleasi randuri ca ecranul setarilor lui si pagina
		# web Acces condiționat): cate canale are lista, de unde se adauga, daca releul raspunde si de ce nu
		releu = getattr(self, "liniiReleu", None)   # 0.7.7: o data pe citire, cu modulele citite pe fir (aplica)
		if releu is None:
			releu = _liniiStreamRelay()
		if releu:
			randuri.append("")
			randuri += releu
		self.scrieDetalii("\n".join(randuri), rand)
		self["key_green"].setText(_("Pornește") if ales and e is not None else _("Alege"))

	def scrieDetalii(self, text, rand):
		"""ScrollLabel.setText muta textul la inceput: nimic de rescris cand textul e acelasi; la acelasi rand, cu alt
		text (s-a schimbat memoria sau ecm.info), pagina derulata se pune la loc (ScrollLabel.pageDown se opreste
		singur la ultima pagina)"""
		if text == self.textDetalii and rand == self.randDetalii:
			return
		if rand != self.randDetalii:
			self.paginaDetalii = 0
		self.textDetalii, self.randDetalii = text, rand
		w = self["detalii"]
		w.setText(text)
		self.paginaDetalii = _limitaPagina(w, self.paginaDetalii)
		for _i in range(self.paginaDetalii):
			w.pageDown()

	def sus(self):
		self["lista"].up()

	def jos(self):
		self["lista"].down()

	def paginaSus(self):
		self.paginaDetalii = max(0, self.paginaDetalii - 1)
		self["detalii"].pageUp()

	def paginaJos(self):
		self.paginaDetalii = _limitaPagina(self["detalii"], self.paginaDetalii + 1)
		self["detalii"].pageDown()

	# ------------------------------------------------ comenzile
	def pornesteOperatia(self, cerere, fel, sufix=None):
		if self.operatie is not None and not self.operatie.gata or HdsModuleAcces.in_curs() is not None:
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))
			return
		self.operatie = HdsModuleAcces.Operatie(cerere, fel=fel, sufix=sufix, la_pas=self.laPas, la_final=self.laFinal)
		self.operatie.porneste()

	def laPas(self, actiune, nume):
		self["stare"].setText(text_pas(actiune, nume))

	def laFinal(self, rezultat):
		self.operatie = None
		self["stare"].setText(text_rezultat(rezultat))
		self.reimprospateaza()

	def ok(self):
		"""pe un modul care ruleaza: lista scurta cu ce se poate face (fara tastele colorate); altfel ca Verde"""
		rand = self.randCurent()
		if rand is not None and rand[0] == RAND_CI:
			self.deschideCi()
			return
		if rand is not None and rand[0] == RAND_CHEI:
			self.aduChei()
			return
		if rand is not None and rand[0] == RAND_PROPRIU:
			self.cautaPropriu()
			return
		if rand is not None and rand[0] == RAND_SERVERE:
			self.informatii()
			return
		if rand is not None and rand[0] == RAND_FEED:
			self.puneDinFeed()
			return
		if rand is not None and rand[0] == RAND_ALT:
			self.informatii()
			return
		st = self.stare(rand[0]) if rand is not None else None
		e = st.emulator(rand[1]) if st is not None and rand[1] is not None else None
		if e is not None and not e.pids and _nepornit(rand[0], e.sufix):
			# 0.7.7: modulul nu poate porni; prima alegere pune pachetul nostru al aceluiasi modul
			from Components import HdsModulNepornit
			alegeri = [(HdsModulNepornit.textOferta(e.sufix), "inlocuieste"), (_("Pornește") if e.ales else _("Alege"), "alege")]
			self.session.openWithCallback(self.dupaAlegere, _alegere(), title=_eticheta(rand[0], e.sufix, self.felPrincipal()),
				list=alegeri)
			return
		if e is None or not e.pids:
			self.verde()
			return
		alegeri = []
		if not e.ales:
			alegeri.append((_("Alege"), "alege"))
		alegeri += [(_("Oprește"), "opreste"), (_("Repornește"), "reporneste"), (_("Interfața web"), "interfata"),
			(_("Despre decriptare"), "informatii")]
		self.session.openWithCallback(self.dupaAlegere, _alegere(), title=_eticheta(rand[0], e.sufix, self.felPrincipal()),
			list=alegeri)

	def dupaAlegere(self, alegere):
		if not alegere:
			return
		cerere = alegere[1]
		if cerere == "alege":
			self.verde()
		elif cerere == "opreste":
			self.rosu()
		elif cerere == "reporneste":
			self.galben()
		elif cerere == "interfata":
			self.albastru()
		elif cerere == "informatii":
			self.informatii()
		elif cerere == "inlocuieste":
			self.inlocuieste()

	def inlocuieste(self):
		"""0.7.7: „Pune <modul> din feedul HD Satelit” (Components/HdsModulNepornit.porneste): pachetul nostru al modulului de pe
		randul curent, instalat pe un fir, apoi ales si pornit; mersul vine in laInlocuire."""
		rand = self.randCurent()
		if rand is None or rand[1] is None or rand[0] in RANDURI_SPECIALE:
			return
		from Components import HdsModulNepornit
		if (self.operatie is not None and not self.operatie.gata) or not HdsModulNepornit.porneste(rand[0], rand[1]):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))

	def puneDinFeed(self):
		"""0.7.7: OK (sau Verde) pe randul unui modul din feed care nu e instalat: pachetul lui, instalat pe un fir, apoi ales si
		pornit (Components/HdsModulNepornit.porneste cu pachetul); mersul vine in laInlocuire."""
		rand = self.randCurent()
		x = self.feed(rand[1]) if rand is not None and rand[0] == RAND_FEED else None
		if x is None:
			return
		from Components import HdsModulNepornit
		if (self.operatie is not None and not self.operatie.gata) or 				not HdsModulNepornit.porneste(x["fel"], x["nume"], pachet=x["pachet"]):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))

	def laInlocuire(self, text, ok, gata):
		self["stare"].setText(text)
		if gata:
			self.reimprospateaza()

	# ------------------------------------------------ cheile publice (Components/HdsCheiPublice.py)
	def adaugaRandChei(self, randuri, texte):
		"""randul de la coada listei, cu data ultimei aduceri (din memorie: nicio citire la reimprospatare)"""
		if getattr(self, "chei", None) is not None:
			randuri.append((RAND_CHEI, None))
			texte.append(self.chei.textRand())

	def arataDetaliiChei(self, rand):
		verde, galben = self.chei.tasteRand() if self.chei is not None else ("", "")
		self["key_red"].setText("")
		self["key_green"].setText(verde)
		self["key_yellow"].setText(galben)
		self.scrieDetalii("\n".join(self.chei.randuriDetalii()) if self.chei is not None else "", rand)

	def aduChei(self):
		"""OK sau Verde pe randul cheilor: aducerea pe un fir; mersul vine in laChei"""
		if self.chei is None or not self.chei.porneste():
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))

	def laChei(self, text, ok, gata):
		self["stare"].setText(text)
		if gata:
			self.reimprospateaza()

	def lasaChei(self):
		if self.chei is not None:
			self.chei.lasa(self.laChei)

	def schimbaSursaChei(self):
		"""Galben pe randul cheilor: tastatura cu locul de unde se aduc acum (titlul si textul le da HdsCheiPublice); gol =
		cel din fabrica"""
		if self.chei is None:
			return
		from .VirtualKeyBoard import VirtualKeyBoard
		titlu, text = self.chei.tastatura()
		self.session.openWithCallback(self.dupaTastaturaChei, VirtualKeyBoard, title=titlu, text=text)

	def dupaTastaturaChei(self, text):
		if text is None or self.chei is None:
			return
		_ok, mesaj = self.chei.dinTastatura(text)
		self["stare"].setText(mesaj)
		self.textDetalii = None
		self.arataDetalii()

	# ------------------------------------------------ the person's own program (Components/HdsModulPropriu.py)
	def _firPropriu(self):
		if getattr(self, "firPropriu", None) is None:
			self.firPropriu = HdsModuleAcces.CitirePeFir()
			self.onClose.append(self.firPropriu.opreste)
		return self.firPropriu

	def cautaPropriu(self):
		"""OK or Green on the last row: the program files are searched on a thread, then a list to choose from"""
		MP = _propriu()
		if MP is None:
			return
		fir = self._firPropriu()
		if fir.in_curs() or not fir.porneste(MP.candidati, self.dupaCautarePropriu):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))
			return
		self["stare"].setText(_("Caut programul pe stick, pe disc și în /tmp..."))

	def dupaCautarePropriu(self, lista, eroare):
		if eroare is not None:
			print("[CamSetup] programul propriu: %r" % (eroare,))
		MP = _propriu()
		if not lista or MP is None:
			self["stare"].setText(_(MP.TEXT_NIMIC) if MP is not None else "")
			return
		self["stare"].setText("")
		alegeri = [("%s  (%d KB)" % (x["cale"], max(1, x["marime"] // 1024)), x["cale"]) for x in lista]
		self.session.openWithCallback(self.dupaAlegerePropriu, _alegere(), title=_(MP.TEXT_RAND), list=alegeri)

	def dupaAlegerePropriu(self, alegere):
		if not alegere:
			return
		cale = alegere[1]
		MP = _propriu()
		fir = self._firPropriu()
		if MP is None or fir.in_curs() or not fir.porneste(lambda: MP.adauga(cale), self.dupaAdaugarePropriu):
			self["stare"].setText(_("Așteaptă să se termine comanda de acum."))
			return
		self["stare"].setText(_("Adaug %s...") % cale)

	def dupaAdaugarePropriu(self, rez, eroare):
		MP = _propriu()
		if MP is None:
			return
		if eroare is not None or rez is None:
			self["stare"].setText(MP.textRezultat({"motiv": "script", "eroare": str(eroare)}))
			return
		self["stare"].setText(MP.textRezultat(rez))
		if rez.get("ok"):
			self.randDorit = (rez["fel"], rez["sufix"])
			HdsModuleAcces.uita_felurile()
			self.reimprospateaza()

	def deschideCi(self):
		"""Ecranul Common Interface (meniul Acces condiționat, intrarea ci_setup din data/menu.xml)."""
		try:
			from .Ci import CiSelection
		except ImportError as e:
			print("[CamSetup] Common Interface: %s" % e)
			return
		self.session.open(CiSelection)

	def randSpecial(self, rand):
		"""True pe RAND_ALT / RAND_CI / RAND_FEED: Verde deschide ecranul CI sau pune modulul din feed, Rosu si Galben nu trimit
		nicio comanda."""
		if rand is None or rand[0] not in RANDURI_SPECIALE:
			return False
		if rand[0] == RAND_ALT:
			self["stare"].setText(_("L-a pornit alt program: se oprește și se repornește din programul acela."))
		return True

	def verde(self):
		rand = self.randCurent()
		if rand is None:
			return
		if self.randSpecial(rand):
			if rand[0] == RAND_CI:
				self.deschideCi()
			elif rand[0] == RAND_FEED:
				self.puneDinFeed()
			elif rand[0] == RAND_CHEI:
				self.aduChei()
			elif rand[0] == RAND_PROPRIU:
				self.cautaPropriu()
			elif rand[0] == RAND_SERVERE:
				self.informatii()
			return
		fel, sufix = rand
		st = self.stare(fel)
		ales = st.ales_emulator() if st is not None else None
		if sufix is not None and ales is not None and ales.sufix == sufix:
			self.pornesteOperatia("porneste", fel, sufix)
		else:
			self.pornesteOperatia("alege", fel, sufix if sufix is not None else HdsModuleAcces.SUFIX_GOL)

	def rosu(self):
		rand = self.randCurent()
		if rand is not None and not self.randSpecial(rand):
			self.pornesteOperatia("opreste", rand[0])

	def galben(self):
		rand = self.randCurent()
		if rand is not None and rand[0] == RAND_CHEI:
			self.schimbaSursaChei()
			return
		if rand is not None and not self.randSpecial(rand):
			self.pornesteOperatia("reporneste", rand[0])

	def panouOprit(self, fel, sufix):
		"""0.8.0 OSC0: elementul din fara_panou_web al modulului (fel, sufix), sau None."""
		for x in self.faraPanou:
			if x.get("fel") == fel and x.get("sufix") == sufix:
				return x
		return None

	def pornestePanoul(self, x):
		"""0.8.0 OSC0: [webif] adaugat in configurare pe un fir (HdsModuleAcces.porneste_panou_web), apoi modulul repornit
		(verificaPanoul)."""
		if self.rezultatPanou is not None:
			return
		rezultat = {"x": x}
		self.rezultatPanou = rezultat

		def scrie():
			try:
				rezultat["ok"] = (HdsModuleAcces.completeaza_dvbapi(x["cale"]) if x.get("tip") == "dvbapi" else
					HdsModuleAcces.porneste_panou_web(x["cale"]))
			except Exception:
				rezultat["ok"] = False
		try:
			fir = threading.Thread(target=scrie)
			fir.daemon = True
			fir.start()
			self.ceasPanou.start(150, False)
		except Exception:
			self.rezultatPanou = None

	def verificaPanoul(self):
		rezultat = self.rezultatPanou
		if rezultat is None or "ok" not in rezultat:
			return
		self.ceasPanou.stop()
		self.rezultatPanou = None
		x = rezultat["x"]
		if x.get("tip") == "dvbapi":
			if not rezultat["ok"]:
				self["stare"].setText(_("DVB API could not be enabled in %s.") % x["cale"])
				return
			self.faraPanou = [y for y in self.faraPanou if y is not x]
			if (self.operatie is not None and not self.operatie.gata) or HdsModuleAcces.in_curs() is not None:
				self["stare"].setText(_("DVB API enabled. Restart the module to read the settings."))
			else:
				self.pornesteOperatia("reporneste", x["fel"], x["sufix"])
			return
		if not rezultat["ok"]:
			self["stare"].setText(_("Panoul web nu a putut fi pornit în %s.") % x["cale"])
			return
		self.faraPanou = [y for y in self.faraPanou if y is not x]
		# OSP0412A: portul pus in fisier (porneste_panou_web il intoarce; nu cel tinut de OpenWebif)
		ok = rezultat["ok"]
		port = ok if type(ok) is int else (x.get("port") or HdsModuleAcces.PANOU_PORT)
		if (self.operatie is not None and not self.operatie.gata) or HdsModuleAcces.in_curs() is not None:
			# alta comanda e in curs: configurarea are panoul, modulul il citeste la repornire
			self["stare"].setText(_("Panoul web e pornit pe portul %d. Apasă Repornește ca modulul să-l citească.") % port)
			return
		self.pornesteOperatia("reporneste", x["fel"], x["sufix"])
		self["stare"].setText(_("Panoul web e pornit pe portul %d; modulul repornește.") % port)

	def albastru(self):
		"""Interfata web a modulului care ruleaza, pe televizor (navigatorul imaginii, modul cam). Modulul il gaseste
		navigatorul, la rulare, dupa portul pe care asculta; cand ruleaza mai multe module cu pagina web, le arata pe
		toate ca sa alegi. Ecranul acesta nu afla si nu tine nicio adresa, niciun utilizator si nicio parola.
		0.8.0 OSC0: pe randul unui modul al carui panou web e oprit in configurare, Albastru il porneste."""
		rand = self.randCurent()
		x = self.panouOprit(rand[0], rand[1]) if rand is not None else None
		if x is not None:
			self.pornestePanoul(x)
			return
		if not any(st.pornite() for st in self.stari) and not self.alte:
			self["stare"].setText(_("Niciun modul nu rulează."))
			return
		try:
			# importat abia la apasare, ca tot navigatorul (nimic din el nu se incarca odata cu ecranul)
			from Plugins.Extensions.HdsNavigator.plugin import deschideInterfataCam
		except ImportError as e:
			print("[CamSetup] navigatorul: %s" % e)
			self["stare"].setText(_("Interfața web nu a pornit."))
			return
		self["stare"].setText("")
		deschideInterfataCam(self.session)

	def informatii(self):
		"""INFO (si „Despre decriptare” din lista de la OK): Screens/CamInfo.py cu modulul ales, daca ruleaza, altfel
		cu primul pornit"""
		rand = self.randCurent()
		from .CamInfo import CamInfo
		# MDA: pe randul unui modul pornit de alt program (sau cand numai el ruleaza), cu procesul lui
		a = self.alt(rand[1]) if rand is not None and rand[0] == RAND_ALT else None
		if rand is not None and rand[0] in RANDURI_SPECIALE:
			rand = None
		st = self.stare(rand[0]) if rand is not None else (self.stari[0] if self.stari else None)
		pornite = st.pornite() if st is not None else []
		e = st.emulator(rand[1]) if st is not None and rand is not None and rand[1] is not None else None
		if e is None or not e.pids:
			e = pornite[0] if pornite else None
		if a is None and e is None and self.alte:
			a = self.alte[0]
		if a is not None:
			self.session.open(CamInfo, a["nume"], pid_de_aratat(HdsModuleAcces.SistemAcces(), a["pids"]))
		elif e is not None:
			self.session.open(CamInfo, e.sufix, pid_de_aratat(HdsModuleAcces.SistemAcces(), e.pids))
		else:
			self.session.open(CamInfo)
