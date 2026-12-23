# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaRusia.py: the VPN advice for receivers in Russia, at the start of remote assistance (RUA1312A, Eduard 13.12.2026
# 04:37). Some internet providers in Russia may block or slow down the connection to our assistance server (forum 3085:
# assistance did not start without VPN). The user finds out from the beginning what they can do.
#
# When it is "Russia" (inRusia), only from what the receiver already knows, without any new request:
#   - Country found by internet address (Components/HdsCeas.taraNtp: responses received by HdsLimbaTara and
#     HdsFusTara, from memory only) is RU;
#   - or the receiver's time zone is one of Russia (FUSURI_RU, from zone.tab). The time zone is read from the /etc/localtime link
#     (what is currently applied), otherwise from config.timezone.val through the Components/Timezones list. Europe/Simferopol
#   is not in the list, intentionally: zone.tab assigns it to Ukraine, and a user from Ukraine should not receive the "from Russia"
#   message at every startup. Europe/Minsk (also +3) is not Russia. The country found via internet
#   comes from our server; for those who have the block, that request also fails and the country remains empty, and the automatic
#   time zone remains the factory one. That is why, at startup that does not reach the server (pentruEsec), the advice is given
#   even when the menu language is Russian.
#
# Where it is seen:
#   - on TV: Screens/HdsAsistenta.HdsAsistentaAlege, at Start, an info window (no Yes/No), which closes with OK
#     or by itself after FEREASTRA_S, then the assistant starts as usual. The window is shown before boot, not
#     after: after boot comes the question "How can I help you?" (Screens/HdsAsistentaSemn.pornesteInceput), and two
#     modal windows one over the other would have closed in the wrong order;
#   - from the web page: the /assistance page shows it under the Start button while the assistant has not yet connected (field
#     vpn_rusia from asistenta_web.state). The announcement on the TV when booting from the web remains short: after it comes the
#     question "How can I help you?", and a long announcement would cover it;
#   - when startup does not reach the server: a row in the assistance log at the first wait (server does not respond
#     / internet is missing: retries last up to 10 minutes) and in the startup error at the end (screen and web).
#
# Text: in Russian (TEXT_VPN_RU, written here, so it does not depend on the current language catalog), and below it, when the menu is not in
# Russian, in the menu language (TEXT_VPN, translated via _()). The text is conditional ("If you are in Russia"), so
# it does not bother a user who speaks Russian from another country.
#
# The file imports nothing from enigma at load: tests on the PC use it directly (time zone, country, and language are provided).

import os


def N_(text):
	"""Marker for xgettext (--keyword=N_): texts are translated upon use."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# Russia's timezones from zone.tab (tzdata), plus the old name of Moscow
FUSURI_RU = frozenset((
	"Europe/Kaliningrad", "Europe/Moscow", "W-SU", "Europe/Kirov", "Europe/Volgograd", "Europe/Astrakhan",
	"Europe/Saratov", "Europe/Ulyanovsk", "Europe/Samara", "Asia/Yekaterinburg", "Asia/Omsk", "Asia/Novosibirsk",
	"Asia/Barnaul", "Asia/Tomsk", "Asia/Novokuznetsk", "Asia/Krasnoyarsk", "Asia/Irkutsk", "Asia/Chita",
	"Asia/Yakutsk", "Asia/Khandyga", "Asia/Vladivostok", "Asia/Ust-Nera", "Asia/Magadan", "Asia/Sakhalin",
	"Asia/Srednekolymsk", "Asia/Kamchatka", "Asia/Anadyr",
))

# how long the window stays on the TV if the user does not press OK
FEREASTRA_S = 20
# reasons for failed boot after which the advice makes sense (not "cable", "wifi", "network": there the home network is missing)
MOTIVE_ESEC = ("server", "internet", "https", "dns")

# VPN on the router or computer, not on the receiver: the receiver's VPN programs (Components/HdsVpn: openvpn, wg) are
# installed from the feed on stb.hdsatelit.com, i.e., from the very server to which the provider limits the connection;
# in short: menu language and Russian both fit on a single page of the window (RUA1312A/emulator-ro capture)
TEXT_VPN = N_("Dacă ești în Rusia: unii furnizori de internet pot bloca serverul nostru de asistență. Dacă asistența "
	"nu se conectează, pornește un VPN pe router sau pe calculatorul prin care receptorul iese în internet și încearcă "
	"din nou.")
# same phrase in Russian, shown under the menu language; terms as in po/ru.po ("ресивер", "Удалённая помощь", "ты"). Test
# test_rua1312a_* requires that the translation from ru.po be exactly this text.
TEXT_VPN_RU = ("Если ты в России: некоторые провайдеры могут блокировать наш сервер удалённой помощи. Если помощь "
	"не подключается, включи VPN на роутере или на компьютере, через который ресивер выходит в интернет, и попробуй "
	"снова.")
# title of the window on the TV (same as the assistance screen)
TEXT_TITLU = N_("Asistență de la distanță")


def _fusDinLegatura(cale="/etc/localtime"):
	try:
		tinta = os.readlink(cale)
	except OSError:
		return ""
	parte = tinta.split("zoneinfo/", 1)
	return parte[1] if len(parte) == 2 else ""


def _fusDinSetari():
	try:
		from Components.config import config
		from Components.Timezones import timezones
		nume = config.timezone.val.value
		return next((z for (n, z) in timezones.timezones if n == nume), "")
	except Exception:
		return ""


def fusulReceptorului():
	"""Timezone currently applied ("Europe/Moscow"); "" when unknown."""
	return _fusDinLegatura() or _fusDinSetari()


def taraAflata():
	"""Country code already found by internet address ("RU"), only from memory; "" when unknown."""
	try:
		from Components import HdsCeas
		return (HdsCeas.taraNtp() or "").strip().upper()
	except Exception:
		return ""


def limbaMeniului():
	try:
		from Components.Language import language
		return (language.getLanguage() or "")[:2].lower()
	except Exception:
		return ""


def inRusia(fus=None, tara=None):
	"""True when the found country is RU or the timezone is Russia's. tz/country: for tests."""
	tara = taraAflata() if tara is None else (tara or "").strip().upper()
	if tara == "RU":
		return True
	fus = fusulReceptorului() if fus is None else (fus or "")
	return fus in FUSURI_RU


def pentruEsec(motiv, fus=None, tara=None, limba=None):
	"""The advice makes sense after a failed boot with this reason: connection to the server (MOTIVE_ESEC) and the receiver seems to be in
	Russia or the menu is in Russian (country found via internet is missing precisely for those with the block)."""
	if motiv not in MOTIVE_ESEC:
		return False
	if inRusia(fus=fus, tara=tara):
		return True
	limba = limbaMeniului() if limba is None else (limba or "")[:2].lower()
	return limba == "ru"


def textVpn(limba=None):
	"""Advice in Russian, and below in the menu language (when the menu is not in Russian). Russian first: it is mandatory and that
	is how it always remains on the first page of the window; in German or Greek, with the menu language at the top, Russian moved to
	page 2 (RUA1312A/emulator-de, emulator-el captures)."""
	limba = limbaMeniului() if limba is None else (limba or "")[:2].lower()
	if limba == "ru":
		return TEXT_VPN_RU
	return "%s\n\n%s" % (TEXT_VPN_RU, _t(TEXT_VPN))
