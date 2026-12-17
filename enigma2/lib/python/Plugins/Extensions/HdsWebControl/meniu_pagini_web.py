# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# meniu_pagini_web.py: paginile web ale intrarilor de meniu care, pana in 0.3.4, se deschideau numai pe televizor
# (semnul "TV" din meniul web). Regula: fiecare ecran sau setare de pe receptor are pereche in interfata web, cu
# aceleasi setari si actiuni. Adunate intr-un singur loc, ca aspect_web.py sa le lege cu un singur nume din
# lista lui MODULE (plugin.py nu se schimba):
#   alimentare_web       /power            Meniu > Alimentare & Repornire (somn, standby, repornire, oprire)
#   resetare_web         /reset-factory      Meniu > Setari > Sistem & Dispozitive > Resetare la valorile din fabrica
#                        /cleanup             ... > Curatenia discului (CleanupWizard)
#   parental_web         /parental-control      ... > Control parental (ParentalControlSetup)
#   disc_web             /recording-locations   Meniu > Setari > Inregistrari & Stocare > Locurile inregistrarilor
#                        /disks               ... > Formatarea si verificarea discului (HarddiskSetup)
#                        /swap                  ... > Fisier de swap (SwapManager)
#   jurnale_sistem_web   /system-logs        Meniu > Setari > Sistem & Dispozitive > Jurnalele sistemului (LogManager)
#                        /crash-logs        ... > Jurnalele de cadere (HdsCrashlogAutoSubmit)
#   canal_info_web       /channel-information      Meniu > Informatii despre sistem > Informatii despre canal (ServiceInfo)
#   retea_web            /network, /dns           Meniu > Setari > Retea & Internet (NetworkSetup)
#   unelte_retea_web     /wifi-channels,          ... > Cat de aglomerat e Wi-Fi-ul, Ce aparate sunt in retea
#                        /network-devices         (HdsUnelteRetea), plus starea trecerii pe alta retea (0.4.4)
#   internet_web         /dvb-i, /iptv,        Settings > Internet Sources (HdsDvbI, IptvSetup,
#                        /interface-web         HdsWebControlSetup)
#   intrari_web          /input-devices,  Meniu > Setari > Sistem & Dispozitive (InputDeviceSetup, ButtonSetup) si
#                        /shortcuts, /skin   Interfata & Aspect > Aspectul ecranelor (SkinSelector)
#   media_web            /player, /photos         Meniu > Media (MediaPlayer, PicturePlayer)
#   extensii_web         /extensions              Meniu > Extensii & Aplicatii (HdsExtensii)
#   diseqc_web           /diseqc-test          Meniu > Orientarea si setarea antenei > Proba DiSEqC (DiseqcTester)
#   vpn_web              /vpn                   Meniu > Setari > Retea & Internet > VPN (HdsVpn)
#   vpn_furnizori_web    /vpn-provider          ... > VPN > Alege furnizorul (fara fisiere) (HdsVpnFurnizor)
#   asistenta_web        /assistance             Meniu > Setari > Asistenta de la distanta (HdsAsistenta), pentru oricine
#   servere_media_web    /media-servers   Meniu > Setari > Retea & Internet > Servere media (HdsServereMedia, JLF1312A)
#   ventilator_web       /fan            Meniu > Setari > Sistem & Dispozitive > Ventilatorul (TempFanControl)
#
# Fiecare modul are rute(baza, resource) -> ({nume: resursa /api}, {nume: resursa pagina}), ca modulele din
# aspect_web.MODULE. Un modul care nu se poate incarca nu strica restul: se scrie in jurnal si paginile lui lipsesc.

MODULE = ("alimentare_web", "resetare_web", "parental_web", "disc_web", "jurnale_sistem_web", "canal_info_web",
	"retea_web", "unelte_retea_web", "internet_web", "intrari_web", "media_web", "extensii_web", "diseqc_web", "vpn_web",
	"vpn_furnizori_web", "vpn_nord_web", "tailscale_web",
	"asistenta_web", "radio_online_web", "filme_seriale_web", "ventilator_web", "calibration_web", "infrared_web", "servere_media_web")


def _modul(nume):
	if "." in __name__:
		return __import__(__name__.rsplit(".", 1)[0] + "." + nume, fromlist=[nume])
	return __import__(nume)


# Adresele se leaga fara importul paginilor la pornire.
AMANATE = {
	'tailscale_web': ((b'tailscale', b'tailscale-action'), (b'tailscale',)),
	'calibration_web': ((b'calibration', b'calibration-show', b'calibration-preview', b'calibration-media', b'calibration-delay', b'calibration-install'), (b'calibration',)),
	'infrared_web': ((b'infrared', b'infrared-action'), (b'infrared',)),
	'vpn_nord_web': ((b'vpn-nord', b'vpn-nord-change'), (b'vpn-nord',)),
	'alimentare_web': ((b'power', b'power-sleep', b'power-auto', b'power-shutdown-text', b'power-execute', b'startup-multiple', b'startup-multiple-setare', b'startup-multiple-kexec', b'startup-multiple-kexec-execute', b'startup-stick', b'startup-stick-execute'), (b'power',)),
	'resetare_web': ((b'reset-factory', b'reset-factory-execute', b'cleanup', b'cleanup-clear', b'cleanup-automatic'), (b'reset-factory', b'cleanup')),
	'parental_web': ((b'parental-control', b'parental-control-pin', b'parental-control-set', b'parental-control-pin-new', b'parental-control-lists', b'parental-control-block', b'parental-control-reload'), (b'parental-control',)),
	'disc_web': ((b'recording-locations', b'recording-locations-folders', b'recording-locations-set', b'recording-locations-folder-new', b'recording-locations-delete-folder', b'recording-locations-remove', b'disks', b'disks-work', b'swap', b'swap-enable', b'swap-stop', b'swap-usb'), (b'recording-locations', b'disks', b'swap')),
	'jurnale_sistem_web': ((b'system-logs', b'system-logs-read', b'system-logs-delete', b'system-logs-detailed', b'crash-logs', b'crash-logs-read', b'crash-logs-delete', b'crash-logs-set'), (b'system-logs', b'crash-logs')),
	'canal_info_web': ((b'channel-information',), (b'channel-information',)),
	'retea_web': ((b'network', b'network-interface', b'network-default', b'network-restart', b'network-tuner-restart', b'network-test', b'network-wifi-search', b'network-wifi-connect', b'network-wifi-discard', b'dns', b'dns-set'), (b'network', b'dns')),
	'unelte_retea_web': ((b'wifi-channels', b'wifi-channels-search', b'network-devices', b'network-devices-search', b'switch-network'), (b'wifi-channels', b'network-devices')),
	'internet_web': ((b'dvb-i', b'dvb-i-logo', b'dvb-i-set', b'dvb-i-delete', b'dvb-i-reload', b'dvb-i-search', b'dvb-i-try', b'dvb-i-registers', b'mabr', b'mabr-set', b'mabr-delete', b'mabr-search', b'iptv', b'iptv-groups', b'iptv-groups-change', b'iptv-add', b'iptv-mac', b'iptv-mac-new', b'iptv-update', b'iptv-file', b'iptv-stalker-export', b'iptv-delete', b'source-headers', b'iptv-options', b'iptv-source-channels', b'iptv-source-start', b'series', b'series-play', b'interface-web-details', b'iptv-4k', b'iptv-4k-start', b'iptv-4k-stop', b'iptv-account', b'iptv-archive', b'iptv-archive-start', b'interface-web-action'), (b'dvb-i', b'dvb-i-watch', b'iptv', b'interface-web', b'iptv-4k')),
	'intrari_web': ((b'input-devices', b'input-devices-set', b'shortcuts', b'shortcuts-set', b'keys-profile', b'keys-profile-download', b'list-blue', b'list-blue-change', b'panou-unelte-deschide', b'skin', b'skin-photo', b'skin-select', b'skin-aspect', b'skin-restart', b'skin-delete'), (b'input-devices', b'shortcuts', b'list-blue', b'panou-unelte', b'skin')),
	'media_web': ((b'media-player', b'media-list', b'media-start', b'media-command', b'media-set', b'media-upload', b'media-upload-cancel', b'media-delete', b'photos', b'photos-set', b'photos-tv', b'photos-file', b'photos-info'), (b'player', b'photos')),
	'extensii_web': ((b'extensions', b'extensii-dosar', b'extensions-install', b'extensions-update', b'extensions-delete', b'extensions-delete-copy', b'extensions-file', b'extensions-upload', b'extensions-source-add', b'extensions-source-delete', b'extensions-restart', b'extensions-stop', b'extensions-download-list', b'extensions-search-files', b'extensions-open', b'extensions-order', b'extensions-aspect', b'extensions-source-find', b'extensions-source-download', b'extensions-source-stop', b'extensions-source-file'), (b'extensions',)),
	'diseqc_web': ((b'diseqc-test', b'diseqc-test-start', b'diseqc-test-stop'), (b'diseqc-test',)),
	'vpn_web': ((b'vpn', b'vpn-start', b'vpn-stop', b'vpn-ip', b'vpn-restart', b'vpn-speed', b'vpn-dns', b'vpn-stick', b'vpn-stick-search', b'vpn-settings', b'vpn-account', b'vpn-account-delete', b'vpn-import', b'vpn-add', b'vpn-secrets', b'vpn-certificate', b'vpn-delete', b'vpn-delete-all', b'vpn-install', b'vpn-warp'), (b'vpn',)),
	'vpn_furnizori_web': ((b'vpn-provider', b'vpn-provider-countries', b'vpn-provider-configure', b'vpn-provider-delete'), (b'vpn-provider',)),
	'asistenta_web': ((b'assistance', b'assistance-catalog', b'assistance-submit', b'assistance-stop', b'assistance-duration', b'assistance-restore', b'assistance-reply'), (b'assistance',)),
	'radio_online_web': ((b'radio-online', b'radio-online-install'), (b'radio-online',)),
	'filme_seriale_web': ((b'vod-sources', b'vod', b'vod-local', b'vod-photo', b'vod-play', b'vod-favourite', b'vod-servers', b'vod-server'), (b'movies-series',)),
	'ventilator_web': ((b'fan', b'fan-set'), (b'fan',)),
	'servere_media_web': ((b'media-servers', b'media-servers-set'), (b'media-servers',)),
}


def rute(baza, resource):
	try:
		from .rute_amanate import rute as amanate
	except ImportError:
		from rute_amanate import rute as amanate
	api, pagini = {}, {}
	for nume in MODULE:
		try:
			if nume in AMANATE:
				chei, pag = AMANATE[nume]
				def construieste(m):
					return m.rute(baza, resource, pe_fir=True) if getattr(m, "__name__", "").rsplit(".", 1)[-1] == "vpn_web" else m.rute(baza, resource)
				a, p = amanate(nume, chei, construieste, resource, pagini=pag)
			else:
				a, p = _modul(nume).rute(baza, resource)
		except Exception as eroare:
			print("[HdsWebControl] %s nu s-a incarcat: %r" % (nume, eroare))
			continue
		for k in a:
			if k in api:
				print("[HdsWebControl] %s: ruta /api/%s e deja a altui modul" % (nume, k.decode("ascii", "replace")))
		api.update(a)
		pagini.update(p)
	return api, pagini
