# Modified by moneasoftware.com and hdsatelit.com, 2026
# the implementation here is a bit crappy.
import time
import threading
from .Directories import resolveFilename, SCOPE_CONFIG

PERCENTAGE_START = 50
PERCENTAGE_END = 100

profile_start = time.time()

profile_data = {}
_bara = [None]
total_time = 1
profile_file = None
_progres = None
_semnalProgres = threading.Event()
_firProgres = None
_inchisProgres = False


def _scrieProgres():
	while True:
		_semnalProgres.wait()
		_semnalProgres.clear()
		if _inchisProgres:
			return
		valoare = _progres
		try:
			with open("/proc/progress", "w") as f:
				f.write("%d \n" % valoare)
		except OSError:
			pass


def _cereProgres(valoare):
	global _progres, _firProgres
	if _inchisProgres:
		return
	_progres = valoare
	if _firProgres is None:
		try:
			t = threading.Thread(target=_scrieProgres, name="HdsProgresPornire", daemon=True)
			t.start()
			_firProgres = t
		except Exception:
			return
	_semnalProgres.set()

try:
	profile_old = open(resolveFilename(SCOPE_CONFIG, "profile"), "r").readlines()

	t = None
	for line in profile_old:
		(t, id) = line[:-1].split('\t')
		t = float(t)
		total_time = t
		profile_data[id] = t
except:
	print("no profile data available")

try:
	profile_file = open(resolveFilename(SCOPE_CONFIG, "profile"), "w")
except IOError:
	print("WARNING: couldn't open profile file!")


def _inchideProfil(eroare=None, peFir=False):
	global profile_file
	fisier, profile_file = profile_file, None
	if fisier is not None and peFir and eroare is None:
		# MNV1812A (18.12.2026): closing the rewritten profile file waits for the flash (ext4 flushes a file truncated and
		# rewritten when it is closed); on Viper 4K V20 the interface thread stayed in close() 0,25-4 s right after the
		# interface appeared (canaries CNR1812A/MNV1812A: the first key waited 1,3-2,9 s). Closed on its own thread.
		try:
			threading.Thread(target=_inchideFisier, args=(fisier,), name="HdsProfilInchis", daemon=True).start()
			return
		except Exception:
			pass
	if fisier is not None:
		try:
			fisier.close()
		except OSError as exceptie:
			if eroare is None:
				eroare = exceptie
	if eroare is not None:
		print("[Profile] jurnalul timpilor nu se poate scrie: %s" % eroare)


def _inchideFisier(fisier):
	try:
		fisier.close()
	except OSError as eroare:
		print("[Profile] jurnalul timpilor nu se poate scrie: %s" % eroare)


def profile(id):
	# HDSatelit 0.8.x (BOOT1): each step also reaches the bar on the boot screen (Components/HdsBaraPornire.py); without
	# the bar's help (/run/hds-bara-pornire missing) it does nothing
	if _bara[0] is None:
		try:
			from Components import HdsBaraPornire
			_bara[0] = HdsBaraPornire.pas
		except Exception:
			_bara[0] = False
	if _bara[0]:
		_bara[0](id)
	now = time.time() - profile_start
	if profile_file:
		try:
			profile_file.write("%.2f\t%s\n" % (now, id))
		except OSError as eroare:
			_inchideProfil(eroare)

	if id in profile_data:
		t = profile_data[id]
		perc = t * (PERCENTAGE_END - PERCENTAGE_START) / total_time + PERCENTAGE_START
		_cereProgres(perc)

def profile_final():
	global _inchisProgres
	_inchisProgres = True
	_semnalProgres.set()
	_inchideProfil(peFir=True)
