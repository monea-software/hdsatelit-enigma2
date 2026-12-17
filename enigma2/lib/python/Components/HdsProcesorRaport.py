# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsProcesorRaport.py: raportul de procesor, trimis singur cand firul principal al enigma2 tine un nucleu ocupat.
#
# De ce: pe Vu+ Solo SE firul principal tinea un nucleu la 95-99% (jumatate in nucleul Linux),
# iar cauza nu se putea afla de la distanta. Testerul nu face nimic: cand firul principal trece de PRAG (80% dintr-un
# nucleu) neintrerupt cel putin DURATA_S (2 minute, masurat cu ceasul monoton), receptorul culege o fereastra de
# FEREASTRA_S secunde si trimite raportul prin canalul rapoartelor de pornire (tools/hds-raport.sh, "raport manual",
# cu motiv=procesor si declansare=automata in antet; serverul il primeste fara nicio schimbare), o singura data pe
# pornire. Raportul ajunge si pe stickul pus, ca rapoartele de pornire.
#
# Ce culege fereastra (numai date tehnice, din procesul enigma2; nimic despre canale, setari sau modulele de acces):
# - timpii tuturor firelor enigma2 (/proc/self/task/*/stat: numele, starea, timpul in program si in nucleu) la inceput si
#   la sfarsit, ca procent dintr-un nucleu;
# - stiva Python a firului principal, de ESANTIOANE ori: faulthandler e inregistrat pe SEMNAL (SIGRTMIN+8, fisierul lui
#   in /tmp), iar semnalele le trimite un proces sh separat, la ore reale; manerul faulthandler scrie stivele fara GIL,
#   deci un esantion cade si cand C++ tine GIL-ul (de pilda in ioctl-ul tunerului), nu numai intre apelurile Python.
#   Se numara cadrul de sus si primele trei cadre; caile se taie ca in raportul pornirii (dupa enigma2/python/), un cadru
#   cu "cam" in cale e numai "(modul-acces)";
#   0.7.7: faulthandler scrie NUMAI stiva firului care primeste semnalul (all_threads=False). Cu toate firele, manerul
#   citea fara lacat si cadrele firelor care rulau cod Python in acelasi timp, iar pe receptorul de proba un astfel de esantion a oprit
#   enigma2 (SIGSEGV in libpython, 1 din ~318) cat firul ghidului de internet lucra. Raportul folosea oricum numai stiva
#   firului principal. Semnalul trimis procesului (kill PID) il primeste firul principal (226 din 226 pe receptorul de proba); o stiva
#   care nu se termina in <module> (mytest.py) e a altui fir, se numara separat si nu intra in clasament;
# - clasamentul tuturor proceselor (/proc/*/stat la inceput si la sfarsit; la un tester timpul era in user pe
#   tot sistemul, deci trebuie vazut si daca e alt proces); numele unui modul de acces e numai "modul-acces";
# - contoarele citirilor starii tunerelor (enigma.getFrontendReadCounts(), lib/dvb/hdscitirifrontend.h): cereri, cate au
#   venit din memorie, ioctl-uri, cat timp in ioctl;
# - contoarele buclei principale C++ (enigma.getMainloopCounts(), lib/base/ebase.cpp): rundele, poll-urile fara
#   asteptare si cele intoarse imediat, timpul de somn in poll(), temporizatoarele, activarile; pe descriptor activarile si
#   erorile necerute, cu calea lui din /proc/PID/fd. De ce: pe Vu+ Duo 4K firul principal sta 85-99% in bucla C++ (stiva
#   Python mereu in eApp.poll) si numai asa se vede ce descriptor sau ce temporizator o tine;
# - /proc/interrupts si /proc/stat la inceput si la sfarsit (intreruperile care au crescut cel mai mult).
#
# Partea de calcul (citirea textelor din /proc, pragul, stivele, textul raportului) nu cere enigma2: se poate proba
# separat.

import os
import re
import time

PRAG = 0.80              # din timpul unui nucleu
DURATA_S = 120           # neintrerupt atata timp
PAS_S = 10               # cat de des se masoara firul principal
FEREASTRA_S = 10         # fereastra culegerii
ESANTIOANE = 40          # stivele firului principal in fereastra (un semnal la 250 ms)
SEMNAL_PESTE_RTMIN = 8   # SIGRTMIN+7 e al paznicului (mytest.py), +8 al raportului de procesor
CLK = 100                # tick-uri pe secunda (USER_HZ)
MAX_STIVA = 6            # cadrele numarate impreuna (3 nu ajungeau sa se vada cine cheama, de pilda la gettext)
MAX_RANDURI = 25         # randuri in fiecare clasament
MAX_FD = 8               # descriptorii aratati din bucla principala

PROGRAM = "/usr/bin/hds-raport.sh"
FISIER_STIVE = "/tmp/hds-procesor-stive.txt"
FISIER_RAPORT = "/tmp/hds-procesor-raport.txt"
SEMN_FACUT = "/tmp/hds-procesor-raport.facut"

_urmaritor = None


# ---------------------------------------------------------------- citirea textelor din /proc (fara enigma2)

def fir_din_stat(text):
	"""(nume, stare, utime, stime) din /proc/<pid>/task/<tid>/stat; numele poate avea spatii si paranteze"""
	i, j = text.find("("), text.rfind(")")
	if i < 0 or j < i:
		return None
	camp = text[j + 2:].split()
	if len(camp) < 13:
		return None
	try:
		return text[i + 1:j], camp[0], int(camp[11]), int(camp[12])
	except ValueError:
		return None


def intreruperi(text):
	"""{eticheta: (total pe toate procesoarele, nume)} din /proc/interrupts"""
	rez = {}
	randuri = text.splitlines()
	if not randuri:
		return rez
	n = len(randuri[0].split())
	for r in randuri[1:]:
		p = r.split()
		if len(p) < 2 or not p[0].endswith(":"):
			continue
		cifre = []
		for x in p[1:1 + n]:
			if x.isdigit():
				cifre.append(int(x))
			else:
				break
		rez[p[0][:-1]] = (sum(cifre), " ".join(p[1 + len(cifre):]))
	return rez


_MODUL_ACCES = re.compile(r"cam|cardd([^a-z]|$)|card[_.-]?serv|(^|[^a-z])[gs]box|newcs([^a-z]|$)|cs3[0-9][0-9]x|"
	r"radegast|smartcard", re.I)


def nume_proces(nume):
	"""numele procesului pentru raport: al unui modul de acces (forma din hds-raport.sh) e "modul-acces" """
	return "modul-acces" if _MODUL_ACCES.search(nume or "") else nume


def cresteri_intreruperi(a, b, maxim=8):
	"""[(eticheta, nume, crestere)] cele mai mari cresteri intre doua citiri"""
	rez = []
	for k, (v, nume) in b.items():
		d = v - a.get(k, (0, ""))[0]
		if d > 0:
			rez.append((k, nume, d))
	rez.sort(key=lambda x: -x[2])
	return rez[:maxim]


def procesor_total(text):
	"""(ocupat, total) in tick-uri, din primul rand "cpu" al /proc/stat"""
	for r in text.splitlines():
		p = r.split()
		if p and p[0] == "cpu":
			v = [int(x) for x in p[1:] if x.isdigit()]
			idle = v[3] + (v[4] if len(v) > 4 else 0)
			return sum(v) - idle, sum(v)
	return 0, 0


class Prag(object):
	"""firul principal peste PRAG neintrerupt DURATA_S, cu ceasul monoton: adauga(acum, tick-uri cumulate) -> True
	cand s-a atins (o singura data, pana la reset)"""

	def __init__(self, prag=PRAG, durata=DURATA_S, clk=CLK):
		self.prag, self.durata, self.clk = prag, durata, clk
		self.ultima = None      # (acum, tick-uri)
		self.de_la = None       # de cand e peste prag
		self.parte = 0.0        # ultima parte masurata

	def adauga(self, acum, ticks):
		if self.ultima is None:
			self.ultima = (acum, ticks)
			return False
		t0, k0 = self.ultima
		self.ultima = (acum, ticks)
		dt = acum - t0
		if dt <= 0 or ticks < k0:
			self.de_la = None
			return False
		self.parte = (ticks - k0) / float(self.clk) / dt
		if self.parte < self.prag:
			self.de_la = None
			return False
		if self.de_la is None:
			self.de_la = t0
		return acum - self.de_la >= self.durata


# ---------------------------------------------------------------- stivele (forma faulthandler)

# Python 3.14 scrie si numele firului: "Thread 0x... [nume] (most recent call first):"
_CAP = re.compile(r"^(?:Current thread|Thread) (0x[0-9A-Fa-f]+)(?: \[[^\]]*\])? \(most recent call first\):\s*$")
# un singur fir (all_threads=False): firul care a primit semnalul, fara adresa
_CAP_UNUL = re.compile(r"^Stack \(most recent call first\):\s*$")
_CADRU = re.compile(r'^  File "([^"]*)", line (\d+) in (\S+)\s*$')
MAX_CADRE_FAULTHANDLER = 100   # faulthandler nu scrie mai mult de atat (3.14 taie fara semn)


# FIR1512A (15.12.2026): o cale se taie o singura data (dict); pe Zgemma H8.2H un esantion al celor ~60 de fire Python
# lua 57 ms cu GIL-ul tinut (regex si lower pe fiecare cadru), 40 de esantioane in fereastra; tinut minte: 12 ms.
_CAI_TAIATE = {}


def cale_curata(cale):
	"""calea taiata ca in raportul pornirii (rp_stive): dupa enigma2/python/ sau python3.N/, altfel "(alt fisier)";
	orice cale cu "cam" e "(modul-acces)" """
	rez = _CAI_TAIATE.get(cale)
	if rez is None:
		rez = _cale_curata(cale)
		if len(_CAI_TAIATE) < 2048:
			_CAI_TAIATE[cale] = rez
	return rez


def _cale_curata(cale):
	if "cam" in cale.lower():
		return "(modul-acces)"
	for semn in ("enigma2/python/",):
		i = cale.find(semn)
		if i >= 0:
			return cale[i + len(semn):]
	m = re.search(r"python3(?:\.\d+)?/", cale)
	if m:
		return cale[m.start():]
	return "(alt fisier)"


def _blocuri(text):
	"""[(ident, cadre, functia de jos)] din scrierile faulthandler: ident din antetul tuturor firelor, None din antetul unui
	singur fir (all_threads=False); cadrele ca "cale:rand functie", cadrul de sus primul; functia de jos e a ultimului cadru
	citit (None fara cadre Python)"""
	rez, cur = [], None
	for r in text.splitlines():
		m = _CAP.match(r)
		if m or _CAP_UNUL.match(r):
			if cur is not None:
				rez.append(cur)
			cur = [int(m.group(1), 16) if m else None, [], None]
			continue
		if cur is None:
			continue
		m = _CADRU.match(r)
		if m:
			c = cale_curata(m.group(1))
			cur[1].append(c if c == "(modul-acces)" else "%s:%s %s" % (c, m.group(2), m.group(3)))
			cur[2] = m.group(3)
		elif r.strip() == "<no Python frame>":
			cur[1].append("(fara cadru Python)")
			cur[2] = None
		elif not r.strip():
			rez.append(cur)
			cur = None
	if cur is not None:
		rez.append(cur)
	return [tuple(b) for b in rez]


def stive_principal(text, ident):
	"""(stivele firului cu identificatorul ident, cate stive de un singur fir au fost ale altui fir). O stiva de un singur
	fir (all_threads=False: a firului care a primit semnalul) e a firului principal cand se termina in <module> (mytest.py)
	sau are cate cadre scrie faulthandler cel mult (taiata); a unui fir pornit din threading se termina in _bootstrap si se
	numara separat, fara sa intre in clasament."""
	rez, alt_fir = [], 0
	for fir, cadre, jos in _blocuri(text):
		if fir is not None:
			if fir == ident:
				rez.append(cadre)
		elif jos == "<module>" or len(cadre) >= MAX_CADRE_FAULTHANDLER:
			rez.append(cadre)
		else:
			alt_fir += 1
	return rez, alt_fir


def stive_fir(text, ident):
	"""lista stivelor (fiecare: [cadrul de sus, ...] ca "cale:rand functie") ale firului cu identificatorul ident, din
	toate scrierile faulthandler din text (si cele de un singur fir, dupa stive_principal)"""
	return stive_principal(text, ident)[0]


def clasamente(stive, adancime=MAX_STIVA):
	"""(cadrul de sus -> numar, primele `adancime` cadre -> numar), descrescator"""
	sus, lant = {}, {}
	for s in stive:
		if not s:
			s = ["(gol)"]
		sus[s[0]] = sus.get(s[0], 0) + 1
		k = " <- ".join(s[:adancime])
		lant[k] = lant.get(k, 0) + 1
	return (sorted(sus.items(), key=lambda x: (-x[1], x[0])), sorted(lant.items(), key=lambda x: (-x[1], x[0])))


# ---------------------------------------------------------------- stivele celorlalte fire Python (TODO 17.11 06:45, STV)

PRAG_FIR_ALT = 0.05      # un alt fir intra in raport cand tine cel putin atat dintr-un nucleu
MAX_FIRE_ALTE = 3        # cate alte fire cu stiva in raport
MAX_ESANTIOANE_ALTE = 40


def cadre_din_frame(frame, adancime=MAX_STIVA + 4):
	"""cadrele unui fir Python ca in stivele faulthandler, "cale:rand functie", cadrul de sus primul (cel mult `adancime`)"""
	rez = []
	while frame is not None and len(rez) < adancime:
		c = cale_curata(frame.f_code.co_filename or "")
		rez.append(c if c == "(modul-acces)" else "%s:%d %s" % (c, frame.f_lineno, frame.f_code.co_name))
		frame = frame.f_back
	return rez


def esantion_alte_fire(cadre=None, fire=None, exclus=()):
	"""[(tid, nume, cadre)] ale firelor Python in afara celor din `exclus` (identificatori). Citit din chiar procesul, cu
	sys._current_frames (ia lacatul Python, deci nu are riscul manerului de semnal): se cheama din firul raportului, nu din
	cel principal. cadre: {ident: frame}; fire: {ident: (tid, nume)} (probe)."""
	if cadre is None:
		import sys
		cadre = sys._current_frames()
	if fire is None:
		import threading
		fire = dict((th.ident, (getattr(th, "native_id", None), th.name)) for th in threading.enumerate())
	rez = []
	for ident, frame in cadre.items():
		if ident in exclus or ident not in fire:
			continue
		tid, nume = fire[ident]
		rez.append((tid, nume, cadre_din_frame(frame)))
	return rez


def text_alte_fire(esantioane, fire_a, fire_b, dt, clk=CLK, prag=PRAG_FIR_ALT, maxim=MAX_FIRE_ALTE):
	"""sectiunea cu stiva Python a firelor care au tinut procesorul (in afara celui principal): pentru fiecare fir cu cel putin
	`prag` dintr-un nucleu in fereastra, primele cadre, cu cate esantioane au avut aceeasi stiva. esantioane: lista de liste de
	(tid, nume, cadre); intoarce liniile (lista goala cand niciun fir nu trece pragul)."""
	if dt <= 0:
		return []
	ocupate = []
	for tid, b in fire_b.items():
		a = fire_a.get(tid)
		if a:
			p = ((b[2] + b[3]) - (a[2] + a[3])) / float(clk) / dt
			if p >= prag:
				ocupate.append((p, tid, b[0]))
	ocupate.sort(key=lambda x: -x[0])
	r = []
	for p, tid, nume in ocupate[:maxim]:
		stive = [cadre for es in esantioane for (t, n, cadre) in es if t == tid]
		if not stive:
			continue
		sus, lant = clasamente(stive)
		r.append("-- stiva Python a firului %s (tid %d, %.0f%% dintr-un nucleu, %d esantioane)" % (nume[:16], tid, p * 100, len(stive)))
		r += ["%3d %s" % (n, k) for k, n in lant[:5]]
		r.append("")
	return r


# ---------------------------------------------------------------- textul raportului

def _dif32(a, b, cheie):
	try:
		return (int(b[cheie]) - int(a[cheie])) & 0xFFFFFFFF
	except (KeyError, TypeError, ValueError):
		return None


_CHEI_BUCLA = ("runde", "poll_zero", "poll_imediat", "us_poll", "timere", "activari", "python", "erori_necerute")


def _evenimente(masca):
	"""POLLIN|POLLPRI... din masca (valorile Linux, aceleasi pe ARM si MIPS)"""
	nume = ((0x001, "IN"), (0x002, "PRI"), (0x004, "OUT"), (0x008, "ERR"), (0x010, "HUP"), (0x020, "NVAL"))
	try:
		masca = int(masca)
	except (TypeError, ValueError):
		return "?"
	rez = [n for b, n in nume if masca & b]
	rest = masca & ~0x3f
	if rest:
		rez.append("0x%x" % rest)
	return "|".join(rez) or "0"


def text_bucla(a, b, dt, cai=None):
	"""randurile sectiunii buclei principale din doua citiri enigma.getMainloopCounts(); cai: {fd: calea}"""
	r = ["-- bucla principala C++ (lib/base/ebase.cpp), pe secunda"]
	if not a or not b or dt <= 0:
		r.append("contoarele buclei nu se pot citi")
		return r
	d = dict((k, _dif32(a, b, k)) for k in _CHEI_BUCLA)
	if None in d.values():
		r.append("contoarele buclei nu se pot citi")
		return r
	r.append("runde=%.0f poll_fara_asteptare=%.0f poll_intors_imediat=%.0f temporizatoare=%.0f activari=%.0f "
		"python=%.0f erori_necerute=%.0f" % (d["runde"] / dt, d["poll_zero"] / dt, d["poll_imediat"] / dt,
		d["timere"] / dt, d["activari"] / dt, d["python"] / dt, d["erori_necerute"] / dt))
	# timpul in poll() e somn (sau apelul de sistem); restul pana la 100% din timpul firului e lucru
	r.append("timp_in_poll=%.0f ms/s (somn sau apel de sistem; firul lucreaza restul)" % (d["us_poll"] / 1000.0 / dt))
	fa, fb = a.get("fd") or {}, b.get("fd") or {}
	randuri = []
	for fd, vb in fb.items():
		va = fa.get(fd, (0, 0, 0, 0))
		try:
			act = (int(vb[0]) - int(va[0])) & 0xFFFFFFFF
			err = (int(vb[1]) - int(va[1])) & 0xFFFFFFFF
		except (TypeError, ValueError, IndexError):
			continue
		if act or err:
			randuri.append((act + err, act, err, fd, vb))
	randuri.sort(key=lambda x: (-x[0], x[3]))
	if randuri:
		r.append("descriptorii cei mai activi (fd: activari/s, erori necerute/s, ultimele revents / cerute, calea):")
	for _, act, err, fd, vb in randuri[:MAX_FD]:
		cale = (cai or {}).get(fd) or "?"
		r.append("fd %s: %.1f/s, %.1f/s, %s / %s, %s" % (fd, act / dt, err / dt, _evenimente(vb[2]), _evenimente(vb[3]),
			cale))
	return r


_CAI_TEHNICE = ("/dev/", "/proc/", "/sys/", "socket:", "pipe:", "anon_inode:", "/run/", "/var/run/", "/tmp/")


def cale_sigura(cale):
	"""numai caile tehnice (dispozitive, /proc, socketuri, tevi); un fisier al omului (o inregistrare, un film de pe
	disc) nu intra in raport, apare numai "(fisier)" """
	return cale if cale.startswith(_CAI_TEHNICE) else "(fisier)"


def cai_descriptori(pid, fd_uri):
	"""{fd: calea din /proc/PID/fd} (un socket sau o teava apar ca socket:[N] / pipe:[N])"""
	rez = {}
	for fd in fd_uri:
		try:
			rez[fd] = cale_sigura(os.readlink("/proc/%d/fd/%d" % (pid, int(fd))))
		except (OSError, ValueError, TypeError):
			rez[fd] = "(inchis)"
	return rez


def text_raport(fire_a, fire_b, dt, intr_a, intr_b, proc_a, proc_b, fe_a, fe_b, stive, pid, parte, clk=CLK,
		procese_a=None, procese_b=None, bucla_a=None, bucla_b=None, cai=None, alt_fir=0, alte_fire=None):
	"""textul sectiunii raportului; fire_*: {tid: (nume, stare, utime, stime)}; alt_fir: esantioanele primite de alt fir"""
	r = ["procesor_fereastra_s=%.1f" % dt, "procesor_prag=%d%%/%ds" % (int(PRAG * 100), DURATA_S),
		"fir_principal_ultima_masura=%d%%" % int(round(parte * 100))]
	ocupat = procesor_total(proc_b)[0] - procesor_total(proc_a)[0]
	total = procesor_total(proc_b)[1] - procesor_total(proc_a)[1]
	if total > 0:
		r.append("procesor_total_ocupat=%d%%" % int(round(100.0 * ocupat / total)))
	r.append("")
	r.append("-- firele enigma2 (procent dintr-un nucleu: in program + in nucleu; starea la sfarsit)")
	randuri = []
	for tid, b in fire_b.items():
		a = fire_a.get(tid)
		if not a or dt <= 0:
			continue
		u = (b[2] - a[2]) * 100.0 / clk / dt
		s = (b[3] - a[3]) * 100.0 / clk / dt
		randuri.append((u + s, "%s%-8d %-16s %s %5.1f%% = %5.1f + %5.1f" % ("*" if tid == pid else " ", tid, b[0][:16],
			b[1], u + s, u, s)))
	randuri.sort(key=lambda x: -x[0])
	r += [x[1] for x in randuri[:MAX_RANDURI]]
	r.append("")
	r.append("-- procesele (procent dintr-un nucleu, tot sistemul)")
	rp = []
	for pid_, b in (procese_b or {}).items():
		a = (procese_a or {}).get(pid_)
		if not a or dt <= 0 or a[0] != b[0]:
			continue
		t = ((b[2] + b[3]) - (a[2] + a[3])) * 100.0 / clk / dt
		if t > 0:
			rp.append((t, "%-8d %-16s %5.1f%%" % (pid_, nume_proces(b[0])[:16], t)))
	rp.sort(key=lambda x: -x[0])
	r += [x[1] for x in rp[:MAX_RANDURI]] or ["(niciun proces cu timp in fereastra)"]
	r.append("")
	r.append("-- citirile starii tunerelor (lib/dvb/hdscitirifrontend.h), pe secunda")
	if fe_a and fe_b and dt > 0:
		d = dict((k, _dif32(fe_a, fe_b, k)) for k in ("cereri", "din_memorie", "ioctl", "ioctl_direct", "erori", "us_ioctl"))
		if None not in d.values():
			r.append("cereri=%.1f din_memorie=%.1f ioctl=%.1f directe=%.1f erori=%d" % (d["cereri"] / dt,
				d["din_memorie"] / dt, d["ioctl"] / dt, d["ioctl_direct"] / dt, d["erori"]))
			r.append("timp_in_ioctl=%.1f ms/s (%.1f%% dintr-un nucleu) cost_mediu=%s us ttl_ms=%s/%s" % (
				d["us_ioctl"] / 1000.0 / dt, d["us_ioctl"] / 10000.0 / dt,
				int(d["us_ioctl"] / d["ioctl"]) if d["ioctl"] else "-", fe_b.get("ttl_ms"), fe_b.get("ttl_lent_ms")))
	else:
		r.append("contoarele nu se pot citi")
	r.append("")
	if bucla_a is not None or bucla_b is not None:
		r += text_bucla(bucla_a, bucla_b, dt, cai)
		r.append("")
	r.append("-- intreruperile care au crescut (pe secunda)")
	for k, nume, d in cresteri_intreruperi(intr_a, intr_b):
		r.append("%s %s %.1f" % (k, nume, d / dt if dt > 0 else 0))
	r.append("")
	sus, lant = clasamente(stive)
	r.append("-- stiva firului principal: %d esantioane (cadrul de sus)%s" % (len(stive),
		("; %d primite de alt fir, sarite" % alt_fir) if alt_fir else ""))
	r += ["%3d %s" % (n, k) for k, n in sus[:MAX_RANDURI]]
	r.append("")
	r.append("-- stiva firului principal (primele %d cadre)" % MAX_STIVA)
	r += ["%3d %s" % (n, k) for k, n in lant[:MAX_RANDURI]]
	if alte_fire:
		r.append("")
		r += alte_fire
	return "\n".join(r).rstrip("\n") + "\n"


# ---------------------------------------------------------------- pe receptor

def _citeste(cale, maxim=262144):
	"""FIR1512A: os.open/os.read in loc de open() in mod text (ca PRF0212A in paznic): pe Zgemma H8.2H cele ~150 de
	/proc/N/stat ale unui instantaneu: 270 ms -> 67 ms, firele enigma2: 75 ms -> 17 ms."""
	try:
		fd = os.open(cale, os.O_RDONLY)
	except (IOError, OSError):
		return ""
	try:
		date = b""
		while len(date) < maxim:
			bucata = os.read(fd, maxim - len(date))
			if not bucata:
				break
			date += bucata
		return date.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
	except (IOError, OSError):
		return ""
	finally:
		os.close(fd)


def procese():
	"""{pid: (nume, stare, utime, stime)} ale tuturor proceselor"""
	rez = {}
	try:
		nume = os.listdir("/proc")
	except OSError:
		return rez
	for p in nume:
		if p.isdigit():
			v = fir_din_stat(_citeste("/proc/%s/stat" % p, 4096))
			if v:
				rez[int(p)] = v
	return rez


def fire(pid):
	rez = {}
	baza = "/proc/%d/task" % pid
	try:
		tid_uri = os.listdir(baza)
	except OSError:
		return rez
	for t in tid_uri:
		if t.isdigit():
			v = fir_din_stat(_citeste("%s/%s/stat" % (baza, t), 4096))
			if v:
				rez[int(t)] = v
	return rez


def _contoare_frontend():
	try:
		import enigma
		d = enigma.getFrontendReadCounts()
		return d if isinstance(d, dict) else None
	except Exception:
		return None


def _contoare_bucla():
	try:
		import enigma
		d = enigma.getMainloopCounts()
		return d if isinstance(d, dict) else None
	except Exception:
		# o imagine construita fara contoarele buclei (lib/base/ebase.cpp)
		return None


def _instantaneu_proc(pid):
	"""partea instantaneului citita numai din /proc (merge si in alt proces)"""
	return {"t": time.monotonic(), "fire": fire(pid), "procese": procese(),
		"intr": intreruperi(_citeste("/proc/interrupts")), "stat": _citeste("/proc/stat", 4096)}


# FIR1512A (15.12.2026): pe receptor citirea /proc a instantaneului (toate procesele, firele enigma2, intreruperile) se
# face intr-un proces python3 separat, cu prioritatea coborata (nice 10): in enigma2 raman numai contoarele C++ si
# citirea raspunsului JSON. Pe H8 un instantaneu tinea in enigma2 ~350 ms de Python (de doua ori pe raport). Fara
# /proc/<pid>/task (PC, probe) sau daca procesul nu raspunde, citirea ramane in proces, ca inainte.
PROCES_SEPARAT = True
TERMEN_PROCES_S = 30
PYTHON = "/usr/bin/python3"


def _interpretor():
	import sys
	nume = os.path.basename(sys.executable or "").lower()
	if nume in ("python3", "python") or (nume.startswith("python3.") and nume[8:].isdigit()):
		return sys.executable
	return PYTHON if os.access(PYTHON, os.X_OK) else None


def _instantaneu_din_proces(pid):
	"""{t, fire, procese, intr, stat} citite de un python3 separat, sau None (atunci citirea se face in proces)"""
	if not PROCES_SEPARAT or not os.path.isdir("/proc/%d/task" % pid):
		return None
	python = _interpretor()
	if python is None:
		return None
	import json
	import subprocess
	dosar = os.path.dirname(os.path.abspath(__file__))
	cod = ("import os,sys,json;os.nice(10);sys.path.insert(0,sys.argv[1]);import HdsProcesorRaport as R;"
		"json.dump(R._instantaneu_json(int(sys.argv[2])),sys.stdout)")
	try:
		p = subprocess.Popen([python, "-I", "-c", cod, dosar, str(pid)], stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True)
	except (OSError, ValueError):
		return None
	try:
		iesire, _e = p.communicate(timeout=TERMEN_PROCES_S)
	except Exception:
		try:
			p.kill()
			p.wait()
		except Exception:
			pass
		return None
	if p.returncode != 0:
		return None
	try:
		d = json.loads(iesire.decode("utf-8", "replace"))
		return {"t": float(d["t"]), "fire": dict((int(k), tuple(v)) for k, v in d["fire"].items()),
			"procese": dict((int(k), tuple(v)) for k, v in d["procese"].items()),
			"intr": dict((k, tuple(v)) for k, v in d["intr"].items()), "stat": d["stat"]}
	except (ValueError, KeyError, TypeError, AttributeError):
		return None


def _instantaneu_json(pid):
	"""in procesul separat: instantaneul /proc cu chei text (JSON)"""
	d = _instantaneu_proc(pid)
	return {"t": d["t"], "fire": dict((str(k), v) for k, v in d["fire"].items()),
		"procese": dict((str(k), v) for k, v in d["procese"].items()), "intr": d["intr"], "stat": d["stat"]}


def _instantaneu(pid):
	d = _instantaneu_din_proces(pid) or _instantaneu_proc(pid)
	d["fe"] = _contoare_frontend()
	d["bucla"] = _contoare_bucla()
	return d


class Urmaritor(object):
	def __init__(self, pid=None):
		self.pid = pid or os.getpid()
		self.prag = Prag()
		self.semnal = None
		self.fisier = None
		self.oprit = False
		self.alte = []
		self._reactor = None
		self._fir = None
		self._trezire = None
		self._anulare = None
		self._oprire = None
		self._emitator = None

	def inregistreaza(self):
		"""Pregateste legatura cu firul principal, fara deschiderea fisierului pe GUI."""
		if self._reactor is not None or self.oprit:
			return
		import threading
		from twisted.internet import reactor
		self.ident = threading.main_thread().ident
		self._trezire = threading.Event()
		self._anulare = threading.Event()
		self._oprire = reactor.addSystemEventTrigger("before", "shutdown", self.opreste)
		self._reactor = reactor

	def porneste(self):
		"""Un singur lucrator pregateste fisierul si apoi masoara, dupa inregistrare."""
		if self._fir is not None or self.oprit:
			return
		self.inregistreaza()
		import threading
		from Tools.HdsFirFundal import FirFundal
		def lucreaza():
			# Numai lucratorul si copiii lui; firul GUI ramane la prioritatea sa.
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
			except (AttributeError, OSError):
				pass
			self._pregateste_si_ruleaza()
		self._fir = FirFundal(target=lucreaza, name="hds-procesor-raport")
		try:
			self._fir.start()
		except Exception:
			self.opreste()
			self._scoate_oprirea()
			raise

	def opreste(self):
		"""Nu asteapta discul sau culegerea pe firul principal."""
		self.oprit = True
		if self._trezire is not None:
			self._trezire.set()
			self._anulare.set()

	def _scoate_oprirea(self):
		if self._oprire is not None:
			oprire = self._oprire
			self._oprire = None
			try:
				self._reactor.removeSystemEventTrigger(oprire)
			except ValueError:
				# Twisted a consumat deja callback-ul cand a inceput shutdown.
				pass

	def _activeaza(self, semnal, fd, handler):
		"""Pe principal; descriptorul intreg evita fileno/flush facute de register pe un fisier."""
		if self.oprit:
			return
		try:
			# Numai firul care primeste semnalul, fara citirea nesigura a tuturor firelor.
			handler.register(semnal, file=fd, all_threads=False, chain=False)
			self.semnal = semnal
		except Exception as e:
			self.oprit = True
			# Acopera si un runtime care a instalat partial handlerul inainte de eroare.
			try:
				handler.unregister(semnal)
			except Exception:
				# Pastram descriptorul daca handlerul nu poate fi scos.
				self.semnal = semnal
			print("[HdsProcesorRaport] inregistrarea: %s" % e)
		finally:
			self._trezire.set()

	def _pregateste_si_ruleaza(self):
		try:
			import faulthandler
			import signal
			semnal = int(signal.SIGRTMIN) + SEMNAL_PESTE_RTMIN
			if self.oprit:
				return
			self.fisier = open(FISIER_STIVE, "w")
			self.fisier.flush()
			fd = self.fisier.fileno()
			if not self.oprit:
				self._reactor.callFromThread(self._activeaza, semnal, fd, faulthandler)
			self._trezire.wait()
			if not self.oprit and self.semnal is not None:
				self._bucla()
		except Exception as e:
			print("[HdsProcesorRaport] pregatirea sau masurarea: %s" % e)
		finally:
			self.oprit = True
			# Pastram proprietatea emitatorului si dupa o eroare de masurare.
			# Numai oprirea confirmata permite scoaterea handlerului si inchiderea.
			try:
				self._opreste_emitator()
				if self.semnal is not None:
					faulthandler.unregister(self.semnal)
					self.semnal = None
				if self.fisier is not None:
					self.fisier.close()
					self.fisier = None
			except Exception as e:
				print("[HdsProcesorRaport] eliberarea: %s" % e)
			self._reactor.callFromThread(self._scoate_oprirea)

	def _opreste_emitator(self):
		"""Pe acelasi worker: nicio eliberare cat copilul mai poate trimite semnale."""
		p = self._emitator
		if p is None:
			return
		import builtins
		_ = getattr(builtins, "_", lambda text: text)
		eroare = None
		diagnosticate = set()
		while self._emitator is not None:
			mort = False
			try:
				mort = p.poll() is not None
			except Exception as e:
				if not isinstance(e, InterruptedError):
					eroare = eroare or e
					if "poll" not in diagnosticate:
						print("[HdsProcesorRaport] " + (_("Starea emițătorului de semnale: %s") % e))
						diagnosticate.add("poll")
			if not mort:
				try:
					p.kill()
				except Exception as e:
					if not isinstance(e, InterruptedError):
						eroare = eroare or e
						if "kill" not in diagnosticate:
							print("[HdsProcesorRaport] " + (_("Oprirea emițătorului de semnale: %s") % e))
							diagnosticate.add("kill")
			try:
				p.wait()
			except InterruptedError:
				pass
			except ChildProcessError:
				# ECHILD: copilul detinut a fost deja cules, nu mai poate emite.
				self._emitator = None
			except Exception as e:
				eroare = eroare or e
				if "wait" not in diagnosticate:
					print("[HdsProcesorRaport] " + (_("Așteptarea emițătorului de semnale: %s") % e))
					diagnosticate.add("wait")
				if mort:
					# poll a confirmat deja terminarea/culegerea copilului.
					self._emitator = None
			else:
				self._emitator = None
			if self._emitator is not None:
				# Anularea este deja semnalata: Event.wait pe ea ar invarti bucla.
				# Nu pornim alt fir/proces si nu inundam jurnalul la erori persistente.
				time.sleep(0.25)
		if eroare is not None:
			raise eroare

	def _bucla(self):
		while not self.oprit:
			if self._anulare is None:
				time.sleep(PAS_S)
			elif self._anulare.wait(PAS_S):
				return
			if self.oprit:
				return
			v = fir_din_stat(_citeste("/proc/%d/task/%d/stat" % (self.pid, self.pid), 4096))
			if not v:
				continue
			if self.prag.adauga(time.monotonic(), v[2] + v[3]):
				if os.path.exists(SEMN_FACUT):
					self.oprit = True
					return
				try:
					self.culege_si_trimite()
				except Exception as e:
					print("[HdsProcesorRaport] culegerea: %s" % e)
				self.oprit = True

	def _esantioneaza(self):
		"""ESANTIOANE semnale de la un proces separat, la ore reale, in FEREASTRA_S secunde"""
		import subprocess
		import threading
		pas_us = int(FEREASTRA_S * 1000000 / ESANTIOANE)
		cmd = ("i=0; while [ $i -lt %d ]; do kill -%d %d 2>/dev/null || exit 0; usleep %d 2>/dev/null || "
			"sleep %.2f 2>/dev/null || sleep 1; i=$((i+1)); done" % (ESANTIOANE, self.semnal, self.pid, pas_us,
			pas_us / 1000000.0))
		p = subprocess.Popen(["/bin/sh", "-c", cmd], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL, close_fds=True)
		self._emitator = p
		try:
			self.alte = []
			limita = time.monotonic() + FEREASTRA_S * 6
			pauza = float(FEREASTRA_S) / ESANTIOANE
			exclus = (self.ident, threading.get_ident())
			# cat trimite procesul semnalele, din firul raportului luam si stivele celorlalte fire Python (STV)
			while not self.oprit and p.poll() is None and time.monotonic() < limita:
				if len(self.alte) < MAX_ESANTIOANE_ALTE:
					try:
						self.alte.append(esantion_alte_fire(exclus=exclus))
					except Exception as e:
						print("[HdsProcesorRaport] stivele celorlalte fire: %s" % e)
						self.alte = [[] for _ in range(MAX_ESANTIOANE_ALTE)]
				time.sleep(pauza)
		finally:
			self._opreste_emitator()

	def culege_si_trimite(self):
		import subprocess
		with open(SEMN_FACUT, "w") as f:
			f.write("%d\n" % int(time.time()))
		self.fisier.seek(0)
		self.fisier.truncate()
		self.fisier.flush()
		a = _instantaneu(self.pid)
		self._esantioneaza()
		b = _instantaneu(self.pid)
		self.fisier.flush()
		stive, alt_fir = stive_principal(_citeste(FISIER_STIVE, 2 * 1024 * 1024), self.ident)
		fd_uri = list(((b.get("bucla") or {}).get("fd") or {}).keys())
		text = text_raport(a["fire"], b["fire"], b["t"] - a["t"], a["intr"], b["intr"], a["stat"], b["stat"], a["fe"],
			b["fe"], stive, self.pid, self.prag.parte, procese_a=a["procese"], procese_b=b["procese"],
			bucla_a=a.get("bucla"), bucla_b=b.get("bucla"), cai=cai_descriptori(self.pid, fd_uri), alt_fir=alt_fir,
			alte_fire=text_alte_fire(getattr(self, "alte", []), a["fire"], b["fire"], b["t"] - a["t"]))
		with open(FISIER_RAPORT, "w") as f:
			f.write(text)
		try:
			os.remove(FISIER_STIVE)
		except OSError:
			pass
		if os.path.isfile(PROGRAM):
			env = dict(os.environ, HDS_RAPORT_MOTIV="procesor", HDS_RAPORT_DECLANSARE="automata",
				HDS_RAPORT_PROCESOR=FISIER_RAPORT)
			subprocess.run(["/bin/sh", PROGRAM, "raport", "manual"], env=env, stdin=subprocess.DEVNULL,
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
		print("[HdsProcesorRaport] raportul de procesor scris (%d esantioane)" % len(stive))


def porneste():
	"""din mytest.py, pe firul principal, o data pe proces"""
	global _urmaritor
	if _urmaritor is not None:
		return
	u = Urmaritor()
	u.inregistreaza()
	_urmaritor = u
	u.porneste()
