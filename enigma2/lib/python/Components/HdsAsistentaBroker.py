# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaBroker.py: rularea unei operatii din catalogul Asistentei (Components/HdsAsistentaCatalog.py). Cererea
# a fost deja verificata (semnatura si tiparele argumentelor) de HdsAsistenta.py; aici se ruleaza numai operatia ceruta
# si se intoarce raspunsul, filtrat si plafonat.
#
# Orice sesiune permite control complet. Datele de acces raman mascate pe receptor.
# Citirile pastreaza numai exceptiile nodurilor care pot agata driverul sau nucleul.
# Comenzile folosesc mecanismul existent, cu argumente separate si fara shell.
# Asistenta nu ofera operatii de flash sau de scriere directa pe partitiile de pornire.
#
# Fiecare op din catalog are aici o functie (TABEL); o proba cere ca cele doua liste sa coincida. Partea de sus nu
# importa nimic din enigma2: functiile care au nevoie de receptor (captura, mesaj, memoria decodorului, setarile)
# primesc caile si uneltele prin argumente, iar probele de pe PC le dau pe ale lor.

import os
import re
import subprocess
import threading
import json

from Components.HdsInventarDescriptorilor import Inventar

try:
	_
except NameError:
	from gettext import gettext as _

from Components.HdsAsistentaControl import mascheazaParole, MascaValoriCitate, mascheazaMac
from Components.HdsProcFundal import nodOprit

RASPUNS_MAX = 16 * 1024 * 1024      # Textul mare foloseste si citirea pe bucati existenta.
# coada unui fisier mai mare: putin sub plafon, ca randul de inceput si stelutele sa nu taie sfarsitul (_taie)
COADA_MAX = RASPUNS_MAX - 16 * 1024
CAPTURA_MAX = 2 * 1024 * 1024       # o captura (JPEG mic de la 0.6.15; PNG inainte) se plafoneaza aparte
# op-urile de control: numai la nivelul B (omul a lasat bifat "Control complet")
CONTROL = ("taste", "text", "zap", "reporneste", "setare-scrie", "instaleaza", "dezinstaleaza", "repara-actualizarea",
	"repara-buchetele", "comanda", "scrie")
TERMEN_S = 20                       # cat asteapta un extern
MAX_RANDURI_JURNAL = 1000000

CALE_JURNALE = "/home/root/logs"
IMAGE_VERSION = "/etc/image-version"
_INVENTAR_FD = Inventar()
_FD_CONTEXT = threading.local()


def _eroareFD(e):
	_INVENTAR_FD.eroare(e, getattr(_FD_CONTEXT, "operatie", "broker"), _jurnal)


def _cereInventarFD(ctx, op, faza):
	_INVENTAR_FD.cere(op, faza, _mascaTintaFD, _jurnal, ctx.get("stop"))


def _mascaTintaFD(tinta):
	# Adaptor pentru nume de parametri din symlink, cu aceeasi politica PRL1.
	# In particular, PIN-ul nu este un rand config complet intr-o tinta de FD.
	from Components.HdsAsistentaControl import cheieSecreta
	from urllib.parse import unquote
	def parametru(m):
		return m.group(1) + m.group(2) + "=" + ("***" if cheieSecreta(unquote(m.group(2))) else m.group(3))
	tinta = re.sub(r"(^|[/;])([^/=?&;#]+)=([^/?&;#]*)", parametru, tinta)
	# Intr-o valoare query, / si ? pot apartine chiar secretului. Delimitatorii
	# codati sunt recunoscuti fara decodarea sau rescrierea datelor publice.
	codat = r"%(?:25){0,3}"
	cap = re.compile(r"(?i)(?=([?&]|" + codat + r"3f|" + codat + r"26)((?:(?!" +
		codat + r"3d)[^=&#;?])+)(=|" + codat + r"3d))")
	def nivel(delimitator):
		return (len(delimitator) - 3) // 2 + 1 if delimitator.startswith("%") else 0
	intervale = []
	# Lookahead-ul vede si query-ul imbricat intr-un parametru public redirect=.
	for m in cap.finditer(tinta):
		cheie = m.group(2)
		for i in range(4):
			cheie = unquote(cheie)
		if cheieSecreta(cheie):
			inceput = m.end(3)
			# Un %26 intr-o valoare query normala este parte din parola, nu
			# separator. La un URL codat integral, separatorul are nivelul
			# delimitatorilor ? si =, iar un & din parola este codat mai adanc.
			adancime = min(nivel(m.group(1)), nivel(m.group(3)))
			final = r"[&#]"
			if adancime:
				final += r"|%%(?:25){%d}(?:26|23)" % (adancime - 1)
			capat = re.search(final, tinta[inceput:], flags=re.I)
			intervale.append((inceput, inceput + capat.start() if capat else len(tinta)))
	pozitie, bucati = 0, []
	for inceput, capat in intervale:
		if inceput >= pozitie:
			bucati.extend((tinta[pozitie:inceput], "***"))
		pozitie = max(pozitie, capat)
	bucati.append(tinta[pozitie:])
	tinta = "".join(bucati)
	return mascheaza(tinta)


def _curataProces(p, grup=False):
	"""Numai cand niciun cititor nu mai detine fluxurile procesului."""
	try:
		if grup:
			import signal
			_semnalGrup(p.pid, getattr(signal, "SIGKILL", 9))
		if p.poll() is None:
			p.kill()
		p.wait(timeout=5)
	except Exception:
		pass
	finally:
		for nume in ("stdout", "stderr", "stdin"):
			f = getattr(p, nume, None)
			if f is not None:
				try:
					f.close()
				except Exception:
					pass

def _jurnal(text):
	print("[HdsAsistentaBroker] %s" % text)


class Rezultat(object):
	"""Raspunsul unei operatii: text (filtrat) sau octeti (captura), plus cod_iesire si o eticheta de tip."""

	def __init__(self, cod_iesire=0, text=None, octeti=None, tip="text"):
		self.cod_iesire = int(cod_iesire)
		self.text = text
		self.octeti = octeti
		self.tip = tip

	def marime(self):
		if self.octeti is not None:
			return len(self.octeti)
		return len((self.text or "").encode("utf-8", "replace"))


# ---------------------------------------------------------------- filtre si plafoane






# PlayerApp scrie si /utilizator/parola/canal/index.m3u8 sau o adresa fara capat.
# Contextul jurnalului identifica perechea; nu presupunem un ID numeric.
_MSP_PLAYER_RAND = re.compile(r"(?im)^[^\r\n]*\bPlayerApp::processStart\b[^\r\n]*")
_MSP_PLAYER_JSON = re.compile(r'"(?:[^"\\]|\\.)*"')


def _expresiiPlayer():
	forme, hlsr = [], []
	for nivel in range(4):
		cod = "%" + "25" * nivel
		for slash in ("/", cod + "2f"):
			sep = re.escape(slash)
			colon = r"(?::|" + cod + "3a)" if slash == "/" else re.escape(cod + "3a")
			# %2f este separator numai la nivelul adresei; %252f din parola ramane in valoare.
			stop = r"[\s?#\"'<>|\\]" if slash == "/" else r"[\s\"'<>|\\]"
			capete = sep + "|" + stop
			if slash != "/":
				capete += "|" + cod + r"(?:3f|23|26)"
			segment = r"(?:(?!" + capete + r").)+"
			# Numai ruta publica a proxy-ului imaginii este exceptata; un cont pe localhost ramane secret.
			local = r"(?!(?:127\.0\.0\.1|localhost)(?::|" + cod + r"3a)8897" + sep + "tv" + sep + ")"
			inceput = r"\bhttps?" + colon + sep + sep + local + segment + sep
			prefix = r"(?:(?:live|movie|series|timeshifts?|catchup|hls)" + sep + r")?"
			forme.append(re.compile("(" + inceput + prefix + segment + sep + ")(" + segment + ")", re.I))
			hlsr.append(re.compile("(" + inceput + "hlsr" + sep + ")(" + segment + ")(" + sep + segment + sep + ")(" + segment + ")", re.I))
	return tuple(forme), tuple(hlsr)


_MSP_PLAYER_CONTURI, _MSP_PLAYER_HLSR = _expresiiPlayer()
def _parametriPlayer():
	forme = []
	for cod in ("", "%", "%25", "%2525", "%252525"):
		sep = r"[?&;]" if not cod else cod + r"(?:3f|26|3b)"
		asignare = r"(?:=|%(?:25){0,3}3d)"
		capat = r"[&#;]" if not cod else r"(?:[&#;]|" + cod + r"(?:26|23|3b))"
		cheie = r"(?:(?!" + asignare + "|" + capat + r")[^\s\"'<>])+"
		valoare = r"(?:(?!" + capat + r")[^\s\"'<>])*"
		forme.append(re.compile("(" + sep + ")(" + cheie + ")(" + asignare + ")(" + valoare + ")", re.I))
	return tuple(forme)


_MSP_PLAYER_QUERY = _parametriPlayer()
_MSP_PLAYER_CHEIE = re.compile(r"(?i)^(?:password|passwd|passphrase|pass|pwd|pin[0-9]*|(?:[\w.-]*[_.-])?(?:token|key|secret)|authorization|auth)$")


def _queryPlayer(m):
	from urllib.parse import unquote
	cheie = m.group(2)
	for _nivel in range(4):
		nou = unquote(cheie)
		if nou == cheie:
			break
		cheie = nou
	if _MSP_PLAYER_CHEIE.fullmatch(cheie):
		# Regulile vechi cu password= nu trebuie sa inghita un camp public dupa %26.
		asignare = m.group(1)[:-2] + "3d" if m.group(1).startswith("%") and m.group(3) == "=" else m.group(3)
		return m.group(1) + m.group(2) + asignare + "***"
	return m.group()


def _textPlayer(text):
	if "playerapp::processstart" not in text.lower():
		return text
	def rand(m):
		linie = m.group()
		for forma in _MSP_PLAYER_HLSR:
			linie = forma.sub(lambda p: p.group(1) + "***" + p.group(3) + "***", linie)
		for forma in _MSP_PLAYER_CONTURI:
			linie = forma.sub(lambda p: p.group(1) + "***", linie)
		for forma in _MSP_PLAYER_QUERY:
			linie = forma.sub(_queryPlayer, linie)
		return linie
	return _MSP_PLAYER_RAND.sub(rand, text)


def _mascheazaPlayer(text):
	"""Numai copia pentru asistenta; desface citarea JSON, nu codarea adreselor."""
	def citat(m):
		if "\\" not in m.group():
			return m.group()
		import json
		try:
			valoare = json.loads(m.group())
		except ValueError:
			return m.group()
		nou = _textPlayer(valoare)
		return json.dumps(nou, ensure_ascii=False) if nou != valoare else m.group()
	# Si markerul poate fi scris cu \u; incercam sirurile citate inaintea portii textuale.
	if "\\" in text:
		text = _MSP_PLAYER_JSON.sub(citat, text)
	return _textPlayer(text)


def mascheaza(text, fisier_portal=False):
	"""Iesirea spre echipa: parolele si setarile cu jetoane, chei sau PIN-uri devin ***. In 0.7.8
	si 0.7.9 pleca totul in clar (REGULA 0); pusa la loc in 0.8.0 (Eduard, 24.11.2026 11:39). Randurile modulelor de acces,
	gazdele, porturile si MAC-urile receptorului raman; MAC-urile portalurilor IPTV devin 00:1A:79:**:**:** (MSM0512A,
	HdsAsistentaControl.mascheazaMac). Trece aici orice raspuns text, al
	oricarei operatii (ruleaza). fisier_portal: textul e al unui fisier de portaluri (_FISIERE_PORTAL), deci toate
	MAC-urile lui, in afara celor ale receptorului, sunt de portal."""
	text = text or ""
	if fisier_portal:
		text = mascheazaMac(text, fisier_portal=True)
	return faraParolaLocala(mascheazaParole(_mascheazaPlayer(text)))


# MSM0512A: fisierele portalurilor IPTV (EStalker, AJPanel > IPTV, alte pluginuri Stalker): orice MAC din ele, in afara
# celor ale receptorului, e al unui portal, si fara alt semn in continut (op citeste si comanda dupa calea sau comanda
# ceruta, prin _cuMacPortal in TABEL; op scrie dupa calea fisierului)
_FISIERE_PORTAL = re.compile(r"(?i)stalker|e-portals|portal\.config|portals?\.(?:txt|json)")


def _cuMacPortal(functie):
	"""MSM0512A: op citeste si op comanda pe un fisier al portalurilor (_FISIERE_PORTAL in calea sau comanda ceruta): toate
	MAC-urile raspunsului, in afara celor ale receptorului, se ascund ca MAC-uri de portal. mascheaza (ruleaza) vine dupa."""
	def op(ctx, args):
		rez = functie(ctx, args)
		if rez.text and args and _FISIERE_PORTAL.search(str(args[0])):
			rez.text = mascheazaMac(rez.text, fisier_portal=True)
		return rez
	op.__name__, op.__doc__ = functie.__name__, functie.__doc__
	return op


# un MAC citit mascat (00:1A:79:**:**:**) si scris inapoi ar pune stelute peste MAC-ul omului (op scrie)
_MAC_MASCAT = re.compile(rb"(?i)\*\*(?::|-|%3a)\*\*(?::|-|%3a)\*\*")


# Fisierele care sunt ele insele parole, fara eticheta dupa care sa se scoata valoarea: parola de acasa (hdsatelit-ssh),
# numele si parola VPN-ului, .netrc, chap-secrets. Continutul lor nu pleaca, nici cu op citeste, nici cu op comanda
# (Eduard, 24.11.2026 11:58: „sa nu mai ajunga la noi parole”). Restul caii raman de citit.
_FISIERE_PAROLE = re.compile(r"(?i)hdsatelit-ssh/parola(?![\w-])|\.netrc\b|(?:chap|pap)-secrets|"
	r"(?:^|[/\s\"'])(?:auth|userpass|credentials|login)(?:[._-][\w.-]*)?\.(?:txt|pass|conf|up)\b|/auth-user-pass\b")
TEXT_FISIER_PAROLE = "(fisier cu parole: continutul nu pleaca de pe receptor)"     # pentru echipa, ca celelalte raspunsuri
CALE_PAROLA_LOCALA = "/etc/hdsatelit-ssh/parola"
_PAROLE_BANALE = frozenset(("root", "admin", "pass", "password", "parola", "1234", "12345", "123456", "enigma2", "hdsatelit"))


def faraParolaLocala(text):
	"""Parola de acasa pusa de om, oriunde apare fara eticheta. Una scurta sau obisnuita (root, 1234) se scoate numai cand e
	tot randul: altfel s-ar strica jurnalele."""
	try:
		with open(CALE_PAROLA_LOCALA, encoding="utf-8", errors="replace") as f:
			parola = f.read(300).strip("\r\n")
	except OSError:
		return text
	if not parola.strip() or parola not in text:
		return text
	if len(parola) >= 6 and parola.lower() not in _PAROLE_BANALE:
		return text.replace(parola, "***")
	return "\n".join("***" if r.strip() == parola else r for r in text.split("\n"))


def _taie(text, limita=RASPUNS_MAX):
	octeti = (text or "").encode("utf-8", "replace")
	if len(octeti) <= limita:
		return text or ""
	return octeti[:limita].decode("utf-8", "ignore") + "\n... (raspuns taiat la %d octeti)" % limita


def _citeste(cale, maxim=RASPUNS_MAX, lista=False):
	try:
		with open(cale, "rb") as f:
			date = f.read(maxim + 1)
		if lista:
			from Components.HdsListeText import text_lista
			return text_lista(date)
		return date.decode("utf-8", "replace")
	except Exception as e:
		_eroareFD(e)
		return "(nu se poate citi %s: %s)" % (os.path.basename(cale), type(e).__name__)


def _citesteCoada(cale, maxim=RASPUNS_MAX):
	"""Ultimii `maxim` octeti ai unui fisier obisnuit (fara primul rand, taiat, cand fisierul e mai mare)."""
	try:
		marime = os.path.getsize(cale)
		cod, date, eroare = _citesteBucati(cale, max(0, marime - maxim), maxim, TERMEN_CITIRE_S, mascat=True)
		if eroare:
			return "(nu se poate citi %s: %s)" % (os.path.basename(cale), eroare)
		text = date.decode("utf-8", "replace")
		if marime > maxim:
			text = text.split("\n", 1)[-1]
		return text
	except Exception as e:
		return "(nu se poate citi %s: %s)" % (os.path.basename(cale), type(e).__name__)


BUCATA_CITIRE = 16384     # cat cere o citire din fisier (o citire de 16 KiB din /proc/bus/nim_sockets merge pe Vu+ 4K)


def _citesteBucati(cale, de_la=0, maxim=RASPUNS_MAX, termen=10, mascat=False):
	"""Octetii unui fisier de la `de_la`, cel mult `maxim`, cititi in Python cu citiri de BUCATA_CITIRE, pe un fir cu
	termen (un disc care nu raspunde nu tine sesiunea). -> (cod, octeti, eroare): cod 0 bun, 1 eroare (octetii de pana
	atunci raman: un driver care da eroare la a doua citire lasa totusi textul primei), 124 dupa termen.
	Asistenta 636002 (Vu+ Ultimo 4K, 14.11.2026): head pe /proc/bus/nim_sockets da Input/output error, iar citirea din
	Python a aceluiasi fisier (op tunere) merge."""
	import threading
	stare = {"bucati": [], "eroare": None, "gata": False}
	operatie_fd = getattr(_FD_CONTEXT, "operatie", "broker")

	def lucru():
		_FD_CONTEXT.operatie = operatie_fd
		try:
			if mascat:
				# Prefixul se parcurge fara a-l retine: numai contextul citat trece intre randuri.
				# Altfel primul rand cerut poate continua o parola inceputa mult mai sus.
				context = MascaValoriCitate()
				with open(cale, "rb") as f:
					inceput = 0
					pana = de_la + maxim
					randuri, curate = [], []
					capat = 0
					while capat < pana:
						if stare.get("anulat"):
							return
						rand = f.readline()
						if not rand:
							break
						curat = context.aplica(rand.decode("utf-8", "replace")).encode("utf-8", "replace")
						if capat + len(rand) > de_la:
							if not randuri:
								inceput = capat
							randuri.append(rand)
							curate.append(curat)
						capat += len(rand)
					stare["randuri"] = randuri
					stare["curate"] = curate
					stare["inceput"] = inceput
				stare["gata"] = True
				return
			fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
			try:
				ramas = maxim
				if de_la:
					try:
						os.lseek(fd, de_la, os.SEEK_SET)
					except OSError:
						# fisierele din /proc fara cautare: octetii de dinainte se citesc si se arunca
						sari = de_la
						while sari > 0:
							b = os.read(fd, min(BUCATA_CITIRE, sari))
							if not b:
								break
							sari -= len(b)
				while ramas > 0:
					b = os.read(fd, min(BUCATA_CITIRE, ramas))
					if not b:
						break
					stare["bucati"].append(b)
					ramas -= len(b)
			finally:
				os.close(fd)
		except Exception as e:
			_eroareFD(e)
			stare["eroare"] = "%s: %s" % (type(e).__name__, getattr(e, "strerror", None) or e)
		stare["gata"] = True

	fir = threading.Thread(target=lucru, name="hds-asistenta-citire")
	fir.daemon = True
	try:
		fir.start()
	except Exception as e:
		_eroareFD(e)
		return 1, b"", type(e).__name__
	fir.join(termen)
	if mascat and stare["gata"] and not stare["eroare"]:
		# Termenul este al citirii de pe disc, nu al filtrarii textului deja citit.
		randuri = stare.get("randuri", [])
		inceput = stare.get("inceput", de_la)
		pana = de_la + maxim
		for rand, citat in zip(randuri, stare.get("curate", [])):
			curat = mascheaza(citat.decode("utf-8", "replace")).encode("utf-8", "replace")
			# Spatiile pastreaza pozitia randului urmator dupa o parola scurtata la ***.
			if curat != rand:
				final = b"\n" if rand.endswith(b"\n") else b""
				n = len(rand) - len(final)
				curat = curat.rstrip(b"\n")[:n].ljust(n, b" ") + final
			stare["bucati"].append(curat[max(0, de_la - inceput):pana - inceput])
			inceput += len(rand)

	octeti = b"".join(stare["bucati"])
	if not stare["gata"]:
		stare["anulat"] = True
		return 124, octeti, "termen"
	return (1 if stare["eroare"] else 0), octeti, stare["eroare"]


def _prioritate(argv):
	import sys
	profil = getattr(sys.modules.get("Components.HdsPaznic"), "memoriePutina", lambda: False)
	if not profil():
		return argv
	import shutil
	prefix = []
	if shutil.which("nice"):
		prefix += ["nice", "-n", "19"]
	if shutil.which("ionice"):
		prefix += ["ionice", "-c", "3"]
	return prefix + list(argv)


def _ruleaza(argv, termen=TERMEN_S, limita=RASPUNS_MAX):
	"""Un extern, cu lista de argumente (fara shell), termen si plafon. -> (cod_iesire, text)."""
	try:
		p = subprocess.Popen(_prioritate(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
			stdin=subprocess.DEVNULL, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"})
	except Exception as e:
		_eroareFD(e)
		return 127, "(nu se poate porni %s: %s)" % (argv[0], type(e).__name__)
	try:
		try:
			iesire, _err = p.communicate(timeout=termen)
		except subprocess.TimeoutExpired:
			return 124, "(a trecut termenul de %d s)" % termen
		text = (iesire or b"")[:limita + 1].decode("utf-8", "replace")
		return p.returncode, text
	except Exception as e:
		_eroareFD(e)
		raise
	finally:
		_curataProces(p)


# ---------------------------------------------------------------- operatiile (nivelul A)

def textActualizari(A=None):
	"""Fotografia deja cunoscuta, fara cautare, credentiale sau migrarea feedurilor."""
	if A is None:
		import sys
		A = sys.modules.get("Components.HdsActualizari")
	canal = _("indisponibil în această versiune")
	if callable(getattr(A, "testeri_pornit", None)):
		try:
			canal = _("pornit") if A.testeri_pornit() else _("oprit")
		except (OSError, ValueError, AttributeError):
			canal = _("necunoscut")
	elif callable(getattr(getattr(A, "P", None), "citeste_configurarea", None)):
		# Versiunile fara API-ul bifei au tot sursele opkg efective.
		# Citirea configurarii nu deschide .netrc si nu cere feedul.
		try:
			conf = A.P.citeste_configurarea(getattr(getattr(A, "actualizari", None), "radacina", "/"))
			pornit = any(re.match(r"^https?://stb\.hdsatelit\.com/feed/testeri/", adresa or "")
				for _nume, adresa in conf.surse)
			canal = _("pornit") if pornit else _("oprit")
		except (OSError, ValueError, AttributeError):
			canal = _("necunoscut")
	lucru = getattr(A, "actualizari", None)
	rez = dict(getattr(lucru, "rezultat", None) or {})
	if rez.get("stare") in (getattr(A, "LA_ZI", "la-zi"), getattr(A, "DISPONIBILA", "disponibila")) and rez.get("cautat_la"):
		import time
		# Reinstalarile nu inseamna pachete ramase in urma.
		n = len({p["nume"] for p in rez.get("pachete", []) if isinstance(p, dict) and
			p.get("nume") and not p.get("reinstaleaza")})
		ora = time.strftime("%d.%m.%Y %H:%M", time.localtime(rez["cautat_la"]))
		return _("Canalul testerilor: %s; pachete în urmă la ultima căutare: %d (%s).") % (canal, n, ora)
	return _("Canalul testerilor: %s; pachete în urmă: necunoscute, caută actualizări.") % canal


def op_info(ctx, args):
	parti = []
	parti.append(textActualizari())
	ver = _citeste(ctx.get("image_version", IMAGE_VERSION), 4096).strip()
	if ver:
		parti.append("Imagine:\n" + ver)
	parti.append("Nucleu: " + _citeste("/proc/version", 1024).strip())
	parti.append("Uptime: " + _citeste("/proc/uptime", 128).strip())
	parti.append("Memorie:\n" + _citeste("/proc/meminfo", 4096).strip())
	cod, disc = _ruleaza(["df", "-h"], limita=16384)
	parti.append("Disc:\n" + disc.strip())
	parti.append("Temperaturi:\n" + _temperaturi(ctx))
	parti.append("Ceas:\n" + _ceas(ctx))
	parti.append(_("Descriptorii procesului (ultimul eșantion):") + "\n" +
		json.dumps(_INVENTAR_FD.raport(), ensure_ascii=True, sort_keys=True))
	# PZR0512A: paza rutei video nu mai sta pe ecranul asistentei (omul nu are ce face cu ea); echipa o afla aici
	try:
		from Components import HdsPazaRetea
		paza = HdsPazaRetea.pentru_echipa()
	except Exception:
		paza = ""
	if paza:
		parti.append("Paza retelei:\n" + paza)
	# ce operatii stie receptorul acesta (unealta echipei alege dupa ele, de pilda "concluzii" din 0.6.13)
	parti.append("Operatii asistenta: " + " ".join(sorted(TABEL)))
	return Rezultat(0, text="\n\n".join(p for p in parti if p))


def _stareCeas():
	"""Starea ceasului din enigma2 (Components.HdsCeas), numai daca sincronizatorul e deja pornit (mytest.py). Operatiile
	ruleaza pe firul asistentei: nimic din C++ (nici timere, nici eDVBLocalTimeHandler), numai ce tine sincronizatorul in
	Python (starea orei vazuta ultima data pe firul enigma2, stare_vazuta)."""
	from Components import HdsCeas as C
	s = C._unic[0]
	if s is None:
		return None
	cod = s.stare_vazuta
	return {"mod": s.mod(), "server": s.server(), "in_curs": s.proces is not None,
		"transponder_pornit": bool(s.dvb_pornit),
		"stare_ceas": C.NUME_STARI[cod] if isinstance(cod, int) and 0 <= cod < len(C.NUME_STARI) else "",
		"ultima": dict(s.ultima), "esecuri": s.esecuri, "salvat": C.citesteCeasSalvat(s.cale_ceas) or 0,
		"sigura_salvata": C.citesteCeasSalvat(s.cale_sigura) or 0,
		# a treia sursa, ora prin HTTPS de la serverul nostru (din 0.7.6, CLK)
		"https": dict(getattr(s, "https", None) or {}), "https_in_curs": bool(getattr(s, "https_in_curs", False))}


def _ceas(ctx):
	"""De unde are receptorul ora (greseala 1265: un receptor fara ceas cu baterie ramasese ore in urma): ora UTC de acum,
	sursa aleasa, starea (salvata, provizorie, sigura), ultima incercare NTP cu motivul, esecurile la rand, ora salvata
	si programele NTP din imagine. Numai citiri."""
	import time
	fmt = "%Y-%m-%d %H:%M:%S"
	randuri = ["Ora receptorului (UTC): " + time.strftime(fmt, time.gmtime())]
	try:
		s = (ctx.get("ceas") or _stareCeas)()
	except Exception as e:
		s = False
		randuri.append("Starea: necitita (%s)" % e.__class__.__name__)
	if s:
		u = s.get("ultima") or {}
		randuri.append("Sursa: %s, server %s; ora din transponder %s" % (s.get("mod", "?"), s.get("server", "?"),
			"pornita" if s.get("transponder_pornit") else "oprita"))
		randuri.append("Starea: %s%s" % (s.get("stare_ceas") or "?", ", sincronizare in curs" if s.get("in_curs") else ""))
		if u.get("rezultat") in ("reusit", "esuat"):
			randuri.append("Ultima incercare NTP: %s la %s UTC (%s, %s)%s" % (u["rezultat"],
				time.strftime(fmt, time.gmtime(u.get("ora") or 0)), u.get("server", ""), u.get("program", "") or "-",
				(": " + u["motiv"]) if u.get("motiv") else ""))
		else:
			randuri.append("Ultima incercare NTP: niciuna de la pornire")
		randuri.append("Esecuri NTP la rand: %s" % s.get("esecuri", "?"))
		hx = s.get("https") or {}
		if hx.get("rezultat") in ("reusit", "esuat"):
			randuri.append("Ora prin HTTPS (%s, sursa a treia, dupa NTP nereusit): %s la %s UTC%s%s" % (hx.get("server", ""),
				hx["rezultat"], time.strftime(fmt, time.gmtime(hx.get("ora") or 0)),
				(", ceasul mutat cu %.0f s" % (hx.get("pas_s") or 0.0)) if hx.get("mutat") else
				(", diferenta %.1f s, nemutat" % (hx.get("pas_s") or 0.0) if hx["rezultat"] == "reusit" else ""),
				(": %s (%s)" % (hx.get("motiv", ""), hx.get("detaliu", ""))) if hx["rezultat"] == "esuat" else ""))
		else:
			randuri.append("Ora prin HTTPS: %s" % ("in curs" if s.get("https_in_curs") else "neceruta (NTP a mers sau ora e sigura)"))
		for nume, cheie in (("Ora salvata (fake-hwclock)", "salvat"), ("Ultima ora sigura salvata", "sigura_salvata")):
			v = s.get(cheie) or 0
			randuri.append("%s: %s" % (nume, time.strftime(fmt, time.gmtime(v)) if v else "lipseste"))
	elif s is None:
		randuri.append("Starea: sincronizatorul nu e pornit")
	rad = ctx.get("radacina") or "/"
	programe = [c for c in ("/usr/bin/ntpdate", "/usr/sbin/ntpdate", "/usr/sbin/ntpd", "/usr/bin/ntpd", "/sbin/ntpd",
		"/bin/ntpd") if os.access(os.path.join(rad, c.lstrip("/")), os.X_OK)]
	randuri.append("Programe NTP: " + (" ".join(programe) or "niciunul"))
	return "\n".join(randuri)


def _temperaturi(ctx):
	baza = ctx.get("thermal", "/sys/class/thermal")
	randuri = []
	try:
		nume_zone = sorted(os.listdir(baza))
	except FileNotFoundError:
		nume_zone = []
	except OSError as e:
		nume_zone = []
		randuri.append("/sys/class/thermal: " + (_("(eroare de enumerare: %s)") % type(e).__name__))
	for nume in nume_zone:
		cale = os.path.join(baza, nume, "temp")
		rand = _temperaturaSenzor(cale, "/sys/class/thermal/%s/temp" % nume, "m°C", False)
		if rand is not None:
			randuri.append(rand)
	cale_fp = os.path.join(ctx.get("fp", "/proc/stb/fp"), "temp_sensor")
	rand = _temperaturaSenzor(cale_fp, "/proc/stb/fp/temp_sensor", "°C", True)
	if rand is not None:
		randuri.append(rand)
	return "\n".join(randuri) or "(fara senzori)"


def _temperaturaSenzor(cale, sursa, unitate, zecimale):
	"""Valoarea si unitatea ABI-ului, fara ghicirea scarii dupa marimea numarului.
	Un nod absent nu e un senzor citit; celelalte erori raman vizibile separat.
	"""
	try:
		with open(cale, "rb") as f:
			date = f.read(33)
	except FileNotFoundError:
		return None
	except OSError as e:
		return "%s: %s" % (sursa, _("(eroare de citire: %s)") % type(e).__name__)
	if len(date) > 32:
		valoare = _("(citire limitată la 32 de octeți; valoare neinterpretată)")
	elif not date.strip():
		valoare = _("(fișier gol)")
	else:
		text = date.decode("ascii", "replace").strip()
		tipar = r"[+-]?[0-9]+(?:\.[0-9]+)?" if zecimale else r"[+-]?[0-9]+"
		if re.fullmatch(tipar, text):
			valoare = "%s %s" % (text, unitate)
		else:
			valoare = _("(valoare invalidă)")
	return "%s: %s" % (sursa, valoare)


# Fisierele de pornire ale tuturor formelor OE-Alliance: STARTUP, STARTUP_<cifre>, STARTUP_RECOVERY, STARTUP_ONCE si
# STARTUP_LINUX_<loc>_BOXMODE_<mod> (hdemmc, AX HD51; asistenta 801539, darog69, 14.11.2026: op placa arata numai STARTUP)
STARTUP_NUME = re.compile(r"^STARTUP(_[A-Z0-9_]{1,40})?$")
MAX_ALTE_BOOT = 100


def _textStartup(cale):
	"""Textul unui fisier de pornire, sau None cand nu e un fisier obisnuit (legatura, dosar) sau nu se poate citi:
	numai text ASCII de cel mult 4 KiB, altfel "(alt continut, N octeti)". Fisierele STARTUP nu au date de acces."""
	if os.path.islink(cale) or not os.path.isfile(cale):
		return None
	try:
		with open(cale, "rb") as f:
			date = f.read(4097)
	except (IOError, OSError):
		return None
	if len(date) > 4096 or not re.match(rb"^[\t\r\n -~]*$", date):
		return "(alt continut, %d octeti)" % len(date)
	return date.decode("ascii").strip()


def _textePornire(ctx):
	"""Textele fisierelor de pornire (STARTUP_NUME) de pe partitia de pornire, ca sa se vada forma locurilor de pe card
	fara niciun pas al omului, si dedesubt NUMAI numele celorlalte intrari din dosar (fara continut), ca sa se vada forma
	oricarui incarcator."""
	baza = ctx.get("boot", "/boot")
	randuri = []
	alte = []
	try:
		nume = sorted(os.listdir(baza))
	except OSError:
		return "(nu se poate citi)"
	for n in nume:
		text = _textStartup(os.path.join(baza, n)) if STARTUP_NUME.match(n) else None
		if text is None:
			alte.append(n)
		else:
			randuri.append("%s: %s" % (n, text))
	text = "\n".join(randuri) or "(niciun fisier)"
	if alte:
		text += "\nAlte fisiere pe /boot: " + " ".join(alte[:MAX_ALTE_BOOT])
		if len(alte) > MAX_ALTE_BOOT:
			text += " ... inca %d" % (len(alte) - MAX_ALTE_BOOT)
	return text


def op_placa(ctx, args):
	parti = [
		"Procesor:\n" + _citeste("/proc/cpuinfo", 16384).strip(),
		"Linia de comanda: " + _citeste("/proc/cmdline", 4096).strip(),
		"Partitii:\n" + _citeste("/proc/partitions", 8192).strip(),
		"UUID si tipul partitiilor (blkid):\n" + _textBlkid(ctx),
		"/dev/.newMB-uuid:\n" + _textNewMbUuid(ctx),
		"Fisierele de pornire:\n" + _textePornire(ctx),
		"Module:\n" + _citeste("/proc/modules", 32768).strip(),
	]
	return Rezultat(0, text="\n\n".join(parti))


# Legatura UUID -> disc a locurilor de pe disc (root=UUID=... din STARTUP, Components/HdsMultiBoot; Wlad, asistenta 366732):
# fara blkid si fara /dev/.newMB-uuid (scris de initramfs-ul nucleului comun, AS11 8342a0ff3) echipa nu vede ce disc are
# UUID-ul din linia de comanda si nici daca nucleul pornit stie root=UUID (TODO 14.11 00:20). Numai citire, cu termen.
NEWMB_UUID = "/dev/.newMB-uuid"


def _textBlkid(ctx):
	ruleaza = ctx.get("ruleaza", _ruleaza)
	cod, text = ruleaza(["blkid"], termen=TERMEN_CITIRE_S, limita=16384)
	text = (text or "").strip()
	if cod == 124:
		return "(blkid nu a raspuns in %d s)" % TERMEN_CITIRE_S
	if cod != 0 and not text:
		return "(blkid nu e disponibil sau nu a gasit nicio partitie, cod %s)" % cod
	return text or "(blkid nu a gasit nicio partitie)"


def _textNewMbUuid(ctx):
	cale = ctx.get("newmb_uuid", NEWMB_UUID)
	if not os.path.lexists(cale):
		return "(nu exista: initramfs-ul nucleului pornit nu l-a scris)"
	text = _citeste(cale, 512).strip().replace("\x00", " ")
	return "exista: " + (text or "(gol)")


def op_pachete(ctx, args):
	cod, text = _ruleaza(["opkg", "list-installed"])
	return Rezultat(cod, text=text)


def op_retea(ctx, args):
	parti = []
	cod, rute = _ruleaza(["ip", "route"], limita=8192)
	parti.append("Rute:\n" + rute.strip())
	cod, adrese = _ruleaza(["ip", "-o", "addr"], limita=8192)
	parti.append("Adrese:\n" + adrese.strip())
	cod, wifi = _ruleaza(["iw", "dev"], limita=8192)
	if cod == 0 and wifi.strip():
		parti.append("Wi-Fi:\n" + wifi.strip())
	dns = []
	for rand in _citeste("/etc/resolv.conf", 4096).splitlines():
		if rand.strip().startswith("nameserver"):
			dns.append(rand.strip())
	parti.append("DNS:\n" + ("\n".join(dns) or "(niciunul)"))
	return Rezultat(0, text="\n\n".join(parti))


def op_tunere(ctx, args):
	# fisierul intreg, cu toate campurile scrise de driver (Type, Name, Frontend_Device, I2C_Device, Mode, Has_Outputs,
	# Internally_Connectable...; unele drivere, de pilda Vu+ 4K, scriu numai primele trei), cu citiri mici, ca un driver
	# care refuza citirile mari sau a doua citire sa dea totusi textul (randul TODO 14.11 17:41)
	cod, octeti, eroare = _citesteBucati(ctx.get("nim_sockets", "/proc/bus/nim_sockets"), 0, 65536, TERMEN_CITIRE_S)
	nim = octeti.decode("utf-8", "replace").strip()
	if eroare and not nim:
		nim = "(nu se poate citi nim_sockets: %s)" % eroare
	parti = ["Tunere:\n" + (nim or "(fara)")]
	stari = _stari_frontend(ctx)
	if stari:
		parti.append("Stare frontend:\n" + stari)
	# ce alte fisiere are fiecare tuner in /proc/stb/frontend (fbc_connect, fbc_link, mode...): numai numele, de citit
	# cu "citeste" (unele noduri nu se citesc pe toate placile)
	numele = _numeFrontend(ctx)
	if numele:
		parti.append("/proc/stb/frontend (cu citeste):\n" + numele)
	# placile HiSilicon (V20, V30, V40, SF8008): randul portului din /proc/msp/tuner (i2c, demodulatorul si tunerul,
	# cu adresele lor; dupa el recunoaste placa hds-blindscan) si numele celorlalte fisiere, de citit cu "citeste"
	msp = ctx.get("msp", "/proc/msp")
	if os.path.isfile(os.path.join(msp, "tuner")):
		parti.append("/proc/msp/tuner:\n" + _citeste(os.path.join(msp, "tuner"), 16384).strip())
	if os.path.isdir(msp):
		try:
			parti.append("/proc/msp (cu citeste): " + " ".join(sorted(os.listdir(msp))))
		except Exception:
			pass
	return Rezultat(0, text="\n\n".join(parti))


# ---------------------------------------------------------------- citirea unui fisier sau a unui dosar (op "citeste")
# Citirea asistentei respecta filtrarea secretelor si a conturilor IPTV din mascheaza().
# Caile primite au trecut de tiparul din catalog; aici: realpath (legaturile simbolice si ".." se rezolva; in probe locul
# real trebuie sa ramana in dosarul probei), apoi LOCURI_NESIGURE pe calea ceruta si pe cea reala (citiri care agata
# nucleul). Numai fisiere obisnuite (si cele din /proc, /sys) si dosare: un FIFO sau un socket din /tmp ar tine sesiunea
# pe loc. Fisierul se citeste prin head (termen si plafon, ca un extern).
# ASP7 (REGULA 0, 22.11.2026): radacina e "/" (tot receptorul); listele de locuri oprite (RADACINI_USR, LOCURI_OPRITE,
# LOCURI_OPRITE_USR) nu mai erau folosite si s-au scos.
RADACINI_CITIRE = ("/",)
# unde duc pe receptor (OE: /var/log -> /var/volatile/log, /tmp -> /var/volatile/tmp)
RADACINI_REALE = RADACINI_CITIRE + ("/var/volatile/log", "/var/volatile/tmp")
# o cale (sau tinta unei legaturi, ori locul dupa "..") din afara radacinii receptorului (in probe: din afara dosarului
# probei); tinta nu se scrie
TEXT_IN_AFARA = "(in afara radacinii receptorului)"
# Nu tin secrete, dar nu se citesc: memoria bruta si fluxurile nucleului care nu se termina (ar tine sesiunea pana la
# termen sau ar citi memoria altor procese).
LOCURI_NESIGURE = re.compile(r"kcore|kmsg|pagemap|trace_pipe|(?:^|/)mem$")
TERMEN_CITIRE_S = 10
MAX_INTRARI_DOSAR = 1000000
TEXT_CITIRE_OPRITA = _("Nodul nu se citește: poate aștepta la nesfârșit.")
# fisierele din /proc/stb pe care restul imaginii nu le citeste (Components/HdsProcFundal.nodOprit): numele da, continutul nu
TEXT_NOD_OPRIT = "(necitit: pe aceasta placa citirea poate opri nucleul sau poate astepta la nesfarsit)"


def _oprit(cale):
	"""Raman oprite numai nodurile care pot agata citirea."""
	return bool(LOCURI_NESIGURE.search((cale or "").lower()))


def _hisilicon(ctx):
	"""Placa are /proc/msp, ca in Components/HdsSunet.py; probele dau ctx["msp"] sau ctx["radacina"]."""
	return os.path.isdir(ctx.get("msp") or ctx.get("radacina", "").rstrip("/") + "/proc/msp")


def _sub(cale, radacini):
	return any(cale == r or cale.startswith(r.rstrip("/") + "/") for r in radacini)


# Ghidul tinut minte (Components/HdsEpgSalvare.CALE) e binar, de 7-50 MB: in loc de octeti, op citeste da pe el limbile
# ghidului pe fiecare canal (Components/HdsEpgDatLimbi.py; asistenta 615583, 12.11.2026: ghidul numai in maghiara). Numai
# citire, intr-un proces separat cu termen, ca interfata si asistenta sa nu astepte dupa un fisier mare.
EPG_DAT = "/home/root/epg.dat"
TERMEN_EPG_S = 50          # sub ASTEPTARE_IMPLICITA_S (60 s) a panoului echipei (unelte/asistenta/panou_client.py)


def _caleGhid(ctx):
	"""Unde e ghidul acum: din 0.7.5 locul se alege (memoria sau un stick/disc, Components/HdsEpgSalvare), iar calea
	efectiva sta in config.misc.epgcache_filename (EPS, TODO 13.11 21:40: cu ghidul pe stick raspunsul era "nu exista").
	Probele dau ctx["epg_cale"]; fara setare (sau goala), EPG_DAT."""
	if "epg_cale" in ctx:
		cale = ctx.get("epg_cale")
	else:
		cale = None
		try:
			from Components.config import config
			cale = config.misc.epgcache_filename.value
		except Exception:
			cale = None
	cale = str(cale or "").strip()
	return cale if cale.startswith("/") else EPG_DAT


def _citesteEpgDat(ctx, radacina):
	"""Rezumatul limbilor din ghidul tinut minte (EPG_DAT sau locul ales, _caleGhid); calea reala poate fi o legatura
	(pe un disc), dar tot un epg.dat obisnuit. Raspunsul spune ce fisier s-a citit."""
	ghid = _caleGhid(ctx)
	plin = os.path.realpath(radacina + ghid)
	if os.path.basename(plin) != "epg.dat" or _oprit(plin):
		return Rezultat(1, text=TEXT_CITIRE_OPRITA)
	try:
		st = os.stat(plin)
	except Exception:
		return Rezultat(1, text="(nu exista: %s; ghidul nu a fost inca salvat)" % ghid)
	import stat as S
	if not S.S_ISREG(st.st_mode):
		return Rezultat(1, text="(nu e un fisier obisnuit: %s)" % ghid)
	python = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	program = ("import sys; sys.path.insert(0, %r); from Components.HdsEpgDatLimbi import main; "
		"sys.exit(main(sys.argv[1:]))" % python)
	ruleaza = ctx.get("ruleaza", _ruleaza)
	# prioritate mica: interfata nu simte citirea; memoria o plafoneaza procesul insusi (HdsEpgDatLimbi.PLAFON_MEMORIE)
	argv = list(ctx.get("prioritate", ("nice", "-n", "19"))) + [ctx.get("python", "python3"), "-c", program, plin]
	cod, text = ruleaza(argv, termen=TERMEN_EPG_S)
	if cod == 124:
		return Rezultat(1, text="(%s nu s-a putut citi in %d s)" % (ghid, TERMEN_EPG_S))
	if ghid != EPG_DAT:
		text = "(ghidul e in locul ales: %s)\n%s" % (ghid, text)
	return Rezultat(cod, text=text)


def op_citeste(ctx, args):
	"""Un fisier (continutul, cel mult RASPUNS_MAX) sau un dosar (lista: felul, marimea, numele) de sub
	RADACINI_CITIRE; ctx["radacina"] muta totul intr-un dosar de proba. EPG_DAT: limbile ghidului, nu octetii."""
	radacina = ctx.get("radacina", "").rstrip("/")
	cerut = "/" + (args[0] if args else "").strip("/")
	de_la = _deLa(args, 1)
	if cerut == EPG_DAT:
		return _citesteEpgDat(ctx, radacina)
	if _oprit(cerut):
		return Rezultat(1, text=TEXT_CITIRE_OPRITA)
	if not _sub(cerut, RADACINI_CITIRE):
		return Rezultat(1, text=TEXT_IN_AFARA)
	hisilicon = _hisilicon(ctx)
	if nodOprit(cerut, hisilicon):
		return Rezultat(1, text=TEXT_NOD_OPRIT)
	try:
		baza = os.path.realpath(radacina) if radacina else ""

		def _real(cale):
			plin = os.path.realpath(radacina + cale)
			if baza and not (plin == baza or plin.startswith(baza + os.sep)):
				return plin, None
			return plin, "/" + plin[len(baza):].replace(os.sep, "/").strip("/")
		real_plin, real = _real(cerut)
		# radacina ceruta poate fi ea insasi o legatura (de pilda jurnalele mutate pe disc): locul ei real e permis,
		# numai pentru caile de sub ea
		_p, rad_real = _real([r for r in RADACINI_CITIRE if _sub(cerut, (r,))][0])
	except Exception:
		return Rezultat(1, text="(cale necunoscuta)")
	reale = RADACINI_REALE + ((rad_real,) if rad_real and rad_real != "/" else ())
	if real is not None and _oprit(real):
		return Rezultat(1, text=TEXT_CITIRE_OPRITA)
	if real is None or not _sub(real, reale):
		# o legatura din /etc/rcS.d spre /usr/bin, o legatura spre disc: nu e un fisier de parole (asistenta 423813)
		return Rezultat(1, text=TEXT_IN_AFARA)
	# dupa legaturi si dupa "..": tot acelasi fisier
	if nodOprit(real, hisilicon):
		return Rezultat(1, text=TEXT_NOD_OPRIT)
	try:
		st = os.stat(real_plin)
	except Exception:
		return Rezultat(1, text="(nu exista: %s)" % cerut)
	import stat as S
	if S.S_ISDIR(st.st_mode):
		return Rezultat(0, text=_dosar(real_plin, real, hisilicon))
	if not S.S_ISREG(st.st_mode):
		return Rezultat(1, text="(nu e un fisier obisnuit: %s)" % cerut)
	if de_la is not None:
		# "de la octetul" (randurile AS16, TODO 14.11 13:27 si 17:30): orice bucata a unui fisier mai mare decat plafonul
		return _bucataDeLa(real_plin, cerut, de_la, st.st_size)
	ruleaza = ctx.get("ruleaza", _ruleaza)
	# un fisier mai mare decat plafonul (un jurnal care creste): ultimul MB, unde e ce s-a intamplat acum, nu primul
	# (asistenta 252913); fisierele din /proc si /sys au marimea 0 si raman pe head
	coada = st.st_size > RASPUNS_MAX
	if st.st_size > 0 and not _sub(real, ("/proc", "/sys")):
		inceput = max(0, st.st_size - COADA_MAX) if coada else 0
		cod, octeti, eroare = _citesteBucati(real_plin, inceput,
			COADA_MAX if coada else RASPUNS_MAX + 1, TERMEN_CITIRE_S, mascat=True)
		if eroare:
			return Rezultat(1, text="(%s: citirea s-a oprit: %s)" % (cerut, eroare))
		text = octeti.decode("utf-8", "replace").replace("\x00", " ")
		if coada:
			text = "(fisierul are %d octeti: se arata ultimii %d)\n%s" % (st.st_size, COADA_MAX, text.split("\n", 1)[-1])
		return Rezultat(cod, text=text)
	unealta = "tail" if coada else "head"
	cod, text = ruleaza([unealta, "-c", str(COADA_MAX if coada else RASPUNS_MAX + 1), real_plin],
		termen=TERMEN_CITIRE_S)
	if cod == 124:
		return Rezultat(1, text="(%s nu s-a putut citi in %d s)" % (cerut, TERMEN_CITIRE_S))
	if cod == 0 and not text and st.st_size > 0:
		# Un extern gol nu dovedeste ca fisierul este gol. Reincercam prin citirile mici cu termen.
		cod2, octeti, eroare = _citesteBucati(real_plin, max(0, st.st_size - COADA_MAX) if coada else 0,
			COADA_MAX if coada else RASPUNS_MAX + 1, TERMEN_CITIRE_S)
		if cod2 == 0 and octeti:
			text = octeti.decode("utf-8", "replace")
		else:
			return Rezultat(1, text=_("Eroare de citire: fișierul anunțat ca nevid nu a dat date. Încearcă din nou."))
	if cod != 0 and st.st_size == 0 and _sub(real, ("/proc", "/sys")):
		# un driver care refuza citirea lui head (Input/output error la /proc/bus/nim_sockets pe Vu+ 4K, asistenta
		# 636002): inca o data, cu citirile mici din Python, ca op tunere; dupa un termen (124) nu se mai incearca
		cod2, octeti, eroare = _citesteBucati(real_plin, 0, RASPUNS_MAX + 1, TERMEN_CITIRE_S)
		if octeti or cod2 == 0:
			text = octeti.decode("utf-8", "replace")
			if eroare:
				text += "\n(citirea s-a oprit dupa %d octeti: %s)" % (len(octeti), eroare)
			cod = 0
	text = text.replace("\x00", " ")
	if coada and cod == 0:
		# primul rand poate fi taiat la jumatate
		text = "(fisierul are %d octeti: se arata ultimii %d)\n%s" % (st.st_size, COADA_MAX, text.split("\n", 1)[-1])
	return Rezultat(cod, text=text)


def _deLa(args, i):
	"""Argumentul "de la octetul" (cifre, verificate de catalog) de pe locul i, sau None cand lipseste."""
	if len(args) > i and args[i] not in (None, ""):
		try:
			return max(0, int(args[i]))
		except (TypeError, ValueError):
			return None
	return None


def _capBucata(de_la, lungime, marime):
	"""Randul de sus al unei bucati citite "de la octetul": ce octeti sunt si de unde continua cererea urmatoare."""
	sfarsit = de_la + lungime
	if sfarsit < marime:
		return "(fisierul are %d octeti: se arata octetii %d-%d; urmatorul: de la %d)" % (marime, de_la, sfarsit, sfarsit)
	return "(fisierul are %d octeti: se arata octetii %d-%d, pana la sfarsit)" % (marime, de_la, sfarsit)


def _bucataDeLa(real_plin, cerut, de_la, marime):
	"""Bucata de cel mult COADA_MAX octeti a unui fisier, de la octetul de_la, cu randul de sus (_capBucata)."""
	if marime and de_la >= marime:
		return Rezultat(1, text="(fisierul are %d octeti: de la %d nu mai e nimic)" % (marime, de_la))
	cod, octeti, eroare = _citesteBucati(real_plin, de_la, COADA_MAX, TERMEN_CITIRE_S, mascat=True)
	if cod == 124 and not octeti:
		return Rezultat(1, text="(%s nu s-a putut citi in %d s)" % (cerut, TERMEN_CITIRE_S))
	text = octeti.decode("utf-8", "replace").replace("\x00", " ")
	if eroare:
		text += "\n(citirea s-a oprit dupa %d octeti: %s)" % (len(octeti), eroare)
	return Rezultat(0 if octeti else cod, text="%s\n%s" % (_capBucata(de_la, len(octeti), max(marime, de_la + len(octeti))),
		text))


def _dosar(real_plin, real, hisilicon=False):
	"""Lista unui dosar: d (dosar), f (fisier, cu marimea), l (legatura, fara tinta: in /proc tintele sunt fisierele
	deschise, deci si filmele omului), altele cu felul lor; cele oprite apar "(inchis)"; cele ale modulelor de acces apar
	ca oricare altele (Eduard, 12.11.2026 19:17)."""
	import stat as S
	try:
		nume = sorted(os.listdir(real_plin))
	except Exception as e:
		return "(nu se poate citi dosarul: %s)" % type(e).__name__
	randuri = []
	for n in nume[:MAX_INTRARI_DOSAR]:
		cale = real.rstrip("/") + "/" + n
		try:
			st = os.lstat(os.path.join(real_plin, n))
		except Exception:
			continue
		if S.S_ISDIR(st.st_mode):
			fel, marime, arata = "d", "-", n + "/"
		elif S.S_ISREG(st.st_mode):
			fel, marime, arata = "f", str(st.st_size), n
		elif S.S_ISLNK(st.st_mode):
			fel, marime, arata = "l", "-", n
		else:
			fel, marime, arata = "c" if S.S_ISCHR(st.st_mode) else ("p" if S.S_ISFIFO(st.st_mode) else "s"), "-", n
		if _oprit(cale):
			arata += "  (inchis)"
		elif not S.S_ISDIR(st.st_mode) and nodOprit(cale, hisilicon):
			arata += "  (necitit)"
		randuri.append("%s %10s  %s" % (fel, marime, arata))
	if len(nume) > MAX_INTRARI_DOSAR:
		randuri.append("... inca %d" % (len(nume) - MAX_INTRARI_DOSAR))
	return "%s:\n%s" % (real, "\n".join(randuri) or "(dosar gol)")


def _stari_frontend(ctx):
	baza = ctx.get("dvb", "/proc/stb/frontend")
	randuri = []
	try:
		for nume in sorted(os.listdir(baza)):
			cale = os.path.join(baza, nume)
			if os.path.isdir(cale):
				for sub in ("status", "ber", "snr", "signal_power"):
					c = os.path.join(cale, sub)
					if os.path.exists(c):
						randuri.append("%s/%s: %s" % (nume, sub, _citeste(c, 64).strip()))
	except Exception:
		pass
	return "\n".join(randuri)


def _numeFrontend(ctx):
	baza = ctx.get("dvb", "/proc/stb/frontend")
	randuri = []
	try:
		for nume in sorted(os.listdir(baza)):
			cale = os.path.join(baza, nume)
			if os.path.isdir(cale):
				randuri.append("%s: %s" % (nume, " ".join(sorted(os.listdir(cale)))))
	except Exception:
		pass
	return "\n".join(randuri[:64])


def op_decodor(ctx, args):
	baza = ctx.get("stb", "/proc/stb")
	tinte = ("avs", "audio", "video", "vmpeg", "sync", "stream")
	hisilicon = _hisilicon(ctx)
	randuri = []
	for rad, _dirs, fisiere in _umbla(baza):
		for f in fisiere:
			if any(t in rad or t in f for t in tinte):
				cale = os.path.join(rad, f)
				rel = cale[len(baza):].lstrip("/\\")
				# numai numele: citirea fisierelor din lista opreste nucleul pe unele placi (Components/HdsProcFundal.nodOprit)
				val = "(necitit)" if nodOprit(rel, hisilicon) else _citeste(cale, 256).strip().replace("\n", " ")
				randuri.append("%s = %s" % (rel, val))
			if len(randuri) > 400:
				break
	return Rezultat(0, text="\n".join(randuri) or "(fara date de decodor)")


def _umbla(baza, adancime=3):
	baza = baza.rstrip("/")
	nivel_baza = baza.count("/")
	try:
		for rad, dirs, fisiere in os.walk(baza):
			if rad.count("/") - nivel_baza >= adancime:
				del dirs[:]
			yield rad, dirs, fisiere
	except Exception:
		return


def op_memorie(ctx, args):
	parti = ["Memorie:\n" + _citeste("/proc/meminfo", 4096).strip()]
	masura = ctx.get("memorie_driver")
	if masura is None:
		try:
			from Components import HdsMemorieDriver
			masura = HdsMemorieDriver.masoara()
		except Exception as e:
			masura = None
			parti.append("Memoria decodorului: (nu se poate masura: %s)" % type(e).__name__)
	if masura:
		parti.append("Memoria decodorului: " + str(masura))
	return Rezultat(0, text="\n\n".join(parti))


# Jurnalul paznicului (hds-watchdog.py, Components/HdsPaznic.CALE_JURNAL) sta in /home/root, nu in dosarul jurnalelor:
# op jurnale il arata in lista, iar op jurnal il citeste sub numele lui (si cu "de la octetul"), ca pe celelalte (asistenta
# 430032, 15.11.2026: pornirile si cererile de iesire ale paznicului nu se puteau citi; TODO 15.11 10:50, RFU). Numai acest
# fisier: restul lui /home/root ramane in afara.
JURNAL_PAZNIC = "hds-watchdog.log"


def _caleJurnalPaznic(ctx, baza):
	"""Calea jurnalului paznicului: ctx["jurnal_paznic"] (probele); cu dosarul jurnalelor obisnuit, HdsPaznic.CALE_JURNAL;
	cu un dosar de proba (ctx["jurnale"]), fisierul de langa el, ca pe receptor (/home/root/logs -> /home/root)."""
	if "jurnal_paznic" in ctx:
		return ctx["jurnal_paznic"]
	if baza == CALE_JURNALE:
		try:
			from Components.HdsPaznic import CALE_JURNAL
			return CALE_JURNAL
		except Exception:
			pass
	return os.path.join(os.path.dirname(baza.rstrip("/\\")), JURNAL_PAZNIC)


def op_jurnale(ctx, args):
	baza = ctx.get("jurnale", CALE_JURNALE)
	randuri = []
	try:
		nume_vazute = sorted(os.listdir(baza))
		for nume in nume_vazute:
			cale = os.path.join(baza, nume)
			if os.path.isfile(cale):
				randuri.append("%10d  %s" % (os.path.getsize(cale), nume))
	except Exception as e:
		return Rezultat(1, text="(nu se poate citi dosarul jurnalelor: %s)" % type(e).__name__)
	paznic = _caleJurnalPaznic(ctx, baza)
	if JURNAL_PAZNIC not in nume_vazute and os.path.isfile(paznic) and not os.path.islink(paznic):
		randuri.append("%10d  %s" % (os.path.getsize(paznic), JURNAL_PAZNIC))
	return Rezultat(0, text="\n".join(randuri) or "(niciun jurnal)")


# Jurnalele pe care le scrie imaginea (hds-*.log si rotirile lor, messages): cand lipsesc, "nu exista inca" (0.7.7,
# asistenta 683170, TODO 16.11 00:10: seq 1 automat cere hds-caderi.log, care lipseste pe un receptor fara nicio cadere,
# iar raspunsul "(jurnal necunoscut)" il facea pe operator sa creada ca a gresit numele).
_JURNAL_IMAGINE = re.compile(r"^(?:hds-[a-z0-9-]+\.log|messages)(?:\.[0-9]{1,2})?$")


def _textJurnalLipsa(nume, cale):
	"""Raspunsul lui op jurnal cand fisierul nu e de citit: "nu exista inca" pentru un jurnal al imaginii care lipseste;
	"necunoscut" pentru alt nume (cu sfatul op jurnale, care da lista) si cand numele e altceva decat un fisier (un
	dosar, o legatura spre afara)."""
	if os.path.lexists(cale):
		return "(jurnal necunoscut)"
	if _JURNAL_IMAGINE.match(nume):
		return "(jurnalul nu exista inca: %s)" % nume
	return "(jurnal necunoscut: %s; op jurnale da lista)" % nume


def op_jurnal(ctx, args):
	nume = args[0]
	randuri = int(args[1]) if len(args) > 1 and args[1] else 500
	randuri = max(1, min(randuri, MAX_RANDURI_JURNAL))
	baza = ctx.get("jurnale", CALE_JURNALE)
	# numai un fisier chiar din dosarul jurnalelor (realpath, fara legaturi simbolice spre afara)
	cale = os.path.join(baza, nume)
	try:
		real = os.path.realpath(cale)
		if os.path.dirname(real) != os.path.realpath(baza) or not os.path.isfile(real):
			real = None
		if real is None and nume == JURNAL_PAZNIC:
			# jurnalul paznicului, de langa dosarul jurnalelor (JURNAL_PAZNIC): numai fisierul lui, fara legaturi
			paznic = _caleJurnalPaznic(ctx, baza)
			if os.path.isfile(paznic) and not os.path.islink(paznic):
				real = os.path.realpath(paznic)
		if real is None:
			return Rezultat(1, text=_textJurnalLipsa(nume, cale))
	except Exception:
		return Rezultat(1, text="(jurnal necunoscut)")
	de_la = _deLa(args, 2)
	if de_la is not None:
		# "de la octetul" (randul AS16): primele `randuri` randuri de acolo (fara numar: toate, cel mult
		# MAX_RANDURI_JURNAL), cu randul de sus care spune de unde continua cererea urmatoare
		if not (len(args) > 1 and args[1]):
			randuri = MAX_RANDURI_JURNAL
		marime = os.path.getsize(real)
		rez = _bucataDeLa(real, nume, de_la, marime)
		if rez.cod_iesire != 0:
			return rez
		cap, _sep, text = rez.text.partition("\n")
		primele = text.split("\n")[:randuri]
		lungime = len("\n".join(primele).encode("utf-8", "replace"))
		if len(primele) < len(text.split("\n")):
			lungime += 1
			cap = _capBucata(de_la, lungime, marime)
		return Rezultat(0, text="%s\n%s" % (cap, "\n".join(primele)))
	# coada fisierului, nu inceputul (asistenta 252913: hds-interfata.log are 1,5 MB pe SF8008 si se intorcea mijlocul)
	text = _citesteCoada(real, COADA_MAX)
	if not text and os.path.getsize(real) > 0:
		return Rezultat(1, text=_("Eroare de citire: jurnalul anunțat ca nevid nu a dat date. Încearcă din nou."))
	ultimele = text.splitlines()[-randuri:]
	return Rezultat(0, text="\n".join(ultimele))


def op_dmesg(ctx, args):
	randuri = int(args[0]) if args and args[0] else 500
	randuri = max(1, min(randuri, MAX_RANDURI_JURNAL))
	cod, text = _ruleaza(["dmesg"])
	return Rezultat(cod, text="\n".join(text.splitlines()[-randuri:]))


def op_procese(ctx, args):
	baza = ctx.get("proc", "/proc")
	randuri = []
	try:
		for nume in sorted(os.listdir(baza), key=lambda n: int(n) if n.isdigit() else 0):
			if not nume.isdigit():
				continue
			comm = _citeste(os.path.join(baza, nume, "comm"), 128).strip()
			if comm:
				randuri.append("%6s  %s" % (nume, comm))
	except Exception as e:
		return Rezultat(1, text="(nu se pot citi procesele: %s)" % type(e).__name__)
	return Rezultat(0, text="\n".join(randuri))


def op_setari(ctx, args):
	"""Setarile complete pentru diagnostic, cu datele de acces mascate inainte de raspuns."""
	cale = ctx.get("settings", "/etc/enigma2/settings")
	text = _citeste(cale, RASPUNS_MAX)
	if len(text.encode("utf-8", "replace")) > RASPUNS_MAX:
		# la plafon se taie la capatul ultimului rand intreg
		text = text.rpartition("\n")[0]
	# randurile intregi, cu capatul de rand "\n" (si fisierele scrise cu CRLF)
	text = "\n".join(text.splitlines())
	return Rezultat(0, text=mascheaza(text) or "(fisierul de setari e gol)")


def op_captura(ctx, args):
	"""Video cu OSD implicit; osd cere meniurile, video cere filmul. Tot curatate local."""
	if args not in ([], ["osd"], ["video"]):
		return Rezultat(1, text=_("Mod de captură invalid. Folosește captura fără argument, cu osd sau cu video."))
	faca = ctx.get("captura")
	if faca is None:
		return Rezultat(1, text="(captura nu e disponibila)")
	# Implicitul pastreaza contractul furnizorilor existenti. OSD nu cade inapoi
	# pe captura video daca furnizorul nu cunoaste alegerea explicita.
	if args == ["video"]:
		octeti = faca(numai_video=True)
	else:
		octeti = faca(cu_imagine=False) if args else faca()
	if not octeti:
		return Rezultat(1, text="(captura nu s-a putut face acum)")
	if isinstance(octeti, str):
		# refuzul unelte (interfata nu e gata): textul lui
		return Rezultat(1, text=octeti)
	from Components.HdsAsistentaControl import CapturaEchipa
	if not isinstance(octeti, CapturaEchipa):
		from Components.HdsCapturi import N_, _t
		return Rezultat(1, text=_t(N_("Captura pentru asistență nu a fost curățată local.")))
	if len(octeti) > CAPTURA_MAX:
		return Rezultat(1, text="(captura prea mare)")
	from Components.HdsCapturi import felPoza, N_, _t
	tip = felPoza(octeti)
	if not tip:
		return Rezultat(1, text=_t(N_("(captura nu este JPG sau PNG)")))
	return Rezultat(0, octeti=octeti, tip=tip)


def op_hbbtv(ctx, args):
	"""Starea aplicatiei si a tastelor, citita prin furnizorul firului enigma2."""
	citeste = ctx.get("hbbtv")
	stare = citeste() if citeste is not None else None
	if stare is None:
		return Rezultat(1, text=_("Starea HbbTV nu este disponibilă acum."))
	return Rezultat(0, text=json.dumps(stare, ensure_ascii=False, sort_keys=True))


def op_ecran(ctx, args):
	"""Textul ecranului de sus (stiva, listele cu randul ales, setarile, textele), ca echipa sa mearga prin meniuri fara
	poze (Components/HdsAsistentaControl.textEcran), la fel ca pe televizor; textul trece prin filtrul de mai jos."""
	citeste = ctx.get("ecran")
	if citeste is None:
		return Rezultat(1, text="(ecranul nu se poate citi)")
	text = citeste()
	if text is None:
		return Rezultat(1, text="(ecranul nu a raspuns la timp)")
	return Rezultat(0, text=text)


def op_taste_om(ctx, args):
	"""Copie din inelul Enigma2, fara atingerea widgeturilor din firul asistentei."""
	from Components.HdsTaste import ultimele
	return Rezultat(0, text=json.dumps({"taste": ultimele()}, ensure_ascii=False))


def op_taste(ctx, args):
	"""Tastele telecomenzii (lista alba, oricate; ASP7), apasate pe rand pe firul enigma2; raspunsul spune ce s-a
	apasat si da textul ecranului de dupa."""
	from Components import HdsAsistentaControl as C
	lista, greseli = C.imparteTaste(args[0])
	if greseli:
		return Rezultat(1, text="(taste necunoscute: %s)" % " ".join(greseli[:10]))
	if not lista:
		return Rezultat(1, text="(nicio tasta in cerere)")
	apasa = ctx.get("taste")
	if apasa is None:
		return Rezultat(1, text="(tastele nu se pot trimite)")
	rez = apasa(lista)
	if rez is None:
		return Rezultat(1, text="(receptorul nu a terminat tastele la timp)")
	cod, text = rez
	return Rezultat(cod, text=text)


def op_text(ctx, args):
	"""Un text scris in campul deschis (tastatura de pe ecran sau randul de setare in modul text); refuzat pe ecranele
	si campurile private."""
	scrie = ctx.get("text")
	if scrie is None:
		return Rezultat(1, text="(textul nu se poate scrie)")
	rez = scrie(args[0])
	if rez is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	cod, text = rez
	return Rezultat(cod, text=text)


def op_mesaj(ctx, args):
	"""Un mesaj scris pe ecranul televizorului; omul vede limpede ca vine de la HD Satelit. In standby (asistenta AS351,
	02.12.2026: raspunsul spunea "aratat pe ecran" pe un ecran stins) mesajul asteapta iesirea din standby, si dupa
	sfarsitul sesiunii, ca la concluzii (Screens/HdsAsistentaSemn, MESAJELE IN STANDBY), iar raspunsul o spune: ctx["mesaj"]
	intoarce atunci "standby"; orice alt raspuns (None) = aratat, ca pana acum."""
	arata = ctx.get("mesaj")
	text = args[0]
	if arata is None:
		return Rezultat(1, text="(mesajul nu se poate arata)")
	if arata(text) == "standby":
		return Rezultat(0, text="in standby, nevazut: mesajul e pastrat si se arata cand receptorul iese din standby "
			"(si dupa sfarsitul asistentei, ca la concluzii): " + text)
	return Rezultat(0, text="mesaj aratat pe ecran: " + text)


def op_intrebare(ctx, args):
	"""O intrebare pe televizor si in pagina web a asistentei (0.7.7, TODO 16.11 01:10): TEXT, apoi variantele ("Da|Nu|Nu
	stiu", 2-4; fara ele Nu / Da, cu Nu ales) si secundele (30-300, implicit 180). Din 0.7.8 "*" in variante cere si
	raspunsul scris de om ("*" singur: numai el; "Da|Nu|*": variantele si "Scrie răspunsul"; cat scrie, cel mult 120 s in
	plus). Asteapta raspunsul omului pe firul sesiunii (ctx["stop"] o opreste) si il da echipei: cod 0 "raspuns: Da ..." sau
	'raspuns scris: "..."', cod 1 cand n-a venit (timpul, EXIT, oprirea asistentei, standby). Lucrul cu ecranul il face
	ctx["intrebare"] (Screens/HdsAsistentaSemn._intrebare)."""
	intreaba = ctx.get("intrebare")
	if intreaba is None:
		return Rezultat(1, text="(intrebarea nu se poate arata)")
	rez = intreaba(args[0], args[1] if len(args) > 1 else "", args[2] if len(args) > 2 else "", ctx.get("stop"))
	if not rez:
		return Rezultat(1, text="(receptorul nu a raspuns)")
	cod, text = rez
	return Rezultat(cod, text=text)


def op_concluzii(ctx, args):
	"""Concluziile echipei la finalul asistentei (ce am gasit si ce am facut): pastrate pe receptor si aratate intr-o
	fereastra care sta pana la OK, apoi o data la sfarsitul sesiunii, cu multumirile. Raspunsul nu repeta textul."""
	pune = ctx.get("concluzii")
	if pune is None:
		return Rezultat(1, text="(concluziile nu se pot arata)")
	semne = pune(args[0])
	if not semne:
		return Rezultat(1, text="(concluzii goale)")
	return Rezultat(0, text="concluzii aratate pe ecran: %d semne" % int(semne))


def op_canal(ctx, args):
	"""Canalul deschis: serviciul, PID-urile, transponderul (frecventa, polarizarea, rata), tunerul si semnalul, ca in
	Informatii despre canal; si randurile modulelor de acces (mascheaza ascunde numai parolele)."""
	citeste = ctx.get("canal")
	if citeste is None:
		return Rezultat(1, text="(canalul nu se poate citi)")
	text = citeste()
	if text is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	return Rezultat(0, text=text)


def op_flux(ctx, args):
	"""Fluxul prins acum pe tunerul canalului deschis, din tabelele receptionate (PAT, SDT actual, NIT actual), nu din
	lamedb: TSID, ONID, reteaua, pozitia orbitala din descriptorul de livrare, primele servicii (Components/HdsAsistentaFlux;
	TODO 14.11 19:42). Numai citire: canalul omului nu se schimba. De pe firul enigma2 vin numai demuxul si referinta
	(ctx["flux"]); citirea filtrelor (cel mult HdsAsistentaFlux.TERMEN_S) se face aici, pe firul sesiunii.
	Cu argumente (POZITIE FRECVENTA POL [RATA]; TODO 15.11 01:55): pe un tuner LIBER acordat pe transponderul cerut
	(ctx["flux_tp"], pe firul enigma2), fara sa se schimbe canalul omului; tunerul se elibereaza dupa citire
	(ctx["flux_tp_elibereaza"]) si singur, dupa HdsAsistentaFlux.PAZA_S. Fara tuner liber: raspuns clar, nimic schimbat."""
	from Components import HdsAsistentaFlux as F
	cerut, motiv = F.cerere_din_argumente(args)
	if motiv:
		return Rezultat(1, text=motiv)
	if cerut is not None:
		ia_tp = ctx.get("flux_tp")
		if ia_tp is None:
			return Rezultat(1, text="(fluxul pe un transponder ales nu se poate citi pe acest receptor)")
		param = ia_tp(cerut)
		try:
			if param is None:
				return Rezultat(1, text="(receptorul nu a raspuns la timp)")
			if param.get("eroare"):
				return Rezultat(1, text=param["eroare"])
			cod, text = F.citesteText(param, sursa=ctx.get("flux_sursa"), termen=ctx.get("flux_termen", F.TERMEN_S))
		finally:
			elibereaza = ctx.get("flux_tp_elibereaza")
			if elibereaza is not None:
				elibereaza()
		return Rezultat(cod, text=text)
	ia = ctx.get("flux")
	if ia is None:
		return Rezultat(1, text="(fluxul nu se poate citi pe acest receptor)")
	param = ia()
	if param is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	cod, text = F.citesteText(param, sursa=ctx.get("flux_sursa"), termen=ctx.get("flux_termen", F.TERMEN_S))
	return Rezultat(cod, text=text)


def op_transpondere(ctx, args):
	"""Transponderele din lista de canale (lamedb), numai sectiunea lor, eventual ale unui singur satelit (namespace)."""
	from Components import HdsAsistentaControl as C
	cale = ctx.get("lamedb", "/etc/enigma2/lamedb")
	text = _citeste(cale, 8 * 1024 * 1024, lista=True)
	return Rezultat(0, text=C.transpondere(text, args[0] if args and args[0] else None))


def _cuControl(ctx, nume, *a):
	"""Ruleaza unealta de control `nume` din ctx (numai la nivelul B). -> Rezultat."""
	f = ctx.get(nume)
	if f is None:
		return Rezultat(1, text="(%s nu se poate face pe acest receptor)" % nume)
	rez = f(*a)
	if rez is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	cod, text = rez
	return Rezultat(cod, text=text)


def referinta_din_buchete(ctx, referinta):
	"""PRT9 (0.8.0): o referinta IPTV asa cum o vede echipa (contul liniei *** dupa mascheaza, in buchete si in iesirea
	canalului) devine cea adevarata din buchetele receptorului, ca op zap sa porneasca canalul fara adresa intreaga
	(AS188, 24.11.2026: agentul a ocolit prin /api/zap). Fara pereche unica intoarce None; stelutele nu ajung la player."""
	if "***" not in referinta:
		return referinta
	cautata = referinta.strip()
	# partea dinaintea primului *** e neschimbata de mascare: numai randurile care o au trec prin mascheaza (buchete mari)
	inceput = cautata.split("***", 1)[0]
	campuri = cautata.split(":", 10)
	identitate = ":".join(campuri[:10]) + ":" if len(campuri) == 11 else None
	exacte, dupa_id = set(), set()
	dosar = ctx.get("buchete") or os.path.dirname(ctx.get("lamedb", "/etc/enigma2/lamedb"))
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return None
	for n in nume:
		if not n.endswith((".tv", ".radio")):
			continue
		text = _citeste(os.path.join(dosar, n), 8 * 1024 * 1024)
		for rand in (text or "").splitlines():
			if not rand.startswith("#SERVICE "):
				continue
			adevarata = rand[len("#SERVICE "):].strip()
			if "***" in adevarata:
				continue
			if identitate and adevarata.startswith(identitate):
				dupa_id.add(adevarata)
			if inceput in rand and (mascheaza(adevarata).strip() == cautata or
					mascheaza(rand)[len("#SERVICE "):].strip() == cautata):
				exacte.add(adevarata)
	potriviri = exacte or dupa_id
	return next(iter(potriviri)) if len(potriviri) == 1 else None


def op_zap(ctx, args):
	"""Porneste canalul cu referinta data (ca din lista de canale); o referinta IPTV cu *** se ia din buchete."""
	referinta = referinta_din_buchete(ctx, args[0])
	if referinta is None:
		return Rezultat(1, text=_("The masked channel reference was not found uniquely in the bouquets. No channel was changed."))
	return _cuControl(ctx, "zap", referinta)


def op_imagine_vie(ctx, args):
	secunde = int(args[0]) if args else 5
	dupa = int(args[1]) if len(args) > 1 else 0
	from Components.HdsAsistentaControl import imagineVieCuRezerva
	observa = ctx.get("imagine_vie")
	if observa is None:
		return _cuControl(ctx, "imagine_vie", secunde, dupa)
	return _cuControl({"imagine_vie": lambda s, d: imagineVieCuRezerva(observa, s, d)},
		"imagine_vie", secunde, dupa)


def op_reporneste(ctx, args):
	"""Reporneste interfata sau receptorul intreg, cu anunt pe ecran; sesiunea continua dupa repornire (fisierul ei de
	stare)."""
	return _cuControl(ctx, "reporneste", args[0])


def op_setare_scrie(ctx, args):
	"""O setare scrisa direct (cheie si valoare ca in fisierul settings), orice cheie config (ASZ6, REGULA 0), prin
	obiectul config, cu efectele ei."""
	return _cuControl(ctx, "setare", args[0], args[1] if len(args) > 1 else "")


TERMEN_OPKG_S = 300


def _treciPeRezerva(ctx, text):
	"""Dupa un opkg update cu cod de eroare: daca a cazut lista feedului extern de pe moneasoftware.com, sursa trece pe
	serverul de rezerva (Components/HdsPluginuriExterne.dupa_update). True cand a trecut. Nu ridica exceptii."""
	try:
		try:
			from Components import HdsPluginuriExterne as X
		except ImportError:  # probe pe PC
			import HdsPluginuriExterne as X
		return bool(X.dupa_update((text or "").splitlines(), ctx.get("radacina", "/")))
	except Exception as e:
		print("[HdsAsistentaBroker] rezerva feedului extern: %r" % (e,))
		return False


# 0.7.7 (UPD, TODO 15.11 19:08 asistenta 421715 si 16.11 00:10 asistenta 683170): op instaleaza nu mai aduce pe bucati
# pachetele imaginii si nu mai opreste opkg la jumatate.
# - Un pachet care cere o versiune mai noua a imaginii (ServiceApp r11 cere enigma2-hdsatelit >= 0.7.6, IPTVplayer cere
#   ServiceApp) facea opkg sa puna programul imaginii singur, fara restul setului si fara repornirea interfetei: interfata
#   veche peste fisierele noi (caderea "undefined symbol" din 683170), iar o ciocnire cu fisierul unei teme lasa
#   enigma2-hdsatelit half-installed (opkg install fara --force-overwrite; 421715). Acum intai `opkg --noaction install`:
#   daca ar actualiza, ar cobori sau ar scoate un pachet al imaginii instalat (enigma2-hdsatelit, hdsatelit-*), nu se
#   instaleaza nimic si raspunsul spune ce sa trimita echipa (repara-actualizarea = actualizarea rapida, tot setul semnat,
#   cu --force-overwrite si repornirea), ca Extensii in 0.7.7 (EXG).
# - opkg nu mai e oprit cu SIGKILL la termen (fisiere amestecate, status vechi) si nu mai scrie pe o teava (la o iesire a
#   enigma2 ar fi murit de SIGPIPE): iesirea merge intr-un fisier din RAM, opkg ruleaza in sesiunea lui, iar dupa termen
#   raspunsul spune ca lucreaza inca; se culege cand iese.
_OPKG_LASATE = []
_IMAGINE_RAND = re.compile(r"^(?:Installing|Upgrading|Downgrading|Removing)\s+([A-Za-z0-9][A-Za-z0-9+._-]*)", re.M)
STATUS_OPKG = "/var/lib/opkg/status"


def _ruleazaOpkg(argv, termen=TERMEN_S, limita=RASPUNS_MAX):
	"""Ca _ruleaza, pentru opkg: iesirea intr-un fisier temporar (nu pe teava), opkg in sesiunea lui si niciun semnal la
	termen (atunci cod 124 si iesirea de pana acum; procesul se culege la un apel urmator). -> (cod_iesire, text)."""
	import tempfile
	for p in list(_OPKG_LASATE):
		if p.poll() is not None:
			_OPKG_LASATE.remove(p)
	try:
		f = tempfile.TemporaryFile(prefix="hds-asistenta-opkg-")
	except OSError as e:
		_eroareFD(e)
		if getattr(e, "errno", None) in (24, 23):
			return 127, _("Nu sunt descriptori disponibili; inventarul anterior rămâne în jurnal.")
		return _ruleaza(argv, termen, limita)
	try:
		try:
			p = subprocess.Popen(_prioritate(argv), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
				env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}, start_new_session=True)
		except Exception as e:
			_eroareFD(e)
			return 127, "(nu se poate porni %s: %s)" % (argv[0], type(e).__name__)
		try:
			cod = p.wait(timeout=termen)
		except subprocess.TimeoutExpired:
			_OPKG_LASATE.append(p)
			cod = 124
		# pread nu muta pozitia comuna cu opkg (care poate scrie inca, dupa termen)
		if hasattr(os, "pread"):
			date = os.pread(f.fileno(), limita + 1, 0)
		else:
			f.seek(0)
			date = f.read(limita + 1)
		text = date.decode("utf-8", "replace")
	finally:
		f.close()
	if cod == 124:
		text += ("\n(opkg lucreaza inca dupa %d s; nu il opresc, ca pachetele sa nu ramana la jumatate. Urmareste cu op "
			"pachete si op jurnal hds-actualizari.log)" % termen)
	else:
		# 0.7.9 (BLD8): pachetele descarcate de opkg stau in /var/cache/opkg, in RAM; dupa o instalare reala se sterg
		# (numai cand opkg a iesit; la termen opkg lucreaza inca si le deschide pe rand)
		try:
			from Components import HdsCuratenie
			HdsCuratenie.golesteCacheOpkgDupa(argv)
		except Exception:
			pass
	return cod, text


def _instalateImagine(ctx):
	"""Pachetele imaginii instalate acum (enigma2-hdsatelit, hdsatelit-*), din status-ul opkg"""
	rez, nume = set(), ""
	try:
		with open(ctx.get("opkg_status", STATUS_OPKG), "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("Package:"):
					nume = rand.split(":", 1)[1].strip()
				elif rand.startswith("Status:") and _alImaginii(nume):
					st = rand.split(":", 1)[1].split()
					if "not-installed" not in st and "config-files" not in st:
						rez.add(nume)
	except (IOError, OSError):
		pass
	return rez


def _alImaginii(nume):
	return nume == "enigma2-hdsatelit" or nume.startswith("hdsatelit-")


def imagineAtinsa(text, instalate):
	"""Pachetele imaginii instalate pe care un `opkg --noaction install` le-ar schimba (randurile Installing/Upgrading/
	Downgrading/Removing ale lui opkg 0.10), in ordine, fara repetari"""
	rez = []
	for nume in _IMAGINE_RAND.findall(text or ""):
		if _alImaginii(nume) and nume in instalate and nume not in rez:
			rez.append(nume)
	return rez


def _opkg(ctx, actiune, pachet):
	from Components import HdsAsistentaControl as C
	tipar = C.PACHET_INSTALARE if actiune == "install" else C.PACHET
	if not tipar.match(pachet or ""):
		return Rezultat(1, text="(nume de pachet nepermis)")
	# update, status si proba --noaction nu schimba nimic: cu termen si oprire (o descarcare blocata nu tine lacatul lui
	# opkg o ora); numai instalarea si stergerea adevarate merg fara oprire (_ruleazaOpkg)
	ruleaza = ctx.get("opkg", _ruleaza)
	lucreaza = ctx.get("opkg", _ruleazaOpkg)
	feeduri = C.feeduriNoastre(ctx.get("opkg_conf", "/etc/opkg"))
	liste = ctx.get("opkg_liste", "/var/lib/opkg/lists")
	jurnal = []
	if actiune == "install":
		if not C.pachetInFeed(pachet, feeduri, liste):
			cod, text = ruleaza(["opkg"] + _argumenteUpdate(), termen=120, limita=65536)
			jurnal.append("opkg update: cod %s" % cod)
			if cod != 0 and _treciPeRezerva(ctx, text):
				# moneasoftware.com nu raspunde: sursa pluginurilor externe a trecut pe serverul de rezerva (aceeasi sursa,
				# acelasi nume), deci lista se descarca inca o data, de acolo (ca in Extensii, HdsExtensiiLucru.treciPeRezerva)
				cod, text = ruleaza(["opkg"] + _argumenteUpdate(), termen=120, limita=65536)
				jurnal.append("opkg update (serverul de rezerva): cod %s" % cod)
		# 0.7.7 (UPD): pachetele imaginii nu se schimba pe bucati (vezi _OPKG_LASATE)
		cod, proba = ruleaza(["opkg", "--noaction", "install", pachet], termen=120, limita=65536)
		argv = ["opkg", "install", pachet]
	else:
		cod, stare = ruleaza(["opkg", "status", pachet], termen=30, limita=65536)
		if "Status:" not in stare or "not-installed" in stare:
			return Rezultat(1, text="(%s nu e instalat)" % pachet)
		argv = ["opkg", "remove", pachet]
	cod, text = lucreaza(argv, termen=TERMEN_OPKG_S, limita=256 * 1024)
	jurnal.append(text.strip())
	if actiune == "install" and cod not in (0, 124):
		cod, nota = rezultatInstalare(pachet, cod, text, ruleaza(["opkg", "status", pachet], termen=30, limita=65536)[1])
		if nota:
			jurnal.append(nota)
	return Rezultat(cod, text="\n".join(jurnal))


# OPK6 (AS94, asistenta 064444, 21.11.2026): opkg install ServiceApp a pus si a configurat pachetul cerut, dar a intors 255
# fiindca la sfarsit a reluat postinst-ul unui pachet vechi, ramas neconfigurat (enigma2-plugin-softcams-oscam-emu-pcsc-
# levi45: "ERROR OSCam install script not found"). Cererea era raportata cazuta. Acum, cand opkg intoarce alt cod decat 0,
# rezultatul se hotaraste dupa starea pachetului cerut (opkg status: "install ok installed"), iar pachetele altora cazute la
# configurare se spun separat, pe un rand, cu mesajul lor. Iesirea lui opkg ramane intreaga in raspuns.
# Randurile lui opkg 0.10 (libopkg): pkg_run_script si opkg_configure.
_CAZUT_SCRIPT = re.compile(r'pkg_run_script: package "([^"]+)" (\S+) script returned status (-?\d+)')
_CAZUT_CONFIGURARE = re.compile(r"opkg_configure: (\S+?)\.postinst returned (-?\d+)")
_EROARE_SCRIPT = re.compile(r"^\s*(ERROR\b.*)$", re.M)
# OPK6 runda 2: pachetele puse sau actualizate chiar de aceasta cerere (randurile lui opkg 0.10)
_PUSE_ACUM = re.compile(r"^(?:Installing|Upgrading) (\S+) ", re.M)


def instalatBine(stare):
	"""True cand iesirea lui `opkg status <pachet>` spune "install ok installed" (sau hold/user ok installed)."""
	for rand in (stare or "").splitlines():
		if rand.startswith("Status:"):
			cuvinte = rand.split(":", 1)[1].split()
			return len(cuvinte) == 3 and cuvinte[1] == "ok" and cuvinte[2] == "installed"
	return False


def pacheteCazute(text):
	"""[(pachet, motiv)] cazute la configurare in iesirea lui opkg, in ordine, fara repetari."""
	rez = []
	for m in _CAZUT_SCRIPT.finditer(text or ""):
		motiv = "%s cod %s" % (m.group(2), m.group(3))
		if m.group(1) not in [p for p, _m in rez]:
			rez.append((m.group(1), motiv))
	for m in _CAZUT_CONFIGURARE.finditer(text or ""):
		if m.group(1) not in [p for p, _m in rez]:
			rez.append((m.group(1), "postinst cod %s" % m.group(2)))
	return rez


def rezultatInstalare(pachet, cod, text, stare):
	"""(cod, nota) dupa un `opkg install pachet` cu codul `cod` != 0: (0, nota) cand pachetul cerut e instalat si configurat
	si au cazut numai alte pachete; altfel codul ramane si nota spune ce a cazut."""
	cazute = pacheteCazute(text)
	mesaje = []
	for m in _EROARE_SCRIPT.findall(text or ""):
		m = m.strip()
		if m not in mesaje:
			mesaje.append(m)
	# "strain" e numai pachetul care NU e pus de aceasta cerere (la AS94 Levi45, ramas neconfigurat de demult); o dependenta
	# pusa acum si cazuta la configurare lasa pluginul cerut fara ea: instalarea ramane cazuta
	puse = set(_PUSE_ACUM.findall(text or "")) | {pachet}
	altele = [(p, m) for p, m in cazute if p not in puse]
	ale_cererii = [(p, m) for p, m in cazute if p in puse]
	parti = ", ".join("%s (%s)" % (p, m) for p, m in ale_cererii + altele)
	if mesaje:
		parti += ("; " if parti else "") + "mesaje: " + " | ".join(mesaje[:5])
	# numai cand chiar a cazut alt pachet la configurare: un pachet cerut deja instalat, a carui actualizare n-a mers
	# (descarcare cazuta), are tot "install ok installed" si ramane cazut
	if altele and not ale_cererii and instalatBine(stare):
		return 0, ("(%s e instalat si configurat; codul %d al lui opkg vine de la alte pachete, cazute la configurare: %s)"
			% (pachet, cod, parti))
	if parti:
		return cod, "(%s nu s-a instalat bine; cazute la configurare: %s)" % (pachet, parti)
	return cod, ""


def op_instaleaza(ctx, args):
	"""Un pachet din sursele configurate ale receptorului (opkg install)."""
	return _opkg(ctx, "install", args[0])


def op_dezinstaleaza(ctx, args):
	"""Un pachet instalat (opkg remove)."""
	return _opkg(ctx, "remove", args[0])


def op_repara_actualizarea(ctx, args):
	"""Termina o actualizare ramasa la jumatate (0.7.5, JAK, TODO 13.11 11:20): actualizarea rapida a meniului pe firul
	enigma2 (Screens/HdsAsistentaSemn._reparaActualizarea): cautarea semnata pune in plan si pachetele imaginii ramase
	half-installed (enigma2-hdsatelit, hdsatelit-*), pe care opkg le primeste cu --force-reinstall; apoi repornirea
	interfetei. Din 0.7.8 (RPR8) e "Repară imaginea" (HdsActualizari.reparaImaginea): si pachetele imaginii cu fisiere
	sterse, aceeasi versiune, din feedul semnat. Nicio comanda opkg data de echipa si nimic tastat de om."""
	return _cuControl(ctx, "repara_actualizarea")


def op_repara_buchetele(ctx, args):
	"""Aceeasi recuperare locala ca la pornire, numai cu control complet."""
	return _cuControl(ctx, "repara_buchetele")


# ---------------------------------------------------------------- o comanda shell si scrierea unui fisier (HIS1)
# Coordonatorul, 22.11.2026 (asistentele 725736 si 582951): o reparatie Python se pune PE LOC, in sesiune, fara pachet
# din feed: op "comanda" ruleaza o comanda shell pe receptor (cu termenul cerut, iesirea intreaga, stdout si stderr
# impreuna, codul de iesire), iar op "scrie" pune un fisier mic (continutul in base64, dintr-o singura cerere).
# Singura oprire pastrata (REGULA 0, Eduard 21.11.2026: nu se scrie pe partitiile de pornire si nu se fulgereaza
# receptorul prin asistenta): uneltele de scris imaginea in memoria flash (ofgwrite si celelalte) si scrierea bruta
# pe dispozitivele de pornire (eMMC, NAND, UBI) sau in /boot. E o plasa pentru greseli, nu un zid: restul merge.
TERMEN_COMANDA_S = 60
# cat din iesire se pastreaza (restul se numara; raspunsul spune cat a fost): o treime din raspuns, fiindca la
# decodare un octet nevalid devine U+FFFD (3 octeti) si textul trebuie sa incapa tot
IESIRE_COMANDA_MAX = (RASPUNS_MAX - 64 * 1024) // 3
CALE_SHELL = "/bin/sh"
PATH_COMANDA = "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin"
DOSAR_COPII = "/home/root/hds-asistenta-copii"
# la termen: SIGTERM, apoi dupa atatea secunde SIGKILL grupului
ASTEPTARE_TERM_S = 2
# fisierul de lucru al unei scrieri (langa tinta, nume unic de la mkstemp): .<nume>.hds-nou-XXXX
PREFIX_NOU = ".hds-nou-"
_UNELTE_FLASH = re.compile(r"(?i)(?<![\w.-])(?:ofgwrite\w*|nandwrite|flash_erase(?:all)?|flashcp|mtd_debug|flash_unlock|"
	r"flash_lock|ubiformat|ubiupdatevol|ubirmvol|ubimkvol)(?![\w.-])")
# ASP7: numai memoria interna (mmcblk, mtd, ubi) si /dev/root; o legatura /dev/disk/by-* se rezolva intai (_faraLegaturi)
# si se opreste numai cand duce spre unul din acestea (stickurile si discurile USB se pot scrie)
_DISPOZITIV_PORNIRE = r"/dev/(?:mmcblk\d+(?:p\d+|boot\d+|rpmb)?|mtd\w*|ubi\w*|root)(?![\w.-])"
_LEGATURA_DISC = re.compile(r"/dev/disk/by-[^\s'\";&|]+")


def _faraLegaturi(text, realpath=None):
	"""Textul cu fiecare /dev/disk/by-... inlocuit cu locul spre care duce (os.path.realpath)."""
	realpath = realpath or os.path.realpath
	return _LEGATURA_DISC.sub(lambda m: realpath(m.group(0)), text)
_SCRIERE_BRUTA = re.compile(r"(?i)(?:\bof=\s*['\"]?|>\s*['\"]?)" + _DISPOZITIV_PORNIRE + r"|"
	r"(?<![\w.-])(?:mkfs\S*|mke2fs|mkswap|wipefs|blkdiscard|tune2fs|resize2fs|sgdisk|gdisk|cfdisk|fdisk|sfdisk|parted)"
	r"(?![\w.-])[^;&|\n]*" + _DISPOZITIV_PORNIRE)
_TABEL = re.compile(r"(?i)(?<![\w.-])(?:fdisk|sfdisk|parted|gdisk|sgdisk)(?![\w.-])")
# fdisk / sfdisk / parted numai citesc cu aceste semne (AS103: sfdisk -l pe stick si pe disc)
_CITIRE_TABEL = re.compile(r"(?i)(?:^|\s)(?:-l|--list|-d|--dump|-s|--show-size|-J|--json|-V|--verify|print)(?:\s|$)")
_SCRIERE_BOOT = re.compile(r"(?:>\s*['\"]?/boot(?:/|\s|$|['\"]))|"
	r"(?<![\w.-])(?:cp|mv|rm|tee|install|ln|touch|truncate|rsync|tar|unzip|mkdir|rmdir|chmod|chown|sed\s+-i\S*)(?![\w.-])"
	r"[^;&|\n]*\s['\"]?/boot(?:/|\s|$|['\"])")


def _scriereBoot(text):
	"""Separate input files from write targets; copying a file out of /boot is a read."""
	import shlex
	def boot(value):
		return value == "/boot" or value.startswith("/boot/")
	if re.search(r">\s*['\"]?/boot(?:/|\s|$|['\"])", text):
		return True
	try:
		words = shlex.split(text)
	except ValueError:
		return bool(_SCRIERE_BOOT.search(text))
	commands = ("cp", "mv", "rm", "tee", "install", "ln", "touch", "truncate", "rsync", "tar", "unzip",
		"mkdir", "rmdir", "chmod", "chown", "sed")
	for index, word in enumerate(words):
		command = os.path.basename(word)
		if command not in commands:
			continue
		args = words[index + 1:]
		if command in ("cp", "install", "ln", "rsync"):
			for i, arg in enumerate(args):
				if command == "rsync" and arg.startswith(("--backup-dir=", "--temp-dir=")) and boot(arg.split("=", 1)[1]):
					return True
				if arg in ("-t", "--target-directory") and i + 1 < len(args):
					return boot(args[i + 1])
				if arg.startswith("--target-directory="):
					return boot(arg.split("=", 1)[1])
			operands = [x for x in args if not x.startswith("-")]
			return bool(operands and boot(operands[-1]))
		if command == "sed":
			return any(x.startswith("-i") or x.startswith("--in-place") for x in args) and any(boot(x) for x in args)
		if command == "tar":
			flags = "".join(x.lstrip("-") for x in args if x.startswith("-") and not x.startswith("--"))
			if args and not args[0].startswith(("-", "/")):
				flags += args[0]
			writing = any(c in flags for c in "cruA") or any(x in args for x in ("--create", "--append", "--update", "--concatenate"))
			extracting = "x" in flags or "--extract" in args or "--get" in args
			for i, arg in enumerate(args):
				if writing and re.match(r"^-?[a-zA-Z]*f/boot(?:/|$)", arg):
					return True
				if extracting and arg.startswith("-C") and boot(arg[2:]):
					return True
				if (writing and (arg == "--file" or (arg.startswith("-") or i == 0) and "f" in arg)) or \
						(extracting and arg in ("-C", "--directory")):
					if i + 1 < len(args) and boot(args[i + 1]):
						return True
				if writing and arg.startswith("--file=") or extracting and arg.startswith("--directory="):
					if boot(arg.split("=", 1)[1]):
						return True
			return False
		if command == "unzip":
			if any(x in args for x in ("-l", "-t", "-v", "-Z", "-p")):
				return False
			return any(arg == "-d" and i + 1 < len(args) and boot(args[i + 1]) or arg.startswith("-d") and boot(arg[2:])
				for i, arg in enumerate(args))
		# mv removes its source; these commands modify every named operand.
		return any(boot(arg) for arg in args)
	return False


# AVH0112A (asistenta AS348, 01.12.2026): uneltele de scris imaginea se cauta numai in programele care chiar pornesc, nu
# oriunde in text. Inainte, o citire ca `grep -n ofgwrite fisier` era refuzata doar fiindca avea numele uneltei in text
# (AS348 a trebuit sa scoata cuvantul din grep). Acum textul se imparte, cu ghilimelele respectate, in comenzi simple
# (dupa |, ||, &, &&, ;, linie noua, paranteze; comentariile # se sar), iar din fiecare se ia programul care porneste:
# dupa atribuiri (X=1), redirectari (> f, 2>&1), cuvintele shell-ului (if, then, do, !, {) si invelitori (nohup,
# setsid, exec, env, timeout N, nice, busybox, xargs, chroot DIR, flock F...), cu calea scoasa (/usr/bin/ofgwrite =
# ofgwrite). Se cauta si in $(...) si `...` (si in ghilimele duble), in sirurile date lui sh/bash -c, su -c, flock -c,
# env -S si eval, si in comanda de dupa find -exec. Oprirea scrierii imaginii ramane („sa nu stricam receptorul
# omului”): cand nu se poate sti ce porneste (un program dintr-o variabila sau dintr-o substitutie, un shell care isi
# citeste comenzile din fisier sau de la intrare, un interpretor python/perl, `. fisier`) sau textul nu se poate citi
# sigur (ghilimele neinchise, prea adanc), se judeca dupa textul intreg, ca inainte.
_RE_UNEALTA_FLASH = re.compile(r"(?i)(?:ofgwrite\w*|nandwrite|flash_erase(?:all)?|flashcp|mtd_debug|flash_unlock|"
	r"flash_lock|ubiformat|ubiupdatevol|ubirmvol|ubimkvol)\Z")
_RE_ATRIBUIRE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
_CUVINTE_SHELL = frozenset(("!", "{", "}", "then", "do", "else", "elif", "if", "while", "until"))
# invelitorile: optiunile lor care cer o valoare si cate argumente au inaintea programului (timeout DURATA, chroot DIR)
_INVELITORI = {
	"nohup": ((), 0), "setsid": ((), 0), "time": ((), 0), "exec": (("-a",), 0), "builtin": ((), 0),
	"busybox": ((), 0), "doas": (("-u", "-C"), 0), "unbuffer": ((), 0), "catchsegv": ((), 0), "command": ((), 0),
	"env": (("-u", "--unset", "-C", "--chdir", "-S", "--split-string"), 0),
	"nice": (("-n", "--adjustment"), 0),
	"ionice": (("-c", "--class", "-n", "--classdata"), 0),
	"timeout": (("-s", "--signal", "-k", "--kill-after"), 1),
	"xargs": (("-n", "-I", "-i", "-d", "-L", "-l", "-P", "-s", "-a", "-E", "-e", "--max-args", "--replace", "--delimiter",
		"--max-lines", "--max-procs", "--max-chars", "--arg-file", "--eof"), 0),
	"flock": (("-w", "--timeout", "-E", "--conflict-exit-code"), 1),
	"stdbuf": (("-i", "-o", "-e"), 0),
	"chroot": (("--userspec", "--groups"), 1),
	"taskset": ((), 1),
	"chrt": ((), 1),
	"strace": (("-o", "-e", "-p", "-s", "-u", "-E"), 0),
	"ltrace": (("-o", "-e", "-p", "-s", "-u"), 0),
	"sudo": (("-u", "-g", "-C", "-h", "-p"), 0),
}
# sirul de dupa aceste optiuni e o comanda (sh -c "...", su -c "...", flock F -c "...", env -S "...")
_OPTIUNI_COMANDA = {"su": ("-c", "--command"), "flock": ("-c", "--command"), "env": ("-S", "--split-string")}
_SHELLURI = frozenset(("sh", "bash", "ash", "dash", "ksh", "zsh", "hush", "mksh"))
# programe al caror cod nu se vede aici: se judeca dupa textul intreg
_OPACE = frozenset(("python", "python2", "python3", "perl", "lua", "node", ".", "source"))
# awk citeste de obicei (`awk '/x/' fisier`); numai un program care poate porni comenzi (system(), | getline, print | "...")
# se judeca dupa textul lui
_AWK = frozenset(("awk", "gawk", "mawk", "nawk"))
_RE_AWK_PORNESTE = re.compile(r"system\s*\(|\|")
_COD = "\0cod:"   # textul unui program awk care poate porni comenzi
_ADANCIME_MAXIMA = 8
_NESTIUT = "\0?"   # un program despre care nu se poate sti ce porneste


class _TextNesigur(Exception):
	"""Textul nu se poate imparti sigur in comenzi (ghilimele neinchise, substitutie neinchisa, prea adanc)."""


def _sfarsitSubstitutie(text, i):
	"""Pozitia lui ) care inchide paranteza de la i (dupa $), cu ghilimelele si parantezele dinauntru."""
	adanc, j, n = 0, i, len(text)
	while j < n:
		c = text[j]
		if c == "\\":
			j += 2
			continue
		if c == "'":
			k = text.find("'", j + 1)
			if k < 0:
				raise _TextNesigur()
			j = k + 1
			continue
		if c == '"':
			j += 1
			while j < n and text[j] != '"':
				j += 2 if text[j] == "\\" else 1
			if j >= n:
				raise _TextNesigur()
			j += 1
			continue
		if c == "(":
			adanc += 1
		elif c == ")":
			adanc -= 1
			if adanc == 0:
				return j
		j += 1
	raise _TextNesigur()


def _comenziSimple(text):
	"""-> (comenzi, interioare): comenzi = pentru fiecare comanda simpla, lista cuvintelor [(text fara ghilimele, dinamic)]
	(o redirectare e un cuvant care incepe cu \\0); interioare = textele din $(...) si `...`. Ridica _TextNesigur."""
	comenzi, interioare = [], []
	stare = {"cuvinte": [], "cuvant": [], "dinamic": False, "are": False}

	def gata_cuvant():
		if stare["are"]:
			stare["cuvinte"].append(("".join(stare["cuvant"]), stare["dinamic"]))
		stare["cuvant"], stare["dinamic"], stare["are"] = [], False, False

	def gata_comanda():
		gata_cuvant()
		if stare["cuvinte"]:
			comenzi.append(stare["cuvinte"])
		stare["cuvinte"] = []

	def substitutie(j):
		"""$( sau ` de la j: textul dinauntru intra in interioare; -> indexul de dupa ea."""
		if text[j] == "`":
			k = text.find("`", j + 1)
			if k < 0:
				raise _TextNesigur()
			interioare.append(text[j + 1:k])
		else:
			k = _sfarsitSubstitutie(text, j + 1)
			interioare.append(text[j + 2:k])
		stare["cuvant"].append("$")
		stare["dinamic"] = stare["are"] = True
		return k + 1

	i, n = 0, len(text)
	while i < n:
		c = text[i]
		if c == "\\":
			if i + 1 < n and text[i + 1] != "\n":
				stare["cuvant"].append(text[i + 1])
				stare["are"] = True
			i += 2
		elif c == "'":
			k = text.find("'", i + 1)
			if k < 0:
				raise _TextNesigur()
			stare["cuvant"].append(text[i + 1:k])
			stare["are"] = True
			i = k + 1
		elif c == '"':
			stare["are"] = True
			j = i + 1
			while True:
				if j >= n:
					raise _TextNesigur()
				d = text[j]
				if d == '"':
					break
				if d == "\\" and j + 1 < n:
					stare["cuvant"].append(text[j + 1])
					j += 2
				elif d == "`" or (d == "$" and j + 1 < n and text[j + 1] == "("):
					j = substitutie(j)
				else:
					if d == "$":
						stare["dinamic"] = True
					stare["cuvant"].append(d)
					j += 1
			i = j + 1
		elif c == "`" or (c == "$" and i + 1 < n and text[i + 1] == "("):
			i = substitutie(i)
		elif c == "$":
			stare["cuvant"].append(c)
			stare["dinamic"] = stare["are"] = True
			i += 1
		elif c == "#" and not stare["are"]:
			k = text.find("\n", i)
			i = n if k < 0 else k
		elif c in " \t\r":
			gata_cuvant()
			i += 1
		elif c in ";&|\n()":
			gata_comanda()
			i += 1
		elif c in "<>":
			# redirectarea: un numar lipit (2>) nu e cuvant; semnul e un cuvant aparte (\0...), tinta e cuvantul urmator
			lipit = "".join(stare["cuvant"])
			if not (stare["are"] and lipit.isdigit() and not stare["dinamic"]):
				gata_cuvant()
			stare["cuvant"], stare["dinamic"], stare["are"] = [], False, False
			j = i
			while j < n and text[j] in "<>&":
				j += 1
			stare["cuvinte"].append(("\0" + text[i:j], False))
			i = j
		else:
			stare["cuvant"].append(c)
			stare["are"] = True
			i += 1
	gata_comanda()
	return comenzi, interioare


def _programe(cuvinte, adancime):
	"""Programele care pornesc dintr-o comanda simpla, dupa invelitori: lista de nume; _NESTIUT cand nu se poate sti ce
	porneste. Sirurile date ca o comanda (sh -c, su -c, flock -c, env -S, eval) si comanda de dupa find -exec se citesc
	si ele."""
	curate, sari = [], False
	for text, dinamic in cuvinte:
		if sari:
			sari = False
		elif text.startswith("\0"):
			sari = True
		else:
			curate.append((text, dinamic))
	rez = []
	while curate:
		text, dinamic = curate[0]
		rest = curate[1:]
		if _RE_ATRIBUIRE.match(text) or text in _CUVINTE_SHELL:
			curate = rest
			continue
		if text == "function":   # function nume { ...; }: numele nu porneste nimic
			curate = rest[1:]
			continue
		if dinamic or not text or any(c.isspace() for c in text):
			rez.append(_NESTIUT)
			return rez
		baza = text.rsplit("/", 1)[-1]
		rez.append(baza)
		if baza == "trap":   # trap 'comanda' SEMNAL: comanda ruleaza la semnal
			argumente = [x for x, _d in rest if x not in ("--", "-p", "-l")]
			if argumente and argumente[0] != "-":
				rez.extend(_programeText(argumente[0], adancime + 1))
			return rez
		if baza == "alias":   # alias x='comanda': comanda ruleaza cand e chemat x
			for x, _d in rest:
				if "=" in x:
					rez.extend(_programeText(x.split("=", 1)[1], adancime + 1))
			return rez
		if baza == "watch":   # watch [-n S] comanda...: ca eval, cuvintele ramase sunt comanda
			j = 0
			while j < len(rest) and rest[j][0].startswith("-"):
				j += 2 if rest[j][0] in ("-n", "--interval") else 1
			rez.extend(_programeText(" ".join(x for x, _d in rest[j:]), adancime + 1))
			return rez
		if baza in _AWK:
			j = 0
			while j < len(rest) and rest[j][0].startswith("-") and rest[j][0] != "-":
				if rest[j][0] in ("-f", "--file") or rest[j][0].startswith("-f"):
					rez.append(_NESTIUT)
					return rez
				j += 2 if rest[j][0] in ("-F", "-v", "--assign", "--field-separator") else 1
			if j < len(rest) and _RE_AWK_PORNESTE.search(rest[j][0]):
				rez.append(_COD + rest[j][0])
			return rez
		if baza == "command" and rest[:1] and rest[0][0] in ("-v", "-V"):
			return rez
		if baza in _SHELLURI:
			for k, (t, _d) in enumerate(rest):
				if t == "-c" or (t.startswith("-") and not t.startswith("--") and "c" in t[1:]):
					if k + 1 < len(rest):
						rez.extend(_programeText(rest[k + 1][0], adancime + 1))
						return rez
			rez.append(_NESTIUT)   # comenzile din fisier sau de la intrare
			return rez
		if baza in _OPACE:
			rez.append(_NESTIUT)
			return rez
		if baza == "eval":
			rez.extend(_programeText(" ".join(t for t, _d in rest), adancime + 1))
			return rez
		if baza in _OPTIUNI_COMANDA:
			for k, (t, _d) in enumerate(rest):
				if t in _OPTIUNI_COMANDA[baza] and k + 1 < len(rest):
					rez.extend(_programeText(rest[k + 1][0], adancime + 1))
				elif "=" in t and t.split("=", 1)[0] in _OPTIUNI_COMANDA[baza]:
					rez.extend(_programeText(t.split("=", 1)[1], adancime + 1))
		if baza == "find":
			for k, (t, _d) in enumerate(rest):
				if t in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(rest):
					rez.extend(_programe(rest[k + 1:], adancime))
			return rez
		if baza not in _INVELITORI:
			return rez
		# invelitoarea: optiunile ei (cu valorile lor), atribuirile (env), argumentul dinaintea programului, apoi programul
		cu_valoare, argumente = _INVELITORI[baza]
		j = 0
		while j < len(rest) and rest[j][0].startswith("-") and rest[j][0] != "-":
			if rest[j][0] == "--":
				j += 1
				break
			j += 2 if rest[j][0] in cu_valoare else 1
		while baza == "env" and j < len(rest) and _RE_ATRIBUIRE.match(rest[j][0]):
			j += 1
		curate = rest[j + argumente:]
	return rez


def _programeText(text, adancime=0):
	"""Toate programele care pornesc din text, cu cele din $(...) si `...`. Ridica _TextNesigur."""
	if adancime > _ADANCIME_MAXIMA:
		raise _TextNesigur()
	comenzi, interioare = _comenziSimple(text)
	rez = []
	for cuvinte in comenzi:
		rez.extend(_programe(cuvinte, adancime))
	for interior in interioare:
		rez.extend(_programeText(interior, adancime + 1))
	return rez


def _pornesteUneltaFlash(text):
	"""True cand in text porneste o unealta de scris imaginea (programul fiecarei comenzi). Cand nu se poate sti ce
	porneste sau textul nu se poate citi sigur: dupa textul intreg, ca inainte."""
	try:
		programe = _programeText(text)
	except _TextNesigur:
		return bool(_UNELTE_FLASH.search(text))
	if any(_RE_UNEALTA_FLASH.match(p) for p in programe if p != _NESTIUT and not p.startswith(_COD)):
		return True
	if any(p.startswith(_COD) and _UNELTE_FLASH.search(p) for p in programe):
		return True
	return _NESTIUT in programe and bool(_UNELTE_FLASH.search(text))


def _comandaOprita(comanda, realpath=None):
	"""Motivul pentru care o comanda nu se ruleaza (flash sau scriere pe pornire), sau "" (aproape orice comanda)."""
	text = _faraLegaturi(comanda or "", realpath)
	if _pornesteUneltaFlash(text):
		return "scrierea imaginii in memoria flash nu se face prin asistenta"
	for bucata in re.split(r"[;&|\n]", text):
		m = _SCRIERE_BRUTA.search(bucata)
		if m and not (_TABEL.search(m.group(0)) and _CITIRE_TABEL.search(bucata)):
			return "scrierea bruta pe dispozitivele de pornire nu se face prin asistenta"
		if _scriereBoot(bucata):
			return "scrierea in /boot (partitia de pornire) nu se face prin asistenta"
	return ""


class _Iesire(object):
	"""Iesirea unei comenzi: primii IESIRE_COMANDA_MAX octeti in memorie (pentru raspuns), restul doar numarat. Plafonul
	e o treime din raspuns: la decodare un octet nevalid devine U+FFFD (3 octeti), deci textul tot incape intreg in
	raspuns. Dupa inchide() nu se mai adauga nimic (un copil ramas poate scrie inca)."""

	def __init__(self):
		self.bucati = []
		self.pastrat = 0
		self.total = 0
		self.inchis = False
		self._lacat = threading.Lock()

	def adauga(self, b):
		with self._lacat:
			if self.inchis:
				return
			self.total += len(b)
			loc = IESIRE_COMANDA_MAX - self.pastrat
			if loc > 0:
				self.bucati.append(b[:loc])
				self.pastrat += min(loc, len(b))

	def inchide(self):
		with self._lacat:
			self.inchis = True
			return b"".join(self.bucati), self.total


def _ruleazaShell(comanda, termen, stop=None):
	"""Textul comenzii sta intr-un script, astfel incat pgrep -f sa nu gaseasca propriul shell."""
	import tempfile
	fd, cale = tempfile.mkstemp(prefix="hds-asistenta-", suffix=".sh")
	try:
		with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as script:
			script.write(comanda + "\n")
		return _ruleazaShellScript(cale, termen, stop)
	finally:
		os.unlink(cale)


def _ruleazaShellScript(cale, termen, stop=None):
	"""Comanda prin /bin/sh -c, intr-un grup de procese nou. -> (cod_iesire, octeti pastrati, octeti in total,
	a_trecut_termenul). Iesirea (stdout si stderr impreuna, in ordinea scrierii) se citeste pe un fir pana se inchide
	(shellul si toti copiii care o tin deschisa au terminat) sau pana la termen / oprirea asistentei, oricare vine
	intai: un copil pornit cu & care scrie mai tarziu nu pierde iesirea cat e in termen. La termen grupul primeste
	SIGTERM, apoi dupa ASTEPTARE_TERM_S SIGKILL oricum (si copiii care ignora SIGTERM). Un serviciu lasat sa mearga se
	porneste cu iesirea mutata (x >/dev/null 2>&1 &): atunci raspunsul pleaca indata ce shellul iese. Firul principal
	nu inchide fluxul cat il citeste cititorul, deci nu se poate agata in el."""
	import signal
	import time
	env = dict(os.environ)
	env.update({"PATH": PATH_COMANDA, "HOME": "/home/root"})
	cwd = "/home/root" if os.path.isdir("/home/root") else None
	p = subprocess.Popen(_prioritate([CALE_SHELL, cale]), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
		stdin=subprocess.DEVNULL, env=env, cwd=cwd, start_new_session=True)
	iesire = _Iesire()
	gata = threading.Event()

	def citeste():
		try:
			while True:
				try:
					b = p.stdout.read1(65536) if hasattr(p.stdout, "read1") else p.stdout.read(65536)
				except Exception:
					break
				if not b:
					break
				iesire.adauga(b)
		finally:
			try:
				p.stdout.close()
			finally:
				gata.set()

	try:
		fir = threading.Thread(target=citeste, name="hds-asistenta-comanda")
		fir.daemon = True
		fir.start()
	except Exception as e:
		_eroareFD(e)
		_curataProces(p, grup=True)
		raise
	sfarsit = time.monotonic() + termen
	trecut = False
	while not (gata.is_set() and p.poll() is not None):
		if time.monotonic() >= sfarsit or (stop is not None and stop.is_set()):
			trecut = True
			break
		gata.wait(0.2)
		if gata.is_set():
			try:
				p.wait(timeout=0.2)
			except subprocess.TimeoutExpired:
				pass
	if trecut:
		_semnalGrup(p.pid, signal.SIGTERM)
		limita = time.monotonic() + ASTEPTARE_TERM_S
		while time.monotonic() < limita and not (p.poll() is not None and gata.is_set()):
			gata.wait(0.1)
		# SIGKILL oricum: un copil care ignora SIGTERM sau a ramas dupa shell nu tine asistenta
		_semnalGrup(p.pid, signal.SIGKILL)
		try:
			p.wait(timeout=5)
		except Exception:
			pass
		gata.wait(2)
	if gata.is_set():
		fir.join(1)
		try:
			p.stdout.close()
		except Exception:
			pass
	octeti, total = iesire.inchide()
	cod = 124 if trecut else p.returncode
	return cod, octeti, total, trecut


def _semnalGrup(pid, semnal):
	try:
		os.killpg(pid, semnal)
	except Exception:
		pass


def op_comanda(ctx, args):
	"""O comanda shell pe receptor (/bin/sh -c), cu termenul cerut (secunde; implicit TERMEN_COMANDA_S), iesirea
	(stdout si stderr, pana la IESIRE_COMANDA_MAX octeti; mai mult: raspunsul spune cat a fost) si codul de iesire. La
	termen, comanda si copiii ei se opresc, iar ce au scris pana atunci vine in raspuns."""
	import time
	comanda = args[0] if args else ""
	try:
		termen = int(args[1]) if len(args) > 1 and args[1] not in (None, "") else TERMEN_COMANDA_S
	except (TypeError, ValueError):
		termen = TERMEN_COMANDA_S
	motiv = _comandaOprita(comanda)
	if motiv:
		return Rezultat(1, text="(%s)" % motiv)
	inceput = time.monotonic()
	ruleaza = ctx.get("shell", _ruleazaShell)
	try:
		cod, octeti, total, trecut = ruleaza(comanda, termen, ctx.get("stop"))
	except Exception as e:
		_eroareFD(e)
		return Rezultat(127, text="(comanda nu a pornit: %s: %s)" % (type(e).__name__, e))
	durata = time.monotonic() - inceput
	cap = "(cod de iesire %s, %.1f s%s)" % (cod, durata, ", oprita la termenul de %d s" % termen if trecut else "")
	if total > len(octeti):
		# PRL0412A (04.12.2026, AS438): iesirea taiata la IESIRE_COMANDA_MAX se opreste la ultimul rand intreg (sau la ultimul
		# spatiu): o adresa ramasa fara capat (http%3a//gazda/<u>/<parola>, fara id) nu mai are forma pe care o recunoaste
		# masca si parola ar pleca in clar
		capat = octeti.rfind(b"\n")
		if capat < 0:
			capat = max(octeti.rfind(b" "), octeti.rfind(b"\t"))
		octeti = octeti[:capat + 1] if capat >= 0 else b""
		cap += ("\n(iesirea are %d octeti: se arata primii %d; pentru restul, muta iesirea intr-un fisier, de pilda "
			"> /media/hdd/iesire.txt, si citeste-l cu citeste pe bucati)" % (total, len(octeti)))
	text = octeti.decode("utf-8", "replace").replace("\x00", " ")
	return Rezultat(cod, text="%s\n%s" % (cap, text))


def _peMontareaDePornire(real, montari):
	"""True cand locul real e pe partitia de pornire montata in alta parte decat /boot (eMMC: mmcblk*p1, STARTUP)."""
	try:
		with open(montari) as f:
			randuri = [r.split() for r in f.read().splitlines()]
	except Exception:
		return False
	cel_mai_lung = None
	for r in randuri:
		if len(r) < 2:
			continue
		dispozitiv, punct = r[0], r[1].replace("\\040", " ")
		if _sub(real, (punct,)) and (cel_mai_lung is None or len(punct) > len(cel_mai_lung[1])):
			cel_mai_lung = (dispozitiv, punct)
	if cel_mai_lung is None:
		return False
	dispozitiv, punct = cel_mai_lung
	if punct == "/":
		# radacina imaginii (pe Dreambox chiar mmcblk0p1) nu e partitia de pornire
		return False
	return punct == "/boot" or bool(re.match(r"^/dev/mmcblk\d+p1$|^/dev/mmcblk\d+boot\d+$|^/dev/mtdblock", dispozitiv))


def _caleScriere(ctx, cale):
	"""(plin, real, motiv): locul de pe disc al fisierului de scris (ctx["radacina"] il muta in dosarul probei), calea
	lui reala vazuta de receptor (dupa legaturi si "..") si motivul refuzului ("" cand se poate scrie)."""
	radacina = ctx.get("radacina", "").rstrip("/")
	cerut = "/" + (cale or "").strip().lstrip("/")
	if cerut == "/" or cerut.endswith("/"):
		return None, cerut, "calea trebuie sa fie a unui fisier"
	plin = os.path.join(os.path.realpath(radacina + os.path.dirname(cerut)), os.path.basename(cerut))
	if os.path.islink(plin):
		plin = os.path.realpath(plin)
	baza = os.path.realpath(radacina) if radacina else ""
	real = plin[len(baza):] if baza and (plin == baza or plin.startswith(baza + os.sep)) else plin
	real = "/" + real.replace(os.sep, "/").strip("/")
	if _sub(real, ("/boot",)) or _sub(cerut, ("/boot",)):
		return plin, real, "in /boot nu se scrie prin asistenta (partitia de pornire)"
	if any(re.match(_DISPOZITIV_PORNIRE + r"$", c) for c in (cerut, real, _faraLegaturi(cerut, ctx.get("realpath")))):
		return plin, real, "pe dispozitivele de pornire nu se scrie prin asistenta (memoria interna, /dev/root)"
	if _peMontareaDePornire(real, ctx.get("montari", "/proc/mounts")):
		return plin, real, "fisierul e pe partitia de pornire (nu se scrie prin asistenta)"
	return plin, real, ""


def _scrieNou(cale, date):
	"""Un fisier de lucru nou in dosarul lui cale, cu datele scrise si sincronizate pe disc (mkstemp: nume unic
	.<nume>.hds-nou-XXXX, nu suprascrie niciodata un fisier existent). -> calea lui; la eroare il sterge."""
	import tempfile
	d, n = os.path.split(cale)
	fd, tmp = tempfile.mkstemp(prefix="." + n + PREFIX_NOU, dir=d)
	try:
		with os.fdopen(fd, "wb") as f:
			if isinstance(date, bytes):
				f.write(date)
			else:
				# un fisier deschis: copiat pe bucati (copia de siguranta a unui fisier mare)
				while True:
					b = date.read(1024 * 1024)
					if not b:
						break
					f.write(b)
			f.flush()
			os.fsync(f.fileno())
	except BaseException:
		try:
			os.unlink(tmp)
		except Exception:
			pass
		raise
	return tmp


def _sha256(cale):
	"""sha256 unui fisier, citit pe bucati de 1 MB (un fisier mare nu ajunge intreg in memorie)."""
	import hashlib
	h = hashlib.sha256()
	with open(cale, "rb") as f:
		while True:
			b = f.read(1024 * 1024)
			if not b:
				break
			h.update(b)
	return h.hexdigest()


def _copieDeSiguranta(ctx, plin, real):
	"""Copia fisierului de dinainte, o singura data, in DOSAR_COPII + calea lui. Copia se face intr-un fisier de lucru
	si se pune la locul ei abia cand e intreaga, deci o copiere intrerupta (disc plin) nu lasa o copie pe jumatate
	luata drept buna. -> textul pentru raspuns. La eroare: OSError (scrierea nu se mai face)."""
	import shutil
	radacina = ctx.get("radacina", "").rstrip("/")
	copie_real = ctx.get("copii", DOSAR_COPII).rstrip("/") + real
	copie_plin = radacina + copie_real
	if os.path.isfile(copie_plin):
		return copie_real + " (pastrata de la prima scriere)"
	os.makedirs(os.path.dirname(copie_plin), exist_ok=True)
	with open(plin, "rb") as sursa:
		tmp = _scrieNou(copie_plin, sursa)
	try:
		shutil.copystat(plin, tmp)
	except Exception:
		pass
	os.replace(tmp, copie_plin)
	return copie_real


def _sursaOpkg(cale):
	"""True pentru un fisier pe care opkg il citeste ca surse: /etc/opkg/*.conf (RPA0612A)"""
	cale = (cale or "").replace("\\", "/")
	return cale.startswith("/etc/opkg/") and cale.endswith(".conf") and "/" not in cale[len("/etc/opkg/"):]


def op_scrie(ctx, args):
	"""Scrie un fisier pe receptor dintr-o singura cerere: args = cale, continutul in base64 (cel mult 16384 de semne,
	~12 KB; gol = fisier gol) si drepturile (de pilda 755; necerute, raman ale fisierului vechi, iar unul nou are 644).
	Datele se scriu intr-un fisier de lucru alaturat cu nume unic si se muta peste tinta (os.replace) abia cand sunt
	intregi pe disc, deci un program care citeste fisierul nu vede o jumatate, iar o scriere intrerupta lasa fisierul
	vechi. Fisierul de dinainte se copiaza o data, intreg, in DOSAR_COPII (calea lui intreaga dedesubt), ca reparatia
	sa se poata pune la loc; fara copie buna nu se scrie. Dosarele lipsa se fac."""
	import base64
	import binascii
	import shutil
	cale = args[0] if args else ""
	try:
		date = base64.b64decode((args[1] if len(args) > 1 else "") or "", validate=True)
	except (binascii.Error, ValueError):
		return Rezultat(1, text="(continutul nu e base64 bun)")
	drept = args[2] if len(args) > 2 and args[2] else ""
	plin, real, motiv = _caleScriere(ctx, cale)
	if motiv:
		return Rezultat(1, text="(%s: %s)" % (motiv, real))
	if os.path.isdir(plin):
		return Rezultat(1, text="(e un dosar: %s)" % real)
	if real == "/etc/enigma2/oaweather_fav.dat":
		try:
			from Components.HdsAdaptariPluginuri import favoriteMeteoOcteti
			date = favoriteMeteoOcteti(date)
		except Exception as eroare:
			return Rezultat(1, text="(favorite meteo invalide: %s)" % type(eroare).__name__)
	if _sursaOpkg(real or cale):
		# RPA0612A (AS562): un fisier de surse opkg trimis de pe Windows cu CRLF ar face opkg sa sara toate sursele lui
		date = date.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
	copie = ""
	try:
		os.makedirs(os.path.dirname(plin), exist_ok=True)
		exista = os.path.isfile(plin)
		if exista and (b"***" in date or _MAC_MASCAT.search(date)):
			# echipa citeste parolele ca *** si MAC-urile portalurilor ca **:**:** (mascheaza): un fisier citit, schimbat si
			# scris inapoi ar pune stelutele peste parola sau MAC-ul omului. Un fisier fara ele poate avea *** in el.
			with open(plin, "rb") as f:
				vechi = f.read(RASPUNS_MAX).decode("utf-8", "surrogateescape")
			if mascheaza(vechi, bool(_FISIERE_PORTAL.search(real or cale))) != vechi:
				return Rezultat(1, text="(nu am scris %s: textul are *** in locul unei parole sau al unui MAC din fisier; schimba "
					"numai randul, cu op comanda, de pilda sed -i)" % real)
		if exista:
			try:
				copie = _copieDeSiguranta(ctx, plin, real)
			except Exception as e:
				return Rezultat(1, text="(copia de siguranta a lui %s nu s-a putut face, deci nu am scris nimic: %s: %s)"
					% (real, type(e).__name__, getattr(e, "strerror", None) or e))
		nou = _scrieNou(plin, date)
		try:
			if exista:
				shutil.copymode(plin, nou)
			else:
				os.chmod(nou, 0o644)
			if drept:
				os.chmod(nou, int(drept, 8))
			os.replace(nou, plin)
		except BaseException:
			try:
				os.unlink(nou)
			except Exception:
				pass
			raise
		sha = _sha256(plin)
		marime = os.path.getsize(plin)
		mod_acum = oct(os.stat(plin).st_mode & 0o7777)[2:]
	except Exception as e:
		return Rezultat(1, text="(nu s-a putut scrie %s: %s: %s)" % (real, type(e).__name__,
			getattr(e, "strerror", None) or e))
	text = "scris %s: %d octeti (%s); drepturile %s, sha256 %s" % (
		real, marime, "inlocuit" if exista else "fisier nou", mod_acum, sha)
	if copie:
		text += "\ncopia de dinainte: %s" % copie
	return Rezultat(0, text=text)


def _nodTsmux(ctx, cale):
	# Numai noduri reale din cele doua directoare proc, fara legaturi simbolice.
	rad = ctx.get("radacina", "").rstrip("/")
	plin = rad + cale
	if os.path.realpath(plin) != os.path.abspath(plin):
		raise ValueError(_("legătură nepermisă"))
	return os.path.abspath(plin)


def _textTsmux(cale):
	fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
	with os.fdopen(fd, "r", encoding="ascii", errors="replace") as f:
		return f.read(4096).strip()


def op_tsmux(ctx, args):
	"""Starea rutarii si alegerile driverului, fara fisierele omului."""
	randuri = []
	for baza in ("/proc/stb/tsmux", "/proc/stb/frontend"):
		try:
			d = _nodTsmux(ctx, baza)
			dosare = [baza] if baza.endswith("tsmux") else [baza + "/" + n for n in sorted(os.listdir(d))
				if re.fullmatch(r"[0-9]{1,3}", n)][:32]
			for dosar in dosare:
				for nume in sorted(os.listdir(_nodTsmux(ctx, dosar)))[:256]:
					cale = dosar + "/" + nume
					if not re.fullmatch(r"[A-Za-z0-9_]+", nume) or nodOprit(cale, _hisilicon(ctx)):
						continue
					try:
						plin = _nodTsmux(ctx, cale)
						if os.path.isfile(plin):
							randuri.append(cale + " = " + _textTsmux(plin))
					except (OSError, ValueError):
						randuri.append(cale + " = " + _("(indisponibil)"))
		except (OSError, ValueError):
			randuri.append(baza + " = " + _("(indisponibil)"))
	return Rezultat(0, text="\n".join(randuri))


TABEL = {
	"tsmux": op_tsmux,
	"info": op_info,
	"placa": op_placa,
	"citeste": _cuMacPortal(op_citeste),
	"pachete": op_pachete,
	"retea": op_retea,
	"tunere": op_tunere,
	"decodor": op_decodor,
	"memorie": op_memorie,
	"jurnale": op_jurnale,
	"jurnal": op_jurnal,
	"dmesg": op_dmesg,
	"procese": op_procese,
	"setari": op_setari,
	"captura": op_captura,
	"mesaj": op_mesaj,
	"intrebare": op_intrebare,
	"concluzii": op_concluzii,
	"ecran": op_ecran,
	"hbbtv": op_hbbtv,
	"taste-om": op_taste_om,
	"taste": op_taste,
	"text": op_text,
	"canal": op_canal,
	"flux": op_flux,
	"transpondere": op_transpondere,
	"zap": op_zap,
	"imagine-vie": op_imagine_vie,
	"reporneste": op_reporneste,
	"setare-scrie": op_setare_scrie,
	"instaleaza": op_instaleaza,
	"dezinstaleaza": op_dezinstaleaza,
	"repara-actualizarea": op_repara_actualizarea,
	"repara-buchetele": op_repara_buchetele,
	"comanda": _cuMacPortal(op_comanda),
	"scrie": op_scrie,
}


def ruleaza(op, args, ctx=None):
	"""Ruleaza operatia `op` cu `args` (deja validate de catalog) si intoarce un Rezultat, cu iesirea text filtrata
	si plafonata. ctx: dictionar cu caile si uneltele (probele de pe PC dau ale lor; pe receptor, implicitele)."""
	ctx = ctx or {}
	functie = TABEL.get(op)
	if functie is None:
		return Rezultat(1, text="(operatie necunoscuta: %s)" % op)
	_FD_CONTEXT.operatie = op
	_cereInventarFD(ctx, op, "before")
	try:
		# MSK0212B: sursele IPTV ale mastii verificate acum, nu dupa rarirea pe ceas (o sursa adaugata acum o clipa)
		from Components.HdsAsistentaControl import verificaSurseAcum
		verificaSurseAcum()
	except Exception:
		pass
	try:
		rez = functie(ctx, list(args or []))
	except Exception as e:
		_eroareFD(e)
		_jurnal("%s: %s" % (op, e))
		return Rezultat(1, text="(eroare la %s: %s)" % (op, type(e).__name__))
	finally:
		_cereInventarFD(ctx, op, "after")
	if rez.text is not None:
		# orice text, si cel al unui raspuns cu alt tip: _trimite_raspuns il trimite cand lipsesc octetii
		if op in ("citeste", "comanda") and rez.text and _FISIERE_PAROLE.search(" ".join(str(a) for a in (args or ())[:1])):
			rez.text = TEXT_FISIER_PAROLE
		rez.text = _taie(mascheaza(rez.text))
	return rez


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]
