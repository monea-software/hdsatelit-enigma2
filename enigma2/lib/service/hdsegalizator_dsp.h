/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsegalizator_dsp.h: audio processing for the processor equalizer (lib/service/hdsegalizator.cpp). The
 * file does not depend on enigma2, GStreamer, or ALSA, so it can be tested alone on a PC.
 *
 * Audio enters as interleaved float samples, stereo, at 48 kHz (as provided by GStreamer conversion).
 *
 * Equalizer: 10 bands at one octave each (31 Hz ... 16 kHz, centers 1000 * 2^(i-5) Hz), each band a peak filter
 * (biquad, public formulas from "Audio EQ Cookbook"), Q = sqrt(2) (one octave width), gain
 * -24..+18 dB. Calculation is in double, direct form I: at 31 Hz poles are very close to the unit circle, and float
 * would introduce noise and small oscillations. A band at 0 dB is not calculated after extinguishing the previous
 * residue (its history is kept up to date, so its start does
 * not pop). Changes do not jump: each band's gain approaches the target by at most PAS_DB per piece of CHUNK frames
 * (12 dB in ~130 ms), and coefficients are recalculated only for the bands that moved.
 * Previous gain (after bands): only as much as the true audio peaks require. The peak of each piece, taken after bands,
 * enters an envelope that rises instantly and falls in REVENIRE_VARF_S; gain keeps the envelope under
 * PLAFON_INAINTE (-1 dBFS), without ever dropping more than the largest curve rise (from the response of the 10 filters,
 * on PUNCTE_RASPUNS frequencies, at each new target) and without rising above 1. Thus, on a station with headroom
 * (like most), a raised band sounds even louder, and the rest remains as loud as without the equalizer; only audio
 * already near full drops as much as needed to avoid distortion. What escapes in the first milliseconds is
 * caught by the limiter. "Night"
 * mode: compressor with RMS detector (attack 10 ms, release 250 ms), threshold -30 dBFS, ratio 3:1, soft knee
 * of 6 dB, then +8 dB: quiet parts rise, loud ones drop.
 * End limiter (peak, no delay): nothing passes the CEILING; works rarely, only when "Night" or
 * level raises the audio.
 * Start and stop ramp: RAMPA_MS, so that equalizer input and output do not pop.
 *
 * Spectrum: level of output audio (after equalizer, before volume), on the same 10 bands, from FFT on FFT_N
 * samples (Hann window), 10 times per second, in dBFS; rises instantly and falls by at most 60 dB/s, for drawing.
 *
 * Matching: buffer between decoding and sound card, with clock matching. The station sends samples by its clock, the
 * board requests them by its own; the difference (tens of millionths) would empty or fill the buffer in hours. Reading
 * passes through a Hermite interpolation with 4 points, with ratio 1 + K * deviation (capped at MAX_ABATERE), so
 * the buffer remains around the target without audible jumps. Gap (station stops) exits as silence, with a short
 * drop of the last sample, then waits for the target again. One writer and one reader, on different threads.
 *
 * TV channels: audio from the processor must be heard with the image the board shows by its
 * clock. CeasImagine keeps the image PTS read periodically (board sync HiSilicon in ms, or VIDEO_GET_PTS via
 * servicedvb): finds the unit itself (driver can give ms or 90 kHz) if the source doesn't say it, and among
 * the last seconds' readings it takes the one closest to the frame change (largest difference from wall clock), so
 * the one-frame jump doesn't enter sync.
 * SincronImagine compares the PTS of the sample about to exit with the image PTS at the moment it will be heard:
 * above threshold early -> silence, above threshold late -> drop, otherwise buffer ratio (Matching) adjusts
 * slowly, without audible jumps. Threshold is PRAG_S at audio start and PRAG_MERS_S while
 * running. RampaIesire: output gain, so no start, silence, or correction reaches the board as a jump.
 */

#ifndef __lib_service_hdsegalizator_dsp_h
#define __lib_service_hdsegalizator_dsp_h

#include <math.h>
#include <string.h>
#include <stdint.h>
#include <atomic>
#include <vector>

namespace hdsegal
{
	/* Meson audio service owns the board's PCM 0. External outputs remain independent. */
	inline bool pcmMesonRezervat(bool meson, const char *nume)
	{
		return meson && (!nume || !*nume || !strcmp(nume, "default") || !strcmp(nume, "dreamhdmi") ||
			!strcmp(nume, "hw:0") || !strcmp(nume, "plughw:0") ||
			!strncmp(nume, "hw:0,", 5) || !strncmp(nume, "plughw:0,", 9));
	}
	enum { BENZI = 10, CANALE = 2 };
	static constexpr int RATA = 48000;

	static const double CASTIG_MINIM_DB = -24.0;
	static const double CASTIG_MAXIM_DB = 18.0;
	static const double Q_BANDA = 1.41421356237;
	static const int BUCATA = 128;             /* frames between two target approaches */
	static const double PAS_DB = 0.25;         /* how much a band moves per piece */
	static const int PUNCTE_RASPUNS = 160;     /* frequencies for total response, 20 Hz ... 20 kHz */
	static const double PLAFON = 0.966;        /* -0,3 dBFS */
	static const double PLAFON_INAINTE = 0.891; /* -1 dBFS: previous gain target, under limiter */
	static const double REVENIRE_VARF_S = 3.0; /* peak envelope falls by ~2,9 dB/s */
	static const double RAMPA_MS = 30.0;
	static const int FFT_N = 2048;
	static const int SPECTRU_PAS = 4800;       /* a spectrum at 100 ms */
	static const double SPECTRU_MINIM_DB = -90.0;
	static const double ANTI_DENORMAL = 1e-20;
	static const double REZIDUU_OCOLIRE = 1e-12; /* at most -240 dBFS: filter history can be replaced with input */

	inline double frecventaBanda(int i)
	{
		return 1000.0 * pow(2.0, (double)(i - 5));
	}

	inline double dbLaLiniar(double db)
	{
		return pow(10.0, db / 20.0);
	}

	inline double limiteaza(double v, double jos, double sus)
	{
		return v < jos ? jos : (v > sus ? sus : v);
	}

	/* ---------------------------------------------------------------- a biquad filter, direct form I */
	struct Biquad
	{
		double b0, b1, b2, a1, a2;
		double x1[CANALE], x2[CANALE], y1[CANALE], y2[CANALE];

		Biquad() { identitate(); reseteaza(); }

		void identitate()
		{
			b0 = 1.0;
			b1 = b2 = a1 = a2 = 0.0;
		}

		void reseteaza()
		{
			for (int c = 0; c < CANALE; c++)
				x1[c] = x2[c] = y1[c] = y2[c] = 0.0;
		}

		/* peak filter at f0, gain in dB, Q factor, at rate fs */
		void varf(double f0, double castig_db, double q, double fs)
		{
			/* At 0 dB numerator equals denominator, but poles remain: old residue extinguishes smoothly. */
			double A = pow(10.0, castig_db / 40.0);
			double w0 = 2.0 * M_PI * f0 / fs;
			double cw = cos(w0);
			double alfa = sin(w0) / (2.0 * q);
			double a0 = 1.0 + alfa / A;
			b0 = (1.0 + alfa * A) / a0;
			b1 = (-2.0 * cw) / a0;
			b2 = (1.0 - alfa * A) / a0;
			a1 = (-2.0 * cw) / a0;
			a2 = (1.0 - alfa / A) / a0;
		}

		/* frequency response module f (in dB) */
		double raspunsDb(double f, double fs) const
		{
			double w = 2.0 * M_PI * f / fs;
			double c1 = cos(w), s1 = sin(w), c2 = cos(2.0 * w), s2 = sin(2.0 * w);
			double nr = b0 + b1 * c1 + b2 * c2, ni = -(b1 * s1 + b2 * s2);
			double dr = 1.0 + a1 * c1 + a2 * c2, di = -(a1 * s1 + a2 * s2);
			double n = nr * nr + ni * ni, d = dr * dr + di * di;
			if (d <= 0.0 || n <= 0.0)
				return 0.0;
			return 10.0 * log10(n / d);
		}

		inline double pas(double x, int c)
		{
			double y = b0 * x + b1 * x1[c] + b2 * x2[c] - a1 * y1[c] - a2 * y2[c];
			x2[c] = x1[c];
			x1[c] = x;
			y2[c] = y1[c];
			y1[c] = y;
			return y;
		}

		/* bypassed band: history follows input (output = input), so its start departs from a good state */
		inline void ocolire(double x, int c)
		{
			x2[c] = x1[c];
			x1[c] = x;
			y2[c] = y1[c];
			y1[c] = x;
		}

		bool poateOcoli() const
		{
			for (int c = 0; c < CANALE; c++)
				if (fabs(y1[c] - x1[c]) > REZIDUU_OCOLIRE || fabs(y2[c] - x2[c]) > REZIDUU_OCOLIRE)
					return false;
			return true;
		}
	};

	/* ---------------------------------------------------------------- chain settings */
	struct Setari
	{
		double benzi[BENZI];    /* dB, -24..+18 */
		bool noapte;
		int efect;              /* 0 = no effect, 1..15 in interface order */
		double nivel_db;        /* loudness matching against board audio, -12..+12 */
		double volum;           /* 0..1, volume applied here (1 when the board sets it) */
		bool mut;

		Setari()
		{
			for (int i = 0; i < BENZI; i++)
				benzi[i] = 0.0;
			noapte = false;
			efect = 0;
			nivel_db = 0.0;
			volum = 1.0;
			mut = false;
		}
	};

	/* ---------------------------------------------------------------- FFT radix 2, in-place */
	inline void fft(std::vector<double> &re, std::vector<double> &im)
	{
		const size_t n = re.size();
		for (size_t i = 1, j = 0; i < n; i++)
		{
			size_t bit = n >> 1;
			for (; j & bit; bit >>= 1)
				j ^= bit;
			j ^= bit;
			if (i < j)
			{
				double t = re[i];
				re[i] = re[j];
				re[j] = t;
				t = im[i];
				im[i] = im[j];
				im[j] = t;
			}
		}
		for (size_t lung = 2; lung <= n; lung <<= 1)
		{
			double unghi = -2.0 * M_PI / (double)lung;
			double wr = cos(unghi), wi = sin(unghi);
			for (size_t i = 0; i < n; i += lung)
			{
				double cr = 1.0, ci = 0.0;
				for (size_t k = 0; k < lung / 2; k++)
				{
					size_t a = i + k, b = i + k + lung / 2;
					double tr = re[b] * cr - im[b] * ci;
					double ti = re[b] * ci + im[b] * cr;
					re[b] = re[a] - tr;
					im[b] = im[a] - ti;
					re[a] += tr;
					im[a] += ti;
					double ncr = cr * wr - ci * wi;
					ci = cr * wi + ci * wr;
					cr = ncr;
				}
			}
		}
	}

	/* ---------------------------------------------------------------- spectrum on the 10 bands */
	class Spectru
	{
	public:
		Spectru(): m_poz(0), m_numarate(0), m_re(FFT_N), m_im(FFT_N), m_fereastra(FFT_N), m_tampon(FFT_N, 0.0),
			m_suma_ferestrei(0.0), m_versiune(0)
		{
			for (int i = 0; i < FFT_N; i++)
			{
				m_fereastra[i] = 0.5 - 0.5 * cos(2.0 * M_PI * i / (FFT_N - 1));
				m_suma_ferestrei += m_fereastra[i];
			}
			for (int b = 0; b < BENZI; b++)
			{
				m_niv[b] = SPECTRU_MINIM_DB;
				m_nivCitit[b].store(SPECTRU_MINIM_DB);
			}
		}

		void adauga(const float *date, int cadre)
		{
			for (int i = 0; i < cadre; i++)
			{
				m_tampon[m_poz] = 0.5 * ((double)date[2 * i] + (double)date[2 * i + 1]);
				m_poz = (m_poz + 1) % FFT_N;
				if (++m_numarate >= SPECTRU_PAS)
				{
					m_numarate = 0;
					calculeaza();
				}
			}
		}

		/* levels in dBFS (full-scale sine = 0); version increases on each calculation */
		void citeste(double niv[BENZI], unsigned *versiune) const
		{
			for (int b = 0; b < BENZI; b++)
				niv[b] = m_nivCitit[b].load();
			if (versiune)
				*versiune = m_versiune.load();
		}

		void goleste()
		{
			for (int i = 0; i < FFT_N; i++)
				m_tampon[i] = 0.0;
			for (int b = 0; b < BENZI; b++)
			{
				m_niv[b] = SPECTRU_MINIM_DB;
				m_nivCitit[b].store(SPECTRU_MINIM_DB);
			}
		}

	private:
		void calculeaza()
		{
			for (int i = 0; i < FFT_N; i++)
			{
				m_re[i] = m_tampon[(m_poz + i) % FFT_N] * m_fereastra[i];
				m_im[i] = 0.0;
			}
			fft(m_re, m_im);
			const double latime = (double)RATA / FFT_N;
			/* a full-scale sine (amplitude 1) has at its peak (suma_ferestrei / 2)^2 */
			const double norma = 4.0 / (m_suma_ferestrei * m_suma_ferestrei);
			for (int b = 0; b < BENZI; b++)
			{
				double f = frecventaBanda(b);
				int k0 = (int)floor(f / M_SQRT2 / latime);
				int k1 = (int)ceil(f * M_SQRT2 / latime);
				if (k0 < 1)
					k0 = 1;
				if (k1 > FFT_N / 2 - 1)
					k1 = FFT_N / 2 - 1;
				if (k1 < k0)
					k1 = k0;
				double p = 0.0;
				for (int k = k0; k <= k1; k++)
					p += m_re[k] * m_re[k] + m_im[k] * m_im[k];
				/* Hann window splits sine energy over ~1,5 bins: sum over band brings it back */
				double db = p > 0.0 ? 10.0 * log10(p * norma / 1.5) : SPECTRU_MINIM_DB;
				if (db < SPECTRU_MINIM_DB)
					db = SPECTRU_MINIM_DB;
				if (db >= m_niv[b])
					m_niv[b] = db;
				else
					m_niv[b] = db > m_niv[b] - 6.0 ? db : m_niv[b] - 6.0;
				m_nivCitit[b].store(m_niv[b]);
			}
			m_versiune.fetch_add(1);
		}

		int m_poz, m_numarate;
		std::vector<double> m_re, m_im, m_fereastra, m_tampon;
		double m_suma_ferestrei;
		double m_niv[BENZI];
		std::atomic<double> m_nivCitit[BENZI];
		std::atomic<unsigned> m_versiune;
	};

	/* ---------------------------------------------------------------- own effects, stereo, without direct path delay Memory
	 * is allocated only when building the session, on the control thread. The four rings are reused;
	 * reset invalidates only the number of written samples, without large clearing on the audio
	 * thread. On change: 30 ms towards direct audio, reset O(1), 30 ms towards new effect. Intermediate
	 * requests are merged into the last target. Direct path does not stop and does not wait for
	 * echo/reverb. Reverbs use four delays, damping with one pole and orthogonal matrix /2;
	 * loop has gain at most 0,84, so free energy decreases. There are no effect libraries.
	 */
	class Efecte
	{
	public:
		enum { NUMAR = 16, CAPACITATE = 16384, LINII = 4 };
		Efecte(): m_memorie(CAPACITATE * LINII), m_cerut(0), m_activ(0), m_mix(0.0),
			m_sin(0.0), m_cos(1.0), m_rotSin(0.0), m_rotCos(1.0), m_feedback(0.0), m_amortizare(0.0),
			m_umed(0.0), m_jos(0.0), m_sus(0.0)
		{
			configureaza(0);
		}

		void seteaza(int efect) { m_cerut = efect >= 0 && efect < NUMAR ? efect : 0; }
		bool activa() const { return m_activ != 0 || m_cerut != 0; }

		/* Returns peak for the already existing previous gain detector. */
		double prelucreaza(double *date, int n)
		{
			double varf = 0.0;
			for (int i = 0; i < n; i++)
			{
				pas(date + 2 * i);
				double v = fabs(date[2 * i]) > fabs(date[2 * i + 1]) ? fabs(date[2 * i]) : fabs(date[2 * i + 1]);
				if (v > varf)
					varf = v;
			}
			/* Recursive oscillator does not require trigonometry per sample and does not drift in long runs. */
			if (m_activ >= 7 && m_activ <= 11)
			{
				double norma = 1.0 / sqrt(m_sin * m_sin + m_cos * m_cos);
				m_sin *= norma;
				m_cos *= norma;
			}
			return varf;
		}

	private:
		void configureaza(int efect)
		{
			m_activ = efect;
			for (int i = 0; i < LINII; i++)
			{
				m_poz[i] = m_valide[i] = 0;
				m_intarziere[i] = 1;
				m_filtrat[i] = m_f1[i] = m_f2[i] = 0.0;
				for (int c = 0; c < CANALE; c++)
					m_fazare[c][i] = 0.0;
			}
			m_sin = 0.0;
			m_cos = 1.0;
			double hz = 0.0;
			if (efect == 3)
			{
				m_intarziere[0] = 1103; m_intarziere[1] = 1429; m_intarziere[2] = 1693; m_intarziere[3] = 2017;
				m_feedback = 0.55; m_amortizare = 0.42; m_umed = 0.24;
			}
			else if (efect == 4)
			{
				m_intarziere[0] = 2141; m_intarziere[1] = 2909; m_intarziere[2] = 3469; m_intarziere[3] = 4057;
				m_feedback = 0.72; m_amortizare = 0.32; m_umed = 0.32;
			}
			else if (efect == 5)
			{
				m_intarziere[0] = 3911; m_intarziere[1] = 4937; m_intarziere[2] = 6211; m_intarziere[3] = 7919;
				m_feedback = 0.84; m_amortizare = 0.22; m_umed = 0.38;
			}
			else if (efect == 6)
			{
				m_intarziere[0] = 5521; m_intarziere[1] = 6673; m_intarziere[2] = 7993; m_intarziere[3] = 11587;
				m_feedback = 0.69; m_amortizare = 0.18; m_umed = 0.34;
			}
			else if (efect == 7) hz = 0.75;
			else if (efect == 8) hz = 0.23;
			else if (efect == 9) hz = 0.32;
			else if (efect == 10) hz = 5.0;
			else if (efect == 11) hz = 4.2;
			m_rotSin = sin(2.0 * M_PI * hz / RATA);
			m_rotCos = cos(2.0 * M_PI * hz / RATA);
			m_jos = 1.0 - exp(-2.0 * M_PI * (efect == 14 ? 450.0 : 180.0) / RATA);
			m_sus = 1.0 - exp(-2.0 * M_PI * (efect == 14 ? 2300.0 : 4200.0) / RATA);
		}

		inline double citeste(int linie, int inapoi) const
		{
			if (inapoi > m_valide[linie])
				return 0.0;
			int poz = m_poz[linie] - inapoi;
			if (poz < 0)
				poz += CAPACITATE;
			return m_memorie[linie * CAPACITATE + poz];
		}

		inline double fractionar(int linie, double inapoi) const
		{
			int n = (int)inapoi;
			double t = inapoi - n;
			return citeste(linie, n) * (1.0 - t) + citeste(linie, n + 1) * t;
		}

		inline void scrie(int linie, double x)
		{
			/* Memory safety limit is not reached with normal audio signal. */
			m_memorie[linie * CAPACITATE + m_poz[linie]] = (float)limiteaza(x, -256.0, 256.0);
			if (++m_poz[linie] == CAPACITATE)
				m_poz[linie] = 0;
			if (m_valide[linie] < CAPACITATE)
				m_valide[linie]++;
		}

		void pas(double *date)
		{
			const double pas_mix = 1.0 / (RAMPA_MS * 0.001 * RATA);
			if (m_activ != m_cerut)
			{
				m_mix -= pas_mix;
				if (m_mix <= 0.0)
				{
					m_mix = 0.0;
					configureaza(m_cerut);
				}
			}
			else if (m_activ != 0 && m_mix < 1.0)
			{
				m_mix += pas_mix;
				if (m_mix > 1.0)
					m_mix = 1.0;
			}
			if (!m_activ)
				return;
			double l = date[0], r = date[1], el = l, er = r;
			if (m_activ == 1 || m_activ == 2)
			{
				int d = m_activ == 1 ? 14880 : 13920;
				double a = citeste(0, d), b = citeste(1, d);
				m_filtrat[0] += 0.28 * (a - m_filtrat[0]);
				m_filtrat[1] += 0.28 * (b - m_filtrat[1]);
				/* And memory input rises smoothly: first echo does not start with an edge after 310 ms. */
				scrie(0, m_mix * l + (m_activ == 1 ? 0.38 * m_filtrat[0] : 0.46 * m_filtrat[1]));
				scrie(1, m_mix * r + (m_activ == 1 ? 0.38 * m_filtrat[1] : 0.46 * m_filtrat[0]));
				el = 0.82 * l + 0.32 * a;
				er = 0.82 * r + 0.32 * b;
			}
			else if (m_activ >= 3 && m_activ <= 6)
			{
				for (int j = 0; j < LINII; j++)
					m_filtrat[j] += m_amortizare * (citeste(j, m_intarziere[j]) - m_filtrat[j]);
				double a = m_filtrat[0], b = m_filtrat[1], c = m_filtrat[2], d = m_filtrat[3];
				scrie(0, 0.4 * m_mix * l + m_feedback * 0.5 * (a + b + c + d));
				scrie(1, 0.4 * m_mix * r + m_feedback * 0.5 * (a - b + c - d));
				scrie(2, 0.4 * m_mix * l + m_feedback * 0.5 * (a + b - c - d));
				scrie(3, 0.4 * m_mix * r + m_feedback * 0.5 * (a - b - c + d));
				el = (1.0 - m_umed) * l + m_umed * (a + c);
				er = (1.0 - m_umed) * r + m_umed * (b + d);
				if (m_activ == 6)
				{
					el += 0.14 * citeste(1, 3559);
					er += 0.14 * citeste(0, 5119);
				}
			}
			else if (m_activ == 7 || m_activ == 8 || m_activ == 11)
			{
				double baza = m_activ == 7 ? 600.0 : (m_activ == 8 ? 90.0 : 144.0);
				double adancime = m_activ == 7 ? 180.0 : (m_activ == 8 ? 80.0 : 96.0);
				double a = fractionar(0, baza + adancime * m_sin);
				double b = fractionar(1, baza + adancime * (m_activ == 11 ? m_sin : m_cos));
				scrie(0, m_mix * l + (m_activ == 8 ? 0.3 * a : 0.0));
				scrie(1, m_mix * r + (m_activ == 8 ? 0.3 * b : 0.0));
				/* Mixed vibrato: direct path without delay is kept here too (including TV). */
				el = m_activ == 11 ? 0.15 * l + 0.85 * a : 0.74 * l + 0.26 * a;
				er = m_activ == 11 ? 0.15 * r + 0.85 * b : 0.74 * r + 0.26 * b;
			}
			else if (m_activ == 9)
			{
				double a = 0.35 + 0.22 * m_sin;
				for (int c = 0; c < CANALE; c++)
				{
					double x = c == 0 ? l : r;
					for (int j = 0; j < LINII; j++)
					{
						double y = -a * x + m_fazare[c][j];
						m_fazare[c][j] = x + a * y;
						x = y;
					}
					if (c == 0) el = 0.65 * l + 0.35 * x;
					else er = 0.65 * r + 0.35 * x;
				}
			}
			else if (m_activ == 10)
			{
				el = l * (0.77 + 0.23 * m_sin);
				er = r * (0.77 + 0.23 * m_sin);
			}
			else if (m_activ == 12)
			{
				el = l + 0.35 * (l - r);
				er = r + 0.35 * (r - l);
			}
			else if (m_activ == 13 || m_activ == 14)
			{
				double x = 0.5 * (l + r);
				m_f1[0] += m_jos * (x - m_f1[0]);
				x -= m_f1[0];
				m_f2[0] += m_sus * (x - m_f2[0]);
				double y = 1.4 * m_f2[0];
				if (m_activ == 13)
					y = y / (1.0 + 0.4 * fabs(y));
				el = er = y;
			}
			else if (m_activ == 15)
			{
				/* Attenuates center above 180 Hz; center bass remains. Does not separate every voice. */
				double mijloc = 0.5 * (l + r), lateral = 0.5 * (l - r);
				m_f1[0] += m_jos * (mijloc - m_f1[0]);
				el = m_f1[0] + lateral;
				er = m_f1[0] - lateral;
			}
			if (m_activ >= 7 && m_activ <= 11)
			{
				double s = m_sin * m_rotCos + m_cos * m_rotSin;
				m_cos = m_cos * m_rotCos - m_sin * m_rotSin;
				m_sin = s;
			}
			date[0] = l + m_mix * (el - l);
			date[1] = r + m_mix * (er - r);
		}

		std::vector<float> m_memorie;
		int m_cerut, m_activ;
		double m_mix;
		int m_poz[LINII], m_valide[LINII], m_intarziere[LINII];
		double m_filtrat[LINII], m_f1[LINII], m_f2[LINII], m_fazare[CANALE][LINII];
		double m_sin, m_cos, m_rotSin, m_rotCos, m_feedback, m_amortizare, m_umed, m_jos, m_sus;
	};

	/* ---------------------------------------------------------------- processing chain */
	class Lant
	{
	public:
		Lant(): m_pregain_minim(1.0), m_pregain_tinta(1.0), m_pregain(1.0), m_varf(0.0), m_env(0.0), m_gr(1.0),
			m_lim(1.0), m_fade(0.0), m_fade_tinta(0.0), m_iesire(1.0), m_benziActive(0), m_limitari(0)
		{
			for (int i = 0; i < BENZI; i++)
			{
				m_acum[i] = 0.0;
				m_filtre[i].identitate();
			}
			recalculeazaPregain();
		}

		/* new settings (between two processings, on the same thread) */
		void seteaza(const Setari &s)
		{
			bool benziNoi = false;
			for (int i = 0; i < BENZI; i++)
			{
				double g = limiteaza(s.benzi[i], CASTIG_MINIM_DB, CASTIG_MAXIM_DB);
				if (g != m_s.benzi[i])
					benziNoi = true;
				m_s.benzi[i] = g;
			}
			m_s.noapte = s.noapte;
			m_s.efect = s.efect >= 0 && s.efect < Efecte::NUMAR ? s.efect : 0;
			m_efecte.seteaza(m_s.efect);
			m_s.nivel_db = limiteaza(s.nivel_db, -12.0, 12.0);
			m_s.volum = limiteaza(s.volum, 0.0, 1.0);
			m_s.mut = s.mut;
			if (benziNoi)
				recalculeazaPregain();
		}

		const Setari &setari() const { return m_s; }

		/* up = audio rises in RAMPA_MS, otherwise falls */
		void rampa(bool sus) { m_fade_tinta = sus ? 1.0 : 0.0; }
		bool tacut() const { return m_fade == 0.0 && m_fade_tinta == 0.0; }

		/* jumps directly to target (start of a stream: no approach on bands, no ramp on volume) */
		void aseazaBenzile()
		{
			for (int i = 0; i < BENZI; i++)
			{
				m_acum[i] = m_s.benzi[i];
				m_filtre[i].varf(frecventaBanda(i), m_acum[i], Q_BANDA, RATA);
				m_filtre[i].reseteaza();
			}
			m_pregain = m_pregain_tinta;
			m_iesire = m_s.mut ? 0.0 : dbLaLiniar(m_s.nivel_db) * m_s.volum;
			m_env = 0.0;
			m_gr = m_s.noapte ? dbLaLiniar(8.0) : 1.0;
			m_lim = 1.0;
		}

		/* previous gain from now (after audio peaks) and the lowest possible (minus the largest rise) */
		double pregainDb() const { return 20.0 * log10(m_pregain_tinta); }
		double pregainMinimDb() const { return 20.0 * log10(m_pregain_minim); }
		unsigned limitari() const { return m_limitari; }
		int benziActive() const { return m_benziActive; }

		/* total response of the 10 filters at f (dB), for current target, without previous gain */
		double raspunsDb(double f) const
		{
			double s = 0.0;
			for (int i = 0; i < BENZI; i++)
			{
				if (m_s.benzi[i] == 0.0)
					continue;
				Biquad b;
				b.varf(frecventaBanda(i), m_s.benzi[i], Q_BANDA, RATA);
				s += b.raspunsDb(f, RATA);
			}
			return s;
		}

		void prelucreaza(float *date, int cadre)
		{
			int facut = 0;
			while (facut < cadre)
			{
				int n = cadre - facut;
				if (n > BUCATA)
					n = BUCATA;
				apropie();
				bucata(date + 2 * facut, n);
				facut += n;
			}
		}

	private:
		void recalculeazaPregain()
		{
			double maxim = 0.0;
			for (int k = 0; k < PUNCTE_RASPUNS; k++)
			{
				double f = 20.0 * pow(1000.0, (double)k / (PUNCTE_RASPUNS - 1));
				double r = raspunsDb(f);
				if (r > maxim)
					maxim = r;
			}
			m_pregain_minim = dbLaLiniar(-maxim);
			if (m_pregain_tinta < m_pregain_minim)
				m_pregain_tinta = m_pregain_minim;
		}

		/* bands approach target by at most PAS_DB */
		void apropie()
		{
			m_benziActive = 0;
			for (int i = 0; i < BENZI; i++)
			{
				double t = m_s.benzi[i];
				if (m_acum[i] != t)
				{
					double d = t - m_acum[i];
					if (d > PAS_DB)
						d = PAS_DB;
					else if (d < -PAS_DB)
						d = -PAS_DB;
					m_acum[i] += d;
					if (fabs(m_acum[i] - t) < 1e-9)
						m_acum[i] = t;
					m_filtre[i].varf(frecventaBanda(i), m_acum[i], Q_BANDA, RATA);
				}
				if (m_acum[i] != 0.0)
					m_benziActive++;
			}
		}

		void bucata(float *date, int n)
		{
			/* Residue verification is done once per piece, not for every sample. */
			bool ocolite[BENZI];
			for (int b = 0; b < BENZI; b++)
				ocolite[b] = m_acum[b] == 0.0 && m_filtre[b].poateOcoli();
			/* first bands, with piece peak after them (previous gain sees the peak of the piece it scales) */
			double varf_bucata = 0.0;
			for (int i = 0; i < n; i++)
			{
				double l = (double)date[2 * i] + ANTI_DENORMAL, r = (double)date[2 * i + 1] + ANTI_DENORMAL;
				for (int b = 0; b < BENZI; b++)
				{
					Biquad &f = m_filtre[b];
					if (ocolite[b])
					{
						f.ocolire(l, 0);
						f.ocolire(r, 1);
					}
					else
					{
						l = f.pas(l, 0);
						r = f.pas(r, 1);
					}
				}
				m_lucru[2 * i] = l;
				m_lucru[2 * i + 1] = r;
				double v = fabs(l) > fabs(r) ? fabs(l) : fabs(r);
				if (v > varf_bucata)
					varf_bucata = v;
			}
			/* No effect: single verification per piece, no access to effect memory.
			 * Effect precedes automatic gain, Night, Level, and final limiter. */
			if (m_efecte.activa())
				varf_bucata = m_efecte.prelucreaza(m_lucru, n);
			m_varf *= exp(-(double)n / (REVENIRE_VARF_S * RATA));
			if (varf_bucata > m_varf)
				m_varf = varf_bucata;
			m_pregain_tinta = limiteaza(m_varf > PLAFON_INAINTE ? PLAFON_INAINTE / m_varf : 1.0, m_pregain_minim, 1.0);

			/* scalar gains pass linearly from old to new value over piece length */
			const double pregain0 = m_pregain;
			double pregain1 = m_pregain_tinta;
			const double pas_pre = dbLaLiniar(PAS_DB);
			if (pregain1 > pregain0 * pas_pre)
				pregain1 = pregain0 * pas_pre;
			else if (pregain1 < pregain0 / pas_pre)
				pregain1 = pregain0 / pas_pre;
			m_pregain = pregain1;

			/* volume and level: up at most ~1 dB per piece, down instantly (linearly per piece) */
			const double tinta_iesire = m_s.mut ? 0.0 : dbLaLiniar(m_s.nivel_db) * m_s.volum;
			const double iesire0 = m_iesire;
			double iesire1 = tinta_iesire;
			if (iesire1 > iesire0)
			{
				double sus = iesire0 < 0.01 ? 0.01 : iesire0 * 1.12;
				if (iesire1 > sus)
					iesire1 = sus;
			}
			m_iesire = iesire1;

			const double pas_fade = 1.0 / (RAMPA_MS * 0.001 * RATA);
			const double k_atac = 1.0 - exp(-1.0 / (0.010 * RATA));
			const double k_revenire = 1.0 - exp(-1.0 / (0.250 * RATA));
			const double k_gr = 1.0 - exp(-1.0 / (0.005 * RATA));
			const double k_lim = 1.0 - exp(-1.0 / (0.080 * RATA));
			const bool noapte = m_s.noapte;

			for (int i = 0; i < n; i++)
			{
				double t = (double)(i + 1) / n;
				double l = m_lucru[2 * i], r = m_lucru[2 * i + 1];
				double g = pregain0 + (pregain1 - pregain0) * t;
				l *= g;
				r *= g;
				double tinta_gr = 1.0;
				if (noapte)
				{
					double p = 0.5 * (l * l + r * r);
					m_env += (p > m_env ? k_atac : k_revenire) * (p - m_env);
					double nivel = m_env > 1e-12 ? 10.0 * log10(m_env) : -120.0;
					/* threshold -30 dBFS, ratio 3:1, soft knee of 6 dB, then +8 dB */
					double peste = nivel + 30.0, red = 0.0;
					if (peste > 3.0)
						red = peste * (1.0 - 1.0 / 3.0);
					else if (peste > -3.0)
						red = (1.0 - 1.0 / 3.0) * (peste + 3.0) * (peste + 3.0) / 12.0;
					tinta_gr = dbLaLiniar(8.0 - red);
				}
				m_gr += k_gr * (tinta_gr - m_gr);
				double o = (iesire0 + (iesire1 - iesire0) * t) * m_gr;
				l *= o;
				r *= o;
				/* limiter: attack instantly, release in ~80 ms */
				double varf = fabs(l) > fabs(r) ? fabs(l) : fabs(r);
				if (varf * m_lim > PLAFON)
				{
					m_lim = PLAFON / varf;
					m_limitari++;
				}
				else
				{
					m_lim += k_lim * (1.0 - m_lim);
					/* and release must respect the current sample ceiling */
					if (varf * m_lim > PLAFON)
					{
						m_lim = PLAFON / varf;
						m_limitari++;
					}
				}
				l *= m_lim;
				r *= m_lim;
				if (m_fade < m_fade_tinta)
				{
					m_fade += pas_fade;
					if (m_fade > m_fade_tinta)
						m_fade = m_fade_tinta;
				}
				else if (m_fade > m_fade_tinta)
				{
					m_fade -= pas_fade;
					if (m_fade < m_fade_tinta)
						m_fade = m_fade_tinta;
				}
				date[2 * i] = (float)(l * m_fade);
				date[2 * i + 1] = (float)(r * m_fade);
			}
		}

		Setari m_s;
		Efecte m_efecte;
		Biquad m_filtre[BENZI];
		double m_acum[BENZI];
		double m_pregain_minim, m_pregain_tinta, m_pregain, m_varf;
		double m_lucru[BUCATA * CANALE];
		double m_env, m_gr, m_lim, m_fade, m_fade_tinta, m_iesire;
		int m_benziActive;
		unsigned m_limitari;
	};

	/* ---------------------------------------------------------------- PTS on 33 bits (90 kHz) */
	const uint64_t MASCA_PTS = ((uint64_t)1 << 33) - 1;

	/* a - b, with rollover of 33-bit clock: in -2^32 .. 2^32-1 */
	inline int64_t diferentaPts(uint64_t a, uint64_t b)
	{
		int64_t d = (int64_t)((a - b) & MASCA_PTS);
		if (d >= ((int64_t)1 << 32))
			d -= (int64_t)1 << 33;
		return d;
	}

	/* ---------------------------------------------------------------- image clock (TV channels) */
	class CeasImagine
	{
	public:
		static const int FEREASTRA_MS = 3000;     /* readings from which the one near frame change is chosen */
		/* source that states its unit (board sync) gives image clock continuously, not in frame steps:
		   short window, so an image jump back (board holds image) enters sync in hundredths, not 3 s */
		static const int FEREASTRA_EXACTA_MS = 150;
		static const int VECHI_MS = 1000;         /* no new reading for this long: clock is no longer known */
		static const int MASURA_MS = 800;         /* how much is measured for unit */
		static const int64_t SALT = 45000;        /* 500 ms: other stream, clock starts again */

		CeasImagine() { reseteaza(); }

		void reseteaza()
		{
			m_unitate = 0;
			m_prima_t = -1;
			m_prima = 0;
			m_ref_ok = false;
			m_ref = 0;
			m_n = 0;
			m_ultima_t = -1;
			m_fereastra = FEREASTRA_MS;
		}

		/* a decoder reading: `brut` as given by driver, `t_ms` monotonic clock; `unitate_stiuta` (1 = ms, 90 = 90 kHz)
		   when source states its unit (board sync HiSilicon gives ms), without the MASURA_MS learning ones */
		void citire(long long brut, int64_t t_ms, int unitate_stiuta = 0)
		{
			if (brut <= 0)
				return;
			if (m_unitate == 0 && (unitate_stiuta == 1 || unitate_stiuta == 90))
				m_unitate = unitate_stiuta;
			m_fereastra = unitate_stiuta ? FEREASTRA_EXACTA_MS : FEREASTRA_MS;
			if (m_unitate == 0)
			{
				if (m_prima_t < 0 || t_ms < m_prima_t)
				{
					m_prima_t = t_ms;
					m_prima = brut;
					return;
				}
				if (t_ms - m_prima_t < MASURA_MS)
					return;
				double rata = (double)(brut - m_prima) / (double)(t_ms - m_prima_t);
				if (rata > 0.5 && rata < 1.5)
					m_unitate = 1;
				else if (rata > 45.0 && rata < 135.0)
					m_unitate = 90;
				else
				{
					/* image is still (pause) or jumped: measurement starts again */
					m_prima_t = t_ms;
					m_prima = brut;
					return;
				}
			}
			uint64_t p90 = ((uint64_t)brut * (uint64_t)(m_unitate == 1 ? 90 : 1)) & MASCA_PTS;
			int64_t off = diferentaPts(p90, ((uint64_t)t_ms * 90u) & MASCA_PTS);
			int64_t abatere = off - (m_ref + cea_mai_buna());
			if (!m_ref_ok || abatere > SALT || abatere < -SALT)
			{
				m_ref = off;
				m_ref_ok = true;
				m_n = 0;
			}
			/* window: those older than m_fereastra exit */
			int k = 0;
			for (int i = 0; i < m_n; i++)
				if (t_ms - m_t[i] <= m_fereastra)
				{
					m_t[k] = m_t[i];
					m_d[k] = m_d[i];
					k++;
				}
			m_n = k;
			if (m_n == MAX_CITIRI)
			{
				for (int i = 1; i < m_n; i++)
				{
					m_t[i - 1] = m_t[i];
					m_d[i - 1] = m_d[i];
				}
				m_n--;
			}
			m_t[m_n] = t_ms;
			m_d[m_n] = off - m_ref;
			m_n++;
			m_ultima_t = t_ms;
		}

		/* image PTS at moment `t_ms` (90 kHz, 33 bits); false when unknown (unit, old readings) */
		bool la(int64_t t_ms, uint64_t &pts) const
		{
			if (m_unitate == 0 || !m_ref_ok || m_n == 0 || m_ultima_t < 0 || t_ms - m_ultima_t > VECHI_MS)
				return false;
			pts = (uint64_t)((int64_t)((uint64_t)t_ms * 90u & MASCA_PTS) + m_ref + cea_mai_buna()) & MASCA_PTS;
			return true;
		}

		int unitate() const { return m_unitate; }

	private:
		static const int MAX_CITIRI = 64;

		int64_t cea_mai_buna() const
		{
			if (m_n == 0)
				return 0;
			int64_t m = m_d[0];
			for (int i = 1; i < m_n; i++)
				if (m_d[i] > m)
					m = m_d[i];
			return m;
		}

		int m_unitate;                /* 0 not yet known, 1 ms, 90 = 90 kHz */
		int64_t m_prima_t;
		long long m_prima;
		bool m_ref_ok;
		int64_t m_ref;
		int64_t m_t[MAX_CITIRI], m_d[MAX_CITIRI];
		int m_n;
		int64_t m_ultima_t;
		int m_fereastra;
	};

	/* ---------------------------------------------------------------- sync decision (TV channels) */
	struct SincronImagine
	{
		enum Fapta { MERGE, TACERE, ARUNCA };
		static constexpr double PRAG_S = 0.030;        /* on audio start: above this silence or drop */
		/* while audio runs: small deviations (dmix period steps, clock readings) are matched by ratio, slowly and
		   inaudibly; only above this it cuts (with ramp), so corrections for a few milliseconds are not heard */
		static constexpr double PRAG_MERS_S = 0.080;
		static constexpr double K = 0.1;               /* 10 ms -> 1000 millionths */
		static constexpr double MAX_ABATERE = 0.002;   /* like Matching: inaudible */

		Fapta fapta;
		int cadre;            /* at SILENCE (how many silence frames before audio) and DROP (how many are dropped) */
		double raport;        /* at RUNNING: input frames per output frame */
		double eroare_s;      /* > 0: audio would exit early */

		/* pts_sunet: PTS of sample about to enter board; intarziere_s: time until heard (ALSA and board);
		   pts_imagine: image PTS now; potrivire_s: how much later audio should be heard (user adjustment) */
		static SincronImagine decide(uint64_t pts_sunet, double intarziere_s, uint64_t pts_imagine, double potrivire_s,
			double prag_s = PRAG_S)
		{
			SincronImagine d;
			d.eroare_s = (double)diferentaPts(pts_sunet, pts_imagine) / 90000.0 - intarziere_s + potrivire_s;
			d.cadre = 0;
			d.raport = 1.0;
			if (d.eroare_s > prag_s)
			{
				d.fapta = TACERE;
				d.cadre = (int)(d.eroare_s * RATA);
			}
			else if (d.eroare_s < -prag_s)
			{
				d.fapta = ARUNCA;
				d.cadre = (int)(-d.eroare_s * RATA);
			}
			else
			{
				d.fapta = MERGE;
				d.raport = 1.0 - limiteaza(K * d.eroare_s, -MAX_ABATERE, MAX_ABATERE);
			}
			return d;
		}
	};

	/* ---------------------------------------------------------------- buffer with clock matching */
	class Potrivire
	{
	public:
		static constexpr double K = 0.02;             /* 50 ms over target -> 1000 millionths faster */
		static constexpr double MAX_ABATERE = 0.002;  /* at most 2000 millionths (3,5 cents, inaudible) */
		static constexpr double SARITURA_S = 0.35;    /* above this much over target, surplus is dropped */

		/* capacity and target in frames */
		Potrivire(int capacitate = RATA * 2, int tinta = RATA * 150 / 1000):
			m_cap(capacitate), m_tinta(tinta), m_tampon((size_t)capacitate * CANALE, 0.0f),
			m_scris(0), m_citit(0), m_poz(0.0), m_raport(1.0), m_umplere(0.0), m_asteapta(true), m_fix(false),
			m_extern(false), m_raport_extern(1.0), m_ultim_l(0.0), m_ultim_r(0.0), m_goluri(0), m_aruncate(0)
		{
			m_ist[0] = m_ist[1] = 0.0f;
		}

		/* writes frames (decoding thread); what doesn't fit is dropped and counted */
		void scrie(const float *date, int cadre)
		{
			uint64_t s = m_scris.load(std::memory_order_relaxed), c = m_citit.load(std::memory_order_acquire);
			int liber = m_cap - (int)(s - c) - 1;
			if (liber < 0)
				liber = 0;
			if (cadre > liber)
			{
				m_aruncate.fetch_add(cadre - liber);
				cadre = liber;
			}
			for (int i = 0; i < cadre; i++)
			{
				size_t p = (size_t)((s + i) % m_cap) * CANALE;
				m_tampon[p] = date[2 * i];
				m_tampon[p + 1] = date[2 * i + 1];
			}
			m_scris.store(s + cadre, std::memory_order_release);
		}

		int umplere() const
		{
			return (int)(m_scris.load(std::memory_order_acquire) - m_citit.load(std::memory_order_acquire));
		}

		/* gives exactly `cadre` output frames (board thread); -> how many came from buffer (rest silence) */
		int citeste(float *iesire, int cadre)
		{
			int disponibil = umplere();
			if (m_asteapta)
			{
				if (disponibil < m_tinta)
				{
					linisteCoborata(iesire, 0, cadre);
					return 0;
				}
				m_asteapta = false;
				m_umplere = disponibil;
				m_poz = 0.0;
			}
			/* deviation measured slowly (constant ~2 s), ratio based on it */
			m_umplere += (disponibil - m_umplere) * ((double)cadre / (2.0 * RATA));
			double abatere = (m_umplere - m_tinta) / (double)RATA;
			if (abatere > SARITURA_S && !m_extern)
			{
				int arunca = disponibil - m_tinta;
				if (arunca > 0)
				{
					m_citit.fetch_add((uint64_t)arunca, std::memory_order_acq_rel);
					m_aruncate.fetch_add(arunca);
					disponibil -= arunca;
				}
				m_umplere = disponibil;
				abatere = 0.0;
			}
			m_raport = m_fix ? 1.0 : (m_extern ? m_raport_extern : 1.0 + limiteaza(K * abatere, -MAX_ABATERE, MAX_ABATERE));
			int produse = 0;
			for (int i = 0; i < cadre; i++)
			{
				/* Hermite: x-1 (last consumed frame), x0, x1, x2 */
				if (3 > disponibil)
				{
					m_goluri.fetch_add(1);
					m_asteapta = true;
					linisteCoborata(iesire, i, cadre);
					break;
				}
				double fr = m_poz;
				uint64_t baza = m_citit.load(std::memory_order_relaxed);
				for (int c = 0; c < CANALE; c++)
				{
					double xm1 = m_ist[c];
					double x0 = esantion(baza, 0, c);
					double x1 = esantion(baza, 1, c);
					double x2 = esantion(baza, 2, c);
					double c1 = 0.5 * (x1 - xm1);
					double c2 = xm1 - 2.5 * x0 + 2.0 * x1 - 0.5 * x2;
					double c3 = 0.5 * (x2 - xm1) + 1.5 * (x0 - x1);
					iesire[2 * i + c] = (float)(((c3 * fr + c2) * fr + c1) * fr + x0);
				}
				m_ultim_l = iesire[2 * i];
				m_ultim_r = iesire[2 * i + 1];
				produse++;
				m_poz += m_raport;
				int inainte = (int)m_poz;
				if (inainte > 0)
				{
					m_ist[0] = (float)esantion(baza, inainte - 1, 0);
					m_ist[1] = (float)esantion(baza, inainte - 1, 1);
					m_citit.store(baza + inainte, std::memory_order_release);
					disponibil -= inainte;
					m_poz -= inainte;
				}
			}
			return produse;
		}

		/* starts again (new stream): buffer empty, waits for target */
		void goleste()
		{
			m_citit.store(m_scris.load(std::memory_order_acquire), std::memory_order_release);
			m_asteapta = true;
			m_poz = 0.0;
		}

		/* without clock matching (source without own clock, e.g., a file): ratio remains 1 */
		void faraPotrivire() { m_fix = true; }

		/* how much audio gathers before start and after a gap (and around which the buffer is kept); from
		   thread opening session, before threads start */
		void setTinta(int cadre) { m_tinta = cadre > 0 && cadre < m_cap / 2 ? cadre : m_tinta; }

		/* TV channels: audio starts when image sync says so (after silence or drop decided on first sample),
		   not at target; board thread */
		void porneste()
		{
			if (!m_asteapta)
				return;
			m_asteapta = false;
			m_umplere = umplere();
			m_poz = 0.0;
		}

		/* TV channels: ratio is given by image sync (SincronImagine), not buffer fill; jump over
		   SARITURA_S is no longer done here (sync does it, via drop) */
		void raportExtern(double r)
		{
			m_extern = true;
			m_raport_extern = limiteaza(r, 1.0 - MAX_ABATERE, 1.0 + MAX_ABATERE);
		}

		/* board thread: drops at most `cadre` frames from start (audio is behind image), leaving 3 for interpolation;
		   -> how many were dropped */
		int arunca(int cadre)
		{
			int disponibil = umplere() - 3;
			if (cadre > disponibil)
				cadre = disponibil;
			if (cadre <= 0)
				return 0;
			uint64_t baza = m_citit.load(std::memory_order_relaxed) + (uint64_t)cadre;
			m_ist[0] = (float)esantion(baza, -1, 0);
			m_ist[1] = (float)esantion(baza, -1, 1);
			m_citit.store(baza, std::memory_order_release);
			m_aruncate.fetch_add(cadre);
			return cadre;
		}

		/* number of the frame entering next (writer) and the one exiting next (reader), from start */
		uint64_t scrise() const { return m_scris.load(std::memory_order_acquire); }
		uint64_t citite() const { return m_citit.load(std::memory_order_acquire); }
		double raport() const { return m_raport; }
		unsigned goluri() const { return m_goluri.load(); }
		unsigned aruncate() const { return m_aruncate.load(); }
		int tinta() const { return m_tinta; }
		int capacitate() const { return m_cap - 1; }
		bool asteapta() const { return m_asteapta; }

	private:
		double esantion(uint64_t baza, int k, int c) const
		{
			return m_tampon[(size_t)((baza + (uint64_t)(int64_t)k) % (uint64_t)m_cap) * CANALE + c];
		}

		/* last sample drops to zero in a few tens of frames, rest silence (no popping step) */
		void linisteCoborata(float *iesire, int de_la, int cadre)
		{
			for (int i = de_la; i < cadre; i++)
			{
				m_ultim_l *= 0.93;
				m_ultim_r *= 0.93;
				if (fabs(m_ultim_l) < 1e-6)
					m_ultim_l = 0.0;
				if (fabs(m_ultim_r) < 1e-6)
					m_ultim_r = 0.0;
				iesire[2 * i] = (float)m_ultim_l;
				iesire[2 * i + 1] = (float)m_ultim_r;
			}
		}

		int m_cap, m_tinta;
		std::vector<float> m_tampon;
		std::atomic<uint64_t> m_scris, m_citit;
		double m_poz, m_raport, m_umplere;
		bool m_asteapta, m_fix, m_extern;
		double m_raport_extern;
		double m_ultim_l, m_ultim_r;
		float m_ist[CANALE];
		std::atomic<unsigned> m_goluri, m_aruncate;
	};

	/* ---------------------------------------------------------------- buffer PTS marks (TV channels) Pairs
	   (number of frame written to buffer, its PTS): written by decoding thread, read by board thread. */
	class MarcajePts
	{
	public:
		MarcajePts(): m_inceput(0), m_numar(0) { m_lacat.clear(); }

		void marcheaza(uint64_t cadru, uint64_t pts)
		{
			Lacat l(m_lacat);
			if (m_numar == N)
			{
				m_inceput = (m_inceput + 1) % N;
				m_numar--;
			}
			const int i = (m_inceput + m_numar) % N;
			m_cadru[i] = cadru;
			m_pts[i] = pts & MASCA_PTS;
			m_numar++;
		}

		/* PTS of frame `cadru` (from mark before it, 48 kHz = 15/8 steps of 90 kHz per frame) */
		bool ptsLa(uint64_t cadru, uint64_t &pts)
		{
			Lacat l(m_lacat);
			while (m_numar > 1 && m_cadru[(m_inceput + 1) % N] <= cadru &&
				cadru - m_cadru[(m_inceput + 1) % N] > (uint64_t)RATA)
			{
				m_inceput = (m_inceput + 1) % N;
				m_numar--;
			}
			if (!m_numar)
				return false;
			int ales = m_inceput;
			for (int i = m_numar; i-- > 0;)
				if (m_cadru[(m_inceput + i) % N] <= cadru)
				{
					ales = (m_inceput + i) % N;
					break;
				}
			int64_t dif = (int64_t)(cadru - m_cadru[ales]);
			pts = (uint64_t)((int64_t)m_pts[ales] + dif * 15 / 8) & MASCA_PTS;
			return true;
		}

		/* first frame marked after `cadru` (start of next PES in buffer); false if none */
		bool urmatorul(uint64_t cadru, uint64_t &urm)
		{
			Lacat l(m_lacat);
			for (int i = 0; i < m_numar; i++)
				if (m_cadru[(m_inceput + i) % N] > cadru)
				{
					urm = m_cadru[(m_inceput + i) % N];
					return true;
				}
			return false;
		}

	private:
		/* one writer (decoding, at ~25-120 ms) and one reader (board, at 10 ms), operations of a few hundred ns: a lock from
		   <atomic> is enough, without other headers (file remains without links) */
		struct Lacat
		{
			std::atomic_flag &f;
			explicit Lacat(std::atomic_flag &a): f(a) { while (f.test_and_set(std::memory_order_acquire)) {} }
			~Lacat() { f.clear(std::memory_order_release); }
		};
		static const int N = 512;
		std::atomic_flag m_lacat;
		uint64_t m_cadru[N], m_pts[N];
		int m_inceput, m_numar;
	};

	/* ---------------------------------------------------------------- image sync (TV channels), board thread Once
	   per output period (PERIOD frames): -> how many silence frames start the period (PERIOD = all: no
	   clock, before first matched audio, or audio is earlier than a period); rest is read from buffer,
	   with sync ratio.
	   - Before first audio (and after a gap) NOTHING exits until decided on first sample: audio too old is
	     dropped in silence (at most until next PES), early one waits in silence exactly as needed, then starts.
	     First audio waits for stable image clock (CEAS_STABIL_MS). Without proper start in NEPOTRIVIT_MS:
	     UNMATCHED state (engine passes audio to board), still in silence, without breaks.
	   - While running: deviations up to PRAG_MERS_S are matched by ratio; above, this period drops to zero
	     (`coboara`) and correction is done at the next. CORECTII_MAX large corrections in CORECTII_FEREASTRA_MS =
	     image clock is wrong: UNMATCHED.
	   - Without image clock FARA_CEAS_MS: FARA_CEAS. While waiting, the buffer keeps only the last second (oldest audio is
	     dropped) so that new audio is not discarded and timestamps remain on their frames. */
	class SincronTv
	{
	public:
		enum { ASTEAPTA = 0, POTRIVIT = 1, FARA_CEAS = 2, NEPOTRIVIT = 3 };
		enum Eveniment { NIMIC, PORNIT, NEPOTRIVIT_LA_PORNIRE, PREA_MULTE_CORECTII };
		static const int PERIOADA = 480;                /* 10 ms */
		static const int FARA_CEAS_MS = 4000;
		static const int NEPOTRIVIT_MS = 2500;          /* from the first clock read */
		/* at image startup, the tuner holds it for a moment (at SF8008 ~100 ms in the first half-second: VidLocalTime runs
		   slower than the clock): the first audio waits for an interval of CEAS_STABIL_MS during which the image clock
		   ran at the clock rate (deviation under RITM_STABIL), to avoid a correction immediately after startup */
		static const int CEAS_STABIL_MS = 200;
		static constexpr double RITM_STABIL = 0.05;
		static const int CORECTII_MAX = 3;
		static const int CORECTII_FEREASTRA_MS = 10000;
		static constexpr double LATENTA_PLACA_S = 0.060; /* from ALSA to output: track in tuner and output */
		static constexpr double LATENTA_ALSA_S = 0.100;  /* when ALSA does not report latency */

		SincronTv(): faraPornire(false), stare(ASTEAPTA), eroare_ms(0.0), intarziere_ms(0.0), taceri(0), aruncari(0), pana_auzit_s(0.0), m_pornit_ms(0), m_ultim_ceas_bun(0),
			m_tacere_ramasa(0), m_ritm_t(0), m_ritm_pts(0), m_ceas_stabil(false), m_a_pornit(false), m_asteapta_de_la(0),
			m_intarziere_s(-1.0), m_aruncat_pornire(false), m_corectie(-1),
			m_corectie_cadre(0), m_corectii_poz(0)
		{
			for (int i = 0; i < CORECTII_MAX; i++)
				m_corectii[i] = 0;
		}

		void porneste(uint64_t acum_ms) { m_pornit_ms = acum_ms; }

		/* HiSilicon: ALSA opens only after the tuner decoder has taken the track and the tuner provides the image clock (engine,
		   asteaptaPista). While faraPornire is true, pas() holds only the image clock (rate, FARA_CEAS) and the buffer, without
		   determining the first sample and without calculating NEPOTRIVIT_MS; ceasStabil() says when ALSA can be opened. */
		bool faraPornire;
		bool ceasStabil() const { return m_ceas_stabil; }

		/* are_v / pts_v: image clock at moment `acum` (90 kHz); alsa_s: latency reported by ALSA (< 0:
		   unknown); potrivire_s: user adjustment (+ = audio later). `coboara`: period audio drops to zero; `ev`:
		   what happened (for log) */
		int pas(uint64_t acum, bool are_v, uint64_t pts_v, double alsa_s, double potrivire_s, Potrivire &p, MarcajePts &m,
			bool &coboara, Eveniment &ev)
		{
			coboara = false;
			ev = NIMIC;
			if (are_v)
			{
				m_ultim_ceas_bun = acum;
				/* image clock rate over CEAS_STABIL_MS intervals */
				if (!m_ritm_t)
				{
					m_ritm_t = acum;
					m_ritm_pts = pts_v;
				}
				else if (acum - m_ritm_t >= (uint64_t)CEAS_STABIL_MS)
				{
					const double ritm = (double)diferentaPts(pts_v, m_ritm_pts) / 90.0 / (double)(acum - m_ritm_t);
					m_ceas_stabil = fabs(ritm - 1.0) < RITM_STABIL;
					m_ritm_t = acum;
					m_ritm_pts = pts_v;
				}
			}
			else
			{
				m_ritm_t = 0;
				m_ceas_stabil = false;
				uint64_t de_la = m_ultim_ceas_bun ? m_ultim_ceas_bun : m_pornit_ms;
				if (acum - de_la > (uint64_t)FARA_CEAS_MS && stare.load() != FARA_CEAS)
					stare = FARA_CEAS;
				pastreazaCeleNoi(p);
				return PERIOADA;
			}
			if (faraPornire)
			{
				pastreazaCeleNoi(p);
				return PERIOADA;
			}
			if (m_tacere_ramasa > 0)
				return dinTacere();
			/* latency until audible: ALSA (via dmix it jumps by one tuner period) smoothed, plus tuner */
			const double a = alsa_s >= 0.0 && alsa_s < 1.0 ? alsa_s : LATENTA_ALSA_S;
			m_intarziere_s = m_intarziere_s < 0.0 ? a : m_intarziere_s + (a - m_intarziere_s) * 0.05;
			const double intarziere = m_intarziere_s + LATENTA_PLACA_S;
			intarziere_ms = intarziere * 1000.0;
			uint64_t pts_a = 0;

			if (p.asteapta())
			{
				if (!m_asteapta_de_la)
					m_asteapta_de_la = acum;
				if (acum - m_asteapta_de_la > (uint64_t)NEPOTRIVIT_MS && stare.load() != NEPOTRIVIT)
				{
					stare = NEPOTRIVIT;
					ev = NEPOTRIVIT_LA_PORNIRE;
				}
				pastreazaCeleNoi(p);
				/* first audio only with stable image clock; after a gap the clock is already stable */
				if ((!m_a_pornit && !m_ceas_stabil) || p.umplere() < 8)
					return PERIOADA;
				/* after a gap, a few frames (at most 2) of the previous audio remain in front: they are dropped so that the decision is made
				   on the first new PES, not on them */
				uint64_t urm = 0;
				if (m.urmatorul(p.citite(), urm) && urm - p.citite() <= 8)
					p.arunca((int)(urm - p.citite()));
				if (!m.ptsLa(p.citite(), pts_a))
					return PERIOADA;
				SincronImagine d = SincronImagine::decide(pts_a, intarziere, pts_v, potrivire_s);
				eroare_ms = d.eroare_s * 1000.0;
				/* audio so early that the buffer would not hold it during silence: it does not start */
				if (d.fapta == SincronImagine::TACERE && p.umplere() + d.cadre > p.capacitate() - RATA / 4)
					return PERIOADA;
				if (d.fapta == SincronImagine::ARUNCA)
				{
					/* at most until the next PES: after a gap, a few old frames may remain in front of the new audio, and
					   dropping calculated by their PTS would also take the new audio; the next period decides again */
					int n = d.cadre;
					uint64_t urm = 0;
					if (m.urmatorul(p.citite(), urm) && urm - p.citite() < (uint64_t)n)
						n = (int)(urm - p.citite());
					p.arunca(n);
					if (!m_aruncat_pornire)
					{
						m_aruncat_pornire = true;
						aruncari++;
					}
					return PERIOADA;
				}
				p.porneste();
				p.raportExtern(d.raport);
				m_a_pornit = true;
				m_asteapta_de_la = 0;
				m_aruncat_pornire = false;
				if (d.fapta == SincronImagine::TACERE)
				{
					taceri++;
					m_tacere_ramasa = d.cadre;
				}
				/* time elapsed from now until the first sample is heard (determined silence plus path through ALSA and tuner):
				   upon takeover from tuner (Takeover), the message stopping the tuner audio follows it */
				pana_auzit_s = (d.fapta == SincronImagine::TACERE ? (double)d.cadre / RATA : 0.0) + intarziere;
				if (stare.load() != POTRIVIT && stare.load() != NEPOTRIVIT)
				{
					stare = POTRIVIT;
					ev = PORNIT;
				}
				return dinTacere();
			}

			if (m_corectie >= 0)
			{
				/* previous period dropped to zero: now the correction, then audio rises again */
				const int fapta = m_corectie, cadre = m_corectie_cadre;
				m_corectie = -1;
				if (fapta == SincronImagine::ARUNCA)
				{
					p.arunca(cadre);
					aruncari++;
					return 0;
				}
				taceri++;
				m_tacere_ramasa = cadre;
				return dinTacere();
			}
			if (!m.ptsLa(p.citite(), pts_a))
				return 0;
			SincronImagine d = SincronImagine::decide(pts_a, intarziere, pts_v, potrivire_s, SincronImagine::PRAG_MERS_S);
			eroare_ms = d.eroare_s * 1000.0;
			if (d.fapta == SincronImagine::MERGE)
			{
				p.raportExtern(d.raport);
				return 0;
			}
			coboara = true;
			if (preaMulteCorectii(acum))
			{
				if (stare.load() != NEPOTRIVIT)
				{
					stare = NEPOTRIVIT;
					ev = PREA_MULTE_CORECTII;
				}
				return 0;
			}
			m_corectie = d.fapta;
			m_corectie_cadre = d.cadre;
			return 0;
		}

		std::atomic<int> stare;
		std::atomic<double> eroare_ms;
		std::atomic<double> intarziere_ms;   /* path calculated from ALSA until audible (smoothed ALSA + tuner), for log */
		std::atomic<unsigned> taceri, aruncari;
		double pana_auzit_s;   /* at START: from the moment of decision until the first sample is heard (tuner thread only) */

	private:
		int dinTacere()
		{
			int t = m_tacere_ramasa < PERIOADA ? m_tacere_ramasa : PERIOADA;
			m_tacere_ramasa -= t;
			return t;
		}

		static void pastreazaCeleNoi(Potrivire &p)
		{
			if (!p.asteapta())
				return;
			int u = p.umplere();
			if (u > RATA * 3 / 2)
				p.arunca(u - RATA);
		}

		bool preaMulteCorectii(uint64_t acum)
		{
			m_corectii[m_corectii_poz] = acum;
			m_corectii_poz = (m_corectii_poz + 1) % CORECTII_MAX;
			const uint64_t cea_mai_veche = m_corectii[m_corectii_poz];
			return cea_mai_veche && acum - cea_mai_veche < (uint64_t)CORECTII_FEREASTRA_MS;
		}

		uint64_t m_pornit_ms, m_ultim_ceas_bun;
		int m_tacere_ramasa;
		uint64_t m_ritm_t, m_ritm_pts;
		bool m_ceas_stabil, m_a_pornit;
		uint64_t m_asteapta_de_la;
		double m_intarziere_s;
		bool m_aruncat_pornire;
		int m_corectie, m_corectie_cadre;
		uint64_t m_corectii[CORECTII_MAX];
		int m_corectii_poz;
	};

	/* ---------------------------------------------------------------- output gain (tuner thread) An output
	   period has three parts: [0, silence) silence determined by sync (or all, without clock), then [silence,
	   silence + products) audio from buffer, then gap (buffer emptied). In silence and gap, the last sample is
	   output, faded out in a few dozen frames (without a clicking step); after any silence or gap, audio rises
	   from zero to `rampa_s`; with `coboara`, period audio drops to zero (a sync correction follows in the next
	   period). This way, no startup, drop, or silence reaches the tuner as a jump. */
	class RampaIesire
	{
	public:
		explicit RampaIesire(double rampa_s = 0.010): m_c(0.0), m_pas(1.0 / (rampa_s * RATA)), m_pas_obisnuit(m_pas)
		{
			m_ultim[0] = m_ultim[1] = 0.0;
		}

		/* only the next rise lasts `rampa_s` (takeover from tuner: Takeover::RAMPA_S); after it, the usual one again */
		void urcareaUrmatoare(double rampa_s)
		{
			if (rampa_s > 0.0)
				m_pas = 1.0 / (rampa_s * RATA);
		}

		void aplica(float *f, int cadre, int tacere, int produse, bool coboara)
		{
			if (tacere < 0)
				tacere = 0;
			if (produse < 0)
				produse = 0;
			const double pas_jos = coboara && produse > 0 ? 1.0 / produse : m_pas;
			for (int i = 0; i < cadre; i++)
			{
				if (i < tacere || i >= tacere + produse)
				{
					for (int c = 0; c < CANALE; c++)
					{
						m_ultim[c] *= 0.93;
						if (fabs(m_ultim[c]) < 1e-6)
							m_ultim[c] = 0.0;
						f[CANALE * i + c] = (float)m_ultim[c];
					}
					/* an interrupted takeover rise (gap, silence) does not remain slow for the next rise */
					if (m_c > 0.0)
						m_pas = m_pas_obisnuit;
					m_c = 0.0;
					continue;
				}
				if (coboara)
				{
					m_c -= pas_jos;
					if (m_c < 0.0)
						m_c = 0.0;
				}
				else if (m_c < 1.0)
				{
					m_c += m_pas;
					if (m_c >= 1.0 - 1e-9)
					{
						m_c = 1.0;
						m_pas = m_pas_obisnuit;
					}
				}
				for (int c = 0; c < CANALE; c++)
				{
					f[CANALE * i + c] = (float)(f[CANALE * i + c] * m_c);
					m_ultim[c] = f[CANALE * i + c];
				}
			}
		}

		double castig() const { return m_c; }

	private:
		double m_c, m_pas, m_pas_obisnuit;
		double m_ultim[CANALE];
	};

	/* ---------------------------------------------------------------- takeover from tuner (TV channels) For
	   audio to start with the image, on a TV channel the tuner plays audio from the first frame, as if without equalizer,
	   and the path from the processor starts alongside, silent (in the shadow), until SincronTv decides the first sample
	   (START). Then the audio from the processor rises to RAMPA_S, and the tuner thread sends the takeover message to the
	   enigma2 thread (stopping tuner audio: decoder receives PID -1). The tuner stops suddenly, so its stop must fall at the
	   end of the ramp, when the audio here is almost complete: earlier would be a gap, later just a few dozen ms of double
	   audio. The message therefore leaves at the moment the first sample is heard + RAMPA_S - LATENTA_OPRIRE_MS (time elapsed
	   from message until tuner silences: enigma2 thread pump, track selection, AUDIO_STOP; 0 until we measure it: then
	   a gap can never come out, only double audio lasts longer due to latency). Any path drop before
	   takeover lets the tuner play on, without any audible change. The two figures are measured on the receiver (Vu+ and
	   HiSilicon); simulation on PC: tests/egalizator_preluare_egz_proba.cpp. */
	struct Preluare
	{
		static const int LATENTA_OPRIRE_MS = 0;
		static constexpr double RAMPA_S = 0.030;

		/* moment (ms, monotonic clock) when the message leaves: `acum` = decision moment, `pana_auzit_s` = SincronTv::pana_auzit_s */
		static uint64_t clipaMesajului(uint64_t acum, double pana_auzit_s)
		{
			const int64_t pana = (int64_t)llround((pana_auzit_s + RAMPA_S) * 1000.0) - LATENTA_OPRIRE_MS;
			return pana > 0 ? acum + (uint64_t)pana : acum;
		}
	};

	/* float -> 16 bits, with one-bit triangular rounding noise, clipped to full */
	class Conversie16
	{
	public:
		Conversie16(): m_stare(22222u) {}

		void converteste(const float *in, int16_t *out, int esantioane)
		{
			for (int i = 0; i < esantioane; i++)
			{
				double z = (aleator() - aleator()) / 4294967296.0;
				long r = lrint((double)in[i] * 32767.0 + z);
				if (r > 32767)
					r = 32767;
				else if (r < -32768)
					r = -32768;
				out[i] = (int16_t)r;
			}
		}

	private:
		double aleator()
		{
			m_stare = m_stare * 1664525u + 1013904223u;
			return (double)m_stare;
		}
		uint32_t m_stare;
	};
}

#endif
