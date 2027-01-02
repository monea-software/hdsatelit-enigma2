# SPDX-License-Identifier: GPL-2.0-only
"""Spider X only. Pass one coherent local snapshot to the playback process."""

import json
import os
import subprocess
import tempfile
import time

CALE = "/run/hds-spider-service.json"
OPRIT = "/run/hds-spiderx4k.off"	# written by the supervisor of the player when it has no more starts
FARA_IMAGINE = "/run/hds-spiderx4k.picture"	# written by the adapter when the decoder refuses a channel or shows nothing
RAPORT = "/usr/bin/hds-raport.sh"


def date(nav, I, volum, repaus):
	rez = {"volume": int(volum.getVolume()), "muted": bool(volum.isMuted()), "inStandby": bool(repaus)}
	service = None if repaus else nav.getCurrentService()
	info = service.info() if service else None
	def nume(k):
		try:
			n = info.getInfo(getattr(I, k))
			if k == "sNamespace" and n < -3:
				return n & 0xffffffff
			return max(0, n)
		except (AttributeError, TypeError, RuntimeError):
			return 0
	d = {k: nume(v) for k, v in (("namespace", "sNamespace"), ("tsid", "sTSID"),
		("sid", "sSID"), ("pmtpid", "sPMTPID"), ("vpid", "sVideoPID"),
		("apid", "sAudioPID"), ("width", "sVideoWidth"), ("height", "sVideoHeight"))}
	d["iswidescreen"] = nume("sAspect") in (3, 4, 7, 8, 11, 12, 15, 16)
	return {"statusinfo": rez, "getcurrent": {"info": d}}


class Stare:
	def __init__(self, cale=CALE):
		self.cale, self.ultima, self.timp = cale, None, 0

	def scrie(self, d):
		acum = time.monotonic()
		if self.ultima == d and acum - self.timp < 3:
			return
		tmp = tempfile.NamedTemporaryFile(mode="w", dir=os.path.dirname(self.cale), delete=False)
		try:
			with tmp:
				json.dump(dict(d, pid=os.getpid(), timp=acum), tmp, separators=(",", ":"))
			os.replace(tmp.name, self.cale)
		except BaseException:
			try:
				os.unlink(tmp.name)
			except OSError:
				pass
			raise
		self.ultima, self.timp = d, acum

	def sterge(self):
		try:
			os.unlink(self.cale)
		except OSError:
			pass
		self.ultima = None


class Legatura:
	def __init__(self, nav):
		from enigma import eTimer
		self.nav, self.stare = nav, Stare()
		self.spus = {}
		self.urmatoarea = 0
		self.raport, self.raport_dupa = None, 0
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.ceas.start(350, False)

	def actualizeaza(self):
		from enigma import eDVBVolumecontrol, iServiceInformation
		import Screens.Standby
		try:
			self.stare.scrie(date(self.nav, iServiceInformation, eDVBVolumecontrol.getInstance(),
				bool(Screens.Standby.inStandby)))
		except (OSError, RuntimeError, TypeError, AttributeError, ValueError):
			self.stare.sterge()
		if time.monotonic() >= self.urmatoarea:
			self.urmatoarea = time.monotonic() + 5
			try:
				self.spune_oprit()
			except Exception as e:		# a message must never stop the interface
				print("[HdsRedareSpider] message: %r" % (e,))

	def spune_oprit(self, oprit=OPRIT, fara_imagine=FARA_IMAGINE):
		"""One message for one stop or one channel without picture: otherwise there is only a black screen. The report leaves at once."""
		for cale in (oprit, fara_imagine):
			try:
				semn = os.stat(cale).st_mtime_ns
			except OSError:
				self.spus.pop(cale, None)
				continue
			if semn == self.spus.get(cale):
				continue
			self.spus[cale] = semn
			self.trimite_cauza()
			from Screens.MessageBox import MessageBox
			from Tools.Notifications import AddPopup
			if cale == oprit:
				AddPopup(_("Programul de redare nu a pornit. Revino la imaginea din locul anterior."), MessageBox.TYPE_ERROR, 0, "HdsRedareSpider")
			else:
				AddPopup(_("Imaginea nu a pornit. Receptorul ne trimite singur cauza."), MessageBox.TYPE_INFO, 15, "HdsRedareSpiderImagine")

	def trimite_cauza(self):
		"""The usual report of a channel without picture, now and not after its own wait; at most one in ten minutes."""
		acum = time.monotonic()
		if self.raport is not None and self.raport.poll() is None or acum < self.raport_dupa or not os.path.isfile(RAPORT):
			return
		self.raport_dupa = acum + 600
		try:
			self.raport = subprocess.Popen(["/bin/sh", RAPORT, "raport", "fara-imagine"], env=dict(os.environ, HDS_RAPORT_MOTIV="redare", HDS_RAPORT_DECLANSARE="automata"),
				stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
		except OSError as e:
			print("[HdsRedareSpider] report: %s" % e)

	def inchide(self):
		self.ceas.stop()
		self.ceas.callback.remove(self.actualizeaza)
		self.stare.sterge()
