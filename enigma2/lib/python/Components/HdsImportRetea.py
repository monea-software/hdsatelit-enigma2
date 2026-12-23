# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImportRetea.py: network from another image's copy, applied after import (Components/HdsImportSurse.incheie_importul),
# on the wire enigma2, through the same functions as the image's network screens: HdsRetea.aplicaPlaca and scrieDns for
# cable (iNetwork attributes, ifdown / ifup, /etc/network/interfaces, /etc/resolv.conf) and HdsWlan.ConectareWlan for
# Wi-Fi (network block in wpa_supplicant.conf, board restarted, waiting for connection and address). The plan comes
# from HdsImportExtra.citeste_retea: connection type (DHCP or fixed address) on cable and Wi-Fi and the Wi-Fi network.
# The copy's cable board runs on the receiver's first cable board, the Wi-Fi one on the first Wi-Fi board.
#
# Steps: current connection test (iNetwork.checkNetworkState: 3 addresses from the internet), remembered network files,
# cable, Wi-Fi, then test: a configured board must be active (connected and with an address) in TERMEN_ADRESA_S, and if the
# internet worked before, it must work now (HdsRetea.confirmed). Otherwise, the previous files are restored and the network
# restarts (iNetwork.restartNetwork): the receiver returns by itself to what it was. Nothing appears on the TV; the result
# (without password) goes into the import summary and the web. The Wi-Fi password is not written in the log: it only passes
# into ConectareWlan, which forgets it after making the network block.
#
# The module imports nothing from enigma2 at load: PC tests provide a fake network (R), connection, clock, and
# board status.

import os

FISIERE = ("/etc/network/interfaces", "/etc/resolv.conf", "/etc/wpa_supplicant.conf")
TERMEN_ADRESA_S = 40
PAS_MS = 2000


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsImportRetea] %s" % text)


def _citeste(cale):
	try:
		with open(cale, "rb") as f:
			return f.read()
	except (IOError, OSError):
		return None


def aplica(plan, gata, **optiuni):
	"""Starts applying the plan; ready({"brought": bool, "returned": bool, "messages": [texts]}) comes once, on
	thread enigma2. Returns AplicareRetea (kept alive by itself until the end)."""
	a = AplicareRetea(plan, gata, **optiuni)
	a.porneste()
	return a


_VII = []


class AplicareRetea(object):

	def __init__(self, plan, gata, R=None, conectare=None, timer=None, stare=None, fisiere=FISIERE,
			scrie_inapoi=None, este_wifi=None):
		self.plan = plan or {}
		self.gata = gata
		self.R = R
		self.conectare = conectare
		self.timer = timer
		self.stare = stare
		self.fisiere = fisiere
		self.scrie_inapoi = scrie_inapoi
		self.este_wifi = este_wifi
		self.copii = {}
		self.placi = []
		self.internet_inainte = False
		self.secunde = 0
		self.mesaje = []
		self.terminat = False
		self.ceas = None
		self.wlan = None

	# ---- tools
	def net(self):
		if self.R is None:
			from Components.Network import iNetwork
			self.R = iNetwork
		return self.R

	def _wifi(self, placa):
		if self.este_wifi is not None:
			return self.este_wifi(placa)
		try:
			if self.net().isWirelessInterface(placa):
				return True
		except Exception:
			pass
		return os.path.exists("/sys/class/net/%s/wireless" % placa) or os.path.exists("/sys/class/net/%s/phy80211" % placa)

	def _stare(self, placa):
		if self.stare is not None:
			return self.stare(placa)
		from Components import HdsRetea
		return HdsRetea.stareAdaptor(placa, self.net().getAdapterAttribute(placa, "ip"))

	def _ceas(self, functie):
		if self.timer is not None:
			t = self.timer()
		else:
			from enigma import eTimer
			t = eTimer()
		t.callback.append(functie)
		return t

	# ---- steps
	def porneste(self):
		_VII.append(self)
		try:
			from Components import HdsRetea
			placi = list(HdsRetea.adaptoare(self.net()))
		except Exception as eroare:
			_jurnal("plăcile: %s" % eroare.__class__.__name__)
			placi = []
		self.cablu = next((p for p in placi if not self._wifi(p)), None)
		self.wifi = next((p for p in placi if self._wifi(p)), None)
		for cale in self.fisiere:
			self.copii[cale] = _citeste(cale)
		try:
			self.net().checkNetworkState(self._inainte)
		except Exception as eroare:
			_jurnal("proba de dinainte: %s" % eroare.__class__.__name__)
			self._inainte(3)

	def _inainte(self, esecuri):
		from Components import HdsRetea
		self.internet_inainte = HdsRetea.confirmat(esecuri)
		self._aplica_cablu()

	def _aplica_cablu(self):
		d = self.plan.get("cablu")
		if not d:
			self._aplica_wifi()
			return
		if self.cablu is None:
			self.mesaje.append(_("Receptorul nu are placă de rețea pe cablu; setările cablului din copie au rămas deoparte."))
			self._aplica_wifi()
			return
		from Components import HdsRetea
		R = self.net()
		self.placi.append(self.cablu)
		_jurnal("cablul pe %s: %s" % (self.cablu, "dhcp" if d["dhcp"] else "adresă fixă"))
		if not d["dhcp"] and self.plan.get("dns"):
			HdsRetea.scrieDns(self.plan["dns"], R)
		HdsRetea.aplicaPlaca(self.cablu, True, d["dhcp"], d["ip"], d["masca"], None if d["dhcp"] else d.get("poarta"),
			R.getAdapterAttribute(self.cablu, "up"), self._dupa_cablu, R)

	def _dupa_cablu(self, ok=True):
		if not self.terminat:
			self._aplica_wifi()

	def _aplica_wifi(self):
		d = self.plan.get("wifi")
		if not d:
			self._verifica()
			return
		retea = d.get("retea")
		if self.wifi is None:
			self.mesaje.append(_("Receptorul nu are placă Wi-Fi; rețeaua Wi-Fi din copie a rămas deoparte."))
			self._uita()
			self._verifica()
			return
		R = self.net()
		self.placi.append(self.wifi)
		R.setAdapterAttribute(self.wifi, "dhcp", d["dhcp"])
		if not d["dhcp"]:
			R.setAdapterAttribute(self.wifi, "ip", d["ip"])
			R.setAdapterAttribute(self.wifi, "netmask", d["masca"])
			if d.get("poarta"):
				R.setAdapterAttribute(self.wifi, "gateway", d["poarta"])
			if self.plan.get("dns") and not (self.plan.get("cablu") and not self.plan["cablu"]["dhcp"]):
				from Components import HdsRetea
				HdsRetea.scrieDns(self.plan["dns"], R)
		_jurnal("Wi-Fi pe %s: %s" % (self.wifi, "dhcp" if d["dhcp"] else "adresă fixă"))
		fabrica = self.conectare
		if fabrica is None:
			from Components.HdsWlan import ConectareWlan as fabrica
		self.wlan = fabrica(self.wifi, retea.ssid, retea.securitate, retea.parola, retea.ascunsa,
			show=lambda text: None, finished=self._dupa_wifi, network=R)
		self._uita()
		self.wlan.begin()

	def _uita(self):
		"""The password no longer stays in the plan after it has reached ConectareWlan."""
		d = self.plan.get("wifi") or {}
		retea = d.get("retea")
		if retea is not None:
			retea.parola = None
		d["retea"] = None

	def _dupa_wifi(self, rezultat):
		if self.terminat:
			return
		if not rezultat:
			self._intoarce(_("Receptorul nu s-a putut lega la rețeaua Wi-Fi din copie."))
			return
		self._verifica()

	def _verifica(self):
		if not self.placi:
			self._termina(False, False)
			return
		self.secunde = 0
		self.ceas = self._ceas(self._pas)
		self.ceas.start(PAS_MS, False)

	def _pas(self):
		if self.terminat:
			return
		self.secunde += PAS_MS // 1000
		activa = False
		for placa in self.placi:
			try:
				activa = activa or bool(self._stare(placa).get("activa"))
			except Exception:
				pass
		if activa:
			self.ceas.stop()
			try:
				self.net().checkNetworkState(self._dupa_proba)
			except Exception:
				self._dupa_proba(0)
			return
		if self.secunde >= TERMEN_ADRESA_S:
			self.ceas.stop()
			self._intoarce(_("Cu setările de rețea din copie receptorul nu a primit adresă."))

	def _dupa_proba(self, esecuri):
		if self.terminat:
			return
		from Components import HdsRetea
		if HdsRetea.confirmat(esecuri) or not self.internet_inainte:
			self._termina(True, False)
		else:
			self._intoarce(_("Cu setările de rețea din copie receptorul nu mai ajungea la internet."))

	def _intoarce(self, motiv):
		"""Previous network files put back and network started again with them."""
		self.mesaje.append(motiv)
		if self.wlan is not None:
			try:
				self.wlan.stop()
			except Exception:
				pass
		scrie = self.scrie_inapoi
		if scrie is None:
			from Components.HdsWlan import writeBack as scrie
		for cale, date in self.copii.items():
			scrie(cale, date, cale.endswith("wpa_supplicant.conf"))
		_jurnal("rețeaua din copie nu a mers; fișierele de dinainte sunt la loc")
		try:
			self.net().restartNetwork(lambda *_a: self._termina(False, True))
		except Exception as eroare:
			_jurnal("repornirea rețelei: %s" % eroare.__class__.__name__)
			self._termina(False, True)

	def _termina(self, adus, intors):
		if self.terminat:
			return
		self.terminat = True
		if self.ceas is not None:
			self.ceas.stop()
		mesaje = list(self.mesaje)
		if adus:
			from Components import HdsImportExtra
			texte = HdsImportExtra.descriere_retea(dict((k, self.plan.get(k)) for k in ("cablu", "wifi")
				if (k == "cablu" and self.cablu and self.plan.get(k)) or (k == "wifi" and self.wifi and self.plan.get(k))))
			mesaje.append(_("Rețeaua din copie: %s.") % "; ".join(texte))
		elif intors:
			mesaje.append(_("Am pus la loc rețeaua de dinainte."))
		rez = {"adus": bool(adus), "intors": bool(intors), "mesaje": mesaje}
		if self in _VII:
			_VII.remove(self)
		try:
			self.gata(rez)
		except Exception as eroare:
			_jurnal("după rețea: %s" % eroare.__class__.__name__)
