// Masoara nivelul real al sesiunii audio Windows a PID-ului dat, fara inregistrarea altor aplicatii.
#include <windows.h>
#include <mmdeviceapi.h>
#include <audiopolicy.h>
#include <endpointvolume.h>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <vector>

// MinGW declara numai numele acestui contract COM. Prima metoda urmeaza IUnknown.
struct WmsAudioMeter : IUnknown {
 virtual HRESULT STDMETHODCALLTYPE GetPeakValue(float *peak) = 0;
};
static const GUID WmsAudioMeterId = {0xc02216f6,0x8c67,0x4b5b,{0x9d,0x00,0xd0,0x08,0xe7,0x3e,0x00,0x64}};

int main(int argc, char **argv)
{
 if (argc < 2) return 2;
 DWORD pid = strtoul(argv[1], nullptr, 10);
 int seconds = argc > 2 ? atoi(argv[2]) : 10;
 if (!pid || seconds < 1 || seconds > 60) return 2;
 CoInitializeEx(nullptr, COINIT_MULTITHREADED);
 IMMDeviceEnumerator *devices = nullptr;
 IMMDevice *device = nullptr;
 IAudioSessionManager2 *manager = nullptr;
 IAudioSessionEnumerator *sessions = nullptr;
 WmsAudioMeter *meter = nullptr;
 std::vector<WmsAudioMeter*> meters;
 HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
   __uuidof(IMMDeviceEnumerator), (void **)&devices);
 if (SUCCEEDED(hr)) hr = devices->GetDefaultAudioEndpoint(eRender, eMultimedia, &device);
 if (SUCCEEDED(hr)) hr = device->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr, (void **)&manager);
 if (SUCCEEDED(hr)) hr = manager->GetSessionEnumerator(&sessions);
 if (FAILED(hr)) { printf("audio_error=0x%08lx\n", (unsigned long)hr); return 3; }
 int count = 0;
 sessions->GetCount(&count);
 for (int i = 0; i < count; ++i) {
  IAudioSessionControl *control = nullptr;
  IAudioSessionControl2 *control2 = nullptr;
  DWORD sessionPid = 0;
  if (SUCCEEDED(sessions->GetSession(i, &control))) {
   if (SUCCEEDED(control->QueryInterface(__uuidof(IAudioSessionControl2), (void **)&control2))) {
    control2->GetProcessId(&sessionPid);
    if (sessionPid == pid) control->QueryInterface(WmsAudioMeterId, (void **)&meter);
    control2->Release();
   }
   control->Release();
  }
  if (meter) { meters.push_back(meter); meter = nullptr; }
 }
 if (meters.empty()) { printf("pid=%lu audio_session=absent\n", (unsigned long)pid); return 4; }
 float maximum = 0;
 double sum = 0;
 int nonzero = 0, samples = seconds * 20;
 for (int i = 0; i < samples; ++i) {
  float peak = 0;
  for (auto *m : meters) { float p = 0; hr = m->GetPeakValue(&p); if (p > peak) peak = p; }
  if (FAILED(hr)) return 5;
  if (peak > maximum) maximum = peak;
  if (peak > 0.00001f) ++nonzero;
  sum += peak;
  Sleep(50);
 }
 printf("pid=%lu seconds=%d samples=%d nonzero=%d peak=%.8f peak_dbfs=%.3f mean_peak=%.8f\n",
   (unsigned long)pid, seconds, samples, nonzero, maximum, maximum > 0 ? 20 * log10(maximum) : -200, sum / samples);
 for (auto *m : meters) m->Release(); sessions->Release(); manager->Release(); device->Release(); devices->Release();
 CoUninitialize();
 return nonzero > 0 ? 0 : 6;
}
