/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsurmamotor.h: track of commands sent to antenna motor (DiSEqC 1.2, positioner address 0x30..0x32), kept on disk. enigma2
 * writes only to console, and after a reboot nothing remains: when antenna moves to another position it must be possible to
 * find out who sent the command, when, on what tuning and where the core believed the antenna was.
 *
 * WHAT IS WRITTEN (one JSON row per event, in /home/root/logs/hds-motor.log, rotated to hds-motor.log.1 at 128 KB):
 *   - "command": every motor message given to driver (eDVBFrontend::sendDiseqc), from a tuning sequence (path
 *     "tuning") or sent directly from Python (path "direct"), with bytes, command name, angle or position, driver
 *     response, who requested it, transponder, believed position before; channel reference only in failure
 *     rows (refused command, repositioning, interrupted movement, trial without signal: esec() in .cpp);
 *   - "goto_omis": a tuning on the satellite that the kernel thinks the antenna is already on (sec.cpp does not send anything to
 *     the motor); when retuning after signal loss at most one row per 30 s on the tuner, otherwise at most one per 10 minutes
 *     (skipped ones are counted in the next row);
 *   - "pozitie_crezuta": position held by the kernel changed from Python (settings at startup, forgetting after manual movements);
 *   - "repositioning": antenna repositioning after signal loss (Components/HdsMotorPozitie.py): start, signal
 *     returned (after how long, how long motor ran), without signal (and when next attempt is), end, refusal.
 *   - "tensiune_rotire": motor rotated to 18 V towards a target at 13 V (lib/dvb/hdsrotire.h): end of holding ("ready",
 *     target voltage follows) or motion stopped during it ("interrupted"), with duration and estimated time; the
 *     motor command line also includes rotation voltage, target, estimated hold, path, departure, and, for unknown
 *     departure, what happened with the signal probe ("probe": fara_semnal, twin, fara_lista).
 *   - "proba_semnal": signal probe on target with antenna in place, before motor command (lib/dvb/hdsrotire.h):
 *     "caught" (no further motor command sent, antenna was already there) or "fara_semnal" (command follows),
 *     with probe window and duration.
 *
 * WHO REQUESTED IT: reason set from C++ for the duration of a tuning (Reason class: television, a recording, retuning,
 * scanning), request announced from Python (anuntaCerere, for example motor web page), and, when thread has the
 * interpreter, python call stack from then (file:line function, at most 5 levels).
 *
 * MAIN THREAD DOES NOT WAIT: row is written into a non-blocking pipe (a lost row is counted and told in the next
 * row), and a separate thread moves it to file, commits it to disk (fdatasync, so it survives a reboot made by
 * watchdog) and rotates the file. folder can be changed with HDS_URMA_MOTOR_DIR (emulator, PC tests).
 *
 * Written from scratch for HD Satelit image. Command values: DiSEqC 1.2 specification (Eutelsat), same as in
 * lib/dvb/sec.cpp and Components/DishMath.py.
 */
#ifndef __lib_dvb_hdsurmamotor_h
#define __lib_dvb_hdsurmamotor_h

#include <stddef.h>
#include <time.h>

namespace hdsurma
{

enum { ROTIRE_OCTETI = 128 * 1024 };

/* what is known about a tuning: who requested it, towards what, and what sec.cpp decided for the motor */
struct Acordare
{
	char motiv[96];   /* "television", "recording", "retuning after signal loss", "scanning", "tuning" */
	char canal[72];   /* service reference, if known */
	char cerere[96];  /* request announced from Python (anuntaCerere), if valid */
	char python[256]; /* python call stack, if tuning came from Python */
	char tp[48];      /* "11464 H 22000" */
	int orbital;      /* tuning satellite, tenths of a degree (3600 - x for west), -1 unknown */
	int rotor_de_la;  /* position believed by core before (ROTOR_POS), -1 unknown */
	int rotor_cmd;    /* motor command calculated by sec.cpp for this tuning, -1 none */
	int rotor_cmd_vechi; /* last command held by core when decided (ROTOR_CMD), -1 unknown */
	double mono_s;    /* monotonic clock at tuning */
	/* lib/dvb/hdsrotire.h: with what voltage motor departs on branch without current measurement;
	   enters only in motor command row (6E, 6B) of tuning */
	int rotire_tensiune;      /* 18 or 13; 0 = undecided here (branch with measurement, Unicable, without motor) */
	int rotire_tinta;         /* target transponder voltage: 18 or 13 */
	int rotire_plan_ms;       /* how long 18 V is held after command (target on 13 V), 0 = none */
	int rotire_grade_zecimi;  /* estimated path (at unknown departure: longest possible), tenths of a degree */
	int rotire_plecare;       /* 0 known, 1 zone (an interrupted move), 2 unknown */
	int rotire_proba;         /* hdsrotire::PROBA_NECERUTA, _FACUTA, _GEAMAN, _FARA_LISTA */
	void goleste();
};

/* Reason for tunings started while object lives (on current thread). A field 0 leaves the reason above (for example pmt.cpp
   sets only the channel, under the reason set by service). */
class Motiv
{
public:
	Motiv(const char *motiv, const char *canal = 0);
	~Motiv();
private:
	const char *m_motiv_vechi;
	const char *m_canal_vechi;
	Motiv(const Motiv &);
	Motiv &operator=(const Motiv &);
};

/* request announced from Python (motor web page, screens): a short text, valid ttl_ms */
void anuntaCerere(const char *text, int ttl_ms);

/* complete reason, channel, announced request and Python thread; motiv_implicit when no Reason is set */
void completeazaCine(Acordare &a, const char *motiv_implicit);

/* transponder text: frequency in MHz, polarization, symbol rate */
void textTp(char *buf, size_t n, unsigned int frecventa_khz, int polarizare, unsigned int sr);

/* 1 if bytes are a command for a DiSEqC positioner (frame E0..E3, address 0x30..0x32, command 0x60..0x6F) */
int esteMotor(const unsigned char *d, int len);
/* command name, for humans and for web page */
const char *numeComanda(const unsigned char *d, int len);
/* angle of 6E command in tenths of a degree (east positive, west negative); 0 and *ok = 0 if not 6E */
int unghiZecimi(const unsigned char *d, int len, int *ok);

/* everything that goes into a row */
struct Eveniment
{
	const char *tip;              /* "command", "goto_omis", "pozitie_crezuta" */
	int slot;
	const unsigned char *octeti;  /* "command" */
	int lungime;
	int rezultat;                 /* driver response (0 = received, otherwise -errno) */
	int ret_driver;               /* what ioctl returned when successful, if not 0 (SF8008: 1); 0 = not written */
	const char *cale;             /* "tuning" or "direct" */
	const Acordare *acordare;     /* tuning (or, on direct path, tuner's last tuning and who requested now) */
	long crezuta;                 /* position believed by core when decided, tenths of a degree, -1 unknown */
	long crezuta_cmd;             /* last motor command held by core, -1 */
	int spre;                     /* "pozitie_crezuta": new position, -1 = forgotten */
	int spre_cmd;
	unsigned long omise;          /* "goto_omis": how many rows of the same type were skipped since the last one */
	const char *faza;             /* "restore": started, semnal_revenit, fara_semnal, finished, refused */
	int incercare;                /* "repositioning": which attempt in the current series (1, 2, ...) */
	long fara_semnal_ms;          /* "repositioning": for how long without signal, -1 unknown */
	long dupa_ms;                 /* "repositioning": since attempt start, -1 unknown */
	long mers_ms;                 /* "repositioning": how long motor ran until stop (signal or max time), -1 */
	long urmatoarea_s;            /* "retry": after how long the next attempt starts, -1 none */
	long cod;                     /* "repositioning": core response to refusal (hdsReaduceAntena), 0 otherwise */
	int tensiune;                 /* "tensiune_rotire": voltage held (18) */
	long plan_ms;                 /* "tensiune_rotire": estimated hold */
	long tinut_ms;                /* "tensiune_rotire": duration since motor start, -1 unknown */
	Eveniment();
};

/* JSON row (without line terminator); returns length, 0 if it does not fit */
size_t formeaza(char *buf, size_t n, const Eveniment &e, const struct timespec &real, const struct timespec &mono,
	const char *pornire, unsigned long pierdute);

/* writes event to log (and to console); never waits */
void noteaza(const Eveniment &e);

/* the three events, called from frontend.cpp and sec.cpp */
void comandaTrimisa(int slot, const unsigned char *d, int len, int rezultat, const char *cale, const Acordare &a,
	long crezuta, long crezuta_cmd, int ret_driver = 0);

/* ioctl response according to Linux convention: only a negative value is an error (then -errno); a driver returning
   a positive value on success (hi-dvb.ko on SF8008: 1) succeeded, and errno left from another call does not matter */
inline int rezultatIoctl(int ret, int err) { return ret < 0 ? -err : 0; }
void gotoOmis(int slot, const Acordare &a, long ultima_cmd);
void pozitieCrezuta(int slot, long de_la, long de_la_cmd, int spre, int spre_cmd);
/* a "repositioning" row (called from sec.cpp, hdsMotorReaducere) */
void readucere(int slot, const char *faza, int incercare, int orbital, long crezuta, long fara_semnal_ms,
	long dupa_ms, long mers_ms, long urmatoarea_s, long cod);
/* a "tensiune_rotire" row (sec.cpp: hdsRotireGata and setRotorMoving); 0 tuning = who stopped the
   motion (current reason) */
void tensiuneRotire(int slot, const char *faza, long plan_ms, long tinut_ms, int orbital, long crezuta,
	const Acordare *acordare);
/* a "proba_semnal" row (sec.cpp: hdsProbaSemnal): "caught" phase or "fara_semnal", probe window and duration
   (ms, -1 = unknown) */
void probaSemnal(int slot, const char *faza, long fereastra_ms, long durata_ms, int orbital, long crezuta,
	const Acordare *acordare);

/* for probes: trace folder, wait until thread has written everything in the pipe (at most ms) and pauses between
   two "goto_omis" rows on the same tuner (default 30 s for retuning, 600 s for others) */
const char *dosar();
int asteaptaScrierea(int ms);
void pauzeOmis(int reacordare_s, int altele_s);

}

#endif
