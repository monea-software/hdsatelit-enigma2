# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLatimeText.py: width in pixels of a text written with HDSatelit skin fonts and shortening it by width.
#
# Lists drawn by TemplatedMultiContent and Python lists (scanner selection window rows, values in the right
# column) cut the text at the column edge, without a sign. The number of letters does not say how much space a
# text takes ("MMM" is twice as wide as "iii"), so texts that can be long (operator names, region names, copies from
# stick) are measured: sum of letter advances, as lib/gdi/font.cpp places them (FreeType, with hinting, without
# kerning, which for these fonts only brings letters closer, so the sum is at most a few pixels larger).
#
# TABLES: for each font and size used, the advance of each letter from CHARACTERS (ASCII, Latin-1, Latin
# Extended-A, ș ț with comma, basic Cyrillic, quotes, dashes and "..."), in whole pixels, written as
# chr(48 + width). Tables are made from skin .ttf files (HDSatelit/fonts) with FreeType;
# tests/test_latime_text.py recalculates them and crashes if fonts change. A letter outside the table is
# counted as the widest letter of the font, so the text comes out shorter than it should, never cut.
# Increasing fonts (Screens/FontSetup.py) does not change these lists: TemplatedMultiContent and alias ChoiceList
# have their fixed sizes. The file imports nothing from enigma2: PC tests use it directly.

INTERVALE = ((0x20, 0x7E), (0xA0, 0x17F), (0x218, 0x21B), (0x400, 0x45F), (0x2013, 0x2014), (0x2018, 0x201E),
	(0x2022, 0x2022), (0x2026, 0x2026))
CARACTERE = "".join(chr(c) for a, b in INTERVALE for c in range(a, b + 1))

TABELE = {
	('HdsRegular', 32): (
		'88=EBJG799BB8:8<BBBBBBBBBB88BBB>MDEDGBAGH99DAMHICIDBBGCNBBB:<:B>9BD?DB;AD88A8NDCDD=?;D@IA@?<B<B88BBB'
		'BB@CK;@B:K@>B;;9DE87;<@HII>DDDDDDLDBBBB9999GHIIIIIBIGGGGBCDBBBBBBL?BBBB8888CDCCCCCBCDDDD@D@DBDBDBD?D'
		'?D?D?GDGDBBBBBBBBBBGAGAGAGAHDHD9898989898B@98DAAA8A8A8A8A8HDHDHDFHDICICICNND=D=D=B?B?B?B?B;B;B;GDGDG'
		'DGDGDGDNIB@BB?B?B?:B?B;BBGADB999NOGDHDGDDEAFBKCHHDGMHIGCDBDJBHFQQFKDDRDBCB>BBH?DDABGDCDD??@GADCLMFIC'
		'@KBBBD>@?888KLDAD@D@P5585;;=<I'
	),
	('HdsBold', 30): (
		'88=CAJF7::@A8:8<AAAAAAAAAA88AAA>KDDCFA@FG99C@LHHBHCAAFCLCBA:<:A=:AC?CA;AC88A8MCBCC=?<C@HA@><A<A88AAA'
		'AA?BI;AA:I?=A;;:CD86;;AHIH>DDDDDDKCAAAA9999FHHHHHHAHFFFFBBDAAAAAAK?AAAA8888BCBBBBBABCCCC@C@DADADAC?C'
		'?C?C?FCFCAAAAAAAAAAFAFAFAFAGCGC9898989898BA98CAA@8@8@8@9@8HCHCHCFHCHBHBHBLMC=C=C=A?A?A?A?A<A<A<FCFCF'
		'CFCFCFCLHB@BA>A>A>;A?A<AAG@DA999MMGCHCFDCD@FAKBHHCFLGHFBCACICGEPPEJCCPCABB>CAH@DDABHCBCC??@GADCLLEHB'
		'?JAAAC>??888JKCAD@C?N6686<<>;I'
	),
	('HdsCond', 26): (
		'67:?=D@688<=686:==========77===:D>?>@=<AA77><EAA>A>=<@>F==<8:8=;7=>;>=8<>66<6E>>>>:;8><B<<::<:=67==?'
		'=<;>F9==8F<:=997>?6599=CDD:>>>>>>D>====7777@AAAAAA=A@@@@=>?======D;====6666>>>>>>>=>>>>><><>=>=>=>;>'
		';>;>;@>@>==========A<A<A<A<A>A>7676767676>=76><<<6<6<6<7<7A>A>A>@A>A>A>A>EF>:>:>:=;=;=;=;<8<8<8@>@>@'
		'>@>@>@>FB=<=<:<:<:7=;<8==@<>=777EFA>B>@>>?<@=D>BB>@EAA@>><>C=A@GH@D>>G>=>=:>=B;??<=A>>>>;;<A<?>DE?B='
		';C===>:;;666CD><?<>=J5565::::C'
	),
	('HdsCond', 28): (
		'67;@>EA688=>787;>>>>>>>>>>77>>>;F@@?B==BB77?=GCC?C?>=B?G>>=9;9><8>?<?>9=?77=7G????:<9?=D==;:=:>67>>@'
		'>=<?G9>>8G=;>998?@769:>EFE;@@@@@@E?====7777BCCCCCC>CBBBB>?@>>>>>>E<>>>>7777???????>?????=?=@>@>@>?<?'
		'<?<?<B?B?=>=>=>=>=>B=B=B=B=B?B?7777777777?=77?===7=7=7=8=7C?C?C?AC?C?C?C?FG?:?:?:><><><><=9=9=9B?B?B'
		'?B?B?B?GD>=>=;=;=;8><=9==B=@>777GHB?C?B@?@=A=E?CC?AGBCB??=?D>BAIJAF??I@>?>;?>C<@@=>C@???<;=B=@?FF@D>'
		'<E>>>?;<<777EF?=@=?>L5575::;;E'
	),
	('HdsCond', 29): (
		'67<@?FB699>?797;??????????77???;G@A@B>=CC87@=HDC?C@>>B?H?>>9;9?=8>@<@>9>@77>7H@?@@;<9@=D==;;>;?67??@'
		'?>=@H:>?9H>;?::8@A76::>FGF;@@@@@@F@>>>>8888BDCCCCC?CBBBB>?@>>>>>>F<>>>>7777?@???????@@@@=@=@>@>@>@<@'
		'<@<@<B@B@>>>>>>>>>>C>C>C>C>C@C@8787878787?>77@>>=7=7=7=8=7D@D@D@BD@C?C?C?GH@;@;@;><><><><>9>9>9B@B@B'
		'@B@B@B@HD>=>>;>;>;8><>9>>B=@>887HHC@D?B@@A=B>F?DD@BHCCB?@>?E?CBJKBF@@J@>??;?>D<AA>?C@?@@<<=C=@@GGAD?'
		'=E>>>@;=<777EF@>A=@?M5575;;<;F'
	),
	('HdsCond', 32): (
		'78=B@HD7::?@8:8<@@@@@@@@@@88@@@<IBBAD??DE88A?JFEAEB??DAK@@?:<:@>9@A>A@:?A88?8JAAAA<=:A>G?>=<?<@78@@B'
		'@?>BK;@@:K?=@;;9BB87;;@HII<BBBBBBHA????8888DFEEEEE@EDDDD@AB@@@@@@I>@@@@8888AAAAAAA@AAAAA>A>B@B@B@A>A'
		'>A>A>DADA?@?@?@?@?@D?D?D?D?EAEA8888888888A?88A???8?8?8?9?8FAFAFADFAEAEAEAJKB<B<B<?=?=?=?=?:?:?:DADAD'
		'ADADADAKG@>@?=?=?=9?=?:??D?B?888JKDAFADBAB?D?HAFFADJEEDAA?AG@EDMMDIBBMB@A@<A@F>BB?AEBABA>=>E?BAIICF@'
		'>H@@@A<>=888HIA?B>B@P6686<<=<H'
	),
	('HdsCond', 33): (
		'78=BAID7::@A8:8<AAAAAAAAAA88AAA=JBCBE@?EE98B?KFFAFB@@EBKA@@;<;A>9@B>B@:@B88@8KBABB<>;B?G??=<@<A78AAC'
		'A@?BK;@A:K@=A;;9BC87;;@IJI=BBBBBBIB@@@@9999EFFFFFFAFEEEE@AB@@@@@@I>@@@@8888ABAAAAAABBBBB?B?B@B@B@B>B'
		'>B>B>EBEB@@@@@@@@@@E@E@E@E@EBEB9898989898A@88B@@?8?8?8?9?8FBFBFBDFBFAFAFAJKB<B<B<@>@>@>@>@;@;@;EBEBE'
		'BEBEBEBKG@?@@=@=@=9@>@;@@E?B@998KLEBFAEBBC?D@IAFFBDKEFEAB@AHAFDNNDJBBNB@AA=A@F>CC@AFBABB>=?F?CBJJCGA'
		'>H@@@B=>>888HJB@C?BAQ6686<<=<I'
	),
	('HdsCond', 36): (
		'89>DBLF8;;AB9;9>BBBBBBBBBB99BBB>LDEDGA@GG99D@MHHCHDAAGCNBBA<><B@:BD?DB;AD99A9MDCDD=?<D@IA@>=A=B89BBD'
		'BA@DN<BB;NA>B<<:DD97<<BKLL>DDDDDDKDAAAA9999GHHHHHHBHGGGGBCDBBBBBBL?BBBB9999CDCCCCCBCDDDD@D@DBDBDBD?D'
		'?D?D?GDGDABABABABABGAGAGAGAGDGD9999999999CA99DAA@9@9@9@:A9HDHDHDFHDHCHCHCMND=D=D=A?A?A?A?A<A<A<GDGDG'
		'DGDGDGDNIB@BA>A>A>:A?A<AAG@DA999NNGCHCGDCE@FAKCHHCFMGHGCDACJBHFPQFLDDPDBCB>CBH@EEACHDCDD??@HADCLMEIB'
		'@KBBBD>@?999KLDAE@DBT7797==>>K'
	),
	('HdsBold', 28): (
		'78<B@HE799?@898;@@@@@@@@@@88@@@=ICBBE@?DE98B?JFFAFB?@EAJAA@9;9@<9@A>A@:@B88@8KBAAA<>;B?G??=;?;@78@@@'
		'@?>AG:@@9G><@::9BB86:;@FGG=CCCCCCIB@@@@9999EFFFFFF@FEEEEAAC@@@@@@I>@@@@8888ABAAAAA@ABBBB?A?C@C@C@B>B'
		'>B>B>EAEB@@@@@@@@@@D@D@D@D@EBEB9898989898A@88B@@?8?8?8?9?8FBFBFBDFBFAFAFAKKB<B<B<?>?>?>?>@;@;@;EBEBE'
		'BEBEBEBJGA?A@=@=@=:?>@;@@F?B?998KKFBFBECBB?D@IAFFBDJEFEAB@BGAEDNNDIBBNB@AA=A@G?CC@AFBABA>>?E?BBJJDGA'
		'>H@@@B=>>888HIB@C?B>L5575;;=;G'
	),
	('HdsBold', 32): (
		'89>EBLH8::BB9:9<BBBBBBBBBB99BBB?MEEDGBAGH::DAMIIDIDBBHDNDCB;<;B>:CD@DB<BD99B9ODDDD>@=DAJBA?<B<B89BBB'
		'BB@CK<BB:K@>B<<:DE97<<BIJJ?EEEEEEMDBBBB::::GIIIIIIBIHHHHCDECCCCCCL@BBBB9999DDDDDDDBDDDDDADAECECECD@D'
		'@D@D@GDGDBBBBBBBBBBGBGBGBGBHDHD:9:9:9:9:9CB:9DBBA9A9A9A:A9IDIDIDGIDIDIDIDNOD>D>D>B@B@B@B@B=B=B=HDHDH'
		'DHDHDHDNJCACB?B?B?;B@B=BBIAEB:::OOIEIEHEDEAGBMDIIEGMHIHDDBEKDHGRRGLDERECCC?DBJAFFBCIEDDD@@AHBEDNNFJC'
		'@KBBBD?@@999LLDBFAE@P6686==?<J'
	),
	('HdsBold', 36): (
		'9:@GEOK9;;DE:<:>EEEEEEEEEE::EEE@PHHGJDCJK;;GDQLLFLGDDKFRFEE<><E?<EFBFE=DG::E:RGFFF@B>GCMDCA>D>E9:EEE'
		'EDBEN=DE<NB?E==<GH:8=>DLNM@HHHHHHQGDDDD;;;;JLLLLLLELKKKKEFHEEEEEEPBEEEE::::FGFFFFFEFGGGGCFCHEHEHEGBG'
		'BGBGBJFJGDEDEDEDEDEJDJDJDJDKGKG;:;:;:;:;:FD;:GEED:D:D:D;D:LGLGLGJLGLFLFLFRSG@G@G@DBDBDBDBD>D>D>KGKGK'
		'GKGKGKGRMECEEAEAEA=DBD>DDLCHD;;;SSLGMGKHGHCJDPFMMGJQKLKFGDGNFKJVWIPGGVGEFF@FEMCHHDFLGFGFBBCLDHGQRIMF'
		'BOEEEG@BB:::OPGDHCGBT77:7>>A>M'
	),
}

PUNCTE = "\u2026"   # „…”

# Scanner selection window row (HdsAlegereScaner, Screens/ScanerCablu.AlegereDinLista): HdsAlegereScanerRand
# parameter in skin.xml, 1133 px, with ChoiceList alias (HdsRegular 32). Rows under a group title
# start with INDENT.
LATIME_RAND_ALEGERE = 1133
FONT_RAND_ALEGERE = ("HdsRegular", 32)
INDENT = "   "


def _latimi(font, marime):
	"""{letter: width} for the given font and size (calculated once), plus the width of the widest letter."""
	cheie = (font, marime)
	gata = _CACHE.get(cheie)
	if gata is None:
		text = TABELE.get(cheie)
		if text is None:
			# a size without a table: the closest one of the same font, multiplied by the size ratio.
			alte = sorted((m for f, m in TABELE if f == font), key=lambda m: abs(m - marime)) or [32]
			baza = TABELE.get((font, alte[0])) or TABELE[("HdsRegular", 32)]
			raport = float(marime) / alte[0]
			latimi = [int((ord(c) - 48) * raport + 0.999) for c in baza]
		else:
			latimi = [ord(c) - 48 for c in text]
		gata = (dict(zip(CARACTERE, latimi)), max(latimi))
		_CACHE[cheie] = gata
	return gata


_CACHE = {}


def latime(text, font="HdsRegular", marime=32):
	"""Text width in pixels, on a single line."""
	tabel, maxim = _latimi(font, marime)
	return sum(tabel.get(c, maxim) for c in text or "")


def incape(text, latime_max, font="HdsRegular", marime=32):
	return latime(text, font, marime) <= latime_max


def scurteaza(text, latime_max, font="HdsRegular", marime=32):
	"""Full text if it fits; otherwise cut to the right, with "…" after the last letter that fits (no
	space, comma, or open parenthesis right before "…")."""
	text = text or ""
	tabel, maxim = _latimi(font, marime)
	if sum(tabel.get(c, maxim) for c in text) <= latime_max:
		return text
	loc = latime_max - tabel.get(PUNCTE, maxim)
	total = 0
	taiat = 0
	for i, c in enumerate(text):
		total += tabel.get(c, maxim)
		if total > loc:
			taiat = i
			break
	return text[:taiat].rstrip(" ,;:-(\u2013") + PUNCTE


def text_incapator(nume, sufix="", latime_rand=LATIME_RAND_ALEGERE, font=FONT_RAND_ALEGERE):
	"""name + suffix on a selection window row, after INDENT: when the row doesn't fit, the name is shortened with "…",
	and the suffix (number of frequencies, position, note) remains whole."""
	loc = latime_rand - latime(INDENT, *font)
	if latime(nume + sufix, *font) <= loc:
		return nume + sufix
	return scurteaza(nume, loc - latime(sufix, *font), *font) + sufix


def fara_paranteza(text, latime_max, font="HdsRegular", marime=32):
	"""For values that have an explanation in parentheses at the end: full text if it fits, then without the parenthesis
	at the end, then cut to the right (shorten)."""
	if incape(text, latime_max, font, marime):
		return text
	if text.endswith(")") and " (" in text:
		text = text[:text.rindex(" (")]
	return scurteaza(text, latime_max, font, marime)
