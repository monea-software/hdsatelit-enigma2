/* HD Satelit Windows, the windows of the launcher (WIN3012A, 30.12.2026). What a person saw with 0.8.2.1: after installing, minutes without anything on the screen (Windows checks
 * every new library before the program can open its window), so they clicked the icon again and again and got as many boxes "is already running", in Romanian, one over the other;
 * a minimised program stayed minimised; after X the program lived for half a minute without a window. Now:
 *  - a small window with the picture of the program is there from the first second, until the window of the program comes; its X gives up the start;
 *  - the second click brings the window of the program that runs to the front (or this small one) and says nothing;
 *  - a program that is just closing is waited for, then started again; one without any window for too long is ended;
 *  - HDSatelit.exe --inchide [folder] closes the program of that folder, for the installer and the uninstaller: first as a person does it (WM_CLOSE: the settings and the
 *    channel list are written), by force only what is left;
 *  - the texts are in the language of the program (texte.py, 35 languages, made into texte.h), or of Windows before the first start; English when it has none. */
#ifndef HDS_FEREASTRA_H
#define HDS_FEREASTRA_H
#include <wchar.h>
#include "texte.h"

#define CLASA_PORNIRE L"HDSatelitPornire"

/* ---- texts ---- */
static char gLimba[8] = "en";
static void alegeLimba(const char *root)
{
	char p[MAX_PATH + 40], ln[512]; snprintf(p, sizeof p, "%s\\etc\\enigma2\\settings", root);
	char gasita[8] = "";
	FILE *f = root && root[0] ? fopen(p, "rb") : NULL;
	if (f) {
		while (fgets(ln, sizeof ln, f)) if (!strncmp(ln, "config.osd.language=", 20)) { snprintf(gasita, sizeof gasita, "%.3s", ln + 20); break; }
		fclose(f);
	}
	if (!gasita[0]) {
		wchar_t w[16] = L""; LCID l = MAKELCID(GetUserDefaultUILanguage(), SORT_DEFAULT);
		if (GetLocaleInfoW(l, LOCALE_SISO639LANGNAME, w, 16)) snprintf(gasita, sizeof gasita, "%ls", w);
	}
	gasita[strcspn(gasita, "_\r\n")] = 0;
	if (!strcmp(gasita, "nb") || !strcmp(gasita, "nn")) strcpy(gasita, "no");
	for (size_t i = 0; i < HDS_LIMBI; ++i) if (!strcmp(gasita, HDS_TEXTE[i].limba)) snprintf(gLimba, sizeof gLimba, "%s", gasita);
}
static const wchar_t *text(int care)
{
	const wchar_t *en = L"";
	for (size_t i = 0; i < HDS_LIMBI; ++i) {
		if (!strcmp(HDS_TEXTE[i].limba, gLimba) && HDS_TEXTE[i].t[care]) return HDS_TEXTE[i].t[care];
		if (!strcmp(HDS_TEXTE[i].limba, "en")) en = HDS_TEXTE[i].t[care];
	}
	return en;
}
static int dreaptaStanga(void) { return !strcmp(gLimba, "ar"); }
static void spune(int care, UINT fel)
{
	MessageBoxW(NULL, text(care), L"HD Satelit Windows", fel | MB_SETFOREGROUND | (dreaptaStanga() ? MB_RTLREADING | MB_RIGHT : 0));
}

/* the same, with a number in it */
static void spuneCu(int care, DWORD numar)
{
	wchar_t s[700]; _snwprintf(s, 700, text(care), (unsigned long)numar); s[699] = 0;
	MessageBoxW(NULL, s, L"HD Satelit Windows", MB_ICONERROR | MB_SETFOREGROUND | (dreaptaStanga() ? MB_RTLREADING | MB_RIGHT : 0));
}

/* ---- the processes and the windows of one installation (by the folder of their file, never by name) ---- */
static void caleLunga(const char *in, char *out, size_t n)
{
	/* a program started through a drive letter of its own (hdsatelit.c, numaiAscii) is known by the folder behind the letter */
	char dev[3] = { in[0], ':', 0 }, t[MAX_PATH * 2], real[MAX_PATH * 3];
	if (in[0] && in[1] == ':' && QueryDosDeviceA(dev, t, sizeof t) && !strncmp(t, "\\??\\", 4)) { snprintf(real, sizeof real, "%s%s", t + 4, in + 2); in = real; }
	DWORD k = GetLongPathNameA(in, out, (DWORD)n);
	if (!k || k >= n) snprintf(out, n, "%s", in);
	size_t l = strlen(out); while (l > 3 && (out[l-1] == '\\' || out[l-1] == '/')) out[--l] = 0;
}
static int eDin(DWORD pid, const char *dir, char *nume, size_t n)
{
	char p[MAX_PATH * 2], q[MAX_PATH * 2]; DWORD k = sizeof p; int da = 0;
	HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
	if (!h) return 0;
	if (QueryFullProcessImageNameA(h, 0, p, &k)) {
		caleLunga(p, q, sizeof q); size_t l = strlen(dir);
		if (!_strnicmp(q, dir, l) && q[l] == '\\') { da = 1; if (nume) snprintf(nume, n, "%s", strrchr(q, '\\') + 1); }
	}
	CloseHandle(h);
	return da;
}
struct Ferestre { const char *dir; DWORD pid; HWND program, pornire; };   /* pid != 0: only of this process */
static BOOL CALLBACK gasesteFereastra(HWND h, LPARAM l)
{
	struct Ferestre *f = (struct Ferestre *)l; wchar_t c[40]; DWORD p = 0;
	GetWindowThreadProcessId(h, &p);
	if (f->pid && p != f->pid) return TRUE;
	if (!IsWindowVisible(h) || !GetClassNameW(h, c, 40)) return TRUE;
	int prog = !wcscmp(c, L"SDL_app"), porn = !wcscmp(c, CLASA_PORNIRE);
	if ((prog || porn) && (f->pid || eDin(p, f->dir, NULL, 0))) { if (prog) f->program = h; else f->pornire = h; }
	return TRUE;
}
static HWND fereastraProcesului(DWORD pid)
{
	struct Ferestre f = { NULL, pid, NULL, NULL }; EnumWindows(gasesteFereastra, (LPARAM)&f); return f.program;
}
static void inFata(HWND h)
{
	DWORD p = 0; GetWindowThreadProcessId(h, &p); AllowSetForegroundWindow(p);
	if (IsIconic(h)) { ShowWindowAsync(h, SW_RESTORE); for (int i = 0; i < 20 && IsIconic(h); ++i) Sleep(50); }
	/* left on a screen that is no longer connected */
	if (!GetEnvironmentVariableA("HDS_FEREASTRA_POZITIE", NULL, 0) && !IsZoomed(h) && !MonitorFromWindow(h, MONITOR_DEFAULTTONULL)) {
		RECT r, a; GetWindowRect(h, &r); SystemParametersInfoA(SPI_GETWORKAREA, 0, &a, 0);
		int x = a.left + ((a.right - a.left) - (r.right - r.left)) / 2, y = a.top + ((a.bottom - a.top) - (r.bottom - r.top)) / 2;
		SetWindowPos(h, NULL, x < a.left ? a.left : x, y < a.top ? a.top : y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_ASYNCWINDOWPOS);
	}
	if (!SetForegroundWindow(h) || GetForegroundWindow() != h) {   /* Windows can refuse the focus: at least above the others */
		SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_ASYNCWINDOWPOS);
		SetWindowPos(h, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_ASYNCWINDOWPOS);
	}
}

/* ---- closing ---- */
struct Proces { DWORD pid; char nume[64]; };
static int gFaraEditor;   /* HD Satelit Editor, from the same folder, may have unsaved work: only the installer asks it to close (WM_CLOSE), and nobody ends it */
static int eEditorul(const char *nume) { return !_stricmp(nume, "HDSatelitEditor.exe"); }
/* unins000.exe lives in the same folder, and it is the one that asks: ended too, the uninstall took 8 s more and said it had failed */
static int eDezinstalatorul(const char *nume) { return !_strnicmp(nume, "unins", 5); }
static int procesele(const char *dir, struct Proces *l, int max)
{
	int n = 0; PROCESSENTRY32 e; memset(&e, 0, sizeof e); e.dwSize = sizeof e;
	HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
	if (s == INVALID_HANDLE_VALUE) return 0;
	for (BOOL ok = Process32First(s, &e); ok && n < max; ok = Process32Next(s, &e)) {
		if (e.th32ProcessID == GetCurrentProcessId() || !e.th32ProcessID) continue;
		if (eDin(e.th32ProcessID, dir, l[n].nume, sizeof l[n].nume) && !eDezinstalatorul(l[n].nume) && !(gFaraEditor && eEditorul(l[n].nume))) { l[n].pid = e.th32ProcessID; ++n; }
	}
	CloseHandle(s);
	return n;
}
static void opreste(DWORD pid)
{
	HANDLE h = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, pid);
	if (h) { TerminateProcess(h, 1); WaitForSingleObject(h, 5000); CloseHandle(h); }
}
static BOOL CALLBACK cereInchiderea(HWND h, LPARAM l)
{
	struct Ferestre *f = (struct Ferestre *)l; wchar_t c[40]; DWORD p = 0; char n[64];
	if (!IsWindowVisible(h) || GetWindow(h, GW_OWNER) || !GetClassNameW(h, c, 40)) return TRUE;
	GetWindowThreadProcessId(h, &p);
	if (p != GetCurrentProcessId() && eDin(p, f->dir, n, sizeof n) && (!wcscmp(c, L"SDL_app") || !wcscmp(c, CLASA_PORNIRE) || (!gFaraEditor && eEditorul(n))))
		PostMessageW(h, WM_CLOSE, 0, 0);
	return TRUE;
}
/* the program is still starting: it cannot answer to WM_CLOSE yet, and it has nothing to write */
static int abiaPorneste(const char *dir)
{
	char p[MAX_PATH * 2 + 40], b[32] = ""; snprintf(p, sizeof p, "%s\\radacina\\tmp\\hds-desenator", dir);
	FILE *f = fopen(p, "rb"); if (!f) return 0;
	size_t n = fread(b, 1, sizeof b - 1, f); fclose(f); b[n] = 0;
	return b[0] && strncmp(b, "interfata", 9) != 0;
}
/* how many processes of this folder are left (0 = closed) */
static int inchide(const char *dir0)
{
	char dir[MAX_PATH * 2]; caleLunga(dir0, dir, sizeof dir);
	static struct Proces l[256]; int n = procesele(dir, l, 256);
	if (!n) return 0;
	struct Ferestre f = { dir, 0, NULL, NULL }; EnumWindows(cereInchiderea, (LPARAM)&f);
	DWORD t0 = GetTickCount(), faraFereastra = 0, rabdare = abiaPorneste(dir) ? 2000 : 45000;
	while (GetTickCount() - t0 < rabdare) {
		n = procesele(dir, l, 256); if (!n) { Sleep(300); return 0; }
		f.program = f.pornire = NULL; EnumWindows(gasesteFereastra, (LPARAM)&f);
		/* without a window everything is written; what is left is only the clean-up (half a minute in 0.8.2.1) */
		if (!f.program && !f.pornire) { if (!faraFereastra) faraFereastra = GetTickCount(); else if (GetTickCount() - faraFereastra > 6000) break; }
		else faraFereastra = 0;
		Sleep(250);
	}
	for (int tur = 0; tur < 3 && n; ++tur) {
		/* the launchers first: they would take the end of the program for a fall and go back to the version before */
		for (int i = 0; i < n; ++i) if (!_stricmp(l[i].nume, "HDSatelit.exe")) opreste(l[i].pid);
		Sleep(300); n = procesele(dir, l, 256);
		for (int i = 0; i < n; ++i) if (!eEditorul(l[i].nume)) opreste(l[i].pid);
		Sleep(300); n = procesele(dir, l, 256);
		if (n == 1 && eEditorul(l[0].nume)) break;
	}
	return n;
}

/* the second click: 1 = a window is in front, nothing else to do; 0 = the other one has ended and the mutex is ours: start as usual */
static int alDoilea(HANDLE mtx, const char *dir0)
{
	char dir[MAX_PATH * 2]; caleLunga(dir0, dir, sizeof dir);
	for (DWORD t0 = GetTickCount(); ; ) {
		struct Ferestre f = { dir, 0, NULL, NULL }; EnumWindows(gasesteFereastra, (LPARAM)&f);
		HWND h = f.program ? f.program : f.pornire;
		if (h) { inFata(h); return 1; }
		DWORD r = WaitForSingleObject(mtx, 200);
		if (r == WAIT_OBJECT_0 || r == WAIT_ABANDONED) return 0;
		/* it lives without any window; one that does not say how it ends (before 0.8.2.2, back from the menu) is given what the launcher itself gives it */
		char rad[MAX_PATH * 2]; snprintf(rad, sizeof rad, "%s\\radacina", dir);
		if (GetTickCount() - t0 > (spuneIesirea(rad) ? 40000u : 100000u)) { gFaraEditor = 1; inchide(dir); t0 = GetTickCount(); }
	}
}

/* the program is being installed now: its files cannot be used. 1 = the installer is in front; 0 = none, or it has just ended (its last act is to start the program) */
static BOOL CALLBACK gasesteInstalatorul(HWND h, LPARAM l)
{
	wchar_t c[40], t[200];
	if (!IsWindowVisible(h) || !GetClassNameW(h, c, 40) || wcscmp(c, L"TWizardForm") || !GetWindowTextW(h, t, 200) || !wcsstr(t, L"HD Satelit Windows")) return TRUE;
	*(HWND *)l = h;
	return FALSE;
}
static int subInstalator(void)
{
	HWND h = NULL;
	for (int i = 0; i < 32; ++i) {
		HANDLE m = OpenMutexA(SYNCHRONIZE, FALSE, "HDSatelitWindowsInstalator");
		if (!m) return 0;
		CloseHandle(m); Sleep(250);
	}
	EnumWindows(gasesteInstalatorul, (LPARAM)&h);
	if (!h) return 0;
	inFata(GetLastActivePopup(h));
	return 1;
}

/* ---- the window of the start ---- */
static struct { HWND h; HANDLE fir; HBITMAP poza; volatile LONG gata, renunta; DWORD t0; int prima; char bmp[MAX_PATH * 2]; } gP;
static LRESULT CALLBACK procPornire(HWND h, UINT m, WPARAM w, LPARAM l)
{
	switch (m) {
	case WM_ERASEBKGND: return 1;
	case WM_CLOSE: InterlockedExchange(&gP.renunta, 1); DestroyWindow(h); return 0;
	case WM_DESTROY: gP.h = NULL; PostQuitMessage(0); return 0;
	case WM_TIMER: if (gP.gata) DestroyWindow(h); else InvalidateRect(h, NULL, FALSE); return 0;
	case WM_PAINT: {
		PAINTSTRUCT ps; HDC dc = BeginPaint(h, &ps); RECT r; GetClientRect(h, &r);
		HDC m1 = CreateCompatibleDC(dc); HBITMAP b1 = CreateCompatibleBitmap(dc, r.right, r.bottom); HGDIOBJ v1 = SelectObject(m1, b1);
		FillRect(m1, &r, (HBRUSH)GetStockObject(BLACK_BRUSH));
		if (gP.poza) {
			BITMAP bm; GetObjectA(gP.poza, sizeof bm, &bm); HDC m2 = CreateCompatibleDC(dc); HGDIOBJ v2 = SelectObject(m2, gP.poza);
			SetStretchBltMode(m1, HALFTONE); SetBrushOrgEx(m1, 0, 0, NULL); StretchBlt(m1, 0, 0, r.right, r.bottom, m2, 0, 0, bm.bmWidth, bm.bmHeight, SRCCOPY);
			SelectObject(m2, v2); DeleteDC(m2);
		}
		DWORD t = GetTickCount() - gP.t0; int u = r.bottom / 40; if (u < 6) u = 6;
		HFONT fo = CreateFontW(-u * 2, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI"); HGDIOBJ v3 = SelectObject(m1, fo);
		SetBkMode(m1, TRANSPARENT); SetTextColor(m1, RGB(235, 240, 250));
		wchar_t s[600]; _snwprintf(s, 600, L"%ls%ls%ls", text(HDS_T_PORNIRE), t > 6000 && gP.prima ? L"\n" : L"", t > 6000 && gP.prima ? text(HDS_T_PRIMA) : L""); s[599] = 0;
		UINT fel = DT_CENTER | DT_WORDBREAK | DT_NOPREFIX | (dreaptaStanga() ? DT_RTLREADING : 0);
		RECT c = { u * 3, 0, r.right - u * 3, 0 }; DrawTextW(m1, s, -1, &c, fel | DT_CALCRECT); int ih = c.bottom;
		RECT d = { u * 3, r.bottom - ih - u * 4, r.right - u * 3, r.bottom - u * 4 }; DrawTextW(m1, s, -1, &d, fel);
		/* a moving mark: it works, it is not stuck */
		int lat = r.right / 5, x = (int)((t / 6) % (DWORD)(r.right + lat)) - lat; RECT f0 = { 0, r.bottom - u, r.right, r.bottom }, f1 = { x, r.bottom - u, x + lat, r.bottom };
		HBRUSH b0 = CreateSolidBrush(RGB(20, 28, 48)), b2 = CreateSolidBrush(RGB(59, 80, 163)); FillRect(m1, &f0, b0); FillRect(m1, &f1, b2); DeleteObject(b0); DeleteObject(b2);
		SelectObject(m1, v3); DeleteObject(fo);
		BitBlt(dc, 0, 0, r.right, r.bottom, m1, 0, 0, SRCCOPY); SelectObject(m1, v1); DeleteObject(b1); DeleteDC(m1); EndPaint(h, &ps);
		return 0; }
	}
	return DefWindowProcW(h, m, w, l);
}
static DWORD WINAPI firPornire(LPVOID x)
{
	(void)x;
	for (int i = 0; i < 6 && !gP.gata; ++i) Sleep(50);   /* a fast computer needs none */
	if (gP.gata) return 0;
	HINSTANCE hi = GetModuleHandleW(NULL); static int clasa; WNDCLASSW c; memset(&c, 0, sizeof c);
	c.lpfnWndProc = procPornire; c.hInstance = hi; c.lpszClassName = CLASA_PORNIRE; c.hCursor = LoadCursorA(NULL, (LPCSTR)IDC_APPSTARTING); c.hIcon = LoadIconA(hi, MAKEINTRESOURCEA(1));
	if (!clasa) clasa = RegisterClassW(&c) != 0;
	if (!gP.poza) gP.poza = (HBITMAP)LoadImageA(NULL, gP.bmp, IMAGE_BITMAP, 0, 0, LR_LOADFROMFILE | LR_CREATEDIBSECTION);
	RECT a; SystemParametersInfoA(SPI_GETWORKAREA, 0, &a, 0);
	int w = (a.right - a.left) * 2 / 5, h; if (w < 480) w = 480; if (w > 960) w = 960; h = w * 9 / 16;
	DWORD st = WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX; RECT r = { 0, 0, w, h }; AdjustWindowRect(&r, st, FALSE); w = r.right - r.left; h = r.bottom - r.top;
	int px = a.left + (a.right - a.left - w) / 2, py = a.top + (a.bottom - a.top - h) / 2; char poz[40];
	if (GetEnvironmentVariableA("HDS_FEREASTRA_POZITIE", poz, sizeof poz)) sscanf(poz, "%d,%d", &px, &py);
	gP.h = CreateWindowExW(WS_EX_APPWINDOW, CLASA_PORNIRE, L"HD Satelit Windows", st | WS_VISIBLE, px, py, w, h, NULL, NULL, hi, NULL);
	if (!gP.h) return 0;
	SetForegroundWindow(gP.h); SetTimer(gP.h, 1, 50, NULL);
	MSG m; while (GetMessageW(&m, NULL, 0, 0) > 0) { TranslateMessage(&m); DispatchMessageW(&m); }
	return 0;
}
/* what is installed now, against what has already reached its interface once (radacina\pornit.txt): a first start of these files takes longer */
static void semnulConstructiei(const char *dir, const char *ver, char *o, size_t n)
{
	char p[MAX_PATH * 2], b[80] = ""; snprintf(p, sizeof p, "%s\\versiuni\\%s\\usr\\.hds-constructie", dir, ver);
	FILE *f = fopen(p, "rb"); if (f) { if (!fgets(b, sizeof b, f)) b[0] = 0; fclose(f); }
	b[strcspn(b, "\r\n")] = 0; snprintf(o, n, "%s %s", ver, b);
}
static int primaPornire(const char *dir, const char *root, const char *ver)
{
	char p[MAX_PATH * 2], a[256], b[256] = ""; semnulConstructiei(dir, ver, a, sizeof a);
	snprintf(p, sizeof p, "%s\\pornit.txt", root);
	FILE *f = fopen(p, "rb"); if (f) { size_t k = fread(b, 1, sizeof b - 1, f); b[k] = 0; fclose(f); }
	return strcmp(a, b) != 0;
}
static void aPornit(const char *dir, const char *root, const char *ver)
{
	char p[MAX_PATH * 2], a[256]; semnulConstructiei(dir, ver, a, sizeof a); snprintf(p, sizeof p, "%s\\pornit.txt", root);
	FILE *f = fopen(p, "wb"); if (f) { fputs(a, f); fclose(f); }
}
static void arataPornirea(const char *dir, const char *root, const char *ver)
{
	if (gP.fir) return;
	gP.prima = primaPornire(dir, root, ver);
	snprintf(gP.bmp, sizeof gP.bmp, "%s\\versiuni\\%s\\usr\\share\\enigma2\\pornire.bmp", dir, ver);
	gP.gata = gP.renunta = 0; gP.t0 = GetTickCount();
	gP.fir = CreateThread(NULL, 0, firPornire, NULL, 0, NULL);
}
static void ascundePornirea(void)
{
	if (!gP.fir) return;
	InterlockedExchange(&gP.gata, 1); WaitForSingleObject(gP.fir, 3000); CloseHandle(gP.fir); gP.fir = NULL;
}
#endif
