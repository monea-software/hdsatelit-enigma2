# -*- coding: utf-8 -*-
"""E2A2412A: what does Enigma2 keep in memory after it has started, and who brought it? A measuring tool, never in a package for people: put as
/usr/lib/python3.*/site-packages/sitecustomize.py (or found through PYTHONPATH); works only with HDS_MASOARA=folder in the environment.
Each module is counted when it is loaded (memory given by Python before and after, without the modules it loads itself); HDS_MASOARA_LA seconds after the
start (90) it writes in the folder: module.tsv, fisiere.tsv (what the running code holds, by file), memorie.txt (the process, its libraries, the objects)."""
import os
import sys

if os.environ.get("HDS_JURNAL_AFARA"):
	# the trials: what Enigma2 writes stays on its output (the application's log) instead of its own thread and file, and a crash says where
	import faulthandler
	import types
	faulthandler.enable()
	j = sys.modules["Tools.HdsJurnalInterfata"] = types.ModuleType("Tools.HdsJurnalInterfata")
	j.porneste = j.asigura = j.logDialog = lambda *a, **k: None
	j.pe_disc = lambda *a, **k: False

if os.environ.get("HDS_TIMPI") and (getattr(sys, "argv", None) or [""])[0] in ("", "/usr/bin/enigma2", "enigma2"):
	# where the start loses its time: each module as it is loaded, without those it loads itself; written on the output HDS_TIMPI seconds after the start
	import threading as _th
	import time as _ti
	from importlib import _bootstrap_external as _inc
	_mod, _st, _t0, _v = [], _th.local(), _ti.monotonic(), _inc._LoaderBasics.exec_module

	def _exec(self, module):
		s = _st.__dict__.setdefault("s", [])
		s.append(0.0)
		c, t = _ti.thread_time(), _ti.monotonic()
		try:
			return _v(self, module)
		finally:
			d, ai = _ti.thread_time() - c, s.pop()
			if s:
				s[-1] += d
			_mod.append((d - ai, d, t - _t0, module.__name__, _th.current_thread().name))

	def _spune():
		_ti.sleep(float(os.environ["HDS_TIMPI"]))
		tot, ale = sum(m[0] for m in _mod), {}
		for m in _mod:
			p = m[3].split(".")
			k = ".".join(p[:3]) if p[0] == "Plugins" else p[0]
			a = ale.setdefault(k, [0.0, 0])
			a[0] += m[0]
			a[1] += 1
		r = ["[timpi] %d modules, %.1f s of processor for loading them" % (len(_mod), tot)]
		r += ["[timpi] GROUP %6.0f ms %4d %s" % (v[0] * 1000, v[1], k) for k, v in sorted(ale.items(), key=lambda x: -x[1][0])[:25]]
		r += ["[timpi] MODULE own %5.0f ms, with its own loads %6.0f, at %5.1f s, %s (%s)" % (m[0] * 1000, m[1] * 1000, m[2], m[3], m[4]) for m in sorted(_mod, reverse=True)[:90]]
		for x in r:
			os.write(1, (x + "\n").encode())
			_ti.sleep(0.01)

	def fire(cand):
		"""who has used the processor since the start: a thread that waited for another one of ours, or for the television"""
		f, tact = [], os.sysconf("SC_CLK_TCK")
		for t in os.listdir("/proc/self/task"):
			try:
				with open("/proc/self/task/%s/stat" % t) as x:
					nume, _s, rest = x.read().partition("(")[2].rpartition(")")
				rest = rest.split()
				f.append(((int(rest[11]) + int(rest[12])) / tact, nume, t))
			except OSError:
				pass
		o = os.times()
		r = "[timpi] THREADS %s: %.1f s since the start, processor %.1f s, children %.1f s:" % (cand, _ti.monotonic() - _t0, o.user + o.system, o.children_user + o.children_system)
		os.write(1, (r + "".join(" %s/%s %.1f" % (x[1], x[2], x[0]) for x in sorted(f, reverse=True)[:10] if x[0] >= 0.1) + "\n").encode())

	_inc._LoaderBasics.exec_module = _exec
	_th.Thread(target=_spune, name="timpi", daemon=True).start()

DOSAR = os.environ.get("HDS_MASOARA")
if DOSAR and os.path.basename(sys.argv[0] if getattr(sys, "argv", None) else "enigma2") in ("", "enigma2"):
	import threading
	import time
	import tracemalloc
	from importlib import _bootstrap_external as inc

	tracemalloc.start(1)
	randuri, stiva, T0 = [], [], time.time()
	vechi = inc._LoaderBasics.exec_module

	def exec_module(self, module):
		a, t = tracemalloc.get_traced_memory()[0], time.time()
		stiva.append([0, 0.0])
		try:
			return vechi(self, module)
		finally:
			d, s = tracemalloc.get_traced_memory()[0] - a, time.time() - t
			ai, si = stiva.pop()
			if stiva:
				stiva[-1][0] += d
				stiva[-1][1] += s
			randuri.append((module.__name__, d - ai, d, s - si, t - T0))

	inc._LoaderBasics.exec_module = exec_module

	def smaps():
		"""{file or kind of memory: [Rss, Pss, private and changed]} in kB"""
		r, ce = {}, "?"
		with open("/proc/self/smaps") as f:
			for l in f:
				p = l.split()
				if "-" in p[0] and not p[0].endswith(":"):
					ce = p[5] if len(p) > 5 else "[memory asked for with mmap: Python, threads, pictures]"
				elif p[0] in ("Rss:", "Pss:", "Private_Dirty:"):
					r.setdefault(ce, [0, 0, 0])[("Rss:", "Pss:", "Private_Dirty:").index(p[0])] += int(p[1])
		return r

	def scrie():
		time.sleep(float(os.environ.get("HDS_MASOARA_LA", "90")))
		st = tracemalloc.take_snapshot().statistics("filename")
		tot, varf = tracemalloc.get_traced_memory()
		al_nostru = tracemalloc.get_tracemalloc_memory()
		with open(DOSAR + "/module.tsv", "w") as f:
			f.write("module\town_KB\twith_what_it_loads_KB\town_s\tat_s\n")
			for m in sorted(randuri, key=lambda x: -x[1]):
				f.write("%s\t%.0f\t%.0f\t%.2f\t%.1f\n" % (m[0], m[1] / 1024, m[2] / 1024, m[3], m[4]))
		with open(DOSAR + "/fisiere.tsv", "w") as f:
			for s in st:
				if s.size > 8192:
					f.write("%.0f\t%d\t%s\n" % (s.size / 1024, s.count, s.traceback[0].filename))
		with open(DOSAR + "/memorie.txt", "w") as f:
			f.write("Python: %.1f MB in use, %.1f at most; the measuring itself: %.1f MB; %d modules, %d threads\n" % (tot / 2**20, varf / 2**20, al_nostru / 2**20, len(randuri), threading.active_count()))
			with open("/proc/self/status") as s:
				f.write("".join(x for x in s if x.startswith(("Vm", "Rss", "Threads"))))
			f.write("kB: Rss, Pss, private and changed\n")
			for k, v in sorted(smaps().items(), key=lambda x: -x[1][1])[:70]:
				f.write("%7d %7d %7d  %s\n" % (v[0], v[1], v[2], k))
			import collections
			import gc
			n = collections.Counter(type(o).__name__ for o in gc.get_objects())
			f.write("objects: %s\n" % n.most_common(40))
		print("[masoara] written")

	threading.Thread(target=scrie, name="masoara", daemon=True).start()
