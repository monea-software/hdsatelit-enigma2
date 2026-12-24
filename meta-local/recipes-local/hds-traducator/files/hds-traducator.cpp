// hds-traducator - serviciul local de traducere a subtitrarilor text (imaginea HDSatelit)
//
// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monea Software pentru HD Satelit
//
// Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
// associated documentation files (the "Software"), to deal in the Software without restriction,
// including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense,
// and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so,
// subject to the following conditions: The above copyright notice and this permission notice shall be
// included in all copies or substantial portions of the Software.
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.
//
// Proces separat de enigma2 (legat de CTranslate2, MIT, si sentencepiece, Apache-2.0). Traduce randuri de
// subtitrare cu modele OPUS-MT convertite pentru CTranslate2 (int8), fiecare model intr-un dosar cu model.bin,
// config.json, shared_vocabulary.json, source.spm si target.spm. Pornire la cerere: enigma2
// (Components/HdsTraducereLocala.py) il porneste cand socketul lipseste; iese singur dupa --idle-exit secunde fara
// cereri, ca sa elibereze memoria (un model tine ~130 MB).
//
// PROTOCOLUL: socket unix SOCK_STREAM (implicit /tmp/hds-traducator.sock), un rand JSON pe cerere, un rand JSON
// pe raspuns, in ordine; o legatura poate trimite mai multe cereri. Cererile:
//   {"cerere":"traduce","model":"<dosar>","prefix":">>ron<<","randuri":["...",...],"fascicul":1}
//       -> {"ok":true,"traduceri":["...",...],"ms":1234,"incarcare_ms":0}
//   {"cerere":"stare"} -> {"ok":true,"versiune":"...","model":"<dosarul incarcat sau gol>","fire":2}
//   eroare -> {"ok":false,"eroare":"<fel>","detaliu":"..."}; felurile: json, cerere, model_lipsa, model_stricat,
//       prea_mult, traducere
// Un singur model in memorie odata: altul cerut il inlocuieste. Fara retea, fara fisiere scrise in afara socketului
// si a zavorului lui (<socket>.lock, flock: un al doilea proces iese pe loc).

#include <ctranslate2/translator.h>
#include <nlohmann/json.hpp>
#include <sentencepiece_processor.h>

#include <algorithm>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

using json = nlohmann::json;

static const char *VERSIUNE = "1.0.0";
static const size_t MAX_RAND = 64 * 1024;       // un rand de cerere mai lung se respinge (prea_mult)
static const size_t MAX_RANDURI = 64;           // randuri intr-o cerere
static const size_t MAX_SEMNE_RAND = 2000;      // semne intr-un rand de subtitrare

struct Optiuni {
	std::string socket_path = "/tmp/hds-traducator.sock";
	int idle_exit_s = 300;
	int fire = 2;
	bool verbose = false;
};
static Optiuni g_opt;
static volatile sig_atomic_t g_stop = 0;

static void on_signal(int) { g_stop = 1; }

static int64_t acum_ms() {
	return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

static void jurnal(const char *fmt, const std::string &a = "") {
	if (!g_opt.verbose) return;
	fprintf(stderr, "hds-traducator: ");
	fprintf(stderr, fmt, a.c_str());
	fprintf(stderr, "\n");
}

struct Model {
	std::string dosar;
	std::unique_ptr<ctranslate2::Translator> traducator;
	sentencepiece::SentencePieceProcessor sursa, tinta;
};
static std::unique_ptr<Model> g_model;

static bool fisier(const std::string &p) {
	struct stat st;
	return stat(p.c_str(), &st) == 0 && S_ISREG(st.st_mode);
}

// incarca modelul din dosar (inlocuieste pe cel de acum); "" = bun, altfel felul erorii
static std::string incarca(const std::string &dosar, int64_t &ms) {
	ms = 0;
	if (g_model && g_model->dosar == dosar) return "";
	for (const char *f : {"model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm"})
		if (!fisier(dosar + "/" + f)) return "model_lipsa";
	int64_t t0 = acum_ms();
	g_model.reset();     // intai eliberat cel vechi: doua modele odata nu incap pe receptoarele mici
	std::unique_ptr<Model> m(new Model());
	m->dosar = dosar;
	if (!m->sursa.Load(dosar + "/source.spm").ok() || !m->tinta.Load(dosar + "/target.spm").ok()) return "model_stricat";
	try {
		ctranslate2::ReplicaPoolConfig cfg;
		cfg.num_threads_per_replica = g_opt.fire;
		m->traducator.reset(new ctranslate2::Translator(dosar, ctranslate2::Device::CPU, ctranslate2::ComputeType::INT8,
			{0}, false, cfg));
	} catch (const std::exception &e) {
		jurnal("modelul nu s-a incarcat: %s", e.what());
		return "model_stricat";
	}
	g_model = std::move(m);
	ms = acum_ms() - t0;
	jurnal("model incarcat: %s", dosar);
	return "";
}

static json eroare(const std::string &fel, const std::string &detaliu = "") {
	json r = {{"ok", false}, {"eroare", fel}};
	if (!detaliu.empty()) r["detaliu"] = detaliu.substr(0, 200);
	return r;
}

static json traduce(const json &c) {
	if (!c.contains("model") || !c["model"].is_string() || !c.contains("randuri") || !c["randuri"].is_array())
		return eroare("cerere");
	const auto &randuri = c["randuri"];
	if (randuri.size() > MAX_RANDURI) return eroare("prea_mult");
	std::string prefix = c.value("prefix", std::string());
	int fascicul = std::max(1, std::min(4, c.value("fascicul", 1)));
	int64_t incarcare = 0;
	std::string e = incarca(c["model"].get<std::string>(), incarcare);
	if (!e.empty()) return eroare(e);
	std::vector<std::vector<std::string>> intrari;
	std::vector<size_t> unde;      // indicele randului nevid in lista ceruta
	std::vector<std::string> iesiri(randuri.size());
	for (size_t i = 0; i < randuri.size(); i++) {
		if (!randuri[i].is_string()) return eroare("cerere");
		std::string t = randuri[i].get<std::string>();
		if (t.size() > MAX_SEMNE_RAND) return eroare("prea_mult");
		if (t.find_first_not_of(" \t\r\n") == std::string::npos) continue;
		std::vector<std::string> piese;
		g_model->sursa.Encode(t, &piese);
		if (!prefix.empty()) piese.insert(piese.begin(), prefix);
		intrari.push_back(std::move(piese));
		unde.push_back(i);
	}
	int64_t t0 = acum_ms();
	if (!intrari.empty()) {
		ctranslate2::TranslationOptions opt;
		opt.beam_size = fascicul;
		size_t lung = 0;
		for (const auto &p : intrari) lung = std::max(lung, p.size());
		opt.max_decoding_length = std::min<size_t>(256, 2 * lung + 16);
		try {
			auto rez = g_model->traducator->translate_batch(intrari, opt);
			for (size_t k = 0; k < rez.size(); k++) {
				std::string out;
				g_model->tinta.Decode(rez[k].output(), &out);
				iesiri[unde[k]] = out;
			}
		} catch (const std::exception &ex) {
			return eroare("traducere", ex.what());
		}
	}
	return json{{"ok", true}, {"traduceri", iesiri}, {"ms", acum_ms() - t0}, {"incarcare_ms", incarcare}};
}

static json raspunde(const std::string &rand) {
	json c;
	try {
		c = json::parse(rand);
	} catch (const std::exception &) {
		return eroare("json");
	}
	if (!c.is_object()) return eroare("cerere");
	std::string fel = c.value("cerere", std::string());
	if (fel == "traduce") return traduce(c);
	if (fel == "stare")
		return json{{"ok", true}, {"versiune", VERSIUNE}, {"model", g_model ? g_model->dosar : std::string()}, {"fire", g_opt.fire}};
	return eroare("cerere");
}

static bool scrie_tot(int fd, const std::string &s) {
	size_t pus = 0;
	while (pus < s.size()) {
		ssize_t n = write(fd, s.data() + pus, s.size() - pus);
		if (n < 0 && errno == EINTR) continue;
		if (n <= 0) return false;
		pus += (size_t)n;
	}
	return true;
}

// o legatura: randuri JSON pana la inchidere (blocant; enigma2 trimite o cerere si asteapta raspunsul)
static void legatura(int fd) {
	std::string buf;
	char tmp[8192];
	for (;;) {
		size_t nl;
		while ((nl = buf.find('\n')) != std::string::npos) {
			std::string rand = buf.substr(0, nl);
			buf.erase(0, nl + 1);
			std::string r = raspunde(rand).dump() + "\n";
			if (!scrie_tot(fd, r)) return;
		}
		if (buf.size() > MAX_RAND) {
			scrie_tot(fd, eroare("prea_mult").dump() + "\n");
			return;
		}
		struct pollfd p = {fd, POLLIN, 0};
		int pr = poll(&p, 1, 30000);     // o legatura muta 30 s se inchide (enigma2 a cazut la jumatate)
		if (pr <= 0) return;
		ssize_t n = read(fd, tmp, sizeof tmp);
		if (n < 0 && errno == EINTR) continue;
		if (n <= 0) return;
		buf.append(tmp, (size_t)n);
	}
}

static void folosire(const char *p) {
	fprintf(stderr, "folosire: %s [--socket CALE] [--idle-exit SECUNDE] [--fire N] [--verbose]\n", p);
}

int main(int argc, char **argv) {
	for (int i = 1; i < argc; i++) {
		std::string a = argv[i];
		if (a == "--socket" && i + 1 < argc) g_opt.socket_path = argv[++i];
		else if (a == "--idle-exit" && i + 1 < argc) g_opt.idle_exit_s = atoi(argv[++i]);
		else if (a == "--fire" && i + 1 < argc) g_opt.fire = std::max(1, std::min(4, atoi(argv[++i])));
		else if (a == "--verbose") g_opt.verbose = true;
		else if (a == "--version") { printf("%s\n", VERSIUNE); return 0; }
		else { folosire(argv[0]); return 2; }
	}
	signal(SIGTERM, on_signal);
	signal(SIGINT, on_signal);
	signal(SIGPIPE, SIG_IGN);
	// un singur proces: zavorul de langa socket
	std::string zavor = g_opt.socket_path + ".lock";
	int zfd = open(zavor.c_str(), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
	if (zfd < 0 || flock(zfd, LOCK_EX | LOCK_NB) != 0) {
		jurnal("alt proces tine zavorul %s, ies", zavor);
		return 0;
	}
	struct sockaddr_un adr;
	memset(&adr, 0, sizeof adr);
	adr.sun_family = AF_UNIX;
	if (g_opt.socket_path.size() >= sizeof adr.sun_path) return 2;
	strncpy(adr.sun_path, g_opt.socket_path.c_str(), sizeof adr.sun_path - 1);
	unlink(adr.sun_path);   // socket ramas de la un proces cazut (zavorul e al nostru)
	int ls = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (ls < 0 || bind(ls, (struct sockaddr *)&adr, sizeof adr) != 0 || listen(ls, 4) != 0) {
		perror("hds-traducator: socket");
		return 1;
	}
	chmod(adr.sun_path, 0600);
	int64_t ultima = acum_ms();
	while (!g_stop) {
		struct pollfd p = {ls, POLLIN, 0};
		int pr = poll(&p, 1, 1000);
		if (pr > 0 && (p.revents & POLLIN)) {
			int fd = accept4(ls, nullptr, nullptr, SOCK_CLOEXEC);
			if (fd >= 0) {
				legatura(fd);
				close(fd);
				ultima = acum_ms();
			}
		}
		if (g_opt.idle_exit_s > 0 && acum_ms() - ultima > (int64_t)g_opt.idle_exit_s * 1000) {
			jurnal("nicio cerere de mult, ies");
			break;
		}
	}
	unlink(adr.sun_path);
	close(ls);
	return 0;
}
