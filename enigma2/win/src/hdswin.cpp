/* HD Satelit Windows: stratul POSIX/Linux peste Win32 (scris de noi, 11.12.2026).
 * Ideea: enigma2 lucreaza cu descriptori de fisier (poll, read, write, pipe, socketpair, ioctl pe /dev/dvb).
 * Pe Windows: fisierele si conductele raman descriptori CRT (numere mici), socket-urile sunt SOCKET (>= 256 in practica).
 * read/write/close sunt interceptate cu `-Wl,--wrap` ca sa mearga pe ambele; poll() combina WSAPoll (socket-uri)
 * cu PeekNamedPipe (conducte) si considera fisierele obisnuite mereu gata. */
#include <hdswin.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <atomic>
#include <mutex>
#include <vector>
#include <string>

/* WIN1112C: fd-urile DVB virtuale (HDS_VFD_BASE + slot) sunt tinute de hdsdvb.c; un socket real se recunoaste prin getsockopt */
#define HDS_VFD_BASE 262144
extern "C" {
SOCKET hds_dvb_sock(int fd);
int hds_dvb_close(int fd);
int hds_dvb_open(const char *p, int fl);
int hds_dvb_ioctl(int fd, unsigned long req, void *arg, int *tratat);
void hds_dvb_nonblock(int fd, int on);
int hds_dvb_este_nonblock(int fd);
void hds_dvb_trace_read(int fd, int r, int e);
}
static bool esteSock(int fd)
{
	if (fd <= 2) return false;
	int t = 0, l = sizeof t;
	return getsockopt((SOCKET)fd, SOL_SOCKET, SO_TYPE, (char *)&t, &l) == 0;
}
#define HDS_ESTE_SOCKET(fd) esteSock(fd)

/* PUB2112A 23.12.2026: since 0.8.2 eServiceMP3 waits for the messages of GStreamer on the descriptor of the bus (gst_bus_get_pollfd). On Windows that
 * is an event HANDLE: poll() called it invalid, the messages were never read and no network channel or film started. The owner says so with
 * hds_poll_eveniment; readable = the event is set (GStreamer resets it when the queue of the bus is empty). */
static std::mutex s_evLacat;
static std::vector<int> s_evenimente;
static std::atomic<int> s_evCate(0);
extern "C" void hds_poll_eveniment(int fd, int da)
{
	std::lock_guard<std::mutex> l(s_evLacat);
	for (size_t i = 0; i < s_evenimente.size(); i++)
		if (s_evenimente[i] == fd) { s_evenimente.erase(s_evenimente.begin() + i); break; }
	if (da && fd > 0) s_evenimente.push_back(fd);
	s_evCate = (int)s_evenimente.size();
}
static bool esteEveniment(int fd)
{
	if (!s_evCate) return false;
	std::lock_guard<std::mutex> l(s_evLacat);
	for (int e : s_evenimente) if (e == fd) return true;
	return false;
}

namespace { struct HdsFaraDialoguri { HdsFaraDialoguri() { _set_fmode(_O_BINARY); /* WIN1112E: fisierele (TS, .cuts, .meta) nu trec prin \n->\r\n */ SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX); HMODULE w = LoadLibraryA("wer.dll"); if (w) { FARPROC f = GetProcAddress(w, "WerSetFlags"); if (f) ((HRESULT (WINAPI *)(DWORD))f)(0x20); /* WER_FAULT_REPORTING_NO_UI, WIN1112E */ } } } hdsFaraDialoguri; }  // WIN1112D

extern "C" {

static bool winsockPornit()
{
	static bool ok = false;
	if (!ok) { WSADATA d; ok = WSAStartup(MAKEWORD(2, 2), &d) == 0; }
	return ok;
}

/* WIN1112H: O_NONBLOCK pe descriptorii CRT (pipe-urile pompelor de mesaje): inainte fcntl(F_SETFL) nu facea nimic, iar _read() pe un pipe gol BLOCA FIRUL PRINCIPAL
 * (eMessagePump::closePipe goleste pipe-ul cu recv() pana la <= 0 dupa ce pune O_NONBLOCK; la ultimul apel pipe-ul era gol si firul ramanea in ReadFile pentru
 * totdeauna: interfata inghetata, serverul web fara raspuns; vazut cu gdb pe ecranul YouTube). Acum fd-urile marcate non-blocante raspund EAGAIN cand nu e nimic de citit. */
/* WIN1112H: limita implicita de 512 de descriptori CRT se atinge (pipe-uri, fisiere, firele Python): open() cade cu EMFILE si pozele nu se mai decodeaza */
static int s_maxstdio = _setmaxstdio(8192);
static unsigned char s_crt_nb[8192];
static bool crtNb(int fd) { return fd >= 0 && fd < (int)sizeof s_crt_nb && s_crt_nb[fd]; }

int fcntl(int fd, int cmd, ...)
{
	va_list ap; va_start(ap, cmd); int arg = va_arg(ap, int); va_end(ap);
	if (cmd == F_DUPFD_CLOEXEC) { errno = EINVAL; return -1; } /* hdsfluxhttp: diagnosticul cozii ramane necunoscut (-1) */
	if (fd >= HDS_VFD_BASE) {
		if (cmd == F_SETFL) hds_dvb_nonblock(fd, (arg & O_NONBLOCK) != 0);
		if (cmd == F_GETFL) return hds_dvb_este_nonblock(fd) ? O_NONBLOCK : 0;
		return 0;
	}
	if (HDS_ESTE_SOCKET(fd) && cmd == F_SETFL) {
		winsockPornit();
		u_long nb = (arg & O_NONBLOCK) ? 1 : 0;
		return ioctlsocket((SOCKET)fd, FIONBIO, &nb);
	}
	if (fd >= 0 && fd < (int)sizeof s_crt_nb) {
		if (cmd == F_SETFL) s_crt_nb[fd] = (arg & O_NONBLOCK) ? 1 : 0;
		if (cmd == F_GETFL) return s_crt_nb[fd] ? O_NONBLOCK : 0;
	}
	if (cmd == F_GETFL) return 0;
	return 0; /* FD_CLOEXEC si altele: fara efect pe Windows (handle-urile CRT nu se mostenesc implicit) */
}

int fchmod(int, int) { return 0; }
int hds_mkdir(const char *p, int) { return _mkdir(p); }

int hds_pipe(int fds[2]) { return _pipe(fds, 65536, _O_BINARY); }
int pipe2(int fds[2], int flags)
{
	int rc = _pipe(fds, 65536, _O_BINARY | ((flags & O_CLOEXEC) ? _O_NOINHERIT : 0));
	if (!rc && (flags & O_NONBLOCK))
	{
		// The CW worker drains its wake pipe until EAGAIN, exactly like POSIX.
		// Without this flag the final read blocked before any CW socket was read.
		fcntl(fds[0], F_SETFL, O_NONBLOCK);
		fcntl(fds[1], F_SETFL, O_NONBLOCK);
	}
	return rc;
}

int socketpair(int, int, int, int sv[2])
{
	winsockPornit();
	SOCKET l = socket(AF_INET, SOCK_STREAM, 0), a = INVALID_SOCKET, b = INVALID_SOCKET;
	sockaddr_in ad; memset(&ad, 0, sizeof ad); ad.sin_family = AF_INET; ad.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	int len = sizeof ad;
	if (l == INVALID_SOCKET || bind(l, (sockaddr*)&ad, sizeof ad) || listen(l, 1) || getsockname(l, (sockaddr*)&ad, &len)) goto rau;
	a = socket(AF_INET, SOCK_STREAM, 0);
	if (a == INVALID_SOCKET || connect(a, (sockaddr*)&ad, sizeof ad)) goto rau;
	b = accept(l, 0, 0);
	if (b == INVALID_SOCKET) goto rau;
	closesocket(l);
	sv[0] = (int)a; sv[1] = (int)b;
	return 0;
rau:
	if (l != INVALID_SOCKET) closesocket(l);
	if (a != INVALID_SOCKET) closesocket(a);
	return -1;
}

int __real_read(int, void*, unsigned); /* _read prin aliasul CRT */
int __wrap_read(int fd, void *buf, unsigned n)
{
	if (fd >= HDS_VFD_BASE) {
		SOCKET s = hds_dvb_sock(fd);
		if (s == INVALID_SOCKET) { errno = EBADF; return -1; }
		int r = recv(s, (char*)buf, (int)n, 0);
		int e = r < 0 ? WSAGetLastError() : 0;
		hds_dvb_trace_read(fd, r, e);
		if (r < 0) { if (e == WSAEMSGSIZE) return (int)n; errno = (e == WSAEWOULDBLOCK) ? EAGAIN : EIO; }
		return r;
	}
	if (HDS_ESTE_SOCKET(fd)) { int r = recv((SOCKET)fd, (char*)buf, (int)n, 0); if (r < 0) errno = (WSAGetLastError() == WSAEWOULDBLOCK) ? EAGAIN : EIO; return r; }
	if (crtNb(fd)) {
		HANDLE h = (HANDLE)_get_osfhandle(fd);
		DWORD avail = 0;
		if (h != INVALID_HANDLE_VALUE) {
			if (PeekNamedPipe(h, NULL, 0, NULL, &avail, NULL)) { if (!avail) { errno = EAGAIN; return -1; } }
			else if (GetLastError() == ERROR_BROKEN_PIPE) return 0;
		}
	}
	return _read(fd, buf, n);
}
int __wrap_write(int fd, const void *buf, unsigned n)
{
	if (fd >= HDS_VFD_BASE) {
		SOCKET s = hds_dvb_sock(fd);
		if (s == INVALID_SOCKET) { errno = EBADF; return -1; }
		int r = send(s, (const char*)buf, (int)n, 0);
		if (r < 0) errno = (WSAGetLastError() == WSAEWOULDBLOCK) ? EAGAIN : EIO;
		return r;
	}
	if (HDS_ESTE_SOCKET(fd)) { int r = send((SOCKET)fd, (const char*)buf, (int)n, 0); if (r < 0) errno = (WSAGetLastError() == WSAEWOULDBLOCK) ? EAGAIN : EIO; return r; }
	return _write(fd, buf, n);
}
int __real_open(const char *p, int fl, ...);
int __wrap_open(const char *p, int fl, ...)
{
	int r = hds_dvb_open(p, fl);
	if (r != -2) return r;
	int mode = 0;
	if (fl & _O_CREAT) { va_list ap; va_start(ap, fl); mode = va_arg(ap, int); va_end(ap); }
	if (!(fl & _O_TEXT)) fl |= _O_BINARY; /* WIN1112E: inregistrarea TS pierdea sincronizarea (0x0a -> 0x0d 0x0a) */
	r = __real_open(p, fl, mode);
	if (r >= 0 || errno != EACCES || (fl & (_O_WRONLY | _O_RDWR | _O_CREAT))) return r;
	/* PUB2112A: a folder opens for reading, as on Linux. The channel list was never saved on Windows, because db.cpp opens its folder first. */
	DWORD a = GetFileAttributesA(p);
	HANDLE h = a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY) ? CreateFileA(p, GENERIC_READ,
		FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, 0, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, 0) : INVALID_HANDLE_VALUE;
	if (h != INVALID_HANDLE_VALUE && (r = _open_osfhandle((intptr_t)h, _O_RDONLY | _O_BINARY)) >= 0) return r;
	if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
	errno = EACCES;
	return -1;
}
/* PUB2112A: rename puts the new file in the place of the old one, as on Linux; the one of Windows refuses when the old one exists
 * (the channel list, the programme guide, the settings of the recordings are all written as "new file, then rename") */
int __wrap_rename(const char *vechi, const char *nou)
{
	if (MoveFileExA(vechi, nou, MOVEFILE_REPLACE_EXISTING | MOVEFILE_COPY_ALLOWED)) return 0;
	DWORD e = GetLastError();
	errno = e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? ENOENT : e == ERROR_DISK_FULL ? ENOSPC : EACCES;
	return -1;
}
/* a folder has nothing to write on the disk by itself */
int hds_fsync(int fd)
{
	if (_commit(fd) == 0) return 0;
	int e = errno;
	BY_HANDLE_FILE_INFORMATION i;
	HANDLE h = (HANDLE)_get_osfhandle(fd);
	if (h != INVALID_HANDLE_VALUE && GetFileInformationByHandle(h, &i) && (i.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) return 0;
	errno = e;
	return -1;
}
FILE *open_memstream(char **, size_t *) { errno = ENOSYS; return 0; }
int __wrap_close(int fd)
{
	if (fd >= HDS_VFD_BASE) { if (hds_dvb_close(fd)) return 0; errno = EBADF; return -1; }
	if (HDS_ESTE_SOCKET(fd)) return closesocket((SOCKET)fd);
	if (fd >= 0 && fd < (int)sizeof s_crt_nb) s_crt_nb[fd] = 0;
	return _close(fd);
}

/* poll: socket-uri prin WSAPoll, conducte prin PeekNamedPipe, fisiere obisnuite mereu gata */
int hds_poll(struct pollfd *fds, unsigned long n, int timeout)
{
	winsockPornit();
	DWORD start = GetTickCount();
	for (;;) {
		int gata = 0;
		for (unsigned long i = 0; i < n; i++) {
			fds[i].revents = 0;
			int fd = (int)fds[i].fd;
			if (fd >= HDS_VFD_BASE) { SOCKET vs = hds_dvb_sock(fd); if (vs == INVALID_SOCKET) { fds[i].revents = POLLNVAL; gata++; continue; } fd = (int)vs; }
			if (fd < 0) continue;
			if (esteEveniment(fd)) {
				if ((fds[i].events & POLLIN) && WaitForSingleObject((HANDLE)(intptr_t)fd, 0) == WAIT_OBJECT_0) { fds[i].revents = POLLIN; gata++; }
				continue;
			}
			if (HDS_ESTE_SOCKET(fd)) {
				WSAPOLLFD p; p.fd = (SOCKET)fd; p.revents = 0;
				/* WIN1112D: POLLIN din winsock2.h = RDNORM|RDBAND, iar WSAPoll da WSAEINVAL la POLLRDBAND/POLLPRI: toate soclurile din reactorul Python (interfata web, asistenta) nu erau niciodata "gata" */
				p.events = (short)(((fds[i].events & (POLLIN | POLLRDNORM)) ? POLLRDNORM : 0) | ((fds[i].events & (POLLOUT | POLLWRNORM)) ? POLLWRNORM : 0));
				if (WSAPoll(&p, 1, 0) > 0) { short r = p.revents; if (r & POLLRDNORM) r |= POLLIN; if (r & POLLWRNORM) r |= POLLOUT; fds[i].revents = r; gata++; }
			} else {
				HANDLE h = (HANDLE)_get_osfhandle(fd);
				if (h == INVALID_HANDLE_VALUE) { fds[i].revents = POLLNVAL; gata++; continue; }
				DWORD tip = GetFileType(h);
				if (tip == FILE_TYPE_PIPE) {
					DWORD disp = 0;
					if (fds[i].events & POLLIN) {
						if (PeekNamedPipe(h, 0, 0, 0, &disp, 0)) { if (disp) fds[i].revents |= POLLIN; }
						else fds[i].revents |= POLLHUP;
					}
					if (fds[i].events & POLLOUT) fds[i].revents |= POLLOUT;
				} else {
					fds[i].revents = fds[i].events & (POLLIN | POLLOUT);
				}
				if (fds[i].revents) gata++;
			}
		}
		if (gata) return gata;
		if (timeout == 0) return 0;
		if (timeout > 0 && (int)(GetTickCount() - start) >= timeout) return 0;
		Sleep(1);
	}
}

ssize_t readlink(const char *, char *, size_t) { errno = EINVAL; return -1; }
int setenv(const char *n, const char *v, int ow)
{
	if (!ow && getenv(n)) return 0;
	return _putenv_s(n, v);
}
int unsetenv(const char *n) { return _putenv_s(n, ""); }
long sysconf(int name)
{
	SYSTEM_INFO si; GetSystemInfo(&si);
	if (name == _SC_PAGESIZE) return (long)si.dwPageSize;
	if (name == _SC_NPROCESSORS_ONLN) return (long)si.dwNumberOfProcessors;
	return -1;
}
int sigaction(int sig, const struct sigaction *a, struct sigaction *old)
{
	if (old) memset(old, 0, sizeof *old);
	if (a && a->sa_handler && sig < 32) signal(sig, a->sa_handler);
	return 0;
}
int tcsetattr(int, int, const void*) { return -1; }
int tcgetattr(int, void*) { return -1; }
int sigemptyset(unsigned long *s) { *s = 0; return 0; }
int pause(void) { Sleep(INFINITE); return -1; }
int nice(int) { return 0; }
char *realpath(const char *p, char *res) { return _fullpath(res, p, 260); }
int posix_fadvise(int, long long, long long, int) { return 0; }
long syscall(long n, ...) { if (n == SYS_gettid) return (long)GetCurrentThreadId(); errno = ENOSYS; return -1; }
pid_t_hds setsid(void) { return 0; }
/* Procese pornite de noi (eConsoleAppContainer): tabel pid -> proces + job (job-ul opreste tot arborul la kill(-pid)) */
struct HdsProc { int pid; HANDLE proc; HANDLE job; };
static HdsProc g_procs[64];
static CRITICAL_SECTION g_procsCs;
static INIT_ONCE g_procsOnce = INIT_ONCE_STATIC_INIT;
static BOOL CALLBACK procsInit(PINIT_ONCE, PVOID, PVOID*) { InitializeCriticalSection(&g_procsCs); return TRUE; }
static void procsLock() { InitOnceExecuteOnce(&g_procsOnce, procsInit, 0, 0); EnterCriticalSection(&g_procsCs); }
static void procsUnlock() { LeaveCriticalSection(&g_procsCs); }

static std::string dirExe()
{
	char b[MAX_PATH]; GetModuleFileNameA(NULL, b, MAX_PATH);
	std::string s(b); size_t i = s.find_last_of("\\/"); return i == std::string::npos ? "." : s.substr(0, i);
}
static std::string citeaza(const char *a)
{
	std::string r = "\"";
	int bs = 0;
	for (const char *c = a; *c; ++c) {
		if (*c == '\\') { bs++; continue; }
		if (*c == '"') { r.append(bs * 2 + 1, '\\'); r += '"'; bs = 0; continue; }
		r.append(bs, '\\'); bs = 0; r += *c;
	}
	r.append(bs * 2, '\\'); r += '"';
	return r;
}
static std::string cuBackslash(std::string s) { for (auto &c : s) if (c == '/') c = '\\'; return s; }

/* hds_spawn: porneste un proces cu stdin/stdout/stderr pe conducte (descriptori CRT: pfd[0]=stdout copil, pfd[1]=stdin copil, pfd[2]=stderr copil).
 * "/bin/sh -c comanda": sh.exe (busybox) de langa program daca exista, altfel cmd.exe /C. Intoarce pid sau -1. */
int hds_spawn(const char *cmd, const char *const argv[], const char *cwd, int pfd[3])
{
	std::string linie;
	if (argv && argv[0] && argv[1] && argv[2] && !strcmp(argv[1], "-c") && (strstr(cmd, "/sh") || !strcmp(cmd, "sh"))) {
		std::string sh = dirExe() + "\\sh.exe";
		if (GetFileAttributesA(sh.c_str()) != INVALID_FILE_ATTRIBUTES)
			linie = citeaza(sh.c_str()) + " -c " + citeaza(argv[2]);
		else
			linie = "cmd.exe /d /s /c \"" + std::string(argv[2]) + "\"";
	} else {
		linie = citeaza(cuBackslash(cmd).c_str());
		for (int i = 1; argv && argv[i]; ++i) { linie += ' '; linie += citeaza(argv[i]); }
	}
	SECURITY_ATTRIBUTES sa; sa.nLength = sizeof sa; sa.lpSecurityDescriptor = 0; sa.bInheritHandle = TRUE;
	HANDLE outR = 0, outW = 0, inR = 0, inW = 0, erR = 0, erW = 0;
	if (!CreatePipe(&outR, &outW, &sa, 65536) || !CreatePipe(&inR, &inW, &sa, 65536) || !CreatePipe(&erR, &erW, &sa, 65536)) return -1;
	SetHandleInformation(outR, HANDLE_FLAG_INHERIT, 0);
	SetHandleInformation(inW, HANDLE_FLAG_INHERIT, 0);
	SetHandleInformation(erR, HANDLE_FLAG_INHERIT, 0);
	/* numai cele trei capete merg la copil (nu si socket-urile enigma2) */
	HANDLE lista[3] = { inR, outW, erW };
	SIZE_T sz = 0; InitializeProcThreadAttributeList(0, 1, 0, &sz);
	LPPROC_THREAD_ATTRIBUTE_LIST al = (LPPROC_THREAD_ATTRIBUTE_LIST)malloc(sz);
	InitializeProcThreadAttributeList(al, 1, 0, &sz);
	UpdateProcThreadAttribute(al, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, lista, sizeof lista, 0, 0);
	STARTUPINFOEXA si; memset(&si, 0, sizeof si); si.StartupInfo.cb = sizeof si;
	si.StartupInfo.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW; si.StartupInfo.wShowWindow = SW_HIDE;
	si.StartupInfo.hStdInput = inR; si.StartupInfo.hStdOutput = outW; si.StartupInfo.hStdError = erW;
	si.lpAttributeList = al;
	PROCESS_INFORMATION pi; memset(&pi, 0, sizeof pi);
	std::vector<char> lc(linie.begin(), linie.end()); lc.push_back(0);
	BOOL ok = CreateProcessA(NULL, lc.data(), NULL, NULL, TRUE, EXTENDED_STARTUPINFO_PRESENT | CREATE_NO_WINDOW | CREATE_SUSPENDED, NULL, cwd && *cwd ? cwd : NULL, &si.StartupInfo, &pi);
	DeleteProcThreadAttributeList(al); free(al);
	CloseHandle(inR); CloseHandle(outW); CloseHandle(erW);
	if (!ok) { CloseHandle(outR); CloseHandle(inW); CloseHandle(erR); errno = ENOENT; return -1; }
	HANDLE job = CreateJobObjectA(NULL, NULL);
	if (job) {
		JOBOBJECT_EXTENDED_LIMIT_INFORMATION li; memset(&li, 0, sizeof li);
		li.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
		// The CAM starter returns after launching a separately owned daemon job.
		// Only this helper may detach; all ordinary console trees still die together.
		std::string script = argv && argv[1] ? argv[1] : "";
		size_t slash = script.find_last_of("/\\");
		if (script.substr(slash == std::string::npos ? 0 : slash + 1) == "HdsAccesWindows.py")
			li.BasicLimitInformation.LimitFlags |= JOB_OBJECT_LIMIT_BREAKAWAY_OK;
		SetInformationJobObject(job, JobObjectExtendedLimitInformation, &li, sizeof li);
		if (!AssignProcessToJobObject(job, pi.hProcess)) { CloseHandle(job); job = 0; }
	}
	ResumeThread(pi.hThread); CloseHandle(pi.hThread);
	pfd[0] = _open_osfhandle((intptr_t)outR, _O_RDONLY | _O_BINARY);
	pfd[1] = _open_osfhandle((intptr_t)inW, _O_WRONLY | _O_BINARY);
	pfd[2] = _open_osfhandle((intptr_t)erR, _O_RDONLY | _O_BINARY);
	procsLock();
	bool pus = false;
	for (auto &e : g_procs) if (!e.pid) { e.pid = (int)pi.dwProcessId; e.proc = pi.hProcess; e.job = job; pus = true; break; }
	procsUnlock();
	if (!pus) { CloseHandle(pi.hProcess); if (job) CloseHandle(job); }
	return (int)pi.dwProcessId;
}

/* Semnalele SIGUSR1/SIGUSR2 nu exista pe Windows: se trimit printr-un eveniment cu nume (Local\HDSatelit-USR<n>-<pid>), asteptat de HdsWindowsCompat */
static int trimiteSemnalEveniment(int pid, int sig)
{
	char nume[96]; snprintf(nume, sizeof nume, "Local\\HDSatelit-USR%d-%d", sig == SIGUSR1 ? 1 : 2, pid);
	HANDLE h = OpenEventA(EVENT_MODIFY_STATE, FALSE, nume);
	if (!h) return -1;
	BOOL ok = SetEvent(h); CloseHandle(h);
	return ok ? 0 : -1;
}

int kill(pid_t_hds p, int sig)
{
	bool grup = p < 0; if (grup) p = -p;
	if (sig == SIGUSR1 || sig == SIGUSR2) return trimiteSemnalEveniment(p, sig);
	if (sig != 0) {
		HANDLE job = 0;
		procsLock();
		for (auto &e : g_procs) if (e.pid == p) { job = e.job; break; }
		procsUnlock();
		if (job && grup) { return TerminateJobObject(job, 1) ? 0 : -1; }
	}
	HANDLE h = OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, (DWORD)p);
	if (!h) return -1;
	BOOL ok = TRUE;
	if (sig != 0) ok = TerminateProcess(h, 1);
	else { DWORD c = 0; ok = GetExitCodeProcess(h, &c) && c == STILL_ACTIVE; }
	CloseHandle(h);
	return ok ? 0 : -1;
}
pid_t_hds waitpid(pid_t_hds p, int *st, int opt)
{
	HANDLE h = 0; bool dinTabel = false;
	procsLock();
	for (auto &e : g_procs) if (e.pid == p) { h = e.proc; dinTabel = true; break; }
	procsUnlock();
	if (!h) h = OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, (DWORD)p);
	if (!h) return -1;
	DWORD r = WaitForSingleObject(h, (opt & WNOHANG) ? 0 : INFINITE);
	if (r == WAIT_TIMEOUT) { if (!dinTabel) CloseHandle(h); return 0; }
	DWORD code = 0; GetExitCodeProcess(h, &code);
	if (dinTabel) {
		procsLock();
		for (auto &e : g_procs) if (e.pid == p) { CloseHandle(e.proc); if (e.job) CloseHandle(e.job); e.pid = 0; e.proc = e.job = 0; break; }
		procsUnlock();
	} else CloseHandle(h);
	if (st) *st = (int)code;
	return p;
}

int accept4(int s, struct sockaddr *a, int *l, int) { return (int)accept((SOCKET)s, a, l); }
void *mmap(void *, size_t, int, int, int, long long) { errno = ENOSYS; return ((void*)-1); }
int munmap(void *, size_t) { return 0; }
int fstatfs(int, struct statfs *s) { memset(s, 0, sizeof *s); s->f_bsize = 4096; return 0; }
static int hdsLocDisc(const wchar_t *p, struct statvfs *s)
{
	ULARGE_INTEGER libere, total, totalLibere;
	if (!GetDiskFreeSpaceExW(p, &libere, &total, &totalLibere)) { errno = EIO; return -1; }
	memset(s, 0, sizeof *s);
	s->f_bsize = s->f_frsize = 4096; s->f_namemax = 255;
	s->f_blocks = total.QuadPart / 4096; s->f_bfree = totalLibere.QuadPart / 4096; s->f_bavail = libere.QuadPart / 4096;
	return 0;
}
int statvfs(const char *p, struct statvfs *s)
{
	wchar_t cale[1024];
	if (!MultiByteToWideChar(CP_ACP, 0, p, -1, cale, 1024)) { errno = ENAMETOOLONG; return -1; }
	/* Windows answers only for a folder; the programme guide asks about the file it writes, and until 23.12.2026 it was never saved */
	DWORD fel = GetFileAttributesW(cale);
	if (fel == INVALID_FILE_ATTRIBUTES) { errno = ENOENT; return -1; }
	if (!(fel & FILE_ATTRIBUTE_DIRECTORY)) {
		wchar_t *bara = wcsrchr(cale, L'\\'), *bara2 = wcsrchr(cale, L'/');
		if (bara2 > bara) bara = bara2;
		if (bara) bara[1] = 0; else wcscpy(cale, L".");
	}
	return hdsLocDisc(cale, s);
}
int statfs(const char *p, struct statfs *s)
{
	struct statvfs v;
	if (statvfs(p, &v) < 0) return -1;
	memset(s, 0, sizeof *s);
	s->f_bsize = v.f_bsize; s->f_blocks = v.f_blocks; s->f_bfree = v.f_bfree; s->f_bavail = v.f_bavail;
	return 0;
}
/* Real figures, unlike fstatfs: the timeshift stops when its disk is almost full. An unknown disk is an error, never "0 free". */
int fstatvfs(int fd, struct statvfs *s)
{
	if (fd < 0 || fd >= HDS_VFD_BASE || HDS_ESTE_SOCKET(fd)) { errno = EBADF; return -1; }
	HANDLE h = (HANDLE)_get_osfhandle(fd);
	wchar_t cale[1024];
	DWORD n = h == INVALID_HANDLE_VALUE ? 0 : GetFinalPathNameByHandleW(h, cale, 1024, VOLUME_NAME_DOS);
	if (!n || n >= 1024) { errno = EBADF; return -1; }
	wchar_t *bara = wcsrchr(cale, L'\\');
	if (bara) bara[1] = 0;
	return hdsLocDisc(cale, s);
}
int settimeofday(const struct timeval *, const void *) { errno = EPERM; return -1; }

/* ioctl: nu exista /dev/dvb pe Windows; tunerele trec prin stratul BDA / retea / SAT>IP (de scris), iar aici raspundem „nu e suportat” */
int ioctl(int fd, unsigned long req, ...)
{
	va_list ap; va_start(ap, req); void *arg = va_arg(ap, void *); va_end(ap);
	int tratat = 0;
	int r = hds_dvb_ioctl(fd, req, arg, &tratat);
	if (tratat) return r;
	errno = ENOTTY; return -1;
}

} /* extern "C" */

extern "C" {
char *hds_strcasestr(const char *h, const char *n)
{
	size_t ln = strlen(n);
	if (!ln) return (char*)h;
	for (; *h; h++) if (_strnicmp(h, n, ln) == 0) return (char*)h;
	return 0;
}
/* eventfd: perechea de socket-uri; fd-ul returnat e capatul de citit (de scris = acelasi, scrisul trimite pe celalalt capat; vezi nota) */
int eventfd(unsigned, int) { errno = ENOSYS; return -1; }
int dirfd(void *) { return -1; }
ssize_t readlinkat(int, const char *, char *, size_t) { errno = EINVAL; return -1; }
}
extern "C" {
/* inotify: nu avem; observatorii de fisiere raman fara notificari (de inlocuit cu ReadDirectoryChangesW) */
int inotify_init(void) { errno = ENOSYS; return -1; }
int inotify_init1(int) { errno = ENOSYS; return -1; }
int inotify_add_watch(int, const char *, unsigned) { return -1; }
int inotify_rm_watch(int, int) { return -1; }
}
extern "C" {
ssize_t getline(char **lp, size_t *n, FILE *f)
{
	if (!lp || !n || !f) { errno = EINVAL; return -1; }
	if (!*lp || *n < 128) { char *np = (char*)realloc(*lp, 128); if (!np) return -1; *lp = np; *n = 128; }
	size_t len = 0; int c;
	while ((c = fgetc(f)) != EOF) {
		if (len + 2 > *n) { size_t nn = *n * 2; char *np = (char*)realloc(*lp, nn); if (!np) return -1; *lp = np; *n = nn; }
		(*lp)[len++] = (char)c;
		if (c == '\n') break;
	}
	if (!len) return -1;
	(*lp)[len] = 0;
	return (ssize_t)len;
}
}
#include <wordexp.h>
extern "C" {
/* wordexp: o singura „vorbire”, cu $VAR / ${VAR} inlocuite din mediu (de ajuns pentru caile din eenv) */
int wordexp(const char *w, wordexp_t *p, int)
{
	std::string out;
	for (const char *s = w; *s; ) {
		if (*s == '$') {
			const char *t = s + 1; bool acol = (*t == '{'); if (acol) t++;
			const char *b = t; while ((*t >= 'A' && *t <= 'Z') || (*t >= 'a' && *t <= 'z') || (*t >= '0' && *t <= '9') || *t == '_') t++;
			std::string nume(b, t - b); if (acol && *t == '}') t++;
			const char *v = getenv(nume.c_str()); if (v) out += v;
			s = t;
		} else out += *s++;
	}
	p->we_wordc = 1; p->we_offs = 0;
	p->we_wordv = (char**)calloc(2, sizeof(char*));
	p->we_wordv[0] = _strdup(out.c_str());
	return 0;
}
void wordfree(wordexp_t *p) { if (p->we_wordv) { free(p->we_wordv[0]); free(p->we_wordv); p->we_wordv = 0; } }
}
