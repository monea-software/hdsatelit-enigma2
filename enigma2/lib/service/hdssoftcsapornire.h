/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdssoftcsapornire.h: hotararea pornirii devreme a buclei SoftCSA (0.7.4), fara nimic din enigma2, ca sa se poata
 * proba pe PC (teste/test_softcsa_pornire_074.py o compileaza si o ruleaza).
 *
 * DE CE: pe un canal CSA-ALT drumul obisnuit porneste intai decodorul pe placa (cu PID-urile tinute minte, la acordare),
 * asteapta PMT-ul si ECM-ul, apoi elibereaza decodorul si face altul pe demuxul buclei (servicedvb.cpp, softCsaSwitch).
 * Masurat pe Octagon SF8008 (11.11.2026): Sky Nature cu imagine la 1432 ms, fata de 794 ms pe un canal descifrat de placa.
 * Cand nucleul stie deja canalul CSA-ALT (ECM-ul lui analizat de la pornirea interfetei, cu modul ECM tinut minte:
 * eDVBCSASession::cachedCsaAlt = 1), bucla porneste odata cu primul program si decodorul se face direct pe ea.
 *
 * CAND DA (toate): canalul viu al ferestrei principale (nu fisier, nu flux, nu timeshift), inca fara decodor si fara
 * sesiune, stiut CSA-ALT din ECM (1; nu 2 = numai cuvinte venite fara ECM analizat, nici -1 sau 0), cu un CAID VideoGuard
 * in program, descifrarea in software gata (biblioteca, modulul cu protocolul 3 si cuvintele extinse), niciun modul CI
 * pus pe serviciu si un receptor pe care pornirea devreme e voie (placa). Altfel ramane drumul de azi.
 *
 * SCS0612A (06.12.2026, asistenta AS559, Vu+ Solo2 cu 0.8.0): pornirea devreme numai pe HiSilicon (placa = true numai sub
 * HAVE_HISILICON, in servicedvb.cpp). Pe Broadcom receptorul a cazut la fiecare trezire din standby pe un canal CSA-ALT
 * stiut (3 din 3): Oops in driverul Vu+ (NEXUS_Playpump_ClosePidChannel <- bcm7335_demux_release_priv, memorie eliberata)
 * la 0,27 s dupa ce decodorul a pornit (dedus din jurnal: pornirea devreme, canalul era stiut CSA-ALT in acelasi proces si
 * decodorul a pornit o data, fara VIDEO_STOP inainte). Drumul obisnuit (decodorul intai pe placa, oprit cu VIDEO_STOP si
 * AUDIO_STOP, apoi bucla) a mers pe acelasi receptor la fiecare zap; pornirea devreme n-a fost vazuta niciodata mergand pe
 * un Broadcom. Acolo bucla isi elibereaza decodorul fara opriri (iTSMPEGDecoder::freeDecoder), iar driverul pare sa ramana
 * cu urma playpump-ului vechi; cauza exacta din driver nu e dovedita, deci garda e pe tot Broadcom-ul.
 *
 * Scris de la zero pentru imaginea HD Satelit.
 */
#ifndef __lib_service_hdssoftcsapornire_h
#define __lib_service_hdssoftcsapornire_h

#include <stdint.h>

namespace hdssoftcsa
{

/* CSA-ALT exista numai la VideoGuard (CAID 0x09xx) */
inline bool videoGuard(uint16_t caid)
{
	return (caid >> 8) == 0x09;
}

/* PID-ul ECM din PMT; in programul din PID-urile tinute minte nu se stie (-1) */
inline bool pidEcmBun(int pid)
{
	return pid > 0 && pid < 0x1fff;
}

struct Pornire
{
	bool principal;   /* fereastra principala */
	bool fisier;      /* inregistrare sau fisier */
	bool flux;        /* flux http */
	bool timeshift;   /* bufferul timeshift se reda */
	bool decodor;     /* decodorul exista deja */
	bool sesiune;     /* sesiunea SoftCSA exista deja */
	int csa_alt;      /* eDVBCSASession::cachedCsaAlt: -1 nestiut, 0 nu, 1 CSA-ALT */
	bool videoguard;  /* programul are un CAID VideoGuard (din PMT sau din lista de canale) */
	bool gata;        /* eDVBCAHandler::softCsaReady */
	bool ci;          /* un modul CI e pus pe serviciu (eDVBCIInterfaces::isHandlerAssigned) */
	bool placa;       /* receptorul primeste pornirea devreme (SCS0612A: numai HiSilicon) */
	Pornire(): principal(false), fisier(false), flux(false), timeshift(false), decodor(false), sesiune(false),
		csa_alt(-1), videoguard(false), gata(false), ci(false), placa(false) {}
};

/* bucla porneste inaintea decodorului, fara PMT si fara ECM */
inline bool pornesteDevreme(const Pornire &p)
{
	return p.principal && !p.fisier && !p.flux && !p.timeshift && !p.decodor && !p.sesiune && p.csa_alt == 1
		&& p.videoguard && p.gata && !p.ci && p.placa;
}

/* toate celelalte conditii sunt indeplinite, dar receptorul nu primeste pornirea devreme: un rand in jurnal spune ca
   serviciul ia drumul obisnuit din cauza garzii (proba pe Vu+ dupa constructie) */
inline bool opritaDePlaca(const Pornire &p)
{
	if (p.placa)
		return false;
	Pornire q = p;
	q.placa = true;
	return pornesteDevreme(q);
}

/* bucla pornita devreme (din memoria canalului, fara niciun ECM al acestui zap) se opreste cand PMT-ul venit nu are niciun
   ECM VideoGuard: canalul nu poate fi CSA-ALT acum, decodorul trece inapoi pe demuxul viu. O bucla pornita din ECM-ul
   acestui zap ramane ca pana acum. */
inline bool inapoiPePlaca(bool pmt_venit, bool bucla_devreme, bool are_ecm_videoguard)
{
	return pmt_venit && bucla_devreme && !are_ecm_videoguard;
}

}

#endif
