#include <stdio.h>
#include <string.h>
#include <X11/Xlib.h>
#include <X11/XKBlib.h>

int main(int argc, char **argv) {
    Display *dpy = XOpenDisplay(NULL);
    if (!dpy) {
        fprintf(stderr, "no display\n");
        return 2;
    }
    if (argc > 1 && strcmp(argv[1], "unfocus") == 0) {
        Window root = DefaultRootWindow(dpy);
        XSetInputFocus(dpy, root, RevertToPointerRoot, CurrentTime);
        XFlush(dpy);
        return 0;
    }
    if (argc > 1 && strcmp(argv[1], "focus") == 0) {
        Window focus;
        int revert;
        XGetInputFocus(dpy, &focus, &revert);
        printf("%lu\n", (unsigned long)focus);
        return 0;
    }
    if (argc > 1 && argv[1][0] >= '0' && argv[1][0] <= '3' && argv[1][1] == '\0') {
        if (!XkbLockGroup(dpy, XkbUseCoreKbd, (unsigned)(argv[1][0] - '0'))) {
            fprintf(stderr, "cannot lock group\n");
            return 4;
        }
        XFlush(dpy);
        return 0;
    }
    XkbStateRec state;
    if (XkbGetState(dpy, XkbUseCoreKbd, &state) != Success) {
        fprintf(stderr, "no xkb state\n");
        return 3;
    }
    printf("%u\n", (unsigned)state.group);
    return 0;
}
