/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * Native command-line entry point. The package implementation is Python. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
#include <wchar.h>

static int quoted(wchar_t *out, size_t cap, const wchar_t *arg) {
    size_t n = wcslen(out);
    if (n + 4 >= cap) return 0;
    out[n++] = L' '; out[n++] = L'"';
    while (*arg) {
        unsigned slash = 0;
        while (*arg == L'\\') { ++slash; ++arg; }
        unsigned count = (*arg == L'"' || !*arg) ? slash * 2 : slash;
        if (n + count + 4 >= cap) return 0;
        while (count--) out[n++] = L'\\';
        if (!*arg) break;
        if (*arg == L'"') out[n++] = L'\\';
        out[n++] = *arg++;
    }
    out[n++] = L'"'; out[n] = 0;
    return 1;
}

int wmain(void) {
    wchar_t bin[32768], python[32768], module[32768], command[32768] = L"";
    if (!GetEnvironmentVariableW(L"HDS_DLL_DIR", bin, 32768)) return 127;
    swprintf(python, 32768, L"%ls\\python.exe", bin);
    if (!GetEnvironmentVariableW(L"PYTHONPATH", module, 32768)) return 127;
    if (wcslen(module) + 35 >= 32768) return 127;
    wcscat(module, L"\\Components\\HdsOpkgWindows.py");
    int argc;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv || !quoted(command, 32768, python) || !quoted(command, 32768, L"-u") ||
        !quoted(command, 32768, module)) return 127;
    for (int i = 1; i < argc; ++i) if (!quoted(command, 32768, argv[i])) return 127;
    LocalFree(argv);
    STARTUPINFOW startup = { sizeof startup };
    PROCESS_INFORMATION process;
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    SetEnvironmentVariableW(L"HDS_OPKG_CLI", L"1");
    if (!CreateProcessW(python, command + 1, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &startup, &process)) {
        fprintf(stderr, "opkg-win: CreateProcess failed: %lu\n", GetLastError());
        return 127;
    }
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hThread); CloseHandle(process.hProcess);
    return (int)code;
}
