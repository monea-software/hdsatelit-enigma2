# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Access modules placed as scripts in /usr/camscript appear in Conditional Access like any module (0.7.7). Only in HDSatelit
image.

That convention is used by module managers in Extensions and module packages made for them: a /usr/camscript/<id>.sh
script that knows words cam_up (start), cam_down (stop) and cam_res (restart), while module program stays elsewhere (usually
/usr/bin). List in Conditional Access (Components/HdsModuleAcces.py) reads only OE-A convention, /etc/init.d/<type>.<x>
with start, stop and restart, so such a module didn't appear at all, even though it was installed.

Here the image writes, for every /usr/camscript/<id>.sh without pair, its own script, /etc/init.d/<type>.<id> (type =
type of usual modules, first from HdsInterfeteCam.types), which passes start, stop and restart to cam_up, cam_down and
cam_res. Rest works like any module, nothing new: list and choice (link <type>), start at receiver boot (rc), web page,
diagnostic of module that doesn't start (Components/HdsModulNepornit.py).

Rules:
  - Only usual files (not links) located right in FOLDER are read, with name <id>.sh, id of good form and start/stop
    words in them (REQUIRED); a file larger than SCRIPT_MAXIMUM does not enter;
  - Our script has FLAG on second line; only scripts with FLAG are rewritten or deleted. A <type>.<id> placed by
    someone else (e.g., the module package itself, with its OE-A script) is never touched;
  - programs written in the script from FOLDER (absolute paths to executable files, without its interpreter and without system tools)
    pass into our script as PROGRAM= (then P2_PROGRAM=...), so that the list sees the started process
    (HdsInterfeteCam._scriptul_porneste) and so that the diagnostics of the module that fails to start finds the program
    (HdsModulNepornit.programe: the ...PROGRAM variables);
  - the output of the script from FOLDER (and of the program it leaves in the background with &) goes to /dev/null, not to the screen
    pipe: otherwise the pipe would remain open while the module runs, and the screen would wait until timeout; in LOG we write only one line
    per command (time, keyword, script), so that the log does not grow with the module output;
  - when the script from FOLDER disappears (its package removed), our script deletes itself; if the kind link points to it, it switches
    to <kind>.None, like choosing None;
  - nothing starts or stops here; module configuration is not read. Called from
HdsModuleAcces (before the displayed list and after interface boot). Works on PC too (tests: `sistem` with a
test root). Does not raise."""
import os
import posixpath
import re
import threading

try:
	from Components.HdsInterfeteCam import DOSAR_SCRIPTURI, SCRIPT_MAXIM, SUFIX_GOL, TIPAR_FEL_PRINCIPAL, Sistem, \
		_CALE_ABSOLUTA, _desface, curata_nume, feluri, variabile_script
except ImportError:  # PC tests: module loaded from the Components folder
	from HdsInterfeteCam import DOSAR_SCRIPTURI, SCRIPT_MAXIM, SUFIX_GOL, TIPAR_FEL_PRINCIPAL, Sistem, \
		_CALE_ABSOLUTA, _desface, curata_nume, feluri, variabile_script

DOSAR = '/usr/camscript'
PORNIRE = '/etc/startcam.sh'
EXTENSIE = '.sh'
SEMN = '# hdsatelit-adaptor: '
JURNAL = '/tmp/hds-module-adaptor.log'
INTERPRETOR_IMPLICIT = '/bin/sh'
# convention keywords: start, stop, restart (OE-A) -> the script keyword from FOLDER
CUVINTE = (('start', 'cam_up'), ('stop', 'cam_down'), ('restart|reload|force-reload', 'cam_res'))
CERUTE = ('cam_up', 'cam_down')
SCRIPTURI_MAXIM = 32
PROGRAME_MAXIM = 4
DESCRIERE_MAXIM = 60
CAP_MAXIM = 256              # how much is read from the kind scripts to see the SIGN
_ID_BUN = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$')        # same pattern as the suffix in HdsModuleAcces
_CALE_BUNA = re.compile(r'^/[A-Za-z0-9_.+/-]{1,200}$')              # no spaces, $, quotes: written in the script as is
_DESCRIERE = re.compile(r'''^[ \t]*OSD[ \t]*=[ \t]*["']?([^"'\n]*)''', re.M)
_SEMNE_DESCRIERE = re.compile(r'[^A-Za-z0-9 ._+()-]')
_lacat = threading.Lock()


def _jurnal(text):
	print("[HdsAdaptorModule] %s" % text)


def _comenzi_pornire(text, imparte):
	# Only literal commands. Arguments to echo, comments and stop commands
	# must never be treated as startup choices.
	for linie in text.splitlines():
		cmd = []
		for c in imparte(linie) + [';']:
			if c not in (';', '&', '&&', '||'):
				cmd.append(c)
				continue
			if not cmd:
				continue
			if cmd[0] in ('exit', 'return'):
				return
			if cmd[0] == 'exec':
				cmd.pop(0)
			if cmd and cmd[0] in ('sh', INTERPRETOR_IMPLICIT):
				cmd.pop(0)
			if cmd and cmd[0].startswith('/'):
				yield cmd[0], cmd[1] if len(cmd) > 1 else ''
			cmd = []


def pornire_externa(sistem, st, imparte):
	"""Match a startup command to one running module without running the script."""
	if not TIPAR_FEL_PRINCIPAL.search(st.fel) or not os.path.isfile(sistem.cale(PORNIRE)):
		return None
	text = sistem.citeste(PORNIRE, SCRIPT_MAXIM + 1)
	if len(text) > SCRIPT_MAXIM:
		return None
	comenzi = set(_comenzi_pornire(text, imparte))
	cai = {cale for cale, actiune in comenzi}
	tinte = []
	for e in st.pornite():
		script = DOSAR + '/' + e.sufix + EXTENSIE
		if any((script, actiune) in comenzi for actiune in ('cam_up', 'cam_startup', 'start')):
			if sistem.citeste(e.cale, CAP_MAXIM).splitlines()[1:2] == [SEMN + script]:
				tinte.append(e)
		elif (e.cale, 'start') in comenzi or sistem.legatura('/proc/%d/exe' % e.pids[0]) in cai:
			tinte.append(e)
	return tinte[0] if len(tinte) == 1 else None


def _fel_principal(sistem):
	lista = feluri(sistem)
	if lista and TIPAR_FEL_PRINCIPAL.search(lista[0]):
		return lista[0]
	return ''


def _interpretor(sistem, text):
	"""path from #! of the script, if it is a program on the receiver with the correct form; otherwise INTERPRETOR_IMPLICIT"""
	if text.startswith('#!'):
		prima = text[2:].split('\n', 1)[0].split()
		if prima and _CALE_BUNA.match(prima[0]) and sistem.executabil(prima[0]):
			return prima[0]
	return INTERPRETOR_IMPLICIT


def programe(sistem, text):
	"""Absolute paths from the script (with simple variables resolved) that are executable files on the receiver, without
	the script interpreter, without system tools (the same target as the interpreter, i.e., busybox) and without scripts."""
	interpretor = sistem.tinta(_interpretor(sistem, text))
	rez = []
	for m in _CALE_ABSOLUTA.finditer(_desface(text, variabile_script(text))):
		c = m.group(1).rstrip('/')
		if not c or c in rez or not _CALE_BUNA.match(c):
			continue
		if posixpath.dirname(c) in (DOSAR, DOSAR_SCRIPTURI) or c.endswith(EXTENSIE):
			continue
		if not sistem.executabil(c):
			continue
		t = sistem.tinta(c)
		if t == interpretor or posixpath.basename(t).startswith('busybox'):
			continue
		rez.append(c)
		if len(rez) >= PROGRAME_MAXIM:
			break
	return rez


def descriere(text, ident):
	"""displayed name: OSD="..." from the script (manager convention), cleaned up; otherwise the id"""
	m = _DESCRIERE.search(text)
	d = _SEMNE_DESCRIERE.sub('', curata_nume(m.group(1), DESCRIERE_MAXIM)).strip() if m else ''
	return d or ident


def _dosar_jurnal(cale, text):
	"""Only use the package default when the launcher has no directory override."""
	if not posixpath.basename(cale).lower().startswith('oscam_'):
		return None
	if not re.search(r'(?:^|[\s"\'=])(?:-c|--config-dir)', text):
		return '/etc/tuxbox/config'
	try:
		from Components.HdsModuleAcces import dosar_configurare_din_script
	except ImportError:
		from HdsModuleAcces import dosar_configurare_din_script
	# Inline case arms and shell functions can put the launch on their first line.
	text = re.sub(r'(?m)^[ \t]*(?:(?:cam_\w+\|)*cam_up\)|cam_up\s*\(\s*\)\s*\{)[ \t]*', '', text)
	dosar = dosar_configurare_din_script(text)
	if dosar and _CALE_BUNA.fullmatch(dosar):
		return dosar


def text_adaptor(cale, descriere_, programe_, interpretor=INTERPRETOR_IMPLICIT, text_script=''):
	"""Our script /etc/init.d/<type>.<id> for script `cale` in FOLDER. All written values have the verified form (_GOOD_PATH,
	_DESCRIPTION_SIGNS), so they cannot change the script's meaning."""
	r = ['#!/bin/sh',
		SEMN + cale,
		'# Short-Description: ' + descriere_,
		'# Scris de imagine pentru modulul de mai sus: start, stop si restart trec in cam_up, cam_down si cam_res.',
		'# Se sterge singur cand scriptul acela dispare.',
		'SCRIPT=' + cale]
	for i, p in enumerate(programe_):
		r.append('%sPROGRAM=%s' % ('P%d_' % (i + 1) if i else '', p))
	r.append('case "$1" in')
	for oe, cuvant in CUVINTE:
		r.append('\t%s) CUVANT=%s ;;' % (oe, cuvant))
	r += ['\t*) echo "Usage: $0 {start|stop|restart}"; exit 1 ;;',
		'esac',
		'[ -f "$SCRIPT" ] || { echo "$SCRIPT: not found"; exit 1; }']
	dosar = _dosar_jurnal(cale, text_script)
	if dosar:
		# Both init and the UI use this wrapper. A log setup failure must never block start.
		r.append('[ "$CUVANT" = cam_down ] || PYTHONPATH=/usr/lib/enigma2/python/Components '
			'/usr/bin/python3 -P -m HdsAccesLocal --jurnal-adaptor %s > /dev/null 2>&1 || :' % dosar)
	r += [
		'echo "$(date \'+%Y-%m-%d %H:%M:%S\') $1: $SCRIPT $CUVANT" >> ' + JURNAL,
		'exec %s "$SCRIPT" "$CUVANT" < /dev/null > /dev/null 2>&1' % interpretor,
		'']
	return '\n'.join(r)


def scripturi_dosar(sistem):
	"""{id: (path, text)} for good scripts from FOLDER (see Rules)"""
	try:
		nume = sorted(sistem.listeaza(DOSAR))
	except (OSError, IOError):
		return {}
	rez = {}
	for n in nume:
		if len(rez) >= SCRIPTURI_MAXIM:
			break
		if not n.endswith(EXTENSIE):
			continue
		ident = n[:-len(EXTENSIE)]
		if not _ID_BUN.match(ident) or ident == SUFIX_GOL:
			continue
		c = DOSAR + '/' + n
		real = sistem.cale(c)
		try:
			if os.path.islink(real) or not os.path.isfile(real) or os.path.getsize(real) > SCRIPT_MAXIM:
				continue
			text = sistem.citeste(c, SCRIPT_MAXIM)
		except (OSError, IOError):
			continue
		if all(cuvant in text for cuvant in CERUTE):
			rez[ident] = (c, text)
	return rez


def ale_noastre(sistem, fel):
	"""{id: text} for our scripts <type>.<id> from DOSAR_SCRIPTURI (those with SIGN on the second line)"""
	try:
		nume = sorted(sistem.listeaza(DOSAR_SCRIPTURI))
	except (OSError, IOError):
		return {}
	rez = {}
	for n in nume:
		if not n.startswith(fel + '.') or n == fel + '.' + SUFIX_GOL:
			continue
		c = DOSAR_SCRIPTURI + '/' + n
		real = sistem.cale(c)
		try:
			if os.path.islink(real) or not os.path.isfile(real):
				continue
			randuri = sistem.citeste(c, CAP_MAXIM).split('\n', 2)
			if len(randuri) > 1 and randuri[1].startswith(SEMN):
				rez[n[len(fel) + 1:]] = sistem.citeste(c, SCRIPT_MAXIM)
		except (OSError, IOError):
			continue
	return rez


def _scrie(sistem, p, text):
	"""file `p` (executable) in one piece: new file next to it, then os.replace"""
	c = sistem.cale(p)
	dosar, nume = os.path.split(c)
	nou = os.path.join(dosar, '.%s.hds-%d' % (nume, os.getpid()))
	try:
		with open(nou, 'w', encoding='utf-8', newline='\n') as fh:
			fh.write(text)
		os.chmod(nou, 0o755)
		os.replace(nou, c)
	except (OSError, IOError):
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _leaga(sistem, p, tinta):
	"""link `p` to `tinta` in one piece (like SistemAcces.pune_legatura)"""
	pune = getattr(sistem, 'pune_legatura', None)
	if pune is not None:
		pune(p, tinta)
		return
	c = sistem.cale(p)
	dosar, nume = os.path.split(c)
	nou = os.path.join(dosar, '.' + nume + '.nou')
	if os.path.lexists(nou):
		os.remove(nou)
	try:
		os.symlink(tinta, nou)
		os.replace(nou, c)
	finally:
		if os.path.islink(nou):
			os.remove(nou)


def _paza():
	try:
		from Components import HdsPazaScripturi as P
	except ImportError:
		import HdsPazaScripturi as P
	return P


def _plan_local(sistem, generatie=0):
	P = _paza()
	s = P.Fotografie(sistem)
	fel = _fel_principal(s)
	operatii = []
	if not fel:
		p = s.incheie('adaptor', generatie, operatii)
		p['garzi'] = [DOSAR_SCRIPTURI]
		return p
	dorite = scripturi_dosar(s)
	noastre = ale_noastre(s, fel)
	for ident in sorted(dorite):
		cale, text = dorite[ident]
		s.urmarite.clear()
		dorit = text_adaptor(cale, descriere(text, ident), programe(s, text), _interpretor(s, text), text)
		dependente = tuple(sorted(s.urmarite | {cale}))
		p = DOSAR_SCRIPTURI + '/' + fel + '.' + ident
		if ident in noastre:
			if noastre[ident] == dorit:
				continue
		elif s.exista(p):
			continue
		operatii.append(P._operatie(s, 'scrie', p, dorit, surse=dependente,
			fapte=[('scris', fel + '.' + ident)]))
	for ident in sorted(noastre):
		if ident in dorite:
			continue
		nume = fel + '.' + ident
		link = DOSAR_SCRIPTURI + '/' + fel
		gol = link + '.' + SUFIX_GOL
		try:
			vechi = s.legatura(link)
		except (OSError, ValueError):
			vechi = None
		ales = vechi is not None and posixpath.basename(vechi) == nume and s.exista(gol)
		fapte = ([('legatura', fel + '.' + SUFIX_GOL)] if ales else []) + [('sters', nume)]
		operatii.append(P._operatie(s, 'sterge', DOSAR_SCRIPTURI + '/' + nume,
			surse=(link, gol), fapte=fapte, link=link if ales else None,
			tinta=fel + '.' + SUFIX_GOL, vechi=vechi, schimbate=[link] if ales else []))
	p = s.incheie('adaptor', generatie, operatii)
	p['garzi'] = [x for x in (DOSAR, DOSAR_SCRIPTURI) if x in s.semne]
	return p


def pregateste_plan(sistem=None, generatie=0, separat=None):
	sistem = sistem or Sistem()
	if separat is None:
		separat = os.name == 'posix' and sistem.radacina in ('/', '')
	if separat:
		from Tools.HdsProcesLent import ruleaza
		return ruleaza('Components.HdsAdaptorModule',
			dict(radacina=sistem.radacina, generatie=generatie))
	return _plan_local(sistem, generatie)


def _executa_plan(sistem, op):
	if op['fel'] == 'scrie':
		_scrie(sistem, op['cale'], op['date'])
	elif op['fel'] == 'sterge':
		if op['link']:
			_leaga(sistem, op['link'], op['tinta'])
		try:
			os.remove(sistem.cale(op['cale']))
		except OSError:
			if op['link']:
				_leaga(sistem, op['link'], op['vechi'])
			raise
	else:
		raise ValueError('Operatie de adaptor necunoscuta')


def aplica_plan(sistem, plan, identitate, generatie):
	return _paza().AplicarePlan(sistem, plan, 'adaptor', identitate, generatie, _executa_plan)


def _sincronizeaza(sistem):
	p = pregateste_plan(sistem)
	a = aplica_plan(sistem, p, p['identitate'], p['generatie'])
	pe_fir = threading.current_thread() is not threading.main_thread()
	while a.pas(p['generatie'], asteapta=pe_fir):
		pass
	return a.facute


def sincronizeaza(sistem=None):
	"""Write, rewrite or delete our scripts after what is in FOLDER. Returns [(action, name)]: ('written', <type>.<id>),
	('deleted', <type>.<id>), ('link', <type>.None). When FOLDER is missing (usual case) it only reads the headers of the type's
	scripts (CAP_MAXIM), to delete our remaining scripts. Does not raise."""
	try:
		with _lacat:
			facute = _sincronizeaza(sistem or Sistem())
	except Exception as e:
		_jurnal("sincronizarea: %r" % (e,))
		return []
	for fapta, nume in facute:
		_jurnal("%s %s" % (fapta, nume))
	return facute


def _serveste_plan():
	import json
	import sys
	os.setpriority(os.PRIO_PROCESS, 0, 19)
	q = json.loads(sys.stdin.buffer.read(32769))
	if set(q) != {'radacina', 'generatie'} or type(q['radacina']) is not str or type(q['generatie']) is not int:
		raise ValueError('Cerere de plan invalida')
	p = _plan_local(Sistem(q['radacina']), q['generatie'])
	p['nice'] = os.getpriority(os.PRIO_PROCESS, 0)
	sys.stdout.write(json.dumps(p, ensure_ascii=True))


if __name__ == '__main__':
	import sys
	if sys.argv[1:] != ['--hds-proces'] or os.name != 'posix':
		raise SystemExit(2)
	_serveste_plan()
