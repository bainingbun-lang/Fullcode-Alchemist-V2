#ifndef FCA_SHIMS_WIN32_MMSYSTEM_H
#define FCA_SHIMS_WIN32_MMSYSTEM_H

#include "windows.h"

extern "C" {
using TIMECALLBACK = void(UINT, UINT, DWORD_PTR, DWORD_PTR, DWORD_PTR);
using LPTIMECALLBACK = TIMECALLBACK *;

MMRESULT waveOutOpen(LPHWAVEOUT out, UINT deviceId, LPCWAVEFORMATEX format,
                     DWORD_PTR callback, DWORD_PTR instance, DWORD flags);
MMRESULT waveOutClose(HWAVEOUT out);
MMRESULT waveOutPrepareHeader(HWAVEOUT out, LPWAVEHDR header, UINT size);
MMRESULT waveOutUnprepareHeader(HWAVEOUT out, LPWAVEHDR header, UINT size);
MMRESULT waveOutWrite(HWAVEOUT out, LPWAVEHDR header, UINT size);
MMRESULT waveOutReset(HWAVEOUT out);
MMRESULT timeSetEvent(UINT delay, UINT resolution, LPTIMECALLBACK callback, DWORD_PTR user, UINT event);
MMRESULT timeKillEvent(UINT timerId);
MMRESULT timeBeginPeriod(UINT period);
MMRESULT timeEndPeriod(UINT period);
DWORD timeGetTime();
MCIERROR mciSendStringW(LPCWSTR command, LPWSTR result, UINT resultLength, HWND callback);
}

#endif
