# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Web interface also on HTTPS, port 443, with certificate made by the receiver.

WHY: the file manager panel in /files (two-panel browser) uses the browser's folder selection
(showDirectoryPicker), which works only on a secure page (https or localhost). On http://hdsatelit.local it
doesn't exist. Test from 14.11.2026 (Chrome 157, home address): on https with a self-made certificate,
after "Advanced" and "Proceed", the page is secure and folder selection opens. So no company certificate,
internet, or server needed: the receiver makes the certificate itself.

CERTIFICATE: EC P-256, self-signed, with the .local name of the receiver (hdsatelit.local, hdsatelit2.local for the
second receiver in the house), hdsatelit.local always, the receiver name in the network (e.g., sf8008 and
sf8008.local) and, as backup, IPv4 addresses at the time of creation. Private key stays in FOLDER (0700, key 0600)
and is never shown in Files (fisiere_core refuses the folder). It
is remade ONLY when a desired name is missing from it (other .local name, other receiver name) or when it expires
(coordinator decision, 14.11.2026): a new IP address from the router does NOT remake it, otherwise the Chrome
warning would return with every new IP. The user uses hdsatelit.local anyway. A name missing for a moment (.local
name not yet confirmed at boot) does not remake it: only new names matter.

PORT: 443. If occupied (other user program), HTTPS doesn't start, and the Files page states the reason; it
doesn't silently switch to another port. Same resources and gateways as on HTTP (home address, associated
browser, CSRF, access from outside the house), because the server factory is the same (plugin._construiesteServer).

THREAD: boot and periodic verification prepare the name and certificate on the reactor worker; only
the complete and current photo can change the port on the enigma2 thread.
"""

import datetime
import errno
import ipaddress
import json
import os
import re
import socket
import sys

DOSAR = "/etc/enigma2/hds-https"
CHEIE = DOSAR + "/cheie.pem"
CERT = DOSAR + "/cert.pem"
DESCRIERE = DOSAR + "/nume.json"
PORT_HTTPS = 443
ZILE_VALABIL = 820
ZILE_REFACERE = 30
VERIFICARE_S = 60

_stare = {"pornit": False, "motiv": "", "nume": [], "port": None}
_fabrica = None
_ceas = None
_generatie = 0
_ocupat = False
_cerere = None
_pregatita = None
_oprire = None
_inchis = False
_inchidere = None
_certificat = None


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, NameError):
		return text


def _jurnal(text):
	print("[HdsWebControl] https: %s" % text)


def numeLocal():
	""".local name published by the receiver (hdsatelit.local, hdsatelit2.local) or "" if not published. UIF6:
	last read name (HdsComutareRetea.nume_local_stiut): on interface thread (status(), Files page) without file
	reading; on verification worker, read again when old."""
	try:
		from Components.HdsComutareRetea import nume_local_stiut
		return nume_local_stiut() or ""
	except Exception:
		return ""


def adreseIpv4(fisier_rute="/proc/net/route", fisier_fib="/proc/net/fib_trie"):
	"""IPv4 addresses of the receiver (excluding 127.x), read from kernel table; no external commands."""
	gasite = []
	try:
		with open(fisier_fib, encoding="ascii", errors="replace") as f:
			linii = f.read(262144).splitlines()
		for i, linie in enumerate(linii):
			if "/32 host LOCAL" in linie and i > 0:
				adresa = linii[i - 1].strip().split()[-1]
				try:
					ip = ipaddress.IPv4Address(adresa)
				except ValueError:
					continue
				if not ip.is_loopback and adresa not in gasite:
					gasite.append(adresa)
	except (IOError, OSError):
		pass
	if not gasite:
		from Components.HdsStareRetea import _local_ipv4
		gasite = _local_ipv4(fisier_fib=fisier_fib)
	return sorted(gasite)


def _etichetaBuna(text):
	"""A simple DNS label (lowercase letters, digits, hyphen), like the receiver name in the network."""
	return bool(text) and len(text) <= 63 and all(c.isascii() and (c.isalnum() or c == "-") for c in text) 		and not text.startswith("-") and not text.endswith("-")


def numeReceptor(gazda=None):
	"""Receiver name in the network and .local variant (["sf8008", "sf8008.local"]); [] if not a good one."""
	try:
		gazda = socket.gethostname() if gazda is None else gazda
	except OSError:
		return []
	gazda = (gazda or "").strip().lower().split(".", 1)[0]
	if not _etichetaBuna(gazda) or gazda == "localhost":
		return []
	return [gazda, gazda + ".local"]


def numeDorite(nume_local=None, adrese=None, gazda=None):
	"""(DNS name, IP addresses) for certificate, in fixed order (comparison with the one on disk)."""
	nume = {"hdsatelit.local"}
	local = numeLocal() if nume_local is None else nume_local
	if local:
		nume.add(local.lower())
	nume.update(numeReceptor(gazda))
	return sorted(nume), sorted(adreseIpv4() if adrese is None else adrese)


def _descriereDePeDisc(dosar=DOSAR):
	try:
		with open(os.path.join(dosar, "nume.json"), encoding="utf-8") as f:
			return json.loads(f.read(8192))
	except (IOError, OSError, ValueError):
		return None


def trebuieRefacut(nume, adrese, dosar=DOSAR, acum=None):
	"""True when the certificate is missing, is missing a desired name or expires in less than ZILE_REFACERE days. `adrese`
	does not matter (remains a parameter for callers): a new IP does not remake the certificate."""
	if not (os.path.exists(os.path.join(dosar, "cheie.pem")) and os.path.exists(os.path.join(dosar, "cert.pem"))):
		return True
	d = _descriereDePeDisc(dosar)
	if not isinstance(d, dict) or not isinstance(d.get("nume"), list) or not set(nume) <= set(d["nume"]):
		return True
	try:
		expira = float(d.get("expira", 0))
	except (TypeError, ValueError):
		return True
	acum = datetime.datetime.now(datetime.timezone.utc).timestamp() if acum is None else acum
	return expira - acum < ZILE_REFACERE * 86400


def _scrieAtomic(cale, date, mod):
	nou = cale + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mod)
	try:
		pozitie = 0
		while pozitie < len(date):
			scris = os.write(fd, date[pozitie:])
			if scris <= 0:
				raise OSError(_("Scriere incompletă."))
			pozitie += scris
		os.fsync(fd)
	finally:
		os.close(fd)
	os.chmod(nou, mod)
	os.replace(nou, cale)


def facCertificat(nume, adrese, dosar=DOSAR):
	"""New key and certificate, written atomically. Returns (cert_pem, cheie_pem)."""
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
	if not os.path.isdir(dosar):
		os.makedirs(dosar, 0o700)
	os.chmod(dosar, 0o700)
	cheie = ec.generate_private_key(ec.SECP256R1())
	subiect = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nume[-1] if nume else "hdsatelit.local"),
		x509.NameAttribute(NameOID.ORGANIZATION_NAME, "HD Satelit")])
	acum = datetime.datetime.now(datetime.timezone.utc)
	alternative = [x509.DNSName(n) for n in nume] + [x509.IPAddress(ipaddress.ip_address(a)) for a in adrese]
	cert = (x509.CertificateBuilder().subject_name(subiect).issuer_name(subiect).public_key(cheie.public_key())
		.serial_number(x509.random_serial_number())
		.not_valid_before(acum - datetime.timedelta(days=1))
		.not_valid_after(acum + datetime.timedelta(days=ZILE_VALABIL))
		.add_extension(x509.SubjectAlternativeName(alternative), critical=False)
		.add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
		.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
		.sign(cheie, hashes.SHA256()))
	cert_pem = cert.public_bytes(serialization.Encoding.PEM)
	cheie_pem = cheie.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
		serialization.NoEncryption())
	_scrieAtomic(os.path.join(dosar, "cheie.pem"), cheie_pem, 0o600)
	_scrieAtomic(os.path.join(dosar, "cert.pem"), cert_pem, 0o644)
	expira = (acum + datetime.timedelta(days=ZILE_VALABIL)).timestamp()
	_scrieAtomic(os.path.join(dosar, "nume.json"),
		json.dumps({"nume": list(nume), "adrese": list(adrese), "expira": expira}).encode("utf-8"), 0o644)
	return cert_pem, cheie_pem


def asiguraCertificat(dosar=DOSAR, nume_adrese=None):
	"""Current certificate (remade if necessary). Returns (cert_pem, cheie_pem, remade)."""
	nume, adrese = numeDorite() if nume_adrese is None else nume_adrese
	if trebuieRefacut(nume, adrese, dosar):
		cert_pem, cheie_pem = facCertificat(nume, adrese, dosar)
		_jurnal("certificat nou pentru %s" % ", ".join(nume + adrese))
		return cert_pem, cheie_pem, True
	with open(os.path.join(dosar, "cert.pem"), "rb") as f:
		cert_pem = f.read(65536)
	with open(os.path.join(dosar, "cheie.pem"), "rb") as f:
		cheie_pem = f.read(65536)
	return cert_pem, cheie_pem, False


def optiuniTls(cert_pem, cheie_pem):
	"""TLS options for port 443: receiver certificate and ALPN negotiation with a single protocol, http/1.1. Why: all
	browsers send ALPN (h2 and http/1.1). Without a server list, Twisted 26.4 (the one in the image) responded with
	TLS internal_error alert, so https://hdsatelit.local didn't open in any browser (ERR_SSL_PROTOCOL_ERROR,
	without certificate acceptance page), and a browser that switches to https by itself (Brave with strict HTTPS
	upgrade) couldn't stay on https. The list is in options, not in the server factory: this way it works with Twisted 25.5
	too, where the negotiation factory changes the TLS context after the first connection, and new pyOpenSSL refuses.
	Only http/1.1: the server channel (plugin._construiesteServer) doesn't speak HTTP/2."""
	from twisted.internet import ssl
	certificat = ssl.PrivateCertificate.loadPEM(cert_pem + b"\n" + cheie_pem)
	optiuni = ssl.CertificateOptions(privateKey=certificat.privateKey.original, certificate=certificat.original,
		acceptableProtocols=[b"http/1.1"])
	# Force lazy TLS checks, including the certificate/private-key match.
	optiuni.getContext()
	return optiuni


def _asculta(reactor, fotografie=None):
	global _certificat
	if fotografie is None:
		cert_pem, cheie_pem, unused = asiguraCertificat()
		nume, adrese = numeDorite()
		port = reactor.listenSSL(PORT_HTTPS, _fabrica(), optiuniTls(cert_pem, cheie_pem), interface=os.environ.get("HDS_ASCULTA_ADRESA", ""))
	else:
		nume, adrese, cert_pem, cheie_pem, unused, optiuni = fotografie
		port = reactor.listenSSL(PORT_HTTPS, _fabrica(), optiuni, interface=os.environ.get("HDS_ASCULTA_ADRESA", ""))
	_certificat = (cert_pem, cheie_pem)
	_stare.update(pornit=True, motiv="", nume=nume + adrese, port=port)
	_jurnal("pornit pe portul %d" % PORT_HTTPS)


def porneste(reactor, fabrica):
	"""Starts HTTPS with `fabrica()` (same server factory as on HTTP). Never an exception outside."""
	global _fabrica, _ceas, _generatie, _inchis, _inchidere, _pregatita, _cerere
	_generatie += 1
	_inchis = False
	_pregatita = _cerere = None
	def fabrica_tls():
		site = fabrica()
		if hasattr(site, "conexiune_tls"):
			from .fisiere_web import SALTURI
			site.conexiune_tls = SALTURI.conectat
		return site
	_fabrica = fabrica_tls
	try:
		if _inchidere is None:
			_inchidere = reactor.addSystemEventTrigger("before", "shutdown", _inchide)
		verifica(reactor)
	except Exception as eroare:
		_stare.update(pornit=False, port=None, motiv=_motiv(eroare))
		_jurnal("nu porneste: %s" % eroare)
	try:
		from twisted.internet import task
		if _ceas is None:
			_ceas = task.LoopingCall(verifica, reactor)
			_ceas.start(VERIFICARE_S, now=False)
	except Exception as eroare:
		_jurnal("verificarea numelui nu porneste: %s" % eroare)


def _motiv(eroare):
	text = str(eroare)
	if "already in use" in text or "Errno 98" in text:
		return _("Portul 443 al receptorului e folosit de alt program.")
	if isinstance(eroare, ImportError):
		return _("Receptorului îi lipsește biblioteca pentru conexiunea criptată.")
	return _("Conexiunea criptată a receptorului nu a pornit.")


def verifica(reactor):
	"""Requests a new photo; a busy worker never causes interface reads."""
	global _generatie, _cerere, _pregatita
	if _inchis or _fabrica is None:
		return
	_generatie += 1
	_cerere = (_generatie, reactor)
	_pregatita = None
	_cereCitirea()


def _cereCitirea():
	global _ocupat, _cerere
	if _ocupat or _cerere is None or _inchis:
		return
	g, reactor = _cerere
	_cerere = None
	_ocupat = True
	try:
		reactor.callInThread(_citesteFotografia, g, reactor)
	except Exception as eroare:
		_ocupat = False
		_jurnal("verificarea: %s" % eroare)


def _citesteFotografia(g, reactor):
	"""Do not modify server state; all periodic reads and writes are here."""
	fotografie = eroare = None
	try:
		nume, adrese = numeDorite()
		cert, cheie, refacut = asiguraCertificat(nume_adrese=(nume, adrese))
		if not refacut and _stare["pornit"] and _certificat == (cert, cheie):
			# PRF0212C: nothing changed (same certificate on disk, port open): _aplicaFotografia does nothing with
			# this photo, so TLS options (PEM read, OpenSSL context created) are no longer performed every minute.
			optiuni = None
		else:
			optiuni = optiuniTls(cert, cheie)
		if (nume, adrese) == numeDorite():
			fotografie = (nume, adrese, cert, cheie, refacut, optiuni)
	except Exception as e:
		eroare = e
		if getattr(e, "errno", None) in (errno.EMFILE, errno.ENFILE):
			# Reuse an active broker only. Importing it here would need more fds.
			raporteaza = getattr(sys.modules.get("Components.HdsAsistentaBroker"), "_eroareFD", None)
			if raporteaza is not None:
				try:
					raporteaza(e, "web-https")
				except Exception:
					pass
	reactor.callFromThread(_citireaGata, g, reactor, fotografie, eroare)


def _citireaGata(g, reactor, fotografie, eroare):
	global _ocupat, _pregatita
	_ocupat = False
	if _inchis:
		return
	if g != _generatie:
		_cereCitirea()
		return
	if eroare is not None:
		if not _stare["pornit"]:
			_stare["motiv"] = _motiv(eroare)
		_jurnal("verificarea: %s" % eroare)
	elif fotografie is None:
		# The network changed during the read. Never publish a mixed snapshot.
		verifica(reactor)
	else:
		_pregatita = (g, reactor, fotografie)
		_aplicaFotografia()


def _aplicaFotografia():
	global _pregatita, _oprire
	if _inchis or _oprire is not None or _pregatita is None:
		return
	g, reactor, fotografie = _pregatita
	if g != _generatie:
		_pregatita = None
		return
	if not fotografie[4] and _stare["pornit"] and _certificat == fotografie[2:4]:
		_pregatita = None
		return
	if fotografie[5] is None:
		# Photo without TLS options (PRF0212C: nothing changed when read), but the port stopped in the meantime: another read.
		_pregatita = None
		verifica(reactor)
		return
	try:
		port = _stare.get("port")
		if port is not None:
			_stare.update(pornit=False, port=None)
			_oprire = object()
			d = port.stopListening()
			if d is not None:
				d.addBoth(_portOprit)
				return
			_oprire = None
		_pregatita = None
		_asculta(reactor, fotografie)
	except Exception as eroare:
		_oprire = None
		_pregatita = None
		_stare.update(pornit=False, port=None, motiv=_motiv(eroare))
		_jurnal("nu reporneste: %s" % eroare)


def _portOprit(rezultat):
	global _oprire
	_oprire = None
	_aplicaFotografia()


def _inchide():
	"""Invalidate even the results already sent to the reactor upon its closure."""
	global _inchis, _generatie, _cerere, _pregatita, _fabrica, _ceas
	_inchis = True
	_generatie += 1
	_cerere = _pregatita = _fabrica = None
	if _ceas is not None:
		_ceas.stop()
		_ceas = None
	_stare.update(pornit=False, port=None)


# Shared by the panel link and direct visits. Never probe with the handoff token.
SALT_JS = r"""
function filesTarget(url){
  var u=new URL(url,location.href);
  u.protocol="https:";u.port="";u.searchParams.delete("s");
  return u;
}
async function openFiles(url,csrf,replace){
  var dest=filesTarget(url),controller=new AbortController();
  async function post(data){
    var r=await fetch("/api/files-salt",{method:"POST",mode:"same-origin",cache:"no-store",
      headers:{"Content-Type":"application/json","X-HDS-CSRF":csrf||""},
      body:JSON.stringify(data),signal:controller.signal});
    if(!r.ok){throw new Error("HTTP "+r.status);}
    return r.json();
  }
  var timer=setTimeout(function(){controller.abort();},3500);
  try{
    var d=await post({}),token=new URL(d.adresa).searchParams.get("s");
    if(!token){return false;}
    try{
      await fetch(dest.origin+"/api/files-status",{method:"HEAD",mode:"no-cors",credentials:"omit",
        cache:"no-store",signal:controller.signal});
    }catch(e){
      // Fetch hides certificate errors. Only navigate if this receiver saw the connection.
      if(controller.signal.aborted||!(await post({verifica:token})).conexiune){return false;}
      var first=true;
      try{first=!localStorage.getItem("hds-files-cert");localStorage.setItem("hds-files-cert","1");}catch(ignore){}
      if(first){
        var note=document.createElement("div");
        note.setAttribute("role","status");
        note.style.cssText="position:fixed;top:15%;left:10%;width:80%;padding:20px;z-index:11000;background:var(--panou);color:var(--text);border:1px solid var(--accent)";
        note.textContent=__CERT_NOTE__;
        document.body.appendChild(note);
        await new Promise(function(done){setTimeout(done,3200);});
        note.remove();
      }
    }
    dest.searchParams.set("s",token);
    if(replace){location.replace(dest.href);}else{location.assign(dest.href);}
    return true;
  }catch(e){return false;}finally{clearTimeout(timer);}
}
"""


def politica_salt(politica, gazda):
	"""On a non-default HTTP port, 'self' does not cover the probe on port 443."""
	m = re.fullmatch(r"([a-zA-Z0-9.-]+):([0-9]+)", gazda or "")
	if not m or m.group(2) in ("80", "443"):
		return politica
	sursa = b" https://" + m.group(1).encode("ascii") + b"/api/files-status"
	directiva = b"connect-src 'self'"
	if directiva in politica:
		return politica.replace(directiva, directiva + sursa, 1)
	return politica + b"; " + directiva + sursa


def script_salt():
	text = _("Chrome poate afișa un avertisment pentru că receptorul își creează singur certificatul HTTPS.")
	return SALT_JS.replace("__CERT_NOTE__", json.dumps(text).replace("<", "\\u003c"))


def in_panou(pagina):
	if not _stare["pornit"]:
		return pagina
	script = """<script>(function(){
if(location.protocol!=="http:"){return;}
""" + script_salt() + """
document.querySelectorAll('a[href="/files"],a[href^="/files?"]').forEach(function(a){
  var original=a.href;
  a.href=filesTarget(original).href;
  a.addEventListener("click",async function(e){
    if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.defaultPrevented){return;}
    e.preventDefault();
    var header=document.getElementById("hdsAntet");
    if(!await openFiles(original,header&&header.dataset.csrf,false)){
      var fallback=new URL(original);fallback.searchParams.set("http","1");location.assign(fallback.href);
    }
  });
});
})();</script>"""
	return pagina.replace("</body>", script + "</body>", 1)


def stare(gazda_cerere=""):
	"""What the Files page finds: if HTTPS works, the address the button should lead to, and the reason when it does not.
	The address uses the published .local name (rule: for people hdsatelit.local, not the IP); without a published name, the IP
	address from the request's Host header (which is also in the certificate)."""
	gazda = numeLocal()
	if not gazda:
		gazda = (gazda_cerere or "").strip()
		if gazda.startswith("["):
			gazda = ""
		gazda = gazda.split(":", 1)[0]
		if not gazda or any(c in gazda for c in "\r\n /\\@?#"):
			gazda = "hdsatelit.local"
	return {"pornit": bool(_stare["pornit"]), "adresa": "https://%s/files" % gazda,
		"motiv": "" if _stare["pornit"] else (_stare["motiv"] or _("Conexiunea criptată a receptorului nu a pornit."))}
