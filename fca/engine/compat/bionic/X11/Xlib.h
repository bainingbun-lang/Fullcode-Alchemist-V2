#pragma once

typedef struct _XDisplay Display;
typedef unsigned long XID;
typedef XID Window;

static inline Display *XOpenDisplay(const char *name) { (void)name; return 0; }
static inline int XMapRaised(Display *display, Window window) { (void)display; (void)window; return 0; }
static inline int XFlush(Display *display) { (void)display; return 0; }
static inline int XCloseDisplay(Display *display) { (void)display; return 0; }
