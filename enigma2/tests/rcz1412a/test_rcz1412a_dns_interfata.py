# -*- coding: utf-8 -*-
"""RCZ1412A (14.12.2026): numele cerute de pe firul interfetei se rezolva cu termen, nu cat asteapta serverul DNS.

Dovada din rapoarte (rapoarte-cauze.json 14.12 05:30, 0.8.0): firul principal ocupat 6-10 s in socket.getaddrinfo <-
Components/HdsReteaInterfata.py:95 _dnsCuTermen <- ActionMap.action / HdsCautareTema.apel / urllib urlopen / requests,
14 receptoare, 30 de evenimente; jurnalul: fir principal S in poll_schedule_timeout, procesor 8% (asteapta DNS-ul).
Linia 95 e ramura „fara termen”: pe firul interfetei termenul era numai pentru pluginurile din _MODULE_LENTE.

Proba: rezolvatorul fals asteapta LENT s (ca un DNS care nu raspunde), apelul vine din codul imaginii
(Components.HdsExtensiiLucru) pe firul principal.
Inainte (ca7ef96cc): apelul tine firul LENT s. Dupa: eroare EAI_AGAIN la TERMEN_S; al doilea apel, cat rezolvarea inca
asteapta, raspunde pe loc; dupa sosire raspunsul e tinut minte (a doua incercare il primeste pe loc); o eroare a
serverului se repeta pe loc EROARE_DNS_S. Adresele numerice si celelalte fire merg direct, ca inainte.

Rulare: py -3.12 -X utf8 tests/rcz1412a/test_rcz1412a_dns_interfata.py
        (HDS_MODUL=<alt HdsReteaInterfata.py> pentru proba pe codul vechi)
"""
import importlib.util
import os
import socket
import threading
import time
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
MODUL = os.environ.get("HDS_MODUL") or os.path.join(AICI, "..", "..", "lib", "python", "Components", "HdsReteaInterfata.py")
LENT = 1.2
TERMEN = 0.3
REZULTAT = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.7", 80))]


class Rezolvator:
	def __init__(self):
		self.chemari = []
		self.eroare = None

	def __call__(self, *args, **kwargs):
		self.chemari.append((args, threading.get_ident()))
		gazda = args[0] if args else kwargs.get("host")
		if gazda in ("192.0.2.9", "::1"):
			return list(REZULTAT)
		time.sleep(LENT)
		if self.eroare is not None:
			raise self.eroare
		return list(REZULTAT)


COD = '''
def cere(m, gazda):
	return m._dnsCuTermen(gazda, 80, 0, 1)
'''


def _incarca():
	spec = importlib.util.spec_from_file_location("HdsReteaInterfata_rcz1412a_%d" % time.monotonic_ns(), MODUL)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	m._dnsOriginal = Rezolvator()
	m.TERMEN_S = TERMEN
	cod = {"__name__": "Components.HdsExtensiiLucru"}
	exec(compile(COD, "/usr/lib/enigma2/python/Components/HdsExtensiiLucru.py", "exec"), cod)
	return m, cod["cere"]


def _cronometreaza(f, *args):
	inceput = time.monotonic()
	try:
		return f(*args), time.monotonic() - inceput
	except socket.gaierror as e:
		return e, time.monotonic() - inceput


class DnsInterfata(unittest.TestCase):
	def test_1_nu_tine_firul_cat_asteapta_dns(self):
		m, cere = _incarca()
		rez, durata = _cronometreaza(cere, m, "server.exemplu.ro")
		print("primul apel pe interfata: %.2f s, %s" % (durata, type(rez).__name__))
		self.assertLess(durata, TERMEN + 0.25, "firul interfetei a asteptat serverul DNS")
		self.assertIsInstance(rez, socket.gaierror)
		rez, durata = _cronometreaza(cere, m, "server.exemplu.ro")
		print("al doilea apel cat rezolvarea inca asteapta: %.2f s" % durata)
		self.assertLess(durata, 0.1)
		self.assertIsInstance(rez, socket.gaierror)
		time.sleep(LENT + 0.2)
		rez, durata = _cronometreaza(cere, m, "server.exemplu.ro")
		print("dupa sosirea raspunsului: %.3f s, %s" % (durata, rez if isinstance(rez, socket.gaierror) else rez[0][4]))
		self.assertEqual(rez, REZULTAT)
		self.assertLess(durata, 0.05)
		self.assertEqual(len(m._dnsOriginal.chemari), 1, "o singura intrebare spre DNS")

	def test_2_eroarea_serverului_se_repeta_pe_loc(self):
		m, cere = _incarca()
		m._dnsOriginal.eroare = socket.gaierror(socket.EAI_NONAME, "Name or service not known")
		_cronometreaza(cere, m, "nu.exista.ro")
		time.sleep(LENT + 0.2)
		rez, durata = _cronometreaza(cere, m, "nu.exista.ro")
		print("eroarea DNS tinuta minte: %.3f s, %s" % (durata, rez))
		self.assertIsInstance(rez, socket.gaierror)
		self.assertEqual(rez.args[0], socket.EAI_NONAME)
		self.assertLess(durata, 0.05)
		self.assertEqual(len(m._dnsOriginal.chemari), 1)

	def test_4_dns_lent_da_raspunsul_vechi(self):
		# un nume care mergea nu devine eroare pe un receptor cu DNS mai lent decat termenul: dupa ce memoria a expirat,
		# interfata primeste raspunsul de data trecuta, iar cel nou il inlocuieste cand soseste
		m, cere = _incarca()
		m._dnsCache[(("server.lent.ro", 80, 0, 1), ())] = (time.monotonic() - m.VALABIL_DNS_S - 5, tuple(REZULTAT))
		rez, durata = _cronometreaza(cere, m, "server.lent.ro")
		print("DNS lent, raspuns expirat in memorie: %.2f s, %s" % (durata, type(rez).__name__))
		self.assertEqual(rez, REZULTAT)
		self.assertLess(durata, TERMEN + 0.25)
		rez, durata = _cronometreaza(cere, m, "server.lent.ro")
		self.assertEqual(rez, REZULTAT)
		self.assertLess(durata, 0.05)

	def test_3_numeric_si_alte_fire_neschimbate(self):
		m, cere = _incarca()
		rez, durata = _cronometreaza(cere, m, "192.0.2.9")
		self.assertEqual(rez, REZULTAT)
		self.assertEqual(m._dnsOriginal.chemari[-1][1], threading.get_ident(), "adresa numerica: direct, pe acelasi fir")
		rezultate = []
		t = threading.Thread(target=lambda: rezultate.append(_cronometreaza(cere, m, "alt.exemplu.ro")))
		t.start()
		t.join()
		rez, durata = rezultate[0]
		print("alt fir: %.2f s (asteapta DNS-ul, ca inainte)" % durata)
		self.assertEqual(rez, REZULTAT)
		self.assertGreaterEqual(durata, LENT - 0.05)


if __name__ == "__main__":
	print("modul:", os.path.abspath(MODUL))
	unittest.main(verbosity=2)
