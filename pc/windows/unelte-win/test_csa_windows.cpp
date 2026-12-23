/* Copyright (C) 2026 moneasoftware.com si hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Windows x64: motorul CSA si proxy-ul DVBAPI reale, cu modul sintetic pe socket.
 * Derivat din proba_motor_csa.cpp a proiectului. Ambele paritati sunt generate
 * local la fiecare rulare si raman doar in memorie, fara valori in jurnal.
 * Fluxul sintetic este cifrat in modul 4, apoi comparat octet cu octet.
 * Controale negative: fara cuvinte de control si cu alt mod ECM.
 * proba_csa_windows.sh construieste si ruleaza totul in MSYS2 UCRT64.
 */
#include <lib/dvb/csaengine.h>
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vector>
#include <random>
#include <thread>
#include <chrono>
#include <lib/dvb/cwhandler.h>
#include <sys/socket.h>
#include <unistd.h>

/* ce cere csaengine.cpp din lib/base/eerror.cpp */
void eDebug(const char *fmt, ...) { va_list a; va_start(a, fmt); vfprintf(stderr, fmt, a); va_end(a); fputc('\n', stderr); }
void eWarning(const char *fmt, ...) { va_list a; va_start(a, fmt); vfprintf(stderr, fmt, a); va_end(a); fputc('\n', stderr); }

typedef void (*bs_encrypt_f)(const dvbcsa_bs_key_t *key, const dvbcsa_bs_batch_s *pcks, unsigned int maxlen);

static uint8_t CW_PAR[8];
static uint8_t CW_IMPAR[8];

static int offsetPayload(const unsigned char *p)
{
	if (!(p[3] & 0x10))
		return 188; /* numai camp de adaptare */
	return (p[3] & 0x20) ? 5 + p[4] : 4;
}

static void cifreaza(std::vector<unsigned char> &ts, uint8_t ecm, bs_encrypt_f enc, size_t &pare, size_t &impare)
{
	dvbcsa_bs_key_t *kp = g_csa_api.key_alloc(), *ki = g_csa_api.key_alloc();
	g_csa_api.key_set_ecm(ecm, CW_PAR, kp);
	g_csa_api.key_set_ecm(ecm, CW_IMPAR, ki);
	int bs = g_csa_api.batch_size();
	std::vector<dvbcsa_bs_batch_s> lot(bs + 1);
	size_t n = ts.size() / 188, jumatate = n / 2;
	pare = impare = 0;
	for (int paritate = 0; paritate < 2; ++paritate)
	{
		int c = 0;
		size_t de_la = paritate ? jumatate : 0, pana = paritate ? n : jumatate;
		for (size_t i = de_la; i < pana; ++i)
		{
			unsigned char *p = &ts[i * 188];
			int pid = ((p[1] & 0x1F) << 8) | p[2];
			int off = offsetPayload(p);
			if (pid == 0 || pid == 0x1FFF || off >= 188 || (p[3] & 0xC0))
				continue; /* PAT, pachete nule si fara continut raman curate, ca intr-un flux adevarat */
			p[3] = (p[3] & 0x3F) | (paritate ? 0xC0 : 0x80);
			lot[c].data = p + off;
			lot[c].len = 188 - off;
			if (++c == bs)
			{
				lot[c].data = NULL;
				enc(paritate ? ki : kp, lot.data(), 184);
				c = 0;
			}
			(paritate ? impare : pare)++;
		}
		if (c)
		{
			lot[c].data = NULL;
			enc(paritate ? ki : kp, lot.data(), 184);
		}
	}
	g_csa_api.key_free(kp);
	g_csa_api.key_free(ki);
}

static void descifreaza(eDVBCSAEngine &e, std::vector<unsigned char> &ts)
{
	const size_t BUCATA = 348 * 188; /* ca firul buclei (DVR_LOOP_PART) */
	for (size_t i = 0; i < ts.size(); i += BUCATA)
		e.descramble(&ts[i], (int)std::min(BUCATA, ts.size() - i));
}


static bool modulProba(eDVBCSAEngine &engine, uint8_t mode)
{
 int sockets[2];
 if (socketpair(AF_UNIX, SOCK_STREAM, 0, sockets)) return false;
 auto *handler=eDVBCWHandler::getInstance();
 int client=handler->addConnection(sockets[0]);
 if (client < 0) return false;
 handler->registerEngine(123, &engine, mode);
 std::thread modul([&]() {
  unsigned char hello[]={0xff,0xff,0,2,0,3,0};
  send(sockets[1], (const char*)hello, sizeof hello, 0);
  for (int parity=0;parity<2;++parity) {
   unsigned char frame[26]={0xa5,0,0,0,123,0x40,0x10,0x6f,0x86};
   frame[17]=parity;
   memcpy(frame+18, parity?CW_IMPAR:CW_PAR,8);
   send(sockets[1], (const char*)frame, sizeof frame, 0);
  }
 });
 modul.join();
 bool ready=false;
 for (int i=0;i<200;++i) {
  if (g_csa_counters.keys.load()>=2) { ready=true; break; }
  std::this_thread::sleep_for(std::chrono::milliseconds(10));
 }
 handler->unregisterEngine(123,&engine);
 handler->removeConnection(client);
 ::close(client); ::close(sockets[1]);
 return ready;
}
int main(int argc, char **argv)
{
	std::random_device random;
	for (int i=0; i<8; ++i) { CW_PAR[i]=random(); CW_IMPAR[i]=random(); }
	const char *intrare = NULL, *iesire = NULL;
	uint8_t ecm = 4;
	for (int i = 1; i < argc; ++i)
	{
		if (!strcmp(argv[i], "--ecm") && i + 1 < argc)
			ecm = (uint8_t)strtoul(argv[++i], NULL, 0);
		else if (!intrare)
			intrare = argv[i];
		else
			iesire = argv[i];
	}
	if (!intrare)
	{
		fprintf(stderr, "folosire: %s <curat.ts> [<cifrat.ts>] [--ecm 4]\n", argv[0]);
		return 2;
	}
	FILE *f = fopen(intrare, "rb");
	if (!f)
	{
		perror(intrare);
		return 2;
	}
	std::vector<unsigned char> curat;
	unsigned char buf[188];
	size_t sarite = 0;
	while (fread(buf, 1, 1, f) == 1)
	{
		if (buf[0] != 0x47)
		{
			sarite++;
			continue;
		}
		if (fread(buf + 1, 1, 187, f) != 187)
			break;
		curat.insert(curat.end(), buf, buf + 188);
	}
	fclose(f);
	size_t n = curat.size() / 188;
	printf("flux curat: %zu pachete (%zu octeti sariti la sincronizare)\n", n, sarite);
	if (n < 1000)
	{
		printf("CAZUT: prea putine pachete\n");
		return 1;
	}
	if (!csa_load_library())
	{
		printf("CAZUT: libdvbcsa nu se incarca\n");
		return 1;
	}
	bs_encrypt_f enc = (bs_encrypt_f)dlsym(g_csa_api.handle, "dvbcsa_bs_encrypt");
	if (!enc)
	{
		printf("CAZUT: libdvbcsa fara dvbcsa_bs_encrypt\n");
		return 1;
	}
	printf("libdvbcsa: %s %s, lot de %d pachete\n", eDVBCSAEngine::getLibraryName().c_str(),
		eDVBCSAEngine::getLibraryVersion().c_str(), eDVBCSAEngine::getBatchSize());

	std::vector<unsigned char> cifrat = curat;
	size_t pare, impare;
	cifreaza(cifrat, ecm, enc, pare, impare);
	size_t diferite = 0;
	for (size_t i = 0; i < n; ++i)
		diferite += memcmp(&cifrat[i * 188], &curat[i * 188], 188) != 0;
	printf("cifrat in modul ecm %u: %zu pachete cu cheia para, %zu cu cea impara; %zu pachete diferite de cele curate\n",
		ecm, pare, impare, diferite);
	if (iesire)
	{
		FILE *g = fopen(iesire, "wb");
		if (g)
		{
			fwrite(cifrat.data(), 1, cifrat.size(), g);
			fclose(g);
			printf("fluxul cifrat: %s\n", iesire);
		}
	}

	int rc = 0;
	/* 1. motorul cu cheile bune */
	{
		eDVBCSAEngine e;
		if (!e.init())
		{
			printf("CAZUT: motorul nu porneste\n");
			return 1;
		}
		if (!modulProba(e,ecm)) { printf("CAZUT: modul sintetic protocol 3\n"); return 1; }
		printf("Modul sintetic protocol 3: livrare directa catre motor confirmata\n");
		std::vector<unsigned char> d = cifrat;
		descifreaza(e, d);
		size_t la_fel = 0, tsc = 0;
		for (size_t i = 0; i < n; ++i)
		{
			la_fel += memcmp(&d[i * 188], &curat[i * 188], 188) == 0;
			tsc += (d[i * 188 + 3] & 0xC0) != 0;
		}
		printf("1. descifrat cu eDVBCSAEngine: %zu / %zu pachete identice cu fluxul curat, %zu cu bitii TSC ramasi\n", la_fel,
			n, tsc);
		if (la_fel != n || tsc)
			rc = 1;
	}
	/* 2. fara chei: pachetele cifrate devin pachete nule */
	{
		eDVBCSAEngine e;
		e.init();
		std::vector<unsigned char> d = cifrat;
		descifreaza(e, d);
		size_t nule = 0;
		for (size_t i = 0; i < n; ++i)
			nule += d[i * 188 + 1] == 0x1F && d[i * 188 + 2] == 0xFF;
		size_t nule_inainte = 0;
		for (size_t i = 0; i < n; ++i)
			nule_inainte += curat[i * 188 + 1] == 0x1F && curat[i * 188 + 2] == 0xFF;
		printf("2. fara chei: %zu pachete nule (din care %zu erau nule si in fluxul curat; cifrate: %zu)\n", nule,
			nule_inainte, pare + impare);
		if (nule != nule_inainte + pare + impare)
			rc = 1;
	}
	/* 3. alt mod ecm: nu iese fluxul curat */
	{
		uint8_t alt = ecm == 0 ? 4 : 0;
		eDVBCSAEngine e;
		e.init();
		e.setKey(0, alt, CW_PAR);
		e.setKey(1, alt, CW_IMPAR);
		std::vector<unsigned char> d = cifrat;
		descifreaza(e, d);
		/* numai pachetele al caror continut s-a schimbat la cifrare (sub 8 octeti de continut CSA nu cifreaza nimic,
		   se schimba doar bitii TSC din antet, deci acelea ies curate cu orice cheie) */
		size_t la_fel_cifrate = 0, cu_continut_cifrat = 0;
		for (size_t i = 0; i < n; ++i)
		{
			const unsigned char *c = &cifrat[i * 188], *o = &curat[i * 188];
			int off = offsetPayload(o);
			if (off >= 188 || memcmp(c + off, o + off, 188 - off) == 0)
				continue;
			cu_continut_cifrat++;
			la_fel_cifrate += memcmp(&d[i * 188], o, 188) == 0;
		}
		printf("3. descifrat cu modul ecm %u in loc de %u: %zu din %zu pachete cu continut cifrat ies curate (asteptat 0)\n",
			alt, ecm, la_fel_cifrate, cu_continut_cifrat);
		if (la_fel_cifrate)
			rc = 1;
	}
	printf("%s\n", rc ? "CAZUT" : "BUN: motorul SoftCSA descifreaza exact fluxul CSA-ALT cu cheia cunoscuta");
	return rc;
}
