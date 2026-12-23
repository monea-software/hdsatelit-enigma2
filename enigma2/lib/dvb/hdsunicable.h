/*
 * Copyright (C) 2026 moneasoftware.com and hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __lib_dvb_hdsunicable_h
#define __lib_dvb_hdsunicable_h

/* Command calculation, without tuner access. Frequencies are in kHz. */
namespace hdsunicable
{

enum { EN50494 = 0, EN50607 = 1 };

struct Comanda
{
	unsigned char data[6];
	int len;
	int frecventa_tuner;
	int frecventa_comanda;
	unsigned int tuning_word;
	Comanda() : len(0), frecventa_tuner(0), frecventa_comanda(0), tuning_word(0)
	{
		for (int i = 0; i < 6; ++i)
			data[i] = 0;
	}
};

inline bool valid(int format, int ub, int pin)
{
	return (format == EN50494 || format == EN50607) && ub >= 0 &&
		ub < (format == EN50607 ? 32 : 8) && pin >= -1 && pin <= 255;
}

inline int pozitie(int format, int configurata, int lnb, int pozitii)
{
	int maxim = format == EN50607 ? 64 : 2;
	if ((format != EN50494 && format != EN50607) || pozitii < 1 ||
		pozitii > maxim || configurata < 0 || configurata > maxim || lnb < 1)
		return 0;
	if (configurata)
		return configurata;
	return format == EN50607 ? ((lnb - 1) % pozitii) + 1 : ((lnb & 1) ? 1 : 2);
}

/* SATCR also retains the protocol/PIN for shutdown. Old indices remain identical. */
inline int memoreaza(int format, int ub, int pin)
{
	return valid(format, ub, pin) ? ub | (format << 5) | ((pin + 1) << 6) : -1;
}

inline bool calculeaza(int format, int ub, int vco, int frecventa_if,
	int banda, int pozitie, int pin, Comanda &c)
{
	c = Comanda();
	if (!valid(format, ub, pin) || vco < 950000 || vco > 2150000 ||
		banda < 0 || banda > 3 || pozitie < 1 ||
		pozitie > (format == EN50607 ? 64 : 2) ||
		frecventa_if < 0)
		return false;
	if (format == EN50607)
	{
		if (frecventa_if < 100500 || frecventa_if > 2150000)
			return false;
		int mhz = (frecventa_if + 500) / 1000;
		/* The word has 11 bits; the last 3 MHz are compensated in the tuner. */
		if (mhz > 2147)
			mhz = 2147;
		unsigned int t = mhz - 100;
		c.len = pin < 0 ? 4 : 5;
		c.data[0] = pin < 0 ? 0x70 : 0x71;
		c.data[1] = (unsigned char)((ub << 3) | (t >> 8));
		c.data[2] = (unsigned char)t;
		c.data[3] = (unsigned char)(((pozitie - 1) << 2) | banda);
		if (pin >= 0)
			c.data[4] = (unsigned char)pin;
		c.frecventa_comanda = mhz * 1000;
		c.tuning_word = (c.data[1] << 16) | (c.data[2] << 8) | c.data[3];
	}
	else
	{
		/* Same 4 MHz rounding as in existing tuning. */
		long long calcul = ((long long)frecventa_if + vco - 1400000 + 2000) / 4000;
		if (calcul < 1 || calcul > 1023)
			return false;
		int t = (int)calcul;
		c.tuning_word = (unsigned int)(t | (banda << 10) |
			((pozitie - 1) << 12) | (ub << 13));
		c.len = pin < 0 ? 5 : 6;
		c.data[0] = 0xE0;
		c.data[1] = 0x10;
		c.data[2] = pin < 0 ? 0x5A : 0x5C;
		c.data[3] = (unsigned char)(c.tuning_word >> 8);
		c.data[4] = (unsigned char)c.tuning_word;
		if (pin >= 0)
			c.data[5] = (unsigned char)pin;
		c.frecventa_comanda = t * 4000 + 1400000 - vco;
	}
	c.frecventa_tuner = vco + c.frecventa_comanda - frecventa_if;
	return true;
}

/* UNI1 (21.11.2026): command timings on wire, only for Unicable/JESS. Old sequence held 18 V for only 20
   ms before command and 50 ms after it (general DiSEqC settings, from OE-A 2016), and a 5-byte EN50494 command
   lasts ~82 ms on wire (15 ms + 5 x 9 bits x 1.5 ms). When driver returns ioctl before message leaves (other
   Enigma2 images measure this and add up to 94 ms), 18 V lowered after 50 ms can cut the command: band remains on old
   transponder ("channel no longer broadcasts on this frequency") or no signal (probable cause, unmeasured). As in other
   images (UNICABLE_DELAY_AFTER_CHANGE_VOLTAGE_BEFORE_SWITCH_CMDS 75, UNICABLE_DELAY_AFTER_LAST_DISEQC_CMD 150); some have
   75 and 100 for all DiSEqC. A larger configured value remains. Regular DiSEqC (non-Unicable) is untouched. */
enum { PAUZA_18V_MS = 75, PAUZA_DUPA_COMANDA_MS = 150, REACORDARI_MAX = 1 };

inline int pauza18V(int configurat)
{
	return configurat > PAUZA_18V_MS ? configurat : PAUZA_18V_MS;
}

inline int pauzaDupaComanda(int configurat)
{
	return configurat > PAUZA_DUPA_COMANDA_MS ? configurat : PAUZA_DUPA_COMANDA_MS;
}

/* UNR1: power clock belongs to physical tuner, not cancelled tuning.
   13/18 V changes do not restart clock; shutdown or refusal invalidates it. */
struct Alimentare
{
	long long pornire_ms;
	Alimentare(): pornire_ms(-1) {}
	void tensiune(bool pornita, bool acceptata, long long acum_ms)
	{
		if (!acceptata || !pornita)
			pornire_ms = -1;
		else if (pornire_ms < 0)
			pornire_ms = acum_ms;
	}
	int ramasa(int configurat, long long acum_ms) const
	{
		return remainingPowerUp(configurat > 2700 ? configurat : 2700, acum_ms);
	}
	int remainingPowerUp(int durata, long long acum_ms) const
	{
		if (pornire_ms < 0)
			return 0;
		const long long trecut = acum_ms - pornire_ms;
		return trecut >= durata ? 0 : (trecut > 0 ? durata - (int)trecut : durata);
	}
};

/* UNI1: a failed Unicable/JESS tuning (no signal at end of wait time) on a managed channel (zap, recording;
   not search and not raw channel screens, which have no kept parameters) is retried once, with command sent
   again, before saying "no signal" (other images retune on any failure, without limit). satellite = current
   channel tuning is satellite (from its parameters, not tuner state: SATCR remains from a Unicable tuning even
   after a cable or terrestrial tuning on the same tuner, because only sec.cpp writes it, at satellite); satcr =
   tuner's SATCR value, written by sec.cpp at THIS satellite tuning (-1 without Unicable), done = retries
   already performed for this tuning. Without satellite with Unicable: nothing, as on HEAD. */
inline bool reacordeazaDupaEsec(bool satelit, long satcr, bool gestionat, int facute)
{
	return satelit && satcr != -1 && gestionat && facute >= 0 && facute < REACORDARI_MAX;
}

inline bool opreste(int stare, Comanda &c)
{
	c = Comanda();
	if (stare < 0 || stare > 0x7FFF)
		return false;
	int ub = stare & 31, format = (stare >> 5) & 1;
	int pin = (stare >> 6) - 1;
	if (!valid(format, ub, pin))
		return false;
	if (format == EN50607)
	{
		c.len = pin < 0 ? 4 : 5;
		c.data[0] = pin < 0 ? 0x70 : 0x71;
		c.data[1] = (unsigned char)(ub << 3);
		if (pin >= 0)
			c.data[4] = (unsigned char)pin;
	}
	else
	{
		c.len = pin < 0 ? 5 : 6;
		c.data[0] = 0xE0;
		c.data[1] = 0x10;
		c.data[2] = pin < 0 ? 0x5A : 0x5C;
		c.data[3] = (unsigned char)(ub << 5);
		if (pin >= 0)
			c.data[5] = (unsigned char)pin;
	}
	return true;
}

}
#endif
