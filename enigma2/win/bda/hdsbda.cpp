/* HD Satelit Windows (WIN1112C): stratul nativ BDA (DirectShow Broadcast Driver Architecture), partea Windows a tunerelor locale.
 * Se compileaza ca hdsbda.dll cu API plat (extern "C"), folosit din Python (ctypes) de `DispozitivBda` (receptor/tuner-retea/pc/bda/dispozitiv_win.py),
 * sub BackendBda/server_local.py: aceleasi profiluri, aceeasi interfata HDS-TR ca tunerul din retea.
 * Ce face: enumerare tunere (KSCATEGORY_BDA_NETWORK_TUNER), graf Network Provider -> tuner -> receptor -> Sample Grabber (TS) -> Null Renderer,
 * acordare DVB-S/S2, DVB-T/T2, DVB-C prin Tuning Space + Locator + TuneRequest, DiSEqC/ton/tensiune prin IBDA_DiseqCommand,
 * statistici prin IBDA_SignalStatistics, proprietati ale producatorilor prin IKsPropertySet (TBS, DVBSky, Hauppauge, Prof, Omicom, TeVii...),
 * TS cu apel inapoi in inel circular.
 * NEPROBAT pe placa reala (pe PC nu e niciun tuner DVB): proba de aici = enumerare, construirea graficului fara tuner, erori clare.
 * Surse pentru ordinea apelurilor: documentatia Microsoft (tuner.h, bdaiface.h) si ce descrie cercetare-tunere-pc-bda.md (MediaPortal TV Server, TSDuck).
 * Scris de noi, GPLv2. */
#define INITGUID
#include <windows.h>
#include <dshow.h>
#include <ks.h>
#include <ksmedia.h>
#include <ksproxy.h>
#include <bdatypes.h>
#include <bdaiface.h>
#include <tuner.h>
#include <qedit.h>
#include <stdio.h>
#include <string>
#include <vector>
#include "hdsbda.h"

#define EXPORT extern "C" __declspec(dllexport)

/* GUID-uri care lipsesc din antetele MinGW */
static const GUID G_SampleGrabber = { 0xC1F400A0, 0x3F08, 0x11D3, { 0x9F, 0x0B, 0x00, 0x60, 0x08, 0x03, 0x9E, 0x37 } };
static const GUID G_NullRenderer = { 0xC1F400A4, 0x3F08, 0x11D3, { 0x9F, 0x0B, 0x00, 0x60, 0x08, 0x03, 0x9E, 0x37 } };
static const GUID G_DVBTLocator2 = { 0x9CD64701, 0xBDF3, 0x4D14, { 0x8E, 0x03, 0xF1, 0x29, 0x83, 0xD8, 0x66, 0x64 } };
static const GUID G_CatTuner = { 0x71985F48, 0x1CA1, 0x11D3, { 0x9C, 0xC8, 0x00, 0xC0, 0x4F, 0x79, 0x71, 0xE0 } };
static const GUID G_CatReceiver = { 0xFD0A5AF4, 0xB41D, 0x11D2, { 0x9C, 0x95, 0x00, 0xC0, 0x4F, 0x79, 0x71, 0xE0 } };
static const GUID G_Mpeg2Ts = { 0xE06D8023, 0xDB46, 0x11CF, { 0xB4, 0xD1, 0x00, 0x80, 0x5F, 0x6C, 0xBB, 0xEA } };   /* MEDIASUBTYPE_MPEG2_TRANSPORT */
static const GUID G_StreamType = { 0xE436EB83, 0x524F, 0x11CE, { 0x9F, 0x53, 0x00, 0x20, 0xAF, 0x0B, 0xA7, 0x70 } };  /* MEDIATYPE_Stream */

/* ------------------------------------------------------------------ erori (cod negativ distinct pe pas; HRESULT-ul in hdsbda_ultim_hr) */
enum { E_IND = -1001, E_NP = -1002, E_SPATIU = -1003, E_TUNER = -1004, E_LEGA_NP = -1005, E_TS = -1006, E_GRAB = -1007, E_RUN = -1008, E_NEDESCHIS = -1009,
	E_ACORD = -1010, E_FARA_DISEQC = -1011, E_COM = -1012, E_NEPORNIT = -1013 };

struct Cb : public ISampleGrabberCB {
	CRITICAL_SECTION cs; std::vector<unsigned char> inel; size_t cap, sc, cit, n; long long pierdut;
	Cb() : cap(32 * 1024 * 1024), sc(0), cit(0), n(0), pierdut(0) { InitializeCriticalSection(&cs); inel.resize(cap); }
	~Cb() { DeleteCriticalSection(&cs); }
	STDMETHODIMP QueryInterface(REFIID r, void **o) { if (r == IID_IUnknown || r == IID_ISampleGrabberCB) { *o = this; return S_OK; } *o = 0; return E_NOINTERFACE; }
	STDMETHODIMP_(ULONG) AddRef() { return 2; }
	STDMETHODIMP_(ULONG) Release() { return 1; }
	STDMETHODIMP SampleCB(double, IMediaSample *) { return S_OK; }
	STDMETHODIMP BufferCB(double, BYTE *b, long l) {
		EnterCriticalSection(&cs);
		for (long i = 0; i < l; ) {
			size_t lib = cap - n; if (lib == 0) { pierdut += l - i; break; }
			size_t k = (size_t)(l - i); if (k > lib) k = lib; if (k > cap - sc) k = cap - sc;
			memcpy(&inel[sc], b + i, k); sc = (sc + k) % cap; n += k; i += (long)k;
		}
		LeaveCriticalSection(&cs); return S_OK;
	}
	int citeste(unsigned char *o, int max) {
		EnterCriticalSection(&cs);
		int tot = 0;
		while (tot < max && n) { size_t k = n; if (k > (size_t)(max - tot)) k = (size_t)(max - tot); if (k > cap - cit) k = cap - cit; memcpy(o + tot, &inel[cit], k); cit = (cit + k) % cap; n -= k; tot += (int)k; }
		LeaveCriticalSection(&cs); return tot;
	}
};

struct Tuner {
	bool folosit; int indice; int retea; HRESULT hr; std::string eroare;
	IGraphBuilder *g; IMediaControl *mc; IBaseFilter *np, *tf, *cap, *grab, *nul; ITuner *tuner; ITuningSpace *spatiu; IDVBSTuningSpace *spatiuS;
	ISampleGrabber *sg; Cb *cb; IBDA_DiseqCommand *dq; std::vector<IBDA_SignalStatistics *> stat; std::vector<IKsPropertySet *> ks; std::vector<IUnknown *> noduri;
	Tuner() : folosit(false), indice(-1), retea(0), hr(S_OK), g(0), mc(0), np(0), tf(0), cap(0), grab(0), nul(0), tuner(0), spatiu(0), spatiuS(0), sg(0), cb(0), dq(0) {}
};
static Tuner T[8];
static bool com_pornit = false;
static void com() { if (!com_pornit) { CoInitializeEx(0, COINIT_MULTITHREADED); com_pornit = true; } }
template <class X> static void rel(X *&p) { if (p) { p->Release(); p = 0; } }

static std::string utf8(const wchar_t *w) { if (!w) return ""; char b[512]; int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, b, sizeof b, 0, 0); return n > 0 ? std::string(b) : std::string(); }
static std::string jesc(const std::string &s) { std::string o; for (char c : s) { if (c == '"' || c == '\\') { o += '\\'; o += c; } else if ((unsigned char)c >= 32) o += c; } return o; }

/* ------------------------------------------------------------------ enumerare */
static IMoniker *moniker_n(const GUID &cat, int n)
{
	ICreateDevEnum *dev = 0; IEnumMoniker *en = 0; IMoniker *rez = 0;
	if (FAILED(CoCreateInstance(CLSID_SystemDeviceEnum, 0, CLSCTX_INPROC_SERVER, IID_ICreateDevEnum, (void **)&dev))) return 0;
	if (dev->CreateClassEnumerator(cat, &en, 0) == S_OK && en) {
		IMoniker *mk; int i = 0;
		while (en->Next(1, &mk, 0) == S_OK) { if (i++ == n) { rez = mk; break; } mk->Release(); }
		en->Release();
	}
	dev->Release(); return rez;
}
static bool nume_cale(IMoniker *mk, std::string &nume, std::string &cale)
{
	IPropertyBag *pb = 0; if (FAILED(mk->BindToStorage(0, 0, IID_IPropertyBag, (void **)&pb)) || !pb) return false;
	VARIANT v; VariantInit(&v);
	if (SUCCEEDED(pb->Read(L"FriendlyName", &v, 0)) && v.vt == VT_BSTR) nume = utf8(v.bstrVal); VariantClear(&v);
	if (SUCCEEDED(pb->Read(L"DevicePath", &v, 0)) && v.vt == VT_BSTR) cale = utf8(v.bstrVal); VariantClear(&v);
	pb->Release(); return true;
}
/* JSON: [{"indice":0,"nume":"...","cale":"..."}], intoarce numarul de tunere */
EXPORT int hdsbda_enumera(char *json, int max)
{
	com(); std::string o = "["; int n = 0;
	ICreateDevEnum *dev = 0; IEnumMoniker *en = 0;
	if (SUCCEEDED(CoCreateInstance(CLSID_SystemDeviceEnum, 0, CLSCTX_INPROC_SERVER, IID_ICreateDevEnum, (void **)&dev))) {
		if (dev->CreateClassEnumerator(G_CatTuner, &en, 0) == S_OK && en) {
			IMoniker *mk;
			while (en->Next(1, &mk, 0) == S_OK) {
				std::string nm, cl; nume_cale(mk, nm, cl);
				char b[1200]; snprintf(b, sizeof b, "%s{\"indice\":%d,\"nume\":\"%s\",\"cale\":\"%s\"}", n ? "," : "", n, jesc(nm).c_str(), jesc(cl).c_str()); o += b; n++; mk->Release();
			}
			en->Release();
		}
		dev->Release();
	}
	o += "]";
	if (json && max > 0) { snprintf(json, max, "%s", o.c_str()); }
	return n;
}

/* ------------------------------------------------------------------ handle */
static Tuner *tn(int h) { return (h >= 1 && h <= 8 && T[h - 1].folosit) ? &T[h - 1] : 0; }
EXPORT int hdsbda_deschide(int indice)
{
	com();
	IMoniker *mk = moniker_n(G_CatTuner, indice);
	if (!mk) return E_IND;
	mk->Release();
	for (int i = 0; i < 8; i++) if (!T[i].folosit) { T[i] = Tuner(); T[i].folosit = true; T[i].indice = indice; return i + 1; }
	return E_IND;
}
EXPORT int hdsbda_ultim_hr(int h) { Tuner *t = tn(h); return t ? (int)t->hr : 0; }
EXPORT int hdsbda_ultim_text(int h, char *o, int max) { Tuner *t = tn(h); if (!t || !o) return 0; snprintf(o, max, "%s", t->eroare.c_str()); return (int)t->eroare.size(); }
static int err(Tuner *t, int cod, HRESULT hr, const char *text) { t->hr = hr; t->eroare = text; return cod; }

/* ------------------------------------------------------------------ graf */
static bool conecteaza_pini(IGraphBuilder *g, IBaseFilter *de, IBaseFilter *la)
{
	IEnumPins *eo = 0; if (FAILED(de->EnumPins(&eo))) return false;
	IPin *po; bool ok = false;
	while (!ok && eo->Next(1, &po, 0) == S_OK) {
		PIN_DIRECTION d; po->QueryDirection(&d); IPin *c = 0; po->ConnectedTo(&c);
		if (d == PINDIR_OUTPUT && !c) {
			IEnumPins *ei = 0; if (SUCCEEDED(la->EnumPins(&ei))) {
				IPin *pi;
				while (!ok && ei->Next(1, &pi, 0) == S_OK) {
					PIN_DIRECTION d2; pi->QueryDirection(&d2); IPin *c2 = 0; pi->ConnectedTo(&c2);
					if (d2 == PINDIR_INPUT && !c2 && SUCCEEDED(g->Connect(po, pi))) ok = true;
					if (c2) c2->Release(); pi->Release();
				}
				ei->Release();
			}
		}
		if (c) c->Release(); po->Release();
	}
	eo->Release(); return ok;
}

static void aduna_noduri(Tuner *t)
{
	/* nodurile de control ale tunerului (IBDA_Topology): de acolo vin IBDA_DiseqCommand si IBDA_SignalStatistics; la unele drivere stau pe pini */
	IBDA_Topology *top = 0;
	std::vector<IUnknown *> cand;
	cand.push_back(t->tf); t->tf->AddRef();
	if (SUCCEEDED(t->tf->QueryInterface(IID_IBDA_Topology, (void **)&top)) && top) {
		ULONG nn = 0, nt[32] = {0}, np_ = 0, pt[32] = {0};
		top->GetNodeTypes(&nn, 32, nt); top->GetPinTypes(&np_, 32, pt);
		for (ULONG i = 0; i < nn; i++) {
			bool gasit = false;
			for (ULONG a = 0; a <= np_ && !gasit; a++) for (ULONG b = 0; b <= np_ && !gasit; b++) {
				IUnknown *u = 0; ULONG pa = a < np_ ? pt[a] : 0, pb = b < np_ ? pt[b] : 0;
				if (SUCCEEDED(top->GetControlNode(pa, pb, nt[i], &u)) && u) { cand.push_back(u); gasit = true; }
			}
			if (!gasit) { IUnknown *u = 0; if (SUCCEEDED(top->GetControlNode(0, 1, nt[i], &u)) && u) cand.push_back(u); }
		}
		top->Release();
	}
	IEnumPins *ep = 0;
	if (SUCCEEDED(t->tf->EnumPins(&ep))) { IPin *p; while (ep->Next(1, &p, 0) == S_OK) { cand.push_back(p); } ep->Release(); }
	for (IUnknown *u : cand) {
		IBDA_DiseqCommand *d = 0; IBDA_SignalStatistics *s = 0; IKsPropertySet *k = 0;
		if (!t->dq && SUCCEEDED(u->QueryInterface(IID_IBDA_DiseqCommand, (void **)&d)) && d) t->dq = d;
		if (SUCCEEDED(u->QueryInterface(IID_IBDA_SignalStatistics, (void **)&s)) && s) t->stat.push_back(s);
		if (SUCCEEDED(u->QueryInterface(IID_IKsPropertySet, (void **)&k)) && k) t->ks.push_back(k);
		t->noduri.push_back(u);
	}
}

/* retea: 'S', 'T' sau 'C'. Intoarce 0 sau un cod negativ (E_*); detalii in hdsbda_ultim_hr / hdsbda_ultim_text */
EXPORT int hdsbda_porneste(int h, int retea)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS;
	com(); t->retea = retea;
	HRESULT hr;
	if (FAILED(hr = CoCreateInstance(CLSID_FilterGraph, 0, CLSCTX_INPROC_SERVER, IID_IGraphBuilder, (void **)&t->g))) return err(t, E_COM, hr, "nu pot crea graful DirectShow");
	t->g->QueryInterface(IID_IMediaControl, (void **)&t->mc);
	const GUID *cnp = retea == 'S' ? &CLSID_DVBSNetworkProvider : retea == 'C' ? &CLSID_DVBCNetworkProvider : &CLSID_DVBTNetworkProvider;
	if (FAILED(hr = CoCreateInstance(*cnp, 0, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void **)&t->np))) return err(t, E_NP, hr, "Network Provider DVB lipseste (Windows fara BDA)");
	t->g->AddFilter(t->np, L"Network Provider");
	t->np->QueryInterface(IID_ITuner, (void **)&t->tuner);
	/* spatiul de acordare initial (frecventele reale vin la acord) */
	if (retea == 'S') {
		if (FAILED(hr = CoCreateInstance(CLSID_DVBSTuningSpace, 0, CLSCTX_INPROC_SERVER, IID_IDVBSTuningSpace, (void **)&t->spatiuS))) return err(t, E_SPATIU, hr, "nu pot crea spatiul de acordare DVB-S");
		t->spatiuS->put_SystemType(DVB_Satellite);
		t->spatiuS->put_LowOscillator(9750000); t->spatiuS->put_HighOscillator(10600000); t->spatiuS->put_LNBSwitch(11700000);
		t->spatiuS->put_SpectralInversion(BDA_SPECTRAL_INVERSION_AUTOMATIC);
		t->spatiuS->QueryInterface(IID_ITuningSpace, (void **)&t->spatiu);
	} else {
		IDVBTuningSpace *ts = 0;
		if (FAILED(hr = CoCreateInstance(CLSID_DVBTuningSpace, 0, CLSCTX_INPROC_SERVER, IID_IDVBTuningSpace, (void **)&ts))) return err(t, E_SPATIU, hr, "nu pot crea spatiul de acordare DVB-T/C");
		ts->put_SystemType(retea == 'C' ? DVB_Cable : DVB_Terrestrial);
		ts->QueryInterface(IID_ITuningSpace, (void **)&t->spatiu); ts->Release();
	}
	if (t->spatiu) {
		BSTR nume = SysAllocString(retea == 'S' ? L"HDS DVB-S" : retea == 'C' ? L"HDS DVB-C" : L"HDS DVB-T");
		t->spatiu->put_UniqueName(nume); t->spatiu->put_FriendlyName(nume); SysFreeString(nume);
		t->spatiu->put__NetworkType(*cnp);
	}
	if (t->tuner && t->spatiu) t->tuner->put_TuningSpace(t->spatiu);
	/* tunerul */
	IMoniker *mk = moniker_n(G_CatTuner, t->indice);
	if (!mk) return err(t, E_IND, S_FALSE, "tunerul nu mai exista (scos din calculator?)");
	hr = mk->BindToObject(0, 0, IID_IBaseFilter, (void **)&t->tf); mk->Release();
	if (FAILED(hr) || !t->tf) return err(t, E_TUNER, hr, "driverul tunerului nu se deschide (ocupat de alt program sau driver stricat)");
	t->g->AddFilter(t->tf, L"Tuner");
	if (!conecteaza_pini(t->g, t->np, t->tf)) return err(t, E_LEGA_NP, VFW_E_CANNOT_CONNECT, "tunerul nu accepta reteaua ceruta (alt tip de tuner: satelit/cablu/terestru)");
	aduna_noduri(t);
	/* receptorul/captura: primul care se leaga de iesirea tunerului */
	bool gasit = false; IBaseFilter *ultim = t->tf;
	for (int i = 0; !gasit; i++) {
		IMoniker *m2 = moniker_n(G_CatReceiver, i); if (!m2) break;
		IBaseFilter *c = 0;
		if (SUCCEEDED(m2->BindToObject(0, 0, IID_IBaseFilter, (void **)&c)) && c) {
			t->g->AddFilter(c, L"Capture");
			if (conecteaza_pini(t->g, t->tf, c)) { t->cap = c; ultim = c; gasit = true; } else { t->g->RemoveFilter(c); c->Release(); }
		}
		m2->Release();
	}
	/* Sample Grabber pe TS */
	if (FAILED(hr = CoCreateInstance(G_SampleGrabber, 0, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void **)&t->grab))) return err(t, E_GRAB, hr, "Sample Grabber (qedit.dll) lipseste din Windows");
	t->grab->QueryInterface(IID_ISampleGrabber, (void **)&t->sg);
	AM_MEDIA_TYPE mt; memset(&mt, 0, sizeof mt); mt.majortype = G_StreamType; mt.subtype = G_Mpeg2Ts; t->sg->SetMediaType(&mt);
	t->cb = new Cb(); t->sg->SetCallback(t->cb, 1); t->sg->SetBufferSamples(FALSE);
	t->g->AddFilter(t->grab, L"TS");
	if (!conecteaza_pini(t->g, ultim, t->grab)) return err(t, E_TS, VFW_E_CANNOT_CONNECT, "tunerul nu da flux de transport (MPEG-2 TS): lipseste receptorul/captura BDA");
	if (SUCCEEDED(CoCreateInstance(G_NullRenderer, 0, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void **)&t->nul))) { t->g->AddFilter(t->nul, L"Null"); conecteaza_pini(t->g, t->grab, t->nul); }
	hr = t->mc->Run();
	if (FAILED(hr)) return err(t, E_RUN, hr, "graful nu porneste");
	t->hr = S_OK; return 0;
}

EXPORT int hdsbda_opreste(int h)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS;
	if (t->mc) t->mc->Stop();
	if (t->sg) t->sg->SetCallback(0, 1);
	for (auto s : t->stat) s->Release(); t->stat.clear();
	for (auto k : t->ks) k->Release(); t->ks.clear();
	for (auto u : t->noduri) u->Release(); t->noduri.clear();
	rel(t->dq); rel(t->sg); rel(t->nul); rel(t->grab); rel(t->cap); rel(t->tf); rel(t->tuner); rel(t->spatiuS); rel(t->spatiu); rel(t->np); rel(t->mc); rel(t->g);
	delete t->cb; t->cb = 0; t->folosit = false; return 0;
}

/* ------------------------------------------------------------------ acordare */
static ULONG fec_din(int fec)   /* 0 = nesetat; 12 = 1/2, 23, 34, 45, 56, 67, 78, 89, 35, 910 */
{
	switch (fec) { case 12: return BDA_BCC_RATE_1_2; case 23: return BDA_BCC_RATE_2_3; case 34: return BDA_BCC_RATE_3_4; case 35: return BDA_BCC_RATE_3_5;
		case 45: return BDA_BCC_RATE_4_5; case 56: return BDA_BCC_RATE_5_6; case 67: return BDA_BCC_RATE_6_7; case 78: return BDA_BCC_RATE_7_8;
		case 89: return BDA_BCC_RATE_8_9; case 910: return BDA_BCC_RATE_9_10; default: return BDA_BCC_RATE_NOT_SET; }
}
EXPORT int hdsbda_acordeaza(int h, const HdsBdaAcord *a)
{
	Tuner *t = tn(h); if (!t || !t->tuner) return E_NEPORNIT;
	HRESULT hr; ILocator *loc = 0;
	if (a->retea == 'S') {
		IDVBSLocator *l = 0;
		if (FAILED(hr = CoCreateInstance(CLSID_DVBSLocator, 0, CLSCTX_INPROC_SERVER, IID_IDVBSLocator, (void **)&l))) return err(t, E_ACORD, hr, "nu pot crea locatorul DVB-S");
		if (t->spatiuS) {
			if (a->lof_jos_khz) t->spatiuS->put_LowOscillator(a->lof_jos_khz);
			if (a->lof_sus_khz) t->spatiuS->put_HighOscillator(a->lof_sus_khz);
			if (a->comutare_khz) t->spatiuS->put_LNBSwitch(a->comutare_khz);
			t->tuner->put_TuningSpace(t->spatiu);
		}
		l->put_CarrierFrequency(a->frecventa_khz); l->put_SymbolRate(a->simbol_ksps);
		l->put_SignalPolarisation(a->polarizare == 'V' ? BDA_POLARISATION_LINEAR_V : a->polarizare == 'L' ? BDA_POLARISATION_CIRCULAR_L : a->polarizare == 'R' ? BDA_POLARISATION_CIRCULAR_R : BDA_POLARISATION_LINEAR_H);
		l->put_InnerFECRate(fec_din(a->fec));
		l->put_Modulation(a->modulatie == 8 ? BDA_MOD_8PSK : a->modulatie == 2 ? BDA_MOD_NBC_QPSK : a->modulatie == 3 ? BDA_MOD_NBC_8PSK : BDA_MOD_QPSK);
		IDVBSLocator2 *l2 = 0;
		if (SUCCEEDED(l->QueryInterface(IID_IDVBSLocator2, (void **)&l2)) && l2) {
			if (a->s2) { l2->put_SignalRollOff(a->rolloff == 35 ? BDA_ROLL_OFF_35 : a->rolloff == 25 ? BDA_ROLL_OFF_25 : a->rolloff == 20 ? BDA_ROLL_OFF_20 : BDA_ROLL_OFF_NOT_SET);
				l2->put_SignalPilot(a->pilot == 1 ? BDA_PILOT_ON : a->pilot == 0 ? BDA_PILOT_OFF : BDA_PILOT_NOT_SET); }
			if (a->diseqc_port >= 1 && a->diseqc_port <= 4) l2->put_DiseqLNBSource((LNB_Source)(BDA_LNB_SOURCE_A + a->diseqc_port - 1));
			l2->Release();
		}
		l->QueryInterface(IID_ILocator, (void **)&loc); l->Release();
	} else if (a->retea == 'C') {
		IDVBCLocator *l = 0;
		if (FAILED(hr = CoCreateInstance(CLSID_DVBCLocator, 0, CLSCTX_INPROC_SERVER, IID_IDVBCLocator, (void **)&l))) return err(t, E_ACORD, hr, "nu pot crea locatorul DVB-C");
		l->put_CarrierFrequency(a->frecventa_khz); l->put_SymbolRate(a->simbol_ksps);
		l->put_Modulation(a->modulatie == 256 ? BDA_MOD_256QAM : a->modulatie == 128 ? BDA_MOD_128QAM : a->modulatie == 32 ? BDA_MOD_32QAM : a->modulatie == 16 ? BDA_MOD_16QAM : BDA_MOD_64QAM);
		l->QueryInterface(IID_ILocator, (void **)&loc); l->Release();
	} else {
		IDVBTLocator *l = 0;
		if (FAILED(hr = CoCreateInstance(CLSID_DVBTLocator, 0, CLSCTX_INPROC_SERVER, IID_IDVBTLocator, (void **)&l))) return err(t, E_ACORD, hr, "nu pot crea locatorul DVB-T");
		l->put_CarrierFrequency(a->frecventa_khz); l->put_Bandwidth(a->latime_mhz ? a->latime_mhz : 8);
		IDVBTLocator2 *l2 = 0;      /* PLP (DVB-T2) numai cand driverul/Windows ofera IDVBTLocator2 (Windows 7+) */
		if (SUCCEEDED(l->QueryInterface(IID_IDVBTLocator2, (void **)&l2)) && l2) { l2->put_PhysicalLayerPipeId(a->s2 ? a->plp : -1); l2->Release(); }
		l->QueryInterface(IID_ILocator, (void **)&loc); l->Release();
	}
	IDVBTuneRequest *req = 0; ITuneRequest *tr = 0;
	if (FAILED(hr = t->spatiu->CreateTuneRequest(&tr)) || !tr) { rel(loc); return err(t, E_ACORD, hr, "nu pot crea cererea de acordare"); }
	tr->QueryInterface(IID_IDVBTuneRequest, (void **)&req);
	if (req) { req->put_ONID(-1); req->put_TSID(-1); req->put_SID(-1); }
	tr->put_Locator(loc);
	hr = t->tuner->put_TuneRequest(tr);
	rel(req); tr->Release(); rel(loc);
	if (FAILED(hr)) return err(t, E_ACORD, hr, "driverul a refuzat acordarea");
	t->hr = S_OK; return 0;
}

/* ------------------------------------------------------------------ DiSEqC si semnal */
EXPORT int hdsbda_are_diseqc(int h) { Tuner *t = tn(h); return t && t->dq ? 1 : 0; }   /* 1 = tunerul expune IBDA_DiseqCommand */
EXPORT int hdsbda_diseqc_activeaza(int h, int pornit)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS; if (!t->dq) return E_FARA_DISEQC;
	return (int)t->dq->put_EnableDiseqCommands(pornit ? TRUE : FALSE);
}
EXPORT int hdsbda_diseqc_sursa(int h, int sursa) { Tuner *t = tn(h); if (!t) return E_NEDESCHIS; if (!t->dq) return E_FARA_DISEQC; return (int)t->dq->put_DiseqLNBSource(sursa); }
EXPORT int hdsbda_diseqc_burst(int h, int pornit) { Tuner *t = tn(h); if (!t) return E_NEDESCHIS; if (!t->dq) return E_FARA_DISEQC; return (int)t->dq->put_DiseqUseToneBurst(pornit ? TRUE : FALSE); }
EXPORT int hdsbda_diseqc_repetari(int h, int n) { Tuner *t = tn(h); if (!t) return E_NEDESCHIS; if (!t->dq) return E_FARA_DISEQC; return (int)t->dq->put_DiseqRepeats(n); }
EXPORT int hdsbda_diseqc_trimite(int h, int id_cerere, const unsigned char *octeti, int n)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS; if (!t->dq) return E_FARA_DISEQC;
	unsigned char b[16]; if (n > 8) n = 8; memcpy(b, octeti, n);
	return (int)t->dq->put_DiseqSendCommand(id_cerere, n, b);
}
EXPORT int hdsbda_diseqc_raspuns(int h, int id_cerere, unsigned char *o, int max)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS; if (!t->dq) return E_FARA_DISEQC;
	ULONG n = (ULONG)max; HRESULT hr = t->dq->get_DiseqResponse(id_cerere, &n, o);
	return FAILED(hr) ? (int)hr : (int)n;
}
EXPORT int hdsbda_statistici(int h, int *blocat, int *prezent, int *putere, int *calitate)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS;
	*blocat = 0; *prezent = 0; *putere = 0; *calitate = 0; bool primul_p = true, primul_c = true; int cate = 0;
	for (auto s : t->stat) {
		BOOLEAN b = FALSE; LONG v = 0;
		if (SUCCEEDED(s->get_SignalLocked(&b)) && b) *blocat = 1;
		if (SUCCEEDED(s->get_SignalPresent(&b)) && b) *prezent = 1;
		if (primul_p && SUCCEEDED(s->get_SignalStrength(&v))) { *putere = (int)v; primul_p = false; }
		if (primul_c && SUCCEEDED(s->get_SignalQuality(&v))) { *calitate = (int)v; primul_c = false; }
		cate++;
	}
	return cate ? 0 : (int)E_NOTIMPL;
}

/* ------------------------------------------------------------------ proprietati ale producatorilor (IKsPropertySet pe nodurile tunerului) */
EXPORT int hdsbda_prop_suport(int h, const GUID *set, int prop, int *flags)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS; HRESULT ultim = E_PROP_SET_UNSUPPORTED; *flags = 0;
	for (auto k : t->ks) { DWORD s = 0; HRESULT hr = k->QuerySupported(*set, prop, &s); if (SUCCEEDED(hr)) { *flags = (int)s; return 0; } ultim = hr; }
	return (int)ultim;
}
EXPORT int hdsbda_prop_set(int h, const GUID *set, int prop, const void *date, int n)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS; HRESULT ultim = E_PROP_SET_UNSUPPORTED;
	for (auto k : t->ks) { HRESULT hr = k->Set(*set, prop, 0, 0, (void *)date, n); if (SUCCEEDED(hr)) return 0; ultim = hr; }
	return (int)ultim;
}
EXPORT int hdsbda_prop_get(int h, const GUID *set, int prop, void *o, int max, int *lung)
{
	Tuner *t = tn(h); if (!t) return E_NEDESCHIS; HRESULT ultim = E_PROP_SET_UNSUPPORTED;
	for (auto k : t->ks) { DWORD r = 0; HRESULT hr = k->Get(*set, prop, 0, 0, o, max, &r); if (SUCCEEDED(hr)) { *lung = (int)r; return 0; } ultim = hr; }
	return (int)ultim;
}
EXPORT int hdsbda_map_pids(int, const unsigned short *, int) { return (int)E_NOTIMPL; }   /* TS intreg; filtrarea PID o face programul */

/* ------------------------------------------------------------------ TS */
EXPORT int hdsbda_citeste_ts(int h, unsigned char *o, int max)
{
	Tuner *t = tn(h); if (!t || !t->cb) return E_NEDESCHIS;
	return t->cb->citeste(o, max);
}

#ifdef HDSBDA_PROBA
int main()
{
	char j[4096]; int n = hdsbda_enumera(j, sizeof j);
	printf("tunere BDA: %d %s\n", n, j);
	int h = hdsbda_deschide(0); printf("deschide(0) = %d\n", h);
	/* graf fara tuner: spatiul si Network Provider se construiesc, apoi eroare clara */
	Tuner *t = &T[0]; t->folosit = true; t->indice = 99; int r = hdsbda_porneste(1, 'S');
	char tx[256]; hdsbda_ultim_text(1, tx, sizeof tx);
	printf("porneste(S, tuner inexistent) = %d hr=0x%08X \"%s\" (Network Provider + spatiu de acordare s-au construit; opreste la tuner)\n", r, (unsigned)hdsbda_ultim_hr(1), tx);
	HdsBdaAcord ac; memset(&ac, 0, sizeof ac); ac.retea = 'S'; ac.frecventa_khz = 11727000; ac.polarizare = 'H'; ac.simbol_ksps = 27500; ac.fec = 34; ac.modulatie = 4; ac.pilot = -1; ac.s2 = 0;
	int ra = hdsbda_acordeaza(1, &ac); hdsbda_ultim_text(1, tx, sizeof tx);
	printf("acordeaza(S 11727 H 27500, fara tuner in graf) = %d hr=0x%08X \"%s\"\n", ra, (unsigned)hdsbda_ultim_hr(1), tx);
	int bl, pr, pu, ca; printf("statistici fara tuner = %d\n", hdsbda_statistici(1, &bl, &pr, &pu, &ca));
	unsigned char b[188]; printf("citeste_ts fara graf = %d\n", hdsbda_citeste_ts(1, b, sizeof b));
	/* acordare T si C pe un Network Provider gol: Tuning Space + Locator (DVB-T2 PLP, DVB-C QAM) + TuneRequest se construiesc fara hardware */
	for (int k = 0; k < 2; k++) {
		hdsbda_opreste(1); T[0] = Tuner(); T[0].folosit = true; T[0].indice = 99; hdsbda_porneste(1, k == 0 ? 'T' : 'C');
		HdsBdaAcord a2; memset(&a2, 0, sizeof a2); a2.retea = k == 0 ? 'T' : 'C'; a2.frecventa_khz = k == 0 ? 474000 : 346000; a2.simbol_ksps = 6875; a2.modulatie = 256; a2.latime_mhz = 8; a2.s2 = k == 0; a2.plp = 0;
		int r3 = hdsbda_acordeaza(1, &a2); hdsbda_ultim_text(1, tx, sizeof tx);
		printf("acordeaza(%c) fara tuner in graf = %d hr=0x%08X\n", a2.retea, r3, (unsigned)hdsbda_ultim_hr(1));
	}
	for (int k = 0; k < 3; k++) { const char *nm = "STC"; int rr = k == 0 ? 'S' : k == 1 ? 'T' : 'C'; (void)nm; hdsbda_opreste(1); T[0] = Tuner(); T[0].folosit = true; T[0].indice = 99; int r2 = hdsbda_porneste(1, rr); printf("retea %c: porneste = %d (\"%s\")\n", rr, r2, T[0].eroare.c_str()); }
	return 0;
}
#endif
