# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTraducereSubtitrari - TEXT subtitle automatic translation: teletext, subtitles from files, and text read from
# DVB subtitle images (Components/HdsOcrSubtitrari.py), via the service chosen by the user, with their key or
# address.
#
# SERVICES (the user chooses one in settings; by default it is Azure, with Gemini and home server as backups), in
# the order from lists and instructions (short labels in
#   LABELS): azure Azure Translator (key + resource region) api.cognitive.microsofttranslator.com gemini
#   Gemini, key from aistudio.google.com (key, model) generativelanguage.googleapis.com libre
#   LibreTranslate (server address, key only if the server requires it) openai
#   any compatible server OpenAI (address, model, key only if it requires it), for example Ollama or LM
#           Studio on a home computer: then the text does not leave the
#   house deepl DeepL API (key; old free key ends with :fx) api-free.deepl.com / api.deepl.com groq
#   Groq (key gsk_..., model), chat/completions format api.groq.com/openai/v1 cloudflare
#   cloudflare  Cloudflare Workers (token, 32-digit hex account ID, model), Responses for GPT-OSS, Chat otherwise
#           api.cloudflare.com/client/v4/accounts/<ID>/ai/v1
#   google Google Cloud Translation, Basic v2 (API key) translation.googleapis.com (billing is
#           mandatory and over the free quota it is paid automatically: warning in INSTRUCTIONS) custom "Custom
#   address": any server chosen by the user, described via settings (see below) For
# language models (gemini, openai, groq, cloudflare) the request asks only for translation, line by line, with
# a few previous lines as context; the response is cleaned (<think> thoughts, quotes, line numbers,
# explanations). Groq and Cloudflare have a fixed address (the key goes only to their host, over https), so they stay in the
# chain next to the compatible server OpenAI, each with its key. The temperature field is no longer sent to a server that
# refused it (400 that mentions it: the request goes out once again without it, and the host and model are remembered in RAM).
#
# OWN ADDRESS (own): address is a template with placeholders {text}, {source} (track language or "auto"), {target} (ISO
# 639-1), substituted in a single pass: URL-encoded in address, in JSON body as escaped JSON string (without outer
# quotes, to work in "{text}"), in form body form-encoded. GET or POST method (JSON or form body). Optional header:
# its name is configured, its value is the encrypted custom service key. The result is
# plain text or a JSON path (dot-separated keys and indices, "*" joins all elements in
# order, e.g. data.translations.0.translatedText, 0.*.0). Only the known Edge template batches rows. HTTP is
# limited to home addresses (adresaInCasa). HTTPS uses verified certificates. On
# invalid JSON or a missing path the UI shows a redacted excerpt, never logged.
#
# ADDRESSES ("addresses" section): the server configured on loopback (127.0.0.1, localhost, ::1) is local.
# Other custom, link-local, and group addresses are refused at write (clasaAdresa, without
# DNS) and at connection (verificaConexiunea, on the bound socket, before the request; E_ADRESA error). Also
# at connection, http:// only to the home network; no redirects and no environment proxies.
#
# KEYS: in /etc/enigma2/hdsatelit/traducere-chei.bin (0600 rights, encrypted with a key derived from the receiver
# identity), not in /etc/enigma2/settings.. Screens and web can only write and delete them; the status only indicates
# existence. The identity (identitateAparat, v2 envelope) is made only from what remains in flash: network card address
# and eMMC memory CID (written in chip, readable only on that receiver; the address alone is visible on the network
# and has low entropy). /etc/machine-id does not enter: it is recreated by dbus at the first boot after each flash. The
# old file (v1 envelope, address | machine-id) is read and re-encrypted v2 at boot (verificaLaPornire); one that can no
# longer be read is moved to traducere-chei.bin.vechi, with a one-time message and a note on screen and web until the
# user provides a key (textCheiDinNou).
# The key for a service with a user-chosen address (libre, openai, custom) is bound to the host it was set for
# and only goes to it, only over https or to the home network (cheiePentru); an address changed to another server
# receives requests without the
# key. The log never writes a key, an address with parameters, or subtitle text: only the service, HTTP code, and
# error type.
#
# PATH (lib/gui/esubtitle.cpp, setTranslationHandler): the kernel provides the texts of each text page before drawing
# it; the already translated page (memory) is drawn translated on the spot. Otherwise, the request leaves now and the screen
# remains EMPTY until the translation arrives: the kernel keeps pages in a display queue,
# shows them in order, each for at least as long as the original would have stayed and at least the reading time (setting
# "Reading time", TIMP_CITIRE). The original never appears before the translation: when the translation does not arrive
# (asteptareMs() timeout, error, pause, missing fields), the original is shown with the textNetradus() sign in front, and a translation
# arriving later is not applied. laPagina returns the list (from memory), True (arrives via setTranslation), None (not translated:
# original with sign), or False (already in target language: clean original). Each expected page receives a
# response: setTranslation(gen, translation) or setTranslation(gen, []) = give up (_renunta). Pages also arrive in advance:
# teletext arrived before display (prefetchText from servicedvb.cpp, generation 0) and OCR text ready before display
# (HdsOcrSubtitrari calls inainte()): the request leaves then, and at display time the translation is usually in memory.
#
# SERVICE CHAIN: chosen service, then backup services in order (backup setting, comma-separated codes; only those with
# complete fields: even when the main one lacks a key, the first complete backup works, without a message). Settings without
# the service row and with the Gemini key (factory service until 0.1.8) keep Gemini (mutaServiciulVechi, in initConfig).
# The service and backups are written to settings even when equal to the factory value (save_forced; missing row put in
# legaNucleul, after key verification: SETARI_FIXE from Components/HdsCopieSetari.py), so that another
# factory value in a new version does not move the user's choice. On an error from FELURI_TRECERE (limit reached,
# key refused, timeout, network, model, or language) or a 5xx response, the request switches immediately, on its own,
# to the next free service in the chain, without a pause and without the original; the failed service
# waits (durataBlocarii: as long as it says at 429, Retry-After or retryDelay, otherwise PAUZA_COTA_S; daily limit: at Gemini
# until midnight Pacific time, otherwise LIMITA_ZI_S; network, timeout, 5xx: increasing pauses from PAUZA_COTA_S to
# PAUZA_S; key refused: PAUZE_REFUZ_S, and at the REFUZURI_OPRIRE-th consecutive refusal the service is stopped, with a
# message, and it tries again once per hour; address refused at connection: until settings are changed), then the first one
# returns. At boot, the first request waits for the network and clock (asteaptaPornirea). On TV, nothing for a successful
# switch; when all fail: message once per episode, including for the per-minute limit. The daily limit has the
# message with advice. Memory keeps translations of each service under its
# name; a page found in the memory of any in the chain is drawn on the spot. Probe only tries the chosen service.
#
# FEWER REQUESTS: one request at a time (MAX_IN_ZBOR); while one is in flight, new tasks wait, then all leave in a
# single request (numbered rows for language models, lists for others; for custom address, still one row per request);
# a request in advance (0 generation) waits for FEREASTRA_LOT_MS, so that rows arriving in the meantime leave in
# it (a page on the screen wakes the thread immediately). No expected page is skipped (kernel queue shows them
# all, in order); only one left too old (PAGINA_VECHE_S) or without any free service receives a give-up.
#
# THREADS: HTTP requests run in at most MAX_IN_ZBOR separate threads (never on the enigma2 thread). The result is put
# in a locked list, and the thread writes a byte into a pipe whose read end is watched by eSocketNotifier on the enigma2
# thread (like in Components/HdsOcrSubtitrari.py and _AsteptareCaptura from HdsWebControl/plugin.py: without
# reactor.callLater and without reactor.callFromThread); safety net: a eTimer while there are requests in progress.
# The queue is bounded (MAX_COADA); a request whose page has long passed does not leave.
#
# TIME: the timeout of an HTTP request comes from the measured speed of the service (moving average): 3 x average + 1
# s, between TERMEN_MINIM_MS and TERMEN_MAXIM_MS. Waiting with nothing on screen (asteptareMs, kernel timeout): with
# "Delayed translation" = "Put when it arrives", ASTEPTARE_SIGURANTA_MS (translation is awaited; Python gives up on its
# own earlier on an error); with "Keep original", ASTEPTARE_MAXIMA_MS, then the original with the sign remains.
#
# ERRORS: see chain; when all services have failed, pause until the first one returns (at most PAUZA_S when unknown)
# and a short message, once, on TV; CADERI_MAXIME consecutive errors -> service waits PAUZA_S. Changed settings
# or successful Test translation stop the pauses. A service stopped after key refusals receives its message
# once (TV), and its status stays in stare()["oprite"] and in stareLant ("refused"), for web and screen
# (textOprit, textCeFaciRefuz). Pauses, refusals, and stopped services stay only in memory. Without any service
# with the required fields, the function requests nothing and says once what is missing.
#
# MEMORY: translations in RAM (MEMORIE_INTRARI rows, at most MEMORIE_CARACTERE letters), by service, target language, and text;
# nothing on disk (internal memory does not wear out). The same row is not requested a second time.
#
# GUIDE (EPG): the epg setting ("Translate EPG") is used by Components/HdsTraducereEpg.py, which translates show
# titles and descriptions on screen through the same service chain (traduceAcum with type="epg"), on its own thread.
# The bar setting ("Translate bottom bar", Yes by default) asks that module only for the current and next show titles on
# the bottom bar, while translation is on (on); "Translate EPG" on includes them anyway.
#
# TELETEXT AND HBBTV: teletext settings ("Translate teletext", with teletext_mod: in page or in a panel) and
# hbbtv ("Translate HbbTV"), off by default (consumes quota), are used by Components/HdsTraducereTexte.py (same
# chain, same keys, type="teletext" / "hbbtv" for language models): teletext pages shown on TV
# (Components/HdsTraducereTeletext.py) and seen texts of HbbTV pages (HdsNavigator/hds-hbbtv.js, via
# HdsWebControl/traducere_hbbtv_web.py). Works even when subtitle translation is off, like "Translate EPG".
#
# WHEN NOT TRANSLATING (motivFaraTraducere, same decision for kernel, OCR, screen, and web):
#   - track is already in target language: language from track label (pistaAleasa). A channel track WITHOUT LANGUAGE
#     (empty label, und, qaa, like teletext pages found on the fly, which the kernel gives as und) receives the language
#     guessed by channel, like for OCR (limbaGhicita: Components/HdsOcrLimbaGhicita, TV guide, audio, other channels on
#     transponder; in original version only guide). Guessed language is used ONLY here: towards the service, the source remains
#     unknown (the service finds it itself), so a wrong guess does not spoil the translation. When audio and guide have not
#     arrived yet, guessing resumes at pages (GHICIRE_DIN_NOU_S, at most GHICIRE_INCERCARI times), without transponder. A
#     label with a known language (and one outside LIMBI_TINTA) is not guessed: it is translated, as before.
#   - translation is turned off by the user on the current channel (DISABLED CHANNELS: Translation row on the current
#     channel, on TV and web, list from web with Remove). File CALE_CANALE_OPRITE (channel key as in
#     Components/HdsPisteLimbi.cheieCanal, plus the name at that time), written atomically; enters the settings copy with
#     all /etc/enigma2.. On a disabled channel, even automatic subtitle selection (HdsPisteLimbi.limbaTraducerii) no
#     longer starts a subtitle for translation; after a change, the channel subtitle is selected again on the spot.
#
# API (kernel, screens,
#   web): initConfig() settings (config.hds_traducere)
#   legaNucleul() from Screens/SubtitleDisplay.py: function enabled or disabled based on settings
#                                    (and on change); first verificaCheileLaPornire() (old envelope re-encrypted,
#                                    unreadable
#   one set aside) textCheiDinNou() "keys must be re-entered" note for screen and web, "" when
#   not the case cereOcr() translation also wants DVB subtitles (Components/HdsOcrSubtitrari.esteOcrPornit)
#   inainte(texts) OCR text ready before display: request leaves now instanta().stare()
#   dict for screen and web (no keys), with counter; tv_stins / tv_stins_text: TV off, so nothing
#                                    is translated (TEXT_TV_STINS, textTvStins()) diagnosticPornire()
#   track status and OCR conditions, same on TV and web faraSecrete(text, keys=())
#   cleans texts and nested results before display or log instanta().proba(laRezultat)
#   "Test translation": a test phrase, response on the enigma2 thread chei().schimba(service,
#   value) / chei().stare() ceLipseste(),
#   textCeLipseste(), numeServiciu(), SERVICES, LIMBI_TINTA
#   serviciiGata() services, besides the main one, with complete fields (key set for those that
#                                    require key): those that can become main
#   punePrincipal(service) "Make it main": the service becomes main and leaves backups, the former main
#                                    enters first in backups (no save, like puneRezerve)
#   instructiuni(service) steps, quota, overflow, source and pagina_cheie (address for QR code, "" = none)
#   numeAntetBun(), caleBuna(), curataCorp(), motivAdresaPropriu() custom address settings checks
#   umpleSablon(), caleJson() template and path in JSON (pure functions)
#   clasaAdresa(), adresaInCasa(), textMotivAdresa() addresses: RECEIVER / HOME / INTERNET, refusal
#   message cheiePentru(service, address), notaCheie(cfg) key that can leave to an address
#   and why not stareCheie(cfg) (type, text) of the chosen service key, for web (set / off / missing)
#   textCheiDinNouBland() note for services without mandatory key, after keys have been set aside
#   durataBlocarii(), transient(), treceLaUrmatorul() how long a service waits after an error (and guide,
#   teletext) asteaptaPornirea() on a request thread: once per boot, network and clock (at
#                                    most PORNIRE_ASTEPTARE_S)
#   textOprit(), textCeFaciRefuz(), textAzureToateRegiunile() key refusal messages (TV, web, probe)
#   locServiciu(), etichetaLoc(), numeCuLoc() where a service works (on internet / local), for all
#   lists puneEticheteleServiciilor() Service selection on TV with where each works
#   contCloudflareBun(), MODELE_GROQ, MODELE_CLOUDFLARE Cloudflare account ID and proposed models (screen, web)
#   canalDeAcum(), stareCanale() (key, name) of the working channel; {"now", "disabled"} for screen and web
#   opritPeCanal(key), opritPeCanalulDeAcum(), puneOpritPeCanal(key, disabled, name) channels without translation
#   limbaGhicita(label, type) language (ISO 639-1) of a channel track without language, guessed by channel; "" otherwise

from __future__ import absolute_import

import base64
import errno
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
from collections import OrderedDict, deque
from Tools.HdsFirFundal import FirFundal

try:
	from urllib.request import Request, build_opener, HTTPSHandler, HTTPHandler, HTTPRedirectHandler, ProxyHandler
	from urllib.error import HTTPError, URLError
	from urllib.parse import parse_qs, urlsplit, quote, quote_plus
	import http.client as _http
except ImportError:		# Python 2 (old tests); receiver uses Python 3
	from urllib2 import Request, build_opener, HTTPSHandler, HTTPHandler, HTTPRedirectHandler, HTTPError, URLError, \
		ProxyHandler
	from urlparse import parse_qs, urlsplit
	from urllib import quote, quote_plus
	import httplib as _http

# ------------------------------------------------------------------ reglaje

MAX_IN_ZBOR = 1               # one request at a time; services in the chain are tried in turn, on the same thread
MAX_COADA = 8                 # requests waiting for a thread; if exceeded, the oldest departs (home server: one)
FEREASTRA_LOT_MS = 300        # a request "in advance" (generation 0) waits this long, so rows arriving in the meantime can depart in it
MAX_RANDURI_CERERE = 24       # rows joined into a single request (from waiting jobs)
INTARZIERE_LENTA_MS = 1500    # a page translated at this time after display (or skipped) is "too late"
PAGINI_LENTE = 8              # this many in a row: message "arrives too late", only once
ESECURI_MESAJ = 3             # batches failed in a row (after all services in the chain) before the "failed" message
ESEC_MESAJ_S = 20.0           # and at least this many seconds without any success: a transient failure (HTTP 500) is not shown
PAGINA_VECHE_S = 8.0          # a page displayed for this long is no longer worth requesting (a subtitle stays 1-7 s)
INAINTE_VECHE_S = 25.0        # a request "in advance" older than this no longer departs
TERMEN_MINIM_MS = 3000
TERMEN_MAXIM_MS = 10000
TERMEN_PORNIRE_MS = 8000      # before the first measurement
ASTEPTARE_MAXIMA_MS = 2000    # "Keep original": screen blank at most this long, then original with mark (and remains)
ASTEPTARE_SIGURANTA_MS = 10000  # "Show when arrived": kernel safety timeout (Python usually aborts earlier) "Reading
# time" (reading setting): how long at least a translated subtitle stays, by length: (base ms, ms per mark,
# at least ms, at most ms), given to kernel (setReadingTime). Usual: ~17 marks per second (standard subtitle
# guides), 1.5 s (a short row arrived offset from speech must be observed) up to 7 s (usual ceiling).
TIMP_CITIRE = {"normal": (700, 60, 1500, 7000), "lung": (900, 80, 2000, 8000), "foarte_lung": (1200, 100, 2500, 9000)}
PAUZA_S = 300
PAUZA_COTA_S = 30             # per-minute limit (429) when the service does not say how long to wait; and after a timeout or network error,
                              # when the request has switched to the next service in the chain
MAX_ASTEPTARE_SCURTA_S = 120  # wait time specified by service (Retry-After, retryDelay) is capped at this
LIMITA_ZI_S = 6 * 3600        # daily (or monthly) limit for services without a known renewal time: retry after 6 hours
                              # (for Gemini: at midnight, Pacific time, when daily requests renew)
TRECERI = 10                  # service switches remembered (counter)
CADERI_MAXIME = 3
# KEY REFUSED (401/403 authentication): a single refusal does not stop the service. After the first refusal,
# the service waits PAUZE_REFUZ_S[0], after the second PAUZE_REFUZ_S[1]; only the REFUZURI_OPRIRE-th consecutive
# refusal (at least 6 minutes from the first) stops it: message once on TV, 'refused' status in web, with instructions
# for the user. Once stopped, the service retries once at REVERIFICARE_REFUZ_S (a key or resource fixed in the
# service account returns without changes on the receiver). A success, a successful test, or changed
# settings/keys reset the counter. Nothing is written to disk: after a reboot or update, the service starts clean.
REFUZURI_OPRIRE = 3
PAUZE_REFUZ_S = (60, 300)
REVERIFICARE_REFUZ_S = 3600
# STARTUP: the first request after enigma2 startup waits for the default route and a reliable clock (NTP or transponders),
# at most PORNIRE_ASTEPTARE_S from module load (asteaptaPornirea), on the request thread, never on the enigma2 thread.
PORNIRE_ASTEPTARE_S = 25.0
PORNIRE_PAS_S = 0.5
MEMORIE_INTRARI = 1500
MEMORIE_CARACTERE = 300000
CONTEXT_RANDURI = 3           # lines preceding those given to language models
MAX_TEXT = 500                # characters per element sent for translation
MAX_RASPUNS = 256 * 1024
ULTIMELE = 12
CEAS_SIGURANTA_MS = 250

CALE_CHEI = "/etc/enigma2/hdsatelit/traducere-chei.bin"
# channels for which the user disabled translation (JSON: {"v": 1, "canale": [[key, name], ...]}, in order of disabling)
CALE_CANALE_OPRITE = "/etc/enigma2/hdsatelit/traducere-canale-oprite.json"
MAX_CANALE_OPRITE = 2000      # guard for a bloated file; a user stops a few channels
MAX_OCTETI_CANALE = 512 * 1024
MAX_NUME_CANAL = 80
# track without a language whose language could not be guessed (audio or EPG arrives after PMT): guessing resumes
# in pages, at most once every GHICIRE_DIN_NOU_S, for GHICIRE_INCERCARI times (about a minute)
GHICIRE_DIN_NOU_S = 10.0
GHICIRE_INCERCARI = 6
# key file envelope: 1 = identitateVeche (address | /etc/machine-id, changes on flash), 2 = identitateAparat
VERSIUNE_CHEI = 2
VERSIUNI_CHEI = (1, 2)
# unreadable file, set aside at startup next to the good one (verificaLaPornire): <path>.old; deleted by
# the next successful write
SUFIX_CHEI_VECHI = ".vechi"
MAX_CHEIE = 512

# order in lists (TV, web) and instructions: Azure (recommended for daily subtitles), Gemini, home server
# (LibreTranslate, OpenAI compatible), DeepL, Groq, Cloudflare Workers, Google Cloud, custom address; the first is the
# factory default
SERVICII = ("azure", "gemini", "libre", "openai", "deepl", "groq", "nvidia", "cloudflare", "google", "propriu", "microsoft",
	"google_gratuit")
SERVICIU_IMPLICIT = SERVICII[0]
# SUB0512A (05.12.2026): "On receiver" = translation without internet (Components/HdsTraducereLocala, hds-traducator process, OPUS-MT
# models from feed), at the end of the list (nothing moves) and ONLY on receivers where it keeps up (ARM with NEON, 4 cores;
# measured: SF8008 ~2.2 s per line, ZGEMMA H8.2H Plus 60-200 s): otherwise the option does not exist at all.
try:
	from Components import HdsTraducereLocala as _Local
except ImportError:
	_Local = None
SERVICIU_LOCAL = "receptor"
if _Local is not None and _Local.potrivit():
	SERVICII = SERVICII + (SERVICIU_LOCAL,)
# Keep configured providers first. The last factory fallback needs no key or local server.
REZERVE_IMPLICITE = "gemini,libre,openai,google_gratuit"
# what each service requires: mandatory fields (key, region, address, model); literally ceLipseste also says the path
# (JSON response), {text} placeholder, and http address outside the home
CERE = {
	"google_gratuit": (),
	"microsoft": (),
	"azure": ("cheie",),
	"google": ("cheie",),
	"deepl": ("cheie",),
	"libre": ("adresa",),
	"gemini": ("cheie", "model"),
	"openai": ("adresa", "model"),
	"groq": ("cheie", "model"),
	"nvidia": ("cheie", "model"),
	"cloudflare": ("cheie", "cont", "model"),
	"propriu": ("adresa",),
	SERVICIU_LOCAL: (),
}
MAX_CORP_PROPRIU = 1000       # custom address template body (signs)
MAX_CALE = 300
MAX_INCEPUT = 300             # response start characters shown in the error message (custom address)
MODEL_GEMINI_IMPLICIT = "gemini-3.5-flash-lite"
MODEL_GEMINI_REZERVA = "gemini-3.5-flash"
MODELE_DE_LIMBAJ = frozenset(("gemini", "openai", "groq", "nvidia", "cloudflare"))
# Groq: production models from the free plan (preview ones can be removed at any time); the first is the factory default
MODELE_NVIDIA = ("qwen/qwen4-35b-a3b", "nvidia/nemotron-3.5-lightning-30b-a3b")
MODEL_NVIDIA_IMPLICIT = MODELE_NVIDIA[0]
NVIDIA_ADRESA = "https://integrate.api.nvidia.com/v1/chat/completions"
MODELE_GROQ = ("openai/gpt-oss-20b", "openai/gpt-oss-120b")
MODEL_GROQ_IMPLICIT = MODELE_GROQ[0]
GROQ_ADRESA = "https://api.groq.com/openai/v1/chat/completions"
# Cloudflare Workers: models in chat/completions format, with low cost in free daily units; the first is the factory
# default. Address contains the account ID (32 hex chars, verified in ceLipseste)
MODELE_CLOUDFLARE = ("@cf/google/gemma-4-26b-a4b-it", "@cf/openai/gpt-oss-20b", "@cf/meta/llama-4-scout-17b-16e-instruct")
MODEL_CLOUDFLARE_IMPLICIT = MODELE_CLOUDFLARE[0]
_CLOUDFLARE_V1 = "https://api.cloudflare.com/client/v4/accounts/%s/ai/v1"
CLOUDFLARE_ADRESA = _CLOUDFLARE_V1 + "/chat/completions"
_CLOUDFLARE_RESPONSES = ("@cf/openai/gpt-oss-20b", "@cf/openai/gpt-oss-120b")
_CONT_CLOUDFLARE = re.compile(r"^[0-9a-f]{32}$")

AZURE_ADRESA = "https://api.cognitive.microsofttranslator.com/translate"
# Translator resource regions: code (Ocp-Apim-Subscription-Region header; "" = Global, no header) and name from the
# portal. Those written in Translator pages (Global, Europe) and germanywestcentral (a real Translator resource there).
REGIUNI_AZURE = (("", "Global"), ("westeurope", "West Europe"), ("northeurope", "North Europe"),
	("germanywestcentral", "Germany West Central"), ("francecentral", "France Central"), ("swedencentral", "Sweden Central"),
	("uksouth", "UK South"), ("switzerlandnorth", "Switzerland North"), ("switzerlandwest", "Switzerland West"))
TERMEN_REGIUNE_S = 4.0        # a test request with a different region (Azure, 401 on test)
GOOGLE_ADRESA = "https://translation.googleapis.com/language/translate/v2"
GOOGLE_FARA_CHEIE = "https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=auto&tl={tinta}&q={text}"
GOOGLE_FARA_CHEIE_CALE = "0.0"
MAX_URL_GOOGLE = 7800
_gtxPana = 0.0
DEEPL_FREE = "https://api-free.deepl.com/v2/translate"
DEEPL_PRO = "https://api.deepl.com/v2/translate"
GEMINI_ADRESA = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"

# error types (counter, messages); E_ADRESA = address refused on connection (the receiver itself, or http to
# internet), see verificaConexiunea
E_CHEIE, E_COTA, E_RETEA, E_TERMEN, E_RASPUNS, E_LIMBA, E_LIPSA, E_ADRESA = (
	"cheie", "cota", "retea", "termen", "raspuns", "limba", "lipsa", "adresa")
FELURI_EROARE = (E_CHEIE, E_COTA, E_RETEA, E_TERMEN, E_RASPUNS, E_LIMBA, E_LIPSA, E_ADRESA)
# errors after which the request automatically moves to the next service in the chain (the failed one waits, see durataBlocarii);
# and 5xx code response (trecatoare())
# TRS1912A (Eduard 19.12 20:07): every error moves on, also an unexpected or broken answer (plain 403, bad JSON, empty)
FELURI_TRECERE = FELURI_EROARE


def _jurnal(text):
	print("[HdsTraducereSubtitrari] %s" % faraSecrete(text))


def N_(text):
	"""marker for xgettext (--keyword=N_), no effect; text is translated upon use with _()"""
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


# short label of each service, same on TV and web pages (etichetaServiciu); "" = no label
_ETICHETA_CASA = N_("Fără limită, mai lent pe calculatoarele obișnuite")
ETICHETE = {
	"google_gratuit": N_("Serviciu neoficial, fără cheie"),
	"azure": N_("Recomandat pentru subtitrări zilnice"),
	"gemini": N_("Cel mai simplu de pornit, fără card; se poate opri dacă te uiți mult"),
	"libre": _ETICHETA_CASA,
	"openai": _ETICHETA_CASA,
	"deepl": u"",
	"nvidia": N_("Cont gratuit cu limită de cereri"),
	"groq": N_("Pentru utilizare ocazională, ca rezervă"),
	"cloudflare": N_("Gratuit; ajunge pentru câteva filme pe zi"),
	"google": u"",
	"propriu": u"",
	"receptor": N_("Fără internet și fără cheie; acum pentru subtitrări în engleză"),
}
if SERVICIU_LOCAL not in SERVICII:
	ETICHETE.pop(SERVICIU_LOCAL)


# ------------------------------------------------------------------ limbile

# target languages: ISO 639-1 code and English name (msgid already translated in po for menu languages; others are
# new texts); English name also works in the request to language models
try:
	from Components.HdsLimbiTraducere import LIMBI_TINTA
except ImportError:
	from HdsLimbiTraducere import LIMBI_TINTA
NUME_ENGLEZ = dict(LIMBI_TINTA)

# 3-letter track codes (ISO 639-2 T and B) -> 639-1
_DIN_TREI = {
	"ron": "ro", "rum": "ro", "mol": "ro", "eng": "en", "deu": "de", "ger": "de", "fra": "fr", "fre": "fr",
	"ita": "it", "spa": "es", "por": "pt", "hun": "hu", "ces": "cs", "cze": "cs", "pol": "pl", "nld": "nl",
	"dut": "nl", "rus": "ru", "tur": "tr", "bul": "bg", "srp": "sr", "scc": "sr", "hrv": "hr", "scr": "hr",
	"slv": "sl", "slk": "sk", "slo": "sk", "ukr": "uk", "ell": "el", "gre": "el", "sqi": "sq", "alb": "sq",
	"mkd": "mk", "mac": "mk", "swe": "sv", "nor": "no", "nob": "no", "nno": "no", "dan": "da", "fin": "fi",
	"est": "et", "lav": "lv", "lit": "lt", "isl": "is", "ice": "is", "cat": "ca", "ara": "ar", "heb": "he",
	"fas": "fa", "per": "fa", "hin": "hi", "zho": "zh", "chi": "zh", "jpn": "ja", "kor": "ko", "vie": "vi",
	"ind": "id", "tha": "th",
}


def cod2(limba):
	"""ISO 639-1 from a 2 or 3-letter code or "ro_RO"; "" if unknown"""
	if not limba:
		return ""
	l = str(limba).strip().lower().replace("-", "_").split("_")[0]
	if len(l) == 2:
		return l if l.isalpha() else ""
	return _DIN_TREI.get(l[:3], "")


def limbaMeniului():
	try:
		from Components.config import config
		return cod2(config.osd.language.value) or "en"
	except Exception:
		return "en"


def numeLimba(cod):
	"""language name, translated ("German")"""
	n = NUME_ENGLEZ.get(cod)
	return _t(n) if n else cod


# codes required by each service, where they differ from ISO 639-1
_COD_AZURE = {"zh": "zh-Hans", "no": "nb", "sr": "sr-Latn"}
_COD_GOOGLE = {"zh": "zh-CN"}
_COD_DEEPL_TINTA = {"en": "EN-GB", "pt": "PT-PT", "zh": "ZH-HANS", "no": "NB"}
_COD_DEEPL_SURSA = {"no": "NB"}
_COD_LIBRE = {"no": "nb", "zh": "zh-Hans"}


# ------------------------------------------------------------------ settings

def _urmaresteModel(element, serviciu):
	"""ConfigText assignments are silent. React only to a new saved value, never to typing or cancellation."""
	ultimul = element.value.strip()

	def salvat(e):
		nonlocal ultimul
		model = e.value.strip()
		if model == ultimul or e.isChanged():
			return
		ultimul = model
		if _URMARIT[0]:
			_laSchimbare(e, serviciu)
		elif _INSTANTA[0] is not None:
			_INSTANTA[0].setariSchimbate(serviciu)

	element.callNotifiersOnSaveAndCancel = True
	element.addNotifier(salvat, initial_call=False)


def initConfig():
	"""config.hds_traducere (created once)"""
	from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigSelection, ConfigText
	try:
		s = config.hds_traducere
		if hasattr(s, "pornit"):
			try:
				s.hds_fara_cheie
			except (KeyError, AttributeError):
				s.hds_fara_cheie = ConfigYesNo(default=False)
			return s
	except (KeyError, AttributeError):
		pass
	config.hds_traducere = ConfigSubsection()
	s = config.hds_traducere
	s.pornit = ConfigYesNo(default=False)
	s.migrare_microsoft = ConfigYesNo(default=False)
	s.hds_fara_cheie = ConfigYesNo(default=False)
	s.migrare_rezerve_google = ConfigYesNo(default=False)
	s.serviciu = ConfigSelection(default=SERVICIU_IMPLICIT, choices=[(c, numeServiciu(c, traducere=False)) for c in SERVICII])
	# written even when equal to the factory value (which changed at 0.1.9): any save() writes the line
	s.serviciu.save_forced = True
	s.limba = ConfigSelection(default="meniu", choices=[("meniu", _t(N_("Limba meniului")))] +
		[(c, _t(n)) for c, n in LIMBI_TINTA])
	s.afisare = ConfigSelection(default="inlocuieste", choices=[("inlocuieste", _t(N_("În locul originalului"))),
		("sub", _t(N_("Sub original")))])
	s.tarziu = ConfigSelection(default="inlocuieste", choices=[("inlocuieste", _t(N_("Se pune când vine"))),
		("sare", _t(N_("Rămâne originalul")))])
	# "Reading time": minimum duration for a translated subtitle, based on its length (TIMP_CITIRE, core: setReadingTime)
	s.citire = ConfigSelection(default="normal", choices=[("normal", _t(N_("Obișnuit"))), ("lung", _t(N_("Mai lung"))),
		("foarte_lung", _t(N_("Cel mai lung")))])
	# PRP2112A (Eduard 21.12 10:17): live subtitles and those from speech, whole sentences 10-15 s later, or at once in pieces
	s.ritm = ConfigSelection(default="propozitii", choices=[("propozitii", _t(N_("Propoziții întregi (10-15 s întârziere)"))),
		("imediat", _t(N_("Imediat, pe măsură ce vin")))])
	# IAT2112A (Eduard 21.12 14:30): the picture of a live channel waits for its translation, or not; told once (sincron_spus)
	s.sincron = ConfigSelection(default="da", choices=[("da", _t(N_("Sincronizat (recomandat)"))), ("nu", _t(N_("Fără întârziere")))])
	s.sincron_spus = ConfigYesNo(default=False)
	s.dvb = ConfigYesNo(default=True)
	s.regiune = ConfigText(default="", fixed_size=False)
	s.adresa_libre = ConfigText(default="", fixed_size=False)
	s.adresa_openai = ConfigText(default="", fixed_size=False)
	s.model_gemini = ConfigText(default=MODEL_GEMINI_IMPLICIT, fixed_size=False)
	s.model_openai = ConfigText(default="", fixed_size=False)
	# Groq and Cloudflare Workers: model (follows factory value, like Gemini) and Cloudflare account ID
	s.model_nvidia = ConfigText(default=MODEL_NVIDIA_IMPLICIT, fixed_size=False)
	s.model_groq = ConfigText(default=MODEL_GROQ_IMPLICIT, fixed_size=False)
	s.model_cloudflare = ConfigText(default=MODEL_CLOUDFLARE_IMPLICIT, fixed_size=False)
	s.cont_cloudflare = ConfigText(default="", fixed_size=False)
	for serv in ("gemini", "openai", "groq", "nvidia", "cloudflare"):
		_urmaresteModel(getattr(s, "model_" + serv), serv)
	# custom address (propriu); header value is the custom service key from the encrypted file
	s.propriu_adresa = ConfigText(default="", fixed_size=False)
	s.propriu_metoda = ConfigSelection(default="GET", choices=[("GET", "GET"), ("POST", "POST")])
	s.propriu_corp = ConfigText(default="", fixed_size=False)
	s.propriu_tip_corp = ConfigSelection(default="json", choices=[("json", "JSON"), ("formular", _t(N_("Formular")))])
	s.propriu_antet = ConfigText(default="", fixed_size=False)
	s.propriu_raspuns = ConfigSelection(default="json", choices=[("json", "JSON"), ("text", _t(N_("Text simplu")))])
	s.propriu_cale = ConfigText(default="", fixed_size=False)
	# reserve services, in order: comma-separated codes, excluding the main one (rezerve(), puneRezerve())
	s.rezerve = ConfigText(default=REZERVE_IMPLICITE, fixed_size=False)
	s.rezerve.save_forced = True
	# "Translate EPG": show titles and descriptions on screen, via the same services (Components/HdsTraducereEpg.py)
	s.citire_nvidia = ConfigYesNo(default=False)
	s.epg = ConfigYesNo(default=False)
	s.epg_lista = ConfigYesNo(default=False)
	# "Translate bottom bar": only now/next show titles on the bottom bar (same path as "Translate EPG", small
	# quota); works only with translation enabled, so factory default Yes (nothing starts without translation)
	s.bara = ConfigYesNo(default=True)
	# "Translate teletext" and "Translate HbbTV" (Components/HdsTraducereTexte.py), disabled by default: consume quota.
	# teletext_mod: lines translated directly in the page or original page with translation in a panel
	s.teletext = ConfigYesNo(default=False)
	s.teletext_mod = ConfigSelection(default="pagina", choices=[("pagina", _t(N_("În pagină"))),
		("panou", _t(N_("Într-un panou")))])
	s.hbbtv = ConfigYesNo(default=False)
	# SUB0512A: result of the translation speed test on the receiver ("sign=seconds", Components/HdsTraducereLocala)
	s.local_proba = ConfigText(default="", fixed_size=False)
	# names from the Service selection with where each works (reset on address change and screen)
	puneEticheteleServiciilor(s)
	if s.serviciu.saved_value is None:
		mutaServiciulVechi(s)
	else:
		_corecteazaRezervele(s)
	return s


SERVICIU_VECHI = "gemini"     # factory service until 0.1.8 (not written to settings when user hasn't changed it)
# first build where SERVICIU_IMPLICIT (azure) is the factory default: anyone who saw "What's new" from then on and
# doesn't have the service line in settings chose azure or left it as is (value equal to factory is not written)
BUILD_AZURE_DIN_FABRICA = "0019"
_vazuta_la_pornire = []        # "What's new" build seen, read once (before its screen changes it)


def _vazutaLaPornire():
	if not _vazuta_la_pornire:
		try:
			from Components import HdsJurnalVersiuni
			_vazuta_la_pornire.append(HdsJurnalVersiuni.ultima_vazuta() or "")
		except Exception:
			_vazuta_la_pornire.append("")
	return _vazuta_la_pornire[0]


def _vazutaDeLaAzure(vazuta):
	"""True when the seen build is of a version from BUILD_AZURE_DIN_FABRICA onwards. A 19-digit build (a part of
	the version has two digits, 0.3.10: type, then each part in two digits) is compared by type and version,
	not as a string (its beginning, 0000, would seem smaller than 0019)."""
	if len(vazuta) == 19 and vazuta.isdigit() and vazuta.isascii():
		parti = (int(vazuta[0]), int(vazuta[1:3]), int(vazuta[3:5]), int(vazuta[5:7]))
		return parti >= tuple(int(c) for c in BUILD_AZURE_DIN_FABRICA)
	return vazuta[:len(BUILD_AZURE_DIN_FABRICA)] >= BUILD_AZURE_DIN_FABRICA


def mutaServiciulVechi(s, cheile=None, vazuta=None):
	"""Settings without the service line = user never chose it, so until 0.1.8 they used SERVICIU_VECHI (the factory
	default then, which wasn't written). With their saved key and without the current factory service key, the
	service remains the old one (explicitly written), so the update doesn't stop translation. -> True if moved.
	Only for settings from 0.1.8 or older: anyone who saw "What's new" of a version from BUILD_AZURE_DIN_FABRICA
	onwards (seen, implicitly the one remembered at first call) has azure chosen or left, and their choice
	doesn't change (without azure key, the first complete reserve works, same as before). Without
	configfile.save(): the line reaches settings at the next save; until then the move repeats at startup, with
	the same result."""
	try:
		vazuta = _vazutaLaPornire() if vazuta is None else (vazuta or "")
		if _vazutaDeLaAzure(vazuta):
			return False
		cheile = cheile if cheile is not None else chei().citeste()
		if s.serviciu.value != SERVICIU_IMPLICIT or not cheile.get(SERVICIU_VECHI) or cheile.get(SERVICIU_IMPLICIT):
			return False
		s.serviciu.value = SERVICIU_VECHI
		s.serviciu.save()
		_corecteazaRezervele(s)
		_jurnal("serviciul ramane %s (ales in fabrica la versiunea veche, are cheia)" % SERVICIU_VECHI)
		return True
	except Exception as e:
		_jurnal("serviciul vechi: %s" % e.__class__.__name__)
		return False


def faraPrincipal(valoare, principal):
	"""Drop only the primary from a stored chain, preserving other entries in order."""
	return u",".join(c for c in valoare.split(u",") if c.strip() != principal)


def _corecteazaRezervele(s):
	# Repair older settings on the next normal save, without writing to disk during startup.
	lista = faraPrincipal(s.rezerve.value, s.serviciu.value)
	if lista != s.rezerve.value:
		s.rezerve.value = lista
		s.rezerve.save()


def rezerveValide(valoare, principal):
	"""list of reserve services (comma-separated text or list of codes) -> (list, error, bad code); error "" if
	good, otherwise "unknown", "duplicate" or "main" (main service not included in list)"""
	if isinstance(valoare, (list, tuple)):
		bucati = [str(v) for v in valoare]
	else:
		bucati = str(valoare or u"").split(u",")
	lista = []
	for b in bucati:
		c = b.strip()
		if not c:
			continue
		if c not in SERVICII:
			return [], "necunoscut", c
		if c in lista:
			return [], "dublura", c
		if c == principal:
			return [], "principal", c
		lista.append(c)
	return lista, "", u""


def _rezervaGoogleImplicita(serviciu, adresa):
	"""Keep local translation local and avoid retrying the same provider under another name."""
	return (serviciu != SERVICIU_LOCAL and adresa != GOOGLE_FARA_CHEIE
		and not (serviciu in CU_ADRESA and adresaInCasa(adresa)))


def rezerve(s=None):
	"""reserve services from settings, clean: only known codes, no main, no duplicates, in order"""
	s = s or initConfig()
	principal = s.serviciu.value
	lista = []
	for b in (s.rezerve.value or u"").split(u","):
		c = b.strip()
		if c in SERVICII and c != principal and c not in lista:
			if c == "google_gratuit" and s.rezerve.value == REZERVE_IMPLICITE and not _rezervaGoogleImplicita(
					principal, adresaServiciului(principal, s)):
				continue
			lista.append(c)
	return lista


def puneRezerve(valoare, s=None):
	"""writes the list of reserve services, verified (does not save settings file) -> (True/False, message)"""
	s = s or initConfig()
	lista, eroare, rau = rezerveValide(valoare, s.serviciu.value)
	if eroare:
		return False, _t("Lista serviciilor de rezervă nu e bună (un serviciu necunoscut, unul de două ori sau chiar cel "
			"principal). Nu s-a schimbat nimic.")
	s.rezerve.value = u",".join(lista)
	return True, u""


def serviciiGata(s=None, cheile=None, legaturi=None):
	"""Services, except the main one, with complete fields (ceLipseste empty: key set for those requiring key,
	address for home servers), proposed as "Make primary". Groq remains available manually and as fallback."""
	s = s or initConfig()
	cheile = cheile if cheile is not None else chei().citeste()
	legaturi = legaturi if legaturi is not None else chei().legaturi()
	return [c for c in SERVICII if c not in (s.serviciu.value, "groq") and
		not ceLipseste(configuratia(s, cheile, serviciu=c, legaturi=legaturi))]


def punePrincipal(serviciu, s=None):
	""""Make main": `serviciu` becomes the main service and leaves reserves, and the former main enters reserves
	first; only a service with complete fields. Does not save the settings file (like puneRezerve). ->
	(True/False, message for user)"""
	s = s or initConfig()
	if serviciu not in SERVICII:
		return False, _t("Serviciu necunoscut.") + u" " + _t("Nu s-a schimbat nimic.")
	vechi = s.serviciu.value
	if serviciu == vechi:
		return True, _t("%s e deja serviciul principal.") % numeServiciu(serviciu)
	lipsa = textCeLipseste(configuratia(s, serviciu=serviciu))
	if lipsa:
		return False, lipsa + u" " + _t("Nu s-a schimbat nimic.")
	# current list (excluding main) is taken before change: rezerve() removes the main service
	lista = [vechi] + [c for c in rezerve(s) if c != serviciu]
	s.serviciu.value = serviciu
	s.rezerve.value = u",".join(lista)
	_jurnal("serviciul principal: %s (inainte %s)" % (serviciu, vechi))
	return True, _t("%s e acum serviciul principal; %s e primul la rezerve.") % (numeServiciu(serviciu),
		numeServiciu(vechi))


def numeServiciu(serviciu, traducere=True, adresa=None):
	if serviciu == "grok":
		return "Grok (xAI)"
	if serviciu == "openai":
		if adresa is None:
			try:
				from Components.config import config
				adresa = config.hds_traducere.adresa_openai.value
			except (ImportError, AttributeError, KeyError):
				adresa = ""
		from urllib.parse import urlsplit
		try:
			u = urlsplit(adresa or "")
			if u.scheme == "https" and u.hostname == "api.x.ai" and not u.username and not u.password and u.port in (None, 443):
				return "Grok (xAI)"
		except ValueError:
			pass
	nume = {
		"google_gratuit": N_("Google fără cheie"),
		"microsoft": "Microsoft Translator",
		"azure": "Azure Translator",
		"google": "Google Cloud Translation",
		"deepl": "DeepL API",
		"libre": "LibreTranslate",
		"hds": "HD Satelit",
		"gemini": "Gemini",
		"groq": "Groq", "nvidia": "NVIDIA",
		"cloudflare": "Cloudflare Workers",
		"openai": N_("Server compatibil OpenAI (de ex. Ollama)"),
		"propriu": N_("Adresă proprie"),
		"receptor": N_("Pe receptor"),
	}.get(serviciu, serviciu)
	return _t(nume) if traducere and serviciu in ("openai", "propriu", "receptor", "google_gratuit") else nume


# WHERE EACH SERVICE WORKS, in parentheses after the name in all lists (TV, web, step-by-step configuration): Azure,
# Gemini, DeepL, Google Cloud always on internet; LibreTranslate, OpenAI compatible and custom address based
# on set address: in home network (same rule as http://, adresaInCasa; and receiver's own address) = local,
# otherwise on internet; without address yet, both
LOC_INTERNET, LOC_CASA, LOC_NESTIUT, LOC_RECEPTOR = "internet", "local", "", "receptor"
ETICHETE_LOC = {LOC_INTERNET: N_("pe internet"), LOC_CASA: N_("local"), LOC_NESTIUT: N_("local sau pe internet"),
	LOC_RECEPTOR: N_("fără internet")}


def locServiciu(serviciu, s=None, adresa=None):
	"""LOC_INTERNET, LOC_CASA or LOC_NESTIUT (service with address, without address or with one that cannot be read);
	LOC_RECEPTOR for translation on receiver"""
	if serviciu == SERVICIU_LOCAL:
		return LOC_RECEPTOR
	if serviciu not in CU_ADRESA:
		return LOC_INTERNET
	if adresa is None:
		adresa = adresaServiciului(serviciu, s)
	clasa = clasaAdresa(adresa) if adresa else None
	if clasa is None:
		return LOC_NESTIUT
	return LOC_INTERNET if clasa == INTERNET else LOC_CASA


def etichetaLoc(serviciu, s=None, adresa=None):
	"""translated label: on internet, local, or local or on internet (without address)"""
	return _t(ETICHETE_LOC[locServiciu(serviciu, s, adresa)])


def numeCuLoc(serviciu, s=None, adresa=None, scurt=False):
	"""service name (translated) with where it works, in parentheses, e.g., LibreTranslate (local); short = without
	the part (e.g., Ollama) from the OpenAI compatible server name"""
	nume = numeServiciu(serviciu, adresa=adresaServiciului(serviciu, s) if adresa is None else adresa)
	if scurt and nume != "Grok (xAI)":
		nume = nume.split(u" (")[0]
	return u"%s (%s)" % (nume, etichetaLoc(serviciu, s, adresa))


def puneEticheteleServiciilor(s=None):
	"""Service selection (ConfigSelection, TV) with where each works, based on current addresses; value and
	line in settings remain (no changed(), so no notifications). -> True if something changed"""
	try:
		s = s or initConfig()
		el = s.serviciu
		nume = [(c, numeCuLoc(c, s)) for c in SERVICII]
		if all(el.description[c] == n for c, n in nume):
			return False
		el.setChoices(nume, default=SERVICIU_IMPLICIT)
		el._descr = None			# text of current value is taken again from selections
		return True
	except Exception as e:
		_jurnal("etichetele serviciilor: %s" % e.__class__.__name__)
		return False


def etichetaServiciu(serviciu):
	"""short service label, translated ("Recommended for daily subtitles"), or "" """
	e = ETICHETE.get(serviciu)
	return _t(e) if e else u""


def textNetradus():
	"""small sign placed by the core in front of a subtitle that could not be translated (setTranslationMark)"""
	return _t(N_("(netradus)"))


def timpCitire(s=None):
	"""(base ms, ms per sign, min ms, max ms) for "Reading time" setting (core: setReadingTime)"""
	try:
		s = s or initConfig()
		return TIMP_CITIRE.get(s.citire.value, TIMP_CITIRE["normal"])
	except Exception:
		return TIMP_CITIRE["normal"]


def pragLent(serviciu):
	"""after how long a translated page is "too late" (message _spuneDacaELent): on receiver ~2 s are the known cost of
	translation without internet (stated in service text), so there the threshold is that of HdsTraducereLocala"""
	if serviciu == SERVICIU_LOCAL and _Local is not None:
		return _Local.INTARZIERE_LENTA_MS
	return INTARZIERE_LENTA_MS


def limbaTinta(s=None):
	s = s or initConfig()
	v = s.limba.value
	return limbaMeniului() if v == "meniu" else v


# Reserve "HD Satelit without key" (Components/HdsTraducereFaraCheie.py): its server is stopped and responds 503. The
# chain no longer calls it, its line is hidden on screen and in web, and the user's hds_fara_cheie setting remains saved, just
# ignored (with True here everything returns as it was).
SERVER_FARA_CHEIE = False


# TRS1912A (Eduard 19.12 20:06): after the user's own chain (main, then reserves in the order chosen), every other
# service the user set up (a key, or the address of a server) is tried too, in this order, before the chain gives up.
# Services that need nothing set up (google_gratuit, microsoft, on receiver) are never added on their own.
FARA_CHEIE = ("google_gratuit", "microsoft")
ORDINE_AUTOMATA = ("gemini", "nvidia", "openai", "azure", "deepl", "google", "groq", "cloudflare", "libre", "propriu")


def serviciiAutomate(s, rez, cheile, legaturi, candidati=False):
	"""configurations of the services set up by the user but missing from the chain `rez`: complete ones only, or with
	candidati=True all those that need a key or an address (the caller fills the keys later and skips incomplete ones)"""
	if rez and rez[0]["serviciu"] == SERVICIU_LOCAL:
		return []		# translation on the receiver stays on the receiver (its privacy text says so)
	avute = set(c["serviciu"] for c in rez)
	adaugate = []
	for serv in ORDINE_AUTOMATA:
		if serv in avute or serv not in SERVICII:
			continue
		cfg = configuratia(s, cheile, serviciu=serv, legaturi=legaturi)
		if candidati:
			# the key is not known here (and the key store may be busy): keep it if only the key is missing
			# (address/model/account set or not needed); the caller fills the keys and checks again
			cfg.pop("chei_in_curs", None)
			if any(x != "cheie" for x in ceLipseste(cfg)):
				continue
		elif ceLipseste(cfg):
			continue
		cfg["automat"] = True
		adaugate.append(cfg)
	return adaugate


def lantul(s=None, cheile=None, legaturi=None, candidati=False):
	"""service configurations in order of attempt: main, then reserves (and those with missing fields: whoever uses
	the chain skips them), then the other services the user set up (serviciiAutomate; candidati: see there); reserve
	without key only with SERVER_FARA_CHEIE"""
	s = s or initConfig()
	cheile = cheile if cheile is not None else chei().citeste()
	legaturi = legaturi if legaturi is not None else chei().legaturi()
	rez = [configuratia(s, cheile, legaturi=legaturi)] + [configuratia(s, cheile, serviciu=c, legaturi=legaturi)
		for c in rezerve(s)]
	try:
		# what the user set up goes before the services without a key that end the list
		n = len(rez)
		while n > 1 and rez[n - 1]["serviciu"] in FARA_CHEIE:
			n -= 1
		rez[n:n] = serviciiAutomate(s, rez, cheile, legaturi, candidati)
	except Exception as e:
		_jurnal("servicii automate: %s" % e)
	if SERVER_FARA_CHEIE and _valoareSetare(s, "hds_fara_cheie", False):
		from Components.HdsTraducereFaraCheie import configuratie
		rez.append(configuratie(limbaTinta(s)))
	return rez


def adresaServiciului(serviciu, s=None):
	"""address from settings of a service with address (CU_ADRESA), or "" """
	s = s or initConfig()
	try:
		v = {"libre": s.adresa_libre, "openai": s.adresa_openai, "propriu": s.propriu_adresa}[serviciu].value
	except (KeyError, AttributeError):
		return u""
	return (v or u"").strip()


def _valoareSetare(s, camp, implicit=u""):
	"""value of a setting that may be missing (ConfigSubsection raises KeyError, not AttributeError)"""
	try:
		return getattr(s, camp).value
	except (KeyError, AttributeError):
		return implicit


def contCloudflareBun(cont):
	"""Cloudflare account ID: 32 hex chars (from panel, at Account ID)"""
	return bool(_CONT_CLOUDFLARE.match((cont or u"").strip().lower()))


def configuratia(s=None, cheile=None, serviciu=None, legaturi=None):
	"""everything a request needs (without references to config): service, key, region, address, model, target; for the
	chosen service or for `serviciu` (a reserve), with its fields. For services with an address (CU_ADRESA), the key enters
	only if it is linked to the current address host (cheiePentru); otherwise cheie_oprita says why ("other", "http")."""
	s = s or initConfig()
	serv = serviciu or s.serviciu.value
	cheile = cheile if cheile is not None else chei().citeste()
	legaturi = legaturi if legaturi is not None else chei().legaturi()
	adresa = adresaServiciului(serv, s) if serv in CU_ADRESA else u""
	model = {"gemini": s.model_gemini.value, "openai": s.model_openai.value, "groq": _valoareSetare(s, "model_groq"),
		"nvidia": _valoareSetare(s, "model_nvidia"), "cloudflare": _valoareSetare(s, "model_cloudflare")}.get(serv, "")
	cheie, oprita = cheiePentru(serv, adresa, cheile, legaturi)
	cfg = {
		"serviciu": serv,
		"cheie": cheie,
		"cheie_oprita": oprita,
		"regiune": (s.regiune.value or "").strip() if serv == "azure" else "",
		"adresa": adresa,
		"model": (model or "").strip(),
		"tinta": limbaTinta(s),
	}
	if getattr(cheile, "in_lucru", False) or (_CHEI[0] is not None and getattr(_CHEI[0], "inCurs", lambda: False)()):
		cfg["chei_in_curs"] = True
	if serv == "cloudflare":
		cfg["cont"] = (_valoareSetare(s, "cont_cloudflare") or u"").strip().lower()
	if serv == "propriu":
		cfg.update({
			"metoda": s.propriu_metoda.value,
			"corp": curataCorp(s.propriu_corp.value),
			"tip_corp": s.propriu_tip_corp.value,
			"antet": (s.propriu_antet.value or "").strip(),
			"raspuns": s.propriu_raspuns.value,
			"cale": (s.propriu_cale.value or "").strip(),
		})
	return cfg


def cereProbaSalvare(veche, noua):
	"""A changed model or server is verified before replacing the saved configuration."""
	if noua.get("serviciu") not in ("gemini", "openai", "libre", "groq", "nvidia", "cloudflare"):
		return False
	return any(noua.get(c) != veche.get(c) for c in ("model", "adresa", "cont")) or (
		noua.get("serviciu") != veche.get("serviciu") and bool(noua.get("model") or noua.get("adresa")))


def ceLipseste(cfg=None):
	"""empty mandatory fields of the chosen service: list from key/address/model (and wrong address); for custom
	and propriu_text (missing {text}), propriu_http (http outside home), propriu_corp, propriu_antet, path"""
	cfg = cfg or configuratia()
	if cfg.get("chei_in_curs"):
		return ["chei_in_curs"]
	if cfg["serviciu"] == SERVICIU_LOCAL:
		return _lipsaLocal(cfg)
	lipsa = []
	for camp in CERE.get(cfg["serviciu"], ()):
		if not cfg.get(camp):
			lipsa.append(camp)
	if cfg["serviciu"] == "propriu":
		return lipsa + motivePropriu(cfg)
	if cfg["serviciu"] == "cloudflare" and cfg.get("cont") and not contCloudflareBun(cfg["cont"]):
		lipsa.append("cont_gresit")
	if cfg.get("adresa") and "adresa" in CERE.get(cfg["serviciu"], ()):
		if not adresaBuna(cfg["adresa"]):
			lipsa.append("adresa_gresita")
		elif clasaAdresa(cfg["adresa"]) == RECEPTOR:
			lipsa.append("adresa_receptor")
	return lipsa


def poateFaraCheie(s=None):
	"""True while one press of "Google without a key" has something to give: Google is not in the chain, or translation is off and
	no service of the user is set up. Never next to a service chosen so that the text stays in the house."""
	s = s or initConfig()
	principal = s.serviciu.value
	if "google_gratuit" not in [principal] + rezerve(s):
		return _rezervaGoogleImplicita(principal, adresaServiciului(principal, s))
	return not s.pornit.value and not _areServiciulLui(lantul(s))


def _areServiciulLui(lant):
	"""a service of the chain has its key or its address from the user (or its key is still being read)"""
	return any(c.get("chei_in_curs") or (c["serviciu"] not in FARA_CHEIE and not ceLipseste(c)) for c in lant)


def _googlePrincipal(s):
	"""Google without a key first, Microsoft without a key last, for its limits; False when nothing was changed"""
	if not punePrincipal("google_gratuit", s)[0]:
		return False
	s.rezerve.value = u",".join([c for c in rezerve(s) if c != "microsoft"] + ["microsoft"])
	return True


def pornesteFaraCheie(s=None, cheile=None, legaturi=None):
	"""the one press: translation on, with Google without a key; a service of the user stays before it. The settings are not saved here."""
	s = s or initConfig()
	if _areServiciulLui(lantul(s, cheile, legaturi)):
		lista = rezerve(s)
		if "google_gratuit" not in [s.serviciu.value] + lista:
			s.rezerve.value = u",".join(lista + ["google_gratuit"])
	else:
		_googlePrincipal(s)
	s.pornit.value = True


def textFaraCheie(s=None):
	"""(the name of the press, what it does and its limits), for the receiver and for the web page"""
	s = s or initConfig()
	text = _t("Serviciul este neoficial. Google poate limita accesul.") + u" " + _t(
		"Receptorul trimite la Google doar textul subtitrărilor, fără imagine și fără sunet.")
	if _areServiciulLui(lantul(s)):
		text += u" " + _t("Dacă celelalte servicii nu pot traduce, receptorul trimite textul la Google. Poți scoate Google fără cheie din lista rezervelor.")
	return _t("Pornește %s") % numeServiciu("google_gratuit"), text


def _localAles():
	"""user chose translation on receiver (main service or a reserve): only then is the model brought"""
	try:
		s = initConfig()
		return s.serviciu.value == SERVICIU_LOCAL or SERVICIU_LOCAL in rezerve(s)
	except Exception:
		return False


def _lipsaLocal(cfg):
	"""what the local service is missing; program, model and test are requested only from the enigma2 thread (installer
	starts an eTimer), i.e., from the page chain and screens, never from request threads"""
	if _Local is None:
		return [u"receptor_nepotrivit"]
	pe_fir_principal = threading.current_thread() is threading.main_thread()
	return _Local.ceLipseste(cfg.get("tinta") or u"", porneste=pe_fir_principal and _localAles())


def adresaBuna(adresa):
	try:
		p = urlsplit(adresa)
		return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password
	except Exception:
		return False


# ------------------------------------------------------------------ addresses: home network and the receiver itself
#
# The translation server cannot be the receiver itself: on its addresses (127.0.0.0/8, ::1, 0.0.0.0, network card IPs,
# names leading to them) other services listen (8001, access module, web interface), and the response of a request
# arrives in the probe and in web messages. Likewise link addresses (169.254.0.0/16, fe80::/10) and multicast ones.
# Two
# checks: at save
#   (clasaAdresa, no DNS): IPs written in any form received by inet_aton from glibc (decimal 2130706433, octal 0177.1,
#     hexadecimal 0x7f000001, 127.1), IPv6 (and IPv4 mapped ::ffff:127.0.0.1), receiver name; at connection
#   (verificaConexiunea, on the just-bound socket, before any byte of the request leaves): real address of the other
#     end, after DNS, so also a name that resolves to the receiver; plus http:// (unencrypted) only to the home
#     network (10/8, 172.16/12, 192.168/16, fc00::/7; 100.64/10 is internet, like with CGNAT).
# Redirects are not followed (_FaraRedirectionari), and environment proxies are not used (ProxyHandler empty).

RECEPTOR, CASA, INTERNET = "receptor", "casa", "internet"
_SUFIXE_CASA = (".local", ".lan", ".home", ".internal", ".home.arpa")
_NUME_RECEPTOR = frozenset(("localhost", "localhost.localdomain", "localhost6", "localhost6.localdomain6",
	"ip6-localhost", "ip6-loopback"))
_NUMAR_IPV4 = re.compile(r"^(0x[0-9a-f]*|[0-9]+)(\.(0x[0-9a-f]*|[0-9]+)){0,3}$")
_LIMITE_IPV4 = {1: (0xffffffff,), 2: (0xff, 0xffffff), 3: (0xff, 0xff, 0xffff), 4: (0xff, 0xff, 0xff, 0xff)}
PROPRII_S = 30.0              # receiver addresses are re-read after this (they change, e.g., DHCP after flash)
_PROPRII = [None, 0.0]
# pairs (ip, port) received even if they are the receiver's; empty in image (used by PC tests, with
# fake servers listening on 127.0.0.1)
PERMISE_PROBE = set()


def _ipv4Numeric(text):
	"""an IPv4 written like inet_aton in glibc: 1-4 parts, each decimal, octal (0 in front) or hexadecimal (0x), the
	last fills remaining bytes -> 4 bytes, or None"""
	if not _NUMAR_IPV4.match(text):
		return None
	parti = []
	for p in text.split("."):
		try:
			if p.startswith("0x"):
				parti.append(int(p[2:] or "0", 16))
			elif len(p) > 1 and p.startswith("0"):
				parti.append(int(p, 8))
			else:
				parti.append(int(p))
		except ValueError:
			return None
	if any(v > l for v, l in zip(parti, _LIMITE_IPV4[len(parti)])):
		return None
	valoare = parti[-1]
	for i, v in enumerate(parti[:-1]):
		valoare |= v << (8 * (3 - i))
	return bytes(bytearray(((valoare >> 24) & 255, (valoare >> 16) & 255, (valoare >> 8) & 255, valoare & 255)))


def octetiIp(gazda):
	"""IP from a host (no brackets; %eth0 zone removed) -> 4 or 16 bytes (IPv4 mapped to IPv6 -> the
	4 IPv4 bytes), or None for a name"""
	g = (gazda or "").strip().lower().rstrip(".")
	if g.startswith("[") and g.endswith("]"):
		g = g[1:-1]
	if ":" in g:
		try:
			b = socket.inet_pton(socket.AF_INET6, g.split("%", 1)[0])
		except (socket.error, ValueError, OSError):
			return None
		if b[:12] == b"\0" * 10 + b"\xff\xff":
			return b[12:]
		return b
	return _ipv4Numeric(g)


def textIp(octeti):
	try:
		return socket.inet_ntop(socket.AF_INET if len(octeti) == 4 else socket.AF_INET6, octeti)
	except (socket.error, ValueError, OSError):
		return u""


def _citesteProprii(fib, inet6):
	"""files in /proc are ASCII; on Python 2.7 (old tests) open has no encoding=: TypeError = empty set"""
	gasite = set()
	try:
		with open(fib, "r", encoding="ascii", errors="replace") as f:
			ultim = None
			for rand in f:
				r = rand.strip()
				if r.startswith("|-- "):
					ultim = r[4:].strip()
				elif ultim and r.startswith("/32 host LOCAL"):
					b = _ipv4Numeric(ultim)
					if b:
						gasite.add(b)
	except (IOError, OSError, TypeError):
		pass
	if not gasite and fib == "/proc/net/fib_trie":
		from Components.HdsStareRetea import _local_ipv4
		for ip in _local_ipv4():
			b = _ipv4Numeric(ip)
			if b:
				gasite.add(b)
	try:
		with open(inet6, "r", encoding="ascii", errors="replace") as f:
			for rand in f:
				h = (rand.split() or [""])[0]
				if len(h) == 32:
					try:
						gasite.add(bytes(bytearray.fromhex(h)))
					except ValueError:
						pass
	except (IOError, OSError, TypeError):
		pass
	return gasite


def ipuriProprii(fib="/proc/net/fib_trie", inet6="/proc/net/if_inet6"):
	"""receiver addresses (bytes): kernel local table (/proc/net/fib_trie, "/32 host LOCAL") and
	/proc/net/if_inet6; kept in PROPRII_S. Without these files (other system): empty set."""
	if fib != "/proc/net/fib_trie" or inet6 != "/proc/net/if_inet6":
		return _citesteProprii(fib, inet6)
	acum = time.monotonic()
	multime, cand = _PROPRII
	if multime is None or not (0 <= acum - cand < PROPRII_S):
		multime = _citesteProprii(fib, inet6)
		_PROPRII[:] = [multime, acum]
	return multime


def clasaIp(octeti, proprii=None):
	"""RECEPTOR (receiver itself, link-local and group addresses), CASA (home network) or INTERNET"""
	if octeti in (b"\x7f\x00\x00\x01", b"\x00" * 15 + b"\x01"):
		return CASA
	if octeti in (ipuriProprii() if proprii is None else proprii):
		return RECEPTOR
	b = bytearray(octeti)
	if len(b) == 4:
		if b[0] in (0, 127) or b[0] >= 224 or (b[0] == 169 and b[1] == 254):
			return RECEPTOR
		# 100.64.0.0/10 is not home: at CGNAT it is the provider's network, so http and a key would go through it (from
		# 0.2.1; until then it was CASA, like for virtual private networks); web portal also counts it as internet
		if b[0] == 10 or (b[0] == 172 and 16 <= b[1] <= 31) or (b[0] == 192 and b[1] == 168):
			return CASA
		return INTERNET
	if not any(b[:12]) or b[0] == 0xff or (b[0] == 0xfe and b[1] & 0xc0 == 0x80):
		return RECEPTOR		# ::, ::1 and ::a.b.c.d; group; link
	if b[0] & 0xfe == 0xfc:
		return CASA
	return INTERNET


def numeleReceptorului():
	"""name under which the receiver finds itself (/etc/hosts has 127.0.1.1 <hostname>)"""
	try:
		n = (socket.gethostname() or "").strip().lower().rstrip(".")
	except Exception:
		return ()
	if not n:
		return ()
	baza = n.split(".")[0]
	return tuple(set((n, baza) + tuple(baza + s for s in (".local", ".lan", ".home", ".localdomain"))))


def clasaGazda(gazda, port=None):
	"""Host class without DNS: loopback/localhost CASA; other IPs by clasaIp; hostname RECEPTOR; a name
	without dot or with home suffix (.local, .lan...) CASA; otherwise INTERNET."""
	b = octetiIp(gazda)
	if b is not None:
		if port is not None and (textIp(b), port) in PERMISE_PROBE:
			return CASA
		return clasaIp(b)
	g = (gazda or "").strip().lower().rstrip(".")
	if not g or ":" in g:
		return INTERNET
	if g in _NUME_RECEPTOR or g.endswith(".localhost"):
		return CASA
	if g in numeleReceptorului():
		return RECEPTOR
	if "." not in g or g.endswith(_SUFIXE_CASA):
		return CASA
	return INTERNET


def gazdaSiPort(adresa):
	"""(host, port, scheme) from an address (default port of scheme), or None"""
	try:
		p = urlsplit((adresa or u"").strip())
		gazda, schema = p.hostname, (p.scheme or "").lower()
		port = p.port or {"http": 80, "https": 443}.get(schema)
	except (ValueError, AttributeError):
		return None
	if not gazda:
		return None
	return gazda, port, schema


def clasaAdresa(adresa):
	"""RECEPTOR, CASA or INTERNET for address host (without DNS); None if address cannot be read"""
	g = gazdaSiPort(adresa)
	return clasaGazda(g[0], g[1]) if g else None


def origine(adresa):
	""""scheme://host:port" (lowercase, default port written) of an address, or "" """
	g = gazdaSiPort(adresa)
	if not g or g[2] not in ("http", "https"):
		return u""
	gazda = g[0].lower().rstrip(".")
	return u"%s://%s:%d" % (g[2], ("[%s]" % gazda) if ":" in gazda else gazda, g[1])


class AdresaOprita(OSError):
	"""connection refused by verificaConexiunea; reason RECEPTOR or INTERNET (http to internet)"""

	def __init__(self, motiv, ip=u""):
		OSError.__init__(self, motiv)
		self.motiv, self.ip = motiv, ip


def verificaConexiunea(sock, criptat):
	"""Socket just bound: loopback allows the configured local server. Other addresses are refused if the
	other end is the receiver itself (and when
	its address is the socket's local address) or a link-local or group address; without encryption (http) and if not
	in home network. Raises AdresaOprita."""
	try:
		pereche, local = sock.getpeername(), sock.getsockname()
	except (socket.error, OSError):
		raise AdresaOprita(RECEPTOR)
	b = octetiIp(pereche[0])
	if b is None:
		raise AdresaOprita(RECEPTOR)
	ip = textIp(b)
	if (ip, pereche[1]) in PERMISE_PROBE:
		return
	if b in (b"\x7f\x00\x00\x01", b"\x00" * 15 + b"\x01"):
		return
	clasa = RECEPTOR if b == octetiIp(local[0]) else clasaIp(b)
	if clasa == RECEPTOR:
		raise AdresaOprita(RECEPTOR, ip)
	if not criptat and clasa != CASA:
		raise AdresaOprita(INTERNET, ip)


def textAdresaOprita(motiv, gazda=u""):
	"""message for user when address is refused (on save or connection)"""
	if motiv == INTERNET:
		return _t("Adresa %s e pe internet, iar receptorul trimite pe http:// (necriptat) numai în rețeaua de acasă. "
			"Scrie adresa cu https://.") % (gazda or u"?")
	return _t("Adresa %s nu este o adresă de server de traducere. Pentru un server instalat pe receptor folosește "
		"127.0.0.1 sau localhost și portul lui; pentru alt server, scrie adresa calculatorului din casă sau din internet.") % (
		gazda or u"?")


_TEXT_CAMP = {
	"cheie": N_("cheia API"),
	"adresa": N_("adresa serverului"),
	"model": N_("modelul"),
	"cont": N_("ID-ul contului Cloudflare"),
	"cont_gresit": N_("un ID de cont Cloudflare bun (32 de litere și cifre, de la Account ID)"),
	"adresa_gresita": N_("o adresă bună (începe cu http:// sau https://)"),
	"adresa_receptor": N_("adresa serverului de traducere (127.0.0.1 sau localhost pentru un server instalat pe receptor)"),
	"propriu_text": N_("locul {text} în adresă (sau, la POST, în corp)"),
	"propriu_http": N_("o adresă https:// (http:// merge numai pentru un server din rețeaua de acasă)"),
	"propriu_corp": N_("un corp JSON bun (pune locurile între ghilimele, de exemplu \"q\": \"{text}\")"),
	"propriu_antet": N_("un nume de antet bun (litere, cifre și - _ ., de exemplu Authorization)"),
	"cale": N_("calea traducerii în răspunsul JSON (chei și numere despărțite prin punct, de exemplu translatedText)"),
}


# ------------------------------------------------------------------ own address: settings, template, path

_LOC = re.compile(r"\{(text|sursa|tinta)\}")
_NUME_ANTET = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}$")
# headers set by receiver or urllib: cannot be chosen
_ANTETE_OPRITE = frozenset(("host", "content-length", "content-type", "transfer-encoding", "connection"))


def curataCorp(text):
	"""template body as it is kept: no newlines and tabs (settings file has one line per setting; in
	JSON spaces between elements don't matter), no spaces at ends"""
	return re.sub(r"[ \t\r\n]+", u" ", text or u"").strip()


def numeAntetBun(nume):
	"""header name: only header name characters (RFC 9110), at most 64, not one set by receiver"""
	return bool(nume) and bool(_NUME_ANTET.match(nume)) and nume.lower() not in _ANTETE_OPRITE


def caleBuna(cale):
	"""path in JSON: keys and numbers separated by dots, no empty chunks, no spaces and control characters"""
	if not cale or len(cale) > MAX_CALE:
		return False
	return all(b and not any(c.isspace() or ord(c) < 32 for c in b) for b in cale.split(u"."))


def motivAdresaPropriu(adresa):
	"""template-address: "" if good, otherwise reason code: adresa_gresita (scheme, username and password, spaces,
	non-ASCII signs, places in host name), adresa_receptor (the receiver itself, clasaAdresa) or propriu_http (http
	outside home network)"""
	if not adresa or any(ord(c) <= 32 or ord(c) > 126 for c in adresa):
		return "adresa_gresita"
	try:
		p = urlsplit(adresa)
		bun = p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password and \
			"{" not in p.netloc and "}" not in p.netloc
		p.port		# an invalid port raises ValueError
	except Exception:
		return "adresa_gresita"
	if not bun:
		return "adresa_gresita"
	clasa = clasaAdresa(adresa)
	if clasa == RECEPTOR:
		return "adresa_receptor"
	if p.scheme == "http" and clasa != CASA:
		return "propriu_http"
	return ""


def textMotivAdresa(motiv, adresa=u""):
	"""message for a code from motivAdresaPropriu / ceLipseste (adresa_receptor, propriu_http, adresa_gresita)"""
	if motiv == "adresa_receptor" and adresa:
		return textAdresaOprita(RECEPTOR, _gazda(adresa))
	if motiv in _TEXT_CAMP:
		return _t(_TEXT_CAMP[motiv])
	return u""


def corpJsonBun(corp):
	"""JSON body, with placeholders filled, can be read as JSON"""
	try:
		json.loads(umpleSablon(corp, u"a\"b", u"en", u"ro", "json"))
		return True
	except ValueError:
		return False


def motivePropriu(cfg):
	"""what is wrong with the own address settings (besides empty address): list of codes from _TEXT_FIELD"""
	coduri = []
	adresa = cfg.get("adresa") or u""
	post = (cfg.get("metoda") or "GET") == "POST"
	corp = (cfg.get("corp") or u"") if post else u""
	if adresa:
		m = motivAdresaPropriu(adresa)
		if m:
			coduri.append(m)
		if u"{text}" not in adresa and u"{text}" not in corp:
			coduri.append("propriu_text")
	if corp and (cfg.get("tip_corp") or "json") == "json" and not corpJsonBun(corp):
		coduri.append("propriu_corp")
	if cfg.get("antet") and not numeAntetBun(cfg["antet"]):
		coduri.append("propriu_antet")
	if (cfg.get("raspuns") or "json") == "json" and not caleBuna(cfg.get("cale") or u""):
		coduri.append("cale")
	return coduri


def umpleSablon(sablon, text, sursa, tinta, fel="adresa"):
	"""placeholders {text}, {source} ("auto" when unknown), {target} replaced in a single pass (a placeholder
	written in the user text is not replaced again). type: address (URL-encoded, no unencoded characters left),
	json (escaped JSON string, no outer quotes), form (form-encoded)"""
	valori = {"text": text or u"", "sursa": sursa or u"auto", "tinta": tinta or u""}
	if fel == "json":
		def cod(v):
			return json.dumps(v, ensure_ascii=False)[1:-1]
	elif fel == "formular":
		def cod(v):
			return quote_plus(v, safe="")
	else:
		def cod(v):
			return quote(v, safe="")
	return _LOC.sub(lambda m: cod(valori[m.group(1)]), sablon or u"")


_NIMIC = object()


def _dinCale(obiect, bucati, iesire):
	if not bucati:
		if isinstance(obiect, str):
			iesire.append(obiect)
		elif isinstance(obiect, (int, float)) and not isinstance(obiect, bool):
			iesire.append(str(obiect))
		return
	b, rest = bucati[0], bucati[1:]
	if b == u"*":
		copii = list(obiect.values()) if isinstance(obiect, dict) else obiect if isinstance(obiect, list) else []
		for c in copii:
			_dinCale(c, rest, iesire)
		return
	urmator = _NIMIC
	if isinstance(obiect, dict):
		urmator = obiect.get(b, _NIMIC)
	elif isinstance(obiect, list) and b.isdigit():
		i = int(b)
		if i < len(obiect):
			urmator = obiect[i]
	if urmator is not _NIMIC:
		_dinCale(urmator, rest, iesire)


def caleJson(obiect, cale):
	"""text found at path in the JSON object (parts joined in order, no separator; numbers become text),
	or None if no text is found. Path: keys and indices separated by dots, "*" = all elements of an array
	or all values of an object (e.g., translatedText, data.translations.0.translatedText, 0.*.0)"""
	if not caleBuna(cale):
		return None
	iesire = []
	_dinCale(obiect, cale.split(u"."), iesire)
	return u"".join(iesire) if iesire else None


def faraSecrete(text, cheile=()):
	return text.decode("utf-8", "replace") if isinstance(text, bytes) else text


def _ascundeCheia(text, cheie):
	return faraSecrete(text, (cheie,))


def _curataEroare(eroare, cheile=()):
	"""Clear the error before entering the state or reaching the screen."""
	for camp in ("text", "cauza", "ce_faci", "detaliu"):
		if hasattr(eroare, camp):
			setattr(eroare, camp, faraSecrete(getattr(eroare, camp), cheile))
	eroare.args = (eroare.text,)
	return eroare


def inceputRaspuns(date, cheie=u""):
	"""first MAX_INCEPUT signs of the response body, for the message on TV and web (never for log):
	values kept in full, control characters removed, spaces tightened"""
	t = date.decode("utf-8", "replace") if isinstance(date, bytes) else str(date or u"")
	t = _ascundeCheia(t.lstrip(u"﻿"), cheie)
	t = u" ".join(u"".join(c if ord(c) >= 32 and not 127 <= ord(c) < 160 else u" " for c in t).split())
	return t[:MAX_INCEPUT] + (u"..." if len(t) > MAX_INCEPUT else u"")


def textCeLipseste(cfg=None):
	""""For DeepL API missing: API key." or "" """
	cfg = cfg or configuratia()
	if cfg.get("chei_in_curs"):
		return _textCitireChei()
	lipsa = ceLipseste(cfg)
	if not lipsa:
		return u""
	if cfg["serviciu"] == SERVICIU_LOCAL:
		return _Local.textCeLipseste(lipsa[0]) if _Local is not None else u""
	return _t("Pentru %s lipsește: %s.") % (numeServiciu(cfg["serviciu"]), u", ".join(_t(_TEXT_CAMP[c]) for c in lipsa))


def _surseDescarcarePregatite():
	"""True if downloading subtitles from the internet (Components/HdsSubtitrariInternet) has at least one source
	ready: OpenSubtitles application key provided by the image (/usr/share/hdsatelit/opensubtitles-aplicatie.key)
	or the key/account entered by the user. No network request; False on any error (missing module, account file)."""
	try:
		from Components.HdsSubtitrariInternet.lucru import lucrare
		return bool(lucrare().surseConfigurate())
	except Exception:
		return False


def textCeMaiPoate(s=None, cheile=None, legaturi=None, lant=None):
	"""Phrase next to the missing key message (SBR, 15.11.2026, lordjedy): when no service in the chain has the required fields,
	the user learns they can get ready-made subtitles in the chosen language, using the SUB key, from internet search. Only
	if a download source is ready (otherwise search would give another message about keys); "" otherwise. When the image
	receives the OpenSubtitles application key, the phrase appears alone, without other changes."""
	try:
		if lant is None:
			s = s or initConfig()
			lant = lantul(s, cheile, legaturi)
		if not lant:
			return u""
		if any(c.get("chei_in_curs") for c in lant):
			return u""
		if any(not ceLipseste(c) for c in lant):
			return u""
		if not _surseDescarcarePregatite():
			return u""
		return _t("Poți folosi și subtitrări gata făcute în %s: tasta SUB, apoi „Caută subtitrări pe internet”.") % \
			numeLimba(lant[0]["tinta"])
	except Exception:
		return u""


def mesajConfigurareLipsa(cfg, sfat=None):
	# A plain configuration can be formatted on the disk worker without ConfigElements.
	if cfg.get("chei_in_curs"):
		return _textCitireChei()
	mesaj = _t("Traducerea subtitrărilor nu merge încă. %s Completează în Meniu › Setări › Sunet și "
		"subtitrări › Traducerea subtitrărilor.") % textCeLipseste(cfg)
	sfat = textCeMaiPoate() if sfat is None else sfat
	return mesaj + u" " + sfat if sfat else mesaj


def textCeLipsesteCuSfat(cfg=None, s=None):
	"""textCeLipseste, followed by textCeMaiPoate when nothing in the chain works; for messages to the user (TV, web)"""
	cfg = cfg or configuratia(s)
	lipsa = textCeLipseste(cfg)
	if cfg.get("chei_in_curs"):
		return lipsa
	if not lipsa:
		return lipsa
	sfat = textCeMaiPoate(s)
	return (lipsa + u" " + sfat) if sfat else lipsa


# ------------------------------------------------------------------ keys (separate file, encrypted, 0600)

def _citesteText(cale):
	try:
		with open(cale, "r", encoding="utf-8") as f:
			return f.read(512).strip()
	except (OSError, IOError, TypeError):
		return ""


_MAC_NUL = ("", "00:00:00:00:00:00")
_TIPAR_CID = re.compile(r"^[0-9a-f]{32}$")


def macAparat(retea="/sys/class/net"):
	"""address of the wired network interface (eth0), otherwise the first interface (by name) with a non-zero address; "" if
	none. On Viper 4K (u57) eth0 is taken from the deviceinfo partition (addr_assign_type 0), which the flash does not
	write."""
	mac = _citesteText(os.path.join(retea, "eth0", "address")).lower()
	if mac not in _MAC_NUL:
		return mac
	try:
		nume = sorted(os.listdir(retea))
	except OSError:
		return ""
	for n in nume:
		if n != "lo":
			mac = _citesteText(os.path.join(retea, n, "address")).lower()
			if mac not in _MAC_NUL:
				return mac
	return ""


def cidMemorii(mmc="/sys/bus/mmc/devices"):
	"""CIDs of eMMC memories (type MMC; SD and SDIO cards are excluded, so a removed card does not change
	identity), sorted (numbering order does not matter) and joined with a comma -> (text, complete). Without MMC bus
	(receiver without eMMC, PC, emulator): ("", True). complete=False when the bus cannot be read or an MMC memory
	has its type or CID unread: then keys are not written and the file is not moved."""
	try:
		nume = sorted(os.listdir(mmc))
	except OSError as e:
		return u"", getattr(e, "errno", None) == errno.ENOENT
	cid = []
	for n in nume:
		tip = _citesteText(os.path.join(mmc, n, "type"))
		if not tip:
			return u"", False
		if tip != "MMC":
			continue
		c = _citesteText(os.path.join(mmc, n, "cid")).lower()
		if not _TIPAR_CID.match(c):
			return u"", False
		cid.append(c)
	return u",".join(sorted(cid)), True


def identitateAparat(retea="/sys/class/net", mmc="/sys/bus/mmc/devices"):
	"""v2 envelope identity, only from what remains after flash: network interface address and eMMC memory CIDs;
	"" when incomplete (no address, or an unread eMMC memory)"""
	mac = macAparat(retea)
	cid, complet = cidMemorii(mmc)
	if not mac or not complet:
		return ""
	return "v2|%s|%s" % (mac, cid)


def identitateVeche(retea="/sys/class/net", masina="/etc/machine-id"):
	"""v1 envelope identity (until 0.1.9), unchanged: interface address (eth0, otherwise first interface with address)
	and /etc/machine-id, which dbus regenerates on the first boot after flash"""
	mac = _citesteText(os.path.join(retea, "eth0", "address"))
	if not mac:
		try:
			for n in sorted(os.listdir(retea)):
				if n != "lo":
					mac = _citesteText(os.path.join(retea, n, "address"))
					if mac and mac != "00:00:00:00:00:00":
						break
		except OSError:
			mac = ""
	return "%s|%s" % (mac.lower(), _citesteText(masina))


def _identitateCompleta(identitate):
	"""v1: address and machine-id; v2: identitateAparat gives "" when not complete"""
	return bool(identitate) and all(identitate.split("|", 1)) and "|" in identitate


def _cheiCriptare(identitate, versiune=VERSIUNE_CHEI):
	eticheta = b"hds-traducere-chei-v1" if versiune == 1 else b"hds-traducere-chei-v2"
	baza = hmac.new(eticheta, identitate.encode("utf-8"), hashlib.sha256).digest()
	return (hmac.new(baza, b"criptare", hashlib.sha256).digest(), hmac.new(baza, b"verificare", hashlib.sha256).digest())


def _sir(cheie, nonce, lungime):
	iesire = bytearray()
	contor = 0
	while len(iesire) < lungime:
		iesire += hmac.new(cheie, nonce + contor.to_bytes(8, "big"), hashlib.sha256).digest()
		contor += 1
	return bytes(iesire[:lungime])


def cripteaza(date, identitate, nonce=None, versiune=VERSIUNE_CHEI):
	k_c, k_v = _cheiCriptare(identitate, versiune)
	nonce = nonce or secrets.token_bytes(16)
	text = json.dumps(date, ensure_ascii=False, sort_keys=True).encode("utf-8")
	criptat = bytes(a ^ b for a, b in zip(text, _sir(k_c, nonce, len(text))))
	semn = hmac.new(k_v, nonce + criptat, hashlib.sha256).digest()
	return json.dumps({"v": versiune, "n": base64.b64encode(nonce).decode("ascii"),
		"c": base64.b64encode(criptat).decode("ascii"), "s": base64.b64encode(semn).decode("ascii")}).encode("ascii")


def versiunePlic(octeti):
	"""envelope version (from VERSIUNI_CHEI) or None for a file that is not an envelope"""
	try:
		v = json.loads(octeti.decode("ascii")).get("v")
	except (ValueError, TypeError, AttributeError, UnicodeDecodeError):
		return None
	return v if v in VERSIUNI_CHEI and not isinstance(v, bool) else None


def decripteaza(octeti, identitate, versiune=None):
	"""file bytes -> dict, or None (corrupt, changed, from another receiver, version other than `versiune`). Encryption
	key is made from `identitate` based on the version written in the envelope."""
	try:
		plic = json.loads(octeti.decode("ascii"))
		v = plic.get("v")
		if v not in VERSIUNI_CHEI or isinstance(v, bool) or (versiune is not None and v != versiune):
			return None
		nonce = base64.b64decode(plic["n"])
		criptat = base64.b64decode(plic["c"])
		semn = base64.b64decode(plic["s"])
	except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
		return None
	k_c, k_v = _cheiCriptare(identitate, v)
	if not hmac.compare_digest(semn, hmac.new(k_v, nonce + criptat, hashlib.sha256).digest()):
		return None
	text = bytes(a ^ b for a, b in zip(criptat, _sir(k_c, nonce, len(criptat))))
	try:
		date = json.loads(text.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None
	return date if isinstance(date, dict) else None


def curataCheie(valoare, spatii=False):
	"""a joined key: no spaces, no newlines, only ASCII printable characters; "" if invalid. With
	spaces=True (value of the own address header, e.g., "Bearer abc") middle spaces remain, one at a time."""
	if valoare is None:
		return ""
	parti = str(valoare).split()
	v = u" ".join(parti) if spatii else u"".join(parti)
	if not v or len(v) > MAX_CHEIE or any(ord(c) < 32 or ord(c) > 126 for c in v):
		return ""
	return v


# Services where the user chooses the address: their key is LINKED to the host for which it was set (origin(): scheme,
# host, port) and leaves only towards it, only on https or towards a server in the home network (cheiePentru). Links stay in
# the same encrypted file, under CHEIE_LEGATURI ({service: origin}; "" = old key, unlinked, which does not leave); a file
# without them (old version) is read the same, and legaCheileVechi sets them once, at boot. Services with fixed address
# (azure, gemini, deepl, google) have the host written in the code, on https.
CU_ADRESA = ("libre", "openai", "propriu")
CHEIE_LEGATURI = "@legaturi"


MAX_FISIER_CHEI = 64 * 1024


def _desface(date):
	"""decrypted content -> (keys {service: [key, ...]}, bindings {service: origin}), only valid values"""
	curat = {}
	for k, v in date.items():
		if k not in SERVICII:
			continue
		if isinstance(v, str):
			c = curataCheie(v, k == "propriu")
			if c:
				curat[k] = [c]
		elif isinstance(v, (list, tuple)):
			l = []
			for item in v:
				if isinstance(item, str):
					c = curataCheie(item, k == "propriu")
					if c and c not in l:
						l.append(c)
			if l:
				curat[k] = l
	leg = date.get(CHEIE_LEGATURI)
	legaturi = dict((k, v) for k, v in (leg.items() if isinstance(leg, dict) else ())
		if k in CU_ADRESA and k in curat and isinstance(v, str))
	return curat, legaturi


class CheiInCurs(dict):
	"""Snapshot temporarily unavailable, distinct from a read and empty repository."""
	in_lucru = True


def _textCitireChei():
	return _t(N_("Se citesc cheile salvate. Încearcă din nou în câteva clipe."))


def _tranzactieChei(functie):
	def tranzactie(self, *args, **kw):
		# Does not wait for a disk worker on the GUI thread. Saving can be resumed after reading.
		if self._inchis or not self._disc.acquire(False):
			return False, _textCitireChei()
		try:
			return functie(self, *args, **kw)
		finally:
			self._disc.release()
	return tranzactie


class Chei(object):
	"""service keys; `cale`, `identitate` (envelope v2) and `identitate_veche` (envelope v1; implicitly same as
	`identitate` when it is given) can be changed (tests)"""

	def __init__(self, cale=CALE_CHEI, identitate=None, identitate_veche=None):
		self.cale = cale
		self._identitate = identitate
		self._identitateVeche = identitate_veche
		self._aflata = None	# v2 identity read once (address and CID do not change while the receiver is running)
		self._spus = None
		self._memorie = None	# (file signature, keys, bindings): reading is not redone for every page
		self._contextMemorie = None
		self._disc = threading.RLock()
		self._fundal = False
		self._fir = None
		self._rezultat = None
		self._generatie = 0
		self._inchis = False
		self._ceasGUI = None
		self._ceas = time.monotonic
		self._urmatoarea = 0.0
		self._proprietar = None
		self._pornire = None
		self._dePus = False
		self._contextVazut = self._context()
		self._automata = False
		self._validare = lambda: True

	def _context(self):
		return self.cale, self._identitate, self._identitateVeche, self._aflata

	@staticmethod
	def _copie(memorie):
		return dict((k, list(v)) for k, v in memorie[1].items()), dict(memorie[2])

	@staticmethod
	def _semn(st):
		return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)

	def activeazaFundal(self, ceas=time.monotonic):
		"""Only on the GUI thread. Secondary instances remain synchronous on their disk thread."""
		if self._fundal:
			return
		self._fundal = True
		self._ceas = ceas
		self._urmatoarea = 0.0
		self._proprietar = threading.get_ident()
		try:
			from enigma import eTimer
			self._ceasGUI = eTimer()
			self._ceasGUI.callback.append(self.proceseaza)
		except ImportError:
			pass	# PC test delivers explicitly on the thread that owns the repository

	def reset(self):
		"""Invalidates already started results, without waiting for the disk thread."""
		self._generatie += 1
		self._memorie = None
		self._contextMemorie = None
		self._aflata = None
		self._urmatoarea = 0.0
		self._dePus = False
		self._pornire = None

	def close(self):
		self.reset()
		self._inchis = True
		self._pornire = None
		if self._ceasGUI is not None:
			self._ceasGUI.stop()
			self._ceasGUI.callback.remove(self.proceseaza)
			self._ceasGUI = None

	def reverifica(self):
		"""Request without I/O on the caller. A single worker, including for invalidation."""
		if not self._fundal or self._inchis or self._fir is not None or threading.get_ident() != self._proprietar:
			return
		context, generatie = self._context(), self._generatie
		pornire = self._pornire
		memorie, lectura = self._memorie, self._octeti
		def lucru():
			try:
				with self._disc:
					# Worker identity and memory are isolated: a late result does not change the GUI instance.
					cititor = Chei(context[0], context[1], context[2])
					cititor._aflata = context[3]
					cititor._octeti = lectura
					cititor._memorie = memorie
					cititor._contextMemorie = context
					cititor._validare = lambda: (not self._inchis and self._generatie == generatie and
						self._context() == context)
					cititor._spus = self._spus
					rez_pornire = None
					if pornire is not None:
						rez_pornire = cititor.verificaLaPornire()
						if rez_pornire != "incomplet":
							cititor.legaCheileVechi(adrese=pornire[0])
					date = cititor._citesteDisc()
					mem = None if getattr(date[0], "in_lucru", False) else cititor._memorie
					rez = (mem, cititor._aflata, cititor._spus, rez_pornire, cititor.deDinNou())
			except Exception as e:
				_jurnal("citirea cheilor in fundal: %s" % e.__class__.__name__)
				rez = (None, context[3], None, None, False)
			self._rezultat = (generatie, context, rez, pornire)
		self._fir = FirFundal(target=lucru, name="HdsCheiDisc")
		try:
			self._fir.start()
		except Exception as e:
			self._fir = None
			self._urmatoarea = self._ceas() + 1.0
			_jurnal("pornirea citirii cheilor: %s" % e.__class__.__name__)
			return
		if self._ceasGUI is not None:
			self._ceasGUI.start(100, False)

	def proceseaza(self):
		"""Snapshot publication and callback occur exclusively on the owner thread."""
		if threading.get_ident() != self._proprietar:
			return
		if self._fir is None and self._pornire is not None and not self._inchis and self._ceas() >= self._urmatoarea:
			self.reverifica()
		if self._fir is None or self._fir.is_alive() or self._rezultat is None:
			return
		generatie, context, rez, pornire = self._rezultat
		self._rezultat = None
		self._fir = None
		if self._ceasGUI is not None:
			self._ceasGUI.stop()
		if self._inchis or generatie != self._generatie or context != self._context():
			if not self._inchis and self._pornire is not None:
				self.reverifica()
			return
		memorie, aflata, spus, rez_pornire, de_pus = rez
		self._spus = spus
		if memorie is not None:
			self._aflata = aflata
			self._memorie = memorie
			self._contextMemorie = self._context()
			self._dePus = de_pus
			self._contextVazut = self._context()
		self._urmatoarea = self._ceas() + 1.0
		if pornire is not None and rez_pornire is not None and memorie is not None and rez_pornire != "incomplet":
			self._pornire = None
			pornire[1](rez_pornire)
		elif self._pornire is not None and self._ceasGUI is not None:
			self._ceasGUI.start(1000, False)

	def pregatestePornirea(self, functie):
		adrese = dict((k, adresaServiciului(k)) for k in CU_ADRESA)
		self.reset()
		self._pornire = (adrese, functie)
		self.reverifica()

	def inCurs(self):
		return self._fundal and (self._memorie is None or self._contextMemorie != self._context())

	def identitate(self):
		"""v2 envelope identity; "" when it cannot be read completely (then nothing is written)"""
		if self._identitate is not None:
			return self._identitate
		if self._aflata is None:
			ident = identitateAparat()
			if not ident:
				return ""
			self._aflata = ident
		return self._aflata

	def identitateVeche(self):
		"""v1 envelope identity (address | machine-id), only for reading and re-encrypting old files"""
		if self._identitateVeche is not None:
			return self._identitateVeche
		if self._identitate is not None:
			return self._identitate
		return identitateVeche()

	def _decripteaza(self, octeti):
		"""-> (content or None, envelope version or None, its complete version identity). A file that is not an
		envelope cannot be read with any identity (complete=True)."""
		v = versiunePlic(octeti)
		if v is None:
			return None, None, True
		ident = self.identitateVeche() if v == 1 else self.identitate()
		if not _identitateCompleta(ident):
			return None, v, False
		return decripteaza(octeti, ident, v), v, True

	@staticmethod
	def _octeti(cale):
		"""bytes of a key file; b"" for one too large (not an envelope); None if missing or
		unreadable"""
		try:
			if os.stat(cale).st_size > MAX_FISIER_CHEI:
				return b""
			with open(cale, "rb") as f:
				return f.read()
		except (OSError, IOError):
			return None

	def _citesteDisc(self):
		"""-> (keys {service: key}, bindings {service: origin}); ({}, {}) if the file is missing or
		unreadable (stated once in the log)"""
		try:
			st = os.stat(self.cale)
		except FileNotFoundError:
			self._memorie = (None, {}, {})
			self._contextMemorie = self._context()
			return {}, {}
		except OSError:
			return CheiInCurs(), CheiInCurs()
		semn = self._semn(st)
		if self._memorie is not None and self._memorie[0] == semn and self._contextMemorie == self._context():
			return self._copie(self._memorie)
		octeti = self._octeti(self.cale)
		if octeti is None:
			return CheiInCurs(), CheiInCurs()
		try:
			if self._semn(os.stat(self.cale)) != semn:
				return CheiInCurs(), CheiInCurs()
		except OSError:
			return CheiInCurs(), CheiInCurs()
		date, v, complet = self._decripteaza(octeti)
		if date is None:
			if self._spus != semn:
				self._spus = semn
				_jurnal("cheile nu se pot citi (%s)" % ("identitatea receptorului nu se poate citi acum" if not complet
					else "fisier schimbat, de pe alt receptor sau dinaintea unui flash"))
			if complet:
				self._memorie = (semn, {}, {})
				self._contextMemorie = self._context()
				return {}, {}
			return CheiInCurs(), CheiInCurs()
		curat, legaturi = _desface(date)
		self._memorie = (semn, curat, legaturi)
		self._contextMemorie = self._context()
		return self._copie(self._memorie)

	def _citesteTot(self):
		if not self._fundal:
			return self._citesteDisc()
		if self._contextVazut != self._context():
			self._memorie = None
			self._dePus = False
			self._urmatoarea = 0.0
			self._contextVazut = self._context()
		if not self._inchis and self._fir is None and self._ceas() >= self._urmatoarea:
			self.reverifica()
		memorie = self._memorie
		return self._copie(memorie) if memorie is not None else (CheiInCurs(), CheiInCurs())

	def _citestePentruScriere(self):
		"""Explicit fresh read for a save transaction, never for display."""
		date = self._citesteDisc()
		if getattr(date[0], "in_lucru", False):
			raise IOError("citire temporar indisponibila")
		return date

	def verificaLaPornire(self):
		if self._inchis or not self._disc.acquire(False):
			return "incomplet"
		try:
			return self._verificaLaPornire()
		finally:
			self._disc.release()

	def _verificaLaPornire(self):
		"""once, at boot (legaNucleul), before linking old keys -> what was done: ""
		  nothing to do (file missing or already v2 envelope read);
		  "re-encrypted" v1 envelope is read with old identity (update without flash, or machine-id put
		              back): written again v2, with same keys and
		  links; "remade" keys missing, but <path>.old is read now (e.g., machine-id put back after file was
		              put aside): written v2, and .old deleted from write;
		  "aside" file cannot be read with any identity (from another receiver, or v1 after a flash that
		              made another machine-id): moved to <path>.old (same rights); message is given by the
		  caller; "incomplete" identity cannot be read now: nothing changed, file remains for next boot."""
		self.reset()
		vechi = self.cale + SUFIX_CHEI_VECHI
		octeti = self._octeti(self.cale)
		if octeti is None:
			if os.path.exists(self.cale) or not os.path.exists(vechi):
				return ""
			date, v, complet = self._decripteaza(self._octeti(vechi) or b"")
			if date is None:
				return ""
			if not _identitateCompleta(self.identitate()):
				return "incomplet"
			curat, legaturi = _desface(date)
			if not self.scrie(curat, legaturi):
				return ""
			_jurnal("cheile puse deoparte se citesc din nou: scrise in formatul nou")
			return "refacut"
		date, v, complet = self._decripteaza(octeti)
		if date is not None:
			if v == VERSIUNE_CHEI:
				return ""
			if not _identitateCompleta(self.identitate()):
				return "incomplet"
			curat, legaturi = _desface(date)
			if not self.scrie(curat, legaturi):
				return ""
			_jurnal("cheile scrise in formatul nou (legat de receptor, nu de instalare)")
			return "recriptat"
		if not complet:
			_jurnal("cheile nu se verifica acum: identitatea receptorului nu se poate citi")
			return "incomplet"
		if not self._validare():
			return "incomplet"
		try:
			os.replace(self.cale, vechi)
		except OSError as e:
			_jurnal("cheile care nu se pot citi nu s-au mutat: %s" % (getattr(e, "strerror", None) or
				e.__class__.__name__))
			return ""
		self._memorie = None
		_jurnal("cheile nu se pot citi pe acest receptor: puse deoparte, trebuie puse din nou")
		return "deoparte"

	def deDinNou(self):
		"""True as long as old keys are set aside (could not be read) and no new file has been written yet"""
		if self._fundal:
			self._citesteTot()
			return self._dePus
		return os.path.exists(self.cale + SUFIX_CHEI_VECHI) and not os.path.exists(self.cale)

	def citeste(self):
		"""{service: key}; {} if file is missing or unreadable; first key from the list for compatibility"""
		chei_toate = self._citesteTot()[0]
		if getattr(chei_toate, "in_lucru", False):
			return CheiInCurs()
		return dict((k, v[0]) for k, v in chei_toate.items() if v)

	def citeste_toate(self):
		"""{service: [key, ...]}; {} if file is missing or unreadable"""
		return self._citesteTot()[0]

	def legaturi(self):
		"""{service: origin} for keys of services with address; missing service = key from old version"""
		return self._citesteTot()[1]

	def scrie(self, date, legaturi=None):
		if getattr(date, "in_lucru", False) or getattr(legaturi, "in_lucru", False):
			return False
		if not self._disc.acquire(False):
			return False
		try:
			if self._inchis or not self._validare():
				return False
			return self._scrie(date, legaturi)
		finally:
			self._disc.release()

	def _scrie(self, date, legaturi=None):
		"""keys (and their bindings; None = those from the file, for remaining keys) encrypted in the file, v2
		envelope. data can contain either simple strings (compatibility) or lists of
		strings. Nothing is written when identity cannot be read completely (keys would remain bound to a wrong identity).
		After a successful write, the set-aside file (<path>.old) is deleted: keys have been put back."""
		try:
			ident = self.identitate()
		except Exception as e:
			_jurnal("identitatea pentru chei: %s" % e.__class__.__name__)
			return False
		if not _identitateCompleta(ident):
			_jurnal("cheile nu s-au scris: identitatea receptorului nu se poate citi")
			return False
		if legaturi is None:
			try:
				legaturi = self._citestePentruScriere()[1]
			except (OSError, IOError):
				return False
		continut = {}
		for k, v in date.items():
			if k in SERVICII and v:
				if isinstance(v, (list, tuple)):
					l = [str(x).strip() for x in v if str(x).strip()]
					if l:
						continut[k] = l
				elif isinstance(v, str) and v.strip():
					continut[k] = [v.strip()]
		leg = dict((k, v) for k, v in legaturi.items() if k in CU_ADRESA and k in continut and isinstance(v, str))
		if leg:
			continut[CHEIE_LEGATURI] = leg
		try:
			octeti = cripteaza(continut, ident)
		except Exception as e:
			_jurnal("criptarea cheilor: %s" % e.__class__.__name__)
			return False
		nou = self.cale + ".nou"
		try:
			if not self._validare():
				return False
			d = os.path.dirname(self.cale)
			if d and not os.path.isdir(d):
				os.makedirs(d)
			fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
			try:
				if hasattr(os, "fchmod"):
					os.fchmod(fd, 0o600)
				rest = octeti
				while rest:
					rest = rest[os.write(fd, rest):]
				os.fsync(fd)
			finally:
				os.close(fd)
			if not self._validare():
				os.unlink(nou)
				return False
			os.replace(nou, self.cale)
			self._generatie += 1
			curat, legaturi = _desface(continut)
			self._memorie = (self._semn(os.stat(self.cale)), curat, legaturi)
			self._contextMemorie = self._context()
			self._dePus = False
			self._contextVazut = self._context()
			self._urmatoarea = self._ceas() + 1.0
		except (OSError, IOError) as e:
			_jurnal("cheile nu s-au scris: %s" % e.__class__.__name__)
			try:
				os.unlink(nou)
			except OSError:
				pass
			return False
		try:
			os.unlink(self.cale + SUFIX_CHEI_VECHI)
		except OSError:
			pass
		return True

	@_tranzactieChei
	def schimba(self, serviciu, valoare, adresa=None, indice=None):
		"""sets, replaces or deletes a service key. If index
		is None: empty value
		  or None -> deletes ALL service keys; value given ->
		  replaces first key (or adds if it doesn't exist). If index is
		int: empty value or
		  None -> deletes key at given index; value given ->
		  updates key at given index (or adds at end if index >= length). For services with address,
		the key is linked to host `adresa` (None = address from current settings). ->
		(True/False, message)"""
		if serviciu not in SERVICII:
			return False, _t("Serviciu necunoscut.")
		try:
			date, legaturi = self._citestePentruScriere()
		except (OSError, IOError):
			return False, _textCitireChei()
		lista = list(date.get(serviciu) or [])
		if valoare is None or not str(valoare).strip():
			if indice is None:
				date.pop(serviciu, None)
				legaturi.pop(serviciu, None)
				mesaj = _t("Cheia a fost ștearsă.")
			else:
				if 0 <= indice < len(lista):
					lista.pop(indice)
					if lista:
						date[serviciu] = lista
					else:
						date.pop(serviciu, None)
						legaturi.pop(serviciu, None)
					mesaj = _t("Cheia a fost ștearsă.")
				else:
					return False, _t("Cheia nu există.")
		else:
			v = curataCheie(valoare, serviciu == "propriu")
			if not v:
				return False, _t("Cheia are caractere care nu pot fi într-o cheie (sau e prea lungă). Nu s-a schimbat nimic.")
			if indice is None:
				if lista:
					lista[0] = v
				else:
					lista = [v]
			elif 0 <= indice < len(lista):
				lista[indice] = v
			else:
				if v not in lista:
					lista.append(v)
			date[serviciu] = lista
			mesaj = _t("Cheia e salvată pe receptor.")
			if serviciu in CU_ADRESA:
				legaturi[serviciu] = origine(adresaServiciului(serviciu) if adresa is None else adresa)
				if not legaturi[serviciu]:
					mesaj += u" " + _t("Cheia pleacă numai spre adresa serverului de acum: scrie întâi adresa, apoi pune "
						"cheia.")
		if not self.scrie(date, legaturi):
			return False, _t("Cheia nu s-a putut salva pe receptor.")
		self._anuntaSchimbarea()
		return True, mesaj

	def _anuntaSchimbarea(self):
		HdsVorbire = sys.modules.get("Components.HdsVorbire")
		if HdsVorbire is not None:
			HdsVorbire.setariSchimbate()
		try:
			instanta().setariSchimbate()
		except Exception as e:
			_jurnal("setarile cheilor: %s" % e.__class__.__name__)

	@_tranzactieChei
	def schimbaMaiMulte(self, modificari, s=None):
		"""Validate the whole batch, then write keys once; no value enters messages."""
		ok, mesaj, date, legaturi = self.pregatesteMaiMulte(modificari, s, proaspat=True)
		if not ok:
			return False, mesaj
		if not modificari:
			return True, u""
		try:
			if not self.scrie(date, legaturi):
				return False, _t("Cheia nu s-a putut salva pe receptor.")
		except Exception as e:
			_jurnal("salvarea cheilor: %s" % e.__class__.__name__)
			return False, _t("Cheia nu s-a putut salva pe receptor.")
		self._anuntaSchimbarea()
		return True, _t("Cheia e salvată pe receptor.")

	def pregatesteMaiMulte(self, modificari, s=None, proaspat=False):
		"""Prepare batch only in RAM: (ok, message, keys, bindings). Keys do not exit in responses or log."""
		if not isinstance(modificari, (list, tuple)):
			return False, _t("Lista schimbărilor de chei nu este bună."), None, None
		try:
			citite, legaturi = self._citestePentruScriere() if proaspat else self._citesteTot()
			if getattr(citite, "in_lucru", False):
				return False, _textCitireChei(), None, None
			date = dict((k, list(v)) for k, v in citite.items())
			legaturi = dict(legaturi)
			rescrise = dict((k, [False] * len(v)) for k, v in date.items())
			cu_chei_noi = set()
			for schimbare in modificari:
				if not isinstance(schimbare, dict) or schimbare.get("serviciu") not in SERVICII:
					return False, _t("Serviciu necunoscut."), None, None
				serviciu = schimbare["serviciu"]
				indice = schimbare.get("indice")
				if indice is not None and (isinstance(indice, bool) or not isinstance(indice, int) or indice < 0):
					return False, _t("Cheia nu există."), None, None
				valoare = schimbare.get("valoare")
				if valoare is not None and not isinstance(valoare, str):
					return False, _t("Cheia are caractere care nu pot fi într-o cheie (sau e prea lungă). Nu s-a schimbat nimic."), None, None
				v = curataCheie(valoare, serviciu == "propriu")
				if valoare and valoare.strip() and not v:
					return False, _t("Cheia are caractere care nu pot fi într-o cheie (sau e prea lungă). Nu s-a schimbat nimic."), None, None
				lista = list(date.get(serviciu) or [])
				noi = list(rescrise.get(serviciu) or [])
				if indice is not None and (indice > len(lista) or (not v and indice == len(lista))):
					return False, _t("Cheia nu există."), None, None
				if not v:
					if indice is None:
						lista = []
						noi = []
					else:
						lista.pop(indice)
						noi.pop(indice)
				elif indice is None:
					lista = [v] + lista[1:]
					noi = [True] + noi[1:]
				elif indice == len(lista):
					if v not in lista:
						lista.append(v)
						noi.append(True)
				else:
					lista[indice] = v
					noi[indice] = True
				rescrise[serviciu] = noi
				if lista:
					date[serviciu] = lista
					if v and serviciu in CU_ADRESA:
						cu_chei_noi.add(serviciu)
				else:
					date.pop(serviciu, None)
					legaturi.pop(serviciu, None)
			for serviciu in cu_chei_noi:
				if serviciu not in date:
					continue
				noua = origine(adresaServiciului(serviciu, s))
				if noua != legaturi.get(serviciu, u"") and not all(rescrise[serviciu]):
					return False, _t("Adresa serverului s-a schimbat. Scrie din nou toate cheile lui sau șterge cheile rămase înainte de salvare."), None, None
				legaturi[serviciu] = noua
		except Exception as e:
			_jurnal("pregatirea cheilor: %s" % e.__class__.__name__)
			return False, _t("Cheia nu s-a putut salva pe receptor."), None, None
		return True, u"", date, legaturi

	@_tranzactieChei
	def adauga_cheie(self, serviciu, valoare, adresa=None):
		"""add a new key at the end of the service key list"""
		if serviciu not in SERVICII:
			return False, _t("Serviciu necunoscut.")
		if valoare is None or not str(valoare).strip():
			return False, _t("Cheia este goală.")
		try:
			date, _ = self._citestePentruScriere()
		except (OSError, IOError):
			return False, _textCitireChei()
		lista = list(date.get(serviciu) or [])
		return self.schimba(serviciu, valoare, adresa=adresa, indice=len(lista))

	def sterge_cheie(self, serviciu, indice):
		"""delete key at given index from service list"""
		return self.schimba(serviciu, None, indice=indice)

	def legaDeAdresa(self, serviciu, adresa=None):
		if self._inchis or not self._disc.acquire(False):
			return False
		try:
			return self._legaDeAdresa(serviciu, adresa)
		finally:
			self._disc.release()

	def _legaDeAdresa(self, serviciu, adresa=None):
		"""already saved key of a service with address, linked to host `adresa` (None = address from settings);
		only for a key set right then by the user, on TV (screen links it to the address saved with it). -> True
		if something changed"""
		if serviciu not in CU_ADRESA:
			return False
		date, legaturi = self._citestePentruScriere()
		if serviciu not in date:
			return False
		noua = origine(adresaServiciului(serviciu) if adresa is None else adresa)
		if legaturi.get(serviciu) == noua:
			return False
		legaturi[serviciu] = noua
		if not self.scrie(date, legaturi):
			return False
		self._anuntaSchimbarea()
		return True

	def legaCheileVechi(self, s=None, adrese=None):
		if self._inchis or not self._disc.acquire(False):
			return 0
		try:
			return self._legaCheileVechi(s, adrese)
		finally:
			self._disc.release()

	def _legaCheileVechi(self, s=None, adrese=None):
		"""once, at boot: keys of services with address saved without binding (old version file) are bound to
		current address, only if https or in home network; otherwise they remain unbound ("") and do not leave
		anywhere until set again. -> how many were bound (and written)"""
		date, legaturi = self._citestePentruScriere()
		vechi = [k for k in CU_ADRESA if k in date and k not in legaturi]
		if not vechi:
			return 0
		for k in vechi:
			adresa = adrese[k] if adrese is not None else adresaServiciului(k, s)
			g = gazdaSiPort(adresa)
			buna = g is not None and (g[2] == "https" or clasaAdresa(adresa) == CASA) and clasaAdresa(adresa) != RECEPTOR
			legaturi[k] = origine(adresa) if buna else u""
		if self.scrie(date, legaturi):
			_jurnal("cheile vechi legate de adresele lor: %d" % len(vechi))
			return len(vechi)
		return 0

	def stare(self):
		"""{service: True/False}: only if a key exists, never the key"""
		date = self.citeste()
		if getattr(date, "in_lucru", False):
			return dict((k, None) for k in SERVICII)
		return dict((k, k in date) for k in SERVICII)

	def stare_chei(self, serviciu=None):
		"""detailed state of each key in the list: {service: [{index, state, stare_text, blocat_pana, reason}]}.
		states per key: "works", "quota", "wrong", "unused". Never the key value."""
		toate = self.citeste_toate()
		tr = instanta()
		acum = tr._acum()
		servicii = [serviciu] if serviciu and serviciu in SERVICII else SERVICII
		rez = {}
		with tr.lacat:
			blocat_cheie = dict(tr.blocat_cheie)
			cheie_activa = dict(tr.cheie_activa)
		for s in servicii:
			chei_s = toate.get(s) or []
			l = []
			idx_act = cheie_activa.get(s, 0)
			for idx in range(len(chei_s)):
				b = blocat_cheie.get((s, idx))
				if b is not None and (b[0] is None or acum < b[0]):
					ora_str = time.strftime("%H:%M", time.localtime(time.time() + (b[0] - acum))) if b[0] else ""
					if b[1] == E_CHEIE:
						st = "gresita"
						txt = _t("cheie greșită")
					elif b[1] == E_COTA:
						st = "cota"
						txt = (_t("cota terminată până la %s") % ora_str) if ora_str else _t("cota terminată")
					else:
						st = "cota"
						txt = (_t("cota terminată până la %s") % ora_str) if ora_str else _t("cota terminată")
					l.append({"indice": idx, "stare": st, "stare_text": txt, "blocat_pana": b[0], "motiv": b[1]})
				elif idx == idx_act:
					l.append({"indice": idx, "stare": "merge", "stare_text": _t("merge"), "blocat_pana": None, "motiv": None})
				else:
					l.append({"indice": idx, "stare": "nefolosita", "stare_text": _t("nefolosită"), "blocat_pana": None, "motiv": None})
			rez[s] = l
		return rez if serviciu is None else rez.get(serviciu, [])

_CHEI = [None]


def chei():
	if _CHEI[0] is None:
		_CHEI[0] = Chei()
		_CHEI[0]._automata = True
	if getattr(_CHEI[0], "_automata", False) and not _CHEI[0]._fundal and threading.current_thread() is threading.main_thread():
		try:
			from enigma import eTimer
		except ImportError:
			pass
		else:
			_CHEI[0].activeazaFundal()
	return _CHEI[0]


def campGroqMyTranslator():
	"""Only the field registered by the plugin, without import or settings creation."""
	from Components.config import config
	try:
		return config.plugins.MyTranslator.api_key
	except (AttributeError, KeyError):
		return None


def folosesteGroqMyTranslator():
	"""One-time copy, requested from menu or web. Does not change the primary service."""
	from Components.config import configfile
	camp = campGroqMyTranslator()
	if camp is None:
		return False, _t("Setarea pentru cheia Groq din MyTranslator nu este disponibilă.")
	date = chei().citeste()
	if getattr(date, "in_lucru", False):
		return False, _t("Se citesc cheile salvate. Încearcă din nou în câteva clipe.")
	cheie = date.get("groq")
	if not cheie:
		return False, _t("Salvează mai întâi o cheie Groq.")
	veche, salvata = camp.value, camp.saved_value
	if veche == salvata == cheie:
		return True, _t("MyTranslator folosește deja această cheie Groq.")
	try:
		camp.value = cheie
		camp.save()
		if camp.saved_value != cheie:
			raise ValueError
		configfile.save()
		if configfile._eroareScriere or configfile._scris is None:
			raise OSError
	except Exception:
		camp.saved_value = salvata
		camp.value = veche
		return False, _t("Nu am putut salva cheia Groq în MyTranslator.")
	return True, _t("Am salvat cheia Groq în MyTranslator.")


def cheiePentru(serviciu, adresa, cheile=None, legaturi=None):
	"""key that can leave for `adresa` -> (key, why not: "" / "other" / "http"). Services with fixed address: their
	key. Those with address (CU_ADRESA): only if the key is linked to the address host (scheme, name, port) and the
	address is https or in the home network; a key set for another server, an old unlinked one or http towards internet does not
	leave (request goes without key)."""
	cheile = cheile if cheile is not None else chei().citeste()
	cheie = cheile.get(serviciu, u"") or u""
	if not cheie or serviciu not in CU_ADRESA:
		return cheie, u""
	legaturi = legaturi if legaturi is not None else chei().legaturi()
	o = origine(adresa)
	if not o or not legaturi.get(serviciu) or legaturi.get(serviciu) != o:
		return u"", "alta"
	if o.startswith("http://") and clasaAdresa(adresa) != CASA:
		return u"", "http"
	return cheie, u""


def gazdaLegaturii(serviciu):
	"""host for which the service key with address was set (for messages), or "" """
	try:
		o = chei().legaturi().get(serviciu) or u""
	except Exception:
		return u""
	g = gazdaSiPort(o)
	return g[0] if g else u""


# ------------------------------------------------------------------ HTTP (no redirects, verified certificates)

class EroareTraducere(Exception):
	"""asteptare_s: how long the service said to wait (Retry-After, retryDelay), or None; pe_zi: limit that doesn't
	pass quickly (daily or monthly), not the per-minute one; cause and ce_faci: text in two, for pages that show them
	separately (receiver clock behind, Components/HdsCeasHttps.py); otherwise cause is the text and ce_faci is empty"""

	def __init__(self, fel, text, cod=None, asteptare_s=None, pe_zi=False, cauza=None, ce_faci=u""):
		Exception.__init__(self, text)
		self.fel, self.text, self.cod = fel, text, cod
		self.asteptare_s, self.pe_zi = asteptare_s, pe_zi
		self.cauza = text if cauza is None else cauza
		self.ce_faci = ce_faci or u""
		self.detaliu = (u"HTTP %d" % cod) if isinstance(cod, int) and cod else u""	# detaliuEroare, when it is the body


class Raspuns(tuple):
	"""response of send(): (code, bytes), as before (`code, data = send(...)` works the same); in .headers only
	headers used by the module, with lowercase names (now: retry-after)"""
	antete = None


def _raspunsCu(cod, date, raspuns):
	r = Raspuns((cod, date))
	antete = {}
	try:
		h = getattr(raspuns, "headers", None)
		v = h.get("Retry-After") if h is not None else None
		if v:
			antete["retry-after"] = str(v)[:100]
	except Exception:
		pass
	r.antete = antete
	return r


class _FaraRedirectionari(HTTPRedirectHandler):
	"""a key never leaves towards an address other than the one given"""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		return None


def motivIp(ip, port, criptat):
	"""why it cannot connect to IP `ip` (before connect): RECEIVER, INTERNET (http towards internet) or None"""
	b = octetiIp(ip)
	if b is None:
		return RECEPTOR
	if (textIp(b), port) in PERMISE_PROBE:
		return None
	clasa = clasaIp(b)
	if clasa == RECEPTOR:
		return RECEPTOR
	if not criptat and clasa != CASA:
		return INTERNET
	return None


def _conectarePazita(criptat):
	"""instead of socket.create_connection in module HTTP connections: name addresses (getaddrinfo) are taken one by
	one, refused ones (motivIp) are skipped before connect, and the bound socket passes through verificaConexiunea
	before TLS and request. A home name with two addresses (IPv6 global and IPv4 private) works on the allowed one.
	AdresaOprita only when no address is allowed; an allowed address that does not respond gives its network error."""
	def conecteaza(adresa, *argumente, **cuvinte):
		gazda, port = adresa[0], adresa[1]
		oprita = eroare = None
		for _fam, _tip, _proto, _nume, sa in socket.getaddrinfo(gazda, port, 0, socket.SOCK_STREAM):
			motiv = motivIp(sa[0], sa[1], criptat)
			if motiv:
				oprita = oprita or AdresaOprita(motiv, textIp(octetiIp(sa[0]) or b""))
				continue
			try:
				s = socket.create_connection((sa[0], sa[1]), *argumente, **cuvinte)
			except (socket.error, OSError) as e:
				eroare = e
				continue
			try:
				verificaConexiunea(s, criptat)
			except Exception as e:
				try:
					s.close()
				except Exception:
					pass
				if not isinstance(e, AdresaOprita):
					raise
				oprita = oprita or e
				continue
			return s
		if eroare is not None:
			raise eroare
		raise oprita or AdresaOprita(RECEPTOR)
	return conecteaza


class _ConexiuneHttp(_http.HTTPConnection):
	def __init__(self, *argumente, **cuvinte):
		_http.HTTPConnection.__init__(self, *argumente, **cuvinte)
		self._create_connection = _conectarePazita(False)


class _ConexiuneHttps(_http.HTTPSConnection):
	def __init__(self, *argumente, **cuvinte):
		_http.HTTPSConnection.__init__(self, *argumente, **cuvinte)
		self._create_connection = _conectarePazita(True)


class _HttpPazit(HTTPHandler):
	def http_open(self, req):
		return self.do_open(_ConexiuneHttp, req)


class _HttpsPazit(HTTPSHandler):
	def https_open(self, req):
		return self.do_open(_ConexiuneHttps, req, context=self._context)


_DESCHIZATOR = []


def _deschizator():
	"""a single opener for the whole module (like urllib.request.urlopen): ssl.create_default_context() reads
	certificates at each call (19 ms on PC, at each request). No environment proxies (ProxyHandler empty: key
	leaves only directly towards its host), verified connections (verificaConexiunea), no redirects."""
	if not _DESCHIZATOR:
		_DESCHIZATOR.append(build_opener(ProxyHandler({}), _HttpsPazit(context=ssl.create_default_context()),
			_HttpPazit(), _FaraRedirectionari()))
	return _DESCHIZATOR[0]


def _gazda(adresa):
	try:
		return urlsplit(adresa).hostname or "?"
	except Exception:
		return "?"


def _texteCeas(eroare):
	"""(cause, what to do) when service certificate fails due to receiver clock (Components/HdsCeasHttps.py),
	otherwise None. Certificate verification remains on; here only the text is chosen."""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.texte(eroare)
	except Exception:
		return None


# ------------------------------------------------------------------ boot: network and clock before first request

# de_la: module loading (enigma2 boot); ready: waiting was done once (successfully or after term)
_PORNIRE = {"de_la": time.monotonic(), "gata": False}
_RTF_UP, _RTF_REJECT = 0x0001, 0x0200


def reteaPornita(rute4="/proc/net/route", rute6="/proc/net/ipv6_route"):
	"""True: a default route exists (IPv4 or IPv6, interface other than lo); False: none; None: tables cannot be read
	(PC, other system): then it does not wait. Nothing sent to network."""
	citite = False
	try:
		with open(rute4, "r") as f:
			citite = True
			for rand in f.read(65536).splitlines()[1:]:
				p = rand.split()
				if len(p) >= 8 and p[1] == "00000000" and p[7] == "00000000" and int(p[3], 16) & _RTF_UP:
					return True
	except (OSError, IOError, ValueError):
		pass
	try:
		with open(rute6, "r") as f:
			citite = True
			for rand in f.read(65536).splitlines():
				p = rand.split()
				if len(p) >= 10 and p[0] == "0" * 32 and p[1] == "00" and p[9] != "lo":
					fl = int(p[8], 16)
					if fl & _RTF_UP and not fl & _RTF_REJECT:
						return True
	except (OSError, IOError, ValueError):
		pass
	return False if citite else None


def ceasSigur():
	"""time is safe (NTP, transponders, RTC) or nothing can be said (PC): Components/HdsCeasHttps.judecaCeasul"""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.judecaCeasul() is None
	except Exception:
		return True


def pornireGata():
	return reteaPornita() is not False and ceasSigur()


def asteaptaPornirea(gata_=None, termen_s=None, dormi=time.sleep, ceas=time.monotonic):
	"""on a request thread (never on the enigma2 thread), before the request: once on boot, wait for the default
	route and secure clock, at most PORNIRE_ASTEPTARE_S from module load; then wait for nothing. A request
	sent earlier (network or clock not yet started) would fail with a network or certificate error, which does
	not stop the service anyway. -> True if everything was ready, False if it timed out"""
	if _PORNIRE["gata"]:
		return True
	gata_ = gata_ or pornireGata
	termen_s = PORNIRE_ASTEPTARE_S if termen_s is None else termen_s
	asteptat = False
	while True:
		try:
			ok = bool(gata_())
		except Exception:
			ok = True
		if ok:
			_PORNIRE["gata"] = True
			if asteptat:
				_jurnal("pornirea: reteaua si ceasul sunt gata (%d s de la pornire)" % int(ceas() - _PORNIRE["de_la"]))
			return True
		if ceas() - _PORNIRE["de_la"] >= termen_s:
			_PORNIRE["gata"] = True
			_jurnal("pornirea: reteaua sau ceasul inca nu sunt gata dupa %d s; cererile pleaca oricum" % int(termen_s))
			return False
		asteptat = True
		dormi(PORNIRE_PAS_S)


def trimite(adresa, antete, corp, termen_s):
	"""POST with the given body (GET when body is None) -> (code, bytes), as Response (with .headers). Network errors
	raise EroareTraducere (without key or full address in text)."""
	r = Request(adresa, data=corp, headers=antete)
	try:
		raspuns = _deschizator().open(r, timeout=termen_s)
		cod = raspuns.getcode()
	except HTTPError as e:
		raspuns, cod = e, e.code
	except (URLError, ssl.SSLError, OSError, ValueError) as e:
		_eroareConexiune(adresa, e)
	return _citesteRaspuns(adresa, raspuns, cod)


def _eroareConexiune(adresa, e):
	from Components import HdsDiagnosticHttps
	HdsDiagnosticHttps.noteaza([(adresa, False, e)])
	motiv = getattr(e, "reason", e)
	if isinstance(motiv, AdresaOprita) or isinstance(e, AdresaOprita):
		oprita = motiv if isinstance(motiv, AdresaOprita) else e
		raise EroareTraducere(E_ADRESA, textAdresaOprita(oprita.motiv, _gazda(adresa)))
	if "timed out" in str(motiv).lower() or e.__class__.__name__ in ("timeout", "TimeoutError"):
		raise EroareTraducere(E_TERMEN, _t("%s nu a răspuns la timp.") % _gazda(adresa))
	ceas = _texteCeas(e)
	if ceas:
		raise EroareTraducere(E_RETEA, u"%s %s" % ceas, cauza=ceas[0], ce_faci=ceas[1])
	raise EroareTraducere(E_RETEA, _t("Receptorul nu a putut ajunge la %s (%s).") % (_gazda(adresa),
		_motivScurt(motiv)))


def _citesteRaspuns(adresa, raspuns, cod):
	from Components import HdsDiagnosticHttps
	HdsDiagnosticHttps.noteaza([(adresa, True, None)])
	try:
		date = raspuns.read(MAX_RASPUNS + 1)
	except Exception as e:
		if "timed out" in str(e).lower():
			raise EroareTraducere(E_TERMEN, _t("%s nu a răspuns la timp.") % _gazda(adresa))
		raise EroareTraducere(E_RETEA, _t("Răspunsul de la %s s-a întrerupt.") % _gazda(adresa))
	finally:
		try:
			raspuns.close()
		except Exception:
			pass
	if len(date) > MAX_RASPUNS:
		raise EroareTraducere(E_RASPUNS, _t("Răspunsul de la %s e prea mare.") % _gazda(adresa))
	return _raspunsCu(cod, date, raspuns)


# ------------------------------------------------------------------ limit reached (429): how long to wait, per minute or per day

_REINCEARCA_IN = re.compile(r"retry in ([0-9]+(?:\.[0-9]+)?)\s*s", re.I)
# Groq: Please try again in 7m12.5s (hours, minutes, seconds; any can be missing)
_INCEARCA_DIN_NOU = re.compile(r"try again in (?:(\d+)h)?(?:(\d+)m(?!s))?(?:([0-9]+(?:\.[0-9]+)?)s)?", re.I)
_DURATA_GOOGLE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)s\s*$")
_PE_ZI = re.compile(r"per[ _-]?day|perday|daily|per[ _-]?month|monthly|free quota|billing period")


def _secundeRetryAfter(v):
	"""Retry-After header: seconds or an HTTP date -> seconds (>= 0), or None"""
	v = (v or u"").strip()
	if not v:
		return None
	try:
		return max(0.0, float(v))
	except ValueError:
		pass
	try:
		from email.utils import parsedate_tz, mktime_tz
		p = parsedate_tz(v)
		return max(0.0, mktime_tz(p) - time.time()) if p else None
	except Exception:
		return None


def _jsonEroare(date):
	try:
		j = json.loads(date.decode("utf-8", "replace") if isinstance(date, bytes) else date)
	except Exception:
		return None
	if isinstance(j, list) and j and isinstance(j[0], dict):
		j = j[0]
	return j if isinstance(j, dict) else None


def asteptareDinRaspuns(cod, antete, date, groq=False):
	"""response to a limit reached -> (seconds to wait or None, pe_zi). Seconds: Retry-After header, otherwise Gemini
	error.details[] with "@type" ...RetryInfo and "retryDelay": "37s", otherwise "retry in 37.5s" from message (for
	Groq "try again in 7m12.5s"). pe_zi: for Gemini quotaId / quotaMetric with PerDay (vs PerMinute); otherwise
	the message ("per day", "daily", "free quota", per month); DeepL 456 (billing period quota), 402 (no credit),
	Cloudflare 3036 (daily free units)."""
	j = _jsonEroare(date) or {}
	e = j.get("error")
	mesaj, ids, intarziere = u"", [], None
	zi_cloudflare = False
	if isinstance(e, dict):
		mesaj = u"%s %s" % (e.get("message") or u"", e.get("status") or u"")
		for d in e.get("details") or []:
			if not isinstance(d, dict):
				continue
			if str(d.get("@type") or u"").endswith("RetryInfo"):
				m = _DURATA_GOOGLE.match(str(d.get("retryDelay") or u""))
				if m:
					intarziere = float(m.group(1))
			for v in d.get("violations") or []:
				if isinstance(v, dict):
					ids.append(u"%s %s" % (v.get("quotaId") or u"", v.get("quotaMetric") or u""))
	elif isinstance(e, str):
		mesaj = e
	elif isinstance(j.get("message"), str):
		mesaj = j["message"]
	elif eroareCloudflare(j) is not None:
		c = eroareCloudflare(j)
		mesaj = c[1]
		# 3036: daily free units exhausted (until 00:00 UTC)
		zi_cloudflare = str(c[0]) == "3036"
	elif isinstance(date, bytes) and not j:
		mesaj = date[:2000].decode("utf-8", "replace")
	secunde = _secundeRetryAfter((antete or {}).get("retry-after"))
	if secunde is None:
		secunde = intarziere
	if secunde is None:
		m = _REINCEARCA_IN.search(mesaj)
		if m:
			secunde = float(m.group(1))
	if secunde is None:
		m = _INCEARCA_DIN_NOU.search(mesaj)
		if m and any(m.groups()):
			secunde = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + float(m.group(3) or 0)
	ids_ = u" ".join(ids).lower()
	if groq and cod == 429:
		pe_zi = bool(re.search(r"per[ _-]?day|daily|\b[rt]pd\b", mesaj, re.I))
	elif "perday" in ids_ or "per_day" in ids_:
		pe_zi = True
	elif "perminute" in ids_ or "persecond" in ids_ or "per_minute" in ids_:
		pe_zi = False
	else:
		pe_zi = bool(_PE_ZI.search(mesaj.lower())) or cod in (402, 456) or zi_cloudflare
	return secunde, pe_zi


def _zile(an, luna, zi):
	"""days since 1.1.1970 (Gregorian calendar), without calendar module"""
	an -= 1 if luna <= 2 else 0
	era = an // 400
	yoe = an - era * 400
	doy = (153 * (luna + (-3 if luna > 2 else 9)) + 2) // 5 + zi - 1
	return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468


def _duminica(an, luna, a_cata):
	"""day of the month to a_cata Sunday"""
	zi_saptamana = (_zile(an, luna, 1) + 4) % 7		# 0 = Sunday (1.1.1970 was Thursday)
	return 1 + (7 - zi_saptamana) % 7 + 7 * (a_cata - 1)


def panaLaMiezulNoptiiPacific(acum=None):
	"""Seconds to the next Pacific midnight, without a timezone database."""
	t = time.time() if acum is None else acum
	an = time.gmtime(t).tm_year
	martie = _zile(an, 3, _duminica(an, 3, 2))
	noiembrie = _zile(an, 11, _duminica(an, 11, 1))
	# Both changes happen after midnight. Use the offset at the reset,
	# not the current one. Round up so the displayed minute is correct.
	azi = int(t // 86400)
	for zi in (azi, azi + 1):
		reset = zi * 86400 + (7 if martie < zi <= noiembrie else 8) * 3600
		if reset > t:
			return reset - int(t)


def panaLaMiezulNoptiiUtc(acum=None):
	"""seconds until 00:00 UTC (when daily free Cloudflare units reset), at least 60"""
	t = time.time() if acum is None else acum
	return max(60, int(86400 - t % 86400))


def trecatoare(eroare):
	"""transient errors: network (and DNS, TLS, clock drift), timeout, 5xx response"""
	return eroare.fel in (E_RETEA, E_TERMEN) or (eroare.fel == E_RASPUNS and (eroare.cod or 0) >= 500)


def treceLaUrmatorul(eroare):
	"""after this error, the request immediately moves to the next available service in the chain (TRS1912A: any)"""
	return True


def opritDupaRefuzuri(refuzuri):
	"""this many consecutive key refusals stop the service (message, refused status)"""
	return refuzuri >= REFUZURI_OPRIRE


def durataBlocarii(eroare, serviciu, alt_serviciu=True, caderi=1, refuzuri=1):
	"""how long a service waits after an error, in seconds (None = until settings change, 0 = no wait): connection
	  refused -> until settings change (it is the setting itself); key refused -> after
	  `refuzuri` (consecutive refusals, including this one): PAUZE_REFUZ_S[0], PAUZE_REFUZ_S[1], and from REFUZURI_OPRIRE
	    the service is stopped and retried once every REVERIFICARE_REFUZ_S (never forever); limit per minute -> what
	  the service says (at most MAX_ASTEPTARE_SCURTA_S), otherwise PAUZA_COTA_S; limit per day -> for Gemini until
	    midnight Pacific time, for Cloudflare until 00:00 UTC (daily free units), for Groq what it says (its daily limit
	    is a rolling window: tokens return one by one), otherwise LIMITA_ZI_S; model or language -> PAUZA_S;
	  transient failures (network,
	  timeout, 5xx) -> increasing pauses: PAUZA_COTA_S doubled at each consecutive failure, at most PAUZA_S; without
	    another service in the chain, the first CADERI_MAXIME - 1 do not wait (next page retries); other unexpected
	  response -> PAUZA_S after CADERI_MAXIME consecutive"""
	fel = eroare.fel
	if serviciu == SERVICIU_LOCAL and fel in (E_LIPSA, E_LIMBA, E_TERMEN):
		return 0		# nothing to wait for on receiver: timeout = receiver busy (late pages retry)
	if fel == E_ADRESA:
		return None
	if fel == E_CHEIE:
		if opritDupaRefuzuri(refuzuri):
			return REVERIFICARE_REFUZ_S
		return PAUZE_REFUZ_S[min(max(refuzuri, 1), len(PAUZE_REFUZ_S)) - 1]
	if fel == E_COTA:
		# Speech already knows the first model that will recover. The last
		# response alone can be a daily limit even when another wait is short.
		if serviciu == "gemini" and hasattr(eroare, "asteptare_modele"):
			return eroare.asteptare_modele
		s = eroare.asteptare_s
		if eroare.pe_zi:
			if serviciu == "gemini":
				return panaLaMiezulNoptiiPacific()
			if serviciu == "cloudflare":
				return panaLaMiezulNoptiiUtc()
			if serviciu == "groq" and s is not None:
				return min(max(1.0, s), 24 * 3600)
			return LIMITA_ZI_S
		# Groq also limits audio seconds per hour. Its retry interval can exceed the short backoff.
		max_wait = 24 * 3600 if serviciu == "groq" else MAX_ASTEPTARE_SCURTA_S
		return PAUZA_COTA_S if s is None else min(max(1.0, s), max_wait)
	if fel in (E_LIPSA, E_LIMBA):
		return PAUZA_S
	if trecatoare(eroare):
		if alt_serviciu or caderi >= CADERI_MAXIME:
			return min(PAUZA_S, PAUZA_COTA_S * 2 ** min(max(caderi, 1) - 1, 8))
		return 0
	if caderi >= CADERI_MAXIME:
		return PAUZA_S
	return 0


def _motivScurt(motiv):
	t = str(getattr(motiv, "strerror", None) or motiv)
	t = re.sub(r"https?://\S+", "", t)
	return t[:80] or "?"


# ------------------------------------------------------------------ service requests and responses

def _json(obiect):
	return json.dumps(obiect, ensure_ascii=False).encode("utf-8")


# what is being translated, for language model instructions; teletext and HbbTV have little screen space
_CE_TRADUCE = {
	"epg": u"TV programme guide texts (titles and descriptions)",
	"teletext": u"texts of a TV teletext page (headlines, news, tables, menus)",
	"hbbtv": u"texts of an interactive TV (HbbTV) page (menus, buttons, headlines, articles)",
	"live": u"live TV captions or recognised speech, one sentence or a longer part of one on each line",
	"film": u"the subtitles of a film or a series, in order (a sentence may go on from one line to the next: understand it whole, "
		u"and give each line the translation of its own part)",
}
# PRP2112A: the sentences of HdsFraze come from captions in capitals or from recognition: the names are put right here
_VIU = (u" The captions came in capital letters or from speech recognition: write natural, complete sentences with the usual "
	u"capital letters and punctuation, names and abbreviations with capitals. When a word is clearly misheard, translate what "
	u"was meant. Never make a line longer than the original; leave out filler words and repetitions, it is read aloud.")
# the speaker is faster than the voice that reads: condensed, as the people who write subtitles do
_VIU_SCURT = u" The speaker is fast: condense each line to about two thirds of its length, keeping its meaning, names and figures."
_CE_TRADUCE["live_scurt"] = _CE_TRADUCE["live"]
# IAT2112A: the whole translation for the screen and, in the same answer, a shorter wording for the voice, where it has no room
_VIU_VOCE = (u" A line that begins with a number in square brackets is also read aloud, in little time: for it write the whole translation, "
	u"then \" || \", then the same said in at most that many words, for the voice, with the same meaning and every name and number "
	u"kept. Never write the brackets.")
_CE_TRADUCE["live_voce"] = _CE_TRADUCE["live"]
_SCURT = u" Each line has little room on the screen: keep the translation about as short as the original."


def instructiuneModel(tinta, sursa, n, fel="subtitrari"):
	"""system text for language models: translation only, line by line; type "epg" = guide texts,
	"teletext" = teletext page, "hbbtv" = HbbTV page"""
	if fel == "voce":
		# AVA2112A: only for the voice, where the line of a film is longer than the time it has
		return (u"You shorten the lines of a film for the actor who reads them aloud, in %s, the language they are in. Each numbered line "
			u"begins with the number of words it should have, in square brackets: use that many, one or two fewer at most. Change as little as "
			u"possible: keep the words of the line and their order, leave out those that add nothing (\"well\", \"you know\", repetitions, "
			u"what is clear from the lines around it) and turn a long phrase into a short one with the same meaning. Every name, number, place, "
			u"action and negation stays. Never invent and never use a word with another meaning. A line that begins or ends in the middle of a "
			u"sentence stays so. Reply with "
			u"exactly %d lines in the same order, each one starting with its number and a colon, without the brackets, and nothing else. "
			u"The lines under \"Context\" come before them: do not shorten them and do not repeat them." % (NUME_ENGLEZ.get(tinta, tinta), n))
	din = (u" from %s" % NUME_ENGLEZ.get(sursa, sursa)) if sursa else u""
	ce = _CE_TRADUCE.get(fel, u"TV subtitles")
	return (u"You translate %s%s into %s. Reply with the translation only: no explanations, no notes, no "
		u"quotes, no comments, nothing else. The text has %d numbered lines. Reply with exactly %d lines in the same "
		u"order, each one starting with its number and a colon, for example \"1: ...\". Keep names, numbers and the "
		u"dialogue dashes. The lines under \"Context\" are earlier subtitles: use them only to understand the text, do "
		u"not translate them and do not repeat them." % (ce, din, NUME_ENGLEZ.get(tinta, tinta), n, n)) + (
		_SCURT if fel in ("teletext", "hbbtv") else _VIU if fel == "live" else _VIU + _VIU_SCURT if fel == "live_scurt" else _VIU + _VIU_VOCE if fel == "live_voce" else u"")


def continutModel(texte, context):
	parti = []
	if context:
		parti.append(u"Context:\n" + u"\n".join(context))
	parti.append(u"Translate:\n" + u"\n".join(u"%d: %s" % (i + 1, t) for i, t in enumerate(texte)))
	return u"\n\n".join(parti)


def exempluGoogleFaraCheie():
	return _t("Google fără cheie (neoficial). Alege GET, adresa %s, răspunsul JSON și calea %s.") % (
		GOOGLE_FARA_CHEIE, GOOGLE_FARA_CHEIE_CALE)


def _esteGoogleGtx(cfg):
	"""Only match the old keyless GET template, never a custom server or an authenticated request."""
	if cfg.get("cheie") or cfg.get("antet") or (cfg.get("metoda") or "GET") != "GET":
		return False
	p = urlsplit(cfg["adresa"])
	if (p.scheme != "https" or p.hostname != "translate.googleapis.com" or p.port not in (None, 443)
			or p.path != "/translate_a/single"):
		return False
	q = parse_qs(p.query, keep_blank_values=True)
	return q.get("client") == ["gtx"] and q.get("q") == ["{text}"] and q.get("tl") == ["{tinta}"] and "key" not in q


def _trimitePropriu(cfg, text, sursa, tinta, termen_s, expediaza):
	"""Retry a limited GTX line once. Keep the alternate response path local to this batch."""
	global _gtxPana
	gtx = _esteGoogleGtx(cfg)
	if not gtx or time.monotonic() >= _gtxPana:
		adresa, antete, corp = cererePropriu(cfg, text, sursa, tinta)
		r = expediaza(adresa, antete, corp, termen_s)
		if not gtx or r[0] != 429:
			return cfg, r
		asteptare, pe_zi = asteptareDinRaspuns(429, getattr(r, "antete", None), r[1])
		eroare = EroareTraducere(E_COTA, "", 429, asteptare, pe_zi)
		_gtxPana = time.monotonic() + durataBlocarii(eroare, "propriu")
	cfg = dict(cfg, adresa=GOOGLE_FARA_CHEIE, cale=GOOGLE_FARA_CHEIE_CALE, raspuns="json")
	adresa, antete, corp = cererePropriu(cfg, text, sursa, tinta)
	return cfg, expediaza(adresa, antete, corp, termen_s)


def _esteMyMemory(cfg):
	# Match all DNS labels of a user-supplied host. Never supply an endpoint.
	etichete = _gazda(cfg.get("adresa", "")).rstrip(".").split(".")
	return etichete == ["api", "mymemory", "translated", "net"]


def cererePropriu(cfg, text, sursa, tinta):
	"""own address: -> (address, headers, body) for ONE line; body None for GET"""
	json_ = (cfg.get("raspuns") or "json") == "json"
	antete = {"Accept": "application/json" if json_ else "text/plain, */*", "User-Agent": "HDSatelit-receptor"}
	if (not sursa or sursa == "auto") and _esteMyMemory(cfg):
		sursa = "autodetect"
	adresa = umpleSablon(cfg["adresa"], text, sursa, tinta, "adresa")
	corp = None
	if (cfg.get("metoda") or "GET") == "POST":
		if cfg.get("tip_corp") == "formular":
			corp = umpleSablon(cfg.get("corp"), text, sursa, tinta, "formular").encode("utf-8")
			antete["Content-Type"] = "application/x-www-form-urlencoded"
		else:
			corp = umpleSablon(cfg.get("corp"), text, sursa, tinta, "json").encode("utf-8")
			antete["Content-Type"] = "application/json; charset=utf-8"
	if cfg.get("antet") and cfg.get("cheie") and numeAntetBun(cfg["antet"]):
		antete[cfg["antet"]] = cfg["cheie"]
	return adresa, antete, corp


def cerere(cfg, texte, sursa, tinta, context=(), ollama=None, fel="subtitrari", extra=True):
	"""-> (address, headers, body) for service from cfg (literally only first text: one line per
	request). ollama: True/False found by traduceAcum; None = port only, no network. extra=False: no reasoning
	fields sent to Groq (retry after 400)."""
	serv = cfg["serviciu"]
	if serv == "propriu":
		return cererePropriu(cfg, texte[0] if texte else u"", sursa, tinta)
	cheie = cfg.get("cheie") or ""
	antete = {"Content-Type": "application/json; charset=utf-8", "Accept": "application/json",
		"User-Agent": "HDSatelit-receptor"}
	if serv == "hds":
		from Components.HdsTraducereFaraCheie import ADRESA, identificator
		antete["X-HDS-Receptor"] = identificator()
		return ADRESA, antete, _json({"q": list(texte), "source": sursa or "auto", "target": tinta, "format": "text"})
	if serv == "azure":
		adresa = AZURE_ADRESA + "?api-version=3.0&to=" + quote(_COD_AZURE.get(tinta, tinta))
		if sursa:
			adresa += "&from=" + quote(_COD_AZURE.get(sursa, sursa))
		antete["Ocp-Apim-Subscription-Key"] = cheie
		if cfg.get("regiune"):
			antete["Ocp-Apim-Subscription-Region"] = cfg["regiune"]
		return adresa, antete, _json([{"Text": t} for t in texte])
	if serv == "google":
		antete["X-goog-api-key"] = cheie
		corp = {"q": list(texte), "target": _COD_GOOGLE.get(tinta, tinta), "format": "text"}
		if sursa:
			corp["source"] = _COD_GOOGLE.get(sursa, sursa)
		return GOOGLE_ADRESA, antete, _json(corp)
	if serv == "deepl":
		antete["Authorization"] = "DeepL-Auth-Key " + cheie
		corp = {"text": list(texte), "target_lang": _COD_DEEPL_TINTA.get(tinta, tinta.upper())}
		if sursa:
			corp["source_lang"] = _COD_DEEPL_SURSA.get(sursa, sursa.upper())
		if context:
			corp["context"] = u"\n".join(context)
		return adresaDeepL(cheie), antete, _json(corp)
	if serv == "libre":
		corp = {"q": list(texte), "source": _COD_LIBRE.get(sursa, sursa) if sursa else "auto",
			"target": _COD_LIBRE.get(tinta, tinta), "format": "text"}
		if cheie:
			corp["api_key"] = cheie
		return cfg["adresa"].rstrip("/") + "/translate", antete, _json(corp)
	if serv == "gemini":
		antete["x-goog-api-key"] = cheie
		model = cfg.get("model") or MODEL_GEMINI_IMPLICIT
		generare = {"temperature": 0.2, "maxOutputTokens": 2048}
		if "2.5-flash" in model:
			generare["thinkingConfig"] = {"thinkingBudget": 0}
		corp = {
			"systemInstruction": {"parts": [{"text": instructiuneModel(tinta, sursa, len(texte), fel)}]},
			"contents": [{"role": "user", "parts": [{"text": continutModel(texte, context)}]}],
			"generationConfig": generare,
		}
		return GEMINI_ADRESA % quote(model, safe="-._"), antete, _json(corp)
	if serv in ("openai", "groq", "nvidia", "cloudflare"):
		if cheie:
			antete["Authorization"] = "Bearer " + cheie
		if serv == "groq":
			adresa, model = GROQ_ADRESA, cfg.get("model") or MODEL_GROQ_IMPLICIT
		elif serv == "nvidia":
			adresa, model = NVIDIA_ADRESA, cfg.get("model") or MODEL_NVIDIA_IMPLICIT
		elif serv == "cloudflare":
			cont = quote((cfg.get("cont") or u"").strip().lower(), safe="")
			model = cfg.get("model") or MODEL_CLOUDFLARE_IMPLICIT
			if model in _CLOUDFLARE_RESPONSES:
				# Workers AI exposes the non-streaming Responses API for these two models.
				return (_CLOUDFLARE_V1 % cont) + "/responses", antete, _json({
					"model": model, "stream": False,
					"instructions": instructiuneModel(tinta, sursa, len(texte), fel),
					"input": continutModel(texte, context),
					"reasoning": {"effort": "low"},
				})
			adresa = CLOUDFLARE_ADRESA % cont
		else:
			adresa, model = adresaOpenAI(cfg["adresa"]), cfg.get("model") or ""
		corp = {
			"model": model,
			"messages": [{"role": "system", "content": instructiuneModel(tinta, sursa, len(texte), fel)},
				{"role": "user", "content": continutModel(texte, context)}],
			"temperature": 0.2,
			"stream": False,
		}
		if not primesteTemperatura(adresa, model):
			del corp["temperature"]
		if serv == "openai" and (esteOllama(cfg["adresa"], retea=False) if ollama is None else ollama):
			# reasoning off: gemma4 reasons by default (4.4 s instead of 0.36 s on PC); model kept in
			# memory (loading takes 5.3 s)
			corp["reasoning_effort"] = "none"
			corp["keep_alive"] = OLLAMA_PASTREAZA
		elif serv == "nvidia":
			corp["chat_template_kwargs"] = {"thinking": False, "enable_thinking": False}
		elif serv == "groq" and model.startswith("openai/gpt-oss") and extra:
			# gpt-oss at Groq: low reasoning (low, medium, high; no none) and thoughts not written in response,
			# so reply is fast and consumes few daily tokens; at 400, request goes once without them
			corp["reasoning_effort"] = "low"
			corp["include_reasoning"] = False
		return adresa, antete, _json(corp)
	raise EroareTraducere(E_LIPSA, _t("Serviciu necunoscut."))


# Temperature field: some OpenAI-compatible servers reject it with 400 (models that force reasoning, or
# those accepting only their default). After such refusal, request goes once again without it, and host/model
# are cached in RAM: subsequent requests go directly without it.
_FARA_TEMPERATURA = set()


def _semnTemperatura(adresa, model):
	try:
		u = urlsplit(adresa or u"")
		locul = u"%s://%s" % (u.scheme, u.netloc.lower())
	except ValueError:
		locul = u"?"
	return (locul, model or u"")


def primesteTemperatura(adresa, model):
	"""False after server at address rejected temperature field for this model"""
	return _semnTemperatura(adresa, model) not in _FARA_TEMPERATURA


_FORMAT_CHAT = ("openai", "groq", "nvidia", "cloudflare")     # services with request in chat/completions format


def _modelDinCorp(corp):
	try:
		return json.loads(corp.decode("utf-8")).get("model") or u""
	except Exception:
		return u""


def refuzaTemperatura(cod, date):
	"""response is a 400 mentioning temperature (unsupported field or rejected value)"""
	if cod != 400:
		return False
	try:
		text = (date or b"")[:4000].decode("utf-8", "replace").lower()
	except Exception:
		return False
	return "temperature" in text


# Old free plan keys end in ":fx" (api-free.deepl.com); for new free plan ("Developer"), DeepL pages
# do not specify address: at 403, try the other address once, and cache the responsive one (by key
# fingerprint, in RAM).
_DEEPL_ADRESA = {}


def _amprenta(cheie):
	return hashlib.sha256(cheie.encode("utf-8")).hexdigest()[:16]


def adresaDeepL(cheie):
	return _DEEPL_ADRESA.get(_amprenta(cheie)) or (DEEPL_FREE if cheie.endswith(":fx") else DEEPL_PRO)


def adresaOpenAI(adresa):
	a = adresa.strip().rstrip("/")
	if a.endswith("/chat/completions"):
		return a
	if a.endswith("/v1"):
		return a + "/chat/completions"
	return a + "/v1/chat/completions"


# Ollama (docs.ollama.com/api/openai-compatibility): /v1/chat/completions accepts
# "reasoning_effort" ("none" = reasoning off, for models that can disable it; unknown name = model's default
# reasoning, no error). "keep_alive" is not in page list, but Ollama 0.35 applies it to /v1 (measured). Other
# OpenAI-compatible servers DO NOT receive these fields: Groq gives 400 for a value the model doesn't have (gpt-oss
# doesn't have "none"; groq service sends "low", see request), OpenRouter rejects "none" for models that force
# reasoning and wants "reasoning": {...}, LM Studio doesn't have them in list.
OLLAMA_PORT = 11434
OLLAMA_PASTREAZA = "30m"
_OLLAMA = {}


def esteOllama(adresa, trimite_=None, retea=True):
	"""Ollama: its default port (11434) or, once per address and only on http, GET /api/version with response
	{"version": ...}; response cached in RAM. No network (retea=False) only port and what is already known."""
	try:
		u = urlsplit((adresa or "").strip())
		baza, port = "%s://%s" % (u.scheme, u.netloc), u.port
	except ValueError:
		return False
	if port == OLLAMA_PORT:
		return True
	if baza in _OLLAMA or not retea or u.scheme != "http":
		return _OLLAMA.get(baza, False)
	try:
		cod, date = (trimite_ or trimite)(baza + "/api/version", {"Accept": "application/json",
			"User-Agent": "HDSatelit-receptor"}, None, 2.0)
		j = json.loads(date.decode("utf-8"))
		_OLLAMA[baza] = cod == 200 and isinstance(j, dict) and "version" in j
	except Exception:
		# no response or not JSON: not Ollama (cached, so an address not responding to GET doesn't cost 2
		# s per line)
		_OLLAMA[baza] = False
	return _OLLAMA[baza]


def _mesajServiciu(date):
	"""error message given by service (short, no addresses), for error type"""
	try:
		j = json.loads(date.decode("utf-8", "replace"))
	except Exception:
		return u""
	m = u""
	if isinstance(j, dict):
		e = j.get("error")
		if isinstance(e, dict):
			m = u"%s %s" % (e.get("status") or e.get("code") or u"", e.get("message") or u"")
		elif isinstance(e, str):
			m = e
		elif j.get("message"):
			m = j.get("message")
		else:
			c = eroareCloudflare(j)
			if c is not None:
				m = u"%s %s" % (c[0] if c[0] is not None else u"", c[1])
	return re.sub(r"https?://\S+", "", str(m)).strip()[:160]


def eroareCloudflare(j):
	"""first error from Cloudflare API body ({"success": false, "errors": [{"code": 3036, "message": ...}]}) ->
	(internal code or None, message), or None for other body"""
	if not isinstance(j, dict):
		return None
	lista = j.get("errors")
	if not isinstance(lista, list) or not lista or not isinstance(lista[0], dict):
		return None
	c = lista[0].get("code")
	cod = c if isinstance(c, (int, str)) and not isinstance(c, bool) and str(c).strip() else None
	return cod, str(lista[0].get("message") or u"")


# Cloudflare Workers: internal error codes (developers.cloudflare.com/workers-ai/platform/errors/) indicating
# model cannot be used with this account (paid plan, model terms, private model), not that token is bad
_CLOUDFLARE_MODEL = frozenset(("5035", "5016", "5018", "3041", "5007", "3042"))
_MODEL_LIPSA = ("no such model", "model not found", "model_not_found", "does not exist", "decommissioned",
	"model name is invalid")


def _corpHtml(date):
	"""Response is an HTML page (not JSON): such a 403 comes from network, not service."""
	try:
		t = (date.decode("utf-8", "replace") if isinstance(date, bytes) else date or u"")[:400].lstrip().lower()
	except Exception:
		return False
	return t.startswith("<!doctype html") or t.startswith("<html") or "<html" in t[:200]


def _autentificareExplicita(date, mesaj=u""):
	"""Proof of authentication rejected by API, not simple lack of HTTP permission."""
	j = _jsonEroare(date) or {}
	e = j.get("error")
	marcaje = ("invalid_api_key", "api_key_invalid", "authentication_error", "unauthenticated", "invalid_subscription")
	for obiect in (j, e):
		if isinstance(obiect, dict) and any(str(obiect.get(c) or "").lower() in marcaje for c in ("code", "type", "status")):
			return True
	return any(c in mesaj for c in ("api key not valid", "api_key_invalid", "invalid_api_key", "invalid api key",
		"api key is invalid", "unauthorized", "invalid subscription", "wrong key", "unregistered callers"))


_COD_MODEL_OPRIT = frozenset(("model_permission_blocked_org",))
_NUME_MODEL_OPRIT = re.compile(r"model `([A-Za-z0-9._:/@+-]{1,80})`")
PAGINA_MODELE = {"groq": "https://console.groq.com/settings/limits"}


def modelOpritInCont(date):
	"""Response says model is disabled in user account, not that key is bad (AS461, 05.12: Groq, HTTP 403, code
	model_permission_blocked_org, "The model `whisper-large-v3-turbo` is blocked at the organization level"; key
	is good). -> model name from message, "" when message doesn't say it, None for any other response. Recognized
	by JSON code, not words: Groq message points to /settings/limits, and "limit" might look like quota."""
	j = _jsonEroare(date)
	e = j.get("error") if isinstance(j, dict) else None
	if not isinstance(e, dict) or str(e.get("code") or u"") not in _COD_MODEL_OPRIT:
		return None
	m = _NUME_MODEL_OPRIT.search(u"%s" % (e.get("message") or u""))
	return m.group(1) if m else u""


def textModelOprit(serv, model):
	"""what happened when model is disabled in service account (without what to do, see textPasModel)"""
	if not model:
		return _t("Modelul folosit e oprit în contul tău %s (cheia e bună).") % numeServiciu(serv)
	return _t("Modelul %s e oprit în contul tău %s (cheia e bună).") % (model, numeServiciu(serv))


def textPasModel(serv, model):
	"""exact step for model disabled in account; receiver retries automatically (E_LIPSA, PAUZA_S)"""
	if serv == "groq" and model:
		return _t("Deschide console.groq.com/settings/limits și pornește acolo modelul %s. Receptorul încearcă din "
			"nou singur.") % model
	if serv == "groq":
		return _t("Deschide console.groq.com/settings/limits și pornește acolo modelul folosit. Receptorul încearcă din "
			"nou singur.")
	return _t("Pornește modelul în setările contului tău %s. Receptorul încearcă din nou singur.") % numeServiciu(serv)


def felEroareHttp(serv, cod, date):
	"""HTTP code (and service message) -> error type. Payment (402: credit exhausted, for any credit-based service)
	and capacity exceeded (498 at Groq) are quota: request moves to reserve. A 400 requesting a key (LibreTranslate
	on a server with keys) is key. At Cloudflare, a 403 or 400 for model (paid plan, model terms, unknown
	model) is model, not key refused. A 407 requests proxy authentication, and a 403 without proof of
	auth rejection remains unexpected response, no key refusals. Model disabled in user account
	(modelOpritInCont) is also model (E_LIPSA: moves to next service and retries automatically after PAUZA_S), not key
	or quota."""
	if cod == 407:
		return E_RETEA
	if cod in (400, 403, 404) and modelOpritInCont(date) is not None:
		return E_LIPSA
	m = _mesajServiciu(date).lower()
	if cod == 403 and (serv == "groq" and not isinstance(_jsonEroare(date), dict) or _corpHtml(date)):
		# An HTML page or text from a proxy, firewall or ISP does not prove service rejected key (TD4-1346:
		# key good, but 403 from network, shown to user as wrong key).
		return E_RASPUNS
	if cod == 403 and _autentificareExplicita(date):
		# Explicit API code takes priority over general words in message.
		return E_CHEIE
	if serv == "nvidia" and cod == 503:
		return E_COTA
	if cod in (402, 429, 456, 498) or "quota" in m or "resource_exhausted" in m or "limit" in m and cod in (403, 429):
		return E_COTA
	if serv == "cloudflare" and cod in (400, 403, 404):
		c = eroareCloudflare(_jsonEroare(date))
		if (c is not None and str(c[0]) in _CLOUDFLARE_MODEL) or "paid plan" in m or "model" in m:
			return E_LIPSA
	if cod == 403 and ("paid plan" in m or "model" in m and (any(c in m for c in _MODEL_LIPSA) or
			any(c in m for c in ("permission", "access", "not allowed")))):
		return E_LIPSA
	if cod == 401 or _autentificareExplicita(date, m) or cod != 403 and ("permission_denied" in m or "access denied" in m):
		return E_CHEIE
	if cod == 403:
		return E_RASPUNS
	if cod == 400 and ("api key" in m or "api_key" in m):
		return E_CHEIE
	if cod == 400 and ("language" in m or "not supported" in m or "unsupported" in m):
		return E_LIMBA
	if cod == 400 and serv in ("google", "gemini") and "key" in m:
		return E_CHEIE
	if cod in (400, 404) and serv in _FORMAT_CHAT and any(x in m for x in _MODEL_LIPSA):
		return E_LIPSA
	if cod == 404 and serv in ("gemini", "openai", "groq", "nvidia", "cloudflare"):
		return E_LIPSA
	return E_RASPUNS


def textEroare(fel, serv, cod=None, mesaj=u""):
	nume = numeServiciu(serv)
	if fel == E_CHEIE:
		return _t("%s a refuzat cheia (cheie greșită, ștearsă sau fără drept pentru traducere).") % nume
	if fel == E_COTA:
		return _t("%s spune că s-a terminat cota gratuită sau că sunt prea multe cereri.") % nume
	if fel == E_LIMBA:
		return _t("%s nu traduce în limba aleasă.") % nume
	if fel == E_LIPSA:
		return _t("%s nu găsește modelul sau adresa (HTTP %d).") % (nume, cod or 0)
	return _t("%s a răspuns neașteptat (HTTP %d).") % (nume, cod or 0)


def textRegiuneAzure(cu_regiune):
	"""Azure responded 401: no region, usually resource region missing; with region, wrong key or region"""
	if not cu_regiune:
		return _t("Lipsește regiunea resursei Azure: o găsești în portal, la resursa Translator, Overview › Location (de "
			"exemplu Germany West Central = germanywestcentral).")
	return _t("Cheia sau regiunea nu se potrivesc: verifică amândouă în portal (Keys and Endpoint).")


def textAzureToateRegiunile():
	"""test (and configuration): Azure rejected key (401) with region from settings and all other regions in
	REGIUNI_AZURE: key or resource (subscription) no longer valid, or resource is in a region outside the list"""
	return textAzureRefuzaPeste() + u" " + textCeFaciRefuz("azure")


def textAzureRefuzaPeste():
	"""only what happened (step-by-step configuration shows separately what to do)"""
	return _t("Azure refuză cheia în toate regiunile încercate (HTTP 401): cheia nu mai e bună, resursa sau "
		"abonamentul sunt oprite, ori resursa e într-o regiune din afara listei.")


def textCeFaciRefuz(serviciu):
	"""what user must do when a service rejects key (TV, web, test)"""
	if serviciu == "azure":
		return _t("În portal.azure.com, la resursa Translator, verifică: resursa și abonamentul sunt active, cheia "
			"nu a fost regenerată (Keys and Endpoint) și regiunea de la Overview › Location. Apoi pune din nou KEY 1 "
			"și regiunea în Meniu › Setări › Sunet și subtitrări › Traducerea subtitrărilor sau în pagina web "
			"Traducere subtitrări.")
	return _t("Verifică în contul serviciului că cheia e activă și are drept de traducere, apoi pune-o din nou în "
		"Meniu › Setări › Sunet și subtitrări › Traducerea subtitrărilor sau în pagina web Traducere subtitrări.")


def textOprit(serviciu, refuzuri, detaliu=u""):
	"""service stopped after key refusals: what happened (without what to do, see textCeFaciRefuz)"""
	return _t("%s a refuzat cheia de %d ori la rând (%s): nu o mai folosesc și o încerc singur o dată pe oră.") % (
		numeServiciu(serviciu), refuzuri, detaliu or u"HTTP 401")


def detaliuEroare(cod, date, cheile=()):
	"""exact error code, for "Details" (no key, no addresses): "HTTP 401, code 401000" or "HTTP 429,
	RESOURCE_EXHAUSTED"; "" if no HTTP code"""
	if not cod:
		return u""
	parti = [u"HTTP %d" % cod]
	j = faraSecrete(_jsonEroare(date) or {}, cheile)
	e = j.get("error")
	if isinstance(e, dict):
		if isinstance(e.get("code"), (int, str)) and str(e.get("code")) != str(cod):
			parti.append(u"cod %s" % str(e["code"])[:40])
		if isinstance(e.get("status"), str) and e["status"]:
			parti.append(e["status"][:60])
	elif isinstance(j.get("code"), (int, str)) and str(j.get("code")) != str(cod):
		parti.append(u"cod %s" % str(j["code"])[:40])
	elif eroareCloudflare(j) is not None and eroareCloudflare(j)[0] is not None:
		parti.append(u"cod %s" % str(eroareCloudflare(j)[0])[:40])
	return re.sub(r"https?://\S+", u"", u", ".join(parti))


_GANDURI = re.compile(r"<think>.*?</think>", re.S | re.I)
_CONTROL_MODEL = re.compile(r"<\|constrain\|>(?:\.\.\.|…)?|"
	r"<\|(?:start|channel|message|end|return|call|endoftext|eot_id|im_start|im_end)\|>")
_NUMAR = re.compile(r"^\s*(?:\*\*)?(\d{1,2})(?:\*\*)?\s*[:.)\]\-](?:\*\*)?\s?(.*)$")
_PREFIXE = re.compile(r"^\s*(translation|traducere|traduction|übersetzung|ubersetzung)\s*:\s*", re.I)


def _faraGhilimele(t):
	t = t.strip()
	for a, b in ((u'"', u'"'), (u"„", u"”"), (u"“", u"”"), (u"«", u"»"), (u"'", u"'")):
		if len(t) >= 2 and t.startswith(a) and t.endswith(b) and t.count(a) <= 2:
			return t[len(a):-len(b)].strip()
	return t


def curataModel(text, n, integral=False, fraze=False):
	"""Return n translations, keeping line positions when a model emits a control placeholder."""
	t = _GANDURI.sub(u"", text or u"")
	t = re.sub(r"^.*?</think>", u"", t, flags=re.S | re.I) if u"</think>" in t.lower() else t
	t = re.sub(r"```[a-zA-Z]*", u"", t).replace(u"```", u"")
	randuri = [r.strip() for r in t.replace(u"\r", u"").split(u"\n")]
	randuri = [r for r in randuri if r and not r.lower().startswith(u"context:") and r.lower() != u"translate:"]
	if "<|" in t:
		# Remove only known tokens, never the translated text between them.
		randuri = [" ".join(_CONTROL_MODEL.sub(" ", r).split()) if "<|" in r else r for r in randuri]
		if len(randuri) > n:
			randuri = [r for r in randuri if r]
	if fraze and n == 1 and randuri:
		# PRP2112A: one long sentence written on two lines is still one translation
		return [_faraGhilimele(u" ".join(_PREFIXE.sub(u"", _NUMAR.sub(lambda m: m.group(2), r)) for r in randuri).strip())]
	numerotate = {}
	for r in randuri:
		m = _NUMAR.match(r)
		if m:
			i = int(m.group(1))
			if 1 <= i <= n and i not in numerotate:
				numerotate[i] = _faraGhilimele(_PREFIXE.sub(u"", m.group(2)))
	if integral and (n > 1 or numerotate) and (len(numerotate) != n or len(randuri) != n or not all(numerotate.values())):
		raise EroareTraducere(E_RASPUNS, _t("Traducerea a venit incompletă. Reîncerc automat."))
	if len(numerotate) == n:
		curate = [numerotate[i + 1] for i in range(n)]
	else:
		curate = [_faraGhilimele(_PREFIXE.sub(u"", _NUMAR.sub(lambda m: m.group(2), r))) for r in randuri]
		if len(curate) != n:
			curate = [c for c in curate if c]
	if not any(curate):
		raise EroareTraducere(E_RASPUNS, _t("Modelul nu a dat nicio traducere."))
	if len(curate) == n:
		return curate
	if integral:
		raise EroareTraducere(E_RASPUNS, _t("Traducerea a venit incompletă. Reîncerc automat."))
	return [u" ".join(curate)] + [u""] * (n - 1)


def verificaIntegral(cfg, originale, traduse, sursa):
	"""Validate the entire response inside the provider attempt, before success/cache."""
	if not cfg.get("integral"):
		return
	if not isinstance(traduse, (list, tuple)) or len(traduse) != len(originale) or any(
		not isinstance(t, str) or not t.strip() for t in traduse):
		raise EroareTraducere(E_RASPUNS, _t("Traducerea a venit incompletă. Reîncerc automat."))
	if sursa != cfg.get("tinta"):
		# PRP2112A (.129, 21.12 08:23:07Z, Grok answered well and was held 30 s, ~10 lines stayed in German): "Hm.",
		# "Pff...", "Roland!" are the same in both languages; only a real sentence left as it was is a bad answer
		if any(netradusa(original, tradus) for original, tradus in zip(originale, traduse)):
			raise EroareTraducere(E_RASPUNS, _t("Serviciul a întors textul netradus. Reîncerc automat."))


CUVINTE_NETRADUSE = 4		# an answer equal to an original of fewer words is a name or an interjection, not a failure


def netradusa(original, tradus):
	"""the "translation" is the original sentence itself"""
	cuvinte = [c for c in re.findall(r"[^\W\d_]+", original, re.UNICODE)]
	if len(cuvinte) < CUVINTE_NETRADUSE or normalizeaza(original).casefold() != normalizeaza(tradus).casefold():
		return False
	# a line of names only ("Anna Maria Popescu Ionescu") has a capital at every word
	return not all(c[:1].isupper() for c in cuvinte) or original.upper() == original


def raspunsPropriu(cfg, cod, date, original=None):
	"""Keep the original subtitle only for an explicitly blank JSON translation."""
	cheie = cfg.get("cheie") or u""
	if cod != 200:
		fel = felEroareHttp("propriu", cod, date)
		raise EroareTraducere(fel, _t("Serverul de la adresa ta a răspuns cu eroarea HTTP %d. Începutul răspunsului: "
			"„%s”") % (cod or 0, inceputRaspuns(date, cheie)), cod)
	if cfg.get("raspuns") == "text":
		text = date.decode("utf-8", "replace").lstrip(u"﻿")
	else:
		try:
			j = json.loads(date.decode("utf-8").lstrip(u"﻿"))
		except (ValueError, UnicodeDecodeError):
			raise EroareTraducere(E_RASPUNS, _t("Răspunsul serverului nu e JSON (dacă serverul dă numai traducerea, "
				"alege „Text simplu” la răspuns). Începutul răspunsului: „%s”") % inceputRaspuns(date, cheie), cod)
		if _esteMyMemory(cfg):
			# Even with HTTP 200, translatedText can contain the service's error message.
			stare = str(j.get("responseStatus")).strip() if isinstance(j, dict) else ""
			epuizata = isinstance(j, dict) and j.get("quotaFinished") is True
			if epuizata or stare == "429":
				raise EroareTraducere(E_COTA, textEroare(E_COTA, "propriu"), cod, pe_zi=epuizata)
			if stare != "200":
				raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, "propriu", cod), cod)
		cale = cfg.get("cale") or u""
		text = caleJson(j, cale)
		if text is None:
			raise EroareTraducere(E_RASPUNS, _t("Calea „%s” nu găsește nicio traducere în răspunsul serverului. "
				"Începutul răspunsului: „%s”") % (cale, inceputRaspuns(date, cheie)), cod)
		# MyMemory answers a failed request with a blank text and status 200 (FAD1712A): only other servers keep the line.
		if original is not None and not text.strip() and not _esteMyMemory(cfg):
			return original
	text = u" ".join(text.split())
	if not text:
		raise EroareTraducere(E_RASPUNS, _t("Serverul nu a dat nicio traducere. Începutul răspunsului: „%s”") %
			inceputRaspuns(date, cheie), cod)
	return text.translate(_VIRGULITE) if cfg.get("tinta") == "ro" else text


def _textCloudflare(j):
	"""Read only final assistant text. Reasoning and tool output are not subtitles."""
	if j.get("error") or j.get("status") not in (None, "completed"):
		raise KeyError("status")
	if "output" not in j:
		return j.get("output_text")
	texte = []
	for mesaj in j["output"]:
		if mesaj.get("type") != "message" or mesaj.get("role") != "assistant":
			continue
		if mesaj.get("status") not in (None, "completed"):
			raise KeyError("status")
		for parte in mesaj["content"]:
			if parte.get("type") == "output_text":
				texte.append(parte["text"])
	return u"\n".join(texte)


def raspuns(cfg, cod, date, n):
	"""-> list of n translations; otherwise EroareTraducere (literally n is 1: one line per request)"""
	serv = cfg["serviciu"]
	if serv == "hds" and cod != 200:
		fel = E_COTA if cod == 429 else E_RASPUNS
		raise EroareTraducere(fel, _t("Serviciul HD Satelit este indisponibil acum (HTTP %d).") % cod, cod)
	if serv == "propriu":
		if n != 1:
			raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, serv, cod), cod)
		return [raspunsPropriu(cfg, cod, date)]
	if cod != 200:
		fel = felEroareHttp(serv, cod, date)
		if serv == "azure" and cod == 401:
			raise EroareTraducere(fel, textRegiuneAzure(bool(cfg.get("regiune"))), cod)
		if cod == 402:
			raise EroareTraducere(fel, _t("%s spune că nu mai e credit în cont (HTTP 402).") % numeServiciu(serv), cod)
		if serv == "cloudflare" and fel == E_LIPSA:
			raise EroareTraducere(fel, _t("Cloudflare Workers nu dă modelul ales din acest cont (HTTP %d): modelul cere "
				"planul plătit sau nu există. Alege alt model, de exemplu %s.") % (cod, MODEL_CLOUDFLARE_IMPLICIT), cod)
		model = modelOpritInCont(date) if fel == E_LIPSA else None
		if model is not None:
			model = model or cfg.get("model") or (MODEL_GROQ_IMPLICIT if serv == "groq" else u"")
			cauza, pas = textModelOprit(serv, model), textPasModel(serv, model)
			raise EroareTraducere(fel, cauza + u" " + pas, cod, cauza=cauza, ce_faci=pas)
		raise EroareTraducere(fel, textEroare(fel, serv, cod), cod)
	try:
		j = json.loads(date.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, serv, cod), cod)
	try:
		if serv == "azure":
			rez = [e["translations"][0]["text"] for e in j]
		elif serv == "google":
			rez = [e["translatedText"] for e in j["data"]["translations"]]
		elif serv == "deepl":
			rez = [e["text"] for e in j["translations"]]
		elif serv in ("libre", "hds"):
			t = j["translatedText"]
			rez = t if isinstance(t, list) else [t]
		elif serv == "gemini":
			cand = j["candidates"][0]
			parti = cand.get("content", {}).get("parts", [])
			text = u"".join(p.get("text", u"") for p in parti if not p.get("thought"))
			if cfg.get("integral") and cand.get("finishReason") not in (None, "STOP"):
				raise EroareTraducere(E_RASPUNS, _t("Traducerea a venit incompletă. Reîncerc automat."))
			rez = curataModel(text, n, cfg.get("integral", False), cfg.get("fraze", False))
		elif serv in _FORMAT_CHAT:
			if serv == "cloudflare":
				if j.get("success") is False or j.get("errors"):
					raise KeyError("success")
				j = j.get("result", j)
			if serv == "cloudflare" and cfg.get("model") in _CLOUDFLARE_RESPONSES and "choices" not in j:
				text = _textCloudflare(j)
			else:
				choice = j["choices"][0]
				if cfg.get("integral") and choice.get("finish_reason") not in (None, "stop", "end_turn"):
					raise EroareTraducere(E_RASPUNS, _t("Traducerea a venit incompletă. Reîncerc automat."))
				text = choice["message"]["content"]
			rez = curataModel(text, n, cfg.get("integral", False), cfg.get("fraze", False))
		else:
			raise KeyError(serv)
	except (KeyError, IndexError, TypeError, AttributeError):
		raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, serv, cod), cod)
	if len(rez) != n or not all(isinstance(r, str) for r in rez) or (cfg.get("integral") and any(not r.strip() for r in rez)):
		raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, serv, cod), cod)
	if serv == "google":
		rez = [_htmlInapoi(r) for r in rez]
	rez = [u" ".join(r.split()) for r in rez]
	if cfg.get("integral") and cfg.get("_sursa_integrala") != cfg.get("tinta"):
		for original, tradus in zip(cfg.get("_originale", ()), rez):
			# the same rule as verificaIntegral: "Phoebe!" or "Hm." is equal in both languages; here one such line used to
			# refuse the whole batch at every service (canary .129, 22.12.2026)
			if netradusa(original, tradus):
				raise EroareTraducere(E_RASPUNS, _t("Serviciul a întors textul netradus. Reîncerc automat."))
	if cfg.get("tinta") == "ro":
		rez = [r.translate(_VIRGULITE) for r in rez]
	return rez


# correctly written Romanian: s and t with comma below, not cedilla (some services still give ş ţ)
_VIRGULITE = {0x015F: 0x0219, 0x015E: 0x0218, 0x0163: 0x021B, 0x0162: 0x021A}


def _htmlInapoi(t):
	for a, b in ((u"&#39;", u"'"), (u"&quot;", u'"'), (u"&lt;", u"<"), (u"&gt;", u">"), (u"&amp;", u"&")):
		t = t.replace(a, b)
	return t


def _sablonGoogle(cfg):
	"""Only the known, unauthenticated GET template supports repeated q parameters."""
	return (cfg.get("adresa") == GOOGLE_FARA_CHEIE and not cfg.get("antet") and not cfg.get("cheie")
		and (cfg.get("metoda") or "GET") == "GET" and (cfg.get("raspuns") or "json") == "json"
		and cfg.get("cale") == GOOGLE_FARA_CHEIE_CALE)


def _raspunsGoogleLot(cfg, cod, date, n):
	"""Map one response entry to each query. Never shift later dialogue across missing rows."""
	serv = cfg["serviciu"]
	if cod != 200:
		fel = felEroareHttp(serv, cod, date)
		raise EroareTraducere(fel, textEroare(fel, serv, cod), cod)
	try:
		randuri = json.loads(date.decode("utf-8-sig"))
	except ValueError:
		randuri = None
	if not isinstance(randuri, list) or len(randuri) != n:
		raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, serv, cod), cod)
	rez = []
	for rand in randuri:
		text = rand[0] if isinstance(rand, list) and rand else rand
		if not isinstance(text, str):
			raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, serv, cod), cod)
		text = " ".join(text.split())
		if cfg.get("tinta") == "ro":
			text = text.translate(_VIRGULITE)
		rez.append(text)
	return rez


def _traduceGoogleLot(cfg, texte, sursa, tinta, termen_s, expediaza, fel):
	"""Keep subtitle line breaks on the receiver because Google flattens each query."""
	def traduce(randuri):
		return _traduceGoogleRanduri(cfg, randuri, sursa, tinta, termen_s, expediaza, fel)
	return _peRanduri(texte, traduce) if fel == "subtitrari" else traduce(texte)


def _peRanduri(texte, traduce):
	"""the lines of each cue translated in one request and put back on their own rows"""
	if not any("\n" in t or "\r" in t or not t.strip() for t in texte):
		return traduce(list(texte))
	parti = [re.split(r"(\r\n|\r|\n)", t) for t in texte]
	randuri = [r for grup in parti for r in grup if r.strip()]
	# The batch decoder checks the exact response count before we reassemble each cue.
	traduse = iter(traduce(randuri))
	return ["".join(next(traduse) if r.strip() else r for r in grup) for grup in parti]


def _traduceGoogleRanduri(cfg, texte, sursa, tinta, termen_s, expediaza, fel):
	"""Fit encoded queries below an 8 KiB request line and share one deadline across chunks."""
	start = time.monotonic()
	sfarsit = start + termen_s
	limita_reluare = min(sfarsit, start + INTARZIERE_LENTA_MS / 1000.0)
	pastreaza = fel == "subtitrari" and not cfg.get("integral")
	sablon = {"adresa": GOOGLE_FARA_CHEIE}
	rez = []
	while len(rez) < len(texte):
		i = len(rez)
		adresa, antete, corp = cererePropriu(sablon, texte[i], sursa, tinta)
		if len(adresa) > MAX_URL_GOOGLE:
			raise EroareTraducere(E_RASPUNS, _t("Textul este prea lung pentru Google fără cheie."))
		j = i + 1
		while j < min(len(texte), i + MAX_RANDURI_CERERE):
			param = "&q=" + quote(texte[j], safe="")
			if len(adresa) + len(param) > MAX_URL_GOOGLE:
				break
			adresa += param
			j += 1
		ramas = sfarsit - time.monotonic()
		if ramas <= 0:
			raise EroareTraducere(E_TERMEN, _t("%s nu a răspuns la timp.") % numeServiciu(cfg["serviciu"]))
		r = expediaza(adresa, antete, corp, ramas)
		traduse = _cuAsteptarea(_raspunsGoogleLot, r, cfg, r[0], r[1], j - i)
		# A fast HTTP 200 with only empty strings can be transient. Retry at most once per page.
		ramas = limita_reluare - time.monotonic()
		if pastreaza and i == 0 and not any(traduse) and ramas >= 0.5:
			try:
				r = expediaza(adresa, antete, corp, ramas)
			except EroareTraducere as e:
				if e.fel != E_TERMEN:
					raise
			else:
				traduse = _cuAsteptarea(_raspunsGoogleLot, r, cfg, r[0], r[1], j - i)
		if not pastreaza and not all(traduse):
			raise EroareTraducere(E_RASPUNS, _t("Traducerea a venit incompletă. Reîncerc automat."), 200)
		rez.extend(tradus or original for tradus, original in zip(traduse, texte[i:j]))
	return rez


_EDGE_URL = "https://edge.microsoft.com/translate/translatetext?from=&to={tinta}&isEnterpriseClient=false"


def _lotEdge(cfg):
	"""Only this keyless template has a known one-to-one array contract."""
	return (cfg.get("adresa") == _EDGE_URL and cfg.get("metoda") == "POST"
		and not cfg.get("antet") and not cfg.get("cheie")
		and cfg.get("tip_corp") == "json" and cfg.get("corp") == '["{text}"]'
		and cfg.get("raspuns") == "json" and cfg.get("cale") == "0.translations.0.text")


class _TransportEdge:
	"""Keep one idle connection between short-lived subtitle workers. Never lock during I/O."""

	def __init__(self):
		self.lacat = threading.Lock()
		self.libera = None
		self.generatie = 0

	def inchide(self):
		with self.lacat:
			self.generatie += 1
			con, self.libera = self.libera, None
		if con is not None:
			con.close()

	def trimite(self, adresa, antete, corp, termen_s):
		url = urlsplit(adresa)
		if url.scheme != "https" or url.netloc != "edge.microsoft.com" or url.path != "/translate/translatetext":
			raise EroareTraducere(E_ADRESA, textEroare(E_ADRESA, "propriu"))
		with self.lacat:
			generatie = self.generatie
			con, self.libera = self.libera, None
		limita = time.monotonic() + termen_s
		try:
			while True:
				refolosita = con is not None
				try:
					if refolosita:
						con.timeout = termen_s
						con.sock.settimeout(termen_s)
					else:
						con = _ConexiuneHttps(url.hostname, timeout=termen_s)
					con.request("POST", url.path + "?" + url.query, corp, antete)
					resp = con.getresponse()
					break
				except (_http.RemoteDisconnected, BrokenPipeError, ConnectionResetError):
					# Retry a stale idle socket once, before receiving any response.
					termen_s = limita - time.monotonic()
					if not refolosita or termen_s <= 0:
						raise
					con.close()
					con = None
			r = _citesteRaspuns(adresa, resp, resp.status)
			if resp.length:
				raise EroareTraducere(E_RETEA, _t("Răspunsul de la %s s-a întrerupt.") % url.hostname)
			if resp.status == 200 and not resp.will_close and con.sock is not None:
				with self.lacat:
					if self.generatie == generatie and self.libera is None:
						self.libera, con = con, None
			return r
		except (OSError, ValueError, _http.HTTPException) as e:
			_eroareConexiune(adresa, e)
		finally:
			if con is not None:
				con.close()


_EDGE = _TransportEdge()


def _raspunsEdge(cfg, cod, date, n):
	if cod != 200:
		return raspuns(cfg, cod, date, 1)
	try:
		pagina = json.loads(date.decode("utf-8-sig"))
		if isinstance(pagina, list) and len(pagina) == n:
			texte = [rand["translations"][0]["text"] for rand in pagina]
			if all(isinstance(t, str) and t.strip() for t in texte):
				texte = [" ".join(t.split()) for t in texte]
				return [t.translate(_VIRGULITE) for t in texte] if cfg.get("tinta") == "ro" else texte
	except (ValueError, KeyError, TypeError, IndexError):
		pass
	raise EroareTraducere(E_RASPUNS, textEroare(E_RASPUNS, cfg.get("serviciu") or "propriu", cod), cod)


def traduceAcum(cfg, texte, sursa, tinta, context=(), termen_s=8.0, trimite_=None, fel="subtitrari"):
	"""a whole request, on caller thread (worker threads, tests) -> list of translations; type "epg" = guide
	texts (Components/HdsTraducereEpg.py; only model instruction differs)"""
	if cfg.get("integral"):
		cfg = dict(cfg, _originale=tuple(texte), _sursa_integrala=sursa)
	lipsa = ceLipseste(cfg)
	if lipsa:
		raise EroareTraducere(E_LIPSA, textCeLipseste(cfg))
	if cfg["serviciu"] == SERVICIU_LOCAL:
		return _traduceLocal(cfg, texte, sursa, tinta, termen_s, fel)
	if cfg["serviciu"] == "google_gratuit" or (
			cfg["serviciu"] == "propriu" and fel == "subtitrari" and _sablonGoogle(cfg)):
		return _traduceGoogleLot(cfg, texte, sursa, tinta, termen_s, trimite_ or trimite, fel)
	if cfg["serviciu"] == "microsoft":
		# LOT2212O (22.12): the page of the Bing translator answered 401 to every request of the receiver. The address used by the
		# Edge browser needs neither a key nor a session and takes the whole page in one request.
		adresa, antete, _ = cererePropriu({"adresa": _EDGE_URL, "metoda": "POST", "corp": u""}, texte[0], sursa, _COD_AZURE.get(tinta, tinta))

		def pagina(randuri):
			r = (trimite_ or _EDGE.trimite)(adresa, antete, _json(randuri), termen_s)
			return _cuAsteptarea(_raspunsEdge, r, cfg, r[0], r[1], len(randuri))
		return _peRanduri(texte, pagina) if fel == "subtitrari" else pagina(list(texte))
	if cfg["serviciu"] == "hds":
		from Components import HdsTraducereFaraCheie as H
		try:
			adresa, antete, corp = cerere(cfg, texte, sursa, tinta, context, None, fel)
			r = (trimite_ or trimite)(adresa, antete, corp, termen_s)
			cod, date = r
			rez = _cuAsteptarea(raspuns, r, cfg, cod, date, len(texte))
		except EroareTraducere as e:
			H.observa(e.cod, e.fel)
			if e.fel in (E_TERMEN, E_RETEA):
				e.text = _t("Serviciul HD Satelit este indisponibil acum. Cererea nu a primit răspuns.")
				e.args = (e.text,)
			raise
		else:
			H.observa(200)
			return rez
	if cfg["serviciu"] == "propriu":
		if texte and fel == "subtitrari" and _lotEdge(cfg):
			adresa, antete, _ = cererePropriu(cfg, texte[0], sursa, tinta)
			r = (trimite_ or _EDGE.trimite)(adresa, antete, _json(list(texte)), termen_s)
			return _cuAsteptarea(_raspunsEdge, r, cfg, r[0], r[1], len(texte))
		# Other custom endpoints expect one request per row; the key is redacted from any error.
		rez = []
		pastreaza = fel == "subtitrari" and not cfg.get("integral")
		try:
			for t in texte:
				cfg, r = _trimitePropriu(cfg, t, sursa, tinta, termen_s, trimite_ or trimite)
				cod, date = r
				rez.append(_cuAsteptarea(raspunsPropriu, r, cfg, cod, date, t if pastreaza else None))
		except EroareTraducere as e:
			if cfg.get("cheie"):
				e.text = _ascundeCheia(e.text, cfg["cheie"])
				e.args = (e.text,)
			raise
		return rez
	ollama = esteOllama(cfg["adresa"], trimite_) if cfg["serviciu"] == "openai" else None
	adresa, antete, corp = cerere(cfg, texte, sursa, tinta, context, ollama, fel)
	if cfg["serviciu"] == "nvidia" and fel == "subtitrari":
		termen_s = min(termen_s, 3.0)
	r = (trimite_ or trimite)(adresa, antete, corp, termen_s)
	cod, date = r
	if cod == 400 and cfg["serviciu"] in _FORMAT_CHAT and b'"temperature"' in corp and refuzaTemperatura(cod, date):
		# server does not receive temperature (for this model): once without it, and cached
		_FARA_TEMPERATURA.add(_semnTemperatura(adresa, _modelDinCorp(corp)))
		_jurnal("%s: fara temperature de acum" % cfg["serviciu"])
		adresa, antete, corp = cerere(cfg, texte, sursa, tinta, context, ollama, fel)
		r = (trimite_ or trimite)(adresa, antete, corp, termen_s)
		cod, date = r
	if cod == 400 and (ollama or (cfg["serviciu"] == "groq" and b'"reasoning_effort"' in corp)):
		# an Ollama, a model or Groq that does not receive reasoning fields: once without them
		adresa, antete, corp = cerere(cfg, texte, sursa, tinta, context, False, fel, extra=False)
		r = (trimite_ or trimite)(adresa, antete, corp, termen_s)
		cod, date = r
	if cfg["serviciu"] == "deepl":
		amprenta = _amprenta(cfg.get("cheie") or "")
		if cod == 403:
			alta = DEEPL_PRO if adresa == DEEPL_FREE else DEEPL_FREE
			r_alta = (trimite_ or trimite)(alta, antete, corp, termen_s)
			cod_alta, date_alta = r_alta
			if cod_alta == 200:
				_DEEPL_ADRESA[amprenta] = alta
				r, cod, date = r_alta, cod_alta, date_alta
		elif cod == 200:
			_DEEPL_ADRESA[amprenta] = adresa
	return _cuAsteptarea(raspuns, r, cfg, cod, date, len(texte))


def _traduceLocal(cfg, texte, sursa, tinta, termen_s, fel):
	"""translation on receiver (Components/HdsTraducereLocala); its errors become chain types: pair without
	model or text type other than subtitles -> E_LIMBA (moves to next service, no pause: durataBlocarii)"""
	if fel != "subtitrari" or _Local is None:
		raise EroareTraducere(E_LIMBA, _t("Traducerea pe receptor lucrează numai pentru subtitrări."))
	try:
		return _Local.traduce(texte, sursa, tinta, termen_s)
	except _Local.EroareLocala as e:
		fel_ = {"limba": E_LIMBA, "termen": E_TERMEN, "program": E_RETEA}.get(e.fel, E_RASPUNS)
		raise EroareTraducere(fel_, _t("Traducerea pe receptor nu a reușit (%s).") % e.fel)


def textCotaGroq(secunde):
	"""Interval until next request, not until entire quota rebuild."""
	text = _t("Ai atins limita zilnică a contului Groq pentru acest model.")
	if secunde is None:
		return text
	from math import ceil
	ore, rest = divmod(int(ceil(secunde)), 3600)
	minute, sec = divmod(rest, 60)
	timp = u" ".join(u"%d %s" % (n, unitate) for n, unitate in ((ore, "h"), (minute, "min"), (sec, "s")) if n)
	return text + u" " + _t("Poți încerca din nou peste %s.") % timp if timp else text


def completeazaCota(e, serv, r):
	cod, date = r
	e.asteptare_s, e.pe_zi = asteptareDinRaspuns(cod, getattr(r, "antete", None), date, groq=serv == "groq")
	if serv == "groq" and cod == 429 and e.pe_zi:
		e.text = e.cauza = textCotaGroq(durataBlocarii(e, serv) if e.asteptare_s is not None else None)
		e.args = (e.text,)


def _cuAsteptarea(functie, r, cfg, cod, date, argument):
	"""Attach retry details to errors from the batch or single-line response parser."""
	try:
		return functie(cfg, cod, date, argument)
	except EroareTraducere as e:
		if e.fel == E_COTA:
			# A daily limit already recognized in the reply body (MyMemory, FAD1712A) is kept.
			pe_zi = getattr(e, "pe_zi", False)
			completeazaCota(e, cfg["serviciu"], r)
			e.pe_zi = e.pe_zi or pe_zi
		if cod and cod != 200:
			e.detaliu = detaliuEroare(cod, date, (cfg.get("cheie"),))
		_curataEroare(e, (cfg.get("cheie"),))
		raise


# ------------------------------------------------------------------ translation memory (RAM)

class Memorie(object):
	def __init__(self, intrari=MEMORIE_INTRARI, caractere=MEMORIE_CARACTERE):
		self.intrari, self.caractere = intrari, caractere
		self._d = OrderedDict()
		self._litere = 0

	def ia(self, cheie):
		v = self._d.get(cheie)
		if v is not None:
			self._d.move_to_end(cheie)
		return v

	def pune(self, cheie, valoare):
		if cheie in self._d:
			self._litere -= len(cheie[2]) + len(self._d.pop(cheie))
		self._d[cheie] = valoare
		self._litere += len(cheie[2]) + len(valoare)
		while self._d and (len(self._d) > self.intrari or self._litere > self.caractere):
			k, v = self._d.popitem(last=False)
			self._litere -= len(k[2]) + len(v)

	def goleste(self):
		self._d.clear()
		self._litere = 0

	def __len__(self):
		return len(self._d)


def liniiElement(text):
	"""Normalize subtitle rows without merging lines separated by a lone carriage return."""
	return [normalizeaza(l) for l in (text or u"").splitlines() if l.strip()]


def normalizeaza(text):
	"""text of an element, as requested and cached: tight spaces, no newlines, truncated to MAX_TEXT"""
	return u" ".join((text or u"").split())[:MAX_TEXT]


# ------------------------------------------------------------------ wake up on thread enigma2

class Trezire(object):
	"""pipe + eSocketNotifier (enigma2 thread); without enigma (tests) does nothing: tests call proceseaza()"""

	def __init__(self, functie):
		self.functie = functie
		self.citire = self.scriere = None
		self.notificator = None
		self.ceas = None
		try:
			from enigma import eSocketNotifier, eTimer
		except Exception:
			return
		try:
			self.citire, self.scriere = os.pipe()
			os.set_blocking(self.citire, False)
			os.set_blocking(self.scriere, False)
			self.notificator = eSocketNotifier(self.citire, 1)
			self.notificator.callback.append(self._peTrezire)
		except Exception as e:
			_jurnal("fara pipe de trezire (%s), rezultatele se iau la ceas" % e)
			self.notificator = None
		self.ceas = eTimer()
		self.ceas.callback.append(self._peCeas)

	def trezeste(self):
		"""from any thread"""
		if self.scriere is not None:
			try:
				os.write(self.scriere, b"x")
			except OSError:
				pass

	def cereCeas(self, da):
		if self.ceas is not None:
			if da:
				if not self.ceas.isActive():
					self.ceas.start(CEAS_SIGURANTA_MS, False)
			else:
				self.ceas.stop()

	def _peTrezire(self, evenimente=None):
		try:
			while os.read(self.citire, 256):
				pass
		except OSError:
			pass
		self.functie()

	def _peCeas(self):
		self.functie()


# ------------------------------------------------------------------ the translator

def cheieServiciu(cfg):
	"""Separate cached lines and pending batches by provider, model or custom request template."""
	serv = cfg["serviciu"]
	sufix = ":integral-vor1112a" if cfg.get("integral") else ""
	if serv != "propriu":
		return serv + (":" + cfg["model"] if cfg.get("model") else "") + sufix
	semn = u"|".join(cfg.get(k) or u"" for k in ("adresa", "metoda", "corp", "tip_corp", "raspuns", "cale"))
	return "propriu:" + hashlib.sha256(semn.encode("utf-8")).hexdigest()[:16] + sufix


class Lucrare(object):
	"""a request: texts missing from memory, for a page (or multiple pages waiting for same texts); chain
	= service configurations in order of attempt (main first, then reserves with complete fields)"""

	def __init__(self, cfg, sursa, texte, context, acum, inainte_=False, lant=None):
		self.cfg, self.sursa, self.texte, self.context = cfg, sursa, tuple(texte), tuple(context)
		self.lant = list(lant) if lant else [cfg]
		self.facuta = acum
		self.inainte = inainte_
		self.asteptatori = []		# (generatie, texte_pagina, afisata_la, asteptarea_de_atunci_ms)
		self.cheie = (cheieServiciu(cfg), cfg["tinta"], self.texte)
		self.semn = (cfg["tinta"], sursa, tuple(cheieServiciu(c) for c in self.lant))	# what can be pasted into a
		# request: service chosen in settings (first in chain can be a reserve, when main lacks fields)
		self.principal = cfg["serviciu"]


class Lot(object):
	"""a sent request: one or more jobs pasted (same language, same chain), their lines without duplicates"""

	def __init__(self, lucrari):
		self.lucrari = lucrari
		p = lucrari[0]
		self.lant, self.sursa, self.context = p.lant, p.sursa, p.context
		self.principal = getattr(p, "principal", p.lant[0]["serviciu"])
		texte = []
		for l in lucrari:
			for t in l.texte:
				if t not in texte:
					texte.append(t)
		self.texte = tuple(texte)
		self.cfg = None				# service that responded


class Traducator(object):
	def __init__(self, acum=time.monotonic, trimite_=None, cu_trezire=True):
		self._acum = acum
		self._trimite = trimite_
		self.memorie = Memorie()
		self.lacat = threading.Lock()
		self.coada = deque()
		self.in_lucru = {}			# key -> Job (in queue or at a thread)
		self.fire = 0
		self.probe = 0				# tests in progress (their thread is separate)
		self.rezultate = deque()
		self.abandonate = deque()	# generations left on thread (page too old, all services down): give up
		self._grabeste = threading.Event()	# a page on screen is waiting: thread no longer waits for batch window
		self.context = deque(maxlen=CONTEXT_RANDURI)
		self.widget = None
		self.pista = 0
		self._revizieModel = 0
		self.pauza_pana = 0.0		# all services in chain down: nothing leaves until then
		self.blocat = {}			# service -> (pana_la, error type, pe_zi); pana_la None = until settings change
		self.caderi = {}			# service -> consecutive errors
		self._gemini_lent_pana = 0.0
		self.refuzuri = {}			# service -> consecutive key refusals (E_CHEIE), cleared on success
		self.oprite = {}			# service -> {time, refusals, code, detail}: stopped after REFUZURI_OPRIRE refusals
		self.oprit_spus = set()		# stopped services whose message was shown (once, until settings changed)
		self.blocat_cheie = {}		# (service, index) -> (pana_la, error type, pe_zi)
		self.cheie_activa = {}		# service -> index of last key that worked (or is being tried now)
		self.refuzuri_cheie = {}		# (service, index) -> number of refusals (E_CHEIE)
		self._asteaptaPornirea = asteaptaPornirea	# probes replace it
		self.generatie_afisata = 0	# newest page given by kernel (only for status: no page is skipped)
		self.mesaj_spus = False
		self.lipsa_spusa = False
		self.lent_spus = False
		self._intarziate = 0			# consecutive pages translated too late or skipped (slow server)
		self._serv_lent = None		# service of last page counted there (on receiver: test redone, not message)
		self._esecuri = 0			# consecutive failed batches, since last success
		self._esec_de_la = None		# time of first batch failed since last success
		self.media_ms = None
		self.ultima_proba = None
		self.avans = None			# AVA2112A: the lines of the film translated ahead (HdsFilmAvans): {"tinta", "pagini", "randuri"}
		self.sursa = ""
		self.sursa_ghicita = ""		# language of a track without language, guessed by channel: only for already in target language
		self._ghicire = None		# track without language not yet guessed: guessing resumes at pages (_reiaGhicirea)
		self.canal_oprit = False	# translation stopped by user on current track channel (stopped channels)
		self.trezire = Trezire(self.proceseaza) if cu_trezire else None
		self.puneContorulLaZero()

	# ------------------------------------------------------------------ counter
	def puneContorulLaZero(self):
		self.contor = {"pagini": 0, "din_memorie": 0, "la_timp": 0, "dupa_afisare": 0, "sarite": 0,
			"cereri": 0, "randuri": 0, "erori": dict((f, 0) for f in FELURI_EROARE), "ms_max": None,
			"ultima_eroare": None, "ultimele": deque(maxlen=ULTIMELE), "de_la": time.time(),
			"pe_servicii": {}, "pe_rezerva": 0, "treceri": deque(maxlen=TRECERI), "in_asteptare": 0}
		self._ms = deque(maxlen=50)

	# ------------------------------------------------------------------ settings
	def setariSchimbate(self, serviciu=None):
		"""A saved model replaces only its provider's state. Other settings can change the whole chain."""
		_EDGE.inchide()
		with self.lacat:
			self.pauza_pana = 0.0
			if serviciu is not None:
				self._revizieModel += 1
			if serviciu in (None, "gemini"):
				self._gemini_lent_pana = 0.0
			for date in (self.blocat, self.caderi, self.refuzuri, self.oprite, self.cheie_activa):
				if serviciu is None:
					date.clear()
				else:
					date.pop(serviciu, None)
			for date in (self.blocat_cheie, self.refuzuri_cheie):
				if serviciu is None:
					date.clear()
				else:
					for k in list(date):
						if k[0] == serviciu:
							del date[k]
		if serviciu is None:
			self.oprit_spus.clear()
		else:
			self.oprit_spus.discard(serviciu)
		self.mesaj_spus = False
		self.lipsa_spusa = False
		self.lent_spus = False
		self._intarziate = 0
		self._esecuri = 0
		self._esec_de_la = None

	def pauzaRamasa(self):
		return max(0, int(round(self.pauza_pana - self._acum()))) if self.pauza_pana else 0

	def termenMs(self):
		if self.media_ms is None:
			return TERMEN_PORNIRE_MS
		return int(min(TERMEN_MAXIM_MS, max(TERMEN_MINIM_MS, 3 * self.media_ms + 1000)))

	def asteptareMs(self):
		"""kernel timeout: max wait for a page, with empty screen, its translation (and OCR text), from its moment;
		then original with mark, and late translation is no longer applied. "Apply when it comes":
		ASTEPTARE_SIGURANTA_MS (wait for translation; on Python error, gives up automatically, immediately); "Keep original":
		ASTEPTARE_MAXIMA_MS. Never 0: original does not appear before translation, no matter how slow the service."""
		if initConfigSigur("tarziu") == "sare":
			return ASTEPTARE_MAXIMA_MS
		return ASTEPTARE_SIGURANTA_MS

	# ------------------------------------------------------------------ services in the chain
	def _liber(self, serv, acum):
		"""service can receive requests (not waiting after an error); under lock"""
		b = self.blocat.get(serv)
		return b is None or (b[0] is not None and acum >= b[0])

	def _primulLiber(self, lant, acum):
		for c in lant:
			if self._liber(c["serviciu"], acum):
				return c
		return None

	def serviciuLiber(self, serv):
		"""Components/HdsTraducereEpg.py: service does not wait after a subtitle error"""
		with self.lacat:
			return self._liber(serv, self._acum())

	def ocupat(self):
		"""subtitles have requests in progress or in queue (guide does not load home server then)"""
		with self.lacat:
			return bool(self.coada) or self.fire > 0

	# ------------------------------------------------------------------ when not translating
	def motivFaraTraducere(self, tinta):
		"""Why current track is not translated, without any request: "canal_oprit" (stopped by user on channel), "deja_tinta" (track
		language, or for track without language the one guessed by channel, is already target language) or "" (translating)."""
		if self.canal_oprit:
			return "canal_oprit"
		if self._ghicire is not None and not self.sursa:
			self._reiaGhicirea()
		if tinta and (self.sursa == tinta or (not self.sursa and self.sursa_ghicita == tinta)):
			return "deja_tinta"
		return ""

	def pistaFaraLimba(self, eticheta, fel, ghiceste=None):
		"""Chosen track has no known language: language guessed by channel now (with transponder), otherwise guessing
		resumes at pages, without transponder. guess(label, type, transponder) -> ISO 639-1 code or "" (tests give it)."""
		ghiceste = ghiceste or limbaGhicita
		self.sursa_ghicita = ghiceste(eticheta, fel, True) or ""
		self._ghicire = None
		if self.sursa_ghicita:
			_jurnal("pista fara limba: limba ghicita dupa canal %s" % self.sursa_ghicita)
		else:
			self._ghicire = {"eticheta": eticheta, "fel": fel, "incercari": 0, "dupa": self._acum() + GHICIRE_DIN_NOU_S,
				"ghiceste": ghiceste}

	def _reiaGhicirea(self):
		g = self._ghicire
		acum = self._acum()
		if g is None or acum < g["dupa"]:
			return
		g["incercari"] += 1
		g["dupa"] = acum + GHICIRE_DIN_NOU_S
		try:
			limba = g["ghiceste"](g["eticheta"], g["fel"], False) or ""
		except Exception as e:
			_jurnal("ghicirea limbii: %s" % e.__class__.__name__)
			limba = ""
		if limba:
			self.sursa_ghicita = limba
			self._ghicire = None
			_jurnal("pista fara limba: limba ghicita dupa canal %s (la pagina)" % limba)
		elif g["incercari"] >= GHICIRE_INCERCARI:
			self._ghicire = None
			_jurnal("pista fara limba: limba nu se poate ghici, se traduce")

	def uitaPista(self):
		_EDGE.inchide()
		with self.lacat:
			self.pista += 1
			self.coada.clear()
			self.in_lucru.clear()
			self.abandonate.clear()
			self.context.clear()
		self._intarziate = 0
		self.sursa = ""
		self.sursa_ghicita = ""
		self._ghicire = None
		self.canal_oprit = False

	# ------------------------------------------------------------------ pages
	def laPagina(self, generatie, texte, fel=0, intarziere_ms=-1, cfg=None, rezerve=None, mesaj_lipsa=None, servicii_pregatite=None):
		"""kernel function. -> list of translations (from memory), True (comes via setTranslation; each awaited page receives
		a response, and giving up: setTranslation(gen, [])), None (not translating now: missing fields, pause after
		errors, no free service; kernel shows original with mark) or False (no text, already in target language,
		translation stopped on channel: clean original; motivFaraTraducere). cfg / reserves: configuration of
		main service and reserves (tests); default from settings."""
		self._mesajAmanat()
		if cfg is None:
			# TV off (after HDMI driver): no one reads, so nothing leaves to service (clean original)
			if _tvStins():
				return False
			lant = lantul()
			cfg = lant[0]
		else:
			lant = [cfg] + list(rezerve or ())
		pagina = [liniiElement(t) for t in texte]		# each element: its lines (dialogue remains on lines)
		if generatie:
			self.contor["pagini"] += 1
			self.generatie_afisata = generatie
		if not any(pagina):
			return False
		# services with missing fields are not used (and main without key: works first complete reserve);
		# each service only once
		folosite = []
		for r in lant:
			if r["serviciu"] in [c["serviciu"] for c in folosite]:
				continue
			pregatit = r["serviciu"] in servicii_pregatite if servicii_pregatite is not None else not ceLipseste(r)
			if pregatit:
				folosite.append(r)
		if not folosite:
			if generatie and not self.lipsa_spusa:
				self.lipsa_spusa = True
				self._mesaj(mesajConfigurareLipsa(cfg) if mesaj_lipsa is None else mesaj_lipsa)
			return None
		principal = cfg["serviciu"]
		lant = folosite
		cfg = lant[0]
		sursa = self.sursa
		if self.motivFaraTraducere(cfg["tinta"]):
			return False		# already in target language (and the one guessed by channel), or translation stopped on channel
		traduse = self._dinMemorie(lant, pagina)
		if traduse is not None:
			if generatie:
				self.contor["din_memorie"] += 1
				self.contor["la_timp"] += 1
				self._intarziate = 0
				self._tineMinte(pagina, traduse, None, u"memorie")
				_citesteNvidia(traduse, cfg["tinta"])
				self._context(pagina)
			return traduse
		if self.pauzaRamasa():
			return None			# pause after errors (e.g. 429): original with mark, immediately
		acum = self._acum()
		with self.lacat:
			liber = self._primulLiber(lant, acum)
		if liber is None:
			return None			# all services in chain wait after errors
		lipsa = []
		for linii in pagina:
			for l in linii:
				if l not in lipsa and self._randDinMemorie(lant, l) is None:
					lipsa.append(l)
		lucrare = Lucrare(cfg, sursa, lipsa, list(self.context), acum, inainte_=not generatie, lant=lant)
		lucrare.pista = self.pista
		if not generatie:
			lucrare.pagina_inainte = pagina
		lucrare.revizieModel = self._revizieModel
		lucrare.principal = principal
		# no awaited page is skipped (kernel queue shows them in order): only full queue (very slow server)
		# leaves oldest job, and its pages receive giving up immediately (original with mark)
		coada_max = MAX_COADA
		asteptare = self.asteptareMs()
		lasate = []
		with self.lacat:
			existenta = self.in_lucru.get(lucrare.cheie)
			if existenta is not None:
				lucrare = existenta
			else:
				self.in_lucru[lucrare.cheie] = lucrare
				self.coada.append(lucrare)
				while len(self.coada) > coada_max:
					veche = self.coada.popleft()
					self.in_lucru.pop(veche.cheie, None)
					if veche.asteptatori:
						self.contor["sarite"] += len(veche.asteptatori)
						lasate.extend(a[0] for a in veche.asteptatori)
			if generatie:
				lucrare.asteptatori.append((generatie, pagina, acum, asteptare))
			porneste = self.fire < MAX_IN_ZBOR and bool(self.coada)
			if porneste:
				self.fire += 1
		for g in lasate:
			self._renunta(g)
		if generatie:
			self._context(pagina)
			self._grabeste.set()		# page is on screen: thread no longer waits for batch window
		if porneste:
			self._pornesteFir()
		if self.trezire is not None:
			self.trezire.cereCeas(True)
		return bool(generatie)

	def dinAvans(self, texte, tinta):
		"""AVA2112A: the page of a film translated before its time (Components/HdsTraducereAvans.py), one text for each element, or
		None when it is not there"""
		a = self.avans
		if not a or a["tinta"] != tinta:
			return None
		randuri = [" ".join((t or u"").split()) for t in texte]
		rez = a["pagini"].get(tuple(randuri))
		if rez is None:
			# two lines at the same time on the screen: each by itself
			rez = [a["randuri"].get(r) if r else u"" for r in randuri]
			if None in rez:
				return None
		self.contor["pagini"] += 1
		self.contor["la_timp"] += 1
		self._intarziate = 0
		return list(rez)

	def _randDinMemorie(self, lant, rand):
		"""translation of a line from memory of any service in chain (in chain order), or None"""
		for c in lant:
			v = self.memorie.ia((cheieServiciu(c), c["tinta"], rand))
			if v is not None:
				return v
		return None

	def _dinMemorie(self, lant, pagina):
		"""translation of page (one text per element, lines joined with newline), or None if a line is missing;
		each line from memory of any service in chain"""
		if isinstance(lant, dict):
			lant = [lant]
		rez = []
		for linii in pagina:
			traduse = []
			for l in linii:
				v = self._randDinMemorie(lant, l)
				if v is None:
					return None
				traduse.append(v)
			rez.append(u"\n".join(traduse))
		return rez

	def _context(self, pagina):
		t = u" ".join(l for linii in pagina for l in linii)
		if t and (not self.context or self.context[-1] != t):
			self.context.append(t)

	def inainte(self, texte, cfg=None, rezerve=None):
		"""text ready before display (OCR): request leaves now, nothing comes back"""
		try:
			self.laPagina(0, texte, 2, 0, cfg, rezerve)
		except Exception as e:
			_jurnal("inainte: %s" % e)

	# ------------------------------------------------------------------ wires
	def _pornesteFir(self):
		t = threading.Thread(target=self._fir, name="HdsTraducere")
		t.daemon = True
		t.start()

	def _curataCoada(self, acum):
		"""locked: remove from queue what is no longer worth sending (page too old, request too old) or has
		no free service; kernel-awaited pages of removed tasks receive abandonment (abandoned, on enigma2
		thread in process); memory remains"""
		pastrate = deque()
		while self.coada:
			l = self.coada.popleft()
			if self._mergeTrimisa(l, acum) and self._primulLiber(l.lant, acum) is not None:
				pastrate.append(l)
				continue
			self.in_lucru.pop(l.cheie, None)
			if l.asteptatori:
				self.contor["sarite"] += len(l.asteptatori)
				self.abandonate.extend(a[0] for a in l.asteptatori if getattr(l, "pista", self.pista) == self.pista)
				if serverDinCasa(l.cfg):
					self._intarziate += 1		# the home server cannot keep up with subtitles
					self._serv_lent = l.cfg.get("serviciu")
		self.coada = pastrate

	def _iaLot(self, acum):
		"""under lock: first job in queue and those that can be appended to it (same language, same chain), at most
		MAX_RANDURI_CERERE rows -> Batch or None"""
		self._curataCoada(acum)
		if not self.coada:
			return None
		luate, randuri, pastrate = [], [], deque()
		maxim = MAX_RANDURI_CERERE
		if self.coada and self.coada[0].lant and self.coada[0].lant[0].get("serviciu") == SERVICIU_LOCAL and _Local is not None:
			maxim = _Local.MAX_RANDURI
		while self.coada:
			l = self.coada.popleft()
			noi = [t for t in l.texte if t not in randuri]
			if not luate or (l.semn == luate[0].semn and len(randuri) + len(noi) <= maxim):
				luate.append(l)
				randuri.extend(noi)
			else:
				pastrate.append(l)
		self.coada = pastrate
		lot = Lot(luate)
		lot.revizieModel = getattr(luate[0], "revizieModel", self._revizieModel)
		return lot

	def _fir(self):
		fereastra = FEREASTRA_LOT_MS / 1000.0
		while True:
			lot = None
			try:
				# once on boot: network and clock (at most PORNIRE_ASTEPTARE_S); pages left too old in the meantime are
				# removed by _clearQueue, with abandonment
				self._asteaptaPornirea()
				with self.lacat:
					acum = self._acum()
					self._curataCoada(acum)
					trezeste = bool(self.abandonate)
					gata = not self.coada
					if gata:
						self.fire -= 1
					else:
						primul = self.coada[0]
						# a timed request waits a bit, so rows arriving in the meantime can leave together; page on screen
						# does not (and a page arriving on screen during wait wakes the thread)
						ramas = 0 if primul.asteptatori else primul.facuta + fereastra - acum
				if trezeste and self.trezire is not None:
					self.trezire.trezeste()		# abandonments reach the kernel on the enigma2 thread (process)
				if gata:
					return
				if ramas > 0:
					# a mark left from a previous page does not shorten the current timed request window (one arriving between
					# clear and wait is lost without harm: page leaves anyway at the end of the window)
					self._grabeste.clear()
					self._grabeste.wait(min(ramas, fereastra))
				with self.lacat:
					lot = self._iaLot(self._acum())
				if lot is None:
					continue
				iesire = self._trimiteLot(lot)
			except Exception as e:
				# the thread (single one) must not die with threads = 1: translation would stop until reboot
				_jurnal("firul traducerii: %s: %s" % (e.__class__.__name__, e))
				if lot is None:
					with self.lacat:
						self.fire -= 1
						for l in list(self.coada):
							self.in_lucru.pop(l.cheie, None)
							self.abandonate.extend(a[0] for a in l.asteptatori if getattr(l, "pista", self.pista) == self.pista)	# abandonment, on the enigma2 thread
						self.coada.clear()
					if self.trezire is not None:
						self.trezire.trezeste()
					return
				iesire = (lot, None, EroareTraducere(E_RASPUNS, str(e)[:120]), 0, {})
			with self.lacat:
				self.rezultate.append(iesire)
			if self.trezire is not None:
				self.trezire.trezeste()

	def _cheieLibera(self, serv, idx, acum):
		"""check if a specific service key is free (not temporarily blocked); locked"""
		b = self.blocat_cheie.get((serv, idx))
		return b is None or (b[0] is not None and acum >= b[0])

	def _traduceLot(self, lot, cfg, termen):
		"""Translate and validate one attempt, including speech model retries."""
		rez = traduceAcum(cfg, list(lot.texte), lot.sursa, cfg["tinta"], lot.context, termen, self._trimite)
		verificaIntegral(cfg, lot.texte, rez, lot.sursa)
		return rez

	def _trimiteLot(self, lot, toate_cheile=None, executa=None, stop=None, termen_s=None):
		"""on thread: batch to the first free service in the chain; for each service, try available keys
		one by one starting from the last one that worked. On quote/key error, move to the next key of the same
		service. When all service keys are blocked, the request moves to the next free service in the chain. ->
		(batch, res, error, ms, info)"""
		info = {"treceri": [], "erori": [], "mesaj": None, "minute": 0, "pe_zi": None, "oprite": [], "revenite": []}
		eroare = None
		incercat = False
		# An old batch may still be queued or waiting for HTTP when a new model is saved.
		revizie = getattr(lot, "revizieModel", self._revizieModel)
		depasit = (lot, None, None, 0, {"netrimis": True})
		toate_cheile = chei().citeste_toate() if toate_cheile is None else toate_cheile
		for i, cfg in enumerate(lot.lant):
			serv = cfg["serviciu"]
			gemini = serv == "gemini" and executa is None
			model_rezerva = False
			termen = termen_s if termen_s is not None else self.termenMs() / 1000.0
			with self.lacat:
				acum = self._acum()
				if not self._liber(serv, acum):
					continue
				# After a timeout we don't hold the entire batch again on pause exit. With free
				# fallback we briefly test the chosen model. Without it, only on default model, we
				# try Flash instead of Lite, one request per batch, without changing settings.
				if gemini and acum < self._gemini_lent_pana:
					if self._primulLiber(lot.lant[i + 1:], acum) is not None:
						termen = min(termen, ASTEPTARE_MAXIMA_MS / 1000.0)
					elif (cfg.get("model") or MODEL_GEMINI_IMPLICIT) == MODEL_GEMINI_IMPLICIT:
						model_rezerva = True
						termen = min(termen, TERMEN_MINIM_MS / 1000.0)
			chei_serv = list(toate_cheile.get(serv) or [])
			if not chei_serv and cfg.get("cheie"):
				chei_serv = [cfg["cheie"]]
			if not chei_serv:
				chei_serv = [u""]
			with self.lacat:
				idx_start = self.cheie_activa.get(serv, 0)
			n_chei = len(chei_serv)
			chei_incercate = 0
			serviciu_reusit = False
			trimis = False		# TRS1912A: this service really got a request (an earlier service's error is not its own)
			while chei_incercate < n_chei:
				if stop is not None and stop.is_set():
					return (lot, None, None, 0, info)
				idx_curent = (idx_start + chei_incercate) % n_chei
				chei_incercate += 1
				acum = self._acum()
				with self.lacat:
					if revizie != self._revizieModel:
						return depasit
					if not self._cheieLibera(serv, idx_curent, acum):
						continue
				incercat = True
				trimis = True
				cfg_curent = dict(cfg)
				if model_rezerva:
					cfg_curent["model"] = MODEL_GEMINI_REZERVA
				if chei_serv[idx_curent]:
					cfg_curent["cheie"] = chei_serv[idx_curent]
				inceput = self._acum()
				try:
					if executa is not None:
						rez = executa(cfg_curent, termen)
					else:
						rez = self._traduceLot(lot, cfg_curent, termen)
				except EroareTraducere as e:
					eroare = _curataEroare(e, chei_serv)
				except Exception as e:
					eroare = EroareTraducere(E_RASPUNS, faraSecrete(str(e), chei_serv)[:120])
				else:
					with self.lacat:
						if gemini and not model_rezerva:
							self._gemini_lent_pana = 0.0
						if revizie != self._revizieModel:
							return depasit
						if cfg_curent.get("integral"):
							self.eroare_integrala = {}
						self.caderi.pop(serv, None)
						self.blocat.pop(serv, None)
						self.refuzuri.pop(serv, None)
						self.blocat_cheie.pop((serv, idx_curent), None)
						self.refuzuri_cheie.pop((serv, idx_curent), None)
						self.cheie_activa[serv] = idx_curent
						if self.oprite.pop(serv, None) is not None:
							info["revenite"].append(serv)
					lot.cfg = cfg_curent
					return (lot, rez, None, int((self._acum() - inceput) * 1000), info)
				info["erori"].append((cfg_curent, eroare))
				with self.lacat:
					if revizie != self._revizieModel:
						return depasit
					if cfg_curent.get("integral"):
						self.eroare_integrala = {"serviciu": serv, "fel": eroare.fel, "http": eroare.cod}
					acum = self._acum()
					if gemini and not model_rezerva and eroare.fel == E_TERMEN:
						self._gemini_lent_pana = acum + PAUZA_S
					if eroare.fel in (E_COTA, E_CHEIE):
						refuzuri_cheie = 1
						if eroare.fel == E_CHEIE:
							refuzuri_cheie = self.refuzuri_cheie[(serv, idx_curent)] = self.refuzuri_cheie.get((serv, idx_curent), 0) + 1
						durata_ch = durataBlocarii(eroare, serv, True, 1, refuzuri_cheie)
						if durata_ch is None or durata_ch > 0:
							self.blocat_cheie[(serv, idx_curent)] = (None if durata_ch is None else acum + durata_ch, eroare.fel, bool(eroare.pe_zi))
				if eroare.fel not in (E_COTA, E_CHEIE):
					break
			# If we reached here (and a request was sent to this service), the service failed
			if eroare is not None and trimis:
				with self.lacat:
					if revizie != self._revizieModel:
						return depasit
					acum = self._acum()
					self.caderi[serv] = self.caderi.get(serv, 0) + 1
					refuzuri = 1
					if eroare.fel == E_CHEIE:
						refuzuri = self.refuzuri[serv] = self.refuzuri.get(serv, 0) + 1
					urmator = None
					for c in lot.lant[i + 1:]:
						if self._liber(c["serviciu"], acum):
							urmator = c
							break
					# If Flash failed as well (for example HTTP 503), the pause already starts at the second batch (FAZ1612D).
					durata = durataBlocarii(eroare, serv, urmator is not None or model_rezerva, self.caderi[serv], refuzuri)
					if serv == "gemini" and executa and eroare.fel == E_COTA and n_chei > 1:
						# One key can regain a model before the last key tried.
						termene = [self.blocat_cheie.get((serv, k)) for k in range(n_chei)]
						if all(b and b[0] is not None for b in termene):
							durata = max(0, min(b[0] for b in termene) - acum)
							eroare.pe_zi = all(b[2] for b in termene)
					integral_esec = bool(cfg_curent.get("integral") and eroare.fel == E_RASPUNS)
					if integral_esec and self.caderi[serv] >= CADERI_MAXIME:
						# PRP2112A: one unusable answer goes at once to the next service and holds nobody; only several
						# in a row rest the service
						durata = max(durata or 0, PAUZA_COTA_S)
					if durata is None or durata > 0:
						# A 402 also blocks the service for a long time, but it's not the Groq daily limit.
						pe_zi = bool(eroare.pe_zi and (serv != "groq" or eroare.cod == 429))
						self.blocat[serv] = (None if durata is None else acum + durata, eroare.fel, pe_zi)
					if eroare.fel == E_CHEIE and opritDupaRefuzuri(refuzuri) and serv not in self.oprite:
						self.oprite[serv] = {"ora": time.strftime("%H:%M:%S"), "refuzuri": refuzuri, "cod": eroare.cod,
							"detaliu": getattr(eroare, "detaliu", u"") or (u"HTTP %d" % eroare.cod if eroare.cod else u"")}
						info["oprite"].append(serv)
					if eroare.fel == E_COTA and eroare.pe_zi:
						info["pe_zi"] = serv
						if serv == "groq" and eroare.cod == 429:
							info["cota_groq"] = eroare.text
					# TRS1912A (Eduard 19.12 20:07): ANY failure (limit, no right, bad key, 402, 404 model, 5xx,
					# timeout, network, broken answer) goes on at once to the next free service; the failed one is
					# held only as long as durataBlocarii says (0 = not held, tried again with the next batch)
					if urmator is None:
						break
					info["treceri"].append({"ora": time.strftime("%H:%M:%S"), "de_la": serv, "la": urmator["serviciu"],
						"motiv": eroare.fel, "pe_zi": bool(eroare.pe_zi)})
		else:
			# If no request was attempted because all keys were blocked
			if not incercat:
				pass
		with self.lacat:
			acum = self._acum()
			if revizie != self._revizieModel:
				return depasit
			if incercat and self._primulLiber(lot.lant, acum) is None:
				ramase = [b[0] - acum for b in (self.blocat.get(c["serviciu"]) for c in lot.lant) if b and b[0] is not None]
				pauza = min(ramase) if ramase else PAUZA_S
				self.pauza_pana = acum + pauza
				for l in list(self.coada):
					self.in_lucru.pop(l.cheie, None)
					self.abandonate.extend(a[0] for a in l.asteptatori if getattr(l, "pista", self.pista) == self.pista)
				self.coada.clear()
				motive = [self.blocat.get(c["serviciu"]) for c in lot.lant]
				if info["pe_zi"]:
					info["mesaj"] = "zi"
				elif all(m and m[1] == E_COTA and not m[2] for m in motive):
					info["mesaj"] = "cota"
				elif not ramase:
					info["mesaj"] = "setari"
				else:
					info["mesaj"] = "minute"
					info["minute"] = max(1, int(round(pauza / 60.0)))
		if not incercat:
			info["netrimis"] = True
		return (lot, None, eroare, 0, info)

	def _mergeTrimisa(self, l, acum):
		"""an expected page leaves whenever it is still requested (the core shows them all, in order: one replaced on screen
		by a newer one is not skipped), as long as it is not older than PAGINA_VECHE_S; a request in time, INAINTE_VECHE_S"""
		if l.asteptatori:
			return any(acum - a[2] < PAGINA_VECHE_S for a in l.asteptatori)
		return acum - l.facuta < INAINTE_VECHE_S

	def asteapta(self, termen_s=5.0):
		"""probes: until nothing is in progress, then process()"""
		sfarsit = time.monotonic() + termen_s
		while time.monotonic() < sfarsit:
			with self.lacat:
				gata = not self.coada and self.fire == 0 and self.probe == 0
			if gata:
				break
			time.sleep(0.01)
		self.proceseaza()

	# ------------------------------------------------------------------ results (thread enigma2)
	def _renuntaLaAbandonate(self):
		"""enigma2 thread: pages left on thread (_clearQueue, all services down) receive abandonment"""
		with self.lacat:
			lasate = list(self.abandonate)
			self.abandonate.clear()
		for g in lasate:
			self._renunta(g)

	def proceseaza(self):
		self._renuntaLaAbandonate()
		while True:
			with self.lacat:
				if not self.rezultate:
					gol = not self.coada and self.fire == 0 and self.probe == 0 and not self.abandonate
					break
				lot, rez, eroare, ms, info = self.rezultate.popleft()
				if lot is not _PROBA:
					for l in lot.lucrari:
						if self.in_lucru.get(l.cheie) is l:
							self.in_lucru.pop(l.cheie, None)
			if lot is _PROBA:
				self._gataProba(rez, eroare, ms, info)
				continue
			if any(getattr(l, "pista", self.pista) != self.pista for l in lot.lucrari):
				continue
			if info.get("netrimis") or getattr(lot, "revizieModel", self._revizieModel) != self._revizieModel:
				# No provider was available or the batch belongs to an earlier model.
				self._raspundePaginilor(lot)
				continue
			self.contor["cereri"] += 1
			for cfg, e in info.get("erori", ()):
				self._numaraEroarea(cfg, e)
			for tr in info.get("treceri", ()):
				self.contor["treceri"].append(tr)
				_jurnal("trecere de la %s la %s (%s)" % (tr["de_la"], tr["la"], tr["motiv"]))
			for serv in info.get("revenite", ()):
				_jurnal("%s merge din nou (cheia nu mai e refuzata)" % serv)
				self.oprit_spus.discard(serv)
			for serv in info.get("oprite", ()):
				# TRS1912A: while another service translated the batch, a stopped one is only logged (status in web
				# and on the settings screen); the TV message comes only when the whole chain fails
				self._spuneOprit(serv, mesaj=eroare is not None)
			if eroare is None:
				self._reusita(lot, rez, ms)
			else:
				self._eroare(lot, eroare, info)
		self._renuntaLaAbandonate()
		if gol and self.trezire is not None:
			self.trezire.cereCeas(False)

	def _renunta(self, generatie):
		"""kernel no longer awaits page translation: its original, with mark (setTranslation with empty list)"""
		w = self.widget
		if w is None or not generatie:
			return
		try:
			# SUB1912A: also for a station subtitle read by speech (HdsVorbireTV): the original with the mark, never the
			# error text in place of the line (before: "Gemini ... (HTTP 503) ... the untranslated text stays hidden"
			# on screen and read aloud by the dub; Eduard 18.12 20:04)
			w.setTranslation(generatie, [])
		except Exception as e:
			_jurnal("setTranslation: %s" % e)

	def _raspundePaginilor(self, lot):
		"""batch not translated: its pages receive translation from memory, if it arrived in the meantime via another path, otherwise
		abandonment"""
		for l in lot.lucrari:
			for generatie, pagina, _afisata, _asteptare in l.asteptatori:
				traduse = self._dinMemorie(l.lant, pagina)
				if traduse is not None:
					self._puneInNucleu(generatie, traduse)
				else:
					self._renunta(generatie)

	def _reusita(self, lot, rez, ms):
		self.mesaj_spus = False
		self._esecuri = 0
		self._esec_de_la = None
		self._ms.append(ms)
		self.media_ms = ms if self.media_ms is None else 0.8 * self.media_ms + 0.2 * ms
		self.contor["ms_max"] = ms if self.contor["ms_max"] is None else max(self.contor["ms_max"], ms)
		self.contor["randuri"] += len(rez)
		cfg = lot.cfg
		serv = cfg["serviciu"]
		ps = self.contor["pe_servicii"]
		ps[serv] = ps.get(serv, 0) + len(rez)
		if serv != lot.principal:
			self.contor["pe_rezerva"] += 1
		sv = cheieServiciu(cfg)
		for t, tr in zip(lot.texte, rez):
			self.memorie.pune((sv, cfg["tinta"], t), tr)
		self._puneAsteptarea()
		acum = self._acum()
		for lucrare in lot.lucrari:
			# Anticipation does not change the display moment nor the translation result.
			dub = sys.modules.get("Components.HdsDublaj")
			if dub and getattr(lucrare, "pagina_inainte", None) and lucrare.pista == self.pista:
				try:
					tr = self._dinMemorie(lucrare.lant, lucrare.pagina_inainte)
					if tr:
						dub.pagina(tr, 1)
				except Exception as exc:
					_jurnal("dublaj: %s" % type(exc).__name__)
			for generatie, pagina, afisata, asteptare in lucrare.asteptatori:
				traduse = self._dinMemorie(lucrare.lant, pagina)
				if traduse is None:
					self._renunta(generatie)		# a row without translation (does not happen): original with mark
					continue
				intarziere = int((acum - afisata) * 1000)
				if intarziere > asteptare + 100:
					# kernel deadline passed: original with mark is already there, and translation is not placed over
					# it (remains in memory for a retry)
					self.contor["sarite"] += 1
					self._tineMinte(pagina, traduse, ms, u"sarita")
					self._intarziate = self._intarziate + 1 if intarziere > pragLent(serv) else 0
					self._serv_lent = serv
					continue
				# arrived while screen was waiting empty: original was not seen
				self.contor["la_timp"] += 1
				self.contor["in_asteptare"] += 1
				self._tineMinte(pagina, traduse, ms, u"serviciu" if serv == lot.principal else u"rezerva")
				self._puneInNucleu(generatie, traduse)
				self._intarziate = self._intarziate + 1 if intarziere > pragLent(serv) else 0
				self._serv_lent = serv
		self._spuneDacaELent()

	def _spuneDacaELent(self):
		"""many pages in a row translated too late (or skipped): a message once, with advice"""
		if self._intarziate >= PAGINI_LENTE and not self.lent_spus:
			self.lent_spus = True
			medie = int(self.media_ms or 0)
			if getattr(self, "_serv_lent", None) == SERVICIU_LOCAL and _Local is not None:
				# no exchange server on receiver: speed test is redone (with receiver loaded); if slow,
				# service is set aside and others in the chain work
				_jurnal("traducerea pe receptor vine prea tarziu (media %d ms): refac proba de viteza" % medie)
				_Local.remasoara(limbaTinta())
				return
			# SUB1912A: the message names the service that was really slow (on the Viper it said "the server" and
			# advised Gemini while the chosen service was Gemini and the slow one the home server from a copied
			# setting); a home server keeps the advice to pick an internet service, any other one gets a reserve.
			serv = getattr(self, "_serv_lent", None)
			_jurnal("traducerea vine prea tarziu (%s, media %d ms)" % (serv or "?", medie))
			secunde = (u"%.1f s" % (medie / 1000.0)).replace(".", ",")
			if not serv:
				text = _t("Traducerea subtitrărilor vine prea târziu: serverul răspunde în %s, în medie. Alege un "
					"serviciu din internet (Gemini, gratuit, fără card) sau un model mai mic.") % secunde
			elif serv in CU_ADRESA and adresaInCasa(adresaServiciului(serv)):
				text = _t("Traducerea subtitrărilor vine prea târziu: serverul din casă (%s) răspunde în %s, în medie. "
					"Alege un serviciu din internet (Gemini, gratuit, fără card) sau un model mai mic.") % (
					numeServiciu(serv), secunde)
			else:
				text = _t("Traducerea subtitrărilor vine prea târziu: %s răspunde în %s, în medie. Pune un serviciu de "
					"rezervă mai rapid sau alege altul în Traducerea subtitrărilor.") % (numeServiciu(serv), secunde)
			self._mesaj(text)

	def _numaraEroarea(self, cfg, eroare):
		fel = eroare.fel if eroare.fel in FELURI_EROARE else E_RASPUNS
		self.contor["erori"][fel] += 1
		self.contor["ultima_eroare"] = {"fel": fel, "text": eroare.text, "cod": eroare.cod,
			"ora": time.strftime("%H:%M:%S"), "serviciu": cfg["serviciu"], "detaliu": getattr(eroare, "detaliu", u"")}
		_jurnal("%s: eroare %s%s" % (cfg["serviciu"], fel, (" (HTTP %s)" % eroare.cod) if eroare.cod else ""))

	def _eroare(self, lot, eroare, info=None):
		"""all batch attempts failed (counter is made in _countError); message on TV once until success
		or settings change. Batch pages receive abandonment immediately (original with mark),
		do not wait for kernel deadline."""
		info = info or {}
		self._raspundePaginilor(lot)
		fel = eroare.fel if eroare.fel in FELURI_EROARE else E_RASPUNS
		if fel == E_TERMEN and any(l.asteptatori for l in lot.lucrari):
			self._intarziate += 1
			self._serv_lent = getattr(lot, "principal", None)
			self._spuneDacaELent()
		fel_mesaj = info.get("mesaj")
		if not fel_mesaj and fel in (E_RETEA, E_TERMEN, E_RASPUNS):
			fel_mesaj = "eroare"
		if info.get("oprite"):
			# message of service stopped after key refusals (_sayStopped) already says what happened and what to do
			self.mesaj_spus = True
			return
		if fel_mesaj in ("cota", "zi"):
			sfat = _t("Ca să continui acum, adaugă un serviciu de rezervă în „Traducerea subtitrărilor”.")
			if fel_mesaj == "cota":
				sfat = _t("Sunt prea multe cereri de traducere. Reîncerc automat după pauza cerută de serviciu.") + u" " + sfat
			# Keep the latest service diagnostic even when a repeated popup is suppressed.
			if fel == E_COTA and self.contor.get("ultima_eroare"):
				self.contor["ultima_eroare"]["text"] = eroare.text + u" " + sfat
		if not fel_mesaj or self.mesaj_spus:
			return
		# SUB1912A: a transient failure of the whole chain (network, deadline, HTTP 5xx; also when it pauses the services
		# for a minute) is told only when it lasts: ESECURI_MESAJ batches and ESEC_MESAJ_S without any success. Before,
		# the pause message came at the first HTTP 503 (Eduard 18.12 20:07: "only if ALL services fail for a while").
		trecator = fel_mesaj == "eroare" or (fel in (E_RETEA, E_TERMEN, E_RASPUNS) and fel_mesaj not in ("zi", "setari",
			"cota"))
		if trecator:
			acum = self._acum()
			self._esecuri = getattr(self, "_esecuri", 0) + 1
			if getattr(self, "_esec_de_la", None) is None:
				self._esec_de_la = acum
		self.mesaj_spus = True
		if fel_mesaj == "cota":
			text = sfat
		elif fel_mesaj == "eroare":
			text = _t("Traducerea nu a reușit: %s Reîncerc automat.") % eroare.text
		elif fel_mesaj == "zi":
			# PRP2112A: once for each quota period (HdsCoteSpuse), also after a restart of the interface
			from Components import HdsCoteSpuse
			b = self.blocat.get(info["pe_zi"])
			secunde = max(120, b[0] - self._acum()) if b and b[0] is not None else LIMITA_ZI_S
			if not HdsCoteSpuse.prima(info["pe_zi"], secunde):
				return
			if info.get("cota_groq"):
				self._propuneAltServiciu(info["cota_groq"])
				return
			text = HdsCoteSpuse.text(numeServiciu(info["pe_zi"]), secunde)
			if "azure" not in [c["serviciu"] for c in lot.lant]:
				text += u" " + _t("De exemplu Azure Translator: Free F0, 2.000.000 de caractere pe lună, gratuit.")
		elif fel_mesaj == "setari":
			text = _t("Traducerea subtitrărilor s-a oprit până schimbi setările: %s") % eroare.text
		elif (info.get("minute") or 1) == 1:
			text = _t("Traducerea subtitrărilor s-a oprit un minut: %s") % eroare.text
		else:
			text = _t("Traducerea subtitrărilor s-a oprit %d minute: %s") % (info["minute"], eroare.text)
		# "eroare": both ESECURI_MESAJ batches and ESEC_MESAJ_S, as before; a pause of the chain (CADERI_MAXIME failures
		# in a row, or one long pause at a 5xx): either of them
		if trecator and ((self._esecuri < ESECURI_MESAJ or acum - self._esec_de_la < ESEC_MESAJ_S) if fel_mesaj == "eroare"
				else (self._esecuri < ESECURI_MESAJ and acum - self._esec_de_la < ESEC_MESAJ_S)):
			# not yet: kept, shown by _mesajAmanat if no translation succeeds until then (the paused services make no
			# new failures, so waiting for the next one would never tell it)
			self.mesaj_spus = False
			self._mesaj_amanat = text
			return
		self._mesaj_amanat = None
		self._mesaj(text)

	def _mesajAmanat(self):
		"""SUB1912A: the kept message of a failed chain, once, when ESEC_MESAJ_S passed without any success (a success
		clears _esec_de_la and with it the message)"""
		text = getattr(self, "_mesaj_amanat", None)
		if not text:
			return
		de_la = getattr(self, "_esec_de_la", None)
		if de_la is None or self.mesaj_spus:
			self._mesaj_amanat = None
			return
		acum = self._acum()
		if acum - de_la >= ESEC_MESAJ_S and (self._esecuri >= ESECURI_MESAJ or self._toateBlocate(acum)):
			self._mesaj_amanat = None
			self.mesaj_spus = True
			self._mesaj(text)

	def _toateBlocate(self, acum):
		"""no service of the chain can take a request now (all wait after errors); a single failure followed by a
		silence is not a failed chain"""
		try:
			lant = lantul()
			with self.lacat:
				return bool(lant) and not any(self._liber(c["serviciu"], acum) for c in lant)
		except Exception as e:
			_jurnal("lantul blocat: %s" % e.__class__.__name__)
			return False

	def _spuneOprit(self, serv, mesaj=True):
		"""enigma2 thread: service just stopped after key refusals: log and message on TV, once (until
		settings changed or until it works again); no second message in the same failure episode; mesaj=False (another
		service translated): log only"""
		o = self.oprite.get(serv)
		if o is None:
			return
		_jurnal("%s oprit: cheia refuzata de %d ori la rand (%s); se reincearca o data pe ora" % (serv, o["refuzuri"],
			o.get("detaliu") or "?"))
		if not mesaj or serv in self.oprit_spus:
			return
		self.oprit_spus.add(serv)
		if self.mesaj_spus:
			return
		self._mesaj(textOprit(serv, o["refuzuri"], o.get("detaliu")) + u" " + textCeFaciRefuz(serv))

	def opriteLista(self, lant=None):
		"""services stopped after key refusals, in chain order (those outside at the end), for web and screen:
		[{service, name, time, refusals, detail, text, ce_faci, reincearca_s}], without keys"""
		with self.lacat:
			oprite = dict((k, dict(v)) for k, v in self.oprite.items())
			blocat = dict(self.blocat)
		ordine = [c["serviciu"] for c in (lant or [])]
		ordine += sorted(k for k in oprite if k not in ordine)
		acum = self._acum()
		rez = []
		for serv in ordine:
			o = oprite.get(serv)
			if o is None:
				continue
			b = blocat.get(serv)
			ramas = int(round(b[0] - acum)) if b and b[0] is not None and b[0] > acum else 0
			rez.append({"serviciu": serv, "nume": numeServiciu(serv), "ora": o.get("ora"), "refuzuri": o["refuzuri"],
				"detaliu": o.get("detaliu") or u"", "text": textOprit(serv, o["refuzuri"], o.get("detaliu")),
				"ce_faci": textCeFaciRefuz(serv), "reincearca_s": ramas})
		return rez

	def _puneAsteptarea(self):
		w = self.widget
		if w is not None:
			try:
				w.setTranslationWait(self.asteptareMs())
			except Exception:
				pass

	def _puneInNucleu(self, generatie, traduse):
		HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
		if HdsVorbireTV is not None:
			# SUB1912A: a page of a native reading that is gone (zap, seek, another track) stays skipped; a current page
			# always gets its translation, also when the speech side does not take it (a translation equal to the
			# original, an empty row): before, it got no setTranslation at all and stayed blank until the kernel
			# timeout (phoenix HD, TTX 777)
			veche = _paginaNativaVeche(HdsVorbireTV, generatie)
			HdsVorbireTV.rezultatNativ(generatie, traduse)
			if veche:
				return
		w = self.widget
		if w is None:
			return
		try:
			w.setTranslation(generatie, traduse)
			if generatie and generatie == self.generatie_afisata:
				_citesteNvidia(traduse, limbaTinta())
		except Exception as e:
			_jurnal("setTranslation: %s" % e)

	def _tineMinte(self, pagina, traduse, ms, de_unde):
		self.contor["ultimele"].append({"ora": time.strftime("%H:%M:%S"),
			"original": u" / ".join(l for linii in pagina for l in linii),
			"traducere": u" / ".join(t.replace(u"\n", u" / ") for t in traduse if t), "ms": ms, "de_unde": de_unde})

	def _propuneAltServiciu(self, text):
		def raspuns(da):
			if da:
				from Screens.HdsTraducereSubtitrari import HdsTraducereSubtitrari
				Notifications.AddNotification(HdsTraducereSubtitrari, alege_serviciu=True)
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			intrebare = text + u" " + _t("Vrei să alegi alt serviciu de traducere?")
			Notifications.AddNotificationWithCallback(raspuns, MessageBox, intrebare, type=MessageBox.TYPE_YESNO,
				default=False, timeout=secundeMesaj(intrebare), timeout_default=False)
		except Exception:
			self._mesaj(text)

	def _mesaj(self, text):
		_jurnal("mesaj pe televizor")
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text, MessageBox.TYPE_INFO, secundeMesaj(text), "HdsTraducereSubtitrari")
		except Exception as e:
			_jurnal("mesajul nu s-a putut arata: %s" % e)

	# ------------------------------------------------------------------ test
	def proba(self, laRezultat=None, cfg=None):
		""""Test translation": a test phrase sent to the chosen service, on a separate thread; laRezultat(dict) on thread
		enigma2. Returns False if it cannot start (missing fields: response comes immediately). One test at a time: while
		one is in progress (from TV or web), another does not start; its response also reaches the new one. The test only
		tries the chosen service (does not switch to reserves)."""
		cfg = dict(cfg or configuratia())
		with self.lacat:
			in_lucru = self.probe > 0
		if in_lucru and self.ultima_proba is not None:
			if cfg != getattr(self, "_cfgProba", None):
				if laRezultat is not None:
					laRezultat({"stare": "eroare", "fel": E_RASPUNS,
						"traducere": _t("Another translation test is running. Wait for it to finish and save again.")})
				return False
			vechi = self.ultima_proba.get("laRezultat")
			if laRezultat is not None and laRezultat is not vechi:
				def ambele(rez, a=vechi, b=laRezultat):
					for f in (a, b):
						if f is not None:
							f(rez)
				self.ultima_proba["laRezultat"] = ambele
			return True
		self._cfgProba = cfg
		texte, sursa = frazaProba(cfg["tinta"])
		self.ultima_proba = {"stare": "lucru", "original": u" ".join(texte), "traducere": u"", "ms": None,
			"serviciu": numeServiciu(cfg["serviciu"]), "ora": time.strftime("%H:%M:%S"), "laRezultat": laRezultat}
		lipsa = textCeLipseste(cfg)
		if lipsa:
			self._gataProba(None, EroareTraducere(E_LIPSA, lipsa), None)
			return False
		termen = TERMEN_MAXIM_MS / 1000.0

		def lucru():
			inceput = self._acum()
			try:
				rez = traduceAcum(cfg, texte, sursa, cfg["tinta"], (), termen, self._trimite,
					fel="proba" if cfg["serviciu"] in ("propriu", "google_gratuit") else "subtitrari")
				rez = faraSecrete(rez, (cfg.get("cheie"),))
				iesire = (_PROBA, rez, None, int((self._acum() - inceput) * 1000),
					{"temporara": bool(cfg.get("_temporara"))})
			except EroareTraducere as e:
				_curataEroare(e, (cfg.get("cheie"),))
				gasita, toate = None, False
				if cfg["serviciu"] == "azure" and e.cod == 401:
					gasita, toate = self._cautaRegiunea(cfg, texte, sursa)
				if gasita is not None:
					regiune, rez, ms = gasita
					rez = faraSecrete(rez, (cfg.get("cheie"),))
					iesire = (_PROBA, rez, None, ms, {"regiune": regiune,
						"temporara": bool(cfg.get("_temporara"))})
				else:
					if cfg["serviciu"] == "azure" and e.cod == 401:
						# all regions refused: the key or resource (subscription), not the region; otherwise search stopped
						# at another error and the message with key or region remains
						e.text = textAzureToateRegiunile() if toate else textRegiuneAzure(True)
						e.args = (e.text,)
					iesire = (_PROBA, None, e, int((self._acum() - inceput) * 1000), None)
			except Exception as e:
				iesire = (_PROBA, None, EroareTraducere(E_RASPUNS, faraSecrete(str(e), (cfg.get("cheie"),))[:120]), None, None)
			with self.lacat:
				self.rezultate.append(iesire)
				self.probe -= 1
			if self.trezire is not None:
				self.trezire.trezeste()

		with self.lacat:
			self.probe += 1
		t = threading.Thread(target=lucru, name="HdsTraducereProba")
		t.daemon = True
		t.start()
		if self.trezire is not None:
			self.trezire.cereCeas(True)
		return True

	def _cautaRegiunea(self, cfg, texte, sursa):
		"""on the test thread: Azure refused the key (401): try Global and regions from REGIUNI_AZURE (short requests, nothing
		in log about the key) -> ((region, translation, ms) for the first one that works, or None; all): all = True when
		every region responded the same 401 (key or resource is to blame, not the region)"""
		incercate = 0
		for cod, nume in REGIUNI_AZURE:
			if cod == (cfg.get("regiune") or ""):
				continue
			inceput = self._acum()
			try:
				rez = traduceAcum(dict(cfg, regiune=cod), texte, sursa, cfg["tinta"], (), TERMEN_REGIUNE_S, self._trimite)
			except EroareTraducere as e:
				if e.cod != 401:
					_jurnal("proba: cautarea regiunii oprita la %s%s" % (e.fel,
						(" (HTTP %s)" % e.cod) if e.cod else ""))
					return None, False		# other error (network, quota): no point anymore
				incercate += 1
				continue
			except Exception:
				return None, False
			_jurnal("proba: regiunea Azure gasita")
			return (cod, rez, int((self._acum() - inceput) * 1000)), False
		_jurnal("proba: Azure refuza cheia in toate cele %d regiuni incercate" % (incercate + 1))
		return None, incercate > 0

	def _puneRegiunea(self, regiune):
		"""on enigma2 thread: region found at probe, put in settings and saved"""
		try:
			s = initConfig()
			s.regiune.value = regiune
			s.regiune.save()
			from Components.config import configfile
			configfile.save()
		except Exception as e:
			_jurnal("regiunea nu s-a salvat: %s" % e)

	def _gataProba(self, rez, eroare, ms, info=None):
		p = self.ultima_proba or {}
		temporara = bool(info and info.get("temporara"))
		if eroare is None:
			p.update({"stare": "ok", "traducere": u" ".join(rez), "ms": ms})
			if info and info.get("regiune") is not None:
				regiune = info["regiune"]
				if not temporara:
					self._puneRegiunea(regiune)
				nume = dict(REGIUNI_AZURE).get(regiune, regiune)
				p["regiune_gasita"] = regiune
				p["nota"] = _t("Am găsit regiunea: %s (%s).") % (regiune or u"global", nume)
			if not temporara:
				self.setariSchimbate()
			if ms is not None and not temporara:
				self.media_ms = ms if self.media_ms is None else 0.8 * self.media_ms + 0.2 * ms
		else:
			p.update({"stare": "eroare", "traducere": eroare.text, "ms": ms, "fel": eroare.fel,
				"detaliu": getattr(eroare, "detaliu", u"") or u""})
			_jurnal("proba: eroare %s%s" % (eroare.fel, (" (HTTP %s)" % eroare.cod) if eroare.cod else ""))
		self.ultima_proba = p
		f = p.get("laRezultat")
		if f is not None:
			try:
				f(dict((k, v) for k, v in p.items() if k != "laRezultat"))
			except Exception as e:
				_jurnal("proba: %s" % e)

	# ------------------------------------------------------------------ state
	def stareLant(self, lant=None):
		"""services in the chain, in order, without keys: [{service, name, reserve, missing, lipsa_text, used, status
		("running", "waiting", "refused" = stopped after key refusals, retries itself once per hour, "settings" = until
		settings change, "missing" = missing fields), asteapta_s, reason, pe_zi, refusals (consecutive), text and
		ce_faci (at "refused")}]"""
		lant = lant if lant is not None else lantul()
		acum = self._acum()
		rez = []
		with self.lacat:
			blocat = dict(self.blocat)
			refuzuri = dict(self.refuzuri)
			oprite = dict((k, dict(v)) for k, v in self.oprite.items())
		for i, c in enumerate(lant):
			serv = c["serviciu"]
			lipsa = ceLipseste(c)
			b = blocat.get(serv)
			if c.get("chei_in_curs"):
				st, ramas = "in_lucru", None
			elif lipsa:
				st, ramas = "lipsa", None
			elif b is not None and b[0] is None:
				st, ramas = "setari", None
			elif serv in oprite:
				st, ramas = "refuzat", int(round(b[0] - acum)) if b is not None and acum < b[0] else 0
			elif b is not None and acum < b[0]:
				st, ramas = "asteapta", int(round(b[0] - acum))
			else:
				st, ramas = "merge", None
			x = {"serviciu": serv, "nume": numeServiciu(serv), "rezerva": i > 0,
				"lipsa": lipsa, "lipsa_text": textCeLipseste(c) if lipsa else u"", "folosit": not lipsa, "stare": st,
				"asteapta_s": ramas, "motiv": b[1] if b and st in ("asteapta", "setari", "refuzat") else None,
				"pe_zi": bool(b and b[2] and st == "asteapta"), "refuzuri": refuzuri.get(serv, 0)}
			if st == "refuzat":
				o = oprite[serv]
				x["text"] = textOprit(serv, o["refuzuri"], o.get("detaliu"))
				x["ce_faci"] = textCeFaciRefuz(serv)
				x["detaliu"] = o.get("detaliu") or u""
				x["refuzuri_oprire"] = o["refuzuri"]		# how many refusals stopped it (refusals increases at re-verifications)
			rez.append(x)
		return rez

	def stare(self):
		s = initConfig()
		lant = lantul(s)
		cfg = lant[0]
		c = self.contor
		ms = list(self._ms)
		proba = dict((k, v) for k, v in (self.ultima_proba or {}).items() if k != "laRezultat") or None
		servicii = self.stareLant(lant)
		lucreaza = u""
		if not self.pauzaRamasa():
			for x in servicii:
				if x["stare"] == "merge":
					lucreaza = x["serviciu"]
					break
		tv_stins = _tvStins()
		return {
			"pornit": bool(s.pornit.value),
			"diagnostic": diagnosticPornire(s),
			"diagnostic_serviciu": diagnosticServiciuHds(lant, s, servicii),
			# TV off: nothing is translated (laPagina), so the counter stops; phrase for screen and web
			"tv_stins": tv_stins,
			"tv_stins_text": _t(TEXT_TV_STINS) if tv_stins else u"",
			"serviciu": cfg["serviciu"],
			"serviciu_nume": numeServiciu(cfg["serviciu"]),
			"rezerve": rezerve(s),
			"lant": servicii,
			"lucreaza": lucreaza,
			"lucreaza_nume": numeServiciu(lucreaza) if lucreaza else u"",
			"tinta": cfg["tinta"],
			"tinta_nume": numeLimba(cfg["tinta"]),
			"lipsa": ceLipseste(cfg),
			"lipsa_text": textCeLipseste(cfg),
			"chei": chei().stare(),
			"pauza_s": self.pauzaRamasa(),
			"memorie": len(self.memorie),
			"media_ms": int(self.media_ms) if self.media_ms is not None else None,
			"asteptare_ms": self.asteptareMs(),
			"citire": dict(zip(("baza_ms", "pe_semn_ms", "minim_ms", "maxim_ms"), timpCitire(s))),
			"termen_ms": self.termenMs(),
			"contor": {
				"pagini": c["pagini"], "din_memorie": c["din_memorie"], "la_timp": c["la_timp"],
				"dupa_afisare": c["dupa_afisare"], "sarite": c["sarite"], "cereri": c["cereri"],
				"randuri": c["randuri"], "erori": dict(c["erori"]), "ms_max": c["ms_max"],
				"ms_mediu": int(sum(ms) / len(ms)) if ms else None,
				"ultima_eroare": c["ultima_eroare"], "ultimele": list(c["ultimele"])[::-1], "de_la": c["de_la"],
				"pe_servicii": dict(c["pe_servicii"]), "pe_rezerva": c["pe_rezerva"], "in_asteptare": c["in_asteptare"],
				"treceri": [dict(t) for t in c["treceri"]][::-1],
			},
			"proba": proba,
			"oprite": self.opriteLista(lant),
		}


_PROBA = object()

MESAJ_MINIM_S = 10
MESAJ_MAXIM_S = 30
MESAJ_SEMNE_PE_S = 25         # a long message stays longer on screen: one extra second for so many marks


def secundeMesaj(text):
	"""how long a translation message stays on screen (also closes with OK): MESAJ_MINIM_S, plus one second per
	MESAJ_SEMNE_PE_S characters, at most MESAJ_MAXIM_S"""
	return min(MESAJ_MAXIM_S, MESAJ_MINIM_S + len(text or u"") // MESAJ_SEMNE_PE_S)

_FRAZE_PROBA = {
	"en": ([u"Good evening.", u"Tomorrow will be sunny, with a light wind from the north."], "en"),
	"de": ([u"Guten Abend.", u"Morgen wird es sonnig, mit leichtem Wind aus Norden."], "de"),
}


def frazaProba(tinta):
	"""test phrase: English, or German when target language is English -> (texts, source)"""
	return _FRAZE_PROBA["de"] if tinta == "en" else _FRAZE_PROBA["en"]


def initConfigSigur(camp):
	try:
		return getattr(initConfig(), camp).value
	except Exception:
		return None


# ------------------------------------------------------------------ instructions and privacy

# For each service: steps for the user to create their account and free key, free quota, what happens upon
# exceeding, verification date on the official page (verified; default VERIFIED) and page; pagina_cheie =
# official address where the user creates their key or installs the server (QR code on TV; "" = no code). Same texts
# on TV (Screens/HdsTraducereSubtitrari.py) and in web (traducere_subtitrari_web.py).
VERIFICAT = "03.10.2026"
# steps common to home servers (LibreTranslate, OpenAI compatible)
_PAS_CAUTA = N_("Cel mai simplu: pornește serverul pe calculator (pașii de mai jos), apoi apasă „Caută în rețeaua de "
	"acasă”, pe televizor sau pe telefon. Receptorul găsește singur serverul; nu mai trebuie să scrii adresa.")
_PAS_PARAVAN = N_("Prima dată, Windows poate întreba dacă lași programul să primească conexiuni din rețea: apasă „Allow "
	"access”. Dacă receptorul tot nu găsește serverul: Windows Security, Firewall & network protection, „Allow an app "
	"through firewall”, „Change settings” și bifează programul (Ollama, LM Studio sau Docker) la „Private”. Rețeaua de "
	"acasă trebuie să fie „Private network” (Settings, Network & internet, rețeaua ta, „Network profile type”).")
INSTRUCTIUNI = {
	"google_gratuit": {
		"pasi": (N_("Alege limba și pornește traducerea. Receptorul trimite la Google mai multe rânduri într-o singură cerere."),),
		"cota": N_("Serviciul este neoficial. Google poate limita accesul."),
	},
	"microsoft": {
		"pasi": (N_("Alege Microsoft Translator și limba traducerii. Nu ai nevoie de server local sau de cheie."),),
		"cota": N_("Textul se trimite serviciului Microsoft. Disponibilitatea și limitele depind de serviciu."),
		"sursa": "https://www.bing.com/translator",
	},
	# SUB0512A: translation on receiver, without key and without internet (Components/HdsTraducereLocala)
	"receptor": {
		"pasi": (
			N_("Alege „Pe receptor” ca serviciu principal sau ca rezervă. Nu ai nimic de scris și nicio cheie de pus."),
			N_("Receptorul aduce singur din feed modelul de traducere pentru limba ta (~80 MB, pe stick dacă nu încape) "
				"și măsoară o dată cât de repede traduce. Până atunci lucrează celelalte servicii."),
			N_("Merge pentru subtitrările în engleză (teletext, DVB și fișiere), traduse în română, franceză, italiană "
				"și arabă. Pentru alte limbi lucrează serviciul următor din listă."),
		),
		"cota": N_("Fără limită și fără cost: textul nu iese din receptor. Un rând se traduce în ~2 secunde, deci "
			"subtitrarea poate apărea puțin mai târziu decât pe internet."),
		"depasire": N_("Nu are limită. Pe receptoarele unde ar merge prea încet, opțiunea nu apare."),
		"sursa": u"",
	},
	"azure": {
		"pasi": (
			N_("Intră pe azure.microsoft.com și apasă „Try Azure for free”. Te înscrii cu un cont Microsoft; Microsoft "
				"cere un număr de telefon și un card, numai pentru verificare."),
			N_("Intră pe portal.azure.com, caută „Translator” în bara de sus și începe o resursă nouă („Create”)."),
			N_("La „Resource group” apasă „Create new” și scrie orice nume. La „Region” alege „Global”, la „Name” scrie "
				"un nume al tău, iar la „Pricing tier” alege „Free F0”."),
			N_("Apasă „Review + create”, apoi „Create”. Când e gata, apasă „Go to resource”."),
			N_("În stânga alege „Keys and Endpoint” și copiază „KEY 1”. Dacă nu ai ales „Global”, notează și regiunea "
				"(de exemplu westeurope)."),
			N_("Pune cheia aici (și regiunea, dacă resursa nu e „Global”)."),
			N_("În primele 30 de zile trece abonamentul pe „Pay as you go”, altfel Microsoft oprește contul gratuit. "
				"Resursa „Free F0” rămâne gratuită."),
		),
		"cota": N_("2.000.000 de caractere pe lună, gratuit (Free F0). E alegerea recomandată pentru subtitrări multe "
			"(filme întregi, în fiecare zi), ca serviciu principal sau de rezervă. Cardul se cere la înscriere numai "
			"pentru verificare; pe Free F0 nu se plătește nimic. După 30 de zile contul trebuie trecut pe „Pay as you "
			"go”, tot fără cost cât resursa rămâne Free F0."),
		"depasire": N_("Traducerea se oprește (eroarea 403) până luna următoare. Pe „Free F0” nu se plătește nimic."),
		"sursa": u"https://learn.microsoft.com/azure/ai-services/translator/service-limits",
		"pagina_cheie": u"https://portal.azure.com/#create/Microsoft.CognitiveServicesTextTranslation",
	},
	"google": {
		"pasi": (
			N_("Intră pe console.cloud.google.com cu contul tău Google și fă un proiect nou."),
			N_("Activează facturarea: Google cere un card la înscriere (90 de zile de probă)."),
			N_("Caută „Cloud Translation API” în bara de sus și apasă „Enable”."),
			N_("Mergi la „APIs & Services”, „Credentials”, „Create credentials”, „API key” și copiază cheia."),
			N_("Apasă pe cheie, la „API restrictions” alege „Restrict key”, bifează „Cloud Translation API” și apasă "
				"„Save”."),
			N_("Ca să nu plătești: „APIs & Services”, „Cloud Translation API”, fila „Quotas”, cota de caractere pe zi, "
				"„Edit quotas”, scrie 15000. O alertă de buget NU oprește plata."),
			N_("Pune cheia aici."),
		),
		"avertisment": N_("Atenție: la Google Cloud facturarea e obligatorie, Google îți cere cardul la înscriere. Peste "
			"cota gratuită plătești automat, din card."),
		"cota": N_("Primele 500.000 de caractere pe lună sunt gratuite."),
		"depasire": N_("Peste cotă se plătește automat (20 de dolari pe milion de caractere), dacă nu ai coborât cota pe "
			"zi. Cu cota coborâtă, traducerea se oprește până a doua zi."),
		"sursa": u"https://cloud.google.com/translate/pricing",
		"pagina_cheie": u"https://console.cloud.google.com/apis/credentials",
		"verificat": u"21.10.2026",
	},
	"deepl": {
		"pasi": (
			N_("Deschide înscrierea în planul gratuit DeepL API („Developer”): scanează codul QR de aici sau apasă "
				"legătura din interfața web."),
			N_("Intră în contul tău DeepL sau fă unul nou. Contul de la traducătorul DeepL n-are chei API până nu adaugi "
				"acest plan: adresa cheilor te întoarce la pagina contului."),
			N_("Completează țara, prenumele, numele și adresa (strada, codul poștal, orașul)."),
			N_("Apasă „Verify email”, apoi butonul „Verify email” din emailul primit de la DeepL. Pagina nu o închide."),
			N_("Apasă „Start building for free”. La pasul „Get API key” apare cheia."),
			N_("Cheile le găsești oricând în contul DeepL, la „API Keys & Limits” (www.deepl.com/en/your-account/keys): "
				"copiezi cheia cu iconița de lângă ea sau faci una nouă cu „Create key”."),
			N_("Pune cheia aici."),
		),
		"cota": N_("Planul „Developer” e gratuit, dar numai pentru 1.000.000 de caractere în total, o singură dată, nu în "
			"fiecare lună."),
		"depasire": N_("Traducerea se oprește (eroarea 456). Nu se plătește nimic singur; pentru mai mult trebuie un plan "
			"plătit."),
		"sursa": u"https://www.deepl.com/en/pro-api",
		# QR on TV and button in web lead directly to signing up for the free plan (step 2 of their page)
		"pagina_cheie": u"https://www.deepl.com/en/checkout?productId=api-developer&billingPeriod=yearly&isTrial=false"
			u"&is_api=true",
		"legaturi": (
			(N_("Înscrierea în planul gratuit DeepL API („Developer”)"), u"https://www.deepl.com/en/checkout?productId="
				u"api-developer&billingPeriod=yearly&isTrial=false&is_api=true"),
			(N_("Cheile tale DeepL („API Keys & Limits”)"), u"https://www.deepl.com/en/your-account/keys"),
			(N_("Planurile DeepL API și ce include fiecare"), u"https://www.deepl.com/en/pro-api"),
		),
		"verificat": u"01.11.2026",
	},
	"nvidia": {
		"pasi": (
			N_("Pe build.nvidia.com apasă „Login”. Intră în contul NVIDIA sau creează unul. Confirmă numărul de telefon când ți se cere."),
			N_("Alege un model, apasă „Get API Key” și lipește aici cheia care începe cu nvapi-."),
		),
		"cota": N_("Cont gratuit cu limită de cereri"),
		"depasire": N_("La 429 sau 503, receptorul pune cheia în pauză și încearcă altă cheie sau un serviciu de rezervă."),
		"sursa": "https://build.nvidia.com/",
		"pagina_cheie": "https://build.nvidia.com/",
		"verificat": "17.12.2026",
	},
	"groq": {
		"pasi": (
			N_("Intră pe console.groq.com și înscrie-te cu emailul sau cu contul tău Google."),
			N_("În meniu alege „API Keys”, apasă „Create API Key”, scrie un nume și copiază cheia (începe cu gsk_). Groq o "
				"arată o singură dată: copiaz-o imediat."),
			N_("Pune cheia aici. Modelul precompletat este openai/gpt-oss-20b."),
			N_("Nu adăuga card la cont, ca să rămâi pe planul gratuit."),
			N_("Folosește Groq ca rezervă. Pentru subtitrări zilnice alege alt serviciu principal, "
				"de exemplu Azure Translator."),
		),
		"cota": N_("Pe planul gratuit, Groq indică 100 de cereri pe zi și 10 pe minut pentru fiecare model GPT-OSS. "
			"La subtitrări, limita se poate atinge în câteva minute. Verifică limitele contului tău la „Limits”."),
		"depasire": N_("La eroarea 429, receptorul încearcă următorul serviciu de rezervă disponibil. "
			"Dacă Groq indică un timp de așteptare, receptorul îl respectă."),
		"sursa": u"https://console.groq.com/docs/rate-limits",
		"pagina_cheie": u"https://console.groq.com/keys",
		"verificat": u"16.12.2026",
	},
	"cloudflare": {
		"pasi": (
			N_("Intră pe dash.cloudflare.com și fă un cont gratuit (email și parolă)."),
			N_("În panou deschide pagina „Workers AI” și apasă „Use REST API”."),
			N_("Apasă „Create a Workers AI API Token”, apoi „Create API Token” și „Copy API Token”. Păstrează jetonul."),
			N_("Pe aceeași pagină, la „Get Account ID”, copiază „Account ID” (ID-ul contului, 32 de litere și cifre)."),
			N_("Pune aici jetonul (la cheie) și ID-ul contului. Modelul e @cf/google/gemma-4-26b-a4b-it; e scris deja."),
			N_("Nu trece contul pe planul plătit („Workers Paid”), ca să rămâi pe gratuit."),
		),
		"cota": N_("Gratuit: 10.000 de unități („neuroni”) pe zi, care ajung pentru câteva filme pe zi. Se reînnoiesc în "
			"fiecare zi la 00:00 UTC (ora 3 vara și ora 2 iarna, ora României)."),
		"depasire": N_("Când s-au terminat, Cloudflare răspunde cu eroarea 429 până a doua zi: receptorul trece la "
			"serviciul de rezervă, dacă ai pus unul. Pe planul gratuit nu se plătește nimic."),
		"sursa": u"https://developers.cloudflare.com/workers-ai/platform/pricing/",
		# Workers AI page in dashboard (link from developers.cloudflare.com/workers-ai/get-started/rest-api/)
		"pagina_cheie": u"https://dash.cloudflare.com/?to=/:account/ai/workers-ai",
		"verificat": u"21.10.2026",
	},
	"libre": {
		"pasi": (
			_PAS_CAUTA,
			N_("Pe un calculator din casă instalează Docker Desktop (docs.docker.com) și pornește-l."),
			N_("În PowerShell scrie o singură comandă: docker run -d --restart unless-stopped --name libretranslate "
				"-p 5000:5000 -v lt-local:/home/libretranslate/.local libretranslate/libretranslate --load-only "
				"en,ro,de,fr,it,es,hu"),
			N_("La prima pornire așteaptă câteva minute (descarcă limbile). Deschide http://localhost:5000 în browser: "
				"dacă apare pagina de traducere, merge."),
			_PAS_PARAVAN,
			N_("Află adresa calculatorului în rețea (de exemplu 192.168.1.50) și scrie aici http://192.168.1.50:5000. "
				"Cheie nu trebuie."),
			N_("Calculatorul trebuie să fie pornit când vrei traducere. Calitatea e mai slabă decât la serviciile de pe "
				"internet, dar nu costă nimic și nimic nu iese din casă."),
			N_("Pe internet, cu plată: intră pe portal.libretranslate.com și apasă „Get API Key”. Alege planul (Pro: 29 de "
				"dolari pe lună; Business: 58 de dolari pe lună), apasă „BUY” și plătește. Nu există probă gratuită și nici "
				"cheie gratuită; ai 7 zile să ceri banii înapoi."),
			N_("Cheia apare în portal; o poți verifica la „Test your API Key”. Aici scrie adresa https://libretranslate.com "
				"și lipește cheia."),
		),
		"cota": N_("Pe calculatorul din casă: fără limită, gratuit; viteza depinde de calculator (pentru cele 7 limbi din "
			"comandă, cam 2 GB de memorie liberă). Pe libretranslate.com: Pro, traduceri nelimitate, cu rafale de până la "
			"80 de cereri pe minut; Business, până la 200 pe minut. Varianta de pe internet nu e gratuită."),
		"depasire": N_("În casă nu e cazul. Pe libretranslate.com, peste limita pe minut vine eroarea 429 câteva secunde: "
			"receptorul trece la serviciul de rezervă, dacă ai pus unul. LibreTranslate pe internet costă bani în fiecare "
			"lună; pentru subtitrări gratuite folosește mai bine Azure sau Gemini."),
		"sursa": u"https://docs.libretranslate.com/",
		"pagina_cheie": u"https://docs.libretranslate.com/guides/installation/",
		"verificat": u"21.10.2026",
	},
	"gemini": {
		"pasi": (
			N_("Intră pe aistudio.google.com cu contul tău Google (de la 18 ani) și acceptă termenii."),
			N_("Deschide pagina „API Keys” din meniul din stânga și apasă „Create API key”."),
			N_("Copiază cheia și pune-o aici. Nu adăuga card (facturare) la proiect: așa rămâi pe gratuit."),
			N_("Modelul recomandat e gemini-3.5-flash-lite; e scris deja."),
			N_("Câte cereri ai pe zi vezi la aistudio.google.com/rate-limit."),
			N_("Pentru subtitrări multe (filme întregi, în fiecare zi) pune în setări și servicii de rezervă, de exemplu "
				"Azure Translator: când Gemini dă eroarea 429, receptorul trece singur la următorul. Lista se face din "
				"servicii diferite: limita Gemini e pe proiect, iar mai multe conturi făcute ca să aduni limitele gratuite "
				"înseamnă ocolirea limitelor, pe care termenii Google o interzic."),
		),
		"cota": N_("Gratuit pentru folosire ocazională, cu un număr limitat de cereri pe minut și pe zi; Google arată "
			"cifrele numai în contul tău. La subtitrări fără pauză poate da eroarea 429 după câteva minute, iar limita pe "
			"zi se poate termina."),
		"depasire": N_("Peste limita pe minut, cererile primesc eroarea 429 câteva secunde: receptorul așteaptă cât spune "
			"Google și trece între timp la serviciul de rezervă, dacă ai pus unul. Peste limita pe zi, până a doua zi (în "
			"jurul orei 10, ora României). Fără card nu se plătește nimic."),
		"sursa": u"https://ai.google.dev/gemini-api/docs/billing",
		"pagina_cheie": u"https://aistudio.google.com/apikey",
	},
	"openai": {
		"pasi": (
			_PAS_CAUTA,
			N_("În casă: instalează Ollama de pe ollama.com pe un calculator și pornește-l."),
			N_("În PowerShell scrie: ollama pull gemma3:4b (3,3 GB). gemma3:12b traduce mai bine, dar e mai lent (8,1 GB); "
				"pentru un calculator slab, gemma3:1b (815 MB). Modelele qwen2.5 traduc slab în română."),
			N_("Ca să-l vadă receptorul: deschide Ollama, intră în Settings și pornește „Expose Ollama to the network” "
				"(Ollama 0.9.5 sau mai nou; numele poate fi puțin altul). Dacă nu găsești setarea: închide Ollama de lângă "
				"ceas („Quit”), caută în Start „environment variables” („variabile de mediu”), adaugă la contul tău "
				"OLLAMA_HOST cu valoarea 0.0.0.0:11434, apasă OK și pornește din nou Ollama."),
			_PAS_PARAVAN,
			N_("Fără căutare: scrie aici adresa http://IP-UL-CALCULATORULUI:11434 și modelul gemma3:4b. Cheie nu trebuie."),
			N_("LM Studio merge la fel: fila „Developer”, „Start server”, apoi în setările serverului „Serve on Local "
				"Network”, cu „Require Authentication” oprit; adresa http://IP-UL-CALCULATORULUI:1234 și numele modelului "
				"din LM Studio."),
			N_("Pe internet, cu cheie: orice serviciu compatibil OpenAI merge; scrii adresa, modelul și cheia lui. Groq și "
				"Cloudflare Workers au locul lor în lista serviciilor, cu pașii lor: alege-le acolo."),
			N_("Mistral: adresa https://api.mistral.ai/v1, modelul mistral-small-2603 și cheia din contul tău Mistral, la "
				"„API keys”; limitele planului gratuit le vezi în cont."),
			N_("OpenRouter: adresa https://openrouter.ai/api/v1, un model cu :free la sfârșit (de exemplu "
				"google/gemma-4-31b-it:free) și cheia din contul tău OpenRouter. Gratuit sunt numai 50 de cereri pe zi, prea "
				"puțin pentru un film."),
			N_("Serviciile de pe internet pot avea limită pe zi: pune și un serviciu de rezervă (de exemplu Azure "
				"Translator). Cheia o scrii o singură dată; receptorul o ține criptată și o trimite numai la adresa pentru "
				"care ai pus-o."),
		),
		"cota": N_("În casă nu are cotă: e gratuit, fără limită, și nimic nu iese din casă. Pe internet depinde de "
			"serviciu (vezi pașii)."),
		"depasire": N_("În casă nu e cazul. Pe internet, peste limită vine eroarea 429, iar fără credit eroarea 402: "
			"receptorul trece singur la serviciul de rezervă, dacă ai pus unul."),
		"sursa": u"https://docs.ollama.com/faq",
		"pagina_cheie": u"https://ollama.com/download",
		"verificat": u"21.10.2026",
	},
	"propriu": {
		"pasi": (
			N_("„Adresă proprie” e pentru un server de traducere ales de tine, de exemplu un LibreTranslate pornit pe un "
				"calculator din casă. De obicei, receptorul trimite fiecare rând separat. Pentru Google fără cheie și cu "
				"șablonul Microsoft Edge fără cheie, trimite rândurile împreună ca să primești traducerea mai repede."),
			N_("Adresa e un șablon: scrii adresa serverului și pui în ea locurile {text} (textul de tradus), {sursa} "
				"(limba subtitrării, sau auto când nu se știe) și {tinta} (limba traducerii, de exemplu ro). Receptorul le "
				"înlocuiește la fiecare cerere."),
			N_("Adresa începe cu https://. O adresă http:// merge numai pentru un server din rețeaua de acasă (de exemplu "
				"192.168.1.50). Nume și parolă nu se scriu în adresă."),
			N_("Metoda GET trimite totul în adresă, deci {text} trebuie să fie în adresă. Metoda POST trimite și un corp, "
				"cu aceleași locuri: JSON (pune locurile între ghilimele, de exemplu \"q\": \"{text}\") sau formular (de "
				"exemplu q={text}&target={tinta})."),
			N_("Antetul e opțional: dacă serverul cere o cheie, scrie numele antetului (de exemplu Authorization) și, la "
				"valoare, ce cere serverul (de exemplu Bearer, un spațiu și cheia). Valoarea se păstrează criptată pe "
				"receptor și nu se mai arată."),
			N_("Răspunsul: alege „Text simplu” dacă serverul dă numai traducerea. Pentru JSON scrie calea până la "
				"traducere: numele cheilor și numerele pozițiilor (de la 0), despărțite prin punct, de exemplu "
				"translatedText sau data.translations.0.translatedText. Cu * iei toate elementele, lipite în ordine, de "
				"exemplu 0.*.0."),
			N_("Exemplu, un LibreTranslate al tău din casă: adresa http://192.168.1.50:5000/translate, metoda POST, corpul "
				"JSON {\"q\": \"{text}\", \"source\": \"{sursa}\", \"target\": \"{tinta}\", \"format\": \"text\"}, "
				"răspunsul JSON, calea translatedText."),
			N_("Exemplu cu GET: adresa https://example.com/translate?q={text}&from={sursa}&to={tinta} și răspunsul „Text "
				"simplu” (example.com ține locul serverului tău)."),
			N_("Nu scrie niciodată o parolă sau o cheie în adresă: pune-o la antet. Cheia LibreTranslate de pe internet "
				"pleacă în corpul cererii, deci pentru ea alege serviciul LibreTranslate, nu adresa proprie."),
			N_("Apasă „Probează traducerea”. Dacă nu merge, mesajul arată începutul răspunsului serverului, ca să vezi unde "
				"e traducerea și ce cale să scrii."),
		),
		"cota": N_("Depinde de server. Un server al tău din casă nu are cotă."),
		"depasire": N_("Depinde de server."),
		"sursa": u"https://docs.libretranslate.com/guides/api_usage/",
		"pagina_cheie": u"",
		"verificat": u"21.10.2026",
	},
}


if SERVICIU_LOCAL not in SERVICII:
	INSTRUCTIUNI.pop(SERVICIU_LOCAL)


def instructiuni(serviciu):
	"""{title, warning, label, steps: [text], quota, exceeding, verified, source, pagina_cheie, links} with
	translated texts (warning: empty or text to show before steps, for services where one can pay automatically;
	pagina_cheie: address for QR code, "" = no code; links: [{text, url}], official pages to open from web)"""
	d = INSTRUCTIUNI.get(serviciu) or {}
	pasi = [_t(p) for p in d.get("pasi", ())]
	if serviciu == "propriu":
		pasi.append(exempluGoogleFaraCheie())
	return {
		"serviciu": serviciu,
		"titlu": {"libre": _t("Cum folosești LibreTranslate"),
			"google_gratuit": _t("Cum folosești Google fără cheie"),
			"microsoft": _t("Cum folosești Microsoft Translator"),
			"openai": _t("Cum pornești un server compatibil OpenAI"),
			"propriu": _t("Cum folosești o adresă proprie"),
			"receptor": _t("Cum folosești traducerea pe receptor")}.get(serviciu) or
			_t("Cum îți faci cheia pentru %s") % numeServiciu(serviciu),
		"avertisment": _t(d["avertisment"]) if d.get("avertisment") else u"",
		"eticheta": etichetaServiciu(serviciu),
		"pasi": pasi,
		"cota": _t(d["cota"]) if d.get("cota") else u"",
		"depasire": _t(d["depasire"]) if d.get("depasire") else u"",
		"verificat": "" if serviciu == "google_gratuit" else _t("Verificat pe pagina oficială la %s.") % (
			d.get("verificat") or VERIFICAT),
		"sursa": d.get("sursa", u""),
		"pagina_cheie": d.get("pagina_cheie", u""),
		"legaturi": [{"text": _t(t), "url": u} for t, u in d.get("legaturi", ())],
	}


def serverDinCasa(cfg):
	"""chosen service is a server in the home network (LibreTranslate, OpenAI compatible or own address)"""
	try:
		return cfg.get("serviciu") in ("libre", "openai", "propriu") and adresaInCasa(cfg.get("adresa") or "")
	except Exception:
		return False


def adresaInCasa(adresa):
	"""address is on the home network (clasaAdresa: private IP in any form, name .local / .lan / .home / without dot);
	receiver's own addresses are not "home" (they are refused)"""
	return clasaAdresa(adresa) == CASA


def textConfidentialitate(cfg=None):
	"""what leaves the receiver and where, for the chosen service; with "Translate EPG" and guide texts"""
	cfg = cfg or configuratia()
	rezerva_google = False
	try:
		s = initConfig()
		if cfg["serviciu"] != "google_gratuit" and "google_gratuit" in rezerve(s):
			rezerva_google = s.rezerve.value != REZERVE_IMPLICITE or _rezervaGoogleImplicita(
				cfg["serviciu"], cfg.get("adresa", ""))
	except (AttributeError, KeyError, ImportError):
		pass
	text = _textConfidentialitate(cfg, rezerva_google)
	nota = notaCheie(cfg)
	if nota:
		text += u" " + nota
	try:
		s = initConfig()
		if s.epg.value:
			text += u" " + _t("Cu „Tradu EPG” pornită pleacă la același serviciu și titlurile și descrierile emisiunilor de "
				"pe ecran.")
		elif s.pornit.value and s.bara.value:
			text += u" " + _t("Cu „Tradu bara de jos” pornită pleacă la același serviciu și titlurile emisiunilor de pe "
				"bara de jos.")
		if s.teletext.value:
			text += u" " + _t("Cu „Tradu teletextul” pornită pleacă la același serviciu și textul paginilor de teletext "
				"pe care le deschizi.")
		if s.hbbtv.value:
			text += u" " + _t("Cu „Tradu HbbTV” pornită pleacă la același serviciu și textele văzute ale aplicațiilor "
				"HbbTV pe care le deschizi.")
		if rezerva_google:
			text += " " + _t("Dacă celelalte servicii nu pot traduce, receptorul trimite textul la Google. Poți scoate Google fără cheie din lista rezervelor.")
	except Exception:
		pass
	return text


def notaCheie(cfg=None):
	"""for services with address: why saved key does not leave (put for another server, or http to internet),
	or warning that it leaves unencrypted (http) to home server; "" otherwise"""
	cfg = cfg or configuratia()
	serv = cfg.get("serviciu")
	if serv not in CU_ADRESA:
		return u""
	oprita = cfg.get("cheie_oprita")
	if oprita == "alta":
		gazda = gazdaLegaturii(serv)
		if gazda:
			return _t("Cheia salvată a fost pusă pentru alt server (%s), deci nu pleacă spre adresa de acum. Dacă serverul "
				"cere cheie, pune-o din nou.") % gazda
		return _t("Cheia salvată nu e legată de adresa de acum, deci nu pleacă nicăieri. Dacă serverul cere cheie, "
			"pune-o din nou.")
	if oprita == "http":
		return _t("Cheia nu pleacă pe http:// spre internet. Scrie adresa cu https://.")
	if cfg.get("cheie") and (cfg.get("adresa") or u"").lower().startswith("http://"):
		return _t("Atenție: cheia pleacă necriptată (http://) spre serverul din casă. Pune o cheie numai dacă serverul o "
			"cere.")
	return u""


def stareCheie(cfg=None):
	"""state of chosen service key, for web pages (like key row on TV) -> (type, text): "set", "stopped" (set,
	but does not leave: linked to another server, unlinked or http to internet) or "missing"; never the key"""
	cfg = cfg or configuratia()
	if cfg.get("chei_in_curs"):
		return "in_lucru", _textCitireChei()
	serv = cfg.get("serviciu")
	pusa = bool(chei().stare().get(serv))
	oprita = cfg.get("cheie_oprita")
	if pusa and oprita == "alta":
		gazda = gazdaLegaturii(serv)
		if gazda:
			return "oprita", _t("Cheie pusă pentru alt server (%s): nu pleacă spre adresa de acum. Pune-o din nou.") % gazda
		return "oprita", _t("Cheie pusă, dar nelegată de adresa de acum: nu pleacă nicăieri. Pune-o din nou.")
	if pusa and oprita == "http":
		return "oprita", _t("Cheie pusă, dar nu pleacă pe http:// spre internet. Scrie adresa cu https://.")
	if pusa:
		return "pusa", _t("Cheie pusă")
	return "lipsa", _t("Fără cheie")


def textCheiDinNouBland():
	"""gentle note for services without mandatory key, while old keys stay aside; "" otherwise"""
	try:
		de_pus = chei().deDinNou()
	except Exception:
		de_pus = False
	return _t("Dacă foloseai o cheie pentru acest server, pune-o din nou.") if de_pus else u""


def _textConfidentialitate(cfg, rezerva_google=False):
	serv = cfg["serviciu"]
	if serv == "google_gratuit":
		return _t("Receptorul trimite la Google doar textul subtitrărilor, fără imagine și fără sunet.")
	if serv in ("libre", "openai", "propriu"):
		if cfg.get("adresa") and adresaInCasa(cfg["adresa"]):
			if rezerva_google:
				return _t("Serverul principal de traducere este în rețeaua de acasă (%s).") % _gazda(cfg["adresa"])
			return _t("Textul subtitrărilor merge la serverul din casa ta (%s). Nimic nu iese din casă.") % _gazda(cfg["adresa"])
		if serv == "propriu" and cfg.get("adresa"):
			return _t("Textul subtitrărilor (numai textul, fără imagine și fără sunet) pleacă din receptor, prin internet, "
				"spre serverul de la adresa scrisă de tine (%s), care îl traduce.") % _gazda(cfg["adresa"])
		return _t("Textul subtitrărilor (numai textul, fără imagine și fără sunet) pleacă din receptor spre serverul de "
			"la adresa pe care o scrii. Dacă serverul e în casa ta, nimic nu iese din casă.")
	text = _t("Textul subtitrărilor (numai textul, fără imagine și fără sunet) pleacă din receptor, prin internet, spre "
		"%s, care îl traduce. Cheia ta rămâne pe receptor.") % numeServiciu(serv)
	if serv == "gemini":
		text += u" " + _t("Pentru Uniunea Europeană, Google spune că nici la nivelul gratuit nu folosește textele trimise "
			"ca să-și îmbunătățească produsele.")
	return text


_INSTANTA = [None]


def instanta():
	if _INSTANTA[0] is None:
		_INSTANTA[0] = Traducator()
	return _INSTANTA[0]


# ------------------------------------------------------------------ links with the core, OCR and screens

_URMARIT = [False]
_PISTA_TRADUCERE = [None]


# Keep only evidence from the current track. A run ends on content, a gap
# or a new source. Stale observations cannot diagnose a silent stream.
class _ContinutPista(object):
	FEREASTRA_S = 8.0
	PAS_MAXIM_S = 4.0
	PRAG_PAGINI_GOALE = 8

	def __init__(self, acum=None):
		self.acum = acum or time.monotonic
		self.generatie = 0
		self.reset()

	def reset(self):
		self.generatie += 1
		self.ultima = None
		self.gol_de_la = None
		self.pag_ini = 0
		self.continut = "necunoscut"
		return self.generatie

	def observa(self, generatie, fel, regiuni=None, text=False):
		if generatie != self.generatie or fel not in (0, 1, 2):
			return False
		if regiuni is not None and (type(regiuni) is not int or regiuni < 0):
			return False
		if regiuni is None and not text:
			return False
		acum = self.acum()
		if self.ultima is None or acum - self.ultima > self.PAS_MAXIM_S:
			self.gol_de_la, self.pag_ini = None, 0
		self.ultima = acum
		if text:
			self.continut = "text"
			self.gol_de_la, self.pag_ini = None, 0
		elif regiuni is not None and regiuni > 0:
			self.continut = "regiuni"
			self.gol_de_la, self.pag_ini = None, 0
		elif regiuni == 0:
			if self.gol_de_la is None:
				self.gol_de_la = acum
			self.pag_ini += 1
			# Eight consecutive clears at 1 Hz span seven seconds. Report only
			# observed pages, never infer an empty track from elapsed silence.
			serie = self.pag_ini >= self.PRAG_PAGINI_GOALE or acum - self.gol_de_la >= self.FEREASTRA_S
			self.continut = "fara_regiuni" if serie else "necunoscut"
		else:
			return False
		return True

	def stare(self):
		acum = self.acum()
		viu = self.ultima is not None and 0 <= acum - self.ultima <= self.FEREASTRA_S
		return {"generatie": self.generatie, "continut": self.continut if viu else "necunoscut",
			"pagini_goale": self.pag_ini if viu else 0,
			"interval_s": round(self.ultima - self.gol_de_la, 1) if viu and self.gol_de_la is not None else 0}


_CONTINUT_PISTA = _ContinutPista()


def _leagaObservatiaContinutului():
	# Native DVB observations are independent of OCR. Older cores may lack this hook.
	nucleu = sys.modules.get("enigma")
	leaga = getattr(getattr(nucleu, "eSubtitleWidget", None), "setSubtitleContentHandler", None)
	if callable(leaga):
		P = sys.modules.get("Components.HdsPisteLimbi")
		owner = P.infobarActiv() if P is not None else None
		fereastra = getattr(getattr(owner, "subtitle_window", None), "instance", None)
		generatie = _CONTINUT_PISTA.generatie
		def observa(fel, regiuni, text):
			if generatie != _CONTINUT_PISTA.generatie:
				return False
			if fel == -1:
				_CONTINUT_PISTA.reset()
				_leagaObservatiaContinutului()
				return True
			return _CONTINUT_PISTA.observa(generatie, fel, regiuni, text)
		try:
			leaga(fereastra, observa if fereastra is not None and _PISTA_TRADUCERE[0] is not None else None)
		except Exception as e:
			_jurnal("observatia continutului: %s" % e.__class__.__name__)


def diagnosticServiciuHds(lant=None, s=None, servicii=None):
	"""Report an observed failure even when the optional service is outside the chain."""
	from Components import HdsTraducereFaraCheie as H
	s = s or initConfig()
	st = H.stare(rezerva_oprita=not SERVER_FARA_CHEIE and _valoareSetare(s, "hds_fara_cheie", False))
	if st["stare"] != "indisponibil":
		return {"stare": st["stare"], "mesaj": "", "alternative": []}
	lant = lant if lant is not None else lantul(s)
	# Reuse the web snapshot and apply the same backoff and refusal rules on TV.
	if servicii is None and _INSTANTA[0] is not None:
		servicii = _INSTANTA[0].stareLant(lant)
	if servicii is None:
		gata = (c["serviciu"] for c in lant if not ceLipseste(c))
	else:
		gata = (c["serviciu"] for c in servicii if c["stare"] == "merge")
	alternative = list(dict.fromkeys(serv for serv in gata if serv != "hds"))
	mesaj = _t("Serviciul HD Satelit este indisponibil acum.")
	if st.get("cod"):
		mesaj += " HTTP %d." % st["cod"]
	if alternative:
		mesaj += " " + _t("Servicii configurate ca alternativă: %s.") % ", ".join(numeServiciu(c) for c in alternative)
	elif any(c.get("chei_in_curs") for c in lant):
		mesaj += " " + _textCitireChei()
	elif not any(c["serviciu"] == "microsoft" for c in lant):
		mesaj += " " + _t("Configurează traducerea cu Microsoft Translator. Nu ai nevoie de cheie.")
	else:
		mesaj += " " + _t("Configurează un alt serviciu cu cheia sau adresa ta pentru a putea traduce.")
	return dict(st, mesaj=mesaj, alternative=alternative)


def diagnosticPornire(s=None, pista=None, ocr=None):
	"""Explains state of chosen track for TV and web, without requests to translation service."""
	s = s or initConfig()
	# current track: translator's decision (language guessed by channel, channel stopped) applies here too
	deAcum = pista is None or pista is _PISTA_TRADUCERE[0]
	pista = _PISTA_TRADUCERE[0] if pista is None else pista
	fel, limba, poza = None, u"", False
	if isinstance(pista, (list, tuple)):
		try:
			fel = int(pista[0])
		except (TypeError, ValueError, IndexError):
			pass
		limba = pista[4] if len(pista) > 4 else u""
		try:
			poza = fel == 2 and int(pista[2]) in (5, 6, 13)
		except (TypeError, ValueError, IndexError):
			pass
	else:
		limba = pista or u""
	O = sys.modules.get("Components.HdsOcrSubtitrari")
	if O is not None:
		poza = O.estePozaFilm(pista)
	necesita = fel == 0 or poza
	observatie = _CONTINUT_PISTA.stare() if deAcum else {"continut": "necunoscut", "generatie": None, "interval_s": 0, "pagini_goale": 0}
	def rezultat(cod, mesaj, poate=False):
		if poate and observatie["continut"] == "necunoscut":
			mesaj += " " + _t("Textul efectiv nu a fost încă observat.")
		return dict(observatie, cod=cod, mesaj=mesaj, poate_traduce=poate, fel=fel,
			necesita_ocr=necesita, limba_eticheta=cod2(limba), alternativa_pista=pista is not None)
	if not s.pornit.value:
		return rezultat("oprita", _t("Traducerea subtitrărilor este oprită."))
	if _tvStins():
		return rezultat("tv_stins", _t(TEXT_TV_STINS))
	lant = lantul(s)
	if any(c.get("chei_in_curs") for c in lant):
		return rezultat("chei_in_curs", _textCitireChei())
	if not any(not ceLipseste(c) for c in lant):
		return rezultat("configurare", textCeLipsesteCuSfat(lant[0], s))
	if deAcum and opritPeCanalulDeAcum():
		return rezultat("canal_oprit", _t(TEXT_CANAL_OPRIT))
	if pista is None:
		return rezultat("fara_pista", _t("Nu este pornită nicio pistă de subtitrare. Alege o pistă; textul scris direct în imaginea filmului nu poate fi tradus."))
	tinta = limbaTinta(s)
	t = _INSTANTA[0]
	ghicita = t.sursa_ghicita if deAcum and t is not None and not t.sursa else u""
	if observatie["continut"] == "fara_regiuni":
		mesaj = _t("În intervalul observat au sosit %d pagini consecutive fără regiuni de subtitrare. "
			"Nu au text de citit. Poți alege altă pistă pentru OCR și traducere.") % observatie["pagini_goale"]
		return rezultat("pista_fara_regiuni", mesaj)
	eticheta = cod2(limba)
	if (eticheta and eticheta == tinta) or (ghicita and ghicita == tinta):
		if observatie["continut"] == "text":
			if not eticheta:
				return rezultat("deja_tinta", _t("A sosit text. Limba pistei este doar estimată după canal."))
			return rezultat("deja_tinta", _t("A sosit text pe pista etichetată în limba aleasă. Limba etichetei nu este o verificare a limbii textului."))
		if not eticheta:
			sursa = _t("Limba pistei este doar estimată după canal.")
		else:
			sursa = _t("Eticheta pistei indică limba aleasă.")
		if observatie["continut"] == "regiuni":
			stare = _t("Au sosit regiuni de subtitrare, dar încă nu am primit text. Poți alege altă pistă pentru OCR.")
		else:
			stare = _t("Încă nu am primit text. Poți alege altă pistă pentru OCR.")
		return rezultat("eticheta_tinta", sursa + " " + stare)
	if not necesita:
		if fel == 1:
			return rezultat("teletext", _t("Pista aleasă este subtitrare teletext: textul se traduce direct, fără OCR."), True)
		return rezultat("text", _t("Pista aleasă oferă text: subtitrarea din fișier sau flux se traduce direct, fără OCR."), True)
	if not s.dvb.value:
		return rezultat("dvb_oprit", _t("Pista aleasă este o imagine. Pornește traducerea subtitrărilor DVB pentru a folosi OCR."))
	if ocr is None:
		try:
			if O is None:
				from Components import HdsOcrSubtitrari as O
			o = O.instanta()
			modele = o.modele()
			model = o.model if (o.fel == fel and o.limba == limba) else O.modelPentruLimba(limba, modele)
			ocr = {"instalat": o.serviciu.instalat(), "modele": modele, "model": model,
				"nucleu": callable(getattr(_clasaNucleu(), "setOcrHandler", None)),
				"activ": bool(o.setare()) and not o.client.oprit}
		except Exception as e:
			_jurnal("diagnosticul OCR: %s" % e.__class__.__name__)
			return rezultat("ocr_verificare", _t("Starea OCR nu se poate verifica acum. Verifică OCR sau alege o pistă text."))
	if not ocr.get("instalat"):
		# small image (0.7.4): hds-ocr comes from feed, alone, when translation requests it (HdsOcrSubtitrari.puneLegatura)
		return rezultat("ocr_lipsa", _t("Pista aleasă este o imagine. Recunoașterea textului se instalează singură când "
			"receptorul are internet; până atunci subtitrarea rămâne imagine."))
	if not ocr.get("nucleu", True):
		return rezultat("ocr_nucleu", _t("Pista aleasă este o imagine, dar nucleul nu oferă legătura OCR. Alege o pistă text."))
	if not ocr.get("model"):
		if deAcum and fel == 0 and ocr.get("activ", True) and O is not None:
			alternativa = O.alternativaDvb(pista, ocr.get("modele"), tinta)
			if alternativa:
				nume, pid, model = alternativa
				return rezultat("ocr_model", _t("Subtitrarea rămâne imagine. Lipsește modelul OCR pentru această pistă. "
					"Poți încerca pista %s (%s pe receptor, PID %d în web). Modelul OCR %s este instalat.") % (nume, "%x" % pid, pid, model))
		return rezultat("ocr_model", _t("Pista aleasă este o imagine, dar lipsește modelul OCR pentru limba ei. Descarcă modelul sau alege o pistă text."))
	if not ocr.get("activ", True):
		return rezultat("ocr_oprit", _t("Pista aleasă este o imagine, dar OCR este oprit după erori. Alege din nou pista sau verifică OCR."))
	return rezultat("bitmap", _t("Pista aleasă este o imagine: OCR citește textul, apoi textul se traduce."), True)


def cereOcr():
	"""translation is on and also wants DVB subtitles (pictures pass through text recognition)"""
	try:
		HdsVorbire = sys.modules.get("Components.HdsVorbire")
		if HdsVorbire is not None and HdsVorbire.initConfig().pornit.value:
			return True
		s = initConfig()
		return bool(s.pornit.value and s.dvb.value)
	except Exception:
		return False


def traduceDvbAcum():
	"""translation is started for DVB subtitles and even translates the current track (motivFaraTraducere: its language, or the one guessed
	by channel for a track without language, is not already the target language, and the channel is not stopped); a track without
	language that cannot be guessed is translated (Components/HdsOcrSubtitrari.ocrDeFolos)"""
	try:
		HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
		if HdsVorbireTV is not None and HdsVorbireTV.nativa():
			return True
		s = initConfig()
		if not (s.pornit.value and s.dvb.value):
			return False
		t = _INSTANTA[0]
		return t is None or not t.motivFaraTraducere(limbaTinta(s))
	except Exception:
		return False


def _tvStins():
	"""Components/HdsStandbyTv.nimeniNuSeUita (TV off, via HDMI driver, and /ecran open nowhere); without module, False"""
	try:
		from Components import HdsStandbyTv
		return bool(HdsStandbyTv.nimeniNuSeUita())
	except Exception:
		return False


# With the TV off (or in standby) nothing is translated and nothing is read with OCR (laPagina
# and HdsOcrSubtitrari.ocrDeFolos exit before the counter), so counters remain at zero. Without this phrase,
# the screen and web page only said "no page" and seemed broken (0.6.1 integration, after a reboot: TV had
# entered standby). When the TV turns on, everything starts by itself on the next page (tvStins is re-read
# every few seconds). Only in settings screens and web, never as a window on the TV.
TEXT_TV_STINS = N_("Televizorul e stins sau în standby: subtitrările nu se citesc și nu se traduc până se aprinde.")


def textTvStins():
	"""TEXT_TV_STINS translated when TV is off (HdsStandbyTv.tvStins), otherwise empty string"""
	return _t(TEXT_TV_STINS) if _tvStins() else u""


def inainte(texte):
	"""Components/HdsOcrSubtitrari.py: text of a DVB page is ready (usually before display)"""
	if _INSTANTA[0] is None or _INSTANTA[0].widget is None:
		return		# translation is not linked to kernel
	try:
		HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
		v = HdsVorbireTV.nativa() if HdsVorbireTV is not None else None
		if v:
			lant = [dict(c, tinta=v.cfg_nativa["tinta"], integral=True) for c in v.cfg_nativa["traducere"]]
			if lant:
				_INSTANTA[0].laPagina(0, texte, cfg=lant[0], rezerve=lant[1:],
					mesaj_lipsa=v.cfg_nativa.get("mesaj_traducere", ""),
					servicii_pregatite=v.cfg_nativa.get("servicii_pregatite"))
			return
		s = initConfig()
		if s.pornit.value and s.dvb.value:
			_INSTANTA[0].inainte(texte)
	except Exception as e:
		_jurnal("inainte: %s" % e)


def pistaAleasa(pista):
	"""language of enabled subtitle (tuple from getSubtitleList, or a code): source of requests; same language = nothing. A
	channel track without known language receives language guessed by channel (only for already in target language); channel
	stopped by user is read now."""
	_PISTA_TRADUCERE[0] = pista
	_CONTINUT_PISTA.reset()
	_leagaObservatiaContinutului()
	limba, eticheta, fel, stiuta = u"", u"", None, True
	try:
		if isinstance(pista, (list, tuple)):
			eticheta = pista[4] if len(pista) > 4 else u""
			limba = eticheta
			try:
				fel = int(pista[0])
			except (TypeError, ValueError, IndexError):
				fel = None
			try:
				from Components.HdsPisteLimbi import limbiDinText
				l = limbiDinText(eticheta)
				limba = l[0] if l else eticheta
				stiuta = bool(l)
			except Exception:
				stiuta = bool(cod2(eticheta))
		else:
			limba = pista or u""
	except Exception:
		limba = u""
	t = instanta()
	t.uitaPista()
	t.sursa = cod2(limba)
	HdsVorbire = sys.modules.get("Components.HdsVorbire")
	if HdsVorbire is not None and HdsVorbire._alegere_nativa:
		HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
		P = sys.modules.get("Components.HdsPisteLimbi")
		owner = P.infobarActiv() if P is not None else None
		ref = owner.session.nav.getCurrentlyPlayingServiceReference() if owner is not None else None
		cfg = HdsVorbire._date.copie or {}
		cle = HdsVorbireTV.cheie(ref, cfg) if ref is not None and HdsVorbireTV is not None else None
		t.canal_oprit = cle in cfg.get("canale_oprite", ())
		if not stiuta and not t.sursa and fel in (0, 1):
			t.pistaFaraLimba(eticheta, fel)
		return
	HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
	if HdsVorbireTV is not None and HdsVorbireTV.nativa():
		# Speech priority already supplies target and chain from the worker snapshot.
		return
	if not initConfigSigur("pornit"):
		return		# translation stopped: nothing to guess; started later, _onChange calls pistaAleasa again
	if not stiuta and not t.sursa and fel in (0, 1):
		t.pistaFaraLimba(eticheta, fel)
	t.canal_oprit = opritPeCanalulDeAcum()


def pistaOprita():
	_PISTA_TRADUCERE[0] = None
	_CONTINUT_PISTA.reset()
	_leagaObservatiaContinutului()
	if _INSTANTA[0] is not None:
		_INSTANTA[0].uitaPista()


# ------------------------------------------------------------------ track without language: language guessed by channel

def _componentaSubtitrare(c, continut):
	try:
		return int(c[2]) == continut
	except (TypeError, ValueError, IndexError):
		return False


def _versiuneOriginala(eticheta):
	try:
		from Components.HdsOcrSubtitrari import esteVersiuneOriginala
		return bool(esteVersiuneOriginala(eticheta))
	except Exception:
		return False


def limbaGhicita(eticheta, fel, transponder=True, date=None):
	"""Language (ISO 639-1) of a channel track without declared language (empty label, und, qaa ...), guessed by current
	channel as for OCR (Components/HdsOcrLimbaGhicita): TV guide, audio, other channels on transponder (only with
	transponder=True). For teletext (type 1) DVB subtitle components in guide say nothing (they belong to another track);
	for original version (qaa, orig) only guide. Only channel tracks (DVB 0, teletext 1): a movie from file has no channel.
	"" when unknown. data: {"components", "audio", "transponder"} (probes), otherwise current channel."""
	if fel not in (0, 1):
		return u""
	try:
		from Components import HdsOcrLimbaGhicita as G
	except Exception:
		return u""
	try:
		if date is None:
			date = G.dateCanalDeAcum() or {}
		componente = list(date.get("componente") or ())
		if fel == 1:
			componente = [c for c in componente if not _componentaSubtitrare(c, G.CONTINUT_SUBTITRARE)]
		if _versiuneOriginala(eticheta):
			l = G.dinComponenteSubtitrare(componente) if fel == 0 else None
		else:
			l = G.ghiceste(componente, date.get("audio"), date.get("transponder") if transponder else None)[0]
	except Exception as e:
		_jurnal("ghicirea limbii: %s" % e.__class__.__name__)
		return u""
	return cod2(l) if l else u""


# ------------------------------------------------------------------ channels stopped (translation stopped by user on channel)

def _textCanal(valoare, maxim):
	if isinstance(valoare, bytes):
		valoare = valoare.decode("utf-8", "replace")
	t = u"%s" % (valoare or u"",)
	return u"".join(c for c in t if ord(c) >= 32 and c not in u"\u0086\u0087")[:maxim].strip()


def _citesteCanaleOprite(cale=None):
	"""OrderedDict key -> name, from CALE_CANALE_OPRITE; a missing, corrupted or too large file = no channel"""
	cale = cale or CALE_CANALE_OPRITE
	rez = OrderedDict()
	try:
		if os.path.getsize(cale) > MAX_OCTETI_CANALE:
			_jurnal("canalele oprite: fisierul e prea mare, se ignora")
			return rez
		with open(cale, "rb") as f:
			date = json.loads(f.read().decode("utf-8"))
		for intrare in (date.get("canale") or [])[:MAX_CANALE_OPRITE]:
			if isinstance(intrare, (list, tuple)) and intrare:
				cheie = _textCanal(intrare[0], 300)
				if cheie and cheie not in rez:
					rez[cheie] = _textCanal(intrare[1] if len(intrare) > 1 else u"", MAX_NUME_CANAL)
	except (OSError, IOError):
		pass
	except Exception as e:
		_jurnal("canalele oprite nu se pot citi: %s" % e.__class__.__name__)
		return OrderedDict()
	return rez


def _scrieCanaleOprite(canale, cale=None):
	"""atomic write (.new, fsync, os.replace); file is deleted when list is empty -> True if written"""
	cale = cale or CALE_CANALE_OPRITE
	try:
		if not canale:
			if os.path.exists(cale):
				os.remove(cale)
			return True
		dosar = os.path.dirname(cale)
		if dosar and not os.path.isdir(dosar):
			os.makedirs(dosar)
		date = json.dumps({"v": 1, "canale": [[c, n] for c, n in list(canale.items())[:MAX_CANALE_OPRITE]]},
			ensure_ascii=False, separators=(",", ":")).encode("utf-8")
		nou = cale + ".nou"
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except Exception as e:
		_jurnal("canalele oprite nu se pot scrie: %s" % e.__class__.__name__)
		return False


def canaleOprite(cale=None):
	"""[{"key", "name"}] in order of stopping"""
	return [{"cheie": c, "nume": n} for c, n in _citesteCanaleOprite(cale).items()]


def opritPeCanal(cheie, cale=None):
	return bool(cheie) and cheie in _citesteCanaleOprite(cale)


def _refDeAcum():
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		return nav.getCurrentlyPlayingServiceReference() if nav is not None else None
	except Exception:
		return None


def _numeServiciu(ref):
	try:
		from ServiceReference import ServiceReference
		return _textCanal(ServiceReference(ref).getServiceName(), MAX_NUME_CANAL)
	except Exception:
		return u""


def canalDeAcum(ref=None):
	"""(key, name) of the channel that is running (for a recording, its original channel; Components/HdsPisteLimbi.cheieCanal),
	or (None, "")"""
	ref = ref if ref is not None else _refDeAcum()
	if ref is None:
		return None, u""
	try:
		from Components import HdsPisteLimbi as L
		cheie = L.cheieCanal(ref)
	except Exception:
		cheie = None
	if not cheie:
		return None, u""
	nume = u""
	try:
		cale = ref.getPath()
	except Exception:
		cale = u""
	if cale and cale.startswith("/"):
		try:
			from enigma import eServiceCenter, eServiceReference, iServiceInformation
			info = eServiceCenter.getInstance().info(ref)
			origine = info and info.getInfoString(ref, iServiceInformation.sServiceref)
			nume = _numeServiciu(eServiceReference(origine)) if origine else u""
		except Exception:
			nume = u""
	else:
		nume = _numeServiciu(ref)
	return cheie, nume


def opritPeCanalulDeAcum(cale=None):
	"""translation is stopped by user on the channel that works now"""
	return opritPeCanal(canalDeAcum()[0], cale)


def stareCanale(cale=None):
	"""{"now": {"key", "name", "stopped"} or None (no channel), "stopped": [{"key", "name"}]}, for screen and web"""
	canale = _citesteCanaleOprite(cale)
	cheie, nume = canalDeAcum()
	acum = {"cheie": cheie, "nume": nume or canale.get(cheie, u""), "oprit": cheie in canale} if cheie else None
	return {"acum": acum, "oprite": [{"cheie": c, "nume": n} for c, n in canale.items()]}


def puneOpritPeCanal(cheie, oprit, nume=u"", cale=None):
	"""Stops (stopped=True) or restarts translation on channel `cheie`, saved on the spot. On the current channel the
	translator finds out immediately, and the channel subtitle is chosen again (Components/HdsPisteLimbi). -> True if saved
	(even when there was nothing to change)."""
	cheie = _textCanal(cheie, 300)
	if not cheie:
		return False
	canale = _citesteCanaleOprite(cale)
	if bool(oprit) == (cheie in canale):
		return True
	if oprit:
		if len(canale) >= MAX_CANALE_OPRITE:
			canale.popitem(last=False)
		canale[cheie] = _textCanal(nume, MAX_NUME_CANAL)
	else:
		canale.pop(cheie, None)
	if not _scrieCanaleOprite(canale, cale):
		return False
	_jurnal("traducerea %s pe un canal" % ("oprita" if oprit else "pornita din nou"))
	t = _INSTANTA[0]
	if t is not None and cheie == canalDeAcum()[0]:
		t.canal_oprit = bool(oprit)
		try:
			from Components import HdsPisteLimbi
			HdsPisteLimbi._traducereSchimbata()
		except Exception as e:
			_jurnal("subtitrarea canalului dupa schimbare: %s" % e.__class__.__name__)
	return True


# SUB1912A (Eduard 18.12 19:57): the row "Translated into <language>" in Subtitle selection (SUBTITLE key,
# Screens/AudioSelection.py) and on the web page of the tracks: one OK turns the translation of the text subtitles on
# or off on the channel being watched, without going through the menu.
TEXT_RAND_TRADUSA = N_("Tradusă în %s")
STARE_PORNITA, STARE_OPRITA, STARE_CONFIGURARE = "pornit", "oprit", "configurare"


def traducereActivaAici(s=None):
	"""translation of the text subtitles turned on and not stopped on the channel being watched"""
	s = s or initConfig()
	return bool(s.pornit.value) and not opritPeCanalulDeAcum()


# menu languages that write language names with a capital letter (elsewhere "Tradusă în română", "Traduit en roumain")
LIMBI_NUME_MAJUSCULA = ("en", "de", "nl", "fy", "lb")


def textRandTradusa(s=None):
	"""the text of the row: "Translated into Romanian" (target language of the translation)"""
	nume = numeLimba(limbaTinta(s))
	if limbaMeniului() not in LIMBI_NUME_MAJUSCULA and nume[:1].isupper():
		nume = nume[:1].lower() + nume[1:]
	return _t(TEXT_RAND_TRADUSA) % nume


def areServiciuGata(s=None):
	"""at least one service of the chain has all its fields (key, address, model): translation can start"""
	try:
		return any(not ceLipseste(c) for c in lantul(s))
	except Exception as e:
		_jurnal("serviciile gata: %s" % e.__class__.__name__)
		return False


def comutaPeCanal(s=None, salveaza=None):
	"""OK on the row. On -> off only on this channel (remembered on the channel, as from the settings). Off -> on: the
	translation turned on (also globally when it was off) and on this channel. Without any service ready nothing
	changes and the caller opens the translation settings. Returns STARE_PORNITA, STARE_OPRITA or STARE_CONFIGURARE."""
	s = s or initConfig()
	cheie, nume = canalDeAcum()
	if traducereActivaAici(s):
		if cheie and puneOpritPeCanal(cheie, True, nume):
			return STARE_OPRITA
		# no channel key (a stream without reference): only the global switch can stop it
		s.pornit.value = False
		_salveazaPornit(s, salveaza)
		return STARE_OPRITA
	if not areServiciuGata(s):
		return STARE_CONFIGURARE
	if not s.pornit.value:
		s.pornit.value = True
		_salveazaPornit(s, salveaza)
	if cheie and opritPeCanal(cheie):
		puneOpritPeCanal(cheie, False, nume)
	return STARE_PORNITA


def _salveazaPornit(s, salveaza=None):
	"""the on/off switch saved now (the notifiers link the kernel and choose the subtitle again)"""
	try:
		s.pornit.save()
		if salveaza is not None:
			salveaza()
		else:
			from Components.config import configfile
			configfile.save()
	except Exception as e:
		_jurnal("salvarea comutatorului: %s" % e.__class__.__name__)


# On current channel translation is stopped by user (diagnosis after Save, TV and web)
TEXT_CANAL_OPRIT = N_("Pe canalul de acum traducerea e oprită.")
TEXT_RAND_CANAL = N_("Traducerea pe canalul de acum")
TEXT_AJUTOR_CANAL = N_("Nu: pe canalul acesta subtitrările nu se mai traduc și nu mai pornesc singure pentru traducere.")
TEXT_CANALE_OPRITE = N_("Canalele fără traducere")


def notaCitireNvidia():
	return _t("Textul tradus este trimis la NVIDIA cu cheia ta. Magpie poate citi în aceste limbi %s.") % "ar, de, en, es, fr, hi, it, ja, ko, pt, vi, zh"


def _citesteNvidia(texte, limba):
	try:
		if texte and _valoareSetare(initConfig(), "citire_nvidia", False):
			from Components import HdsNvidia
			HdsNvidia.citeste(" ".join(texte), limba)
	except Exception as exc:
		_jurnal("NVIDIA TTS: %s" % type(exc).__name__)


def _paginaNativaVeche(HdsVorbireTV, generatie):
	"""SUB1912A: the page was given to a native speech reading (HdsVorbireTV.leagaPagina) that is no longer the current
	one (another channel, a seek, another epoch). A page that is not native, or one of the current reading: False."""
	try:
		leg = getattr(HdsVorbireTV, "_pagini", {}).get(generatie)
		if not leg:
			return False
		v = HdsVorbireTV.nativa()
		return not (v is leg[0] and leg[1] == getattr(v, "canal_prioritate", None) and
			(len(leg) < 3 or leg[2] == getattr(v, "epoca_nativa", 0)))
	except Exception as e:
		_jurnal("pagina nativa: %s" % e.__class__.__name__)
		return False


def pentruNucleu(widget, t=None):
	"""function given to eSubtitleWidget.setTranslationHandler"""
	t = t or instanta()

	def laPagina(generatie, texte, fel=0, intarziere_ms=-1):
		v = None
		if generatie and t is _INSTANTA[0] and _PISTA_TRADUCERE[0] is not None and any(liniiElement(t) for t in texte):
			_CONTINUT_PISTA.observa(_CONTINUT_PISTA.generatie, fel, text=True)
		try:
			HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
			from Components import HdsFraze
			din_fata = False
			if not generatie and t is _INSTANTA[0]:
				from Components import HdsPisteLimbi
				din_fata = HdsFraze.dinFata(HdsPisteLimbi.infobarActiv()) is not None
			if not generatie and not din_fata and HdsFraze.eViu():
				return False		# PRP2112A: a live page announced before its time is not translated by itself
			v = HdsVorbireTV.pagina(texte) if HdsVorbireTV is not None else None
			if v and v.inghite:
				# SPS2112A: a notice of the station while the speech is recognised: neither shown nor read in its place
				if not generatie:
					return False
				widget.requireTranslation(generatie)
				widget.setTranslation(generatie, [])
				return True
			if t.avans:
				rez = t.dinAvans(texte, v.cfg_nativa["tinta"] if v else limbaTinta())
				if rez is not None:
					if v and generatie:
						HdsVorbireTV.leagaPagina(generatie, v, len(texte), texte)
						HdsVorbireTV.rezultatNativ(generatie, rez)
					return rez
			if (generatie or din_fata) and t is _INSTANTA[0] and any(liniiElement(x) for x in texte):
				if v:
					lant = v.cfg_nativa["traducere"]
				else:
					lant = lantul() if initConfig().pornit.value and not _tvStins() else ()
				lant = [c for c in lant if not ceLipseste(c)]
				if lant and not t.motivFaraTraducere(lant[0]["tinta"]):
					tinta = v.cfg_nativa["tinta"] if v else lant[0]["tinta"]
					if generatie:
						from Components import HdsImagineIntarziata, HdsPisteLimbi
						HdsImagineIntarziata.subtitrareTradusa(HdsPisteLimbi.infobarActiv())
					elif HdsFraze.paginaDinFata(texte, lant, t.sursa, tinta):
						return False		# IAT2112A: a live subtitle read ahead of the late picture
					if generatie and HdsFraze.pagina(widget, generatie, texte, lant, t.sursa, tinta):
						if v:
							v.nativ_esec = False
						return True
			if v:
				# SUB1912A: no widget.requireTranslation here any more. With it the kernel cleared a station subtitle whose
				# translation failed (queueOriginal), so nothing was on screen while the chain was down (phoenix HD, TTX
				# 777, Gemini 503; Eduard 18.12 19:59 and 20:04: "while the translation is missing, the line in ORIGINAL")
				HdsVorbireTV.leagaPagina(generatie, v, len(texte), texte)
				lant = [dict(c, tinta=v.cfg_nativa["tinta"], integral=True) for c in v.cfg_nativa["traducere"]]
				if not lant:
					# SUB1912A: no translation service for speech: the station subtitle stays in its original (with the
					# mark), never a status text in its place (the dub would read it; the line would be hidden)
					return None
				rez = t.laPagina(generatie, texte, fel, intarziere_ms, cfg=lant[0], rezerve=lant[1:],
					mesaj_lipsa=v.cfg_nativa.get("mesaj_traducere", ""),
					servicii_pregatite=v.cfg_nativa.get("servicii_pregatite"))
				if isinstance(rez, list):
					v.traducere_detaliu = dict(getattr(t, "eroare_integrala", {}) or {})
					# the speech side keeps its state; the screen always gets the translated line, also when the
					# speech side does not take it (a translation equal to the original, "Oh ho ho.")
					HdsVorbireTV.rezultatNativ(generatie, rez)
				# True: the translation comes through setTranslation; False: already in the target language (clean
				# original); None: not translated now, the original with the mark. A failed chain is told once, by
				# _eroare, as a short notification, never in place of the line.
				return rez
			if HdsVorbireTV is not None and not initConfig().pornit.value:
				return False
			return t.laPagina(generatie, texte, fel, intarziere_ms)
		except Exception as e:
			_jurnal("pagina: %s" % e)
			return None			# does not translate: kernel shows original with mark
	return laPagina


def _clasaNucleu():
	from enigma import eSubtitleWidget
	return eSubtitleWidget


def puneLegatura(widget=None):
	"""function put in kernel (translation on) or removed; OCR follows (for DVB). -> True if put"""
	pusa = False
	try:
		w = widget if widget is not None else _clasaNucleu()
		pune = getattr(w, "setTranslationHandler", None)
		if pune is None:
			_jurnal("enigma2 fara eSubtitleWidget.setTranslationHandler: subtitrarile raman netraduse")
		else:
			s = initConfig()
			t = instanta()
			HdsVorbire = sys.modules.get("Components.HdsVorbire")
			if s.pornit.value or (HdsVorbire is not None and HdsVorbire.initConfig().pornit.value):
				t.widget = w
				w.setTranslationMode(1 if s.afisare.value == "sub" else 0)
				w.setTranslationWait(t.asteptareMs())
				# mark of untranslated subtitle and reading time (kernel before 0.2.8 does not have them)
				semn = getattr(w, "setTranslationMark", None)
				if semn is not None:
					semn(textNetradus())
				citire = getattr(w, "setReadingTime", None)
				if citire is not None:
					citire(*timpCitire(s))
				pune(pentruNucleu(w, t))
				pusa = True
				_jurnal("pornit (%s)" % s.serviciu.value)
			else:
				t.widget = None
				pune(None)
				_jurnal("oprit")
	except Exception as e:
		_jurnal("legatura cu nucleul: %s" % e)
	try:
		from Components import HdsOcrSubtitrari
		HdsOcrSubtitrari.puneLegatura()
	except Exception as e:
		_jurnal("OCR: %s" % e)
	return pusa


def _laSchimbare(element=None, serviciu=None):
	HdsVorbire = sys.modules.get("Components.HdsVorbire")
	if HdsVorbire is not None:
		HdsVorbire.setariSchimbate()
	instanta().setariSchimbate(serviciu)
	if element is None or element is initConfig().pornit:
		# translation started over a subtitle that is already working: guessed language and stopped channel are found now
		try:
			if _PISTA_TRADUCERE[0] is not None:
				pistaAleasa(_PISTA_TRADUCERE[0])
		except Exception as e:
			_jurnal("pista de acum dupa setari: %s" % e.__class__.__name__)
	puneEticheteleServiciilor()		# a changed address: (local) or (on internet) after it
	try:
		from Components import HdsTraducereEpg
		HdsTraducereEpg.setariSchimbate(element)
	except Exception as e:
		_jurnal("EPG: %s" % e)
	try:
		from Components import HdsTraducereTexte
		HdsTraducereTexte.setariSchimbate(element)
	except Exception as e:
		_jurnal("teletext si HbbTV: %s" % e)
	puneLegatura()


def textCheiDinNou():
	"""note for screen and web while old keys are set aside (Keys.deDinNou); "" otherwise"""
	try:
		de_pus = chei().deDinNou()
	except Exception:
		de_pus = False
	return _t("Cheile de traducere trebuie puse din nou: cele salvate înainte nu se mai pot citi pe acest receptor.") \
		if de_pus else u""


# message "keys must be put again": a few seconds after boot (a window opened over InfoBar before channel
# start postpones it until a key) and with clock (a boot without human at TV does not stay on message;
# once is ensured by moving the file, not by window)
MESAJ_CHEI_DUPA_MS = 8000
MESAJ_CHEI_S = 60
_CEAS_MESAJ = [None]


def _arataMesajCheiDinNou():
	_CEAS_MESAJ[0] = None
	_jurnal("mesaj pe televizor: cheile trebuie puse din nou")
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		text = _t("Cheile de traducere trebuie puse din nou: cele salvate înainte nu se mai pot citi pe acest "
			"receptor. Le pui în Meniu › Setări › Sunet și subtitrări › Traducerea subtitrărilor sau de pe telefon, "
			"cu codul QR de acolo.")
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, MESAJ_CHEI_S, "HdsTraducereChei")
	except Exception as e:
		_jurnal("mesajul nu s-a putut arata: %s" % e)


def _mesajCheiDinNou():
	"""message at boot, once (file has just been set aside), over MESAJ_CHEI_DUPA_MS; on the spot when
	enigma has no eTimer (PC tests)"""
	try:
		from enigma import eTimer
	except ImportError:
		_arataMesajCheiDinNou()
		return
	ceas = eTimer()
	ceas.callback.append(_arataMesajCheiDinNou)
	ceas.start(MESAJ_CHEI_DUPA_MS, True)
	_CEAS_MESAJ[0] = ceas


def _actualizeazaRezerveleVechi(s):
	"""Upgrade the forced 0.8.0 factory list once, before any primary change."""
	if s.migrare_rezerve_google.value:
		return
	if (s.serviciu.value == "azure" and s.rezerve.value == "gemini,libre,openai"
			and not any(adresaServiciului(c, s) for c in CU_ADRESA)):
		depozit = chei()
		cheile = depozit.citeste()
		if getattr(cheile, "in_lucru", False) or depozit.inCurs():
			return
		if not cheile:
			s.rezerve.value = REZERVE_IMPLICITE
			s.rezerve.save()
	# A later removal of Google must survive a restart.
	s.migrare_rezerve_google.value = True
	s.migrare_rezerve_google.save()


def verificaCheileLaPornire(rez=None):
	"""key file verified once, at boot (Keys.verificaLaPornire): old envelope re-encrypted, the one that can
	no longer be read set aside, with message on TV only once -> what was done"""
	if rez is None:
		try:
			rez = chei().verificaLaPornire()
		except Exception as e:
			_jurnal("cheile la pornire: %s" % e.__class__.__name__)
			return ""
	if rez == "deoparte":
		_mesajCheiDinNou()
	elif rez in ("refacut", "recriptat"):
		# initConfig (and mutaServiciulVechi from it) ran before this verification, when keys could not be read:
		# now they can, so the old service (not written in settings) is kept even at this boot
		try:
			s = initConfig()
			if s.serviciu.saved_value is None:
				mutaServiciulVechi(s)
		except Exception as e:
			_jurnal("serviciul vechi dupa chei: %s" % e.__class__.__name__)
	if rez != "incomplet":
		try:
			_actualizeazaRezerveleVechi(initConfig())
		except Exception as e:
			_jurnal("actualizare rezerve: %s" % e.__class__.__name__)
	return rez


def _migreazaFaraChei(s):
	"""Once after restore, with keys already verified. The key press decides startup."""
	if s.migrare_microsoft.value:
		return
	cheile = chei().citeste()
	if getattr(cheile, "in_lucru", False) or chei().inCurs():
		return
	# a server in the house among the reserves is a service of the user too: his text goes nowhere else
	if not cheile and not _areServiciulLui(lantul(s, cheile)):
		if not _googlePrincipal(s):
			return
		s.serviciu.save()
		s.rezerve.save()
	s.migrare_microsoft.value = True
	s.migrare_microsoft.save()


def legaNucleul():
	"""Screens/SubtitleDisplay.py, at boot; settings tracked (only once). First the key file
	(verificaCheileLaPornire), then linking old keys to their addresses."""
	if not _URMARIT[0]:
		depozit = chei()
		if depozit._fundal:
			if depozit._pornire is None:
				depozit.pregatestePornirea(_dupaCitireaCheilor)
			return puneLegatura()
		rez = verificaCheileLaPornire()
		try:
			chei().legaCheileVechi()
		except Exception as e:
			_jurnal("cheile vechi: %s" % e.__class__.__name__)
		_urmaresteSetarileTraducerii(rez)
	return puneLegatura()


def _dupaCitireaCheilor(rez):
	verificaCheileLaPornire(rez)
	# Same migration of old choice even when envelope was already v2 at first read.
	s = initConfig()
	if s.serviciu.saved_value is None:
		mutaServiciulVechi(s)
	_urmaresteSetarileTraducerii(rez)
	puneLegatura()


def _urmaresteSetarileTraducerii(rez):
	if not _URMARIT[0]:
		if rez != "incomplet":
			try:
				_migreazaFaraChei(initConfig())
			except Exception as e:
				_jurnal("serviciul fara cheie la pornire: %s" % e.__class__.__name__)
		# service and reserve row put in settings with current value, only after verificaCheileLaPornire
		# (mutaServiciulVechi looks at the missing row); without configfile.save(): enters at next save
		try:
			from Components import HdsCopieSetari
			initConfig()
			HdsCopieSetari.fixeaza_setari(prefix=HdsCopieSetari.PREFIX_TRADUCERE)
		except Exception as e:
			_jurnal("setarile scrise mereu: %s" % e.__class__.__name__)
		try:
			s = initConfig()
			for e in (s.pornit, s.serviciu, s.afisare, s.dvb, s.limba, s.tarziu, s.citire, s.regiune, s.adresa_libre,
					s.adresa_openai, s.propriu_adresa, s.propriu_metoda,
					s.propriu_corp, s.propriu_tip_corp, s.propriu_antet, s.propriu_raspuns, s.propriu_cale, s.rezerve, s.epg, s.bara):
				e.addNotifier(_laSchimbare, initial_call=False)
			for e in (s.teletext, s.teletext_mod, s.hbbtv, s.hds_fara_cheie):
				e.addNotifier(_laSchimbare, initial_call=False)
			_URMARIT[0] = True
		except Exception as e:
			_jurnal("setarile nu se pot urmari: %s" % e)
