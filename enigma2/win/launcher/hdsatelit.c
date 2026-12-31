/* HD Satelit Windows: lansatorul (scris de noi, 11.12.2026).
 * Programul foloseste cai Linux absolute (/etc, /usr, /tmp, /home/root, /proc). Pe Windows ele se rezolva pe
 * unitatea curenta; lansatorul leaga o litera de unitate libera (DefineDosDevice, fara drepturi de administrator,
 * ca „subst”) la dosarul „radacina” al programului si porneste enigma2.exe cu directorul curent pe ea.
 * Instalat si portabil functioneaza la fel: radacina e langa program (portabil: pe stick, deci setarile,
 * listele, pluginurile si inregistrarile se pastreaza si pe alt calculator).
 * Cod de iesire al enigma2: 3 = repornire interfata, 5 = repornire dupa cadere; alte valori = oprire. */
#include <windows.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <stdlib.h>
#include <errno.h>

/* The launcher speaks UTF-8 with Windows (hdsatelit.manifest, activeCodePage): the folder of a person called Ștefan can be written in it, whatever the language of the computer.
 * A path of 260 signs takes up to three times as many bytes there; the headers of Windows, with their own arrays, are already read. */
#undef MAX_PATH
#define MAX_PATH 780

/* A folder with other letters than the plain ones (C:\Users\Ștefan, C:\Users\Józef): enigma2.exe and the libraries in it get their own folder from Windows in the code page of the
 * computer, and OpenSSL then does not find its parts, or gives Python a name that is not UTF-8: until 0.8.2.1 the program fell at every start there. Such a program is started through a
 * drive letter of its own (WinMain), where the whole path is in plain letters. */
static int numaiAscii(const char *cale)
{
	for (; *cale; ++cale) if ((unsigned char)*cale > 126) return 0;
	return 1;
}

static int pickLetter(char *letter, char *target, size_t n)
{
	char dev[3] = { 0, ':', 0 };
	for (char c = 'Z'; c >= 'H'; --c) {
		dev[0] = c;
		char buf[MAX_PATH];
		if (QueryDosDeviceA(dev, buf, sizeof buf) == 0 && GetLastError() == ERROR_FILE_NOT_FOUND) {
			*letter = c; (void)target; (void)n;
			return 1;
		}
	}
	return 0;
}

/* WIN1112B: o litera ramasa de la o oprire fortata a lansatorului (aceeasi radacina) se elibereaza la pornire */
static void freeStaleLetters(const char *target)
{
	for (char c = 'Z'; c >= 'D'; --c) {
		char dev[3] = { c, ':', 0 };
		char buf[1024];
		if (QueryDosDeviceA(dev, buf, sizeof buf) && _stricmp(buf, target) == 0)
			DefineDosDeviceA(DDD_REMOVE_DEFINITION | DDD_RAW_TARGET_PATH | DDD_EXACT_MATCH_ON_REMOVE, dev, target);
	}
}

/* versiuni/curent.txt, precedent.txt, incercare.txt (vezi python/HdsActualizareWindows.py) */
static int readTxt(const char *dir, const char *name, char *out, size_t n)
{
	char p[MAX_PATH + 40]; snprintf(p, sizeof p, "%s\\versiuni\\%s", dir, name);
	FILE *f = fopen(p, "r"); out[0] = 0;
	if (!f) return 0;
	if (fgets(out, (int)n, f)) { size_t l = strlen(out); while (l && (out[l-1] == '\n' || out[l-1] == '\r' || out[l-1] == ' ')) out[--l] = 0; }
	fclose(f);
	return out[0] != 0;
}
static void writeTxt(const char *dir, const char *name, const char *text)
{
	char p[MAX_PATH + 40]; snprintf(p, sizeof p, "%s\\versiuni\\%s", dir, name);
	if (!text || !*text) { DeleteFileA(p); return; }
	FILE *f = fopen(p, "w"); if (f) { fputs(text, f); fclose(f); }
}
/* WIN1112H: CAUZA „ecran gol dupa instalare”: instalatorul (Inno Setup 6.7, „RedirectionGuard” in modul impus) porneste programul la final, iar procesele
 * copil mostenesc regula: Windows refuza sa traverseze o jonctiune creata de un utilizator obisnuit (eroarea 448, „untrusted mount point”). Jonctiunea
 * radacina\usr -> versiuni\<v>\usr nu se mai putea citi: fara fonturi, fara pal.png, fara encoding.conf. Programul pornit din scurtatura (Explorer) mergea.
 * Reparatia: cand jonctiunea nu e de incredere, radacina\usr devine un dosar adevarat cu legaturi dure (CreateHardLink; copie daca nu se poate) catre
 * fisierele versiunii; semnul .hds-usr-versiune spune ce versiune oglindeste. */
static void jurnal(const char *fmt, ...);
static int stergeArbore(const char *d)
{
	char pat[MAX_PATH + 8]; snprintf(pat, sizeof pat, "%s\\*", d);
	WIN32_FIND_DATAA fd; HANDLE h = FindFirstFileA(pat, &fd);
	if (h == INVALID_HANDLE_VALUE) return 0;
	do {
		if (!strcmp(fd.cFileName, ".") || !strcmp(fd.cFileName, "..")) continue;
		char q[MAX_PATH + 8]; snprintf(q, sizeof q, "%s\\%s", d, fd.cFileName);
		if (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) { if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) RemoveDirectoryA(q); else DeleteFileA(q); }
		else if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) { stergeArbore(q); RemoveDirectoryA(q); }
		else { SetFileAttributesA(q, FILE_ATTRIBUTE_NORMAL); DeleteFileA(q); }
	} while (FindNextFileA(h, &fd));
	FindClose(h);
	return 1;
}
static void legaturiDure(const char *src, const char *dst, int *n, int *copii)
{
	char pat[MAX_PATH + 8]; snprintf(pat, sizeof pat, "%s\\*", src);
	WIN32_FIND_DATAA fd; HANDLE h = FindFirstFileA(pat, &fd);
	if (h == INVALID_HANDLE_VALUE) return;
	CreateDirectoryA(dst, NULL);
	do {
		if (!strcmp(fd.cFileName, ".") || !strcmp(fd.cFileName, "..")) continue;
		char s2[MAX_PATH + 8], d2[MAX_PATH + 8];
		snprintf(s2, sizeof s2, "%s\\%s", src, fd.cFileName); snprintf(d2, sizeof d2, "%s\\%s", dst, fd.cFileName);
		if (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
		if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) legaturiDure(s2, d2, n, copii);
		else if (CreateHardLinkA(d2, s2, NULL)) ++*n;
		else if (CopyFileA(s2, d2, FALSE)) ++*copii;
	} while (FindNextFileA(h, &fd));
	FindClose(h);
}
/* alege dosarul programului: versiuni\<curent> daca exista, altfel dosarul lansatorului; leaga radacina\usr de el (jonctiune NTFS, fara drepturi de administrator; daca Windows
 * nu o primeste (eroarea 448), dosar cu legaturi dure) */
static void chooseProgram(const char *dir, const char *root, char letter, char *prog, size_t n)
{
	char ver[128], exe[MAX_PATH + 160];
	snprintf(prog, n, "%s", dir);
	if (!readTxt(dir, "curent.txt", ver, sizeof ver)) return;
	snprintf(exe, sizeof exe, "%s\\versiuni\\%s\\bin\\enigma2.exe", dir, ver);
	if (GetFileAttributesA(exe) == INVALID_FILE_ATTRIBUTES) return;
	snprintf(prog, n, "%s\\versiuni\\%s", dir, ver);
	char usrLink[MAX_PATH + 8], usrDest[MAX_PATH + 200], cmd[2 * MAX_PATH + 300], semn[MAX_PATH + 40], test[MAX_PATH + 40];
	snprintf(usrLink, sizeof usrLink, "%s\\usr", root);
	snprintf(usrDest, sizeof usrDest, "%s\\usr", prog);
	snprintf(semn, sizeof semn, "%s\\.hds-usr-versiune", usrLink);
	/* Same-version installers may introduce new files. Refresh the mirror by payload identity. */
	char ident[128], identPath[MAX_PATH + 200];
	snprintf(ident, sizeof ident, "%s", ver);
	snprintf(identPath, sizeof identPath, "%s\\.hds-constructie", usrDest);
	FILE *build = fopen(identPath, "rb");
	if (build) {
		char value[128];
		if (fgets(value, sizeof value, build)) {
			size_t k = strlen(value);
			while (k && (value[k-1] == '\n' || value[k-1] == '\r')) value[--k] = 0;
			if (k) snprintf(ident, sizeof ident, "%s", value);
		}
		fclose(build);
	}
	if (GetFileAttributesA(usrDest) == INVALID_FILE_ATTRIBUTES) return;
	DWORD a = GetFileAttributesA(usrLink);
	if (a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_REPARSE_POINT) && (a & FILE_ATTRIBUTE_DIRECTORY)) {
		/* dosar adevarat: al nostru (are semn) = oglinda cu legaturi dure; altfel nu se atinge */
		char v0[128];
		if (GetFileAttributesA(semn) == INVALID_FILE_ATTRIBUTES) return;
		FILE *f = fopen(semn, "rb"); v0[0] = 0; if (f) { size_t k = fread(v0, 1, sizeof v0 - 1, f); v0[k] = 0; fclose(f); }
		if (!strcmp(v0, ident)) return;
		jurnal("oglinda radacina\\usr e de versiunea '%s', acum '%s': se reface", v0, ident);
		stergeArbore(usrLink); RemoveDirectoryA(usrLink);
	} else if (a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_REPARSE_POINT)) RemoveDirectoryA(usrLink); /* jonctiunea veche */
	snprintf(cmd, sizeof cmd, "cmd.exe /d /c mklink /J \"%s\" \"%s\" >nul", usrLink, usrDest);
	STARTUPINFOA si; PROCESS_INFORMATION pi; memset(&si, 0, sizeof si); si.cb = sizeof si; si.dwFlags = STARTF_USESHOWWINDOW; si.wShowWindow = SW_HIDE;
	if (CreateProcessA(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) { WaitForSingleObject(pi.hProcess, 15000); CloseHandle(pi.hProcess); CloseHandle(pi.hThread); }
	/* se poate trece prin jonctiune? */
	/* proba se face exact pe calea pe care o foloseste programul (litera unitatii virtuale), cu o enumerare adevarata: GetFileAttributes pe dosarul jonctiunii poate reusi, iar fisierele dinauntru sa nu se deschida */
	snprintf(test, sizeof test, "%c:\\usr\\share\\enigma2\\*", letter);
	WIN32_FIND_DATAA fdt; HANDLE ht = FindFirstFileA(test, &fdt);
	if (ht != INVALID_HANDLE_VALUE) FindClose(ht);
	FILE *ft = NULL;
	if (ht != INVALID_HANDLE_VALUE) { snprintf(test, sizeof test, "%c:/usr/share/enigma2/encoding.conf", letter); ft = fopen(test, "rb"); if (ft) fclose(ft); }
	if (ht == INVALID_HANDLE_VALUE || !ft) {
		DWORD e = GetLastError();
		jurnal("jonctiunea radacina\\usr nu se poate traversa (eroarea %lu%s): se face oglinda cu legaturi dure", (unsigned long)e, e == 448 ? ", untrusted mount point" : "");
		RemoveDirectoryA(usrLink);
		int dure = 0, copii = 0;
		legaturiDure(usrDest, usrLink, &dure, &copii);
		FILE *f = fopen(semn, "wb"); if (f) { fputs(ident, f); fclose(f); }
		jurnal("oglinda: %d legaturi dure, %d copii", dure, copii);
	}
}

/* WIN1112C: cate placi BDA (tunere DVB) are calculatorul: hdsbda.dll se incarca numai aici, doar ca sa numere */
static int bdaCount(const char *prog)
{
	char p[MAX_PATH + 40]; snprintf(p, sizeof p, "%s\\bin\\hdsbda.dll", prog);
	HMODULE m = LoadLibraryA(p);
	if (!m) return 0;
	typedef int (*EnumFn)(char *, int);
	EnumFn f = (EnumFn)GetProcAddress(m, "hdsbda_enumera");
	int n = f ? f(NULL, 0) : 0;
	FreeLibrary(m);
	return n;
}

/* serverul HDS-TR local pentru placile BDA (python\\pythonw.exe + python/HdsTunerLocal.py din radacina\\usr): pornit ascuns, in jobul programului; se asteapta
 * semnul „gata” (radacina\\tmp\\hdstunerlocal.ok) pana la 10 s. Intoarce 1 daca serverul merge si variabilele HDS_TUNER* sunt puse. */
static int startTunerLocal(const char *prog, const char *root, char letter, HANDLE job)
{
	char py[MAX_PATH + 40], srv[MAX_PATH + 40], ok[MAX_PATH + 40], val[MAX_PATH + 80];
	snprintf(py, sizeof py, "%s\\python\\pythonw.exe", prog);
	snprintf(srv, sizeof srv, "%s\\tuner\\pc\\bda\\server_local.py", prog);
	if (GetFileAttributesA(py) == INVALID_FILE_ATTRIBUTES || GetFileAttributesA(srv) == INVALID_FILE_ATTRIBUTES) return 0;
	char forced[8]; int fortat = GetEnvironmentVariableA("HDS_TUNER_LOCAL", forced, sizeof forced) && forced[0] == '1';
	if (GetEnvironmentVariableA("HDS_TUNER", NULL, 0)) return 0;   /* tuner din retea ales de om: nu se atinge */
	if (!fortat && bdaCount(prog) <= 0) return 0;
	SetEnvironmentVariableA("HDS_RADACINA", root);
	snprintf(val, sizeof val, "%s\\tuner", prog); SetEnvironmentVariableA("HDS_TUNER_DIR", val);
	snprintf(ok, sizeof ok, "%s\\tmp\\hdstunerlocal.ok", root); DeleteFileA(ok);
	char linie[MAX_PATH * 2 + 80]; snprintf(linie, sizeof linie, "\"%s\" -u \"%s\\python\\HdsTunerLocal.py\"", py, prog);
	{ char h[MAX_PATH + 40]; snprintf(h, sizeof h, "%s\\usr\\lib\\enigma2\\python\\HdsTunerLocal.py", root); if (GetFileAttributesA(h) != INVALID_FILE_ATTRIBUTES) snprintf(linie, sizeof linie, "\"%s\" -u \"%s\"", py, h); }
	STARTUPINFOA si; PROCESS_INFORMATION pi; memset(&si, 0, sizeof si); si.cb = sizeof si; si.dwFlags = STARTF_USESHOWWINDOW; si.wShowWindow = SW_HIDE;
	if (!CreateProcessA(py, linie, NULL, NULL, FALSE, CREATE_SUSPENDED | CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) return 0;
	if (job) AssignProcessToJobObject(job, pi.hProcess);
	ResumeThread(pi.hThread);
	CloseHandle(pi.hThread);
	for (int i = 0; i < 100; i++) {
		if (GetFileAttributesA(ok) != INVALID_FILE_ATTRIBUTES) {
			SetEnvironmentVariableA("HDS_TUNER", "127.0.0.1:39816");
			snprintf(val, sizeof val, "%c:/etc/enigma2/hdstunerlocal-cheie.json", letter); SetEnvironmentVariableA("HDS_TUNER_CHEIE_FISIER", val);
			CloseHandle(pi.hProcess);
			return 1;
		}
		DWORD ec; if (GetExitCodeProcess(pi.hProcess, &ec) && ec != STILL_ACTIVE) break;
		Sleep(100);
	}
	TerminateProcess(pi.hProcess, 1); CloseHandle(pi.hProcess);
	return 0;
}

/* WIN1112G: datele programului (setari, liste de canale, jurnale, inregistrari) stau in <program>\radacina cand dosarul programului se poate scrie (instalare
 * pentru utilizatorul curent, portabil), iar cand nu se poate (instalare pentru toti, in Program Files) in %LOCALAPPDATA%\HD Satelit Windows\radacina; la prima
 * pornire acolo se copiaza sablonul din <program>\radacina (setarile curate si listele de canale). Nimic nu se scrie in dosarul de instalare. */
static int seScrieIn(const char *d)
{
	char f[MAX_PATH + 40]; snprintf(f, sizeof f, "%s\\.proba-scriere-%lu", d, (unsigned long)GetCurrentProcessId());
	HANDLE h = CreateFileA(f, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE, NULL);
	if (h == INVALID_HANDLE_VALUE) return 0;
	CloseHandle(h); return 1;
}
/* copiaza recursiv sablonul (fara legaturi/jonctiuni; un fisier care nu se poate copia nu opreste restul) */
static void copiazaArbore(const char *src, const char *dst)
{
	char pat[MAX_PATH + 8]; snprintf(pat, sizeof pat, "%s\\*", src);
	WIN32_FIND_DATAA fd; HANDLE h = FindFirstFileA(pat, &fd);
	if (h == INVALID_HANDLE_VALUE) return;
	CreateDirectoryA(dst, NULL);
	do {
		if (!strcmp(fd.cFileName, ".") || !strcmp(fd.cFileName, "..")) continue;
		if (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
		char s2[MAX_PATH + 8], d2[MAX_PATH + 8];
		snprintf(s2, sizeof s2, "%s\\%s", src, fd.cFileName); snprintf(d2, sizeof d2, "%s\\%s", dst, fd.cFileName);
		if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) copiazaArbore(s2, d2);
		else CopyFileA(s2, d2, TRUE);
	} while (FindNextFileA(h, &fd));
	FindClose(h);
}
static void alegeRadacina(const char *dir, char *root, size_t n)
{
	char r0[MAX_PATH]; snprintf(r0, sizeof r0, "%s\\radacina", dir);
	CreateDirectoryA(r0, NULL);
	if (seScrieIn(r0)) { snprintf(root, n, "%s", r0); return; }
	char la[MAX_PATH]; DWORD k = GetEnvironmentVariableA("LOCALAPPDATA", la, sizeof la);
	if (!k || k >= sizeof la) { snprintf(root, n, "%s", r0); return; }
	char b[MAX_PATH + 40];
	snprintf(b, sizeof b, "%s\\HD Satelit Windows", la); CreateDirectoryA(b, NULL);
	snprintf(root, n, "%s\\HD Satelit Windows\\radacina", la); CreateDirectoryA(root, NULL);
	char sem[MAX_PATH + 40]; snprintf(sem, sizeof sem, "%s\\etc\\enigma2\\settings", root);
	if (GetFileAttributesA(sem) == INVALID_FILE_ATTRIBUTES) copiazaArbore(r0, root);   /* prima pornire: setarile curate, listele de canale, dosarele de baza */
	/* dosarele de care are nevoie programul, si daca sablonul nu le avea */
	static const char *dos[] = { "tmp", "var", "var\\lib", "var\\lib\\opkg", "var\\lib\\opkg\\info", "var\\cache", "proc", "proc\\bus", "sys", "sys\\class", "sys\\class\\net", "media", "media\\hdd", "media\\hdd\\movie", "home", "home\\root", "home\\root\\logs", "dev", "dev\\dvb", "dev\\dvb\\adapter0", "etc", "etc\\enigma2" };
	for (size_t q = 0; q < sizeof dos / sizeof *dos; ++q) { char dd[MAX_PATH + 40]; snprintf(dd, sizeof dd, "%s\\%s", root, dos[q]); CreateDirectoryA(dd, NULL); }
}

/* WIN1112H: jurnalul lansatorului (radacina\\home\\root\\logs\\lansator.log): ce a vazut la pornire (litera, jonctiunea, citirea unui fisier prin litera), ca sa se vada de ce nu porneste programul pe un calculator */
static char gLog[MAX_PATH + 80];
static void jurnal(const char *fmt, ...)
{
	va_list ap; va_start(ap, fmt);
	FILE *f = fopen(gLog, "ab");
	if (f) { SYSTEMTIME t; GetLocalTime(&t); fprintf(f, "%02d:%02d:%02d.%03d ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds); vfprintf(f, fmt, ap); fputc(10, f); fclose(f); }
	va_end(ap);
}
static void sonda(char letter, const char *root, const char *prog)
{
	char p[MAX_PATH + 80], q[MAX_PATH + 80], dd[MAX_PATH + 40]; DWORD a;
	snprintf(p, sizeof p, "%c:/usr/share/enigma2/encoding.conf", letter);
	FILE *f = fopen(p, "rb"); int e = errno; jurnal("sonda fopen %s -> %s (errno %d, GetLastError %lu)", p, f ? "ok" : "ESEC", f ? 0 : e, GetLastError()); if (f) fclose(f);
	snprintf(q, sizeof q, "%s\\usr\\share\\enigma2\\encoding.conf", prog);
	f = fopen(q, "rb"); e = errno; jurnal("sonda fopen %s -> %s (errno %d)", q, f ? "ok" : "ESEC", f ? 0 : e); if (f) fclose(f);
	snprintf(q, sizeof q, "%s\\usr", root); a = GetFileAttributesA(q);
	jurnal("radacina\\usr atribute 0x%lx", (unsigned long)a);
	snprintf(dd, sizeof dd, "%c:", letter);
	if (QueryDosDeviceA(dd, q, sizeof q)) jurnal("QueryDosDevice %s = %s", dd, q); else jurnal("QueryDosDevice %s esec %lu", dd, GetLastError());
	snprintf(q, sizeof q, "%c:\\usr\\share\\enigma2\\encoding.conf", letter); a = GetFileAttributesA(q);
	jurnal("GetFileAttributes %s = 0x%lx (err %lu)", q, (unsigned long)a, a == INVALID_FILE_ATTRIBUTES ? GetLastError() : 0);
}

/* WIN1112H: sigla HD Satelit pe fereastra programului (bara de titlu, bara de activitati, Alt+Tab): fereastra apartine lui enigma2.exe, deci iconita din resursa
 * lansatorului (hdsatelit.ico, litera „HD” din sigla) se pune cu WM_SETICON si pe clasa ferestrei, de la aparitia ferestrei si cat timp ruleaza (SDL o poate recrea) */
static DWORD gPidFereastra;
static BOOL CALLBACK puneIconita(HWND h, LPARAM l)
{
	DWORD p = 0; GetWindowThreadProcessId(h, &p);
	if (p != gPidFereastra || !IsWindowVisible(h) || GetWindow(h, GW_OWNER)) return TRUE;
	HICON mare = (HICON)(UINT_PTR)l;
	if ((HICON)SendMessageA(h, WM_GETICON, ICON_BIG, 0) != mare) {
		HINSTANCE hi = GetModuleHandleA(NULL);
		HICON mic = (HICON)LoadImageA(hi, MAKEINTRESOURCEA(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), 0);
		SendMessageA(h, WM_SETICON, ICON_BIG, (LPARAM)mare);
		if (mic) SendMessageA(h, WM_SETICON, ICON_SMALL, (LPARAM)mic);
		SetClassLongPtrA(h, GCLP_HICON, (LONG_PTR)mare);
	}
	return TRUE;
}
static DWORD WINAPI firIconita(LPVOID x)
{
	(void)x;
	HINSTANCE hi = GetModuleHandleA(NULL);
	HICON mare = (HICON)LoadImageA(hi, MAKEINTRESOURCEA(1), IMAGE_ICON, GetSystemMetrics(SM_CXICON), GetSystemMetrics(SM_CYICON), 0);
	if (!mare) return 0;
	for (;;) { EnumWindows(puneIconita, (LPARAM)(UINT_PTR)mare); Sleep(1500); }
}

/* PUB2112A 23.12.2026: the program must come up on any graphics card. lib/gdi/sdl.cpp picks the renderer (Direct3D 11, Direct3D 9, software) and says in
 * radacina\tmp\hds-desenator how far it got: "incerc X" (making it), "merge X" (made, no interface yet), "esec X" (failed later), "interfata X" (the
 * interface is on the screen). A driver that crashes takes the whole program with it, so what did not reach the interface is started again from here,
 * without a word to the user, with the renderers to avoid in HDS_DESENATOR_FARA ("tot" = only software, the last one). What was avoided is remembered
 * for that day and that version (radacina\desenator.txt): tomorrow the card gets its chance again. SDL_RENDER_DRIVER set by the user is tried first. */
static char gFara[160];      /* the renderers to avoid now */
static int gReluari;         /* starts in a row that never reached the interface, for no visible fault of the renderer */
static int citesteDesenator(const char *root, char *stare, char *nume)   /* both 24 bytes; 0 = nothing (or a half written line) */
{
	char p[MAX_PATH + 40], b[64]; snprintf(p, sizeof p, "%s\\tmp\\hds-desenator", root);
	stare[0] = nume[0] = 0;
	FILE *f = fopen(p, "rb"); if (!f) return 0;
	size_t n = fread(b, 1, sizeof b - 1, f); fclose(f); b[n] = 0;
	return strchr(b, '\n') && sscanf(b, "%23s %23s", stare, nume) == 2;
}
static void ziSiVersiune(const char *prog, char *o, size_t n)
{
	SYSTEMTIME t; GetLocalTime(&t); const char *v = strrchr(prog, '\\');
	snprintf(o, n, "%04d%02d%02d %s", t.wYear, t.wMonth, t.wDay, v ? v + 1 : prog);
}
static void pregatesteDesenator(const char *root, const char *prog)
{
	static int citit;
	char p[MAX_PATH + 40], azi[128], b[320] = ""; snprintf(p, sizeof p, "%s\\tmp\\hds-desenator", root); DeleteFileA(p);
	if (!citit) {
		citit = 1; ziSiVersiune(prog, azi, sizeof azi);
		snprintf(p, sizeof p, "%s\\desenator.txt", root);
		FILE *f = fopen(p, "r"); if (f) { if (!fgets(b, sizeof b, f)) b[0] = 0; fclose(f); }
		b[strcspn(b, "\r\n")] = 0;
		if (!strncmp(b, azi, strlen(azi)) && b[strlen(azi)] == ' ') {
			snprintf(gFara, sizeof gFara, "%s", b + strlen(azi) + 1);
			jurnal("desenator: azi ocolesc: %s", gFara);
		}
	}
	SetEnvironmentVariableA("HDS_DESENATOR_FARA", gFara[0] ? gFara : NULL);
}
static void aparutDesenator(const char *root, const char *prog, const char *nume, DWORD ms)
{
	char p[MAX_PATH + 40], b[128]; snprintf(p, sizeof p, "%s\\desenator.txt", root);
	jurnal("desenator: interfata a aparut cu %s dupa %lu ms%s%s", nume, ms, gFara[0] ? ", ocolit: " : "", gFara);
	gReluari = 0;
	if (!gFara[0]) { DeleteFileA(p); return; }
	ziSiVersiune(prog, b, sizeof b);
	FILE *f = fopen(p, "w"); if (f) { fprintf(f, "%s %s\n", b, gFara); fclose(f); }
}
static int ocolit(const char *nume)
{
	size_t n = strlen(nume);
	for (const char *q = gFara; (q = strstr(q, nume)); q += n) if ((q == gFara || q[-1] == ' ') && (!q[n] || q[n] == ' ')) return 1;
	return 0;
}
/* the program ended before the interface: 1 = start it again (gFara says without what), 0 = nothing left to try */
static int altDesenator(const char *root, DWORD code)
{
	char stare[24], nume[24]; int stiu = citesteDesenator(root, stare, nume);
	jurnal("desenator: iesire 0x%lx inainte de interfata (%s %s), ocolit: %s", code, stiu ? stare : "fara stare", nume, gFara[0] ? gFara : "-");
	if (!strcmp(gFara, "tot")) { gFara[0] = 0; gReluari = 0; return 0; }
	int desenatorul = stiu && (!strcmp(stare, "incerc") || !strcmp(stare, "esec"));
	if (!desenatorul && (code == 1 || code == 2)) return 0;   /* the program was asked to close */
	if (desenatorul && strcmp(nume, "software") && !ocolit(nume) && strlen(gFara) + strlen(nume) + 2 < sizeof gFara) {
		if (gFara[0]) strcat(gFara, " ");
		strcat(gFara, nume);
		return 1;
	}
	/* a renderer was made and the program still ended: 3 and 5 are also the program asking to be started again, so once more as it was */
	if (stiu && (code == 3 || code == 5) && !gReluari++) return 1;
	strcpy(gFara, "tot");
	return 1;
}

/* the version in use writes how it ends (from 0.8.2.2 on). One before it, back from the menu, does not: it needs half a minute and more after its window, and its code comes only at the end */
static int spuneIesirea(const char *root)
{
	char p[MAX_PATH + 40]; snprintf(p, sizeof p, "%s\\tmp\\hds-iesire", root);
	return GetFileAttributesA(p) != INVALID_FILE_ATTRIBUTES;
}
#include "fereastra.h"

/* the code of an exit that did not reach its end by itself: what the program wrote when it began to close (win/python/HdsIesirePC.py, "cod=3": it asked to be started again) */
static DWORD codulIesirii(const char *root)
{
	char p[MAX_PATH + 40], b[512]; snprintf(p, sizeof p, "%s\\tmp\\hds-iesire", root);
	FILE *f = fopen(p, "rb"); if (!f) return 0;
	size_t n = fread(b, 1, sizeof b - 1, f); fclose(f); b[n] = 0;
	const char *q = strstr(b, "cod="); int c = q ? atoi(q + 4) : 0;
	return c > 0 && c < 256 ? (DWORD)c : 0;
}

int WINAPI WinMain(HINSTANCE hi, HINSTANCE hp, LPSTR cmd, int show)
{
	char exe[MAX_PATH], dir[MAX_PATH], root[MAX_PATH], enigma[MAX_PATH];
	(void)hi; (void)hp; (void)show;
	SetProcessDPIAware();   /* the window of the start and the messages are sharp at 125-200 % too; the program has its own setting */
	/* WIN1112D: nicio fereastra de eroare Windows (DLL negasit, GPF, fisier) nici la noi, nici la procesele copil (mostenit): eroarea ajunge numai in jurnal */
	SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
	/* WIN1112E: raportarea Windows (WER) fara fereastra, numai pentru acest proces (nimic scris in registru): WerSetFlags(WER_FAULT_REPORTING_NO_UI) */
	{ HMODULE w = LoadLibraryA("wer.dll"); if (w) { FARPROC f = GetProcAddress(w, "WerSetFlags"); if (f) ((HRESULT (WINAPI *)(DWORD))f)(0x20); } }
	GetModuleFileNameA(NULL, exe, sizeof exe);
	strcpy(dir, exe);
	char *sl = strrchr(dir, '\\'); if (sl) *sl = 0;
	/* for the installer and the uninstaller: close the program of this folder (or of the one written after it), then say how many of its processes are left */
	const char *inc = cmd ? strstr(cmd, "--inchide") : NULL;
	if (inc) {
		char d[MAX_PATH]; const char *q = inc + strlen("--inchide"); while (*q == ' ' || *q == '"') ++q;
		snprintf(d, sizeof d, "%s", *q ? q : dir); size_t l = strlen(d); while (l && (d[l-1] == '"' || d[l-1] == ' ' || d[l-1] == '\\')) d[--l] = 0;
		return inchide(l ? d : dir);
	}
	if (subInstalator()) return 0;
	/* radacina: <program>\radacina (portabil: creata langa program) */
	alegeRadacina(dir, root, sizeof root);
	/* o singura copie pe radacina: numele mutex-ului vine din calea radacinii */
	char mname[MAX_PATH + 32] = "Local\\HDSatelit-";
	{ size_t o = strlen(mname); for (const char *q = root; *q && o < sizeof mname - 2; ++q) mname[o++] = (*q == '\\' || *q == ':' ) ? '_' : *q; mname[o] = 0; }
	HANDLE mtx = CreateMutexA(NULL, TRUE, mname);
	int alDoileaClic = mtx && GetLastError() == ERROR_ALREADY_EXISTS;
	if (alDoileaClic && alDoilea(mtx, dir)) return 0;
	alegeLimba(root);
	{
		char t0[MAX_PATH + 8]; snprintf(t0, sizeof t0, "\\??\\%s", root);
		freeStaleLetters(t0);
	}
	char letter = 0;
	if (!pickLetter(&letter, NULL, 0)) { spune(HDS_T_LITERA, MB_ICONERROR); return 2; }
	char dev[3] = { letter, ':', 0 };
	char target[MAX_PATH + 8];
	snprintf(target, sizeof target, "\\??\\%s", root);
	if (!DefineDosDeviceA(DDD_RAW_TARGET_PATH, dev, target)) {
		spune(HDS_T_UNITATEA, MB_ICONERROR);
		return 2;
	}
	/* a second letter, for the program itself, only when its folder has other letters than the plain ones (numaiAscii) */
	char letterP = 0, devP[3] = { 0, ':', 0 }, targetP[MAX_PATH + 8]; snprintf(targetP, sizeof targetP, "\\??\\%s", dir);
	if (!numaiAscii(dir)) {
		freeStaleLetters(targetP);
		if (pickLetter(&letterP, NULL, 0)) { devP[0] = letterP; if (!DefineDosDeviceA(DDD_RAW_TARGET_PATH, devP, targetP)) letterP = 0; }
		if (!letterP) {   /* only one letter was free: from its own path the program would fall over without a word, so the person is told which letters are needed */
			DefineDosDeviceA(DDD_REMOVE_DEFINITION | DDD_RAW_TARGET_PATH, dev, target);
			spune(HDS_T_LITERA, MB_ICONERROR); return 2;
		}
	}
	char drive[8]; snprintf(drive, sizeof drive, "%c:", letter);
	char val[MAX_PATH + 16];
	snprintf(val, sizeof val, "%c:/usr", letter);  SetEnvironmentVariableA("prefix", val);
	snprintf(val, sizeof val, "%c:/etc", letter);  SetEnvironmentVariableA("sysconfdir", val);
	snprintf(val, sizeof val, "%c:/var", letter);  SetEnvironmentVariableA("localstatedir", val);
	SetEnvironmentVariableA("HDS_PROGRAM", dir);
	SetEnvironmentVariableA("HDS_RADACINA", root);
	snprintf(val, sizeof val, "%c:/usr/lib/enigma2/python", letter); SetEnvironmentVariableA("PYTHONPATH", val);
	SetEnvironmentVariableA("PYTHONUNBUFFERED", "1");
	SetEnvironmentVariableA("MSYSTEM", NULL);   /* set on a computer with MSYS2 or Git Bash, it turns the separator of paths of our Python into / : an extension just installed was called incomplete */
	{ char pc[MAX_PATH + 40]; snprintf(pc, sizeof pc, "%s\\var\\cache\\pyc", root); SetEnvironmentVariableA("PYTHONPYCACHEPREFIX", pc); }   /* WIN1112G: cache-ul .pyc in date, nu in dosarul de instalare */
	SetEnvironmentVariableA("HDS_PC", "1");   /* programul de birou: ecranul PC-ului hotaraste rezolutia (HdsRezolutieTv.pePC, HdsYouTube.pePC), nu memoria unei placi de decodor */
	/* The player uses playbin2, whose track-selection API needs the legacy adaptive demuxers. */
	/* GStreamer: decodarea pe placa video numai prin D3D11VA (cu trecere singura pe software, avdec); celelalte cai (D3D12, CUDA, Vulkan) dau cadre pe care sink-ul nu le primeste */
	if (!GetEnvironmentVariableA("GST_PLUGIN_FEATURE_RANK", NULL, 0))
		SetEnvironmentVariableA("GST_PLUGIN_FEATURE_RANK", "dashdemux2:NONE,hlsdemux2:NONE,mssdemux2:NONE,d3d12h264dec:NONE,d3d12h265dec:NONE,d3d12mpeg2dec:NONE,d3d12vp9dec:NONE,d3d12av1dec:NONE,nvav1dec:NONE,nvh264dec:NONE,nvh265dec:NONE,nvmpeg2videodec:NONE,nvmpeg4videodec:NONE,nvmpegvideodec:NONE,nvvp8dec:NONE,nvvp9dec:NONE,vulkanav1dec:NONE,vulkanh264dec:NONE,vulkanh265dec:NONE,vulkanvp9dec:NONE");
	snprintf(val, sizeof val, "%c:/usr/share/enigma2/pornire.bmp", letter); SetEnvironmentVariableA("HDS_PORNIRE_BMP", val);
	/* WIN1112G: PRIMA PORNIRE FARA CEREREA WINDOWS FIREWALL: implicit programul asculta numai pe 127.0.0.1 (interfata web, 8001, serverele din Python:
	 * HDS_ASCULTA_ADRESA + HdsWindowsCompat mutand orice bind() pe adresa oricare pe bucla locala). Accesul din retea (telefon, alt calculator) se porneste
	 * din Setari > Retea (config.usage.hds_acces_retea_pc=true in radacina\etc\enigma2\settings): atunci HDS_ACCES_RETEA=1 si programul asculta ca inainte. */
	if (!GetEnvironmentVariableA("HDS_ACCES_RETEA", NULL, 0)) {
		int retea = 0; char sf[MAX_PATH + 40]; snprintf(sf, sizeof sf, "%s\\etc\\enigma2\\settings", root);
		FILE *f = fopen(sf, "rb");
		if (f) { char ln[512]; while (fgets(ln, sizeof ln, f)) { if (!strncmp(ln, "config.usage.hds_acces_retea_pc=", 32) && !strncmp(ln + 32, "true", 4)) { retea = 1; break; } } fclose(f); }
		if (retea) SetEnvironmentVariableA("HDS_ACCES_RETEA", "1");
		else { SetEnvironmentVariableA("HDS_ACCES_RETEA", "0"); if (!GetEnvironmentVariableA("HDS_ASCULTA_ADRESA", NULL, 0)) SetEnvironmentVariableA("HDS_ASCULTA_ADRESA", "127.0.0.1"); }
	}
	char path0[32768]; DWORD n0 = GetEnvironmentVariableA("PATH", path0, sizeof path0); if (!n0) path0[0] = 0;

	/* procesele pornite de program (sh.exe, scripturi) se opresc odata cu el */
	HANDLE job = CreateJobObjectA(NULL, NULL);
	if (job) {
		JOBOBJECT_EXTENDED_LIMIT_INFORMATION li; memset(&li, 0, sizeof li);
		li.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
		SetInformationJobObject(job, JobObjectExtendedLimitInformation, &li, sizeof li);
	}
	int rc = 0;
	for (;;) {
		char prog[MAX_PATH + 160];
		{
			char ld[MAX_PATH + 64];
			snprintf(ld, sizeof ld, "%s\\home", root); CreateDirectoryA(ld, NULL);
			snprintf(ld, sizeof ld, "%s\\home\\root", root); CreateDirectoryA(ld, NULL);
			snprintf(ld, sizeof ld, "%s\\home\\root\\logs", root); CreateDirectoryA(ld, NULL);
			snprintf(gLog, sizeof gLog, "%s\\lansator.log", ld);
		}
		{ char v[128]; if (!readTxt(dir, "curent.txt", v, sizeof v)) v[0] = 0; arataPornirea(dir, root, v); }
		{ char p[MAX_PATH + 40]; snprintf(p, sizeof p, "%s\\tmp\\hds-iesire", root); DeleteFileA(p); }
		chooseProgram(dir, root, letter, prog, sizeof prog);
		if (letterP) { char p[sizeof prog]; snprintf(p, sizeof p, "%c:%s", letterP, prog + strlen(dir)); strcpy(prog, p); }
		/* GIO loads the TLS backend as a module, outside the DLL import table.
		 * Resolve it inside the selected version, also after an update/rollback. */
		snprintf(val, sizeof val, "%s\\lib\\gio\\modules", prog); SetEnvironmentVariableA("GIO_MODULE_DIR", val);
		jurnal("pornire: program=%s radacina=%s litera=%c:", prog, root, letter);
		sonda(letter, root, prog);
		snprintf(val, sizeof val, "%s\\python", prog);  SetEnvironmentVariableA("PYTHONHOME", val);
		snprintf(val, sizeof val, "%s\\bin", prog);     SetEnvironmentVariableA("HDS_DLL_DIR", val);
		{ char nou[32768]; snprintf(nou, sizeof nou, "%s\\bin;%s", prog, path0); SetEnvironmentVariableA("PATH", nou); }
		snprintf(enigma, sizeof enigma, "%s\\bin\\enigma2.exe", prog);
		startTunerLocal(prog, root, letter, job);
		pregatesteDesenator(root, prog);
		DWORD t0 = GetTickCount();
		STARTUPINFOA si; PROCESS_INFORMATION pi;
		memset(&si, 0, sizeof si); si.cb = sizeof si;
		char linie[MAX_PATH + 4]; snprintf(linie, sizeof linie, "\"%s\"", enigma);
		char cwd[8]; snprintf(cwd, sizeof cwd, "%c:\\", letter);
		/* WIN1112F: enigma2.exe e program de consola: fara CREATE_NO_WINDOW Windows ii deschide o fereastra de consola (cu tot jurnalul de pornire).
		 * Ieșirea lui (stdout/stderr, inclusiv randurile setenv/GStreamer) merge intr-un fisier: radacina\home\root\logs\enigma2-consola.log (cel de
		 * dinainte ramane ca enigma2-consola.1.log); intrarea standard e NUL. */
		HANDLE hlog = INVALID_HANDLE_VALUE, hnul = INVALID_HANDLE_VALUE;
		{
			SECURITY_ATTRIBUTES sa; memset(&sa, 0, sizeof sa); sa.nLength = sizeof sa; sa.bInheritHandle = TRUE;
			char ld[MAX_PATH + 64], lf[MAX_PATH + 64], lf1[MAX_PATH + 64];
			snprintf(ld, sizeof ld, "%s\\home", root); CreateDirectoryA(ld, NULL);
			snprintf(ld, sizeof ld, "%s\\home\\root", root); CreateDirectoryA(ld, NULL);
			snprintf(ld, sizeof ld, "%s\\home\\root\\logs", root); CreateDirectoryA(ld, NULL);
			snprintf(lf, sizeof lf, "%s\\enigma2-consola.log", ld); snprintf(lf1, sizeof lf1, "%s\\enigma2-consola.1.log", ld);
			MoveFileExA(lf, lf1, MOVEFILE_REPLACE_EXISTING);
			hlog = CreateFileA(lf, FILE_APPEND_DATA | FILE_WRITE_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
			hnul = CreateFileA("NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, NULL);
		}
		DWORD flags = CREATE_SUSPENDED;
		BOOL mosteneste = FALSE;
		if (hlog != INVALID_HANDLE_VALUE && hnul != INVALID_HANDLE_VALUE) {
			si.dwFlags = STARTF_USESTDHANDLES; si.hStdInput = hnul; si.hStdOutput = hlog; si.hStdError = hlog;
			mosteneste = TRUE; flags |= CREATE_NO_WINDOW;
		}
		if (!CreateProcessA(enigma, linie, NULL, NULL, mosteneste, flags, NULL, cwd, &si, &pi)) {
			DWORD e = GetLastError(); if (hlog != INVALID_HANDLE_VALUE) CloseHandle(hlog); if (hnul != INVALID_HANDLE_VALUE) CloseHandle(hnul); DWORD a = GetFileAttributesA(enigma), e2 = GetLastError(); jurnal("%s does not start: error %lu", enigma, e); ascundePornirea();
			/* "files are missing" only when the file is not there; a refusal of Windows is told as it is */
			if (a == INVALID_FILE_ATTRIBUTES && (e2 == ERROR_FILE_NOT_FOUND || e2 == ERROR_PATH_NOT_FOUND)) spune(HDS_T_LIPSA, MB_ICONERROR); else spuneCu(HDS_T_EROARE, e);
			rc = 3; break; }
		if (hlog != INVALID_HANDLE_VALUE) CloseHandle(hlog);
		if (hnul != INVALID_HANDLE_VALUE) CloseHandle(hnul);
		if (job) AssignProcessToJobObject(job, pi.hProcess);
		ResumeThread(pi.hThread);
		gPidFereastra = pi.dwProcessId;
		{ static int fir = 0; if (!fir) { fir = 1; HANDLE ht = CreateThread(NULL, 0, firIconita, NULL, 0, NULL); if (ht) CloseHandle(ht); } }
		int aparut = 0, vazuta = 0; char stare[24], nume[24]; DWORD faraFereastra = 0, code = 0; int fortat = 0;
		for (int pas = 0; WaitForSingleObject(pi.hProcess, 100) == WAIT_TIMEOUT; ++pas) {
			if (gP.renunta && !vazuta) {   /* the X of the window of the start */
				jurnal("start stopped by the person"); TerminateProcess(pi.hProcess, 0); WaitForSingleObject(pi.hProcess, 5000); fortat = 1; code = 0; break;
			}
			if (vazuta && aparut && pas % 5) continue;
			HWND h = fereastraProcesului(pi.dwProcessId);
			if (h && !vazuta) { vazuta = 1; jurnal("window of the program after %lu ms", GetTickCount() - t0); if (gP.h && GetForegroundWindow() == gP.h) inFata(h); ascundePornirea(); }
			if (!aparut && citesteDesenator(root, stare, nume) && !strcmp(stare, "interfata")) { aparut = 1; aparutDesenator(root, prog, nume, GetTickCount() - t0); char v[128]; if (gP.prima && readTxt(dir, "curent.txt", v, sizeof v)) aPornit(dir, root, v); }
			/* closed by the person, everything written (the program ends by itself in a few seconds), but the process does not go. A version from before 0.8.2.2, back from the menu,
			 * takes half a minute, and only its own end tells whether it asked to be started again: it gets a minute and a half */
			if (h || !aparut) faraFereastra = 0;
			else if (!faraFereastra) faraFereastra = GetTickCount();
			else if (GetTickCount() - faraFereastra > (spuneIesirea(root) ? 20000u : 90000u)) {
				code = codulIesirii(root); fortat = 1; jurnal("closed for %lu s, no window: the process is stopped (code %lu)", (GetTickCount() - faraFereastra) / 1000, code);
				TerminateProcess(pi.hProcess, code); WaitForSingleObject(pi.hProcess, 5000); break;
			}
		}
		if (!vazuta) ascundePornirea();
		if (!fortat) GetExitCodeProcess(pi.hProcess, &code);
		CloseHandle(pi.hProcess); CloseHandle(pi.hThread);
		/* "esec" also comes after the interface: another resolution, and the card has no room for it */
		if (code != 0 && (!aparut || (citesteDesenator(root, stare, nume) && !strcmp(stare, "esec")))) {
			if (altDesenator(root, code)) continue;
		}
		/* versiune noua la prima pornire: daca cade, revenim singuri la cea de dinainte; daca merge (60 s sau iesire normala), ramane */
		{
			char inc[128], prec[128];
			if (readTxt(dir, "incercare.txt", inc, sizeof inc)) {
				DWORD durata = GetTickCount() - t0;
				int normala = code == 0 || ((code == 3 || code == 5) && aparut);
				if (!normala && durata < 60000 && readTxt(dir, "precedent.txt", prec, sizeof prec)) {
					writeTxt(dir, "curent.txt", prec); writeTxt(dir, "incercare.txt", ""); writeTxt(dir, "esuata.txt", inc);
					continue;
				}
				if (normala || durata >= 60000) writeTxt(dir, "incercare.txt", "");
			}
		}
		if ((code == 3 || code == 5) && aparut) continue;   /* without an interface it would start again for ever */
		rc = (int)code; break;
	}
	if (letterP) DefineDosDeviceA(DDD_REMOVE_DEFINITION | DDD_RAW_TARGET_PATH, devP, targetP);
	DefineDosDeviceA(DDD_REMOVE_DEFINITION | DDD_RAW_TARGET_PATH, dev, target);
	return rc;
}
