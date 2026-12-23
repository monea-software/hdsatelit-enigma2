# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Port watchdog: two services requesting the same port, a requested port held by another program, a requested
port used by the receiver. Only in HDSatelit image (since 0.7.4).

Origin: two access modules with web interface on the same port; only one can listen, and the "module web
interface" link in the panel pointed to the other.

What is read:
  - required ports: web interfaces of access modules (any <name>.conf in DOSAR_CONFIG and its subfolders, only httpport
    from [webif], "+" = HTTPS, via HdsModuleAcces.port_web_din_randuri; no other module setting is read, returned, or
    written to the log) and web interfaces of extensions that keep their port in their top-level settings,
    config.<Extension>.port and (with https_enabled) config.<Extension>.https_port, where <Extension> is the name of
    the installed extension folder (name comes from the receiver, at runtime; enabled=false = stopped);
  - receiver ports (porturi_imagine): web interface (80 or chosen port, plus 8080), channel stream (8001), DVB-T2 and
    DAB+ satellite relays (8889, 8890, 8898), FTP (21), SSH (22), Telnet (23) and Stream Relay port (17999 by
    default, setting config.misc.acces_streamrelay_port: the module listens to it, the receiver connects to it);
  - who is listening now: /proc/net/tcp and tcp6, state 0A, inode -> /proc/<pid>/fd
(HdsInterfeteCam). Configuration files link to modules via their folder (HdsModuleAcces.dosare_configurare:
from process command line or module script). When all installed modules have a known folder, only files
in those folders matter (old copies left behind are unused); when at least one has an unknown folder,
all files matter. With no modules installed, no files matter.

Conflicts (conflicte()), one per port, only between services requesting the port now: started extensions and access modules
that are running or chosen to start (installed and stopped modules do not cause any conflict): image a service
  requests a receiver port: the service is moved (never the receiver); acelasi_port two or more services
  request the same port: the one currently holding it remains (or the first one, the started one, when none of them hold
                 it), the others are moved; when another program holds it, all are moved; occupied the port requested
  by a service is currently held by another, known program: the service is moved. A port on which
someone unknown is listening (no process found) is not treated as "another program". New
port (port_liber): the first one after the conflicting one that no service requests, no one is listening on, and is
not a receiver port; two services moved at once receive different ports.

Change (schimba): re-analysis, immediately, then only the port digits in the httpport row from [webif] (with "+" and the
rest of the row preserved, the rest of the file byte-by-byte, written aside and replaced with os.replace); extension via
its setting (on enigma2 thread, termina_pe_principal). A moved module that is running is restarted as the module
screen restarts it (HdsModuleAcces.Operatie "reporneste"); extension takes the new port after interface restart.

On TV (starts, dupa_schimbare): at interface startup (after INTARZIERE_PORNIRE_MS, when the access module has managed to
start), after a module has been chosen, started or restarted (HdsModuleAcces) and after an installation from Extensions
(HdsExtensiiLucru), a single question: which services are fighting for which port and what is proposed, with "Change port"
(OK) and "Not now". After "Not now" (or EXIT) the same conflicts are not shown again until something changes (their fingerprint,
in FISIER_STARE). In web interface: porturi_web.py (warning row in the panel and the same change).

File does not import enigma on load: read and change functions are attempted on PC (a fake system)."""
import hashlib
import itertools
import json
import os
import posixpath
import re
import threading
import time

try:
	from Components.HdsInterfeteCam import Sistem, citeste_proces, citeste_procese, curata_nume, porturi_in_ascultare
	from Components import HdsModuleAcces as M
except ImportError:  # PC tests: module loaded from the Components folder
	from HdsInterfeteCam import Sistem, citeste_proces, citeste_procese, curata_nume, porturi_in_ascultare
	import HdsModuleAcces as M

DOSAR_CONFIG = '/etc/tuxbox/config'
FISIER_SETARI = '/etc/enigma2/settings'
FISIER_PORT_INTERFATA = '/var/run/hdswebcontrol.port'   # port the interface is currently listening on (HdsWebControl)
DOSAR_EXTENSII = '/usr/lib/enigma2/python/Plugins/Extensions'
EXTENSII_MAXIM = 300
_NUME_EXTENSIE = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
FISIER_STARE = '/etc/enigma2/hds-porturi.json'           # fingerprint of conflicts postponed with "Not now"

ADANCIME = 2            # subfolders of DOSAR_CONFIG: two levels
FISIERE_MAXIM = 200
SETARI_MAXIM = 2 * 1024 * 1024
MEMORARE = 15.0         # seconds an analysis is used without a new one (web)

INTARZIERE_PORNIRE_MS = 60000     # after interface startup: access module has started and opened its ports
INTARZIERE_SCHIMBARE_MS = 15000   # after a module has started or something was installed
ACELASI_DUPA_REPARARE_S = 120     # same conflicts, immediately after a change made from here: do not ask again

# settings read (key from settings, factory value)
SETARE_INTERFATA_ACTIVA = ('config.plugins.hdswebcontrol.activ', 'true')
SETARE_INTERFATA_PORT = ('config.plugins.hdswebcontrol.port', '80')
SETARE_RELEU_PORT = ('config.misc.acces_streamrelay_port', '17999')
# of an extension (%s = its folder); port without a known value (neither live nor in settings) is not counted
SETARE_EXTENSIE_PORNITA = ('config.%s.enabled', 'true')
SETARE_EXTENSIE_PORT = ('config.%s.port', '')
SETARE_EXTENSIE_HTTPS = ('config.%s.https_enabled', 'false')
SETARE_EXTENSIE_HTTPS_PORT = ('config.%s.https_port', '')
PORT_INTERFATA_REZERVA = 8080     # old interface address (redirects to 80) and its location when 80 is occupied


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


TEXT_INTERFATA = N_("interfața web a receptorului")
TEXT_RELEU = N_("Stream Relay")
# fixed receiver ports and their usage (searched in image: vsftpd, dropbear and inetd from layer,
# Hds/DabT2/server8001.py, Hds/DabT2/profil.py)
PORTURI_FIXE = (
	(21, N_("FTP")),
	(22, N_("SSH")),
	(23, N_("Telnet")),
	(8001, N_("fluxul canalelor")),
	(8889, N_("DVB-T2 din satelit")),
	(8890, N_("DVB-T2 din satelit")),
	(8898, N_("DAB+ din satelit")),
)

TITLU = N_("Porturi în conflict")
BUTON_SCHIMBA = N_("Schimbă portul")
BUTON_NU_ACUM = N_("Nu acum")
TEXT_ACELASI = N_("Portul %(port)d e cerut de mai multe servicii: %(nume)s.")
TEXT_TINE = N_("Acum îl ține %s.")
TEXT_OCUPAT = N_("%(nume)s cere portul %(port)d, dar acum îl ține %(alt)s.")
TEXT_IMAGINE = N_("%(nume)s cere portul %(port)d, pe care receptorul îl folosește pentru %(ce)s.")
TEXT_PROPUNERE = N_("Propunere: %s.")
TEXT_MUTARE = N_("%(nume)s trece pe portul %(port)d")
TEXT_MUTAT = N_("%(nume)s e acum pe portul %(port)d.")
TEXT_REPORNESTE = N_("%s repornește acum.")
TEXT_LA_PORNIRE = N_("%s ia portul nou la următoarea pornire.")
TEXT_DUPA_INTERFATA = N_("%s ia portul nou după repornirea interfeței.")
TEXT_NU_S_A_PUTUT = N_("Portul lui %(nume)s nu s-a putut schimba: %(motiv)s.")
MOTIV_SCHIMBAT = N_("fișierul s-a schimbat între timp")
MOTIV_SCRIERE = N_("fișierul nu se poate scrie")
MOTIV_FARA_PORT = N_("nu mai e niciun port liber")
TEXT_FARA_CONFLICTE = N_("Nu mai e niciun conflict de porturi.")


def _jurnal(text):
	print("[HdsPorturi] %s" % text)


# ---------------------------------------------------------------- settings

def citeste_setari(sistem, cale=FISIER_SETARI):
	"""{key: value} from settings (only config.x=y rows). Missing file -> {}."""
	try:
		text = sistem.citeste(cale, SETARI_MAXIM)
	except (OSError, IOError):
		return {}
	rez = {}
	for rand in text.splitlines():
		if rand.startswith('config.') and '=' in rand:
			cheie, valoare = rand.split('=', 1)
			rez[cheie.strip()] = valoare.strip()
	return rez


def _din_config(config_, cheie):
	"""live value from enigma2 config object (config.a.b.value), as text; None when setting does not exist"""
	if config_ is None:
		return None
	o = config_
	try:
		for parte in cheie.split('.')[1:]:
			o = getattr(o, parte)
		v = o.value
	except Exception:
		return None
	if isinstance(v, bool):
		return 'true' if v else 'false'
	return str(v)


def setare(setari, setarea, config_=None):
	"""Value of a setting (key, factory value): live one from config, then from settings, then factory
	(settings does not hold factory values)."""
	cheie, implicit = setarea
	v = _din_config(config_, cheie)
	if v is None:
		v = setari.get(cheie)
	return implicit if v in (None, '') else v


def _numar(text, implicit=None):
	try:
		n = int(str(text).strip())
	except (TypeError, ValueError):
		return implicit
	return n if 0 < n < 65536 else implicit


def _da(text):
	return str(text).strip().lower() in ('true', '1', 'yes', 'da', 'on')


def port_interfata_acum(sistem):
	try:
		return _numar(sistem.citeste(FISIER_PORT_INTERFATA, 64))
	except (OSError, IOError):
		return None


def porturi_imagine(setari, interfata_acum=None, config_=None):
	"""{port: text (msgid)} ports used by the receiver itself."""
	rez = dict(PORTURI_FIXE)
	if _da(setare(setari, SETARE_INTERFATA_ACTIVA, config_)) or interfata_acum:
		web = _numar(setare(setari, SETARE_INTERFATA_PORT, config_), 80)
		rez[web] = TEXT_INTERFATA
		rez[PORT_INTERFATA_REZERVA] = TEXT_INTERFATA
		if interfata_acum:
			rez[interfata_acum] = TEXT_INTERFATA
	releu = _numar(setare(setari, SETARE_RELEU_PORT, config_), 17999)
	rez.setdefault(releu, TEXT_RELEU)
	return rez


# ---------------------------------------------------------------- services and required ports

def module_instalate(sistem):
	"""[{'type', 'suffix', 'folder' (no trailing /, '' = unknown), 'pids', 'chosen'}] for each installed access module; 'chosen'
	= the one selected to start (link /etc/init.d/<type> points to it), even if not currently running."""
	stari = M.feluri_de_aratat(sistem)
	pids = {}
	alese = set()
	for st in stari:
		for e in st.emulatoare:
			pids[(st.fel, e.sufix)] = list(e.pids)
			if e.ales:
				alese.add((st.fel, e.sufix))
	rez = []
	for d in M.dosare_configurare(sistem, stari):
		rez.append({'fel': d['fel'], 'sufix': d['sufix'], 'dosar': (d.get('dosar') or '').rstrip('/'),
			'pids': pids.get((d['fel'], d['sufix']), []), 'ales': (d['fel'], d['sufix']) in alese})
	return rez


def fisiere_configurare(sistem, dosar=DOSAR_CONFIG, adancime=ADANCIME):
	""".conf paths in `dosar` and its subfolders (at most `adancime` levels), sorted. No links (neither to
	files nor to folders: the same configuration is not counted twice), no hidden folders and files (copies
	made when updating a module)."""
	rez = []

	def din(d, nivel):
		try:
			nume = sorted(os.listdir(sistem.cale(d)))
		except OSError:
			return
		for n in nume:
			if len(rez) >= FISIERE_MAXIM:
				return
			if n.startswith('.'):
				continue
			c = posixpath.join(d, n)
			real = sistem.cale(c)
			if os.path.islink(real):
				continue
			if os.path.isdir(real):
				if nivel < adancime:
					din(c, nivel + 1)
			elif n.endswith('.conf') and os.path.isfile(real):
				rez.append(c)

	din(dosar.rstrip('/') or '/', 0)
	return rez


def _proces(sistem, pid):
	"""(comm, exe, configuration folder from command line or None) of a process; (None, None, None) if exited"""
	baza = '/proc/%d' % pid
	try:
		comm = sistem.citeste(baza + '/comm', 256).strip()
		exe = sistem.legatura(baza + '/exe')
	except (OSError, IOError, ValueError):
		return None, None, None
	if exe.endswith(' (deleted)'):
		exe = exe[:-len(' (deleted)')]
	try:
		dosar = M.dosar_configurare_web(sistem.citeste(baza + '/cmdline', 8192).split('\0')[1:])
	except (OSError, IOError, ValueError):
		dosar = None
	return comm, exe, dosar


def _radacina(sufix):
	return re.split(r'[-_.]', sufix or '')[0]


def servicii_module(sistem, module, fisiere=None):
	"""Services from access module configurations: [{'id', 'type': 'module', 'name', 'port', 'protocol', 'path',
	'folder', 'modules': [(type, suffix)], 'pids', 'running', 'chosen'}], one per file. `module` comes from module_instalate."""
	if not module:
		return []
	if fisiere is None:
		fisiere = fisiere_configurare(sistem)
	porturi = {}
	for c in fisiere:
		p = M._port_web_configurare(sistem, c)
		if p:
			porturi[c] = p
	revendicate = {}
	for m in module:
		if not m['dosar']:
			continue
		in_dosar = [c for c in sorted(porturi) if posixpath.dirname(c) == m['dosar']]
		if not in_dosar:
			continue
		cautate = []
		for pid in m['pids']:
			comm, exe, _d = _proces(sistem, pid)
			if comm is not None:
				cautate.extend(M.nume_configurari_web(comm, exe))
		cautate.extend([m['sufix'] + '.conf', _radacina(m['sufix']) + '.conf'])
		ales = None
		for n in cautate:
			for c in in_dosar:
				if posixpath.basename(c) == n:
					ales = c
					break
			if ales:
				break
		if ales is None and len(in_dosar) == 1:
			ales = in_dosar[0]
		if ales is not None:
			revendicate.setdefault(ales, []).append(m)
	if all(m['dosar'] for m in module):
		alese = sorted(revendicate)
	else:
		alese = sorted(porturi)
	# a file not claimed by any module can belong to a module with an unknown folder: it counts (is "chosen") as long
	# as such a module is running or chosen
	nestiut_activ = any(m.get('ales') or m['pids'] for m in module if not m['dosar'])
	rez = []
	for c in alese:
		ale = revendicate.get(c, [])
		dosar = posixpath.dirname(c)
		if ale:
			nume = ', '.join(sorted(set(m['sufix'] for m in ale)))
		elif dosar.rstrip('/') != DOSAR_CONFIG:
			nume = posixpath.basename(dosar)
		else:
			nume = posixpath.basename(c)[:-len('.conf')]
		pids = sorted(set(p for m in ale for p in m['pids']))
		rez.append({'id': 'fisier:' + c, 'fel': 'modul', 'nume': curata_nume(nume), 'port': porturi[c]['port'],
			'protocol': porturi[c]['protocol'], 'cale': c, 'dosar': dosar,
			'module': [(m['fel'], m['sufix']) for m in ale], 'pids': pids, 'ruleaza': bool(pids),
			'ales': any(m.get('ales') for m in ale) if ale else nestiut_activ})
	# two services with the same name (unclaimed files with the same name): distinguished by path
	numar = {}
	for s in rez:
		numar[s['nume']] = numar.get(s['nume'], 0) + 1
	for s in rez:
		if numar[s['nume']] > 1:
			s['nume'] = curata_nume('%s (%s)' % (s['nume'], s['cale'][len(DOSAR_CONFIG) + 1:]))
	return rez


def servicii_extensii(sistem, setari, config_=None):
	"""Web interfaces of installed extensions that keep their port in their top-level settings (config.<Extension>.port and,
	with https_enabled, config.<Extension>.https_port; <Extension> = name of the extension folder, from the receiver). Runs
	in process enigma2 (pid_propriu). Without a known port value (neither live nor in settings) it is not counted."""
	try:
		nume = sorted(os.listdir(sistem.cale(DOSAR_EXTENSII)))[:EXTENSII_MAXIM]
	except OSError:
		return []
	rez = []
	for d in nume:
		if not _NUME_EXTENSIE.match(d) or not os.path.isdir(sistem.cale(posixpath.join(DOSAR_EXTENSII, d))):
			continue
		if not _da(setare(setari, _a(SETARE_EXTENSIE_PORNITA, d), config_)):
			continue
		felurile = [('port', 'http', d)]
		if _da(setare(setari, _a(SETARE_EXTENSIE_HTTPS, d), config_)):
			felurile.append(('https_port', 'https', '%s (HTTPS)' % d))
		for cheie, protocol, nume_aratat in felurile:
			port = _numar(setare(setari, _a(SETARE_EXTENSIE_PORT if cheie == 'port' else SETARE_EXTENSIE_HTTPS_PORT,
				d), config_))
			if port:
				rez.append({'id': 'extensie:%s:%s' % (d, cheie), 'fel': 'extensie', 'extensie': d, 'cheie': cheie,
					'nume': curata_nume(nume_aratat), 'port': port, 'protocol': protocol, 'cale': '', 'module': [],
					'pids': [sistem.pid_propriu], 'ruleaza': True})
	return rez


def _a(setarea, extensie):
	return (setarea[0] % extensie, setarea[1])

# ---------------------------------------------------------------- cine asculta

def cine_asculta(sistem, ordine=None, dorite=None, pids_intai=()):
	"""{port: [pid, ...]} for TCP ports on which someone is currently listening ([] = process not found, or port is not among
	the `dorite` ones), with the own process (enigma2) included: it holds the web interface, channel stream, and extension web
	servers. Processes `pids_intai` (enigma2 and modules) are read first; all processes from /proc are read only when a desired
	port on which someone is listening remains without a process (this way, without conflicts, a few processes are read)."""
	ascultare = porturi_in_ascultare(sistem, ordine)
	rez = dict((port, set()) for (_adresa, port) in ascultare.values())
	cautate = set(rez) if dorite is None else set(rez) & set(dorite)

	def adauga(pid, p):
		for i in p.socketuri:
			if i in ascultare and ascultare[i][1] in cautate:
				rez[ascultare[i][1]].add(pid)
	if cautate:
		vazute = set()
		for pid in sorted(set(pids_intai)):
			p = citeste_proces(sistem, pid)
			if p is not None:
				adauga(pid, p)
				vazute.add(pid)
		if any(not rez[port] for port in cautate):
			for pid, p in citeste_procese(sistem).items():
				if pid not in vazute:
					adauga(pid, p)
	return dict((port, sorted(pids)) for port, pids in rez.items())

def _al_serviciului(sistem, s, pid, servicii=None):
	"""is process `pid` the service `s`? (a module pid; otherwise the folder from the process command line is the file
	folder, or the process has no folder and its name gives the file name; this is how a module whose process was not
	found by the module screen is recognized)"""
	# `servicii`: all services; when several module configs share the process directory (e.g. third-party packages
	# that keep every config flat in one folder), the config name must match the process name as well.
	if pid in s['pids']:
		return True
	if s['fel'] != 'modul':
		return False
	comm, exe, dosar = _proces(sistem, pid)
	if comm is None:
		return False
	nume_bun = posixpath.basename(s['cale']) in M.nume_configurari_web(comm, exe)
	if dosar is not None:
		if dosar.rstrip('/') != s['dosar']:
			return False
		# Several configs in the same directory: the directory alone cannot tell which one this process reads.
		vecini = [x for x in (servicii or ()) if x['fel'] == 'modul' and x['dosar'] == s['dosar']]
		return nume_bun or len(vecini) <= 1
	return nume_bun


def detinator(sistem, port, pids, servicii, rezervate, interfata_acum=None):
	"""Who holds the port: {'key' (stable, for fingerprint), 'name' (to show), 'service' (id or None),
	'image' (msgid or None)}; None when no process was found."""
	if not pids:
		return None
	propriu = sistem.pid_propriu in pids
	straine = [p for p in pids if p != sistem.pid_propriu]
	# Exact pid ownership first (a running module), then the directory/name heuristics, so a stopped module whose
	# config sits in the same directory is never reported as the holder of a running module's port.
	module = [s for s in servicii if s['fel'] != 'extensie']
	for s in [x for x in module if set(x['pids']) & set(straine)] + module:
		if any(_al_serviciului(sistem, s, p, servicii) for p in straine):
			return {'cheie': s['id'], 'nume': s['nume'], 'serviciu': s['id'], 'imagine': None}
	if propriu:
		# our interface and extensions have the same process: the port the interface is currently listening on (written by it) is its own
		if port == interfata_acum:
			return {'cheie': 'imagine:%d' % port, 'nume': _t(TEXT_INTERFATA), 'serviciu': None, 'imagine': TEXT_INTERFATA}
		for s in servicii:
			if s['fel'] == 'extensie' and s['port'] == port:
				return {'cheie': s['id'], 'nume': s['nume'], 'serviciu': s['id'], 'imagine': None}
		if port in rezervate:
			return {'cheie': 'imagine:%d' % port, 'nume': _t(rezervate[port]), 'serviciu': None,
				'imagine': rezervate[port]}
	pid = [p for p in pids if p != sistem.pid_propriu][:1] or [sistem.pid_propriu]
	comm, exe, _d = _proces(sistem, pid[0])
	if comm is None:
		return None
	nume = curata_nume(comm or posixpath.basename(exe or ''))
	if not nume:
		return None
	return {'cheie': 'proces:' + nume, 'nume': nume, 'serviciu': None, 'imagine': rezervate.get(port)}


def activ(s):
	"""Service requests the port now: an extension (started, otherwise not a service), a module that is running or one chosen to
	start (which might not have been able to start, precisely because of the port)."""
	return s['fel'] != 'modul' or bool(s.get('ruleaza')) or bool(s.get('ales'))


def conflicte(sistem, servicii, ascultare, rezervate, interfata_acum=None):
	"""[{'port', 'type' (image|acelasi_port|occupied), 'services': [id], 'holds': owner or None, 'what':
	msgid (for image), 'de_mutat': [id]}], by port. An access module counts only when it is running or chosen to start (active()):
	installed and stopped modules do not cause a conflict (usually only one runs at a time, and those remaining on the
	factory port, 8888, do not fight with anyone); when one is chosen or started, the analysis is performed again."""
	pe_port = {}
	for s in servicii:
		if activ(s):
			pe_port.setdefault(s['port'], []).append(s)
	rez = []
	for port in sorted(pe_port):
		ss = sorted(pe_port[port], key=lambda s: (not s['ruleaza'], s['fel'] != 'modul', s['nume'].lower(), s['id']))
		tine = detinator(sistem, port, ascultare.get(port, []), servicii, rezervate, interfata_acum)
		ids = [s['id'] for s in ss]
		al_cui = tine['serviciu'] if tine and tine['serviciu'] in ids else None
		if port in rezervate:
			tip, de_mutat = 'imagine', ids
		elif len(ss) > 1:
			tip = 'acelasi_port'
			if al_cui:
				de_mutat = [i for i in ids if i != al_cui]
			elif tine is not None:
				de_mutat = ids          # held by another program or service: neither can take it
			else:
				de_mutat = ids[1:]
		elif tine is not None and al_cui is None:
			tip, de_mutat = 'ocupat', ids
		else:
			continue
		rez.append({'port': port, 'tip': tip, 'servicii': ids, 'tine': tine, 'ce': rezervate.get(port),
			'de_mutat': de_mutat})
	return rez


def port_liber(de_la, folosite):
	"""first port after `de_la` that is not in `folosite`; after 65535 it searches from 1025; None if there is none"""
	for p in itertools.chain(range(de_la + 1, 65536), range(1025, de_la)):
		if p not in folosite:
			return p
	return None


def plan(conflicte_, servicii, ascultare, rezervate):
	"""[{'id', 'name', 'from', 'to'}]: where each service to be moved goes; different ports for each."""
	folosite = set(ascultare) | set(rezervate) | set(s['port'] for s in servicii)
	dupa_id = dict((s['id'], s) for s in servicii)
	rez = []
	for c in conflicte_:
		for i in c['de_mutat']:
			nou = port_liber(c['port'], folosite)
			if nou is None:
				continue
			folosite.add(nou)
			rez.append({'id': i, 'nume': dupa_id[i]['nume'], 'de': c['port'], 'la': nou})
	return rez


def amprenta(conflicte_):
	"""Conflict sign, from fields that do not change between startups (no pids); '' = none. Who holds the port enters
	only when from outside the conflict: among services of the same conflict, the one started first holds it,
	and this does not change the conflict (after "Not now" it does not ask again at every module change)."""
	if not conflicte_:
		return ''
	parti = []
	for c in conflicte_:
		tine = c['tine'] or {}
		din_afara = tine.get('serviciu') not in c['servicii']
		parti.append('%s|%d|%s|%s' % (c['tip'], c['port'], ','.join(sorted(c['servicii'])),
			tine.get('cheie', '') if din_afara else ''))
	return hashlib.sha1('\n'.join(sorted(parti)).encode('utf-8')).hexdigest()[:20]


# ---------------------------------------------------------------- full analysis

def analiza(sistem=None, config_=None, ordine=None, module=None):
	"""Everything, read now (a few small files and /proc; on a separate thread on the receiver):
	{'services', 'conflicts', 'plan', 'fingerprint', 'reserved', 'listening'}."""
	sistem = sistem or M.SistemAcces()
	setari = citeste_setari(sistem)
	acum = port_interfata_acum(sistem)
	rezervate = porturi_imagine(setari, acum, config_)
	if module is None:
		module = module_instalate(sistem)
	servicii = servicii_module(sistem, module) + servicii_extensii(sistem, setari, config_)
	ascultare = cine_asculta(sistem, ordine, dorite=set(s['port'] for s in servicii),
		pids_intai=[sistem.pid_propriu] + [p for s in servicii for p in s['pids']])
	c = conflicte(sistem, servicii, ascultare, rezervate, acum)
	return {'servicii': servicii, 'conflicte': c, 'plan': plan(c, servicii, ascultare, rezervate),
		'amprenta': amprenta(c), 'rezervate': rezervate, 'ascultare': ascultare}


def _lista_nume(ids, dupa_id):
	return ', '.join(dupa_id[i]['nume'] for i in ids if i in dupa_id)


def texte_conflict(c, servicii):
	"""Conflict phrase, translated."""
	dupa_id = dict((s['id'], s) for s in servicii)
	tine = c['tine']
	if c['tip'] == 'imagine':
		return _t(TEXT_IMAGINE) % {'nume': _lista_nume(c['servicii'], dupa_id), 'port': c['port'], 'ce': _t(c['ce'])}
	if c['tip'] == 'acelasi_port':
		text = _t(TEXT_ACELASI) % {'port': c['port'], 'nume': _lista_nume(c['servicii'], dupa_id)}
		if tine is not None:
			text += ' ' + _t(TEXT_TINE) % tine['nume']
		return text
	return _t(TEXT_OCUPAT) % {'nume': _lista_nume(c['servicii'], dupa_id), 'port': c['port'], 'alt': tine['nume']}


def text_propunere(mutari):
	if not mutari:
		return ''
	return _t(TEXT_PROPUNERE) % '; '.join(_t(TEXT_MUTARE) % {'nume': m['nume'], 'port': m['la']} for m in mutari)


def pentru_om(a):
	"""Conflicts as text to show: [{'port', 'text', 'proposal'}]."""
	rez = []
	for c in a['conflicte']:
		mutari = [m for m in a['plan'] if m['de'] == c['port']]
		rez.append({'port': c['port'], 'tip': c['tip'], 'text': texte_conflict(c, a['servicii']),
			'propunere': text_propunere(mutari)})
	return rez


# ---------------------------------------------------------------- port change

_RAND_PORT = re.compile(br'^([ \t]*httpport[ \t]*=[ \t]*\+?)([0-9]{1,5})', re.I)


def port_in_octeti(date, port_vechi, port_nou):
	"""Content of a configuration (bytes) with the port from httpport in [webif] changed: only digits, "+", spaces, the rest of the
	line and the rest of the file remain byte by byte. ValueError if the current port is not `port_vechi`, if the line does not
	have the simple form, or if the result does not yield the new port with the same protocol."""
	vechi = M.port_web_din_randuri(date.splitlines(True))
	if not vechi or vechi['port'] != port_vechi:
		raise ValueError('schimbat')
	randuri = date.splitlines(True)
	sectiune = b''
	ultimul = None
	for i, rand in enumerate(randuri):
		r = rand.split(b'#', 1)[0].split(b';', 1)[0].strip()
		if r.startswith(b'[') and r.endswith(b']'):
			sectiune = r[1:-1].strip().lower()
		elif sectiune == b'webif' and re.match(br'^httpport\s*=', r, re.I):
			ultimul = i
	# OSW2012A: the module uses the LAST httpport of [webif] (port_web_din_randuri reads it the same way)
	if ultimul is not None:
		rand = randuri[ultimul]
		m = _RAND_PORT.match(rand)
		if not m or int(m.group(2)) != port_vechi:
			raise ValueError('forma')
		randuri[ultimul] = rand[:m.start(2)] + str(int(port_nou)).encode('ascii') + rand[m.end(2):]
	nou = b''.join(randuri)
	verificat = M.port_web_din_randuri(nou.splitlines(True))
	if not verificat or verificat['port'] != port_nou or verificat['protocol'] != vechi['protocol']:
		raise ValueError('verificare')
	return nou


def schimba_port_fisier(sistem, cale, port_vechi, port_nou):
	"""Write the new port in the `cale` configuration: new file alongside (same permissions and owner), emptied on
	disk, put with os.replace. ValueError('changed'|'format'|'verification'|'link'|'large') or OSError."""
	c = sistem.cale(cale)
	if os.path.islink(c):
		raise ValueError('legatura')
	if os.path.getsize(c) > M.CONFIG_WEB_MAXIM:
		raise ValueError('mare')
	with open(c, 'rb') as f:
		date = f.read(M.CONFIG_WEB_MAXIM + 1)
	nou = port_in_octeti(date, port_vechi, port_nou)
	st = os.stat(c)
	temporar = c + '.hds-port'
	try:
		with open(temporar, 'wb') as f:
			f.write(nou)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(temporar, st.st_mode & 0o7777)
		if hasattr(os, 'chown'):
			try:
				os.chown(temporar, st.st_uid, st.st_gid)
			except OSError:
				pass
		os.replace(temporar, c)
	except Exception:
		try:
			os.remove(temporar)
		except OSError:
			pass
		raise


def seteaza_extensie(extensie, cheie, port, config_, configfile_):
	"""On enigma2 thread: config.<extension>.<key> = port, saved. When extension is not loaded yet (just installed),
	value is put among saved settings (enigma2 rewrites settings from memory: a direct write would be lost)."""
	if not _NUME_EXTENSIE.match(extensie or '') or cheie not in ('port', 'https_port'):
		raise ValueError(extensie)
	element = None
	try:
		element = getattr(getattr(config_, extensie), cheie)
	except Exception:
		element = None
	if element is not None:
		element.value = int(port)
		element.save()
	else:
		config_.content.stored_values.setdefault(extensie, {})[cheie] = str(int(port))
	configfile_.save()


def schimba(sistem=None, port=None, config_=None, ocupat=None, ordine=None, module=None):
	"""On a separate thread: re-analysis, plan (only the conflict on `port`, otherwise all) and writing the
	configurations. What needs to be done on the enigma2 thread (setting an extension, restarting modules) is returned in
	'extensions' and 'de_repornit' (termina_pe_principal). `ocupat()` says if a module command is currently running
	(HdsModuleAcces.in_curs). -> {'ok', 'message', 'moved': [...], 'extensions': [(extension, key, port)], 'de_repornit': [(type,
	suffix)], 'fingerprint'}"""
	sistem = sistem or M.SistemAcces()
	a = analiza(sistem, config_, ordine, module)
	mutari = [m for m in a['plan'] if port is None or m['de'] == port]
	dupa_id = dict((s['id'], s) for s in a['servicii'])
	rez = {'ok': True, 'mesaj': '', 'mutate': [], 'extensii': [], 'de_repornit': [], 'amprenta': a['amprenta']}
	if not mutari:
		fara_port = [i for c in a['conflicte'] if port is None or c['port'] == port for i in c['de_mutat']]
		if fara_port:
			rez['ok'] = False
			rez['mesaj'] = ' '.join(_t(TEXT_NU_S_A_PUTUT) % {'nume': dupa_id[i]['nume'], 'motiv': _t(MOTIV_FARA_PORT)}
				for i in fara_port)
		else:
			rez['mesaj'] = _t(TEXT_FARA_CONFLICTE)
		return rez
	texte = []
	ocupat_acum = bool(ocupat and ocupat())
	for m in mutari:
		s = dupa_id[m['id']]
		if s['fel'] == 'extensie':
			rez['extensii'].append((s['extensie'], s['cheie'], m['la']))
			rez['mutate'].append(m)
			texte.append(_t(TEXT_MUTAT) % {'nume': s['nume'], 'port': m['la']})
			texte.append(_t(TEXT_DUPA_INTERFATA) % s['extensie'])
			continue
		try:
			schimba_port_fisier(sistem, s['cale'], m['de'], m['la'])
		except ValueError as e:
			_jurnal('%s: portul nu s-a schimbat (%s)' % (s['cale'], e))
			rez['ok'] = False
			texte.append(_t(TEXT_NU_S_A_PUTUT) % {'nume': s['nume'], 'motiv': _t(MOTIV_SCHIMBAT)})
			continue
		except (OSError, IOError) as e:
			_jurnal('%s: portul nu s-a scris (%s)' % (s['cale'], e.__class__.__name__))
			rez['ok'] = False
			texte.append(_t(TEXT_NU_S_A_PUTUT) % {'nume': s['nume'], 'motiv': _t(MOTIV_SCRIERE)})
			continue
		_jurnal('%s: portul %d -> %d' % (s['cale'], m['de'], m['la']))
		rez['mutate'].append(m)
		texte.append(_t(TEXT_MUTAT) % {'nume': s['nume'], 'port': m['la']})
		if s['ruleaza'] and s['module'] and not ocupat_acum:
			for fel_sufix in s['module']:
				if fel_sufix not in rez['de_repornit']:
					rez['de_repornit'].append(fel_sufix)
			texte.append(_t(TEXT_REPORNESTE) % s['nume'])
		else:
			texte.append(_t(TEXT_LA_PORNIRE) % s['nume'])
	rez['mesaj'] = ' '.join(texte)
	return rez


# ---------------------------------------------------------------- postponing ("Not now")

def citeste_amanat(sistem=None):
	sistem = sistem or Sistem()
	try:
		d = json.loads(sistem.citeste(FISIER_STARE, 4096))
	except (OSError, IOError, ValueError):
		return ''
	return d.get('amanat', '') if isinstance(d, dict) else ''


def scrie_amanat(sistem=None, valoare=''):
	"""Remember fingerprint of postponed conflicts; '' deletes file (nothing postponed)."""
	sistem = sistem or Sistem()
	c = sistem.cale(FISIER_STARE)
	try:
		if not valoare:
			if os.path.exists(c):
				os.remove(c)
			return True
		with open(c + '.nou', 'w') as f:
			json.dump({'amanat': valoare}, f)
		os.replace(c + '.nou', c)
		return True
	except (OSError, IOError) as e:
		_jurnal('starea: %s' % e.__class__.__name__)
		return False


def de_aratat(a, amanat):
	"""Ask the user? Only when there are conflicts, something to propose, and they haven't postponed these specific ones."""
	return bool(a['conflicte'] and a['plan'] and a['amprenta'] != amanat)


# ---------------------------------------------------------------- on the receiver: the separate thread and the enigma2 thread

def _pe_principal(functie):
	from twisted.internet import reactor
	reactor.callFromThread(functie)


def pe_fir(lucru, la_final):
	"""work() on a separate thread; la_final(result) on the enigma2 thread. Exceptions remain in the log (result None)."""
	from Tools.HdsFirFundal import FirFundal
	def fir():
		try:
			os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
		except (AttributeError, OSError):
			pass
		try:
			r = lucru()
		except Exception as e:
			_jurnal('eroare pe fir: %s: %s' % (e.__class__.__name__, e))
			r = None
		_pe_principal(lambda: la_final(r))
	t = FirFundal(target=fir, name="hds-porturi")
	t.start()


def _config():
	try:
		from Components.config import config, configfile
		return config, configfile
	except ImportError:
		return None, None


def termina_pe_principal(rezultat, la_final=None, operatie=None):
	"""On the enigma2 thread, after change(): setting the moved extensions and restarting the moved modules that are running, one
	after
	another. `operatie` (probes) replaces HdsModuleAcces.Operation."""
	if rezultat and rezultat.get('extensii'):
		config_, configfile_ = _config()
		for extensie, cheie, port in rezultat['extensii']:
			try:
				seteaza_extensie(extensie, cheie, port, config_, configfile_)
			except Exception as e:
				_jurnal('setarea extensiei %s: %s' % (extensie, e.__class__.__name__))
	if rezultat and rezultat.get('mutate'):
		_STARE['reparat'] = (time.time(), set(m['id'] for m in rezultat['mutate']))
	ramase = list((rezultat or {}).get('de_repornit') or [])
	Operatie = operatie or M.Operatie

	def urmatorul(*_a):
		if not ramase:
			if la_final is not None:
				la_final()
			return
		fel, sufix = ramase.pop(0)
		try:
			o = Operatie('reporneste', fel=fel, sufix=sufix, la_final=urmatorul)
			o.porneste()
		except Exception as e:
			_jurnal('repornirea %s: %s' % (sufix, e.__class__.__name__))
			urmatorul()
	urmatorul()


_STARE = {'sesiune': None, 'ceas': None, 'lucru': False, 'intrebare': None, 'reparat': None, 'web': None,
	'web_la': 0.0, 'web_lucru': False}
_lacat = threading.Lock()


def porneste(session):
	"""From mytest.py, after session creation: first check after INTARZIERE_PORNIRE_MS."""
	_STARE['sesiune'] = session
	_programeaza(INTARZIERE_PORNIRE_MS)


def dupa_schimbare():
	"""A module started or something was installed (HdsModuleAcces, HdsExtensiiLucru): a check shortly after. Without
	session (probes, other image) it does nothing."""
	uita_analiza_web()
	if _STARE['sesiune'] is not None:
		_programeaza(INTARZIERE_SCHIMBARE_MS)


def _programeaza(ms):
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _STARE['ceas'] is None:
		_STARE['ceas'] = eTimer()
		_STARE['ceas'].callback.append(_verifica)
	_STARE['ceas'].start(ms, True)


_SISTEM = [None]   # probes put a fake system here; on receiver, HdsModuleAcces.SistemAcces()


def _sistem():
	return _SISTEM[0] or M.SistemAcces()


def _analiza_vie():
	config_, _cf = _config()
	return analiza(sistem=_sistem(), config_=config_)


def _verifica():
	if _STARE['lucru'] or M.in_curs():
		_programeaza(INTARZIERE_SCHIMBARE_MS)
		return
	_STARE['lucru'] = True
	generatie = M.generatie()

	def lucru():
		return _analiza_vie(), citeste_amanat(_sistem())

	def gata(date):
		_STARE['lucru'] = False
		if generatie != M.generatie() or M.in_curs():
			_programeaza(INTARZIERE_SCHIMBARE_MS)
			return
		if date is not None:
			a, amanat = date
			_tine_minte_web(a)
			_arata(a, amanat)
	try:
		pe_fir(lucru, gata)
	except Exception as eroare:
		_STARE['lucru'] = False
		_jurnal('citirea porturilor nu a pornit: %s; se reincearca' % type(eroare).__name__)
		_programeaza(INTARZIERE_SCHIMBARE_MS)


def _arata(a, amanat=None):
	sistem = _sistem()
	if amanat is None:
		amanat = citeste_amanat(sistem)
	if not a['conflicte']:
		if amanat:
			scrie_amanat(sistem, '')
		return
	if not de_aratat(a, amanat):
		return
	reparat = _STARE['reparat']
	if reparat and time.time() - reparat[0] < ACELASI_DUPA_REPARARE_S and \
			set(i for c in a['conflicte'] for i in c['de_mutat']) & reparat[1]:
		# just now I moved these services and the conflict remained: we don't ask in a loop
		_jurnal('conflictul ramane dupa schimbare: nu intreb din nou acum')
		return
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
	except ImportError:
		return
	# a prompt already in queue (not appeared) is replaced; one open on screen remains
	in_coada = [n for n in Notifications.notifications if n[0] is _raspuns]
	if _STARE['intrebare'] is not None and not in_coada:
		return
	for n in in_coada:
		try:
			Notifications.notifications.remove(n)
		except ValueError:
			pass
	texte = pentru_om(a)
	text = '\n'.join(t['text'] for t in texte) + '\n' + text_propunere(a['plan'])
	_STARE['intrebare'] = a['amprenta']
	Notifications.AddNotificationWithCallback(_raspuns, MessageBox, text, type=MessageBox.TYPE_YESNO,
		list=[(_t(BUTON_SCHIMBA), True), (_t(BUTON_NU_ACUM), False)], titlu=_t(TITLU))
	_jurnal('conflicte de porturi: %s' % ', '.join('%s %d' % (c['tip'], c['port']) for c in a['conflicte']))


def _raspuns(da=None):
	amprenta_ = _STARE['intrebare']
	_STARE['intrebare'] = None
	if not da:
		# "Not now" or EXIT: same conflicts are not shown again until something changes
		if amprenta_:
			scrie_amanat(_sistem(), amprenta_)
		return
	scrie_amanat(_sistem(), '')

	def gata(r):
		if r is None:
			return
		uita_analiza_web()    # analysis kept for web is no longer true
		termina_pe_principal(r)
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(r['mesaj'], MessageBox.TYPE_INFO if r['ok'] else MessageBox.TYPE_WARNING, 15,
				'HdsPorturi', titlu=_t(TITLU))
		except Exception as e:
			_jurnal('mesajul: %s' % e.__class__.__name__)
	pe_fir(schimba_viu, gata)


def schimba_viu(port=None):
	"""change() on receiver, with live settings (on a separate thread; TV and web)."""
	config_, _cf = _config()
	return schimba(sistem=_sistem(), port=port, config_=config_, ocupat=M.in_curs)


# ---------------------------------------------------------------- for the web interface (porturi_web.py)

def _tine_minte_web(a):
	with _lacat:
		_STARE['web'] = a
		_STARE['web_la'] = time.time()


def analiza_web(reincarca=False):
	"""On web request thread (not enigma2 thread): analysis kept at most MEMORARE seconds, otherwise a new one."""
	with _lacat:
		a = _STARE['web']
		if a is not None and not reincarca and time.time() - _STARE['web_la'] < MEMORARE:
			return a
	a = _analiza_vie()
	_tine_minte_web(a)
	return a


def uita_analiza_web():
	with _lacat:
		_STARE['web'] = None
