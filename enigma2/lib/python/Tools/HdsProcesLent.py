# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""File work in separate interpreter nice19, called only by workers."""
import json
import os
import shutil
import subprocess
import threading
import time

# PRP1312A: HdsAdaptorModule and HdsPazaScripturi (CAS1112A) request their plan here; their
# absence caused "Unknown data process" at every sync on 0.8.1.
MODULE = frozenset(('Components.HdsInterfeteCam', 'Components.HdsReparaBuchete', 'Components.HdsSemneBaza',
	'Components.HdsAdaptorModule', 'Components.HdsPazaScripturi'))
MAX_CERERE = 32768
MAX_REZULTAT = 2 * 1024 * 1024
MAX_BLOC = 32768


def _lista_blocuri(comanda, cerere, env, timeout):
	"""Large list enters cate128referinte, with GIL yielded between blocks."""
	import selectors
	rezultat, ramas = [], b''
	termen = time.monotonic() + timeout
	with subprocess.Popen(comanda, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
			stderr=subprocess.DEVNULL, env=env) as copil:
		try:
			copil.stdin.write(cerere)
			copil.stdin.close()
			with selectors.DefaultSelector() as selector:
				selector.register(copil.stdout, selectors.EVENT_READ)
				while True:
					asteptare = termen - time.monotonic()
					if asteptare <= 0 or not selector.select(asteptare):
						raise subprocess.TimeoutExpired(comanda, timeout)
					bloc = os.read(copil.stdout.fileno(), 8192)
					if not bloc:
						break
					ramas += bloc
					while b'\n' in ramas:
						linie, ramas = ramas.split(b'\n', 1)
						if len(linie) > MAX_BLOC:
							raise ValueError('Bloc de date prea mare')
						valori = json.loads(linie.decode('utf-8'))
						if not isinstance(valori, list) or len(valori) > 128 or not all(isinstance(v, str) for v in valori):
							raise ValueError('Bloc de referinte invalid')
						rezultat.extend(valori)
						try:
							from Tools.HdsFereastraZap import cedeaza
							termen += cedeaza(None)
						except ImportError:
							pass
						time.sleep(.002)
					if len(ramas) > MAX_BLOC:
						raise ValueError('Bloc de date prea mare')
			if ramas:
				raise ValueError('Bloc de date incomplet')
			if copil.wait(timeout=max(.001, termen-time.monotonic())):
				raise RuntimeError('Procesul de citire a esuat')
		finally:
			# This protocol is read-only; writes do not pass through here.
			if copil.poll() is None:
				copil.kill()
				copil.wait()
	return rezultat


def ruleaza(modul, argumente, timeout=60):
	if threading.current_thread() is threading.main_thread():
		raise RuntimeError('Procesul lent nu se asteapta pe interfata')
	if modul not in MODULE or os.name != 'posix':
		raise ValueError('Proces de date necunoscut')
	python = shutil.which('python3')
	nice = shutil.which('nice')
	if not python or not nice:
		raise RuntimeError('Interpretorul separat lipseste')
	cerere = json.dumps(argumente, ensure_ascii=True).encode('ascii')
	if len(cerere) > MAX_CERERE:
		raise ValueError('Cerere prea mare')
	env = dict(os.environ)
	radacina = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	env['PYTHONPATH'] = radacina + os.pathsep + env.get('PYTHONPATH', '')
	env['PYTHONDONTWRITEBYTECODE'] = '1'
	comanda = [nice, '-n', '19', python, '-m', modul, '--hds-proces']
	if modul == 'Components.HdsSemneBaza':
		return _lista_blocuri(comanda, cerere, env, timeout)
	rez = subprocess.run(comanda, input=cerere,
		stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=timeout, check=True)
	if len(rez.stdout) > MAX_REZULTAT:
		raise ValueError('Rezultat prea mare')
	return json.loads(rez.stdout.decode('utf-8'))
