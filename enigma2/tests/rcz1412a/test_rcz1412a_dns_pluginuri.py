# -*- coding: utf-8 -*-
"""RCZ1412A (14.12.2026): un plugin care cere iar acelasi nume nu mai asteapta inca o data rezolvarea deja depasita.

Dovada din rapoarte (rapoarte-cauze.json 14.12 05:30, 0.8.0): firul interfetei in threading.wait <-
Components/HdsTermenPluginuri.py _getaddrinfo <- ActionMap.action, 3,2 s mediu, 6 receptoare. Fiecare cerere a
pluginului (bucla pe adrese, reincercari) astepta TERMEN_S (1 s) cat rezolvarea depasita inca astepta serverul.

Proba: rezolvatorul fals asteapta LENT s; pluginul (Plugins.Extensions.ProbaRcz1412a, pe firul principal) cere de 5 ori
acelasi nume. Inainte (ca7ef96cc): 5 x TERMEN. Dupa: prima asteapta TERMEN, celelalte raspund pe loc; dupa sosire
raspunsul vine din memorie; un singur apel spre DNS.

Rulare: py -3.12 -X utf8 tests/rcz1412a/test_rcz1412a_dns_pluginuri.py   (HDS_MODUL=<alt HdsTermenPluginuri.py>)
"""
import importlib.util
import os
import socket
import time
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
MODUL = os.environ.get("HDS_MODUL") or os.path.join(AICI, "..", "..", "lib", "python", "Components", "HdsTermenPluginuri.py")
LENT = 1.0
TERMEN = 0.2
REZULTAT = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.8", 443))]
PLUGIN = '''
def cere(m, n):
	rez = []
	for _ in range(n):
		try:
			rez.append(m._getaddrinfo("api.exemplu.ro", 443))
		except Exception as e:
			rez.append(e)
	return rez
'''


class DnsPluginuri(unittest.TestCase):
	def test_reincercarile_nu_mai_asteapta(self):
		spec = importlib.util.spec_from_file_location("HdsTermenPluginuri_rcz1412a", MODUL)
		m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(m)
		chemari = []

		def lent(*a):
			chemari.append(a)
			time.sleep(LENT)
			return list(REZULTAT)
		m._dnsOriginal = lent
		m.TERMEN_S = TERMEN
		p = {"__name__": "Plugins.Extensions.ProbaRcz1412a.plugin"}
		exec(compile(PLUGIN, "/usr/lib/enigma2/python/Plugins/Extensions/ProbaRcz1412a/plugin.py", "exec"), p)
		inceput = time.monotonic()
		rez = p["cere"](m, 5)
		durata = time.monotonic() - inceput
		print("5 cereri ale pluginului cat DNS-ul asteapta: %.2f s (%s)" % (durata, ", ".join(type(r).__name__ for r in rez)))
		self.assertTrue(all(isinstance(r, socket.gaierror) for r in rez))
		self.assertLess(durata, TERMEN + 0.2, "fiecare cerere a asteptat din nou")
		time.sleep(LENT + 0.2)
		inceput = time.monotonic()
		rez = p["cere"](m, 1)[0]
		self.assertEqual(rez, REZULTAT)
		self.assertLess(time.monotonic() - inceput, 0.05)
		self.assertEqual(len(chemari), 1)


if __name__ == "__main__":
	print("modul:", os.path.abspath(MODUL))
	unittest.main(verbosity=2)
