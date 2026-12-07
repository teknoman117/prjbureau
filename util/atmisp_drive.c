// Driver for the vendor programming software (Atmel ATMISP 7.3) under wine, for util.atmisp:
// opens a chain file in it, selects "Write SVF file", sets the SVF options, presses "Run",
// answers its message boxes and records them and its log pane. It addresses the controls by
// the IDs the running window has: `atmisp_drive.exe --controls` lists every window of the
// program with its ID, class and caption, as a window inspector shows them, and the driver
// refuses a window whose controls differ from those listed in CONTROLS below. Which controls to use
// was worked out by hand in the running software (docs/tools/atmisp.rst: "How these were found").
//
// usage: atmisp_drive.exe <chain.chn> <out.svf> <C|D> <statereset 0|1> <tck_us> [ATMISP.exe]
//        atmisp_drive.exe --controls <out.txt> [ATMISP.exe]
// (the program's path defaults to C:\vendor\ATMISP.exe, where util.runner puts it; it is started
// in its own directory)
// Build: i686-w64-mingw32-gcc -O1 -o atmisp_drive.exe atmisp_drive.c -luser32
#include <windows.h>
#include <stdio.h>
#include <string.h>

static DWORD g_pid;
static HWND g_main;

static BOOL CALLBACK find_main(HWND h, LPARAM lp) {
    DWORD pid; GetWindowThreadProcessId(h, &pid);
    if (pid != g_pid || !IsWindowVisible(h)) return TRUE;
    // main frame contains the form view, which has control 1007 (Run) somewhere below
    HWND run = NULL;
    HWND c = GetWindow(h, GW_CHILD);
    while (c) {
        if (GetDlgItem(c, 1007)) { run = GetDlgItem(c, 1007); break; }
        HWND cc = GetWindow(c, GW_CHILD);
        while (cc) { if (GetDlgItem(cc, 1007)) { run = GetDlgItem(cc, 1007); break; } cc = GetWindow(cc, GW_HWNDNEXT); }
        if (run) break;
        c = GetWindow(c, GW_HWNDNEXT);
    }
    if (run) { g_main = GetParent(run); return FALSE; }
    return TRUE;
}

static char g_msg[4096];
static int g_nmsg;
static HWND g_box;

static BOOL CALLBACK find_box(HWND h, LPARAM lp) {
    DWORD pid; GetWindowThreadProcessId(h, &pid);
    if (pid != g_pid || !IsWindowVisible(h)) return TRUE;
    char cls[64]; GetClassNameA(h, cls, sizeof cls);
    if (strcmp(cls, "#32770") == 0 && GetDlgItem(h, 0xFFFF) != NULL) { g_box = h; return FALSE; }
    return TRUE;
}

static BOOL CALLBACK collect_text(HWND h, LPARAM lp) {
    char cls[64], t[2048]; GetClassNameA(h, cls, sizeof cls);
    if (strcmp(cls, "Static") == 0) {
        { WCHAR w[2048]; GetWindowTextW(h, w, 2048); WideCharToMultiByte(CP_UTF8, 0, w, -1, t, sizeof t, NULL, NULL); }
        if (t[0]) { strncat(g_msg, t, sizeof g_msg - strlen(g_msg) - 2); strcat(g_msg, " "); }
    }
    return TRUE;
}

// Dismiss any message box; returns 1 if one was handled. Text is printed.
static int pump_boxes(int answer_yes) {
    g_box = NULL;
    EnumWindows(find_box, 0);
    if (!g_box) return 0;
    g_msg[0] = 0;
    EnumChildWindows(g_box, collect_text, 0);
    for (char *p = g_msg; *p; p++) if (*p == '\n' || *p == '\r') *p = ' ';
    printf("MSGBOX: %s\n", g_msg); fflush(stdout);
    g_nmsg++;
    int id = IDOK;
    if (GetDlgItem(g_box, IDYES)) id = answer_yes ? IDYES : IDNO;
    else if (!GetDlgItem(g_box, IDOK) && GetDlgItem(g_box, IDCANCEL)) id = IDCANCEL;
    PostMessageA(g_box, WM_COMMAND, MAKEWPARAM(id, BN_CLICKED), (LPARAM)GetDlgItem(g_box, id));
    Sleep(300);
    return 1;
}

// The controls the driver uses, as `atmisp_drive.exe --controls` lists them for ATMISP 7.3 (ID, class,
// caption; NULL: none). A different program or version is refused rather than driven blindly.
static const struct { int id; const char *cls; const WCHAR *caption; } CONTROLS[] = {
    {1007, "Button", L"Run"}, {1013, "ListBox", NULL}, {1019, "Edit", NULL},
    {1020, "Button", L"Write SVF file"}, {1022, "ComboBox", NULL}, {1023, "Edit", NULL},
    {1024, "Button", L"Use state reset"},
};

static int check_controls(HWND dlg) {
    int ok = 1;
    for (unsigned i = 0; i < sizeof CONTROLS / sizeof CONTROLS[0]; i++) {
        HWND h = GetDlgItem(dlg, CONTROLS[i].id);
        char cls[64] = ""; WCHAR w[256] = L"";
        if (h) { GetClassNameA(h, cls, sizeof cls); GetWindowTextW(h, w, 256); }
        if (!h || strcmp(cls, CONTROLS[i].cls) != 0 || (CONTROLS[i].caption && wcscmp(w, CONTROLS[i].caption) != 0)) {
            printf("ERROR: control %d is not the expected %s\n", CONTROLS[i].id, CONTROLS[i].cls);
            ok = 0;
        }
    }
    return ok;
}

static void click(HWND dlg, int id) {
    HWND b = GetDlgItem(dlg, id);
    SendMessageA(dlg, WM_COMMAND, MAKEWPARAM(id, BN_CLICKED), (LPARAM)b);
}

// the directory of a program's path (where it is started, as from its own folder)
static void dir_of(const char *exe, char *dir, int n) {
    snprintf(dir, n, "%s", exe);
    char *slash = strrchr(dir, '\\');
    if (slash) *slash = 0; else snprintf(dir, n, ".");
}

// --controls: every window of the running program, as a window inspector shows them
static void wtext(HWND h, char *out, int n) {
    WCHAR w[512]; GetWindowTextW(h, w, 512);
    WideCharToMultiByte(CP_UTF8, 0, w, -1, out, n, NULL, NULL);
    for (char *p = out; *p; p++) if (*p == '\n' || *p == '\r' || *p == '\t') *p = ' ';
}

static void list_tree(HWND h, int depth) {
    char cls[64], t[1024]; RECT r;
    GetClassNameA(h, cls, sizeof cls); wtext(h, t, sizeof t); GetWindowRect(h, &r);
    printf("%*s%d\t%s\t%08lx\t%ld,%ld %ldx%ld\t\"%s\"", depth * 2, "", GetDlgCtrlID(h), cls,
           (unsigned long)GetWindowLongA(h, GWL_STYLE), r.left, r.top, r.right - r.left, r.bottom - r.top, t);
    if (strcmp(cls, "ComboBox") == 0) {
        int n = SendMessageW(h, CB_GETCOUNT, 0, 0);
        for (int i = 0; i < n; i++) {
            WCHAR w[256]; char item[512];
            if (SendMessageW(h, CB_GETLBTEXTLEN, i, 0) >= 255) continue;
            SendMessageW(h, CB_GETLBTEXT, i, (LPARAM)w);
            WideCharToMultiByte(CP_UTF8, 0, w, -1, item, sizeof item, NULL, NULL);
            printf(" [%d]=\"%s\"", i, item);
        }
    }
    printf("\n");
    for (HWND c = GetWindow(h, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) list_tree(c, depth + 1);
}

static BOOL CALLBACK list_top(HWND h, LPARAM lp) {
    DWORD pid; GetWindowThreadProcessId(h, &pid);
    if (pid == g_pid && IsWindowVisible(h)) list_tree(h, 0);
    return TRUE;
}

static int list_controls(const char *out, const char *exe) {
    freopen(out, "w", stdout);
    char cmd[1024];
    snprintf(cmd, sizeof cmd, "\"%s\"", exe);
    STARTUPINFOA si = {sizeof si}; PROCESS_INFORMATION pi; char dir[1024];
    dir_of(exe, dir, sizeof dir);
    if (!CreateProcessA(NULL, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) { printf("ERROR: CreateProcess %lu\n", GetLastError()); return 1; }
    g_pid = pi.dwProcessId;
    WaitForInputIdle(pi.hProcess, 10000);
    Sleep(3000);
    printf("# id\tclass\tstyle\tscreen rect\tcaption [combo items]\n");
    EnumWindows(list_top, 0);
    fflush(stdout);
    TerminateProcess(pi.hProcess, 0);
    return 0;
}

int main(int argc, char **argv) {
    if (argc >= 3 && strcmp(argv[1], "--controls") == 0)
        return list_controls(argv[2], argc > 3 ? argv[3] : "C:\\vendor\\ATMISP.exe");
    if (argc < 6) { fprintf(stderr, "usage: atmisp_drive chn svf C|D statereset tck [exe]\n       atmisp_drive --controls out.txt [exe]\n"); return 2; }
    { char lp[1100]; snprintf(lp, sizeof lp, "%s.log", argv[2]); freopen(lp, "w", stdout); }
    const char *exe = argc > 6 ? argv[6] : "C:\\vendor\\ATMISP.exe";
    char cmd[1024];
    snprintf(cmd, sizeof cmd, "\"%s\" \"%s\"", exe, argv[1]);
    STARTUPINFOA si = {sizeof si}; PROCESS_INFORMATION pi; char dir[1024];
    dir_of(exe, dir, sizeof dir);
    if (!CreateProcessA(NULL, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) { printf("ERROR: CreateProcess %lu\n", GetLastError()); return 1; }
    g_pid = pi.dwProcessId;
    WaitForInputIdle(pi.hProcess, 10000);

    for (int i = 0; i < 200 && !g_main; i++) {
        while (pump_boxes(0)) {}
        EnumWindows(find_main, 0);
        if (!g_main) Sleep(100);
    }
    if (!g_main) { printf("ERROR: main window not found\n"); TerminateProcess(pi.hProcess, 1); return 1; }
    Sleep(500);
    while (pump_boxes(0)) {}
    if (!check_controls(g_main)) { fflush(stdout); TerminateProcess(pi.hProcess, 1); return 1; }

    // SVF checkbox
    HWND chk = GetDlgItem(g_main, 1020);
    if (SendMessageA(chk, BM_GETCHECK, 0, 0) != BST_CHECKED) { SendMessageA(chk, BM_SETCHECK, BST_CHECKED, 0); click(g_main, 1020); }
    while (pump_boxes(0)) {}
    SetDlgItemTextA(g_main, 1019, argv[2]);
    // version combo: the item "Revision C" or "Revision D"
    HWND cb = GetDlgItem(g_main, 1022);
    int n, sel = SendMessageW(cb, CB_FINDSTRINGEXACT, (WPARAM)-1,
                              (LPARAM)(argv[3][0] == 'D' ? L"Revision D" : L"Revision C"));
    if (sel < 0) { printf("ERROR: revision not found\n"); fflush(stdout); TerminateProcess(pi.hProcess, 1); return 1; }
    printf("REVISION: item %d\n", sel);
    SendMessageA(cb, CB_SETCURSEL, sel, 0);
    SendMessageA(g_main, WM_COMMAND, MAKEWPARAM(1022, CBN_SELCHANGE), (LPARAM)cb);
    while (pump_boxes(0)) {}
    HWND sr = GetDlgItem(g_main, 1024);
    int want = atoi(argv[4]) ? BST_CHECKED : BST_UNCHECKED;
    if (SendMessageA(sr, BM_GETCHECK, 0, 0) != want) { SendMessageA(sr, BM_SETCHECK, want, 0); click(g_main, 1024); }
    SetDlgItemTextA(g_main, 1023, argv[5]);
    SendMessageA(g_main, WM_COMMAND, MAKEWPARAM(1023, EN_CHANGE), (LPARAM)GetDlgItem(g_main, 1023));
    SendMessageA(g_main, WM_COMMAND, MAKEWPARAM(1023, EN_KILLFOCUS), (LPARAM)GetDlgItem(g_main, 1023));
    while (pump_boxes(0)) {}

    char t[1024];
    GetDlgItemTextA(g_main, 1019, t, sizeof t); printf("STATE: svf='%s' chk=%ld rev=%ld sr=%ld\n", t,
        (long)SendMessageA(chk, BM_GETCHECK, 0, 0), (long)SendMessageA(cb, CB_GETCURSEL, 0, 0), (long)SendMessageA(sr, BM_GETCHECK, 0, 0));
    fflush(stdout);

    PostMessageA(g_main, WM_COMMAND, MAKEWPARAM(1007, BN_CLICKED), (LPARAM)GetDlgItem(g_main, 1007));
    // wait for completion: a message box appears at the end
    DWORD start = GetTickCount(), last_change = GetTickCount();
    LONGLONG last_size = -1;
    int got = 0;
    while (GetTickCount() - start < 90000) {
        if (pump_boxes(1)) { got = 1; last_change = GetTickCount(); continue; }
        WIN32_FILE_ATTRIBUTE_DATA fa;
        LONGLONG sz = -1;
        if (GetFileAttributesExA(argv[2], GetFileExInfoStandard, &fa)) sz = ((LONGLONG)fa.nFileSizeHigh << 32) | fa.nFileSizeLow;
        if (sz != last_size) { last_size = sz; last_change = GetTickCount(); }
        else if (GetTickCount() - last_change > 4000 && IsWindowEnabled(GetDlgItem(g_main, 1007))) { got = 2; break; }
        Sleep(100);
    }
    printf("DONE: how=%d ms=%lu size=%lld\n", got, GetTickCount() - start, last_size);
    // dump transcript listbox (wide API: ANSI text is mangled under wine)
    HWND lb = GetDlgItem(g_main, 1013);
    n = SendMessageW(lb, LB_GETCOUNT, 0, 0);
    for (int i = 0; i < n; i++) {
        WCHAR wl[2048]; char line[4096];
        int len = SendMessageW(lb, LB_GETTEXTLEN, i, 0);
        if (len >= 2047) continue;
        SendMessageW(lb, LB_GETTEXT, i, (LPARAM)wl);
        WideCharToMultiByte(CP_UTF8, 0, wl, -1, line, sizeof line, NULL, NULL);
        printf("LOG: %s\n", line);
    }
    fflush(stdout);
    TerminateProcess(pi.hProcess, 0);
    return 0;
}
