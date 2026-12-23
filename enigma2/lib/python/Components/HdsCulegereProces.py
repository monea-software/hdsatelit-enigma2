# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Limited transport and pure executor for channel collection.

Direct executable, without reactor, configuration or native objects. Database modules are
imported only in the child; in the parent, threads transport small messages, not databases.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque

PROTOCOL = 1
MESAJ = 65536
BUCATA = 2048
MAX_TOTAL = 32 * 1024 * 1024
MAX_RAND = 16 * 1024 * 1024
MAX_RANDURI = 250000
COADA = 8


def codifica(obiect):
	date = json.dumps(obiect, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"
	if len(date) > MESAJ:
		raise ValueError("mesaj prea mare")
	return date


def desface(date):
	if not isinstance(date, bytes) or len(date) > MESAJ or not date.endswith(b"\n"):
		raise ValueError("mesaj trunchiat sau prea mare")
	return json.loads(date)


def interpretor():
	"""Separate Python, including when the interpreter host is enigma2."""
	nume = os.path.basename(sys.executable).lower()
	if nume.endswith(".exe"):
		nume = nume[:-4]
	if nume in ("python", "pythonw", "python3") or nume.startswith("python3.") and nume[8:].isdigit():
		return sys.executable
	prefix = getattr(sys, "base_exec_prefix", sys.exec_prefix)
	cale = os.path.join(prefix, "python.exe") if os.name == "nt" else os.path.join(prefix, "bin", "python3")
	if not os.path.isfile(cale) or not os.access(cale, os.X_OK):
		raise RuntimeError("interpretorul Python separat lipseste")
	return cale


def parti(fel, cheie, text):
	if not isinstance(text, str) or len(text) > MAX_RAND:
		raise ValueError("rand prea mare")
	for i in range(0, max(1, len(text)), BUCATA):
		yield ["rand", fel, cheie, text[i:i + BUCATA], i + BUCATA >= len(text)]


class Asamblare(object):
	def __init__(self):
		self.cheie = None
		self.bucati = []
		self.lungime = 0
		self.total = 0
		self.numar = 0

	def primeste(self, mesaj):
		if not isinstance(mesaj, list) or len(mesaj) != 5 or mesaj[0] != "rand":
			raise ValueError("schema randului")
		_, fel, k, text, final = mesaj
		if fel not in ("c", "t", "a") or not isinstance(k, str) or len(k) > 8192 or not isinstance(text, str) or len(text) > BUCATA or type(final) is not bool:
			raise ValueError("schema campurilor")
		if self.cheie not in (None, (fel, k)):
			raise ValueError("randuri amestecate")
		self.cheie = (fel, k)
		self.lungime += len(text)
		self.total += len(text)
		if self.lungime > MAX_RAND or self.total > MAX_TOTAL:
			raise ValueError("limita datelor")
		self.bucati.append(text)
		if not final:
			return None
		self.numar += 1
		if self.numar > MAX_RANDURI:
			raise ValueError("prea multe randuri")
		rez = (fel, k, "".join(self.bucati))
		self.cheie, self.bucati, self.lungime = None, [], 0
		return rez


class Transport(object):
	"""One child, two finite queues. Threads do not receive the database or GUI callbacks."""
	def __init__(self, cerere):
		self.intrare = queue.Queue(COADA)
		self.iesire = queue.Queue(COADA)
		self.oprit = threading.Event()
		self.terminat = threading.Event()
		self.progres = threading.Event()
		self.proces = None
		self.eroare = None
		self.pid = None
		self.cerere = cerere
		self.fir = threading.Thread(target=self._ruleaza, name="hds-culegere-transport", daemon=True)
		self.fir.start()

	def trimite(self, mesaj):
		try:
			self.intrare.put_nowait(mesaj)
			return True
		except queue.Full:
			return False

	def primeste(self):
		try:
			return self.iesire.get_nowait()
		except queue.Empty:
			return None

	def _citeste(self, flux):
		try:
			while not self.oprit.is_set():
				date = flux.readline(MESAJ + 1)
				if not date:
					break
				if len(date) > MESAJ or not date.endswith(b"\n"):
					raise ValueError("raspuns trunchiat sau prea mare")
				while not self.oprit.is_set():
					try:
						self.iesire.put(date, timeout=0.1)
						self.progres.set()
						break
					except queue.Full:
						pass
		except Exception as e:
			self.eroare = str(e)
		finally:
			self.terminat.set()
			self.progres.set()

	def _ruleaza(self):
		try:
			flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
			p = subprocess.Popen([interpretor(), "-u", os.path.abspath(__file__), "--copil"], stdin=subprocess.PIPE,
				stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags)
			self.proces, self.pid = p, p.pid
			if self.oprit.is_set():
				p.kill()
				return
			cititor = threading.Thread(target=self._citeste, args=(p.stdout,), name="hds-culegere-citire", daemon=True)
			cititor.start()
			p.stdin.write(codifica(self.cerere))
			p.stdin.flush()
			while not self.oprit.is_set() and p.poll() is None:
				try:
					mesaj = self.intrare.get(timeout=0.05)
				except queue.Empty:
					continue
				pachet = [codifica(mesaj)]
				for _i in range(COADA - 1):
					try:
						pachet.append(codifica(self.intrare.get_nowait()))
					except queue.Empty:
						break
				p.stdin.write(b"".join(pachet))
				p.stdin.flush()
				self.progres.set()
			if self.oprit.is_set() and p.poll() is None:
				p.kill()
			p.wait()
			cititor.join(1)
			if p.returncode and not self.oprit.is_set():
				self.eroare = "copil iesit cu %s" % p.returncode
		except Exception as e:
			self.eroare = "%s: %s" % (type(e).__name__, e)
		finally:
			p = self.proces
			if p is not None:
				if p.poll() is None:
					p.kill()
				p.wait()
				for flux in (p.stdin, p.stdout):
					try:
						flux.close()
					except (OSError, ValueError):
						pass
			self.terminat.set()
			self.progres.set()

	def anuleaza(self, asteapta=False):
		self.oprit.set()
		p = self.proces
		if p is not None and p.poll() is None:
			try:
				p.kill()
			except OSError:
				pass
		if asteapta:
			self.fir.join(5)
			if self.fir.is_alive():
				raise RuntimeError("transportul nu s-a oprit")


def _copil():
	inceput_wall, inceput_cpu = time.monotonic(), time.process_time()
	try:
		if hasattr(os, "setpriority"):
			os.setpriority(os.PRIO_PROCESS, 0, 19)
		else:
			os.nice(19)
	except (AttributeError, OSError):
		pass
	# These HDS modules are pure on import. Native adapters are not called.
	import HdsBazaCanale as B
	import HdsBazaPornire as BP
	flux, iesire = sys.stdin.buffer, sys.stdout.buffer
	# Logs of pure modules are not part of the protocol.
	sys.stdout = sys.stderr

	def citeste():
		return desface(flux.readline(MESAJ + 1))

	pachet = []
	def scrie(o):
		pachet.append(codifica(o))
		if isinstance(o, dict) or len(pachet) >= 16:
			iesire.write(b"".join(pachet))
			iesire.flush()
			pachet.clear()

	r = citeste()
	if not isinstance(r, dict) or r.get("v") != PROTOCOL or r.get("op") not in ("citeste", "scrie", "uneste", "migreaza") or type(r.get("g")) is not int:
		raise ValueError("schema cererii")
	cale, acum = r["cale"], r["acum"]
	if not isinstance(cale, str) or not os.path.isabs(cale) or type(acum) not in (float, int):
		raise ValueError("cale sau ceas")
	class FisiereProces(B.SistemFisiere):
		def replace(self, sursa, tinta):
			# On Windows, an open reader may refuse atomic replacement. Retrying
			# remains entirely in the child, without truncating the live file.
			for i in range(101):
				try:
					return os.replace(sursa, tinta)
				except PermissionError:
					if os.name != "nt" or i == 100:
						raise
					time.sleep(0.005)
	mesaje = deque(maxlen=4)
	b = B.BazaCanale(cale=cale, ceas=lambda: acum, fs=FisiereProces(), contor=B.ContorZi(r.get("contor")),
		jurnal=lambda t: mesaje.append(str(t)[-512:]))
	b._contor._zi, b._contor._scrieri, b._contor._octeti = r["contor_mem"]
	op = r["op"]
	cai = [cale] if op == "citeste" else [r["imagine_baza"], r["stb"], r["lamedb"]] if op == "uneste" else []
	semne = [(p, B._semn_fisier(p)) for p in cai]
	if op == "citeste":
		b.incarca()
	else:
		b._incarcat = True
		asamblare = Asamblare()
		while True:
			m = citeste()
			if m == ["sfarsit"]:
				if asamblare.cheie is not None:
					raise ValueError("snapshot trunchiat")
				break
			if isinstance(m, list) and m and m[0] == "rand":
				rand = asamblare.primeste(m)
				if rand is not None:
					fel, k, text = rand
					if fel == "a":
						b._altele.append(text)
					else:
						(b._c if fel == "c" else b._t)[k] = text
			elif isinstance(m, list) and len(m) == 3 and m[0] in ("conf", "sg") and isinstance(m[1], str) and isinstance(m[2], (dict, list)):
				(b._confirmat if m[0] == "conf" else b._sg)[m[1]] = m[2]
			elif isinstance(m, list) and len(m) == 2 and m[0] == "antet" and isinstance(m[1], dict):
				b._antet = m[1]
			else:
				raise ValueError("schema snapshotului")
		b._octeti = sum(len(x) + 1 for h in (b._c, b._t) for x in h.values()) + sum(len(x) + 1 for x in b._altele)
		b.versiune = r["versiune"]
		b.versiune_scrisa = r["scrisa"]
		b._imagine = r["imagine"]
		b._viu_bun = r["viu"]
		b._ultima_scriere = r["ultima"]
		b._ultima_scriere_reusita = r["reusita"]
		rez = {}
		if op == "uneste":
			u = BP.Unire(b, cale_imagine_=r["imagine_baza"], cale_stb=r["stb"], cale_lamedb=r["lamedb"])
			while u.pas():
				pass
			rez = u.rez
		elif op == "migreaza":
			rez = B.migreaza(b, r["dosar"])
		else:
			if r["motiv"] == B.PRAG and not b._pragul_permite(acum):
				scrie({"fel": "amanat", "g": r["g"]})
				return
			inst = b._instantaneu()
	if (op != "citeste" or b._viu_bun) and any(B._semn_fisier(p) != semn for p, semn in semne):
		scrie({"fel": "schimbat", "g": r["g"]})
		return
	# A complete, limited view is transmitted, not Python objects or executable code.
	scrie({"fel": "inceput", "g": r["g"], "v": PROTOCOL, "pid": os.getpid()})
	for fel, harta in (("t", b._t), ("c", b._c)):
		for k, text in harta.items():
			for m in parti(fel, k, text):
				scrie(m)
	for i, text in enumerate(b._altele):
		for m in parti("a", str(i), text):
			scrie(m)
	meta = {"fel": "pregatit", "g": r["g"], "antet": b._antet, "stare": b._stare, "motiv": b._motiv,
		"viu": b._viu_bun, "versiune": b.versiune, "scrisa": b.versiune_scrisa, "rele": b._rele_la_citire,
		"v_fisier": b._v_fisier, "c": len(b._c), "t": len(b._t), "a": len(b._altele),
		"rez": rez if op != "citeste" else {}, "cpu_ms": (time.process_time() - inceput_cpu) * 1000,
		"wall_ms": (time.monotonic() - inceput_wall) * 1000,
		"nice": os.getpriority(os.PRIO_PROCESS, 0) if hasattr(os, "getpriority") else None}
	if op == "citeste":
		# rows that came from the changes file (HdsBazaCanale.DIF); None = too many for a message, the next write is whole
		dif = [list(x) for x in b._dif]
		meta.update(semn=b._viu_semn, dif=dif if sum(len(x[1]) + 12 for x in dif) < MESAJ // 2 else None)
	scrie(meta)
	if op == "scrie":
		if citeste() != ["publica", r["g"]]:
			return
		ok = b._scrie(inst)
		scrie({"fel": "scris", "g": r["g"], "ok": ok, "versiune": r["versiune"], "octeti": inst["octeti"], "acum": acum,
			"contor_mem": [b._contor._zi, b._contor._scrieri, b._contor._octeti], "semn": b._viu_semn,
			"eroare": mesaje[-1][-512:] if not ok and mesaje else ""})


if __name__ == "__main__":
	try:
		_copil()
	except Exception:
		sys.exit(1)
