# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTemaStergere.py: deleting a skin from the selection list (Aspect of screens: Plugins/SystemPlugins/SkinSelector,
# red key; web page /skin, Delete button). Same decision on TV and in web: plan() / plans().
#
# - The image theme (HDSatelit, skin_default, any folder held by an image package or protected packages) is never deleted:
#   it is also the theme the receiver switches to when the on-screen theme is deleted.
# - Theme from an enigma2-plugin-skins-* package: opkg remove, through the same path as in Extensions
#   (HdsExtensiiLucru.planStergere and Work: confirmation, progress, image files restored by HdsTemeSuprascrise). If another
#   installed package depends on it, it is not deleted (it says which one).
# - Manually copied theme (folder with skin.xml under ${datadir}/enigma2, no package): only its folder is deleted. A symbolic
#   link removes itself, without entering what it points to.
# - On-screen theme (or chosen for next boot): program() chooses HD Satelit theme (or already chosen theme, if different), remembers
#   the theme in STATUS, then the interface restarts; at boot (laPornire, from SkinSelector extension) the theme is
#   deleted and the user finds out the result. Attempts are counted: after INCERCARI_MAX interrupted boots it gives up.
#
# The module imports nothing from enigma2 at load (tests on PC give root and config).

import os
import shutil
import stat
import threading
from contextlib import contextmanager

_zavor_planuri = threading.RLock()
_stergeri_rezervate = set()  # Access only on the main thread, including from TV and web.

STARE = "/etc/enigma2/hds-tema-de-sters"
INCERCARI_MAX = 2
# Packages that hold the image theme, even when the image manifest cannot be read (the same ones that Ipkg does not delete).
try:
	from Components.Ipkg import PROTECTED_REMOVE as PROTEJATE
except ImportError:
	try:   # PC tests: module from the same folder.
		from Ipkg import PROTECTED_REMOVE as PROTEJATE
	except ImportError:   # Ipkg asks enigma: same list.
		PROTEJATE = frozenset(("hdsatelit-skin", "enigma2", "enigma2-hdsatelit"))
FEL_PACHET = "pachet"
FEL_DOSAR = "dosar"
FEL_LEGATURA = "legatura"
FEL_INCOMPLETA = "incompleta"   # Folder remaining from a half-deleted theme (without skin.xml): incomplete().


def _vecin(nume):
	try:
		return __import__("Components." + nume, fromlist=[nume])
	except ImportError:   # PC tests: modules from the same folder.
		return __import__(nume)


def _S():
	return _vecin("HdsSkinuri")


def _P():
	return _vecin("HdsPachete")


def _TS():
	return _vecin("HdsTemeSuprascrise")


def _L():
	return _vecin("HdsExtensiiLucru")


def _verificaOpkg():
	L = _L()
	if L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
		raise OSError('O operatie opkg este in curs')


@contextmanager
def _lacatOpkg(radacina):
	"""POSIX lock already existing, as in curata_cache; does not create a fake opkg active.
	Without an existing lock, an external opkg started later remains the authority of its
	own operation. Image operations are checked separately before/after inventory.
	"""
	try:
		import fcntl
	except ImportError:  # Windows tests; concurrency is checked separately on Linux.
		yield
		return
	try:
		conf = _P().citeste_configurarea(radacina)
		fd = os.open(_P()._cale(radacina, conf.lock_file), os.O_RDWR)
	except FileNotFoundError:
		yield
		return
	try:
		fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		try:
			yield
		finally:
			fcntl.lockf(fd, fcntl.LOCK_UN)
	finally:
		os.close(fd)


def N_(text):
	return text


_PLAN_SCHIMBAT = N_('Planul temei s-a schimbat. Verifică din nou ștergerea.')


def _t(text, traducere=None):
	if traducere is not None:
		try:
			return traducere(text)
		except Exception:
			return text
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsTemaStergere] %s" % text)


def _caleReceptor(cale, radacina):
	"""path on the receiver (as in opkg lists) of a path under `radacina` (PC probes provide a different root)"""
	if not radacina or radacina == "/":
		return cale
	rel = os.path.relpath(cale, radacina).replace("\\", "/")
	return "/" + rel.lstrip("/")


def numeBun(nume):
	"""Name of a theme folder right under root: no slashes, no .., no starting with a dot, not skin_default."""
	if not isinstance(nume, str) or not nume or "\0" in nume:
		return False
	if "/" in nume or "\\" in nume or nume in (".", "..") or nume.startswith(".") or nume.startswith("skin_default"):
		return False
	return True


def _pacheteImagine(radacina):
	try:
		I = _vecin("HdsPluginuriImagine")
		return set(I.pacheteImagine("" if radacina == "/" else radacina))
	except Exception as eroare:
		_jurnal("manifestul imaginii: %s" % eroare)
		return set()


def _dependenti(radacina):
	"""{package: [installed packages that require it in Depends]} from opkg state (installed Depends, not the one in lists).
	An alternative (a | b) is not counted: opkg lets it pass if the other remains."""
	P = _P()
	try:
		conf = P.citeste_configurarea(radacina)
		semn, strofe = P._strofe_stabile(P._cale(radacina, conf.status_file))
		if semn is None:
			raise OSError('Lipseste starea opkg')
	except Exception as eroare:
		_jurnal("starea pachetelor: %s" % eroare)
		raise
	rez = {}
	for s in strofe:
		st = s.get("status", "").split()
		if "installed" not in st or "not-installed" in st:
			continue
		n = s.get("package", "")
		for parte in s.get("depends", "").split(","):
			if "|" in parte:
				continue
			d = parte.strip().split(" ", 1)[0].split("(", 1)[0].strip()
			if d and d != n:
				rez.setdefault(d, []).append(n)
	return rez


def _marimeDosar(dosar):
	"""Bytes of regular files in the folder, without following links."""
	total = 0
	for baza, dosare, fisiere in os.walk(dosar, followlinks=False):
		for f in fisiere:
			try:
				s = os.lstat(os.path.join(baza, f))
			except OSError:
				continue
			if stat.S_ISREG(s.st_mode):
				total += s.st_size
	return total


def _marimePachet(pachet, radacina, plan=None):
	P = _P()
	try:
		dosar_info = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
	except Exception:
		dosar_info = P._cale(radacina, P.DOSAR_INFO)
	total = 0
	inventar = None
	for r in P._randuri(os.path.join(dosar_info, pachet + ".list")):
		cale = r.split("\t", 1)[0].strip()
		try:
			s = os.lstat(P._cale(radacina, cale))
		except FileNotFoundError:
			# Reuse the inventory walk to spot missing assets even with skin.xml present.
			if plan and cale.startswith('/usr/share/enigma2/'+plan['nume']+'/'):
				if inventar is None:
					try:
						inventar = _S()._referintaTema(plan['nume'], radacina)['inventar']
					except (OSError, ValueError):
						inventar = {}
				entry = inventar.get(cale.lstrip('/'))
				if isinstance(entry, dict) and entry.get('fel') == 'fisier':
					plan['restaurare'] = True
			continue
		except (OSError, ValueError):
			continue
		if stat.S_ISREG(s.st_mode):
			total += s.st_size
	return total


# ------------------------------------------------------------------ incomplete skins (HDSatelit 0.7.5, TMR) A
# skin half-deleted manually (Satedu t=32518, JAKITAKI: emptied via FTP, which does not delete folders) leaves a folder
# under ${datadir}/enigma2 without skin.xml: it is not in the skins list (HdsSkinuri.list requests skin.xml) and could not be deleted
# from the menu. incomplete() shows it separately, with the "incomplete" sign, only for deletion (cannot be chosen). A folder
# is an incomplete skin only if: it is right under the root, it is not a link, it has no skin.xml, nothing is mounted in or
# under it, it has no logo names (picon), no installed package holds any path from it (image and plugin folders remain
# untouched), and it looks like a skin: empty (only empty folders and hidden files), prev.png, or an .xml starting with <skin.
SEMNE_INCEPUT = 4096
CITITE_MAX = 3000   # Entries read at most from a folder (to not waste time in a large data folder).


def _montariSub(dosar):
	"""Mount points in the folder or below it (from /proc/mounts); [] on PC."""
	baza = os.path.realpath(dosar).rstrip("/") + "/"
	rez = []
	try:
		with open("/proc/mounts") as f:
			for rand in f:
				p = rand.split()
				if len(p) > 1:
					m = p[1].replace("\\040", " ").rstrip("/") + "/"
					if m.startswith(baza):
						rez.append(p[1])
	except (IOError, OSError):
		pass
	return rez


def _aratATema(dosar):
	"""Remaining folder looks like a theme: empty (only hidden folders and files), prev.png or a theme .xml (<skin)."""
	if os.path.isfile(os.path.join(dosar, "prev.png")):
		return True
	citite = 0
	gol = True
	for baza, dosare, fisiere in os.walk(dosar, followlinks=False):
		for f in fisiere:
			citite += 1
			if citite > CITITE_MAX:
				return False
			if f.startswith("."):
				continue
			gol = False
			if f.lower().endswith(".xml") and baza.count(os.sep) - dosar.count(os.sep) <= 2:
				try:
					with open(os.path.join(baza, f), "rb") as g:
						if b"<skin" in g.read(SEMNE_INCEPUT):
							return True
				except (IOError, OSError):
					pass
		citite += len(dosare)
		if citite > CITITE_MAX:
			return False
	return gol


def _cuPachet(nume_lista, root, radacina):
	"""Names of folders from which an installed package holds at least one path (the folder itself or something below it)."""
	baza = _caleReceptor(root, radacina).rstrip("/") + "/"
	cautate = set(nume_lista)
	rez = set()
	P = _P()
	try:
		dosar_info = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
	except Exception:
		dosar_info = P._cale(radacina, P.DOSAR_INFO)
	try:
		liste = [n for n in os.listdir(dosar_info) if n.endswith(".list")]
	except FileNotFoundError:
		return rez
	for n in liste:
		for r in P.randuri_lista(os.path.join(dosar_info, n)):
			c = r.split("\t", 1)[0].strip()
			if c.startswith(baza):
				primul = c[len(baza):].split("/", 1)[0]
				if primul in cautate:
					rez.add(primul)
	return rez


def _candidata(nume, root):
	"""Disk checks of an incomplete theme (without opkg lists)."""
	S = _S()
	if not numeBun(nume) or nume in (S.DOSAR_IMAGINE, S.IMPLICIT) or "picon" in nume.casefold():
		return False
	dosar = os.path.join(root, nume)
	if os.path.islink(dosar) or not os.path.isdir(dosar) or os.path.exists(os.path.join(dosar, "skin.xml")):
		return False
	if os.path.realpath(os.path.dirname(os.path.realpath(dosar))) != os.path.realpath(root):
		return False
	if _montariSub(dosar):
		return False
	return _aratATema(dosar)


def incomplete(root=None, radacina="/"):
	"""Names of incomplete themes under root (see above), in alphabetical order."""
	if root is None:
		root = _S().radacina()
	try:
		nume = os.listdir(root)
	except OSError:
		return []
	cand = [n for n in nume if _candidata(n, root)]
	tinute = _cuPachet(cand, root, radacina) if cand else set()
	# Include registered themes missing their entire directory for recovery only.
	lipsa = _S().temeFaraXml(root, radacina)
	return sorted((set(cand) - tinute) | set(lipsa), key=lambda x: x.lower())


def esteIncompleta(nume, root=None, radacina="/"):
	if root is None:
		root = _S().radacina()
	return _candidata(nume, root) and nume not in _cuPachet([nume], root, radacina)


def etichetaIncompleta(nume, traducere=None):
	"""Line in the theme list for an incomplete theme."""
	return "%s (%s)" % (nume, _t("incompletă", traducere))


def titluTema(nume):
	S = _S()
	return "HD Satelit" if nume == S.DOSAR_IMAGINE else nume


def _semnPlan(root, radacina):
	"""Only on worker: including in-place lists and theme changed during reading."""
	P = _P()
	conf = P.citeste_configurarea(radacina)
	info = P._cale(radacina, conf.info_dir)
	dosar_conf = P._cale(radacina, '/etc/opkg')
	cai = [P._cale(radacina, conf.status_file), dosar_conf, P._cale(radacina, '/etc/opkg.conf'), root]
	cai += [os.path.join(P._cale(radacina, conf.lists_dir), n) for n, _adresa in conf.surse]
	try:
		cai += [os.path.join(dosar_conf, n) for n in sorted(os.listdir(dosar_conf)) if n.endswith('.conf')]
	except FileNotFoundError:
		pass
	cai.append(('configurare', conf.status_file, conf.lists_dir, conf.info_dir, conf.lock_file,
		tuple(conf.surse), tuple(sorted(conf.arhitecturi.items()))))
	try:
		cai += [os.path.join(info, n) for n in sorted(os.listdir(info)) if n.endswith('.list')]
	except FileNotFoundError:
		pass
	def esec(eroare):
		raise eroare
	# AS1278 (18.12, nyakec, Ultimo 4K): the theme tree is signed by metadata only (dev, inode, size, mtime, ctime).
	# Hashing the content of every theme file twice per scan cost ~30 s with 5 large themes (~39k files) before the
	# theme list appeared; package indexes and opkg configuration keep the content signature.
	teme = []
	for baza, dosare, fisiere in os.walk(root, followlinks=False, onerror=esec):
		teme += [os.path.join(baza, n) for n in dosare + fisiere]
	def metadate(cale):
		try:
			return P._metadate_strofe(os.lstat(cale))
		except FileNotFoundError:
			return None
	return (P._generatie_strofe, tuple((c, P._semnatura_strofe(c)) if isinstance(c, str) else c for c in cai)
		+ tuple((c, metadate(c)) for c in teme))


def _proprietari(cai, radacina):
	"""Same map as TemeSuprascrise, with strict reads and common opkg cache."""
	P = _P()
	info = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
	rez = {}
	try:
		nume = sorted(n for n in os.listdir(info) if n.endswith('.list'))
	except FileNotFoundError:
		return rez
	cai = set(cai)
	for n in nume:
		for rand in P.randuri_lista(os.path.join(info, n)):
			cale = rand.split('\t', 1)[0].rstrip('/')
			if cale in cai:
				rez.setdefault(cale, []).append((n[:-5], rand))
	return rez


def planuri(nume_lista, root=None, radacina="/", activa=None, aleasa=None, traducere=None):
	"""Synchronous contract for TV/web inventory workers; plans are not kept across changes."""
	root = root if root is not None else _S().radacina()
	nume_lista = list(nume_lista)
	with _zavor_planuri:
		try:
			_verificaOpkg()
			inainte = _semnPlan(root, radacina)
			rez = _planuri(nume_lista, root, radacina, activa, aleasa, traducere)
			if inainte != _semnPlan(root, radacina):
				raise OSError('Inventarul temelor s-a schimbat in timpul citirii')
			_verificaOpkg()
			return rez
		except (OSError, ValueError) as eroare:
			_jurnal('inventar incomplet: %s' % eroare)
			return {n: dict(nume=n, poate=False, motiv=_t('Lista temelor nu poate fi verificată acum. Încearcă din nou.', traducere),
				fel=None, pachet='', activa=False, pe_ecran=False, urmatoarea='', elibereaza=0,
				dependenti=[], intrebare='', detalii=[]) for n in nume_lista}


def _planuri(nume_lista, root=None, radacina="/", activa=None, aleasa=None, traducere=None):
	"""{name: plan} for skins in the list (a single read of opkg lists and state). `activa`: folder of the skin on
	screen; `aleasa`: folder of the skin chosen for next boot. Plan: can, reason (why not), type (package, folder,
	link), package, active (on screen or chosen), pe_ecran, next (skin the receiver switches to when the skin is on screen), free (bytes),
	dependents, question, details."""
	S = _S()
	if root is None:
		root = S.radacina()
	rez = {}
	cai = {}
	for nume in nume_lista:
		if numeBun(nume):
			cai[nume] = _caleReceptor(os.path.join(root, nume, "skin.xml"), radacina)
	prop = _proprietari(cai.values(), radacina) if cai else {}
	imagine = None
	dependenti = None
	# Incomplete themes: disk checks, then opkg lists read once for all.
	incomplete_aici = set(n for n in nume_lista if n not in cai or not os.path.isfile(os.path.join(root, n, "skin.xml")))
	incomplete_aici = set(n for n in incomplete_aici if _candidata(n, root))
	if incomplete_aici:
		incomplete_aici -= _cuPachet(incomplete_aici, root, radacina)
	for nume in nume_lista:
		p = {"nume": nume, "poate": False, "motiv": "", "fel": None, "pachet": "", "activa": False, "pe_ecran": False,
			"urmatoarea": "", "elibereaza": 0, "dependenti": [], "intrebare": "", "detalii": []}
		rez[nume] = p
		if nume in (S.DOSAR_IMAGINE, S.IMPLICIT) or not numeBun(nume):
			p["motiv"] = _t("Tema HD Satelit e tema imaginii și nu se șterge.", traducere) if nume == S.DOSAR_IMAGINE \
				else _t("Tema aceasta nu se poate șterge.", traducere)
			continue
		dosar = os.path.join(root, nume)
		if os.path.islink(dosar):
			p["fel"] = FEL_LEGATURA
		elif os.path.isdir(dosar) and os.path.isfile(os.path.join(dosar, "skin.xml")):
			p["fel"] = FEL_DOSAR
		elif nume in incomplete_aici:
			p["fel"] = FEL_INCOMPLETA
		else:
			p["motiv"] = _t("Tema nu mai este pe receptor.", traducere)
			continue
		proprietar = [x[0] for x in prop.get(cai.get(nume), [])]
		if proprietar and p["fel"] == FEL_DOSAR:
			if imagine is None:
				imagine = _pacheteImagine(radacina) | PROTEJATE
			din_imagine = [x for x in proprietar if x in imagine]
			if din_imagine:
				p["motiv"] = _t("Tema %s vine cu imaginea și nu se șterge.", traducere) % nume
				continue
			teme = [x for x in proprietar if _TS().eTema(x)]
			if not teme:
				p["motiv"] = _t("Tema %s face parte din pachetul %s. Îl poți șterge din Meniu > Pluginuri și aplicații.",
					traducere) % (nume, proprietar[0])
				continue
			p["fel"] = FEL_PACHET
			p["pachet"] = teme[0]
			if dependenti is None:
				dependenti = _dependenti(radacina)
			marime = _marimePachet(teme[0], radacina, p)
			dep = sorted(set(dependenti.get(teme[0], [])))
			if dep:
				p["dependenti"] = dep
				p["motiv"] = _t("Tema %s nu se poate șterge: de ea depinde %s.", traducere) % (nume, ", ".join(dep[:3]))
				continue
			p["elibereaza"] = marime
		elif p["fel"] in (FEL_DOSAR, FEL_INCOMPLETA):
			p["elibereaza"] = _marimeDosar(dosar)
		p["poate"] = True
		p["activa"] = nume in (activa, aleasa)
		# on screen now: deleted only after interface restart with another skin (schedule, laPornire)
		p["pe_ecran"] = nume == activa
		if p["activa"]:
			alta = aleasa if aleasa and aleasa != nume and S.caleSkin(root, aleasa) else S.DOSAR_IMAGINE
			p["urmatoarea"] = alta
			if p["pe_ecran"]:
				p["intrebare"] = _t("Tema %s e folosită acum. Receptorul trece pe tema %s, repornește interfața și apoi "
					"șterge tema %s.", traducere) % (nume, titluTema(alta), nume)
			else:
				p["intrebare"] = _t("Ștergi tema %s? E aleasă pentru pornirea următoare; în locul ei rămâne tema %s.",
					traducere) % (nume, titluTema(alta))
		elif p["fel"] == FEL_INCOMPLETA:
			p["intrebare"] = _t("Ștergi ce a rămas din tema %s?", traducere) % nume
		else:
			p["intrebare"] = _t("Ștergi tema %s?", traducere) % nume
		if p["fel"] == FEL_PACHET:
			p["detalii"].append(_t("De unde: pachetul %s", traducere) % p["pachet"])
		elif p["fel"] == FEL_INCOMPLETA:
			p["detalii"].append(_t("Tema e incompletă: lipsește skin.xml, deci nu se mai poate folosi; se șterge dosarul ei.",
				traducere))
		elif p["fel"] == FEL_LEGATURA:
			p["detalii"].append(_t("De unde: legătură spre alt dosar; se scoate numai legătura", traducere))
		else:
			p["detalii"].append(_t("De unde: copiată de mână, fără pachet", traducere))
		marime = _P().marime_text(p["elibereaza"])
		if marime:
			p["detalii"].append(_t("Eliberează: %s", traducere) % marime)
	return rez


def plan(nume, root=None, radacina="/", activa=None, aleasa=None, traducere=None):
	return planuri([nume], root, radacina, activa, aleasa, traducere)[nume]


def planCurent(nume, config=None, root=None, traducere=None):
	"""plan() with on-screen theme and chosen theme read now (enigma2 thread)."""
	S = _S()
	return plan(nume, root, "/", S.numeDinValoare(S.skinPornit()) or S.DOSAR_IMAGINE, S.curent(config), traducere)


def pregateste(nume, root=None, radacina='/', activa=None, aleasa=None, traducere=None, argumente=None):
	"""On worker: theme plan and, only if necessary, full opkg plan."""
	with _zavor_planuri, _lacatOpkg(radacina):
		return _pregateste(nume, root, radacina, activa, aleasa, traducere, argumente)


def _pregateste(nume, root=None, radacina='/', activa=None, aleasa=None, traducere=None, argumente=None):
	root = root if root is not None else _S().radacina()
	inainte = _semnPlan(root, radacina)
	L = _L()
	_verificaOpkg()
	p = plan(nume, root, radacina, activa, aleasa, traducere)
	pl, eroare = None, None
	if p['poate'] and p['fel'] == FEL_PACHET and not p['pe_ecran']:
		pl, eroare = planPachet(p, catalog=_P().incarca(radacina), argumente=argumente, traducere=traducere)
	if inainte != _semnPlan(root, radacina) or L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
		raise OSError('Inventarul opkg s-a schimbat in timpul pregatirii')
	p['_generatie'] = inainte[0]
	return p, pl, eroare


def peFir(functie):
	"""Existing Twisted executor: result/error are handed over to the main thread."""
	from twisted.internet.threads import deferToThread
	try:
		return deferToThread(functie)
	except Exception:
		from twisted.internet.defer import fail
		return fail()


def acelasiPlan(vechi, nou):
	return nou.get('poate') and all(vechi.get(k) == nou.get(k) for k in
		('nume', 'fel', 'pachet', 'activa', 'pe_ecran', 'urmatoarea'))


def stergereInCurs(nume, root):
	return (os.path.abspath(root), nume) in _stergeri_rezervate


def rezervaStergere(nume, root):
	cheie = (os.path.abspath(root), nume)
	if cheie in _stergeri_rezervate:
		return False
	_stergeri_rezervate.add(cheie)
	return True


def elibereazaStergerea(nume, root):
	_stergeri_rezervate.discard((os.path.abspath(root), nume))


def rezervaLucrare(lucrare, nume, root):
	"""Keep reservation even if the window closes during opkg."""
	if not rezervaStergere(nume, root):
		return False
	def gata(fel, *date):
		if fel == 'gata':
			lucrare.lasa(gata)
			elibereazaStergerea(nume, root)
	lucrare.asculta(gata)
	if lucrare.rezultat is not None:
		gata('gata')
	return True


# ------------------------------------------------------------------ deletion

def _lasaAlegerea(nume, config=None, urmatoarea=None):
	"""skin to be deleted is no longer chosen: switches to `urmatoarea` (HDSatelit default); refusal remembered for it is cleared"""
	S = _S()
	c = S._config(config)
	if S.curent(c) == nume:
		c.skin.primary_skin.value = S.fisier(urmatoarea or S.DOSAR_IMAGINE)
		c.skin.primary_skin.save()
		try:
			from Components.config import configfile
			configfile.save()
		except ImportError:
			pass
	r = S.refuzDeSpus()
	if r and S.numeDinValoare(r.get("skin")) == nume:
		S.stergeRefuz()


def stergeDosar(nume, root=None, traducere=None, incompleta=False, radacina="/"):
	"""(good, message): only the skin folder (or only the link), after the name passed verification; nothing outside it.
	`incompleta`: folder left without skin.xml, only if it is still an incomplete skin (esteIncompleta: no package, no mounts)"""
	S = _S()
	if root is None:
		root = S.radacina()
	if not numeBun(nume) or nume == S.DOSAR_IMAGINE:
		return False, _t("Tema aceasta nu se poate șterge.", traducere)
	dosar = os.path.join(root, nume)
	try:
		# Confirmation can be older than an installation. No package folder
		# is deleted directly, even when skin.xml has disappeared.
		if _cuPachet([nume], root, radacina):
			return False, _t(_PLAN_SCHIMBAT, traducere)
		if os.path.islink(dosar):
			os.unlink(dosar)
		else:
			baza = os.path.realpath(root)
			if os.path.dirname(os.path.realpath(dosar)) != baza:
				return False, _t("Tema nu mai este pe receptor.", traducere)
			if os.path.isfile(os.path.join(dosar, "skin.xml")):
				pass
			elif not incompleta or not esteIncompleta(nume, root, radacina):
				return False, _t("Tema nu mai este pe receptor.", traducere)
			if _montariSub(dosar):
				# A disk mounted in the theme folder is not deleted with it.
				return False, _t("Tema %s nu s-a șters: în dosarul ei e montat un disc.", traducere) % nume
			shutil.rmtree(dosar)
	except OSError as eroare:
		_jurnal("%s: %s" % (dosar, eroare))
		return False, _t("Tema %s nu s-a șters: %s", traducere) % (nume, eroare.strerror or eroare)
	_jurnal("sters dosarul %s" % dosar)
	_P().invalideaza_strofe()
	return True, _t("Tema %s a fost ștearsă.", traducere) % nume


def planPachet(p, catalog=None, argumente=None, traducere=None):
	"""(Extensions plan for opkg remove, None) or (None, (message, color)); title says it is a theme."""
	L = _L()
	if catalog is None:
		# Synchronous contract remains for old callers. Interactive path
		# prepare() explicitly gives the catalog built on the worker.
		catalog = L.catalogLaZi() or L.incarcaCatalog()
	pachet = catalog._toate.get(p["pachet"])
	if pachet is None or not pachet.se_poate_sterge:
		return None, (_t("Tema nu mai este pe receptor.", traducere), "rau")
	rez, eroare = L.planStergere(catalog, pachet, argumente)
	if rez is None:
		return None, eroare
	rez["titlu"] = _t("Ștergi tema %s?", traducere) % p["nume"]
	rez["nume"] = p["nume"]
	# Theme that is not on screen does not require interface restart.
	rez["repornire"] = False
	if p.get("activa"):
		# Chosen for next startup: Extensions confirmation also says which theme remains.
		rez["nota"] = (_t("E aleasă pentru pornirea următoare; în locul ei rămâne tema %s.", traducere) %
			titluTema(p.get("urmatoarea") or _S().DOSAR_IMAGINE) + " " + (rez.get("nota") or "")).strip()
	rez["tema"] = p["nume"]
	rez['titluri'] = L.titluri(catalog)
	return rez, None


def stergeDosarAles(p, config=None, root=None, traducere=None, radacina="/"):
	"""Manually copied theme (or link), which is not on screen: if it is chosen for next startup, the choice switches first
	to the next theme, then the folder is deleted. (good, message)"""
	bun, mesaj = stergePregatit(p, root, radacina, traducere)
	if bun and p.get("activa"):
		_lasaAlegerea(p["nume"], config, p.get("urmatoarea"))
	return bun, mesaj


def stergePregatit(p, root=None, radacina='/', traducere=None):
	"""On worker: recheck after confirmation, then delete only theme data.
	Choice in config is changed separately, on main, after success.
	"""
	try:
		with _zavor_planuri, _lacatOpkg(radacina):
			_verificaOpkg()
			nou = plan(p['nume'], root, radacina,
				p['nume'] if p.get('pe_ecran') else None,
				p['nume'] if p.get('activa') and not p.get('pe_ecran') else None, traducere)
			if p.get('pe_ecran') or not acelasiPlan(p, nou) or nou['fel'] == FEL_PACHET:
				return False, _t(_PLAN_SCHIMBAT, traducere)
			return stergeDosar(p['nume'], root, traducere, p.get('fel') == FEL_INCOMPLETA, radacina)
	except OSError:
		return False, _t('Lista temelor nu poate fi verificată acum. Încearcă din nou.', traducere)


def maiEste(nume, root, fel=None):
	"""Theme is still in the list: its link or skin.xml from the folder (opkg can leave the folder with files made by the theme);
	incomplete theme: its folder."""
	dosar = os.path.join(root, nume)
	if fel == FEL_INCOMPLETA:
		return os.path.islink(dosar) or os.path.isdir(dosar)
	return os.path.islink(dosar) or os.path.isfile(os.path.join(dosar, "skin.xml"))


def dupaPachet(nume, config=None, root=None):
	"""After opkg work of a theme: if its folder is gone, the choice no longer remains on it. True if deleted."""
	S = _S()
	if root is None:
		root = S.radacina()
	if maiEste(nume, root):
		return False
	_lasaAlegerea(nume, config)
	return True


def programeaza(p, config=None, cale=None):
	"""On-screen theme: choice switches to the next theme, then the theme is remembered for startup (in this order: a
	shutdown between the two leaves the theme undeleted, not the receiver on a missing theme). True if written."""
	_lasaAlegerea(p["nume"], config, p.get("urmatoarea"))
	S = _S()
	ok = S._scrieJson(cale or STARE, {"nume": p["nume"], "fel": p["fel"], "pachet": p.get("pachet", ""), "incercari": 0})
	_jurnal("tema %s se sterge la pornirea urmatoare (%s)" % (p["nume"], ok))
	return ok


def deSters(cale=None):
	d = _S()._citesteJson(cale or STARE)
	return d if d and numeBun(d.get("nume")) else None


def _uita(cale=None):
	_S()._sterge(cale or STARE)


def anuntaPeTv(text, eroare=False):
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	Notifications.AddPopup(text, MessageBox.TYPE_ERROR if eroare else MessageBox.TYPE_INFO, 0 if eroare else 20,
		"hds_tema_stearsa")


def laPornire(anunta=None, root=None, radacina="/", cale=None, pornit=None, traducere=None, porneste=None):
	"""Extension SkinSelector, at session start: remembered skin is deleted now, with the image skin on screen.
	`pornit`: folder of the skin on screen (default skin.py); `start(plan, done)`: opkg work (default Work). Returns
	what was done: None, "canceled", "folder", "package", "given up", "busy"."""
	S = _S()
	cale = cale or STARE
	d = deSters(cale)
	if d is None:
		if os.path.exists(cale):
			_uita(cale)
		return None
	anunta = anunta or anuntaPeTv
	nume = d["nume"]
	if pornit is None:
		pornit = S.numeDinValoare(S.skinPornit()) or S.DOSAR_IMAGINE
	if pornit == nume:
		# Theme was chosen again before restart: deletion is no longer requested.
		_jurnal("tema %s e iar pe ecran: nu se mai sterge" % nume)
		_uita(cale)
		return "anulat"
	if root is None:
		root = S.radacina()
	if not maiEste(nume, root, d.get("fel")):
		_uita(cale)
		anunta(_t("Tema %s a fost ștearsă.", traducere) % nume)
		return "dosar"
	incercari = int(d.get("incercari") or 0) + 1
	if incercari > INCERCARI_MAX:
		_uita(cale)
		anunta(_t("Tema %s nu s-a putut șterge la pornire. Încearcă din nou din Aspectul ecranelor.", traducere) % nume, True)
		return "renuntat"
	d["incercari"] = incercari
	S._scrieJson(cale, d)
	p = plan(nume, root, radacina, pornit, None, traducere)
	if not p["poate"]:
		_uita(cale)
		anunta(_t("Tema %s nu s-a șters: %s", traducere) % (nume, p["motiv"]), True)
		return "renuntat"
	if p["fel"] != FEL_PACHET:
		bun, mesaj = stergeDosar(nume, root, traducere, p["fel"] == FEL_INCOMPLETA, radacina)
		_uita(cale)
		anunta(mesaj, not bun)
		return "dosar"
	L = _L()
	motiv = L.motivOcupat(None)
	if motiv is not None:
		_jurnal("opkg ocupat la pornire: tema %s ramane de sters (%s)" % (nume, motiv[0]))
		return "ocupat"
	pl, eroare = planPachet(p, traducere=traducere)
	if pl is None:
		_uita(cale)
		anunta(_t("Tema %s nu s-a șters: %s", traducere) % (nume, eroare[0]), True)
		return "renuntat"

	def gata(rezultat):
		_uita(cale)
		if rezultat and rezultat.get("reusit"):
			anunta(_t("Tema %s a fost ștearsă.", traducere) % nume)
		else:
			anunta(_t("Tema %s nu s-a șters: %s", traducere) % (nume, (rezultat or {}).get("stare") or ""), True)

	(porneste or _pornesteLucrarea)(pl, gata)
	return "pachet"


def _pornesteLucrarea(pl, gata):
	"""Opkg work of Extensions (also visible on the web page); `gata(rezultat)` at the end"""
	L = _L()
	try:
		from Components.PluginComponent import plugins
	except ImportError:
		plugins = None
	l = L.pornesteLucrarea(pl, plugins=plugins, din_web=False)

	def asculta(fel, *date):
		if fel == "gata":
			l.lasa(asculta)
			gata(l.rezultat)
	l.asculta(asculta)
	return l
