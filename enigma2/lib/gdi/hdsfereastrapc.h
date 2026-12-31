/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Fereastra PC: bara proprie si comenzi separate de telecomanda.
 */
#ifndef HDS_FEREASTRA_PC_H
#define HDS_FEREASTRA_PC_H
#include <string>
#include <fstream>
#include <algorithm>
#ifdef _WIN32
#include <SDL_syswm.h>
#endif

namespace hdsfereastra {
static const int comutaEvent = 0x484453;
static bool intreg = false, bara = false, scaraAsteapta = false;
static int scara = 75;
static Uint32 ultimaCitire = 0;
static std::string limba;

static std::string citeste(const char *cale, const char *cheie)
{
	std::ifstream f(cale);
	std::string linie, prefix = std::string(cheie) + "=";
	while (std::getline(f, linie)) {
		linie.erase(std::remove(linie.begin(), linie.end(), '\r'), linie.end());
		size_t eq = linie.find('=');
		if (eq == std::string::npos) continue;
		std::string k = linie.substr(0, eq);
		while (!k.empty() && k.back() == ' ') k.pop_back();
		if (k != cheie) continue;
		size_t start = linie.find_first_not_of(' ', eq + 1);
		return start == std::string::npos ? "" : linie.substr(start);
	}
	return "";
}

static void incarca()
{
	remove("/tmp/hds-aplicatie-procesare");
	const char *env = getenv("HDS_ECRAN_INTREG");
	std::string stare = citeste("/etc/enigma2/hds-fereastra.ini", "fullscreen");
	if (stare.empty()) stare = citeste("/etc/enigma2/hds-aplicatie.ini", "fullscreen");
	intreg = stare == "1";
	if (citeste("/etc/enigma2/hds-aplicatie.ini", "porneste_fullscreen") == "1") intreg = true;
	if (env && *env) intreg = *env == '1';
	scaraAsteapta = intreg; /* Pornirea direct pe tot ecranul nu are inca o geometrie de fereastra. */
	std::string s = citeste("/etc/enigma2/hds-aplicatie.ini", "scara");
	if (!s.empty()) scara = std::max(40, std::min(150, atoi(s.c_str())));
	limba = citeste("/etc/enigma2/hds-aplicatie.ini", "limba");
	if (limba.empty()) limba = citeste("/etc/enigma2/settings", "config.osd.language");
	if (limba.empty()) limba = "ro_RO";
}

static void salveaza()
{
	const char *tmp = "/etc/enigma2/hds-fereastra.ini.tmp";
	if (FILE *f = fopen(tmp, "wb")) {
		fprintf(f, "fullscreen=%d\n", intreg ? 1 : 0);
		fclose(f);
#ifdef _WIN32
		MoveFileExA(tmp, "/etc/enigma2/hds-fereastra.ini", MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
#else
		rename(tmp, "/etc/enigma2/hds-fereastra.ini");
#endif
	}
}

/* PLO1312A: folosite numai de bara Windows (_WIN32); pe Linux/hdspc raman fara apel, deci fara -Werror=unused-function */
[[maybe_unused]] static void cereComutare()
{
	SDL_Event e; SDL_zero(e); e.type = SDL_USEREVENT; e.user.code = comutaEvent; SDL_PushEvent(&e);
}

[[maybe_unused]] static void setari()
{
	if (FILE *f = fopen("/tmp/hds-aplicatie-deschide", "wb")) { fputs("1\n", f); fclose(f); }
}

#ifdef _WIN32
static HWND hwnd = nullptr;
static WNDPROC vechi = nullptr;
static SDL_Window *fereastra = nullptr;
static HWND baraIntreaga = nullptr;
static bool redeseneaza = true;
static SDL_HitTestResult SDLCALL hitTest(SDL_Window *, const SDL_Point *, void *);
static std::wstring textSetari, textIntreg;
static void texte()
{
	std::ifstream f("/tmp/hds-aplicatie-bara.txt");
	std::string a, b;
	if (!std::getline(f, a) || !std::getline(f, b)) return;
	a.erase(std::remove(a.begin(), a.end(), '\r'), a.end());
	b.erase(std::remove(b.begin(), b.end(), '\r'), b.end());
	auto unicode = [](const std::string &v) {
		int n = MultiByteToWideChar(CP_UTF8, 0, v.c_str(), (int)v.size(), NULL, 0);
		std::wstring w(n, L' ');
		if (n) MultiByteToWideChar(CP_UTF8, 0, v.c_str(), (int)v.size(), &w[0], n);
		return w;
	};
	std::wstring sa = unicode(a), sb = unicode(b);
	if (sa != textSetari || sb != textIntreg) { textSetari = sa; textIntreg = sb; redeseneaza = true; }
}
static int inaltime() { return hwnd ? MulDiv(38, GetDpiForWindow(hwnd), 96) : 38; }
static int butonLatime() { return inaltime() * 5 / 4; }
static int actiuneX(int x, int w)
{
	int b = butonLatime();
	if (x >= w - b) return HTCLOSE;
	if (x >= w - b * 2) return HTMAXBUTTON;
	if (x >= w - b * 3) return HTMINBUTTON;
	if (x >= w - b * 3 - inaltime() * 4) return HTHSCROLL;
	if (x >= w - b * 3 - inaltime() * 8) return HTMENU;
	return HTCAPTION;
}

static void deseneaza(HDC dc, int w)
{
	int h = inaltime(), b = butonLatime();
	RECT r = {0, 0, w, h};
	HBRUSH fond = CreateSolidBrush(RGB(16, 29, 49)); FillRect(dc, &r, fond); DeleteObject(fond);
	RECT accent = {0, h - 2, w, h};
	fond = CreateSolidBrush(RGB(39, 183, 219)); FillRect(dc, &accent, fond); DeleteObject(fond);
	HFONT font = CreateFontW(-h * 42 / 100, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
	HGDIOBJ precedent = SelectObject(dc, font);
	SetBkMode(dc, TRANSPARENT); SetTextColor(dc, RGB(242, 247, 252));
	r = {h / 3, 0, w - b * 3 - h * 8, h};
	DrawTextW(dc, L"HD Satelit Windows", -1, &r, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
	const wchar_t *settings = L"Setări", *fullscreen = L"Ecran întreg";
	if (limba.compare(0, 2, "ro") != 0) { settings = L"Settings"; fullscreen = L"Full screen"; }
	if (!textSetari.empty()) settings = textSetari.c_str();
	if (!textIntreg.empty()) fullscreen = textIntreg.c_str();
	const wchar_t *texte[] = {settings, fullscreen, L"\u2013", IsZoomed(hwnd) ? L"\u2750" : L"\u25a1", L"\u00d7"};
	int stanga[] = {w - b * 3 - h * 8, w - b * 3 - h * 4, w - b * 3, w - b * 2, w - b};
	for (int i = 0; i < 5; ++i) {
		r = {stanga[i], 0, i < 2 ? stanga[i] + h * 4 : stanga[i] + b, h - 2};
		if (i < 2) {
			RECT bg = r; InflateRect(&bg, -3, -5);
			fond = CreateSolidBrush(RGB(28, 57, 78)); FillRect(dc, &bg, fond); DeleteObject(fond);
		}
		if (!i) {
			/* Rotita desenata geometric, inclusiv in fonturile fara simbolul Unicode. */
			int cx = r.left + h / 2, cy = h / 2, radius = h / 7;
			HPEN pen = CreatePen(PS_SOLID, 2, RGB(89, 215, 239));
			HGDIOBJ op = SelectObject(dc, pen), ob = SelectObject(dc, GetStockObject(HOLLOW_BRUSH));
			Ellipse(dc, cx - radius, cy - radius, cx + radius, cy + radius);
			for (int d = -1; d <= 1; d += 2) {
				MoveToEx(dc, cx + d * radius, cy, NULL); LineTo(dc, cx + d * (radius + 4), cy);
				MoveToEx(dc, cx, cy + d * radius, NULL); LineTo(dc, cx, cy + d * (radius + 4));
			}
			SelectObject(dc, op); SelectObject(dc, ob); DeleteObject(pen); r.left += h;
		}
		DrawTextW(dc, texte[i], -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
	}
	SelectObject(dc, precedent); DeleteObject(font);
}

static void picteaza()
{
	if (!hwnd || intreg) return;
	RECT r; GetWindowRect(hwnd, &r);
	HDC dc = GetWindowDC(hwnd); deseneaza(dc, r.right - r.left); ReleaseDC(hwnd, dc);
	redeseneaza = false;
}

static void actiune(int hit)
{
	if (hit == HTMENU) setari();
	else if (hit == HTHSCROLL) cereComutare();
	else if (hit == HTMINBUTTON) SDL_MinimizeWindow(fereastra);
	else if (hit == HTMAXBUTTON) { if (IsZoomed(hwnd)) SDL_RestoreWindow(fereastra); else SDL_MaximizeWindow(fereastra); }
	else if (hit == HTCLOSE) { SDL_Event e; SDL_zero(e); e.type = SDL_QUIT; SDL_PushEvent(&e); }
}

static bool cursorPeBara()
{
	if (!hwnd) return false;
	POINT p; GetCursorPos(&p); ScreenToClient(hwnd, &p);
	RECT r; GetClientRect(hwnd, &r);
	return p.y >= 0 && p.y < inaltime() && p.x >= 0 && p.x < r.right;
}

static LRESULT CALLBACK proceduraBara(HWND win, UINT msg, WPARAM wp, LPARAM lp)
{
	if (msg == WM_PAINT) {
		PAINTSTRUCT paint; HDC dc = BeginPaint(win, &paint);
		RECT r; GetClientRect(win, &r); deseneaza(dc, r.right); EndPaint(win, &paint); return 0;
	}
	if (msg == WM_ERASEBKGND) return 1;
	if (msg == WM_MOUSEMOVE) {
		TRACKMOUSEEVENT t = {}; t.cbSize = sizeof(t); t.dwFlags = TME_LEAVE; t.hwndTrack = win;
		TrackMouseEvent(&t); return 0;
	}
	if (msg == WM_MOUSELEAVE && !cursorPeBara()) { bara = false; ShowWindow(win, SW_HIDE); return 0; }
	if (msg == WM_LBUTTONDOWN) { RECT r; GetClientRect(win, &r); actiune(actiuneX((short)LOWORD(lp), r.right)); return 0; }
	return DefWindowProcW(win, msg, wp, lp);
}

static LRESULT CALLBACK procedura(HWND win, UINT msg, WPARAM wp, LPARAM lp)
{
	if (msg == WM_NCCALCSIZE && !intreg) {
		RECT *r = wp ? &((NCCALCSIZE_PARAMS *)lp)->rgrc[0] : (RECT *)lp;
		r->top += inaltime(); return 0;
	}
	if (msg == WM_NCPAINT || msg == WM_NCACTIVATE) { picteaza(); return msg == WM_NCACTIVATE ? TRUE : 0; }
	if (msg == WM_NCHITTEST && !intreg) {
		RECT r; GetWindowRect(win, &r);
		int x = (short)LOWORD(lp) - r.left, y = (short)HIWORD(lp) - r.top;
		int w = r.right - r.left, h = r.bottom - r.top, edge = std::max(5, inaltime() / 6);
		if (!IsZoomed(win)) {
			if (y < edge) return x < edge ? HTTOPLEFT : x >= w - edge ? HTTOPRIGHT : HTTOP;
			if (y >= h - edge) return x < edge ? HTBOTTOMLEFT : x >= w - edge ? HTBOTTOMRIGHT : HTBOTTOM;
			if (x < edge) return HTLEFT;
			if (x >= w - edge) return HTRIGHT;
		}
		if (y < inaltime()) {
			SDL_Point p = {x, y - inaltime()};
			if (hitTest(fereastra, &p, nullptr) == SDL_HITTEST_DRAGGABLE) return HTCAPTION;
			return actiuneX(x, w);
		}
	}
	if ((msg == WM_NCLBUTTONDOWN || msg == WM_NCLBUTTONDBLCLK) && !intreg) {
		if (wp == HTMENU || wp == HTHSCROLL || wp == HTMINBUTTON || wp == HTMAXBUTTON || wp == HTCLOSE) { actiune((int)wp); return 0; }
		/* Windows face mutarea, Aero Snap si dublu-clicul pe titlu. */
		return DefWindowProcW(win, msg, wp, lp);
	}
	if (msg == WM_NCLBUTTONUP && !intreg && wp != HTCAPTION) return 0;
	if (msg == WM_GETMINMAXINFO) {
		MINMAXINFO *mi = (MINMAXINFO *)lp;
		MONITORINFO info = {}; info.cbSize = sizeof(info);
		GetMonitorInfoW(MonitorFromWindow(win, MONITOR_DEFAULTTONEAREST), &info);
		mi->ptMaxPosition.x = info.rcWork.left - info.rcMonitor.left;
		mi->ptMaxPosition.y = info.rcWork.top - info.rcMonitor.top;
		mi->ptMaxSize.x = info.rcWork.right - info.rcWork.left;
		mi->ptMaxSize.y = info.rcWork.bottom - info.rcWork.top;
		mi->ptMinTrackSize.x = MulDiv(720, GetDpiForWindow(win), 96);
		mi->ptMinTrackSize.y = MulDiv(405, GetDpiForWindow(win), 96) + inaltime();
		return 0;
	}
	if (msg == WM_SYSKEYDOWN && wp == VK_SPACE && !intreg) {
		RECT r; GetWindowRect(win, &r);
		UINT cmd = TrackPopupMenu(GetSystemMenu(win, FALSE), TPM_RETURNCMD | TPM_LEFTALIGN, r.left, r.top + inaltime(), 0, win, NULL);
		if (cmd) PostMessageW(win, WM_SYSCOMMAND, cmd, 0);
		return 0;
	}
	LRESULT ret = CallWindowProcW(vechi, win, msg, wp, lp);
	if (msg == WM_SIZE || msg == WM_DPICHANGED || msg == WM_SETTEXT) { redeseneaza = true; picteaza(); }
	return ret;
}

static SDL_HitTestResult SDLCALL hitTest(SDL_Window *w, const SDL_Point *p, void *)
{
	if (intreg) return SDL_HITTEST_NORMAL;
	int width, height; SDL_GetWindowSize(w, &width, &height);
	if (p->y < 0 && p->x < width - butonLatime() * 3 - inaltime() * 8) return SDL_HITTEST_DRAGGABLE;
	if (!IsZoomed(hwnd)) {
		if (p->x < 5) return p->y >= height - 5 ? SDL_HITTEST_RESIZE_BOTTOMLEFT : SDL_HITTEST_RESIZE_LEFT;
		if (p->x >= width - 5) return p->y >= height - 5 ? SDL_HITTEST_RESIZE_BOTTOMRIGHT : SDL_HITTEST_RESIZE_RIGHT;
		if (p->y >= height - 5) return SDL_HITTEST_RESIZE_BOTTOM;
	}
	return SDL_HITTEST_NORMAL;
}

static void instaleaza(SDL_Window *w)
{
	fereastra = w;
	texte();
	SDL_SysWMinfo info; SDL_VERSION(&info.version);
	if (!SDL_GetWindowWMInfo(w, &info)) return;
	hwnd = info.info.win.window;
	vechi = (WNDPROC)SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)procedura);
	if (!intreg) {
		LONG_PTR style = GetWindowLongPtrW(hwnd, GWL_STYLE);
		SetWindowLongPtrW(hwnd, GWL_STYLE, style | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX);
	}
	SDL_SetWindowHitTest(w, hitTest, nullptr);
	SetWindowPos(hwnd, NULL, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
	picteaza();
}

static void cadruSchimbat()
{
	bara = false; redeseneaza = true;
	if (baraIntreaga) ShowWindow(baraIntreaga, SW_HIDE);
	if (!intreg) {
		LONG_PTR style = GetWindowLongPtrW(hwnd, GWL_STYLE);
		SetWindowLongPtrW(hwnd, GWL_STYLE, style | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX);
	}
	SetWindowPos(hwnd, NULL, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
	picteaza();
}

static bool mouse(const SDL_Event &e)
{
	if (!intreg || !hwnd) return false;
	POINT p; GetCursorPos(&p); ScreenToClient(hwnd, &p);
	bool nou = p.y <= (bara ? inaltime() : 2) && p.y >= 0;
	if (nou != bara) { bara = nou; redeseneaza = true; }
	if (bara && (e.type == SDL_MOUSEBUTTONDOWN || e.type == SDL_MOUSEBUTTONUP)) {
		if (e.type == SDL_MOUSEBUTTONDOWN && e.button.button == SDL_BUTTON_LEFT) { RECT r; GetClientRect(hwnd, &r); actiune(actiuneX(p.x, r.right)); }
		return true;
	}
	return false;
}

static void deseneazaPeste(SDL_Renderer *, int, int)
{
	if (!hwnd) return;
	if (!intreg || !bara) { if (baraIntreaga) ShowWindow(baraIntreaga, SW_HIDE); return; }
	if (!baraIntreaga) {
		WNDCLASSW c = {}; c.lpfnWndProc = proceduraBara; c.hInstance = GetModuleHandleW(NULL); c.lpszClassName = L"HdsBaraEcranIntreg";
		RegisterClassW(&c);
		baraIntreaga = CreateWindowExW(0, c.lpszClassName, L"", WS_CHILD, 0, 0, 1, inaltime(), hwnd, NULL, c.hInstance, NULL);
	}
	/* Control nativ separat: aparitia barei nu schimba niciodata transformarea cadrului SDL sau a mouse-ului. */
	RECT r; GetClientRect(hwnd, &r);
	SetWindowPos(baraIntreaga, HWND_TOP, 0, 0, r.right, inaltime(), SWP_NOACTIVATE | SWP_SHOWWINDOW);
	if (redeseneaza) { InvalidateRect(baraIntreaga, NULL, FALSE); redeseneaza = false; }
}

static void curata()
{
	if (baraIntreaga) DestroyWindow(baraIntreaga);
	baraIntreaga = nullptr;
	if (hwnd && vechi) SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)vechi);
	hwnd = nullptr; vechi = nullptr;
}
#else
static void instaleaza(SDL_Window *) {}
static void cadruSchimbat() { bara = false; }
static bool mouse(const SDL_Event &) { return false; }
static void deseneazaPeste(SDL_Renderer *, int, int) {}
static void curata() {}
static bool cursorPeBara() { return false; }
#endif
}
#endif
