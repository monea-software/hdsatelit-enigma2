/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsrotire.h: antenna motor rotated on 18 V on tuners that cannot measure motor current.
 *
 * WHY: the motor (DiSEqC 1.2 / USALS) is powered by the LNB voltage. The usual branch from sec.cpp (without current measurement)
 * started the motor on 13 V and switched to the target transponder voltage only after ~3 s, so towards a target on vertical
 * polarization (13 V) the motor ran the whole way on 13 V. On the test receiver (Viper 4K V20), the command
 * to 19.2E given on a vertical transponder did not bring the signal 4 times in a row, while the same command given on a
 * horizontal one (18 V after 3 s) brought it in 16 s: on 13 V the motor is too weak (wind, friction) and stops on the way.
 *
 * WHAT IT DOES (only on the branch without current measurement and without Unicable/JESS; the branch with measurement remains as it was):
 *   - 18 V before motor command (6E or 6B); with "DiSEqC on 13 V" at the satellite, the command leaves on 13 V and 18 V comes
 *     immediately after it;
 *   - target on 18 V (horizontal): voltage remains, signal loop starts as before, without the 2 s wait;
 *   - target on 13 V (vertical): 18 V is held for the duration of the estimated move, with margin, then the target voltage and
 *     tone and the usual signal loop (vertical signal cannot be captured on 18 V);
 *   - a 0-degree move does not switch to 18 V at all: the sequence is exactly the one
 * from before. Duration: path in motor degrees (USALS hour angle from the antenna location, same formula as sec.cpp for
 * command 6E; without location, orbital difference) and motor speed learned from its moves (Components/HdsMotorViteza.py,
 * model T = t0 + degrees / speed, set from Python via hdsSetRotorModel; until then, the assumption from there). t0 (start
 * and signal confirmation) is not travel, so it does not enter the hold: hold on 18 V = MARGIN * degrees / speed +
 * REZERVA_MS, at most the kernel's maximum time for this move (mrt).
 * Departure: position believed by the kernel; if unknown, but the previous move was interrupted (zap while moving), the
 * antenna is somewhere between its ends (zone), so the longest path from there; otherwise the longest possible path: from the
 * farthest edge of the visible arc (set from Python via hdsSetRotorArc), without arc ARC_FIZIC_GRADE, still at most mrt
 * (MOTOR_RUNNING_TIMEOUT, set by Components/HdsMotorPlafon.py from the same model).
 *
 * SIGNAL PROBE BEFORE COMMAND (only unknown departure, with target on 13 V): antenna rotates as rarely as possible, and
 * after a forgotten position (flash, manual move, motor settings changed) it stays most of the time right on the target
 * satellite. Without probe, the command left towards the target with the longest path, so 18 V held for tens of seconds
 * and "Antenna rotating" on screen for just as long, with the antenna in place. Now, before SET_ROTOR_MOVING: target
 * voltage and tone, tuning and a short signal loop (PROBA_PASI reads at 250 ms; IF_TUNER_LOCKED_GOTO requires 5 good reads
 * in a row). Signal captured: no motor command, believed position becomes target (UPDATE_CURRENT_ROTORPARAMS at the
 * end of the sequence), display does not start at all. No signal: tone off (DiSEqC command leaves without tone),
 * command voltage, then the previous sequence. HDS_PROBA_SEMNAL command leaves the "proba_semnal" row behind the motor.
 * Guard: a lock on the same transponder of ANOTHER satellite would leave the antenna there, with the wrong believed
 * position (and with signal, so nothing from Python would start the return). In the sequence, TSID/ONID cannot be read
 * (would need demux), that is why the probe is done only when the target transponder has no twin on another motor satellite:
 * same voltage (H/L or V/R polarization), frequency at most GEAMAN_KHZ, rate at 1% (same rule as return references
 * from Components/HdsMotorPozitie.py). The list of motor satellite transponders is set by Python
 * (Components/HdsMotorPlafon.py, hdsSetRotorTransponders); without list, no probe.
 *
 * The file writes nothing and does not call enigma2 (except for rotor_calc): it also compiles in a test on PC, together
 * with a sequence interpreter.
 *
 * Written from scratch for the HD Satelit image.
 */
#ifndef __lib_dvb_hdsrotire_h
#define __lib_dvb_hdsrotire_h

#include <vector>

class eSecCommandList;
class eDVBDiseqcCommand;

namespace hdsrotire
{

/* the assumption before the first model set from Python and speed margins (Components/HdsMotorViteza.py) */
constexpr double VITEZA_PRESUPUSA = 1.2;
constexpr double VITEZA_MIN = 0.3;
constexpr double VITEZA_MAX = 6.0;
/* hold = MARGIN * degrees / speed + REZERVA_MS. Learned speed comes so far mostly from moves on 13 V (slower
   than on 18 V), so the real margin is larger; REZERVA_MS also covers motor startup (~0.3 s) */
constexpr double MARJA = 1.2;
constexpr int REZERVA_MS = 1500;
/* the longest path of a USALS motor (-80..+80 degrees), when neither departure nor visible arc is known */
constexpr double ARC_FIZIC_GRADE = 160.0;
/* below this (a tenth of a degree rounded down) the move is 0 degrees */
constexpr double PRAG_GRADE = 0.05;
/* signal loop after hold lasts at least this long (seconds) */
constexpr int BUCLA_MIN_S = 10;
/* signal probe before command: reads at 250 ms (4 s). Of them, 5 good reads in a row confirm the signal, so the
   tuner has at most ~2.7 s to capture the transponder */
constexpr int PROBA_PASI = 16;
/* Retry after 12 consecutive unlocked samples at 250 ms and a fresh status
   without signal or carrier, even after a transient lock. A one-shot hi3716
   search started during travel otherwise waits for the final timeout.
   The interval allows for slow acquisition (1.53 s measured on SF8008). */
constexpr int REACORDARE_PASI = 12;
/* twin of a transponder on another satellite: frequency at most this many kHz (like HdsMotorPozitie.VERIFICARE_GEAMAN_KHZ) */
constexpr int GEAMAN_KHZ = 3000;

enum { PLECARE_STIUTA = 0, PLECARE_ZONA = 1, PLECARE_NECUNOSCUTA = 2 };
/* value of HDS_PROBA_SEMNAL command: start of probe, signal captured, no signal during probe */
enum { PROBA_PORNITA = 0, PROBA_PRINSA = 1, PROBA_FARA_SEMNAL = 2 };
/* why the probe was or was not done (motor trace, command row): 0 = not requested (departure known, target on 18
   V), 1 = done (and no signal, otherwise command does not leave), 2 = skipped: transponder has twin, 3 = skipped:
   transponder list not set */
enum { PROBA_NECERUTA = 0, PROBA_FACUTA = 1, PROBA_GEAMAN = 2, PROBA_FARA_LISTA = 3 };

/* model of a move's time on a tuner (key = slot), set from Python */
struct Model
{
	int pus;             /* 0 = assumption */
	double viteza_est;   /* motor degrees per second, towards east */
	double viteza_vest;
	int arc;             /* 1 = the edges of the visible arc are known */
	double arc_vest;     /* motor angle at the west edge of the visible arc (degrees, east positive) */
	double arc_est;
	Model();
	void puneViteze(int viteza_est_mgrade, int viteza_vest_mgrade);
	void puneArc(int vest_zecimi, int est_zecimi);   /* west >= east = arc unknown */
};

/* where the antenna can be when the kernel does not know its position: between two angles (ends of an interrupted move) */
struct Zona
{
	int stiuta;
	int motor;           /* 1 = motor angles, 0 = orbital angles (without location) */
	double jos, sus;
	Zona();
};

/* antenna location, exactly as used by sec.cpp for command 6E */
struct Loc
{
	double lat;          /* SiteLat: sud negativ */
	double lon;          /* SiteLon: 0..360 (vest = 360 - longitudine) */
	int are;             /* 0 = latitude and longitude are 0 (not set): work with orbital difference */
};

/* decision for a move */
struct Plan
{
	int pe18;            /* 1 = motor rotates on 18 V */
	int plecare;         /* PLECARE_* */
	double grade;        /* estimated path (at unknown departure: longest possible), motor degrees */
	int est;             /* +1 towards east, -1 towards west, 0 unknown */
	int tinta18;         /* 1 = target voltage is 18 V (horizontal polarization) */
	int drum_ms;         /* Travel estimate including margin, independent of target polarization. */
	int tinere_ms;       /* how long 18 V remains from command; 0 = not needed (target on 18 V or 0-degree move) */
	Plan();
};

Loc loc(double latitudine, int sud, double longitudine, int vest);
/* motor angle (degrees, east positive) for orbital position `orbital` (tenths, 0..3599 as in sec.cpp); *ok = 0 when it
   cannot be calculated (no location, satellite below horizon) */
double unghiMotor(int orbital, const Loc &l, int *ok);
/* orbital angle (degrees, east positive, -180..180), used without location */
double unghiOrbital(int orbital);
/* decision: de_la = believed position (-1 unknown), at = target (tenths) */
Plan planifica(int de_la, int la, int tinta18, const Loc &l, const Model &m, const Zona &z);
/* hold at most mrt_s (kernel's maximum time for this move) and at least 1 s */
void plafoneaza(Plan &p, int mrt_s);
/* antenna zone after move de_la -> la starts (for next tuning, if this one is interrupted) */
Zona zonaDupa(int de_la, int la, const Loc &l, const Zona &z);

/* a transponder of a motor satellite (satellites.xml), as set by Python */
struct Transponder
{
	int orbital;         /* tenths, 0..3599 as in sec.cpp */
	int polarizare;      /* 0 H, 1 V, 2 L, 3 R (eDVBFrontendParametersSatellite) */
	int frecventa;       /* kHz */
	int rata;            /* symbols per second */
};

/* transponders of a motor's satellites; pusa = 0: list unknown (then no probe is done) */
struct Transpondere
{
	int pusa;
	std::vector<Transponder> lista;
	Transpondere();
};

/* list from text set by Python: "orbital polarization frequency rate" separated by ';' (broken rows are skipped);
   returns how many were set. An empty list leaves pusa = 0. */
int puneTranspondere(Transpondere &t, const char *text);
/* 1 = on another satellite there is a transponder on the same voltage (H/L or V/R), with frequency at most GEAMAN_KHZ and
   rate at 1% (at least 1000): tuner would capture it even with antenna there; 0 = none; -1 = list not set */
int areGeaman(const Transpondere &t, int orbital, int polarizare, int frecventa, int rata);
/* 1 = the move is one for which the probe makes sense: unknown departure, motor on 18 V, target on 13 V with hold */
int probaPosibila(const Plan &p);

/* what the non-measuring branch sequence needs (sec.cpp) */
struct Secventa
{
	const eDVBDiseqcCommand *comanda;  /* 6E or 6B, null to tune during an existing move */
	int v13, v18;                      /* VOLTAGE(13) and VOLTAGE(18) from sec.cpp (with increased voltage, 14/19 V) */
	int tensiune, ton;                 /* of the target transponder */
	int diseqc13v;                     /* satellite requires DiSEqC on 13 V */
	int dupa_tensiune_ms;              /* DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MOTOR_CMD */
	int dupa_diseqc_ms;                /* DELAY_AFTER_LAST_DISEQC_CMD */
	int dupa_ton_ms;                   /* DELAY_AFTER_FINAL_CONT_TONE_CHANGE */
	int mrt_s;                         /* maximum signal loop time, as calculated by sec.cpp */
	unsigned int tunetimeout;
	int proba;                         /* 1 = first target signal with antenna in place (probaPosibila and no twin) */
	int dupa_ton_oprit_ms;             /* DELAY_AFTER_CONT_TONE_DISABLE_BEFORE_DISEQC (tone off after probe) */
	Secventa();
};

/* adds to `seq` the branch without current measurement (signal probe if s.proba, motor, hold, target voltage and tone,
   signal loop); returns total maximum time in seconds from SET_ROTOR_MOVING (for hdsNoteRotorMovement; previous probe
   does not enter). The first three commands are always voltage check, setting it and waiting, and the fourth is
   INVALIDATE_CURRENT_ROTORPARMS: sec.cpp skips the first three (GOTO +9) when voltage was off and it set it itself.
   Probe comes after INVALIDATE_CURRENT_ROTORPARMS. */
int secventaFaraMasurare(eSecCommandList &seq, const Secventa &s, const Plan &p);

// Resume the physical move before applying the replacement transponder settings.
void continuaRotirea(eSecCommandList &seq, Secventa s, int elapsed, int remaining, int hold);
void continuaMasurarea(eSecCommandList &seq, int remaining, int delta);

}

#endif
