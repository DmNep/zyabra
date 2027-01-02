// Tiny C shim for the Blood port: global handles for C callbacks and field
// readers for Win32 structs (KBDLLHOOKSTRUCT). The logic lives in Blood.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>

static uint64_t g_state = 0;
static uint64_t g_dict = 0;

int zyabra_set_state(uint64_t v) { g_state = v; return 0; }
uint64_t zyabra_get_state(void) { return g_state; }
int zyabra_set_dict(uint64_t v) { g_dict = v; return 0; }
uint64_t zyabra_get_dict(void) { return g_dict; }

uint32_t zyabra_kbd_vk(intptr_t p) { return ((const KBDLLHOOKSTRUCT *)p)->vkCode; }
uint32_t zyabra_kbd_scan(intptr_t p) { return ((const KBDLLHOOKSTRUCT *)p)->scanCode; }
uint32_t zyabra_kbd_flags(intptr_t p) { return ((const KBDLLHOOKSTRUCT *)p)->flags; }
uint64_t zyabra_kbd_extra(intptr_t p) { return (uint64_t)((const KBDLLHOOKSTRUCT *)p)->dwExtraInfo; }

// Exported Blood callbacks, declared here so C can take their address.
extern int64_t zyabra_keyboard_proc(int32_t, uintptr_t, intptr_t);
extern int64_t zyabra_mouse_proc(int32_t, uintptr_t, intptr_t);
uint64_t zyabra_keyboard_proc_ptr(void) { return (uint64_t)(uintptr_t)&zyabra_keyboard_proc; }
uint64_t zyabra_mouse_proc_ptr(void) { return (uint64_t)(uintptr_t)&zyabra_mouse_proc; }

#include <stdio.h>
int zyabra_log_u64(uint64_t v) {
    FILE *f = fopen("C:\\Users\\term-17\\Documents\\deepseek-harness\\default-workspace\\blood-exp\\logs\\hooklog.txt", "a");
    if (f) { fprintf(f, "%llu\n", (unsigned long long)v); fclose(f); }
    return 0;
}

int64_t zyabra_call_kbd(int32_t c, uint64_t w, int64_t l) { return zyabra_keyboard_proc(c, w, l); }

uint64_t zyabra_make_window(void) {
    WNDCLASSEXW wc = {0};
    wc.cbSize = sizeof(wc); wc.lpfnWndProc = DefWindowProcW; wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = L"ZyabraBloodMessage";
    RegisterClassExW(&wc);
    HWND h = CreateWindowExW(0, L"ZyabraBloodMessage", L"", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, GetModuleHandleW(NULL), NULL);
    return (uint64_t)(uintptr_t)h;
}

uint64_t zyabra_install_kbd(void) { return (uint64_t)(uintptr_t)SetWindowsHookExW(WH_KEYBOARD_LL, (HOOKPROC)zyabra_keyboard_proc, GetModuleHandleW(NULL), 0); }
uint64_t zyabra_install_mouse(void) { return (uint64_t)(uintptr_t)SetWindowsHookExW(WH_MOUSE_LL, (HOOKPROC)zyabra_mouse_proc, GetModuleHandleW(NULL), 0); }

int zyabra_pump(void) {
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    return 0;
}

static LRESULT CALLBACK zyabra_c_probe_proc(int nCode, WPARAM wParam, LPARAM lParam) {
    FILE *f = fopen("C:\\Users\\term-17\\Documents\\deepseek-harness\\default-workspace\\blood-exp\\logs\\cprobe.txt", "a");
    if (f) { fprintf(f, "C key %llu\n", (unsigned long long)wParam); fclose(f); }
    return CallNextHookEx(NULL, nCode, wParam, lParam);
}
uint64_t zyabra_install_probe(void) { return (uint64_t)(uintptr_t)SetWindowsHookExW(WH_KEYBOARD_LL, zyabra_c_probe_proc, GetModuleHandleW(NULL), 0); }
