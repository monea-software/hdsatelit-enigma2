/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsfrecventaif.h (RPA0612A, 06.12.2026): frecventa de pe satelit din frecventa intermediara (IF) citita de la tuner dupa
 * prindere. Numai functii pure, fara enigma2, ca sa se probeze singure pe PC. Folosit de sec.cpp (FREQ_OFFSET si
 * FREQ_INVERSAT la fiecare acordare de satelit fara Unicable) si de frontend.cpp (getTransponderData(dict, false)).
 *
 * De ce (AS562, asistenta 923184, Novaler 4K PRO cu avl62x1, banda C pe 3,0E, LNB 5150): dupa o acordare oarba pluginul
 * Blindscan OE-A citea 6237 in loc de 4063 MHz. Formula veche era ceruta + (IF citit - IF cerut), adica LO + IF: buna cand
 * semnalul e deasupra oscilatorului (Ku), dar in banda C semnalul e SUB oscilator (f = LO - IF). Pluginul cere felia in
 * doua feluri, dupa LNB: cu "C-Band" in frecventele adevarate (3350-4200, sub oscilator), cu LNB "definit de utilizator"
 * 5150/5150 in oglinda (6100-7300 = LO + 950..2150, cum a cerut pe receptorul lui Renard la 09:23, jurnalul sesiunii
 * 3caf1a45). In ambele, dupa prindere, frecventa adevarata e LO - IF citit.
 *
 * Ce ramane ca inainte: Ku si Ka cu semnalul deasupra oscilatorului (formula veche, neatinsa), Unicable/JESS (sec.cpp nu
 * trece pe aici) si orice acordare in care IF citit = IF cerut cu cererea sub oscilator (zap, cautarea pe lista): atunci
 * rezultatul e exact frecventa ceruta. O lista veche scrisa in oglinda (6237) se acorda la fel (IF-ul e acelasi); numai
 * citirea de dupa prindere spune frecventa adevarata.
 *
 * Unitati: kHz.
 */

#ifndef __lib_dvb_hdsfrecventaif_h
#define __lib_dvb_hdsfrecventaif_h

namespace hdsfrecventaif
{

/* un oscilator pana la 7 GHz e al unui LNB de banda C (5150, 5750, 5950) sau S (3650): acolo semnalul e mereu sub el */
enum { LO_BANDA_C_MAX_KHZ = 7000000 };

/* spectrul inversat: semnalul e sub oscilator (cererea sub LO sau LNB de banda C, chiar cu cererea scrisa in oglinda) */
inline bool inversat(long lof_khz, long frecventa_khz)
{
	return lof_khz > 0 && (lof_khz > frecventa_khz || lof_khz <= LO_BANDA_C_MAX_KHZ);
}

/* ce pune sec.cpp in FREQ_OFFSET pentru IF-ul cerut tunerului:
   - neinversat: frecventa - IF (formula de pana acum);
   - inversat, cererea sub oscilator: frecventa + IF (= LO cu rotunjirea IF-ului la 125 kHz pastrata, deci IF citit = IF cerut
     da exact frecventa ceruta);
   - inversat, cererea in oglinda deasupra oscilatorului (LNB de banda C "definit de utilizator"): LO */
inline long deplasare(long lof_khz, long frecventa_khz, long if_ceruta_khz, bool inv)
{
	if (!inv)
		return frecventa_khz - if_ceruta_khz;
	return lof_khz > frecventa_khz ? frecventa_khz + if_ceruta_khz : lof_khz;
}

/* frecventa de pe satelit din IF-ul citit de la driver: neinversat = IF + deplasare (ca pana acum), inversat = deplasare - IF */
inline long frecventa(long if_citita_khz, long deplasare_khz, bool inv)
{
	return inv ? deplasare_khz - if_citita_khz : if_citita_khz + deplasare_khz;
}

}

#endif
