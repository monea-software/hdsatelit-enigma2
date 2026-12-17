# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistenta.py: ecranele "Asistență de la distanță" pe receptor, pentru oricine: Meniu > Setari > Asistenta de la
# distanta (data/menu.xml). Logica e in Components/HdsAsistenta.py; aceleasi stari, aceleasi texte si acelasi jurnal
# in interfata web (/assistance).
#
# Un clic, fara pasi in plus:
# - HdsAsistentaAlege: pagina de pornire. Randul "Cât timp" (Stanga/Dreapta: cele cinci durate din A.DURATE_MIN, 2 ore
#   alese la deschidere sau durata aleasa in pagina web), randul scurt (A.TEXT_SCURT) si Verde "Start"; INFO deschide
#   HdsAsistentaTermeni, fereastra derulanta cu textul intreg, A.textTermeni, unde Verde "Start" porneste si el. OK face
#   ce face Start (randul 170, olo, forum 1013), deci un singur pas. Start porneste pe loc asistenta completa (nivelul B),
#   fara nicio intrebare, cu durata de pe rand si nevoia "Nimic anume".
# - HdsAsistenta: intrarea din meniu. Cat asistenta e oprita deschide pe loc pagina de pornire (la prima executie,
#   onFirstExecBegin: un ecran modal se deschide numai cand cel de dedesubt ruleaza); iesirea de pe pagina fara Start
#   inchide si intrarea. Cat e pornita arata numai pana cand e pornita (A.textPana) si, dedesubt, jurnalul (fiecare
#   cerere a echipei, cum promit termenii), cu Rosu "Oprește" (o intrebare scurta, "Nu" ales, Semn.intreabaOprirea: dupa
#   Start Rosu sta in locul lui "Înapoi" de pe pagina de pornire; RCF 15.11.2026) si Verde "Schimbă durata" (lista celor
#   cinci durate, Semn.alegeDurata: OK o schimba pe loc, socotita de acum, fara s-o opreasca). Codul sesiunii nu se
#   arata nicaieri: el ramane intern, intre receptor, server si echipa. Deschis la o cerere din pagina web (un browser
#   fara cod, vezi Screens/HdsAsistentaSemn.cerereWeb), deschide aceeasi pagina de pornire, cu durata aleasa acolo. Cat
#   ecranele asistentei sunt deschise, banda de semn de sus (Screens/HdsAsistentaSemn.py) se ascunde: ecranul arata el
#   starea si pana cand e pornita.
#   Cat e pornita, sub antet stau doua randuri fixe (nu se deruleaza cu jurnalul): randul de stare (ce face echipa, ca
#   pe banda de sus; conectata si fara lucru: TEXT_ECHIPA_VINE) si randul EXIT (TEXT_FOLOSESTI: omul poate folosi
#   receptorul, asistenta ramane pornita, de unde revine aici); in legenda, langa Rosu "Oprește", "EXIT: la televizor".
#   EXIT inchide ecranul cu True cat asistenta merge: Menu.menuClosed inchide atunci si meniurile de dedesubt, deci omul
#   ajunge direct la imaginea canalului. Jurnalul se deruleaza singur la ultimul rand cand vine unul nou, cat omul e la
#   capatul lui; daca a urcat cu Sus ca sa citeasca, ramane acolo pana coboara iar la capat.
#   Cand echipa a trimis concluzii (op "concluzii"), Galben "Ultimele concluzii" le deschide din nou. Cat exista copia
#   setarilor facuta cand a intrat echipa (A.stareCopie, si dupa oprire), ziua si ora ei sunt pe primul rand al
#   textului si Albastru "Pune înapoi cum era" o pune la loc: o intrebare (Nu ales), apoi repornirea interfetei
#   (Screens/HdsAsistentaSemn.puneInapoi: intrebarea nu sta aici, unde Start porneste fara nicio intrebare); sesiunea
#   nu se opreste. Atunci ajutorul din dreapta jos ramane gol (ar acoperi legenda Albastra).
# - HdsAsistentaConcluzii: fereastra "Ce am găsit și ce am făcut" (concluziile echipei si multumirile), modala, pana la
#   OK; o deschide Screens/HdsAsistentaSemn.Controler cand sosesc concluziile si o data la sfarsitul sesiunii.
# Albastru "Pune înapoi cum era" e si pe pagina de pornire (HdsAsistentaAlege), cu ziua si ora copiei sub text: dupa
# oprire, intrarea din meniu deschide direct pagina de pornire.
#
# Skinul: ecranele sunt in skinul HDSatelit (HDSatelit/skin.xml, cadrul HdsCadru1776); skinul de aici e rezerva pentru
# alt skin ales, cu aceeasi geometrie (CORP_*); in skin.xml formele se numesc HdsAjutorDistanta (si fereastra
# termenilor si a concluziilor) si HdsAjutorDistantaAlege (skinName). Tastele lui HdsAsistenta sunt StaticText (liniuta si textul se
# ascund cand textul e gol): in skin.xml legenda lor o arata cadrul, in skinul de rezerva LEGENDA_ASISTENTA.

import re

from enigma import eTimer

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Button import Button
from Components.ConfigList import ConfigListScreen
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.config import ConfigYesNo, getConfigListEntry
from Components import HdsAsistenta as A
from Screens import HdsAsistentaSemn as Semn



def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_): textul se traduce la folosire."""
	return text


# sub randul "Cât timp": Stanga/Dreapta alege durata; OK porneste (ca Verde), INFO deschide termenii (pe receptor nu
# exista legatura de apasat ca in web)
TEXT_ALEGE_DURATA = N_("Stânga/Dreapta: alegi cât timp e pornită.")
TEXT_OK_TERMENI = N_("OK sau VERDE: pornește asistența. INFO: termenii și condițiile.")
# Verde pe ecranul asistentei pornite: lista celor cinci durate (Semn.alegeDurata)
TEXT_SCHIMBA_DURATA = N_("Schimbă durata")
# cat cererea asteapta echipa: omul poate iesi de pe ecran si se uita mai departe (banda de sus si anuntul de la
# conectare ii spun ce se intampla)
TEXT_ASTEPTARE = N_("Te anunțăm când intrăm. Poți folosi receptorul între timp.")
# cererea ramane valabila cat a ales omul; daca echipa nu intra imediat, omul n-o opreste prea devreme
TEXT_NU_OPRI = N_("Dacă nu intrăm imediat, las-o pornită măcar 30 de minute: poate ajutăm pe altcineva chiar acum.")
# randul fix de sub antet, cat asistenta merge, in orice stare: omul afla ca poate folosi receptorul fara s-o opreasca si
# cum revine aici; %s = calea din meniu (A.drumMeniu, numele ca in limba receptorului)
TEXT_FOLOSESTI = N_("Apasă EXIT și folosești receptorul ca de obicei; asistența rămâne pornită. Revii aici din %s.")
# legenda lui EXIT, langa Rosu "Oprește", cat asistenta merge
TEXT_TASTA_IESIRE = N_("EXIT: Înapoi")
# randul de stare cat e conectata si echipa nu lucreaza acum: A.TEXT_CONECTAT fara partea cu EXIT, pe care o spune
# randul fix TEXT_FOLOSESTI chiar dedesubt (aceeasi fraza scurta si in pagina web)
TEXT_ECHIPA_VINE = N_("Echipa se uită imediat ce poate.")

# culorile skinului HDSatelit (rolurile din skin.xml), scrise ca valori pentru skinul de rezerva
CULORI_SKIN = {
	"hdsPanelDialog": "#10162A",
	"hdsCell": "#282D3F",
	"hdsDivider": "#3A4255",
	"hdsText": "#F2F4F8",
	"white": "#FFFFFF",
	"hdsText2": "#C9D2E3",
	"hdsLabel": "#AEB9CC",
	"hdsBrand": "#374EA1",
	"hdsAmber": "#F5B83D",
	"key_red": "#E5484D",
	"key_green": "#46B06A",
	"key_blue": "#3D7BE0",
}

# corpul ecranului, acelasi in skin.xml (in cadrul HdsCadru1776) si in skinul de rezerva: starea sus, cele doua randuri
# fixe (numai pe ecranul asistentei, conditional: forma e si a termenilor si a concluziilor; cand nu incap, deruleaza in
# sus si inapoi), textul (jurnalul sau termenii) si ajutorul din dreapta jos
CORP_ASISTENTA = """
		<widget source="antet" render="Label" position="32,104" size="1712,56" font="HdsBold;32" foregroundColor="hdsAmber" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="2" />
		<widget source="rand_stare" render="RunningText" options="movetype=swimming,direction=top,wrap=1,startdelay=3000,steptime=60" conditional="rand_stare" position="32,164" size="1712,40" font="HdsBold;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" zPosition="2" />
		<widget source="rand_iesire" render="RunningText" options="movetype=swimming,direction=top,wrap=1,startdelay=3000,steptime=60" conditional="rand_iesire" position="32,208" size="1712,72" font="HdsRegular;26" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" valign="top" zPosition="2" />
		<widget name="text" position="32,288" size="1712,624" font="HdsRegular;26" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" zPosition="2" />
		<widget source="ajutor" render="Label" position="904,936" size="840,48" font="HdsCond;26" foregroundColor="hdsLabel" backgroundColor="hdsPanelDialog" transparent="1" halign="right" valign="center" noWrap="1" zPosition="1" />"""

# legenda celor doua taste (se ascunde cand tasta n-are text), numai in skinul de rezerva: in skin.xml o arata cadrul
# HdsCadru1776 (si pentru tastele StaticText), iar o a doua legenda ar iesi peste ea in tema Pro
LEGENDA_ASISTENTA = """
		<widget source="key_red" render="FixedLabel" conditional="key_red" objectTypes="key_red,StaticText" position="32,944" size="6,32" backgroundColor="key_red" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_red" render="Label" conditional="key_red" objectTypes="key_red,StaticText" position="48,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="key_green" render="FixedLabel" conditional="key_green" objectTypes="key_green,StaticText" position="460,944" size="6,32" backgroundColor="key_green" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_green" render="Label" conditional="key_green" objectTypes="key_green,StaticText" position="476,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

# a treia tasta (Galben "Ultimele concluzii"), numai pe ecranul asistentei, in skinul de rezerva; ajutorul din dreapta
# jos e aliniat la dreapta, deci incape langa ea
LEGENDA_GALBEN = """
		<widget source="key_yellow" render="FixedLabel" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="888,944" size="6,32" backgroundColor="hdsAmber" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_yellow" render="Label" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="904,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

# a patra tasta (Albastru "Pune înapoi cum era") pe ecranul asistentei, in skinul de rezerva (pagina de pornire o are
# in LEGENDA_ALEGE); cat se vede, ajutorul din dreapta jos ramane gol
LEGENDA_ALBASTRU = """
		<widget source="key_blue" render="FixedLabel" conditional="key_blue" objectTypes="key_blue,StaticText" position="1316,944" size="6,32" backgroundColor="key_blue" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_blue" render="Label" conditional="key_blue" objectTypes="key_blue,StaticText" position="1332,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

# EXIT langa Rosu "Oprește", in restul slotului rosu (toate patru culorile pot fi pline deodata; "Oprește" are cel mult
# 142 px in HdsCond 28 si 163 px in Regular 28, in toate limbile): liniuta gri si textul, ascunse cand textul e gol;
# acelasi bloc in forma din skin.xml (acolo cadrul nu-l are, nu e o tasta de culoare). Cand nu incape, deruleaza.
LEGENDA_IESIRE = """
		<widget source="tasta_iesire" render="FixedLabel" conditional="tasta_iesire" position="226,944" size="6,32" backgroundColor="hdsLabel" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="tasta_iesire" render="RunningText" options="movetype=swimming,startdelay=2000,steptime=40" conditional="tasta_iesire" position="242,936" size="210,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

CORP_ALEGE = """
		<widget name="config" position="32,104" size="1712,60" itemHeight="60" font="HdsRegular;30" secondfont="HdsBold;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" scrollbarMode="showOnDemand" zPosition="2" />
		<eLabel position="32,180" size="1712,1" backgroundColor="hdsDivider" zPosition="1" />
		<widget source="text" render="Label" position="32,196" size="1712,420" font="HdsRegular;28" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" valign="top" zPosition="2" />"""


def _rezerva(nume, titlu, corp, legenda=""):
	"""Skinul de rezerva (alt skin decat HDSatelit): acelasi corp, culorile ca valori, fonturile Regular/Bold."""
	corp = re.sub(r'font="Hds(Bold|Regular|Cond);', lambda m: 'font="%s;' % ("Bold" if m.group(1) == "Bold" else
		"Regular"), corp)
	# numai valorile culorilor (source="key_red" ramane numele sursei)
	corp = re.sub(r'((?:background|foreground)Color(?:Selected)?)="([A-Za-z_0-9]+)"', lambda m: '%s="%s"' % (
		m.group(1), CULORI_SKIN.get(m.group(2), m.group(2))), corp)
	return """
	<screen name="%s" resolution="1920,1080" position="center,center" size="1776,1000" backgroundColor="#10162A" title="%s">
		<eLabel position="32,88" size="1712,1" backgroundColor="#3A4255" zPosition="1" />
		<eLabel position="32,924" size="1712,1" backgroundColor="#3A4255" zPosition="1" />%s%s
	</screen>""" % (nume, titlu, corp, legenda)


LEGENDA_ALEGE = """
		<eLabel position="32,944" size="6,32" backgroundColor="#E5484D" zPosition="1" />
		<widget name="key_red" position="48,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<eLabel position="460,944" size="6,32" backgroundColor="#46B06A" zPosition="1" />
		<widget name="key_green" position="476,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="key_yellow" render="FixedLabel" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="888,944" size="6,32" backgroundColor="#F5B83D" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_yellow" render="Label" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="904,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="key_blue" render="FixedLabel" conditional="key_blue" objectTypes="key_blue,StaticText" position="1316,944" size="6,32" backgroundColor="#3D7BE0" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_blue" render="Label" conditional="key_blue" objectTypes="key_blue,StaticText" position="1332,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />"""


def _nimic(*_a):
	pass


def _activa(s):
	return s.get("stare") in (A.VERIFICARE, A.INREGISTRARE, A.ASTEAPTA, A.CONECTAT, A.SE_OPRESTE)


def _drumMeniu():
	"""Calea spre ecranul asistentei, in limba receptorului (A.drumMeniu: numele ca in meniu)."""
	try:
		return A.drumMeniu()
	except Exception:
		return " > ".join(_(p) for p in ("Menu", "Settings", "Asistență de la distanță"))


class HdsAsistenta(Screen):
	skin = _rezerva("HdsAsistenta", "Asistență de la distanță", CORP_ASISTENTA + LEGENDA_ASISTENTA + LEGENDA_GALBEN +
		LEGENDA_ALBASTRU + LEGENDA_IESIRE)

	def __init__(self, session, din_web=None, nevoie="", detalii=""):
		Screen.__init__(self, session)
		# numele formei din skinul HDSatelit (skin.xml nu poate avea numele clasei: verificarea cuvintelor skinului)
		self.skinName = "HdsAjutorDistanta"
		self.setTitle(_("Asistență de la distanță"))
		# din_web: deschis la o cerere din pagina web (orice valoare in afara de None): durata aleasa acolo (minute) vine
		# pe randul "Cât timp" al paginii de pornire (alta valoare: 2 ore); nevoia venita de acolo nu mai conteaza
		self.din_web = din_web is not None
		try:
			self.durata_web = int(din_web) if din_web is not None and int(din_web) in A.DURATE_MIN else None
		except (TypeError, ValueError):
			self.durata_web = None
		self["antet"] = StaticText("")
		# codul sesiunii nu se arata omului; "cod" ramane gol, pentru o tema mai veche care inca are randul lui
		self["cod"] = StaticText("")
		# cele doua randuri fixe de sub antet (randul de stare si randul EXIT) si legenda lui EXIT, cat asistenta merge
		self["rand_stare"] = StaticText("")
		self["rand_iesire"] = StaticText("")
		self["tasta_iesire"] = StaticText("")
		self["text"] = ScrollLabel("")
		self["ajutor"] = StaticText("")
		self["key_red"] = StaticText("")
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		actiuni = {
			"cancel": self._iesire,
			"ok": self._internet,
			"red": self._rosu,
			"green": self._verde,
			"yellow": self._galben,
			"blue": self._albastru,
		}
		# jurnalul urmeaza ultimul rand cat omul e la capatul lui (la deschidere: da); Sus il opreste, Jos pana la capat il
		# reporneste
		self._laCapat = True
		# toate actiunile hartii de directii legate (fara "unknown action" in jurnal); Sus/Jos deruleaza textul
		for d, f in (("up", self._sus), ("down", self._jos), ("left", _nimic), ("right", _nimic)):
			actiuni[d] = f
			actiuni[d + "Repeated"] = f
			actiuni[d + "Up"] = _nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -2)
		self._text = None
		self.ceas = eTimer()
		self.ceas.callback.append(self.reface)
		self.onClose.append(self.ceas.stop)
		self.onClose.append(lambda: A.scoateObservator(self.reface))
		A.adaugaObservator(self.reface)
		self.onLayoutFinish.append(self._porneste)
		# pagina de pornire se deschide la prima executie (nu la onLayoutFinish: atunci ecranul inca nu ruleaza si
		# enigma2 refuza deschiderea unui ecran modal peste el)
		self.onFirstExecBegin.append(self._laIntrare)

	def _porneste(self):
		self.ceas.start(1000, False)
		# asezarea (applySkin) a pus textul din nou, de sus: reface il pune iar si coboara la ultimul rand
		self._text = None
		self.reface()

	def _laIntrare(self):
		s = A.stare()
		if s.get("disponibil") and not _activa(s):
			self._deschidePagina(inchide_la_iesire=True)

	def _deschidePagina(self, inchide_la_iesire=False):
		kw = {"de_la": "web" if self.din_web else "televizor"}
		if self.din_web and self.durata_web is not None:
			kw["minute"] = self.durata_web
		self.session.openWithCallback(lambda pornita=None: self._dupaPagina(pornita, inchide_la_iesire),
			HdsAsistentaAlege, **kw)

	def _dupaPagina(self, pornita, inchide_la_iesire):
		self.din_web = False
		if pornita:
			# dupa Start ecranul ramane deschis: arata pana cand e pornita
			self.reface()
		elif inchide_la_iesire and not _activa(A.stare()):
			# iesirea de pe pagina de pornire fara Start: omul n-a vrut asistenta, nu ramane un ecran gol
			self.close()

	def _puneText(self, text):
		# ScrollLabel se intoarce sus la fiecare setText: textul se pune numai cand se schimba, apoi ultimul rand jos (omul
		# era la capat) sau locul unde citea omul
		if text == self._text:
			return
		g = self._geometrie()
		vechi = g[0] if g else 0
		self._text = text
		self["text"].setText(text)
		g = self._geometrie()
		if g is None:
			return
		self["text"].setPos(g[1] if self._laCapat else min(vechi, g[1]))

	def _geometrie(self):
		"""(pozitia, capatul, pagina) textului derulant in puncte; capatul = pozitia cu ultimul rand jos in caseta, pe rand
		intreg (goBottom din ScrollLabel merge pe pagini intregi si poate lasa sus un singur rand pe o pagina goala).
		None cand textul incape intr-o pagina sau caseta nu e inca asezata."""
		t = self["text"]
		eticheta = getattr(t, "long_text", None)
		pagina = getattr(t, "pageHeight", 0) or 0
		total = getattr(t, "total", None)
		if eticheta is None or pagina <= 0 or total is None or not hasattr(t, "setPos"):
			return None
		rand = getattr(t, "lineHeight", 0) or 30
		capat = max(0, eticheta.calculateSize().height() - pagina)
		capat = min(-(-capat // rand) * rand, max(0, total - pagina))
		return t.getPos(), capat, pagina

	def _laCapatAcum(self):
		g = self._geometrie()
		return g is None or g[0] >= g[1]

	def _sus(self):
		g = self._geometrie()
		if g is None:
			self["text"].pageUp()
		else:
			self["text"].setPos(max(0, g[0] - g[2]))
		self._laCapat = self._laCapatAcum()

	def _jos(self):
		g = self._geometrie()
		if g is None:
			self["text"].pageDown()
		else:
			self["text"].setPos(min(g[1], g[0] + g[2]))
		self._laCapat = self._laCapatAcum()

	def _randuriFixe(self, s=None):
		"""Randul de stare si randul EXIT de sub antet, si legenda lui EXIT: pline cat asistenta merge (s), goale altfel."""
		if s is None:
			for nume in ("rand_stare", "rand_iesire", "tasta_iesire"):
				self[nume].setText("")
			return
		# A.textConectat: ce face echipa ("lucrează acum" / "a terminat...") sau, conectata si fara lucru, TEXT_CONECTAT,
		# aici scurtat la TEXT_ECHIPA_VINE (EXIT il spune randul de dedesubt); in asteptare gol (textele ei sunt in jurnal)
		rand = s.get("rand_conectat") or ""
		if rand and not s.get("activitate"):
			rand = _(TEXT_ECHIPA_VINE)
		self["rand_stare"].setText(rand)
		try:
			iesire = _(TEXT_FOLOSESTI) % _drumMeniu()
		except (TypeError, ValueError):
			# o traducere fara %s (sau cu doua) nu strica ecranul: fraza romaneasca
			iesire = TEXT_FOLOSESTI % _drumMeniu()
		self["rand_iesire"].setText(iesire)
		self["tasta_iesire"].setText(_(TEXT_TASTA_IESIRE))

	def reface(self):
		s = A.stare()
		self["cod"].setText("")
		# Galben: ultimele concluzii ale echipei, cand exista (si dupa oprire)
		self["key_yellow"].setText(_(A.TEXT_ULTIMELE_CONCLUZII) if s.get("are_concluzii") else "")
		# Albastru: "Pune înapoi cum era", cat exista copia facuta cand a intrat echipa (si dupa oprire); ziua si ora ei
		# pe primul rand al textului
		copie = s.get("copie")
		self["key_blue"].setText(_(A.TEXT_PUNE_INAPOI) if copie else "")
		sus = "\n\n".join(t for t in (copie["text"] if copie else "", s.get("text_actualizari"), s.get("diagnostic_retea")) if t)
		self._randuriFixe(s if _activa(s) and s.get("disponibil") else None)
		if not s.get("disponibil"):
			self["antet"].setText(_("Funcția nu e disponibilă pe această imagine."))
			self._puneText(sus)
			self["ajutor"].setText("")
			self["key_green"].setText("")
			self["key_red"].setText(_("Înapoi"))
			return
		jurnal = "\n".join(s.get("jurnal") or [])
		if not _activa(s):
			eroare = s.get("eroare_pornire")
			if eroare:
				self["antet"].setText(_("Asistență de la distanță"))
				self._puneText("\n\n".join(t for t in (eroare, sus) if t))
				self["ajutor"].setText("")
				self["key_green"].setText(_(A.TEXT_SETARI_INTERNET))
				self["key_red"].setText(_("Înapoi"))
				return
			# oprita (s-a oprit singura cat ecranul era deschis, sau sub pagina de pornire): Verde deschide pagina
			self["antet"].setText(_("Oprită. O pornești tu, dacă vrei să ne ajuți."))
			self._puneText("\n\n".join(t for t in (sus, jurnal) if t))
			self["ajutor"].setText("")
			self["key_green"].setText(_("Start"))
			self["key_red"].setText(_("Înapoi"))
			return
		# pornita: numai pana cand ("Pornită până la ZZ.LL, HH:MM." / "Pornită, fără sfârșit; ..."), jurnalul dedesubt
		self["antet"].setText(s.get("pana_text") or "")
		if s.get("stare") == A.ASTEAPTA:
			jurnal = _(TEXT_ASTEPTARE) + "\n" + _(TEXT_NU_OPRI) + "\n\n" + jurnal
		# ce face echipa (A.textConectat) si ca EXIT o lasa pornita stau in randurile fixe de sub antet (_randuriFixe): cu
		# jurnalul derulat la ultimul rand, un rand pus aici ar iesi din ecran; in text raman ziua copiei si jurnalul
		self._puneText("\n\n".join(t for t in (sus, jurnal) if t))
		# cu legenda Albastra, ajutorul (aliniat la dreapta, peste locul ei) ramane gol
		self["ajutor"].setText("" if copie else _("Sus/Jos: tot textul"))
		# cat asistenta merge, Verde schimba durata (cele cinci, socotite de acum), numai cat nu se opreste
		self["key_green"].setText(_(TEXT_SCHIMBA_DURATA) if s.get("stare") != A.SE_OPRESTE else "")
		self["key_red"].setText(_("Oprește"))

	def _verde(self):
		s = A.stare()
		if s.get("eroare_pornire"):
			self._internet()
			return
		if _activa(s):
			if s.get("stare") != A.SE_OPRESTE:
				Semn.alegeDurata(self.session, lambda reusit=False: self.reface())
			return
		if s.get("disponibil"):
			self._deschidePagina()

	def _internet(self):
		if A.stare().get("eroare_pornire"):
			# lista placilor ca din meniu: NetworkOverview cu o tema care il are numai pe el (Screens/HdsReteaStandard.py)
			from Screens.HdsReteaStandard import HdsListaPlaci
			self.session.openWithCallback(self._dupaInternet, HdsListaPlaci)

	def _dupaInternet(self, *_args):
		if not _activa(A.stare()):
			self._deschidePagina()

	def _rosu(self):
		if not _activa(A.stare()):
			self.close()
			return
		# dupa Start Rosu "Oprește" sta in locul lui "Înapoi" de pe pagina de pornire: o intrebare scurta, cu "Nu" ales
		# (RCF, 15-16.11.2026: trei sesiuni oprite din greseala); "Nu" (si EXIT) lasa asistenta pornita si ecranul deschis
		Semn.intreabaOprirea(self.session, self._dupaIntrebareaOpririi)

	def _iesire(self):
		# EXIT lasa asistenta pornita (si inainte de AST8); acum un anunt scurt ii spune omului ca merge in fundal si ca
		# mesajele echipei vin peste televizor (Semn.anuntaIesirea)
		if _activa(A.stare()):
			Semn.anuntaIesirea(self.session)
			# Asistenta continua in fundal; EXIT revine numai in ecranul anterior.
			self.close(False)
			return
		self.close()

	def ascundeDeLaDistanta(self):
		"""Echipa ascunde ecranul (op taste: "ascunde-asistenta" sau orice tasta cat ecranul e sus): sesiunea ramane pornita
		si omul vede semnul mic; inchiderea e numai a acestei ferestre, meniurile de dedesubt raman deschise (AST0712A)."""
		self.close()

	def _dupaIntrebareaOpririi(self, da):
		if not da:
			return
		# AST8: o singura intrebare optionala, "De ce oprești?" (EXIT o sare); oprirea se face oricum, dupa ea, ca motivul
		# sa plece cu inchiderea (Semn.intreabaMotivul)
		Semn.intreabaMotivul(self.session, self._opresteCuMotiv)

	def _opresteCuMotiv(self, cod=""):
		if _activa(A.stare()):
			# Motivul spune locul (randul "oprita:" din jurnalul interfetei, A.Sesiune._scrieOprirea) si, cand omul l-a
			# ales, de ce ("de om (ecran): terminat"); omul vede tot "de om"
			A.opreste(Semn.motivOprire(cod))
		self.close()

	def _galben(self):
		c = A.ultimeleConcluzii()
		if c:
			self.session.open(HdsAsistentaConcluzii, c)

	def _albastru(self):
		Semn.puneInapoi(self.session)


class HdsAsistentaConcluzii(Screen):
	"""Concluziile echipei la finalul asistentei: "Ce am găsit și ce am făcut", textul derulant (Sus/Jos), la sfarsit
	multumirile. Sta pana la OK (sau EXIT); fara intrebari. intrare: {"text", "ora", "id"} (A.ultimeleConcluzii)."""
	skin = _rezerva("HdsAsistentaConcluzii", "Asistență de la distanță", CORP_ASISTENTA + LEGENDA_ASISTENTA)
	# cate ferestre ale concluziilor sunt deschise acum (la sfarsitul sesiunii nu se deschide a doua daca e una)
	deschise = 0

	def __init__(self, session, intrare=None):
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistanta"
		self.setTitle(_("Asistență de la distanță"))
		intrare = intrare or A.ultimeleConcluzii() or {}
		ora = intrare.get("ora") or 0
		self.intrare = intrare
		self["antet"] = StaticText(_(A.TEXT_CONCLUZII))
		self["cod"] = StaticText("")
		self["text"] = ScrollLabel(A.textConcluzii(intrare, sfarsit=bool(intrare.get("sfarsit"))))
		self["ajutor"] = StaticText(("%s  ·  %s" % (A.oraSfarsit(ora), _("Sus/Jos: tot textul"))) if ora else
			_("Sus/Jos: tot textul"))
		# concluziile sesiunii care merge acum: Rosu o opreste chiar de aici (omul nu mai cauta drumul prin meniu)
		self["key_red"] = StaticText(_("Oprește") if A.concluziiDeAcum(intrare) and not intrare.get("sfarsit") else "")
		self["key_green"] = StaticText(_("OK"))
		actiuni = {
			"ok": self.close,
			"cancel": self.close,
			"red": self._rosu,
			"green": self.close,
			"yellow": _nimic,
			"blue": _nimic,
		}
		for d, f in (("up", self["text"].pageUp), ("down", self["text"].pageDown), ("left", _nimic), ("right", _nimic)):
			actiuni[d] = f
			actiuni[d + "Repeated"] = f
			actiuni[d + "Up"] = _nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -2)
		HdsAsistentaConcluzii.deschise += 1
		self.onClose.append(self._inchisa)

	def _inchisa(self):
		HdsAsistentaConcluzii.deschise = max(0, HdsAsistentaConcluzii.deschise - 1)

	def _rosu(self):
		"""Numai pentru concluziile sesiunii de acum: aceeasi intrebare ca pe ecranul asistentei („Oprești asistența?”,
		„Nu” ales, Semn.intreabaOprirea); numai Rosu + „Da” opresc asistenta (inainte Rosu oprea pe loc)."""
		if self["key_red"].getText() and A.concluziiDeAcum(self.intrare):
			Semn.intreabaOprirea(self.session, self._dupaIntrebareaOpririi)

	def _dupaIntrebareaOpririi(self, da):
		if not da:
			return
		if A.concluziiDeAcum(self.intrare):
			A.opreste("de om (concluzii)")
		self.close()


class HdsAsistentaTermeni(Screen):
	"""Fereastra derulanta cu termenii si conditiile intregi (A.textTermeni), deschisa cu INFO de pe pagina de pornire.
	Verde "Start" o inchide cu close(True): pagina de pornire porneste atunci asistenta (tot numai cu randul de acord bifat)."""
	skin = _rezerva("HdsAsistentaTermeni", "Termenii și condițiile", CORP_ASISTENTA + LEGENDA_ASISTENTA)

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistanta"
		self.setTitle(_("Asistență de la distanță"))
		self["antet"] = StaticText(_(A.TEXT_TERMENI))
		self["cod"] = StaticText("")
		self["text"] = ScrollLabel(A.textTermeni())
		self["ajutor"] = StaticText(_("Sus/Jos: tot textul"))
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText(_("Start"))
		actiuni = {
			"ok": self.close,
			"cancel": self.close,
			"red": self.close,
			"green": self._start,
			"yellow": _nimic,
			"blue": _nimic,
		}
		for d, f in (("up", self["text"].pageUp), ("down", self["text"].pageDown), ("left", _nimic), ("right", _nimic)):
			actiuni[d] = f
			actiuni[d + "Repeated"] = f
			actiuni[d + "Up"] = _nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -2)

	def _start(self):
		self.close(True)


class HdsAsistentaAlege(Screen, ConfigListScreen):
	"""Pagina de pornire: randul "Cât timp", randul scurt si Start. minute: durata pusa pe rand la deschidere (din pagina
	web); lipsa sau alta decat cele cinci: 2 ore. -> close(True) dupa pornire."""
	skin = _rezerva("HdsAsistentaAlege", "Asistență de la distanță", CORP_ALEGE, LEGENDA_ALEGE)

	def __init__(self, session, de_la="televizor", minute=None, **_vechi):
		from Components.config import ConfigSelection
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistantaAlege"
		self.setTitle(_("Asistență de la distanță"))
		self.de_la = de_la if de_la in ("televizor", "web") else "televizor"
		# bifat dinainte: omul apasa Start si atat
		self.accept = ConfigYesNo(default=True)
		# "Cât timp": numai cele cinci durate (A.alegeriDurata), Stanga/Dreapta le schimba (ConfigListScreen)
		implicit = minute if minute in A.DURATE_MIN else A.DURATA_IMPLICITA_MIN
		self.durata = ConfigSelection(default=str(implicit), choices=[(str(m), t) for m, t in A.alegeriDurata()])
		# La prima pornire dupa reinstalare ecranul si backendul pot avea versiuni diferite.
		self._internet_disponibil = callable(getattr(A, "asteaptaInternet", None)) and \
			callable(getattr(A, "salveazaAsteaptaInternet", None)) and hasattr(A, "TEXT_OPTIUNE_INTERNET")
		if self._internet_disponibil:
			self.asteapta_internet = ConfigYesNo(default=A.asteaptaInternet())
		else:
			self.asteapta_internet = ConfigYesNo(default=False)
		randuri = [getConfigListEntry(_("Cât timp"), self.durata)]
		if self._internet_disponibil:
			randuri.append(getConfigListEntry(_(A.TEXT_OPTIUNE_INTERNET), self.asteapta_internet))
		ConfigListScreen.__init__(self, randuri, session=session)
		self["text"] = StaticText("")
		self["key_red"] = Button(_("Înapoi"))
		self["key_green"] = Button(_("Start"))
		# Galben: ultimele concluzii ale echipei, cand exista (dupa o sesiune, de aici le reciteste omul)
		self["key_yellow"] = StaticText(_(A.TEXT_ULTIMELE_CONCLUZII) if A.ultimeleConcluzii() else "")
		# Albastru: "Pune înapoi cum era", cat exista copia facuta cand a intrat echipa (dupa oprire, de aici)
		self._copie = A.stareCopie()
		self["key_blue"] = StaticText(_(A.TEXT_PUNE_INAPOI) if self._copie else "")
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "InfoActions"], {
			# OK legat aici (harta are OkCancelActions): OK porneste ca Verde (un singur pas); INFO: termenii.
			# keyOK porneste si el: ConfigListScreen leaga tot OK de self.keyOK (SetupActions, prioritatea -1)
			"ok": self.keyOK,
			"info": self._termeni,
			"cancel": self.close,
			"red": self.close,
			"green": self._start,
			"yellow": self._galben,
			"blue": self._albastru,
		}, -2)
		self._fara_bifa = False
		# RUA1312A: sfatul cu VPN se arata o singura data pe pagina (un Start apasat iar dupa o pornire cazuta nu il repeta)
		self._vpn_aratat = False
		self.accept.addNotifier(self._bifa, initial_call=False)
		self._puneText()

	def _puneText(self):
		dedesubt = _(TEXT_ALEGE_DURATA) + "\n" + _(TEXT_OK_TERMENI)
		# ziua si ora copiei pentru Albastru, la sfarsit
		copie = ("\n\n" + self._copie["text"]) if self._copie else ""
		self["text"].setText(_(A.TEXT_SCURT) + "\n\n" + dedesubt + copie)

	def _bifa(self, *_a):
		if self.accept.value:
			self._fara_bifa = False
		self._puneText()

	def keyOK(self):
		# OK = Start (randul 170), oricare harta ia tasta (a noastra, -2, sau a lui ConfigListScreen, -1)
		self._start()

	def _termeni(self):
		# termenii si conditiile (INFO); Verde "Start" din fereastra lor porneste asistenta de aici
		self.session.openWithCallback(self._dupaTermeni, HdsAsistentaTermeni)

	def _dupaTermeni(self, porneste=None):
		if porneste is True:
			self._start()

	def _galben(self):
		c = A.ultimeleConcluzii()
		if c:
			self.session.open(HdsAsistentaConcluzii, c)

	def _albastru(self):
		Semn.puneInapoi(self.session)

	def _durataAleasa(self):
		try:
			minute = int(self.durata.value)
		except (TypeError, ValueError):
			return A.DURATA_IMPLICITA_MIN
		return minute if minute in A.DURATE_MIN else A.DURATA_IMPLICITA_MIN

	def _start(self):
		# RUA1312A: receptor in Rusia (Components/HdsAsistentaRusia): intai sfatul cu VPN, o fereastra fara Da/Nu, care se
		# inchide cu OK sau singura; asistenta porneste dupa ea, la fel. Inainte de pornire, nu dupa: dupa pornire vine
		# indata intrebarea „Cu ce te ajut?”, iar doua ferestre modale una peste alta s-ar inchide in ordinea gresita.
		# Callbackul ferestrei cheama iar _start, care acum trece mai departe (_vpn_aratat). Totul ramane in _start: probele
		# vecine (test_ass1212a_as566) copiaza din clasa numai __init__, _start si _durataAleasa.
		if not getattr(self, "_vpn_aratat", True):
			try:
				from Components import HdsAsistentaRusia as Rusia
				if Rusia.inRusia():
					from Screens.MessageBox import MessageBox
					self._vpn_aratat = True
					self.session.openWithCallback(lambda *_a: self._start(), MessageBox, Rusia.textVpn(),
						MessageBox.TYPE_INFO, timeout=Rusia.FEREASTRA_S, title=_(Rusia.TEXT_TITLU))
					return
			except Exception as e:
				print("[HdsAsistenta] sfatul VPN: %r" % (e,))
		# fara intrebari: asistenta completa, durata de pe randul "Cât timp", nevoia "Nimic anume"
		if self._internet_disponibil and self.asteapta_internet.value != A.asteaptaInternet():
			A.salveazaAsteaptaInternet(self.asteapta_internet.value)
		reusit, mesaj = Semn.porneste(self.session, nivel=A.NIVEL_PORNIRE, durata_min=self._durataAleasa(),
			de_la=self.de_la)
		if not reusit:
			# de ce n-a pornit, pe pagina (o fereastra deschisa inainte de close ar lasa pagina sub ea)
			self["text"].setText(_(A.TEXT_SCURT) + "\n\n" + (mesaj or ""))
			return
		self.close(True)
