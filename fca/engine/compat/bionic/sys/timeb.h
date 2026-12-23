#pragma once
#include <time.h>
struct timeb {
    time_t time;
    unsigned short millitm;
    short timezone;
    short dstflag;
};
static inline int ftime(struct timeb *value) {
    struct timespec now;
    if (clock_gettime(CLOCK_REALTIME, &now))
        return -1;
    value->time = now.tv_sec;
    value->millitm = (unsigned short)(now.tv_nsec / 1000000);
    value->timezone = value->dstflag = 0;
    return 0;
}
