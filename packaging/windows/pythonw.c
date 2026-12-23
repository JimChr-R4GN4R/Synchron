/* runtime\python\Synchron.exe - the same as Python's pythonw.exe, but with Synchron's name and icon,
 * which is what the Task Manager shows. */
#include <stdlib.h>
#include <windows.h>

__declspec(dllimport) int Py_Main(int argc, wchar_t **argv);

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, LPWSTR lpCmdLine, int nShow) {
    return Py_Main(__argc, __wargv);
}
