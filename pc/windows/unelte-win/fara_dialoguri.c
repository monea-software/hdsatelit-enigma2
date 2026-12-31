/* WIN1112D: lanseaza o comanda cu SetErrorMode(FAILCRITICALERRORS|NOGPFAULTERRORBOX|NOOPENFILEERRORBOX) mostenit de copil:
   un DLL negasit sau o cadere ajunge numai in cod de iesire, nu ca fereastra pe ecranul omului. Folosire: fara_dialoguri.exe prog arg...
   Constructie: gcc -O2 -o fara_dialoguri.exe fara_dialoguri.c (MSYS2 ucrt64). */
#include <windows.h>
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv)
{
	char cmd[32768] = ""; STARTUPINFOA si = { sizeof si }; PROCESS_INFORMATION pi; DWORD rc = 127;
	SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
	for (int i = 1; i < argc; i++) { if (i > 1) strcat(cmd, " "); strcat(cmd, "\""); strcat(cmd, argv[i]); strcat(cmd, "\""); }
	if (argc < 2 || !CreateProcessA(NULL, cmd, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) return 127;
	WaitForSingleObject(pi.hProcess, INFINITE); GetExitCodeProcess(pi.hProcess, &rc); return (int)rc;
}
