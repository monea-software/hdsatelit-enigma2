/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * Memory of motors on different inputs of the same switch.
 */
#ifndef __lib_dvb_hdsmotorpozitie_h
#define __lib_dvb_hdsmotorpozitie_h

#include <map>
#include <tuple>

namespace hdsmotorpozitie
{
/* Configured commands, without the transponder's band and polarization bits. */
typedef std::tuple<int, int, int, int> Cheie;

template <class Zona> struct Pozitie
{
	long orbital, comanda;
	Zona zona;
	Pozitie(long p = -1, long c = -1, const Zona &z = Zona())
		: orbital(p), comanda(c), zona(z) {}
};

template <class Zona> class Memorie
{
	bool aleasa;
	Cheie activa;
	std::map<Cheie, Pozitie<Zona> > pozitii;
public:
	Memorie(): aleasa(false) {}
	Pozitie<Zona> citeste(const Cheie &cheie, const Pozitie<Zona> &curenta) const
	{
		if (aleasa && cheie == activa)
			return curenta;
		typename std::map<Cheie, Pozitie<Zona> >::const_iterator it = pozitii.find(cheie);
		return it == pozitii.end() ? Pozitie<Zona>() : it->second;
	}
	Pozitie<Zona> alege(const Cheie &cheie, const Pozitie<Zona> &curenta)
	{
		/* Only the state executed by the frontend is memorized. A planned target
		   does not become a known position; an interrupted move remains unknown. */
		if (aleasa)
			pozitii[activa] = curenta;
		Pozitie<Zona> rez = citeste(cheie, curenta);
		activa = cheie;
		aleasa = true;
		return rez;
	}
};
}
#endif
