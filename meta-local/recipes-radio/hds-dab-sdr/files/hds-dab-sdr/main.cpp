/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * hds-dab-sdr: receptor DAB/DAB+ fara interfata, peste nucleul welle.io. Un singur proces pentru un stick. Nu decodeaza
 * sunetul: scoate cadrele comprimate, iar decodarea o face placa receptorului.
 *
 *   hds-dab-sdr --scanare 5A,5B,... [--gain auto|<index>] [--serial S | --index N] [--iq fisier --format u8]
 *   hds-dab-sdr --canal 5C --sid 0xC221 [--gain auto|<index>] [--serial S | --index N] [--iq fisier --format u8]
 *               [--slide-dosar D]
 *
 * Contractul cu pluginul (versiunea 1):
 *   stderr: un eveniment JSON pe rand; randurile care nu incep cu { sunt jurnalul nucleului.
 *   stdout: numai cadre de sunet, fiecare cu antetul de 6 octeti:
 *           0xA5, fel (1 = LOAS, DAB+; 2 = MP2, DAB), durata in ms, 0, lungime pe 16 biti (big endian); apoi cadrul.
 *   stdin:  "serviciu 0x<SId>" trece pe alt post din acelasi ansamblu fara alta acordare; capatul intrarii opreste programul.
 * Coduri de iesire: 0 bine, 2 argumente, 3 stick lipsa, 4 stick scos in timpul lucrului, 5 stick ocupat sau neclar.
 */
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include <unistd.h>

#include "backend/radio-receiver.h"
#include "input/raw_file.h"
#include "various/channels.h"
#ifdef HAVE_RTLSDR
#include "input/rtl_sdr.h"
#endif

using namespace std;

static const int VERSIUNE_CONTRACT = 1;
static const int SECUNDE_FARA_SEMNAL = 8;      // cat asteapta nucleul sa spuna daca blocul are semnal
static const int SECUNDE_LISTA_MAX = 20;       // cel mai mult pe un bloc cu semnal
static const int SECUNDE_LISTA_LINISTE = 4;    // lista nu s-a schimbat atat: blocul e gata
static const size_t MAX_DLS = 512;
static const size_t MAX_SLIDE = 512 * 1024;

static atomic<bool> oprire(false);
static int iesire_sunet = -1;
static mutex lacat_sunet;
static mutex lacat_jurnal;

static void la_semnal(int)
{
	oprire = true;
}

static string json_text(const string &s)
{
	string r = "\"";
	for (unsigned char c : s) {
		if (c == '"' || c == '\\') {
			r += '\\';
			r += (char)c;
		}
		else if (c < 0x20 || c == 0x7f) {
			char b[8];
			snprintf(b, sizeof(b), "\\u%04x", c);
			r += b;
		}
		else
			r += (char)c;
	}
	return r + "\"";
}

static void eveniment(const string &corp)
{
	lock_guard<mutex> g(lacat_jurnal);
	string rand = "{" + corp + "}\n";
	if (write(2, rand.data(), rand.size()) < 0)
		oprire = true;
}

/* chemata din decoder_adapter.cpp, pe firul nucleului */
void hds_cadru_sunet(const uint8_t *date, size_t lungime, int durata_ms, int fel)
{
	if (lungime == 0 || lungime > 0xFFFF)
		return;
	uint8_t antet[6] = {0xA5, (uint8_t)fel, (uint8_t)durata_ms, 0, (uint8_t)(lungime >> 8), (uint8_t)(lungime & 0xFF)};
	lock_guard<mutex> g(lacat_sunet);
	if (write(iesire_sunet, antet, sizeof(antet)) < 0 || write(iesire_sunet, date, lungime) < 0)
		oprire = true;  /* cititorul a plecat: nimeni nu mai asculta */
}

class Radio : public RadioControllerInterface {
public:
	atomic<int> semnal_stiut{0};   /* 0 nestiut, 1 are, -1 n-are */
	atomic<bool> sincron{false};
	atomic<bool> intrare_cazuta{false};
	atomic<bool> stick_scos{false};
	atomic<bool> reporneste{false};
	atomic<float> snr{0.0f};
	atomic<int> fib_bune{0};
	atomic<int> fib_rele{0};

	void onSNR(float v) override { snr = v; }
	void onFrequencyCorrectorChange(int, int) override {}
	void onSyncChange(char s) override { sincron = s != 0; }
	void onSignalPresence(bool s) override { semnal_stiut = s ? 1 : -1; }
	void onServiceDetected(uint32_t) override {}
	void onNewEnsemble(uint16_t) override {}
	void onSetEnsembleLabel(DabLabel &) override {}
	void onDateTimeUpdate(const dab_date_time_t &) override {}
	void onFIBDecodeSuccess(bool bun, const uint8_t *) override
	{
		if (bun)
			fib_bune++;
		else
			fib_rele++;
	}
	void onNewImpulseResponse(vector<float> &&) override {}
	void onConstellationPoints(vector<DSPCOMPLEX> &&) override {}
	void onNewNullSymbol(vector<DSPCOMPLEX> &&) override {}
	void onTIIMeasurement(tii_measurement_t &&) override {}
	void onMessage(message_level_t nivel, const string &text, const string &text2 = string()) override
	{
		if (nivel == message_level_t::Error && text.find("unplugged") != string::npos)
			stick_scos = true;
		lock_guard<mutex> g(lacat_jurnal);
		fprintf(stderr, "nucleu: %s%s\n", text.c_str(), text2.c_str());
	}
	void onInputFailure(void) override { intrare_cazuta = true; }
	void onRestartService(void) override { reporneste = true; }
};

class Program : public ProgrammeHandlerInterface {
public:
	string dosar_slide;
	atomic<int> erori_cadre{0};
	atomic<int> erori_rs{0};
	int slide_nr = 0;

	void onFrameErrors(int e) override { erori_cadre += e; }
	void onNewAudio(vector<int16_t> &&, int, const string &) override {}
	void onRsErrors(bool necorectate, int) override
	{
		if (necorectate)
			erori_rs++;
	}
	void onAacErrors(int) override {}
	void onNewDynamicLabel(const string &text) override
	{
		eveniment("\"ev\":\"dls\",\"text\":" + json_text(text.substr(0, MAX_DLS)));
	}
	void onMOT(const mot_file_t &f) override
	{
		if (dosar_slide.empty() || f.data.empty() || f.data.size() > MAX_SLIDE)
			return;
		const char *ext = f.content_sub_type == 0x01 ? "jpg" : f.content_sub_type == 0x03 ? "png" : nullptr;
		if (ext == nullptr)
			return;
		/* numele nu vine niciodata din flux: un numar al nostru, cel mult doua fisiere pe disc */
		slide_nr = (slide_nr + 1) % 2;
		string cale = dosar_slide + "/slide" + to_string(slide_nr) + "." + ext;
		string nou = cale + ".nou";
		FILE *fd = fopen(nou.c_str(), "wb");
		if (fd == nullptr)
			return;
		size_t scris = fwrite(f.data.data(), 1, f.data.size(), fd);
		fclose(fd);
		if (scris != f.data.size() || rename(nou.c_str(), cale.c_str()) != 0) {
			remove(nou.c_str());
			return;
		}
		eveniment("\"ev\":\"slide\",\"cale\":" + json_text(cale));
	}
	void onPADLengthError(size_t, size_t) override {}
};

struct Optiuni {
	vector<string> blocuri;
	string canal;
	uint32_t sid = 0;
	bool scanare = false;
	string gain = "auto";
	string serial;
	int index = -1;
	string iq;
	string format = "u8";
	string dosar_slide;
	bool iute = false;  /* fisierul IQ fara asteptare in timp real (probele) */
};

static vector<string> desparte(const string &text, char sep)
{
	vector<string> r;
	stringstream s(text);
	string b;
	while (getline(s, b, sep))
		if (!b.empty())
			r.push_back(b);
	return r;
}

static bool citeste_optiuni(int argc, char **argv, Optiuni &o)
{
	for (int i = 1; i < argc; i++) {
		string a = argv[i];
		auto urmator = [&]() -> string { return i + 1 < argc ? string(argv[++i]) : string(); };
		if (a == "--scanare") {
			o.scanare = true;
			o.blocuri = desparte(urmator(), ',');
		}
		else if (a == "--canal")
			o.canal = urmator();
		else if (a == "--sid")
			o.sid = (uint32_t)strtoul(urmator().c_str(), nullptr, 0);
		else if (a == "--gain")
			o.gain = urmator();
		else if (a == "--serial")
			o.serial = urmator();
		else if (a == "--index")
			o.index = atoi(urmator().c_str());
		else if (a == "--iq")
			o.iq = urmator();
		else if (a == "--format")
			o.format = urmator();
		else if (a == "--slide-dosar")
			o.dosar_slide = urmator();
		else if (a == "--iute")
			o.iute = true;
		else
			return false;
	}
	if (o.scanare)
		return !o.blocuri.empty();
	return !o.canal.empty() && o.sid != 0;
}

/* -> intrarea, sau nullptr cu evenimentul eroare deja scris; cod = codul de iesire */
static CVirtualInput *deschide_intrarea(const Optiuni &o, Radio &radio, int &cod)
{
	if (!o.iq.empty()) {
		auto *f = new CRAWFile(radio, !o.iute, false);
		f->setFileName(o.iq, o.format);
		if (!f->is_ok()) {
			eveniment("\"ev\":\"eroare\",\"cod\":\"fisier\",\"text\":" + json_text(o.iq));
			delete f;
			cod = 2;
			return nullptr;
		}
		return f;
	}
#ifdef HAVE_RTLSDR
	if (rtlsdr_get_device_count() == 0) {
		eveniment("\"ev\":\"eroare\",\"cod\":\"fara_stick\"");
		cod = 3;
		return nullptr;
	}
	int index = o.index;
	if (!o.serial.empty()) {
		int gasit = rtlsdr_get_index_by_serial(o.serial.c_str());
		if (gasit >= 0)
			index = gasit;
	}
	if (index >= 0)
		setenv("HDS_DAB_STICK", to_string(index).c_str(), 1);
	try {
		CRTL_SDR *s = new CRTL_SDR(radio);
		eveniment("\"ev\":\"stick\",\"text\":" + json_text(s->getDescription()) + ",\"trepte\":" + to_string(s->getGainCount()));
		return s;
	}
	catch (...) {
		eveniment("\"ev\":\"eroare\",\"cod\":\"ocupat\"");
		cod = 5;
		return nullptr;
	}
#else
	eveniment("\"ev\":\"eroare\",\"cod\":\"fara_stick\"");
	cod = 3;
	return nullptr;
#endif
}

static void pune_gain(CVirtualInput *intrare, const string &gain)
{
	if (gain == "auto") {
		intrare->setAgc(true);
		return;
	}
	intrare->setAgc(false);
	intrare->setGain(atoi(gain.c_str()));
}

static bool stick_bun(Radio &radio, CVirtualInput *intrare, const Optiuni &o)
{
	if (radio.stick_scos || (o.iq.empty() && !intrare->is_ok())) {
		eveniment("\"ev\":\"eroare\",\"cod\":\"stick_scos\"");
		return false;
	}
	return true;
}

static void somn_ms(int ms)
{
	this_thread::sleep_for(chrono::milliseconds(ms));
}

static string tip_audio(const RadioReceiver &rx, const Service &s, int &kbps, int &subcanal, string &protectie)
{
	kbps = 0;
	subcanal = -1;
	for (const auto &sc : rx.getComponents(s)) {
		if (sc.transportMode() != TransportMode::Audio)
			continue;
		const Subchannel sub = rx.getSubchannel(sc);
		if (!sub.valid())
			continue;
		kbps = sub.bitrate();
		subcanal = sub.subChId;
		protectie = sub.protection();
		return sc.audioType() == AudioServiceComponentType::DABPlus ? "aac" : sc.audioType() == AudioServiceComponentType::DAB ? "mp2" : "";
	}
	return "";
}

static string amprenta_lista(const RadioReceiver &rx)
{
	string a = rx.getEnsembleLabel().utf8_label();
	for (const auto &s : rx.getServiceList()) {
		int k, n;
		string p;
		a += to_string(s.serviceId) + s.serviceLabel.utf8_label() + tip_audio(rx, s, k, n, p);
	}
	return a;
}

static int scaneaza(const Optiuni &o)
{
	Radio radio;
	int cod = 0;
	unique_ptr<CVirtualInput> intrare(deschide_intrarea(o, radio, cod));
	if (!intrare)
		return cod;
	pune_gain(intrare.get(), o.gain);
	Channels canale;
	RadioReceiverOptions rro;
	int gasite_total = 0;
	for (size_t i = 0; i < o.blocuri.size() && !oprire; i++) {
		const string &bloc = o.blocuri[i];
		int hz = canale.getFrequency(bloc);
		eveniment("\"ev\":\"bloc\",\"bloc\":" + json_text(bloc) + ",\"hz\":" + to_string(hz) + ",\"nr\":" + to_string(i + 1) + ",\"din\":" + to_string(o.blocuri.size()));
		radio.semnal_stiut = 0;
		radio.fib_bune = 0;
		intrare->setFrequency(hz);
		intrare->reset();
		unique_ptr<RadioReceiver> rx(new RadioReceiver(radio, *intrare, rro, 1));
		rx->restart(true);
		for (int t = 0; t < SECUNDE_FARA_SEMNAL * 10 && radio.semnal_stiut == 0 && !oprire; t++) {
			if (!stick_bun(radio, intrare.get(), o))
				return 4;
			somn_ms(100);
		}
		int posturi = 0;
		if (radio.semnal_stiut == 1 && !oprire) {
			eveniment("\"ev\":\"semnal\",\"are\":true");
			string ultima;
			auto schimbat_la = chrono::steady_clock::now();
			for (int t = 0; t < SECUNDE_LISTA_MAX * 10 && !oprire; t++) {
				if (!stick_bun(radio, intrare.get(), o))
					return 4;
				string a = amprenta_lista(*rx);
				auto acum = chrono::steady_clock::now();
				if (a != ultima) {
					ultima = a;
					schimbat_la = acum;
				}
				bool cu_nume = !rx->getServiceList().empty() && !rx->getEnsembleLabel().utf8_label().empty();
				if (cu_nume && chrono::duration_cast<chrono::seconds>(acum - schimbat_la).count() >= SECUNDE_LISTA_LINISTE)
					break;
				if (radio.intrare_cazuta)
					break;
				somn_ms(100);
			}
			if (!oprire && !rx->getServiceList().empty()) {
				int eid = rx->getEnsembleId();
				int ecc = rx->getEnsembleEcc();
				string ansamblu = rx->getEnsembleLabel().utf8_label();
				eveniment("\"ev\":\"ansamblu\",\"bloc\":" + json_text(bloc) + ",\"eid\":" + to_string(eid) + ",\"ecc\":" + to_string(ecc) + ",\"nume\":" + json_text(ansamblu) + ",\"snr\":" + to_string(radio.snr.load()));
				for (const auto &s : rx->getServiceList()) {
					int kbps, subcanal;
					string protectie;
					string tip = tip_audio(*rx, s, kbps, subcanal, protectie);
					if (tip.empty() || s.serviceLabel.utf8_label().empty())
						continue;
					posturi++;
					eveniment("\"ev\":\"post\",\"bloc\":" + json_text(bloc) + ",\"eid\":" + to_string(eid) + ",\"ecc\":" + to_string(ecc) + ",\"sid\":" + to_string(s.serviceId) +
						",\"nume\":" + json_text(s.serviceLabel.utf8_label()) + ",\"tip\":" + json_text(tip) + ",\"kbps\":" + to_string(kbps) +
						",\"subcanal\":" + to_string(subcanal) + ",\"protectie\":" + json_text(protectie) + ",\"pty\":" + to_string(s.programType));
				}
			}
		}
		rx->stop();
		rx.reset();
		gasite_total += posturi;
		eveniment("\"ev\":\"bloc_gata\",\"bloc\":" + json_text(bloc) + ",\"posturi\":" + to_string(posturi));
		if (!stick_bun(radio, intrare.get(), o))
			return 4;
	}
	eveniment(string("\"ev\":\"gata\",\"oprit\":") + (oprire ? "true" : "false") + ",\"posturi\":" + to_string(gasite_total));
	return 0;
}

static atomic<uint32_t> sid_cerut(0);

static void fir_comenzi()
{
	char rand[128];
	while (fgets(rand, sizeof(rand), stdin) != nullptr) {
		if (strncmp(rand, "serviciu ", 9) == 0)
			sid_cerut = (uint32_t)strtoul(rand + 9, nullptr, 0);
	}
	oprire = true;
}

static int asculta(const Optiuni &o)
{
	Radio radio;
	int cod = 0;
	unique_ptr<CVirtualInput> intrare(deschide_intrarea(o, radio, cod));
	if (!intrare)
		return cod;
	pune_gain(intrare.get(), o.gain);
	Channels canale;
	RadioReceiverOptions rro;
	int hz = canale.getFrequency(o.canal);
	intrare->setFrequency(hz);
	intrare->reset();
	RadioReceiver rx(radio, *intrare, rro, 1);
	rx.restart(false);
	sid_cerut = o.sid;
	thread(fir_comenzi).detach();
	Program program;
	program.dosar_slide = o.dosar_slide;
	uint32_t sid_pornit = 0;
	int zecimi = 0;
	bool sincron_vechi = false;
	while (!oprire) {
		if (!stick_bun(radio, intrare.get(), o))
			return 4;
		if (radio.intrare_cazuta)
			break;
		if (radio.reporneste.exchange(false))
			sid_pornit = 0;
		uint32_t cerut = sid_cerut;
		if (cerut != sid_pornit) {
			Service s = rx.getService(cerut);
			if (s.serviceId != 0 && rx.serviceHasAudioComponent(s) && rx.playSingleProgramme(program, "", s)) {
				sid_pornit = cerut;
				int kbps, subcanal;
				string protectie;
				string tip = tip_audio(rx, s, kbps, subcanal, protectie);
				eveniment("\"ev\":\"pornit\",\"sid\":" + to_string(cerut) + ",\"nume\":" + json_text(s.serviceLabel.utf8_label()) + ",\"tip\":" + json_text(tip) + ",\"kbps\":" + to_string(kbps));
			}
		}
		bool sincron = radio.sincron;
		if (++zecimi >= 10 || sincron != sincron_vechi) {
			zecimi = 0;
			sincron_vechi = sincron;
			eveniment(string("\"ev\":\"stare\",\"sincron\":") + (sincron ? "true" : "false") + ",\"snr\":" + to_string(radio.snr.load()) +
				",\"erori_rs\":" + to_string(program.erori_rs.load()) + ",\"erori_cadre\":" + to_string(program.erori_cadre.load()) +
				",\"fib_rele\":" + to_string(radio.fib_rele.load()));
		}
		somn_ms(100);
	}
	rx.stop();
	eveniment("\"ev\":\"gata\"");
	return 0;
}

int main(int argc, char **argv)
{
	/* stdout e numai al sunetului: orice afisare a nucleului ajunge in jurnal, nu printre cadre */
	iesire_sunet = dup(1);
	dup2(2, 1);
	/* interfata receptorului are intaietate: demodularea nu trebuie sa-i ia procesorul */
	if (nice(10) == -1)
		fprintf(stderr, "nice: nu s-a putut\n");
	signal(SIGTERM, la_semnal);
	signal(SIGINT, la_semnal);
	signal(SIGPIPE, SIG_IGN);
	Optiuni o;
	if (!citeste_optiuni(argc, argv, o)) {
		eveniment("\"ev\":\"eroare\",\"cod\":\"argumente\"");
		return 2;
	}
	eveniment("\"ev\":\"pornire\",\"contract\":" + to_string(VERSIUNE_CONTRACT));
	int cod = o.scanare ? scaneaza(o) : asculta(o);
	fflush(stderr);
	/* firul comenzilor sta in fgets: iesirea nu asteapta dupa el */
	_exit(cod);
}
