/* Android has no smart card service: every call says so and the program carries on without card readers. */
#include <winscard.h>

#define NONE ((LONG)SCARD_E_NO_SERVICE)
const SCARD_IO_REQUEST g_rgSCardT0Pci, g_rgSCardT1Pci, g_rgSCardRawPci;

LONG SCardEstablishContext(DWORD s, LPCVOID a, LPCVOID b, LPSCARDCONTEXT c) { return NONE; }
LONG SCardReleaseContext(SCARDCONTEXT c) { return NONE; }
LONG SCardIsValidContext(SCARDCONTEXT c) { return NONE; }
LONG SCardConnect(SCARDCONTEXT c, LPCSTR r, DWORD s, DWORD p, LPSCARDHANDLE h, LPDWORD a) { return NONE; }
LONG SCardReconnect(SCARDHANDLE h, DWORD s, DWORD p, DWORD i, LPDWORD a) { return NONE; }
LONG SCardDisconnect(SCARDHANDLE h, DWORD d) { return NONE; }
LONG SCardBeginTransaction(SCARDHANDLE h) { return NONE; }
LONG SCardEndTransaction(SCARDHANDLE h, DWORD d) { return NONE; }
LONG SCardStatus(SCARDHANDLE h, LPSTR n, LPDWORD nl, LPDWORD s, LPDWORD p, LPBYTE a, LPDWORD al) { return NONE; }
LONG SCardTransmit(SCARDHANDLE h, const SCARD_IO_REQUEST *s, LPCBYTE b, DWORD l, SCARD_IO_REQUEST *r, LPBYTE o,
                   LPDWORD ol) { return NONE; }
LONG SCardListReaders(SCARDCONTEXT c, LPCSTR g, LPSTR r, LPDWORD l) { return NONE; }
LONG SCardGetStatusChange(SCARDCONTEXT c, DWORD t, SCARD_READERSTATE *s, DWORD n) { return NONE; }
LONG SCardCancel(SCARDCONTEXT c) { return NONE; }
LONG SCardFreeMemory(SCARDCONTEXT c, LPCVOID m) { return NONE; }
LONG SCardControl(SCARDHANDLE h, DWORD k, LPCVOID i, DWORD il, LPVOID o, DWORD ol, LPDWORD n) { return NONE; }
LONG SCardGetAttrib(SCARDHANDLE h, DWORD a, LPBYTE v, LPDWORD l) { return NONE; }
const char *pcsc_stringify_error(const LONG code) { return "no smart card service on Android"; }
