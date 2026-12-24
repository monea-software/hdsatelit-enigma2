/* HD Satelit Windows (WIN1112B): enumerarea tunerelor BDA (DirectShow Broadcast Driver Architecture), prima piesa a stratului de tunere locale
 * (vezi WIN1112A/TUNERE.md). Fara tuner pe PC returneaza lista goala: programul foloseste atunci tunerul din retea sau SAT>IP.
 * Probat numai ca enumerare/compilare (nu avem tuner fizic): proba = hdsbda_enum.exe fara argumente. Scris de noi, GPLv2. */
#include <windows.h>
#include <dshow.h>
#include <stdio.h>
#include <string>
#include <vector>
#include "hdsbda.h"

/* KSCATEGORY_BDA_NETWORK_TUNER {71985F48-1CA1-11D3-9CC8-00C04F7971E0}, KSCATEGORY_BDA_RECEIVER_COMPONENT {FD0A5AF4-B41D-11D2-9C95-00C04F7971E0} */
static const GUID CAT_TUNER = { 0x71985F48, 0x1CA1, 0x11D3, { 0x9C, 0xC8, 0x00, 0xC0, 0x4F, 0x79, 0x71, 0xE0 } };
static const GUID CAT_RECEIVER = { 0xFD0A5AF4, 0xB41D, 0x11D2, { 0x9C, 0x95, 0x00, 0xC0, 0x4F, 0x79, 0x71, 0xE0 } };

static std::string utf8(const wchar_t *w)
{
	if (!w) return "";
	char b[512]; int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, b, sizeof b, 0, 0);
	return n > 0 ? std::string(b) : std::string();
}

/* VID/PID sau VEN/DEV din calea dispozitivului (DevicePath): "...usb#vid_0b48&pid_3014#..." */
static void idDinCale(const std::string &cale, std::string &vid, std::string &pid)
{
	std::string c = cale; for (auto &ch : c) ch = (char)tolower((unsigned char)ch);
	size_t a = c.find("vid_"), b = c.find("pid_");
	if (a != std::string::npos) vid = c.substr(a + 4, 4);
	if (b != std::string::npos) pid = c.substr(b + 4, 4);
	if (vid.empty()) { size_t v = c.find("ven_"), d = c.find("dev_"); if (v != std::string::npos) vid = c.substr(v + 4, 4); if (d != std::string::npos) pid = c.substr(d + 4, 4); }
}

int hdsBdaEnumera(std::vector<HdsBdaTuner> &lista)
{
	HRESULT hr = CoInitializeEx(0, COINIT_MULTITHREADED);
	bool coinit = SUCCEEDED(hr);
	ICreateDevEnum *dev = 0;
	hr = CoCreateInstance(CLSID_SystemDeviceEnum, 0, CLSCTX_INPROC_SERVER, IID_ICreateDevEnum, (void **)&dev);
	if (FAILED(hr)) { if (coinit) CoUninitialize(); return -1; }
	const GUID *cats[2] = { &CAT_TUNER, &CAT_RECEIVER };
	for (int ci = 0; ci < 2; ci++) {
		IEnumMoniker *en = 0;
		if (dev->CreateClassEnumerator(*cats[ci], &en, 0) != S_OK || !en) continue;
		IMoniker *mk;
		while (en->Next(1, &mk, 0) == S_OK) {
			IPropertyBag *pb = 0;
			HdsBdaTuner t; t.categorie = ci == 0 ? "tuner" : "receptor";
			if (SUCCEEDED(mk->BindToStorage(0, 0, IID_IPropertyBag, (void **)&pb)) && pb) {
				VARIANT v; VariantInit(&v);
				if (SUCCEEDED(pb->Read(L"FriendlyName", &v, 0)) && v.vt == VT_BSTR) t.nume = utf8(v.bstrVal);
				VariantClear(&v);
				if (SUCCEEDED(pb->Read(L"DevicePath", &v, 0)) && v.vt == VT_BSTR) t.cale = utf8(v.bstrVal);
				VariantClear(&v);
				pb->Release();
			}
			idDinCale(t.cale, t.vid, t.pid);
			t.producator = hdsBdaProducator(t.vid, t.pid, t.nume);
			lista.push_back(t);
			mk->Release();
		}
		en->Release();
	}
	dev->Release();
	if (coinit) CoUninitialize();
	return (int)lista.size();
}

#ifdef HDSBDA_PROBA
int main()
{
	std::vector<HdsBdaTuner> l;
	int n = hdsBdaEnumera(l);
	printf("BDA: %d dispozitive (%s)\n", n, n == 0 ? "niciun tuner local: se folosesc tunerul din retea si SAT>IP" : "tunere locale");
	for (auto &t : l) printf("  [%s] %s vid=%s pid=%s producator=%s\n", t.categorie.c_str(), t.nume.c_str(), t.vid.c_str(), t.pid.c_str(), t.producator.c_str());
	return n < 0 ? 1 : 0;
}
#endif
