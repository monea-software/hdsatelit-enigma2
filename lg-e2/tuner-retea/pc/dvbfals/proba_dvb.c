/*
 * proba_dvb.c - proba dispozitivelor DVB virtuale fara enigma2 (se ruleaza cu LD_PRELOAD=dvbfals.so).
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 * proba_dvb <frecventa_Hz_sau_kHz> <delsys> [pid_ts] [secunde] [reacord]
 * Cu "reacord" (calea 8001, contract 10.4.1): cat curge TS pe filtrul deschis se acordeaza din nou; acordul trebuie sa
 * mearga (dvbfals opreste intai fluxul), fara FE_TIMEDOUT, iar TS-ul trebuie sa curga din nou dupa el.
 * Face ce face enigma2: nim_sockets, access pe /sys/class/dvb, FE_GET_INFO, DTV_ENUM_DELSYS, acord cu FE_SET_PROPERTY,
 * asteapta lock prin poll + FE_GET_EVENT, PAT pe demux0 (filtru de sectiuni cu CRC), SDT pe o a doua deschidere,
 * PMT din PAT, apoi TS pe un PID cu DMX_OUT_TSDEMUX_TAP si numara octetii. Iese cu 0 daca totul a mers.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <poll.h>
#include <time.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <linux/dvb/frontend.h>
#include <linux/dvb/dmx.h>

static long long ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

static int greseli;
#define VERIFICA(c, ...) do { if (c) printf("OK    " __VA_ARGS__); else { printf("GRESIT " __VA_ARGS__); greseli++; } printf("\n"); } while (0)

static int filtru_sectiuni(int fd, int pid, int tabel)
{
	struct dmx_sct_filter_params f;
	memset(&f, 0, sizeof(f));
	f.pid = pid;
	if (tabel >= 0) { f.filter.filter[0] = tabel; f.filter.mask[0] = 0xff; }
	f.flags = DMX_IMMEDIATE_START | DMX_CHECK_CRC;
	return ioctl(fd, DMX_SET_FILTER, &f);
}

static int citeste_sectiune(int fd, unsigned char *b, int max, int timeout)
{
	struct pollfd p = { fd, POLLIN, 0 };
	if (poll(&p, 1, timeout) <= 0) return -1;
	return (int)read(fd, b, max);
}

/* citeste TS de pe fd timp de ms_total; intoarce octetii, *bune = pachete care incep cu 0x47 */
static long long masoara_ts(int dt, int ms_total, long long *bune)
{
	static unsigned char tb[188 * 1024];
	size_t rest = 0;
	long long octeti = 0;
	*bune = 0;
	long long t1 = ms();
	while (ms() - t1 < ms_total) {
		struct pollfd p = { dt, POLLIN, 0 };
		if (poll(&p, 1, 100) <= 0) continue;
		ssize_t r = read(dt, tb + rest, sizeof(tb) - rest);
		if (r <= 0) continue;
		octeti += r;
		size_t tot = rest + r, o;
		for (o = 0; o + 188 <= tot; o += 188) if (tb[o] == 0x47) (*bune)++;
		rest = tot - o;
		memmove(tb, tb + o, rest);
	}
	return octeti;
}

/* asteapta lock prin poll + FE_GET_EVENT; *timedout = 1 daca a venit FE_TIMEDOUT */
static int asteapta_lock(int fd, long long t0, int *timedout)
{
	*timedout = 0;
	while (ms() - t0 < 8000) {
		struct pollfd p = { fd, POLLIN, 0 };
		if (poll(&p, 1, 500) <= 0) continue;
		struct dvb_frontend_event ev;
		while (ioctl(fd, FE_GET_EVENT, &ev) == 0) {
			printf("      eveniment status 0x%02x dupa %lld ms\n", ev.status, ms() - t0);
			if (ev.status & FE_TIMEDOUT) *timedout = 1;
			if (ev.status & FE_HAS_LOCK) return 1;
		}
		if (*timedout) return 0;
	}
	return 0;
}

int main(int argc, char **argv)
{
	unsigned f = argc > 1 ? (unsigned)strtoul(argv[1], 0, 10) : 474000000;
	unsigned ds = argc > 2 ? (unsigned)atoi(argv[2]) : SYS_DVBT2;
	int pid_ts = argc > 3 ? atoi(argv[3]) : -1;
	int sec = argc > 4 ? atoi(argv[4]) : 3;
	int reacord = argc > 5 && !strcmp(argv[5], "reacord");

	char nim[4096];
	int fd = open("/proc/bus/nim_sockets", O_RDONLY);
	int n = fd >= 0 ? (int)read(fd, nim, sizeof(nim) - 1) : -1;
	if (fd >= 0) close(fd);
	VERIFICA(n > 0, "/proc/bus/nim_sockets (%d octeti)", n);
	if (n > 0) { nim[n] = 0; printf("%s", nim); }
	VERIFICA(access("/sys/class/dvb/dvb0.frontend0", F_OK) == 0, "access /sys/class/dvb/dvb0.frontend0");
	struct stat st;
	VERIFICA(stat("/dev/dvb/adapter0/frontend0", &st) == 0, "stat frontend0");

	/* enigma2 deschide si inchide de doua ori la pornire */
	fd = open("/dev/dvb/adapter0/frontend0", O_RDWR | O_NONBLOCK | O_CLOEXEC);
	close(fd);
	fd = open("/dev/dvb/adapter0/frontend0", O_RDWR | O_NONBLOCK | O_CLOEXEC);
	VERIFICA(fd >= 0, "open frontend0 (fd %d)", fd);
	if (fd < 0) return 1;
	struct dvb_frontend_info fi;
	VERIFICA(ioctl(fd, FE_GET_INFO, &fi) == 0, "FE_GET_INFO: %s tip %d, %u-%u", fi.name, fi.type, fi.frequency_min, fi.frequency_max);
	struct dtv_property pr[20];
	struct dtv_properties ps = { 1, pr };
	pr[0].cmd = DTV_ENUM_DELSYS;
	VERIFICA(ioctl(fd, FE_GET_PROPERTY, &ps) == 0 && pr[0].u.buffer.len > 0, "DTV_ENUM_DELSYS: %u sisteme", pr[0].u.buffer.len);

	/* acordul, ca frontend.cpp: CLEAR, DELIVERY_SYSTEM, FREQUENCY, ... TUNE intr-un singur ioctl */
	int k = 0;
	memset(pr, 0, sizeof(pr));
	pr[k++].cmd = DTV_CLEAR;
	pr[k].cmd = DTV_DELIVERY_SYSTEM; pr[k++].u.data = ds;
	pr[k].cmd = DTV_FREQUENCY; pr[k++].u.data = f;
	pr[k].cmd = DTV_MODULATION; pr[k++].u.data = QAM_AUTO;
	pr[k].cmd = DTV_INVERSION; pr[k++].u.data = INVERSION_AUTO;
	if (ds == SYS_DVBS || ds == SYS_DVBS2) {
		pr[k].cmd = DTV_SYMBOL_RATE; pr[k++].u.data = 27500000;
		pr[k].cmd = DTV_INNER_FEC; pr[k++].u.data = FEC_AUTO;
		pr[k].cmd = DTV_ROLLOFF; pr[k++].u.data = ROLLOFF_35;
		pr[k].cmd = DTV_PILOT; pr[k++].u.data = PILOT_AUTO;
	} else {
		pr[k].cmd = DTV_BANDWIDTH_HZ; pr[k++].u.data = 8000000;
		pr[k].cmd = DTV_CODE_RATE_HP; pr[k++].u.data = FEC_AUTO;
		pr[k].cmd = DTV_CODE_RATE_LP; pr[k++].u.data = FEC_AUTO;
		pr[k].cmd = DTV_TRANSMISSION_MODE; pr[k++].u.data = TRANSMISSION_MODE_AUTO;
		pr[k].cmd = DTV_GUARD_INTERVAL; pr[k++].u.data = GUARD_INTERVAL_AUTO;
		pr[k].cmd = DTV_HIERARCHY; pr[k++].u.data = HIERARCHY_AUTO;
		pr[k].cmd = DTV_STREAM_ID; pr[k++].u.data = 0;
	}
	pr[k++].cmd = DTV_TUNE;
	ps.num = k;
	struct dtv_property acord[20];
	memcpy(acord, pr, sizeof(acord));
	int nacord = k;
	long long t0 = ms();
	VERIFICA(ioctl(fd, FE_SET_PROPERTY, &ps) == 0, "FE_SET_PROPERTY acord %u, %d proprietati", f, k);

	int lock = 0;
	while (ms() - t0 < 8000 && !lock) {
		struct pollfd p = { fd, POLLIN, 0 };
		if (poll(&p, 1, 500) <= 0) continue;
		struct dvb_frontend_event ev;
		while (ioctl(fd, FE_GET_EVENT, &ev) == 0) {
			printf("      eveniment status 0x%02x dupa %lld ms\n", ev.status, ms() - t0);
			if (ev.status & FE_HAS_LOCK) lock = 1;
			if (ev.status & FE_TIMEDOUT) t0 = 0;
		}
	}
	VERIFICA(lock, "lock prin FE_GET_EVENT");
	fe_status_t s = 0;
	uint16_t snr = 0, sig = 0;
	ioctl(fd, FE_READ_STATUS, &s);
	ioctl(fd, FE_READ_SNR, &snr);
	ioctl(fd, FE_READ_SIGNAL_STRENGTH, &sig);
	memset(pr, 0, sizeof(pr));
	pr[0].cmd = DTV_STAT_CNR;
	pr[1].cmd = DTV_FREQUENCY;
	pr[2].cmd = DTV_DELIVERY_SYSTEM;
	ps.num = 3;
	int gp = ioctl(fd, FE_GET_PROPERTY, &ps);
	VERIFICA(lock ? (s & FE_HAS_LOCK) != 0 : 1, "FE_READ_STATUS 0x%02x, SNR %u, semnal %u", s, snr, sig);
	VERIFICA(gp == 0, "FE_GET_PROPERTY: CNR %d straturi (%lld, scala %u), frecventa %u, sistem %u", pr[0].u.st.len,
		(long long)pr[0].u.st.stat[0].svalue, pr[0].u.st.stat[0].scale, pr[1].u.data, pr[2].u.data);
	if (!lock) return 2;

	/* PAT si SDT pe doua deschideri de demux0 in acelasi timp */
	int d1 = open("/dev/dvb/adapter0/demux0", O_RDWR | O_NONBLOCK | O_CLOEXEC);
	int d2 = open("/dev/dvb/adapter0/demux0", O_RDWR | O_NONBLOCK | O_CLOEXEC);
	int sursa = 0;
	VERIFICA(d1 >= 0 && d2 >= 0 && ioctl(d1, _IOW('o', 49, int), &sursa) == 0, "doua deschideri demux0 + DMX_SET_SOURCE");
	unsigned char b[4096];
	VERIFICA(filtru_sectiuni(d1, 0, 0x00) == 0 && filtru_sectiuni(d2, 17, 0x42) == 0, "filtre PAT (pid 0) si SDT (pid 17, tabel 0x42)");
	int lp = citeste_sectiune(d1, b, sizeof(b), 5000);
	VERIFICA(lp > 8 && b[0] == 0, "PAT: %d octeti", lp);
	int pmt_pid = -1, prog = -1;
	for (int i = 8; lp > 12 && i + 4 <= lp - 4; i += 4) {
		int pr_ = b[i] << 8 | b[i + 1];
		int pp = ((b[i + 2] & 0x1f) << 8) | b[i + 3];
		if (pr_ != 0) { prog = pr_; pmt_pid = pp; break; }
	}
	int ls = citeste_sectiune(d2, b, sizeof(b), 8000);
	VERIFICA(ls > 8 && b[0] == 0x42, "SDT: %d octeti", ls);
	if (pmt_pid > 0) {
		ioctl(d1, DMX_STOP);
		filtru_sectiuni(d1, pmt_pid, 0x02);
		int lm = citeste_sectiune(d1, b, sizeof(b), 5000);
		VERIFICA(lm > 12 && b[0] == 2, "PMT programul %d pe PID %d: %d octeti", prog, pmt_pid, lm);
		if (lm > 12 && pid_ts < 0) {
			int pil = ((b[10] & 0x0f) << 8) | b[11];
			int i = 12 + pil;
			if (i + 5 <= lm - 4) pid_ts = ((b[i + 1] & 0x1f) << 8) | b[i + 2];
		}
	}
	close(d2);

	/* TS pe un PID, ca eDVBTSRecorder */
	if (pid_ts > 0) {
		int dt = open("/dev/dvb/adapter0/demux0", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
		ioctl(dt, DMX_SET_BUFFER_SIZE, 1024 * 1024);
		struct dmx_pes_filter_params pf;
		memset(&pf, 0, sizeof(pf));
		pf.pid = pid_ts;
		pf.input = DMX_IN_FRONTEND;
		pf.output = DMX_OUT_TSDEMUX_TAP;
		pf.pes_type = DMX_PES_OTHER;
		VERIFICA(ioctl(dt, DMX_SET_PES_FILTER, &pf) == 0 && ioctl(dt, DMX_START) == 0, "filtru TS pe PID %d", pid_ts);
		uint16_t p0 = 0;
		ioctl(dt, DMX_ADD_PID, &p0);
		long long bune = 0;
		/* in calea 8001 primii octeti vin dupa ~3 s: se masoara 4 s in plus */
		long long octeti = masoara_ts(dt, (sec + (reacord ? 4 : 0)) * 1000, &bune);
		double mbit = octeti * 8.0 / 1e6 / sec;
		VERIFICA(octeti > 0 && bune * 188 >= octeti - 188, "TS: %lld octeti in %d s (%.2f Mbit/s), %lld pachete aliniate", octeti, sec, mbit, bune);
		if (reacord) {
			/* ca o zapare pe alt transponder cat curge TS: acord nou pe acelasi frontend, filtrul TS ramane deschis */
			struct dtv_properties pa = { nacord, acord };
			long long t2 = ms();
			int ra = ioctl(fd, FE_SET_PROPERTY, &pa);
			long long durata = ms() - t2;
			VERIFICA(ra == 0, "al doilea acord cat curge TS: ioctl in %lld ms", durata);
			int timedout = 0;
			int lock2 = asteapta_lock(fd, t2, &timedout);
			VERIFICA(lock2 && !timedout, "lock dupa al doilea acord, fara FE_TIMEDOUT");
			long long bune2 = 0;
			long long octeti2 = masoara_ts(dt, (sec + 5) * 1000, &bune2);
			VERIFICA(octeti2 > 0 && bune2 * 188 >= octeti2 - 188, "TS dupa al doilea acord: %lld octeti in %d s, %lld pachete aliniate",
				octeti2, sec + 5, bune2);
		}
		close(dt);
	}
	close(d1);
	close(fd);
	printf("%s: %d greseli\n", greseli ? "PROBA ESUATA" : "PROBA TRECUTA", greseli);
	return greseli ? 1 : 0;
}
