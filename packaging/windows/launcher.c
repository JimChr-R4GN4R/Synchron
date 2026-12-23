/* Synchron.exe - starts runtime\python\Synchron.exe runtime\app\launch.py without a console.
 * Unicode-safe (paths with Greek letters), passes its own arguments through
 * (e.g. a .synchronproj file opened with / dropped on Synchron.exe). */
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>

static const wchar_t *skip_program_name(const wchar_t *cmd) {
    if (*cmd == L'"') {
        cmd++;
        while (*cmd && *cmd != L'"') cmd++;
        if (*cmd == L'"') cmd++;
    } else {
        while (*cmd && *cmd != L' ' && *cmd != L'\t') cmd++;
    }
    while (*cmd == L' ' || *cmd == L'\t') cmd++;
    return cmd;
}

static void fail(const wchar_t *msg, const wchar_t *path) {
    wchar_t buf[2048];
    _snwprintf(buf, 2047, L"%s\n\n%s", msg, path);
    buf[2047] = 0;
    MessageBoxW(NULL, buf, L"Synchron", MB_ICONERROR | MB_OK);
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, LPWSTR lpCmdLine, int nShow) {
    (void)hInst; (void)hPrev; (void)lpCmdLine; (void)nShow;
    wchar_t exe[MAX_PATH * 4];
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH * 4);
    if (n == 0 || n >= MAX_PATH * 4) return 1;
    wchar_t *slash = wcsrchr(exe, L'\\');
    if (!slash) return 1;
    *slash = 0; /* exe now holds the folder */

    wchar_t python[MAX_PATH * 4], script[MAX_PATH * 4], appdir[MAX_PATH * 4], bin[MAX_PATH * 4], pydir[MAX_PATH * 4];
    _snwprintf(python, MAX_PATH * 4, L"%s\\runtime\\python\\Synchron.exe", exe);
    _snwprintf(script, MAX_PATH * 4, L"%s\\runtime\\app\\launch.py", exe);
    _snwprintf(appdir, MAX_PATH * 4, L"%s\\runtime\\app", exe);
    _snwprintf(bin, MAX_PATH * 4, L"%s\\runtime\\bin", exe);
    _snwprintf(pydir, MAX_PATH * 4, L"%s\\runtime\\python", exe);

    if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES) {
        fail(L"Missing file (keep Synchron.exe next to the \"runtime\" folder):\n"
             L"\x039B\x03B5\x03AF\x03C0\x03B5\x03B9 \x03B1\x03C1\x03C7\x03B5\x03AF\x03BF:", python);
        return 1;
    }

    /* PATH = runtime\bin;runtime\python;<old PATH> so ffmpeg/ffprobe are found */
    DWORD oldlen = GetEnvironmentVariableW(L"PATH", NULL, 0);
    size_t newlen = oldlen + wcslen(bin) + wcslen(pydir) + 4;
    wchar_t *path = (wchar_t *)HeapAlloc(GetProcessHeap(), 0, newlen * sizeof(wchar_t));
    if (!path) return 1;
    int k = _snwprintf(path, newlen, L"%s;%s;", bin, pydir);
    if (oldlen > 0) GetEnvironmentVariableW(L"PATH", path + k, (DWORD)(newlen - k));
    SetEnvironmentVariableW(L"PATH", path);
    SetEnvironmentVariableW(L"PYTHONNOUSERSITE", L"1");
    SetEnvironmentVariableW(L"PYTHONHOME", NULL);
    SetEnvironmentVariableW(L"PYTHONPATH", NULL);

    const wchar_t *args = skip_program_name(GetCommandLineW());
    size_t cmdlen = wcslen(python) + wcslen(script) + wcslen(args) + 32;
    wchar_t *cmd = (wchar_t *)HeapAlloc(GetProcessHeap(), 0, cmdlen * sizeof(wchar_t));
    if (!cmd) return 1;
    _snwprintf(cmd, cmdlen, L"\"%s\" -s -E \"%s\" %s", python, script, args);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    ZeroMemory(&pi, sizeof(pi));
    if (!CreateProcessW(python, cmd, NULL, NULL, FALSE, 0, NULL, appdir, &si, &pi)) {
        fail(L"Could not start Synchron / \x0394\x03B5\x03BD \x03BE\x03B5\x03BA\x03AF\x03BD\x03B7\x03C3\x03B5 \x03C4\x03BF Synchron:", python);
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
