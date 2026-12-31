// WIN1112B: proba pentru hds_spawn/kill/waitpid (win/src/hdswin.cpp): comanda prin sh.exe, stdout+stderr pe conducte, cod de iesire, kill de grup.
// Compilare (MSYS2 UCRT64): g++ -I<win/include> -include <win/include/hdswin.h> test_spawn.cpp hdswin.o -Wl,--wrap=read -Wl,--wrap=write -Wl,--wrap=close -lws2_32
#include <stdio.h>
#include <string.h>
extern "C" int hds_spawn(const char *cmd, const char *const argv[], const char *cwd, int pfd[3]);
int main()
{
	int pfd[3];
	const char *argv[] = { "/bin/sh", "-c", "echo salut din sh; echo eroare 1>&2; exit 7", 0 };
	int pid = hds_spawn("/bin/sh", argv, 0, pfd);
	printf("pid=%d\n", pid); if (pid < 0) return 1;
	char b[256]; int n; std::string out, err;
	for (int i = 0; i < 100; i++) {
		struct pollfd p[2] = { { pfd[0], POLLIN, 0 }, { pfd[2], POLLIN, 0 } };
		poll(p, 2, 100);
		if (p[0].revents & POLLIN) { n = read(pfd[0], b, 255); if (n > 0) out.append(b, n); }
		if (p[1].revents & POLLIN) { n = read(pfd[2], b, 255); if (n > 0) err.append(b, n); }
		if ((p[0].revents & POLLHUP) && (p[1].revents & (POLLHUP | POLLIN)) == POLLHUP) break;
	}
	int st = -1; int w = waitpid(pid, &st, 0);
	printf("stdout=[%s] stderr=[%s] waitpid=%d cod=%d\n", out.c_str(), err.c_str(), w, st);
	bool ok = out.find("salut din sh") != std::string::npos && err.find("eroare") != std::string::npos && st == 7;
	// kill de grup: sh + copil, oprit cu kill(-pid)
	const char *argv2[] = { "/bin/sh", "-c", "sleep 30", 0 };
	int pf2[3]; int p2 = hds_spawn("/bin/sh", argv2, 0, pf2);
	Sleep(300);
	int k = kill(-p2, SIGKILL); int w2 = waitpid(p2, &st, 0);
	printf("kill(-pid)=%d waitpid=%d\n", k, w2);
	ok = ok && k == 0 && w2 == p2;
	printf(ok ? "OK\n" : "ESUAT\n");
	return ok ? 0 : 1;
}
