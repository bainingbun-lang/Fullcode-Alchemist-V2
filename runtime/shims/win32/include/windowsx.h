#ifndef FCA_SHIMS_WIN32_WINDOWSX_H
#define FCA_SHIMS_WIN32_WINDOWSX_H

#include "windows.h"

#define SelectBrush(dc, brush) ((HBRUSH)SelectObject((dc), (HGDIOBJ)(brush)))
#define SelectPen(dc, pen) ((HPEN)SelectObject((dc), (HGDIOBJ)(pen)))
#define SelectFont(dc, font) ((HFONT)SelectObject((dc), (HGDIOBJ)(font)))
#define SelectBitmap(dc, bitmap) ((HBITMAP)SelectObject((dc), (HGDIOBJ)(bitmap)))
#define DeleteBrush(brush) DeleteObject((HGDIOBJ)(brush))
#define DeletePen(pen) DeleteObject((HGDIOBJ)(pen))
#define DeleteFont(font) DeleteObject((HGDIOBJ)(font))
#define DeleteBitmap(bitmap) DeleteObject((HGDIOBJ)(bitmap))
#define GetStockBrush(index) ((HBRUSH)GetStockObject(index))
#define GetStockPen(index) ((HPEN)GetStockObject(index))
#define GetStockFont(index) ((HFONT)GetStockObject(index))

#endif
