# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Reteaua Wi-Fi a receptorului (HSP1512A, 15.12.2026, 0.8.2).

Pentru omul fara router Wi-Fi: receptorul face singur o retea Wi-Fi (punct de acces), iar telefonul sau tableta se leaga
la ea pentru afisajul pe telefon (/display) si pentru interfata web. Oprita din fabrica (purtarea veche ramane).

Cum lucreaza (studiul: lucru-sesiune/paralel-1111b/runda-0013/STUDIU-HSP1512A.md):
- placa: prima placa Wi-Fi a carei driver raspunde in nl80211 cu modul AP (`iw phy <phy> info`, „Supported interface
  modes”). AP si client deodata nu stiu placile noastre („interface combinations are not supported”), deci cat merge
  reteaua receptorului placa iese din reteaua Wi-Fi de acasa (ifdown) si revine la oprire (ifup);
- hostapd (nl80211, WPA2-PSK CCMP, canalul 6, 802.11n) cu fisierul din DOSAR; dnsmasq legat numai de acea placa:
  adrese pentru telefon (DHCP) si nume (DNS). Fara internet impartit orice nume duce la receptor, deci telefonul vede
  o retea „cu logare” si deschide singur pagina afisajului (raspunsPortal, chemat de interfata web pentru orice cerere
  venita din reteaua receptorului); Android tine atunci internetul pe datele mobile;
- internetul impartit (optional, implicit Nu): NAT cu iptables, numai daca nucleul are tabela nat; atunci numele se
  rezolva normal, afara de adresele de verificare ale telefoanelor, care primesc o data pagina afisajului si apoi
  raspunsul „are internet”;
- paznicii retelei (Components/HdsPazaWifi.py, Components/HdsComutareRetea.py) ocolesc placa scrisa in SEMN_PLACA.
Setarile (pornita, parola, internetul) stau in SETARI; numele retelei vine din adresa MAC a receptorului. Parola se
vede in clar pe ecran si in web (Regula 0); in asistenta pleaca ascunsa (campurile ei sunt marcate hdsSecret).
Totul ruleaza pe firul lucratorului (cere), niciodata pe firul interfetei.
"""
import builtins
import ipaddress
import json
import os
import re
import secrets
import signal
import subprocess
import threading
import time


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


SETARI = "/etc/enigma2/hds-retea-wifi.json"
DOSAR = "/var/run/hds-retea-wifi"
SEMN_PLACA = DOSAR + "/placa"
STARE = DOSAR + "/stare.json"
CONF_HOSTAPD = DOSAR + "/hostapd.conf"
CONF_DNSMASQ = DOSAR + "/dnsmasq.conf"
PID_HOSTAPD = DOSAR + "/hostapd.pid"
PID_DNSMASQ = DOSAR + "/dnsmasq.pid"
LEASES = DOSAR + "/dnsmasq.leases"
HOSTAPD = "/usr/sbin/hostapd"
DNSMASQ = "/usr/bin/dnsmasq"
IW = "/usr/sbin/iw"
IPTABLES = "/usr/sbin/iptables"
# pachetul cu hostapd, dnsmasq si iw (stratul: recipes-local/hdsatelit-retea-wifi-receptor); in imagine din fabrica, pe
# NAND mica din feed
PACHET = "hdsatelit-retea-wifi-receptor"
SYS_NET = "/sys/class/net/"
FORWARD = "/proc/sys/net/ipv4/ip_forward"
CALE_INTERFACES = "/etc/network/interfaces"
RESOLV = "/etc/resolv.conf"
RESOLVCONF = "/sbin/resolvconf"
# inregistrarea lui resolvconf cu serverele DNS pastrate cat placa Wi-Fi e punct de acces (proba .122, 15.12: DNS-ul
# receptorului venea de la udhcpc pe wlan0, iar ifdown wlan0 l-a sters, deci receptorul ramanea fara DNS pe cablu)
NUME_RESOLVCONF = "hds-retea-wifi"
# retelele incercate pe rand; se alege prima care nu se calca cu o adresa de pe alta placa
RETELE = ("10.73.73", "10.74.74", "172.31.73", "192.168.173")
CANAL = 6
# fara litere care se incurca la citit de pe televizor (l, 1, i, o, 0)
LITERE = "abcdefghjkmnpqrstuvwxyz23456789"
LUNGIME_PAROLA = 8
STICKURI = "RTL8188FU, RTL8192EU, RTL8192FU, RTL8812AU, RTL8821CU, RTL88x2BU, Ralink RT5370, Atheros AR9271"
# verificarile de internet ale telefoanelor si calculatoarelor (calea, pe orice nume, cand cererea vine din reteaua
# receptorului): Android si Chrome, telefoanele Xiaomi, Huawei, Oppo, Vivo; iOS si macOS; Windows; Firefox; Linux
CAI_VERIFICARE = ("/generate_204", "/gen_204", "/hotspot-detect.html", "/library/test/success.html", "/connecttest.txt",
	"/ncsi.txt", "/success.txt", "/canonical.html", "/redirect", "/check_network_status.txt", "/kindle-wifi/wifistub.html")
GAZDE_VERIFICARE = ("connectivitycheck.gstatic.com", "connectivitycheck.android.com", "clients1.google.com",
	"clients3.google.com", "www.google.com", "play.googleapis.com", "connect.rom.miui.com",
	"connectivitycheck.platform.hicloud.com", "conn1.coloros.com", "conn2.coloros.com", "wifi.vivo.com.cn",
	"captive.apple.com", "www.apple.com", "www.appleiphonecell.com", "www.itools.info", "www.ibook.info",
	"www.airport.us", "www.thinkdifferent.us", "www.msftconnecttest.com", "www.msftncsi.com",
	"detectportal.firefox.com", "nmcheck.gnome.org", "network-test.debian.org", "spectrum.s3.amazonaws.com")
PAGINA_AFISAJ = "/display?panou=ecran"
SUCCES_APPLE = b"<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>"


def N_(text):
	return text


# ---------------------------------------------------------------- functii curate (probate pe PC)

def moduriInterfata(text):
	"""Modurile din „Supported interface modes:” ale iesirii `iw phy <phy> info` / `iw list`: {"AP", "managed", ...}."""
	moduri, inauntru = set(), False
	for rand in (text or "").splitlines():
		s = rand.strip()
		if s.startswith("Supported interface modes:"):
			inauntru = True
			continue
		if inauntru:
			if s.startswith("* "):
				moduri.add(s[2:].strip())
			else:
				inauntru = False
	return moduri


def numeRetea(mac):
	"""„HDSatelit-6428” din ultimele 4 cifre hexa ale adresei MAC a receptorului (fara MAC: „HDSatelit”)."""
	cifre = re.sub(r"[^0-9A-Fa-f]", "", mac or "")
	return "HDSatelit-" + cifre[-4:].upper() if len(cifre) >= 4 else "HDSatelit"


def parolaNoua(alege=None):
	alege = alege or secrets.choice
	return "".join(alege(LITERE) for _i in range(LUNGIME_PAROLA))


def parolaBuna(parola):
	return isinstance(parola, str) and 8 <= len(parola) <= 63 and all(32 <= ord(c) < 127 for c in parola)


def alegeReteaua(adrese):
	"""Prefixul ("10.73.73") primei retele din RETELE care nu contine nicio adresa data (ale celorlalte placi)."""
	for prefix in RETELE:
		retea = ipaddress.IPv4Network(prefix + ".0/24")
		if not any(_inRetea(a, retea) for a in adrese):
			return prefix
	return RETELE[-1]


def _inRetea(adresa, retea):
	try:
		return ipaddress.IPv4Address(adresa.split("/")[0]) in retea
	except (ValueError, AttributeError):
		return False


def _scapaQr(text):
	return re.sub(r'([\\;,:"])', r"\\\1", text)


def textQr(ssid, parola):
	"""Codul de conectare la Wi-Fi citit de camera telefonului (Android 10+, iOS 11+)."""
	return "WIFI:T:WPA;S:%s;P:%s;;" % (_scapaQr(ssid), _scapaQr(parola))


def confHostapd(placa, ssid, parola, canal=CANAL):
	return "\n".join((
		"# scris de enigma2 (Components/HdsReteaWifiReceptor.py); se rescrie la fiecare pornire",
		"interface=%s" % placa,
		"driver=nl80211",
		"ctrl_interface=" + DOSAR + "/hostapd",
		"ssid=%s" % ssid,
		"utf8_ssid=1",
		"hw_mode=g",
		"channel=%d" % canal,
		"ieee80211n=1",
		"wmm_enabled=1",
		"auth_algs=1",
		"ignore_broadcast_ssid=0",
		"wpa=2",
		"wpa_key_mgmt=WPA-PSK",
		"rsn_pairwise=CCMP",
		"wpa_passphrase=%s" % parola,
		"max_num_sta=8",
		"")) + "\n"


def confDnsmasq(placa, prefix, impartit):
	ip = prefix + ".1"
	randuri = [
		"# scris de enigma2 (Components/HdsReteaWifiReceptor.py); se rescrie la fiecare pornire",
		"interface=%s" % placa,
		"bind-interfaces",
		"listen-address=%s" % ip,
		"except-interface=lo",
		"dhcp-range=%s.20,%s.120,255.255.255.0,12h" % (prefix, prefix),
		"dhcp-option=option:router,%s" % ip,
		"dhcp-option=option:dns-server,%s" % ip,
		"dhcp-leasefile=%s" % LEASES,
		"dhcp-authoritative",
		"pid-file=%s" % PID_DNSMASQ,
		"local-ttl=0",
		"address=/hdsatelit.local/%s" % ip,
		"address=/hdsatelit/%s" % ip,
	]
	if impartit:
		# numele se rezolva normal (serverele din resolv.conf), afara de verificarile de internet ale telefoanelor
		randuri += ["address=/%s/%s" % (g, ip) for g in GAZDE_VERIFICARE]
	else:
		# orice nume duce la receptor: telefonul vede o retea cu logare si deschide singur pagina afisajului
		randuri += ["no-resolv", "address=/#/%s" % ip]
	return "\n".join(randuri) + "\n"


def eVerificare(cale, gazda):
	"""True pentru cererile cu care telefoanele si calculatoarele afla daca au internet."""
	cale = (cale or "").split("?", 1)[0].lower()
	gazda = (gazda or "").split(":", 1)[0].lower().rstrip(".")
	return cale in CAI_VERIFICARE or (gazda in GAZDE_VERIFICARE and cale in ("", "/", "/index.html"))


def raspunsVerificare(cale, gazda, ip, impartit, vazut):
	"""Ce primeste o cerere de verificare a internetului din reteaua receptorului:
	("logare", adresa) = pagina afisajului (fereastra de logare a telefonului); ("internet", (cod, tip, corp)) =
	raspunsul „are internet” al acelui sistem, numai cu internetul impartit si dupa ce telefonul a vazut o data pagina
	(`vazut`)."""
	if not impartit or not vazut:
		return ("logare", "http://%s%s" % (ip, PAGINA_AFISAJ))
	c = (cale or "").split("?", 1)[0].lower()
	if c in ("/generate_204", "/gen_204"):
		return ("internet", (204, b"text/plain", b""))
	if c in ("/connecttest.txt",):
		return ("internet", (200, b"text/plain", b"Microsoft Connect Test"))
	if c in ("/ncsi.txt",):
		return ("internet", (200, b"text/plain", b"Microsoft NCSI"))
	if c in ("/success.txt", "/canonical.html"):
		return ("internet", (200, b"text/plain", b"success\n"))
	return ("internet", (200, b"text/html", SUCCES_APPLE))


def aparateDinLeases(text):
	"""[{"ip", "nume", "mac"}] din fisierul de adrese al lui dnsmasq."""
	r = []
	for rand in (text or "").splitlines():
		p = rand.split()
		if len(p) >= 4:
			r.append({"ip": p[2], "mac": p[1], "nume": p[3] if p[3] != "*" else ""})
	return r


def serverDns(text):
	"""Serverele DNS („nameserver”) din textul lui /etc/resolv.conf."""
	r = []
	for rand in (text or "").splitlines():
		p = rand.split()
		if len(p) >= 2 and p[0] == "nameserver" and p[1] not in r:
			r.append(p[1])
	return r


def stanze(text):
	"""Placile cu randul „auto” din /etc/network/interfaces (ca sa stim pe care o pornim la loc la oprire)."""
	auto = set()
	for rand in (text or "").splitlines():
		p = rand.split()
		if p and p[0] in ("auto", "allow-auto"):
			auto.update(p[1:])
	return auto


# ---------------------------------------------------------------- receptorul

def _citeste(cale, maxim=65536):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read(maxim)
	except (IOError, OSError):
		return ""


def _scrie(cale, text, mod=0o600):
	d = os.path.dirname(cale)
	if d and not os.path.isdir(d):
		os.makedirs(d, 0o755)
	tmp = cale + ".nou"
	with open(tmp, "w", encoding="utf-8") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.chmod(tmp, mod)
	os.replace(tmp, cale)


def _comanda(argv, termen=20):
	try:
		p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=termen)
		return p.returncode, p.stdout.decode("utf-8", "replace")
	except (OSError, subprocess.SubprocessError) as e:
		return 127, "%s" % e


def _opkg(argv, termen):
	"""_comanda; 127 is also an opkg stopped at its deadline: its list does not take the place of the good one (cu_lista)"""
	cod, text = _comanda(argv, termen)
	return (None if cod == 127 else cod), text


def setari():
	try:
		s = json.loads(_citeste(SETARI) or "{}")
	except ValueError:
		s = {}
	if not isinstance(s, dict):
		s = {}
	s["pornita"] = bool(s.get("pornita", False))
	s["internet"] = bool(s.get("internet", False))
	if not parolaBuna(s.get("parola")):
		s["parola"] = ""
	return s


def _salveaza(s):
	_scrie(SETARI, json.dumps({"pornita": bool(s.get("pornita")), "internet": bool(s.get("internet")),
		"parola": s.get("parola", "")}, ensure_ascii=True), 0o600)


def _parola(s):
	"""Parola salvata, sau una noua (scrisa in SETARI) la prima folosire."""
	if not parolaBuna(s.get("parola")):
		s["parola"] = parolaNoua()
		_salveaza(s)
	return s["parola"]


def _mac():
	for placa in ("eth0",) + tuple(placiWifi()):
		v = _citeste(SYS_NET + placa + "/address", 64).strip()
		if v and v != "00:00:00:00:00:00":
			return v
	return ""


def placiWifi(radacina=""):
	try:
		nume = sorted(os.listdir(radacina + SYS_NET))
	except OSError:
		return []
	return [n for n in nume if os.path.exists(radacina + SYS_NET + n + "/wireless")
		or os.path.exists(radacina + SYS_NET + n + "/phy80211")]


def _driver(placa):
	try:
		return os.path.basename(os.path.realpath(SYS_NET + placa + "/device/driver"))
	except OSError:
		return ""


def _phy(placa):
	return _citeste(SYS_NET + placa + "/phy80211/name", 64).strip()


_cache_ap = {}


def stieAP(placa):
	"""True/False dupa nl80211; None daca nu se poate afla (iw lipseste, placa fara nl80211)."""
	phy = _phy(placa)
	cheie = (placa, phy, _driver(placa))
	if cheie in _cache_ap:
		return _cache_ap[cheie]
	if not phy:
		rez = False if os.path.exists(SYS_NET + placa + "/wireless") else None
	elif not os.path.exists(IW):
		rez = None
	else:
		cod, text = _comanda([IW, "phy", phy, "info"], 10)
		rez = ("AP" in moduriInterfata(text)) if cod == 0 else None
	if rez is not None:
		_cache_ap[cheie] = rez
	return rez


def placaPunct():
	"""Placa aflata acum in modul punct de acces (SEMN_PLACA), sau ""."""
	return _citeste(SEMN_PLACA, 64).strip()


def _adrese(exceptie=""):
	cod, text = _comanda(["ip", "-4", "-o", "addr", "show"], 5)
	r = []
	for rand in text.splitlines():
		p = rand.split()
		if len(p) >= 4 and p[1] != exceptie and p[1] != "lo" and p[2] == "inet":
			r.append(p[3])
	return r


def _pid(cale):
	try:
		pid = int(_citeste(cale, 32).strip())
		os.kill(pid, 0)
		return pid
	except (ValueError, OSError):
		return None


def _procese(nume, placa):
	"""PID-urile programului `nume` pornite pentru placa (wpa_supplicant -iwlan0, udhcpc -i wlan0)."""
	r = []
	for d in os.listdir("/proc"):
		if not d.isdigit():
			continue
		try:
			with open("/proc/%s/cmdline" % d, "rb") as f:
				arg = f.read(4096).split(b"\0")
		except (IOError, OSError):
			continue
		if not arg or os.path.basename(arg[0].decode("latin-1")) != nume:
			continue
		a = [x.decode("latin-1") for x in arg]
		if ("-i" + placa) in a or any(a[i] == "-i" and a[i + 1] == placa for i in range(len(a) - 1)):
			r.append(int(d))
	return r


def _opreste(pid, termen=5.0):
	if not pid:
		return
	try:
		os.kill(pid, signal.SIGTERM)
	except OSError:
		return
	sfarsit = time.monotonic() + termen
	while time.monotonic() < sfarsit:
		try:
			os.kill(pid, 0)
		except OSError:
			return
		time.sleep(0.1)
	try:
		os.kill(pid, signal.SIGKILL)
	except OSError:
		pass


_stare_ap = {"t": -1e9, "st": {}}


def _starea(din_nou=False):
	"""Starea retelei pornite ({} cand e oprita), citita din STARE cel mult o data la 3 s: fereastra de logare o
	intreaba la fiecare cerere web."""
	acum = time.monotonic()
	if din_nou or acum - _stare_ap["t"] > 3.0:
		try:
			st = json.loads(_citeste(STARE) or "{}")
		except ValueError:
			st = {}
		_stare_ap.update(t=acum, st=st if isinstance(st, dict) else {})
	return _stare_ap["st"]


def activa():
	return bool(_starea())


def _puneDns(servere):
	"""Serverele DNS de dinainte, inapoi in /etc/resolv.conf: prin resolvconf (scoase la oprire), altfel scrise direct
	(ifup le rescrie la oprire). True daca s-au pus."""
	text = "".join("nameserver %s\n" % x for x in servere)
	if os.path.exists(RESOLVCONF):
		try:
			p = subprocess.run([RESOLVCONF, "-a", NUME_RESOLVCONF], input=text.encode("ascii"), stdout=subprocess.PIPE,
				stderr=subprocess.STDOUT, timeout=10)
			if p.returncode == 0 and serverDns(_citeste(RESOLV)):
				return True
		except (OSError, subprocess.SubprocessError, UnicodeEncodeError):
			pass
	try:
		with open(RESOLV, "a") as f:
			f.write(text)
		return True
	except (IOError, OSError):
		return False


_nat = {}


def natPosibil():
	"""(True, "") daca se poate imparti internetul (iptables si tabela nat a nucleului), altfel (False, motiv)."""
	if "rez" in _nat:
		return _nat["rez"]
	if not os.path.exists(IPTABLES):
		rez = (False, N_("Pe acest receptor telefonul ia internetul din datele mobile (lipsește programul iptables)."))
	else:
		_comanda(["modprobe", "iptable_nat"], 10)
		cod, _text = _comanda([IPTABLES, "-t", "nat", "-S"], 10)
		rez = (True, "") if cod == 0 else (False, N_("Pe acest receptor telefonul ia internetul din datele mobile (nucleul nu are NAT)."))
	_nat["rez"] = rez
	return rez


class Lucrator(object):
	"""Un singur lucru odata (pornire, oprire, parola noua, internetul), pe firul lui; ecranul si pagina web citesc
	stare() fara sa astepte."""

	def __init__(self):
		self._lacat = threading.Lock()
		self.ocupat = False
		self.eroare = ""
		self.vazut = {}
		self._det = None
		self._det_lucreaza = False

	# ---- placile si NAT-ul: citite pe un fir (iw, modprobe), niciodata pe firul interfetei
	def detectie(self, din_nou=False):
		"""(placi, (nat, motiv)) citite de curand, sau None cat se citesc prima data."""
		d = self._det
		if (d is None or din_nou or time.monotonic() - d[0] > 30.0) and not self._det_lucreaza:
			self._det_lucreaza = True

			def lucru():
				try:
					placi = [{"placa": p, "driver": _driver(p), "ap": stieAP(p)} for p in placiWifi()]
					self._det = (time.monotonic(), placi, natPosibil())
				except Exception as e:
					print("[HdsReteaWifiReceptor] placile: %r" % (e,))
				finally:
					self._det_lucreaza = False
			t = threading.Thread(target=lucru, name="HdsReteaWifiPlaci")
			t.daemon = True
			t.start()
		return None if d is None else d[1:]

	# ---- cereri (din interfata, din web, la pornire)
	def cere(self, actiune, gata=None):
		if actiune not in ("porneste", "opreste", "parola", "internet", "reaplica"):
			return False
		with self._lacat:
			if self.ocupat:
				return False
			self.ocupat = True
		t = threading.Thread(target=self._lucreaza, args=(actiune, gata), name="HdsReteaWifi")
		t.daemon = True
		t.start()
		return True

	def _lucreaza(self, actiune, gata):
		ok = False
		try:
			self.eroare = ""
			s = setari()
			if actiune == "porneste":
				s["pornita"] = True
				_salveaza(s)
				ok = self._pornesteAcum(s)
			elif actiune == "opreste":
				s["pornita"] = False
				_salveaza(s)
				self._opresteAcum(readu=True)
				ok = True
			elif actiune == "parola":
				s["parola"] = parolaNoua()
				_salveaza(s)
				ok = self._pornesteAcum(s) if s["pornita"] else True
			elif actiune == "internet":
				s["internet"] = not s["internet"]
				_salveaza(s)
				ok = self._pornesteAcum(s) if s["pornita"] else True
			elif actiune == "reaplica":
				ok = self._pornesteAcum(s) if s["pornita"] else True
		except Exception as e:
			self.eroare = "%s" % e
			print("[HdsReteaWifiReceptor] %s: %r" % (actiune, e))
		finally:
			with self._lacat:
				self.ocupat = False
		self.detectie(din_nou=True)
		if gata is not None:
			try:
				gata(ok)
			except Exception:
				pass

	# ---- pornirea
	def _placa(self):
		for placa in placiWifi():
			if stieAP(placa):
				return placa
		return ""

	def _pornesteAcum(self, s):
		if placaPunct() or _pid(PID_HOSTAPD):
			self._opresteAcum(readu=False)
		if not all(os.path.exists(x) for x in (HOSTAPD, DNSMASQ, IW)):
			# pe imaginile mici (NAND mica) programele vin din feed, la prima pornire
			from Components.HdsPachete import cu_lista
			cu_lista(["opkg", "update"], lambda a: _comanda(a, 180))         # COR2412A
			cu_lista(["opkg", "install", PACHET], lambda a: _opkg(a, 300))
			_cache_ap.clear()
		for program in (HOSTAPD, DNSMASQ, IW):
			if not os.path.exists(program):
				self.eroare = _("Lipsește programul %s din imagine.") % os.path.basename(program)
				return False
		placa = self._placa()
		if not placa:
			self.eroare = _("Placa Wi-Fi nu poate face rețea proprie. Merg stick-urile: %s.") % STICKURI
			return False
		prefix = alegeReteaua(_adrese(placa))
		ip = prefix + ".1"
		ssid = numeRetea(_mac())
		parola = _parola(s)
		impartit = bool(s.get("internet")) and natPosibil()[0]
		if not os.path.isdir(DOSAR):
			os.makedirs(DOSAR, 0o755)
		# paznicii retelei ocolesc de acum placa (inainte sa-i oprim clientul Wi-Fi)
		_scrie(SEMN_PLACA, placa + "\n", 0o644)
		try:
			from Components import HdsPazaWifi
			HdsPazaWifi.amana()
		except Exception:
			pass
		# placa iese din reteaua Wi-Fi de acasa: ifdown, apoi ce a ramas (wpa_supplicant, udhcpc); serverele DNS de
		# dinainte raman (ifdown le scoate pe cele venite prin Wi-Fi, iar receptorul ramane legat pe cablu)
		dns = [x for x in serverDns(_citeste(RESOLV)) if x != ip]
		# clientul DHCP se opreste FARA sa elibereze adresa (udhcpc -R o elibereaza la SIGTERM): la oprire placa
		# primeste de la router aceeasi adresa (proba Zgemma 15.12: cu eliberarea, .133 a devenit .112)
		for pid in _procese("udhcpc", placa):
			try:
				os.kill(pid, signal.SIGKILL)
			except OSError:
				pass
		_comanda(["ifdown", "-f", placa], 25)
		for nume in ("wpa_supplicant", "udhcpc"):
			for pid in _procese(nume, placa):
				_opreste(pid)
		_comanda(["ip", "addr", "flush", "dev", placa], 5)
		_comanda(["ip", "link", "set", "dev", placa, "down"], 5)
		dns_pus = bool(dns) and not serverDns(_citeste(RESOLV)) and _puneDns(dns)
		_scrie(CONF_HOSTAPD, confHostapd(placa, ssid, parola), 0o600)
		cod, text = _comanda([HOSTAPD, "-B", "-P", PID_HOSTAPD, CONF_HOSTAPD], 20)
		if cod != 0:
			self.eroare = _("Rețeaua Wi-Fi nu a pornit: %s") % " ".join(text.split())[-200:]
			self._opresteAcum(readu=True)
			return False
		# hostapd pune placa in modul AP si o porneste; adresa receptorului dupa aceea
		sfarsit = time.monotonic() + 8.0
		while time.monotonic() < sfarsit and "UP" not in _comanda(["ip", "link", "show", "dev", placa], 5)[1]:
			time.sleep(0.2)
		_comanda(["ip", "addr", "add", ip + "/24", "dev", placa], 5)
		_comanda(["ip", "link", "set", "dev", placa, "up"], 5)
		_scrie(CONF_DNSMASQ, confDnsmasq(placa, prefix, impartit), 0o644)
		try:
			os.remove(LEASES)
		except OSError:
			pass
		cod, text = _comanda([DNSMASQ, "-C", CONF_DNSMASQ], 15)
		if cod != 0:
			self.eroare = _("Adresele pentru telefon nu au pornit: %s") % " ".join(text.split())[-200:]
			self._opresteAcum(readu=True)
			return False
		nat = False
		if impartit:
			vechi = _citeste(FORWARD, 8).strip() or "0"
			try:
				with open(FORWARD, "w") as f:
					f.write("1\n")
			except (IOError, OSError):
				pass
			nat = _comanda([IPTABLES, "-t", "nat", "-A", "POSTROUTING", "-s", prefix + ".0/24", "!", "-o", placa,
				"-j", "MASQUERADE"], 10)[0] == 0
			s["forward_vechi"] = vechi
		self.vazut = {}
		_scrie(STARE, json.dumps({"placa": placa, "prefix": prefix, "ip": ip, "ssid": ssid, "impartit": impartit,
			"nat": nat, "forward_vechi": s.get("forward_vechi", ""), "dns_pus": dns_pus, "de_la": int(time.time())}), 0o644)
		_starea(din_nou=True)
		_aprindeAfisajul()
		print("[HdsReteaWifiReceptor] pornita pe %s, %s, %s" % (placa, ip, ssid))
		return True

	# ---- oprirea
	def _opresteAcum(self, readu=True):
		try:
			st = json.loads(_citeste(STARE) or "{}")
		except ValueError:
			st = {}
		placa = st.get("placa") or placaPunct()
		_opreste(_pid(PID_DNSMASQ))
		_opreste(_pid(PID_HOSTAPD))
		if st.get("nat"):
			_comanda([IPTABLES, "-t", "nat", "-D", "POSTROUTING", "-s", st.get("prefix", "") + ".0/24", "!", "-o",
				placa, "-j", "MASQUERADE"], 10)
		if st.get("impartit") and st.get("forward_vechi") in ("0", "1"):
			try:
				with open(FORWARD, "w") as f:
					f.write(st["forward_vechi"] + "\n")
			except (IOError, OSError):
				pass
		if st.get("dns_pus") or os.path.exists("/run/resolvconf/interface/" + NUME_RESOLVCONF):
			_comanda([RESOLVCONF, "-d", NUME_RESOLVCONF], 10)
		for cale in (STARE, CONF_HOSTAPD, CONF_DNSMASQ, PID_HOSTAPD, PID_DNSMASQ, LEASES):
			try:
				os.remove(cale)
			except OSError:
				pass
		if placa:
			_comanda(["ip", "addr", "flush", "dev", placa], 5)
			_comanda(["ip", "link", "set", "dev", placa, "down"], 5)
		try:
			os.remove(SEMN_PLACA)
		except OSError:
			pass
		self.vazut = {}
		_starea(din_nou=True)
		if readu and placa and placa in stanze(_citeste(CALE_INTERFACES)):
			# placa revine in reteaua Wi-Fi de acasa, cum era
			_comanda(["ifup", placa], 45)
			try:
				from Components import HdsPazaWifi
				HdsPazaWifi.amana()
			except Exception:
				pass

	# ---- starea
	def stare(self):
		s = setari()
		try:
			st = json.loads(_citeste(STARE) or "{}")
		except ValueError:
			st = {}
		d = self.detectie()
		placi, (nat, motiv) = d if d is not None else ([], (False, ""))
		merge = bool(st) and _pid(PID_HOSTAPD) is not None and _pid(PID_DNSMASQ) is not None
		aparate = aparateDinLeases(_citeste(LEASES)) if merge else []
		ip = st.get("ip", "")
		ssid = st.get("ssid") or numeRetea(_mac())
		parola = s.get("parola") or ""
		client = False
		if not merge:
			client = any(p["placa"] in stanze(_citeste(CALE_INTERFACES)) for p in placi)
		return {
			"pornita": s["pornita"], "merge": merge, "ocupat": self.ocupat, "eroare": self.eroare,
			"verific": d is None, "placi": placi, "poate": any(p["ap"] for p in placi), "fara_placa": d is not None and not placi,
			"fara_programe": not os.path.exists(IW) and any(p["ap"] is None for p in placi),
			"placa": st.get("placa", ""), "ip": ip, "adresa_web": ("http://" + ip) if ip else "",
			"ssid": ssid, "parola": parola, "qr": textQr(ssid, parola) if parola else "",
			"internet": s["internet"], "internet_posibil": nat, "internet_motiv": _(motiv) if motiv else "",
			"impartit": bool(st.get("impartit")), "aparate": aparate, "client_wifi": client,
			"stickuri": STICKURI,
		}

	# ---- fereastra de logare (din interfata web, pentru orice cerere din reteaua receptorului)
	def portal(self, cale, gazda, client):
		"""None daca cererea nu e o verificare de internet din reteaua receptorului; altfel raspunsVerificare."""
		st = _starea()
		if not st or not client or not eVerificare(cale, gazda):
			return None
		try:
			if ipaddress.IPv4Address(client) not in ipaddress.IPv4Network(st["prefix"] + ".0/24"):
				return None
		except (ValueError, KeyError):
			return None
		return raspunsVerificare(cale, gazda, st["ip"], st.get("impartit"), self.vazut.get(client))

	def aVazutPagina(self, client):
		"""Telefonul a deschis pagina afisajului: cu internetul impartit verificarile lui primesc de acum „are
		internet”."""
		if client:
			self.vazut[client] = time.time()

	def dinRetea(self, client):
		"""True daca adresa clientului e in reteaua receptorului (are parola retelei: vede afisajul fara asociere)."""
		st = _starea()
		try:
			return bool(st) and ipaddress.IPv4Address(client) in ipaddress.IPv4Network(st["prefix"] + ".0/24")
		except (ValueError, KeyError, TypeError):
			return False


lucrator = Lucrator()


def _aprindeAfisajul():
	"""Afisajul pe telefon (/display) trebuie sa fie pornit, altfel pagina deschisa singura arata „oprit”."""
	try:
		from twisted.internet import reactor
	except ImportError:
		return

	def pe_interfata():
		try:
			from Components import HdsAfisaj as A
			from Components import HdsAfisajPagini as P
			if P.setari(A._cfg())["panou_ecran_browser"] != "da":
				c = A._cfg().panou_ecran_browser
				c.value = "da"
				c.save()
				from Components.config import configfile
				configfile.save()
				from Components import HdsAfisajTableta as T
				T.actualizeaza()
		except Exception as e:
			print("[HdsReteaWifiReceptor] afisajul pe telefon: %r" % (e,))
	reactor.callFromThread(pe_interfata)


def porneste():
	"""La pornirea receptorului (mytest.py): daca omul a lasat reteaua pornita, o porneste din nou, dupa ce placa
	USB apare si ifupdown si-a terminat pornirea (cel mult 40 s)."""
	if not setari()["pornita"]:
		return

	def asteapta():
		sfarsit = time.monotonic() + 40.0
		time.sleep(8.0)
		while time.monotonic() < sfarsit and not any(stieAP(p) for p in placiWifi()):
			time.sleep(2.0)
		lucrator.cere("porneste")
	t = threading.Thread(target=asteapta, name="HdsReteaWifiPornire")
	t.daemon = True
	t.start()


def dupaRepornireaRetelei():
	"""Dupa Repornire retea (Components/Network.py): ifup a dat placa iar retelei de acasa; reteaua receptorului
	porneste din nou daca era pornita."""
	if setari()["pornita"]:
		lucrator.cere("reaplica")


def text(st):
	"""Randul de stare de pe televizor si din web."""
	if st["ocupat"]:
		return _("Se lucrează...")
	if st["verific"]:
		return _("Verific placa Wi-Fi...")
	if st["eroare"]:
		return st["eroare"]
	if st["fara_programe"]:
		return _("Pentru rețeaua receptorului lipsesc din imagine hostapd, dnsmasq și iw. Apasă OK ca să le instalez din feed (cere internet).")
	if st["fara_placa"]:
		return _("Receptorul nu are placă Wi-Fi. Pune un stick Wi-Fi USB care știe rețea proprie: %s.") % st["stickuri"]
	if not st["poate"]:
		placi = ", ".join("%s (%s)" % (p["placa"], p["driver"] or "?") for p in st["placi"])
		return _("Placa Wi-Fi %s nu poate face rețea proprie (driverul ei nu știe). Merg stick-urile: %s.") % (placi, st["stickuri"])
	if st["merge"]:
		n = len(st["aparate"])
		return _("Pornită. Aparate legate: %d. Adresa receptorului: %s") % (n, st["ip"])
	if st["pornita"]:
		return _("Pornită, dar nu merge acum. Apasă OK ca să pornească din nou.")
	return _("Oprită")
