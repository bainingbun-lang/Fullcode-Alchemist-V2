#include "win32_internal.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <cwchar>
#include <iterator>
#include <memory>
#include <new>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace {

constexpr COLORREF invalid_color = static_cast<COLORREF>(-1);

struct Pixel {
    BYTE red, green, blue, alpha;
};

Pixel color_pixel(COLORREF color) {
    return {GetRValue(color), GetGValue(color), GetBValue(color), 255};
}

struct DibLayout {
    INT width = 0;
    INT height = 0;
    LONG pitch = 0;
    WORD depth = 0;
    bool bottom_up = false;
};

DibLayout dib_layout(const BITMAPINFO *info, UINT usage) {
    if (!info || usage != DIB_RGB_COLORS) {
        return {};
    }
    const auto &header = info->bmiHeader;
    if (header.biCompression != BI_RGB || (header.biBitCount != 24 && header.biBitCount != 32)
        || header.biWidth <= 0 || header.biHeight == 0 || header.biHeight == INT32_MIN) {
        return {};
    }
    const auto height = header.biHeight < 0 ? -header.biHeight : header.biHeight;
    const auto pitch = (int64_t{header.biWidth} * (header.biBitCount / 8) + 3) & ~int64_t{3};
    if (pitch > INT32_MAX || static_cast<uint64_t>(height) * pitch > SIZE_MAX) {
        return {};
    }
    return {header.biWidth, height, static_cast<LONG>(pitch), header.biBitCount, header.biHeight > 0};
}

struct Bitmap {
    DibLayout layout;
    std::vector<BYTE> pixels;
};

struct Brush {
    COLORREF color;
    bool hollow = false;
    bool device_color = false;
};

struct Pen {
    COLORREF color;
    bool hollow = false;
    bool device_color = false;
};

struct Font {
    INT height = 16;
    INT weight = FW_NORMAL;
    std::wstring face;
};

Brush stock_brushes[] = {
    {RGB(255, 255, 255)}, {RGB(192, 192, 192)}, {RGB(128, 128, 128)},
    {RGB(64, 64, 64)}, {RGB(0, 0, 0)}, {0, true},
};
Font stock_font;
Brush stock_dc_brush{0, false, true};
Pen stock_dc_pen{0, false, true};
Pen stock_pens[] = {{RGB(255, 255, 255)}, {RGB(0, 0, 0)}, {0, true}};

struct DeviceContext {
    Bitmap initial_bitmap{{1, 1, 4, 1, false}, std::vector<BYTE>(4)};
    Bitmap *bitmap;
    Brush *brush = &stock_brushes[0];
    Font *font = &stock_font;
    Pen *pen = &stock_pens[1];
    POINT position{0, 0};
    COLORREF text_color = RGB(0, 0, 0);
    COLORREF brush_color = RGB(255, 255, 255);
    COLORREF pen_color = RGB(0, 0, 0);
    INT background_mode = OPAQUE;
    INT stretch_mode = 1;

    DeviceContext() : bitmap(&initial_bitmap) {}
};

template <typename Object>
using ObjectTable = std::unordered_map<void *, std::unique_ptr<Object>>;

ObjectTable<Bitmap> bitmaps;
ObjectTable<Brush> brushes;
ObjectTable<Font> fonts;
ObjectTable<Pen> pens;
ObjectTable<DeviceContext> memory_contexts;
std::unordered_map<Uint32, DeviceContext> window_contexts;

template <typename Object>
Object *find_object(const ObjectTable<Object> &table, void *handle) {
    const auto found = table.find(handle);
    return found == table.end() ? nullptr : found->second.get();
}

template <typename Object>
Object *store_object(ObjectTable<Object> &table, Object object) {
    auto owned = std::make_unique<Object>(std::move(object));
    auto *handle = owned.get();
    table.emplace(handle, std::move(owned));
    return handle;
}

Brush *find_brush(HGDIOBJ object) {
    if (object == &stock_dc_brush) {
        return &stock_dc_brush;
    }
    for (auto &stock : stock_brushes) {
        if (object == &stock) {
            return &stock;
        }
    }
    return find_object(brushes, object);
}

Font *find_font(HGDIOBJ object) {
    return object == &stock_font ? &stock_font : find_object(fonts, object);
}

Pen *find_pen(HGDIOBJ object) {
    if (object == &stock_dc_pen) {
        return &stock_dc_pen;
    }
    for (auto &stock : stock_pens) {
        if (object == &stock) {
            return &stock;
        }
    }
    return find_object(pens, object);
}

SDL_Window *dc_window(HDC dc) {
    auto *window = fca_window(reinterpret_cast<HWND>(dc));
    return window ? window->sdl : nullptr;
}

DeviceContext *window_context(SDL_Window *window) {
    const auto id = SDL_GetWindowID(window);
    const auto found = window_contexts.find(id);
    if (found != window_contexts.end()) {
        return &found->second;
    }
    for (auto it = window_contexts.begin(); it != window_contexts.end();) {
        if (!SDL_GetWindowFromID(it->first)) {
            it = window_contexts.erase(it);
        } else {
            ++it;
        }
    }
    return &window_contexts.try_emplace(id).first->second;
}

DeviceContext *context(HDC dc) {
    if (auto *memory = find_object(memory_contexts, dc)) {
        return memory;
    }
    auto *window = dc_window(dc);
    return window ? window_context(window) : nullptr;
}

template <typename Byte>
struct Raster {
    Byte *pixels = nullptr;
    INT width = 0;
    INT height = 0;
    INT pitch = 0;
    INT pixel_bytes = 0;
    bool bottom_up = false;
    const SDL_PixelFormat *format = nullptr;
    INT first_row = 0;
    INT past_row = 0;

    bool contains(int64_t x, int64_t y) const {
        return x >= 0 && x < width && y >= first_row && y < past_row;
    }

    Byte *address(INT x, INT y) const {
        const auto row = bottom_up ? past_row - 1 - y : y - first_row;
        return pixels + size_t(row) * pitch + (pixel_bytes ? size_t(x) * pixel_bytes : 0);
    }

    Pixel read(INT x, INT y) const {
        const auto *bytes = address(x, y);
        if (!format) {
            if (!pixel_bytes) {
                const BYTE shade = bytes[0] & 0x80 ? 255 : 0;
                return {shade, shade, shade, 255};
            }
            return {bytes[2], bytes[1], bytes[0], pixel_bytes == 4 ? bytes[3] : BYTE{255}};
        }
        Uint32 value = 0;
        auto *encoded = reinterpret_cast<BYTE *>(&value);
        std::memcpy(encoded + native_offset(), bytes, pixel_bytes);
        Pixel pixel;
        SDL_GetRGBA(value, format, &pixel.red, &pixel.green, &pixel.blue, &pixel.alpha);
        return pixel;
    }

    void write(INT x, INT y, Pixel pixel) const {
        auto *bytes = address(x, y);
        if (!format) {
            if (!pixel_bytes) {
                if ((unsigned(pixel.red) + pixel.green + pixel.blue) >= 384) {
                    bytes[0] |= 0x80;
                } else {
                    bytes[0] &= 0x7f;
                }
                return;
            }
            bytes[0] = pixel.blue;
            bytes[1] = pixel.green;
            bytes[2] = pixel.red;
            if (pixel_bytes == 4) {
                bytes[3] = pixel.alpha;
            }
            return;
        }
        const auto value = SDL_MapRGBA(format, pixel.red, pixel.green, pixel.blue, pixel.alpha);
        const auto *encoded = reinterpret_cast<const BYTE *>(&value);
        std::memcpy(bytes, encoded + native_offset(), pixel_bytes);
    }

private:
    INT native_offset() const {
        return SDL_BYTEORDER == SDL_BIG_ENDIAN ? 4 - pixel_bytes : 0;
    }
};

template <typename Byte>
Raster<Byte> dib_raster(const DibLayout &layout, Byte *pixels, INT first_scan, INT lines) {
    const auto top = layout.bottom_up ? layout.height - first_scan - lines : first_scan;
    return {pixels, layout.width, layout.height, layout.pitch, layout.depth / 8, layout.bottom_up,
            nullptr, top, top + lines};
}

class DrawingTarget {
public:
    explicit DrawingTarget(HDC dc) {
        if (auto *memory = find_object(memory_contexts, dc)) {
            if (auto *bitmap = memory->bitmap) {
                raster = dib_raster(bitmap->layout, bitmap->pixels.data(), 0, bitmap->layout.height);
            }
            return;
        }
        window = fca_window(reinterpret_cast<HWND>(dc));
        if (!window) {
            return;
        }
        window_context(window->sdl);
#ifdef __ANDROID__
        surface = window->client_surface.get();
#else
        surface = SDL_GetWindowSurface(window->sdl);
#endif
        if (!surface || SDL_LockSurface(surface) != 0) {
            surface = nullptr;
            return;
        }
        raster = {static_cast<BYTE *>(surface->pixels), surface->w, surface->h, surface->pitch,
                  surface->format->BytesPerPixel, false, surface->format, 0, surface->h};
    }

    DrawingTarget(const DrawingTarget &) = delete;
    DrawingTarget &operator=(const DrawingTarget &) = delete;

    ~DrawingTarget() {
        if (surface) {
            SDL_UnlockSurface(surface);
        }
    }

    bool present() {
        if (surface) {
            SDL_UnlockSurface(surface);
            surface = nullptr;
#ifdef __ANDROID__
            return fca_present_window(*window);
#else
            return SDL_UpdateWindowSurface(window->sdl) == 0;
#endif
        }
        return raster.pixels != nullptr;
    }

    Raster<BYTE> raster;

private:
    FcaWindow *window = nullptr;
    SDL_Surface *surface = nullptr;
};

struct Axis {
    int64_t origin;
    int64_t extent;

    int64_t low() const { return std::min(origin, origin + extent); }
    int64_t high() const { return std::max(origin, origin + extent); }
    int64_t length() const { return high() - low(); }

    int64_t sample(int64_t coordinate, Axis source) const {
        const auto distance = extent > 0 ? coordinate - origin : origin - 1 - coordinate;
        const auto scaled = static_cast<uint64_t>(distance) * source.length() / length();
        const auto offset = static_cast<int64_t>(scaled);
        return source.extent > 0 ? source.origin + offset : source.origin - 1 - offset;
    }
};

template <typename Byte>
INT copy_pixels(const Raster<BYTE> &dest, Axis target_x, Axis target_y,
                const Raster<Byte> &source, Axis source_x, Axis source_y) {
    const auto left = std::max<int64_t>(0, target_x.low());
    const auto top = std::max<int64_t>(0, target_y.low());
    const auto right = std::min<int64_t>(dest.width, target_x.high());
    const auto bottom = std::min<int64_t>(dest.height, target_y.high());
    if (left >= right || top >= bottom || !source_x.extent || !source_y.extent) {
        return 0;
    }

    std::vector<Pixel> snapshot;
    if (source.pixels == dest.pixels && source_x.low() < right && source_x.high() > left
        && source_y.low() < bottom && source_y.high() > top) {
        const auto count = static_cast<uint64_t>(right - left) * (bottom - top);
        if (count > snapshot.max_size()) {
            return -1;
        }
        try {
            snapshot.resize(static_cast<size_t>(count));
        } catch (const std::bad_alloc &) {
            return -1;
        }
        for (auto y = top; y < bottom; ++y) {
            const auto sy = target_y.sample(y, source_y);
            for (auto x = left; x < right; ++x) {
                const auto sx = target_x.sample(x, source_x);
                if (source.contains(sx, sy)) {
                    snapshot[(y - top) * (right - left) + x - left] = source.read(sx, sy);
                }
            }
        }
    }

    INT rows_copied = 0;
    for (auto y = top; y < bottom; ++y) {
        const auto sy = target_y.sample(y, source_y);
        bool copied = false;
        for (auto x = left; x < right; ++x) {
            const auto sx = target_x.sample(x, source_x);
            if (source.contains(sx, sy)) {
                const auto pixel = snapshot.empty()
                    ? source.read(sx, sy) : snapshot[(y - top) * (right - left) + x - left];
                dest.write(x, y, pixel);
                copied = true;
            }
        }
        rows_copied += copied;
    }
    return rows_copied;
}

int64_t dib_source_top(DibLayout layout, INT y, int64_t height) {
    return layout.bottom_up ? int64_t{layout.height} - y - height : y;
}

constexpr uint64_t glyphs[] = {
    0x0000000000000000, 0x0404040404000400, 0x0a0a0a0000000000, 0x0a0a1f0a1f0a0a00,
    0x040f140e051e0400, 0x1919020408131300, 0x0c12140815120d00, 0x0404080000000000,
    0x0204080808040200, 0x0804020202040800, 0x00150e1f0e150000, 0x0004041f04040000,
    0x0000000000040408, 0x0000001f00000000, 0x0000000000040400, 0x0101020408101000,
    0x0e11131519110e00, 0x040c040404040e00, 0x0e11010204081f00, 0x1f02040101110e00,
    0x02060a121f020200, 0x1f101e0101110e00, 0x0608101e11110e00, 0x1f01020408080800,
    0x0e11110e11110e00, 0x0e11110f01020c00, 0x0004040004040000, 0x0004040004040800,
    0x0204081008040200, 0x00001f001f000000, 0x0804020102040800, 0x0e11010204000400,
    0x0e11171517100e00, 0x0e11111f11111100, 0x1e11111e11111e00, 0x0e11101010110e00,
    0x1e11111111111e00, 0x1f10101e10101f00, 0x1f10101e10101000, 0x0e11101711110f00,
    0x1111111f11111100, 0x0e04040404040e00, 0x0702020212120c00, 0x1112141814121100,
    0x1010101010101f00, 0x111b151511111100, 0x1119191513131100, 0x0e11111111110e00,
    0x1e11111e10101000, 0x0e11111115120d00, 0x1e11111e14121100, 0x0f10100e01011e00,
    0x1f04040404040400, 0x1111111111110e00, 0x11111111110a0400, 0x1111111515150a00,
    0x11110a040a111100, 0x11110a0404040400, 0x1f01020408101f00, 0x0e08080808080e00,
    0x1010080402010100, 0x0e02020202020e00, 0x040a110000000000, 0x0000000000001f00,
    0x0804020000000000, 0x00000e010f110f00, 0x1010161911111e00, 0x00000e1110110e00,
    0x01010d1311110f00, 0x00000e111f100e00, 0x0609081c08080800, 0x00000f11110f010e,
    0x1010161911111100, 0x04000c0404040e00, 0x020006020202120c, 0x1010121418141200,
    0x0c04040404040e00, 0x00001a1515151500, 0x0000161911111100, 0x00000e1111110e00,
    0x00001e11111e1010, 0x00000f11110f0101, 0x0000161910101000, 0x00000f100e011e00,
    0x08081c0808090600, 0x0000111111130d00, 0x00001111110a0400, 0x0000111115150a00,
    0x0000110a040a1100, 0x00001111110f010e, 0x00001f0204081f00, 0x0204040804040200,
    0x0404040404040400, 0x0804040204040800, 0x0000081502000000,
};
static_assert(std::size(glyphs) == 95);

Bitmap *find_bitmap(HGDIOBJ object) {
    for (auto &entry : memory_contexts) {
        if (object == &entry.second->initial_bitmap) {
            return &entry.second->initial_bitmap;
        }
    }
    return find_object(bitmaps, object);
}

BOOL draw_shape(HDC dc, INT left, INT top, INT right, INT bottom, bool round) {
    auto *state = context(dc);
    if (!state) {
        return FALSE;
    }
    if (left > right) {
        std::swap(left, right);
    }
    if (top > bottom) {
        std::swap(top, bottom);
    }
    DrawingTarget target(dc);
    const auto &raster = target.raster;
    if (!raster.pixels) {
        return FALSE;
    }
    const double rx = (double(right) - left) / 2, ry = (double(bottom) - top) / 2;
    const auto inside = [&](int64_t x, int64_t y) {
        if (x < left || x >= right || y < top || y >= bottom) {
            return false;
        }
        if (!round) {
            return true;
        }
        const double u = (x + 0.5 - left - rx) / rx, v = (y + 0.5 - top - ry) / ry;
        return u * u + v * v <= 1.0;
    };
    for (auto y = std::max<int64_t>(0, top); y < std::min<int64_t>(raster.height, bottom); ++y) {
        for (auto x = std::max<int64_t>(0, left); x < std::min<int64_t>(raster.width, right); ++x) {
            if (!inside(x, y)) {
                continue;
            }
            const bool edge = !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y - 1) || !inside(x, y + 1);
            if (edge && !state->pen->hollow) {
                raster.write(x, y, color_pixel(state->pen->device_color ? state->pen_color : state->pen->color));
            } else if (!state->brush->hollow) {
                raster.write(x, y, color_pixel(state->brush->device_color ? state->brush_color : state->brush->color));
            }
        }
    }
    return target.present();
}

bool glyph_pixel(WCHAR character, INT x, INT y) {
    constexpr uint64_t box = 0x1f11111111111f00;
    const auto glyph = character >= u' ' && character <= u'~' ? glyphs[character - u' '] : box;
    return (glyph >> ((7 - y) * 8) & (0x40u >> x)) != 0;
}

}

extern "C" {

HDC GetDC(HWND window) {
    const auto dc = reinterpret_cast<HDC>(window);
    auto *sdl = dc_window(dc);
    if (!sdl) {
        return nullptr;
    }
    window_context(sdl);
    return dc;
}

INT ReleaseDC(HWND, HDC) {
    return 1;
}

HDC CreateCompatibleDC(HDC dc) {
    if (dc && !find_object(memory_contexts, dc) && !dc_window(dc)) {
        return nullptr;
    }
    try {
        auto owned = std::make_unique<DeviceContext>();
        auto *state = owned.get();
        memory_contexts.emplace(state, std::move(owned));
        return reinterpret_cast<HDC>(state);
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

HBITMAP CreateDIBSection(HDC, const BITMAPINFO *info, UINT usage, void **bits, HANDLE section, DWORD) {
    if (!bits) {
        return nullptr;
    }
    *bits = nullptr;
    const auto layout = dib_layout(info, usage);
    if (!layout.width || section) {
        return nullptr;
    }
    const auto size = static_cast<size_t>(layout.pitch) * layout.height;
    if (size > std::vector<BYTE>().max_size()) {
        return nullptr;
    }
    try {
        auto *bitmap = store_object(bitmaps, Bitmap{layout, std::vector<BYTE>(size)});
        *bits = bitmap->pixels.data();
        return reinterpret_cast<HBITMAP>(bitmap);
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

HGDIOBJ SelectObject(HDC dc, HGDIOBJ object) {
    auto *state = context(dc);
    if (!state) {
        return nullptr;
    }
    if (auto *memory = find_object(memory_contexts, dc)) {
        if (object == &memory->initial_bitmap) {
            return std::exchange(memory->bitmap, &memory->initial_bitmap);
        }
        if (auto *bitmap = find_object(bitmaps, object)) {
            return std::exchange(memory->bitmap, bitmap);
        }
    }
    if (auto *brush = find_brush(object)) {
        return std::exchange(state->brush, brush);
    }
    if (auto *font = find_font(object)) {
        return std::exchange(state->font, font);
    }
    if (auto *pen = find_pen(object)) {
        return std::exchange(state->pen, pen);
    }
    return nullptr;
}

BOOL DeleteObject(HGDIOBJ object) {
    if (auto *bitmap = find_object(bitmaps, object)) {
        for (auto &entry : memory_contexts) {
            if (entry.second->bitmap == bitmap) {
                entry.second->bitmap = &entry.second->initial_bitmap;
            }
        }
        return bitmaps.erase(object) != 0;
    }
    const auto reset_selection = [object](DeviceContext &state) {
        if (state.brush == object) {
            state.brush = &stock_brushes[0];
        }
        if (state.font == object) {
            state.font = &stock_font;
        }
        if (state.pen == object) {
            state.pen = &stock_pens[1];
        }
    };
    if (find_object(brushes, object) || find_object(fonts, object) || find_object(pens, object)) {
        for (auto &entry : memory_contexts) {
            reset_selection(*entry.second);
        }
        for (auto &entry : window_contexts) {
            reset_selection(entry.second);
        }
        return brushes.erase(object) || fonts.erase(object) || pens.erase(object);
    }
    return find_brush(object) || find_font(object) || find_pen(object);
}

BOOL DeleteDC(HDC dc) {
    return memory_contexts.erase(dc) != 0;
}

BOOL BitBlt(HDC dest, INT destX, INT destY, INT width, INT height,
            HDC source, INT sourceX, INT sourceY, DWORD operation) {
    if (width < 0 || height < 0) {
        return FALSE;
    }
    return StretchBlt(dest, destX, destY, width, height, source, sourceX, sourceY, width, height, operation);
}

BOOL StretchBlt(HDC dest, INT destX, INT destY, INT destWidth, INT destHeight,
                HDC source, INT sourceX, INT sourceY, INT sourceWidth, INT sourceHeight, DWORD) {
    const auto *memory = find_object(memory_contexts, source);
    if (!memory || !memory->bitmap) {
        return FALSE;
    }
    const auto &bitmap = *memory->bitmap;
    const auto input = dib_raster(bitmap.layout, bitmap.pixels.data(), 0, bitmap.layout.height);
    DrawingTarget target(dest);
    if (!target.raster.pixels) {
        return FALSE;
    }
    return copy_pixels(target.raster, {destX, destWidth}, {destY, destHeight},
                       input, {sourceX, sourceWidth}, {sourceY, sourceHeight}) >= 0 && target.present();
}

INT SetDIBitsToDevice(HDC dc, INT destX, INT destY, DWORD width, DWORD height,
                     INT sourceX, INT sourceY, UINT startScan, UINT scanLines,
                     LPCVOID bits, const BITMAPINFO *info, UINT usage) {
    const auto layout = dib_layout(info, usage);
    if (!bits || !layout.width || startScan >= static_cast<UINT>(layout.height) || !scanLines) {
        return 0;
    }
    const auto scans = std::min(scanLines, static_cast<UINT>(layout.height) - startScan);
    const auto input = dib_raster(layout, static_cast<const BYTE *>(bits), startScan, scans);
    DrawingTarget target(dc);
    if (!target.raster.pixels) {
        return 0;
    }
    const auto rows = copy_pixels(target.raster, {destX, width}, {destY, height},
                                  input, {sourceX, width}, {dib_source_top(layout, sourceY, height), height});
    return rows >= 0 && target.present() ? rows : 0;
}

INT StretchDIBits(HDC dc, INT destX, INT destY, INT destWidth, INT destHeight,
                  INT sourceX, INT sourceY, INT sourceWidth, INT sourceHeight,
                  LPCVOID bits, const BITMAPINFO *info, UINT usage, DWORD) {
    const auto layout = dib_layout(info, usage);
    if (!bits || !layout.width) {
        return 0;
    }
    DrawingTarget target(dc);
    if (!target.raster.pixels) {
        return 0;
    }
    const auto input = dib_raster(layout, static_cast<const BYTE *>(bits), 0, layout.height);
    const auto rows = copy_pixels(target.raster, {destX, destWidth}, {destY, destHeight},
                                  input, {sourceX, sourceWidth},
                                  {dib_source_top(layout, sourceY, sourceHeight), sourceHeight});
    return rows >= 0 && target.present() ? rows : 0;
}

INT SetStretchBltMode(HDC dc, INT mode) {
    auto *state = context(dc);
    return state ? std::exchange(state->stretch_mode, mode) : 0;
}

BOOL GdiFlush() {
    bool updated = true;
    for (auto it = window_contexts.begin(); it != window_contexts.end();) {
        if (auto *window = SDL_GetWindowFromID(it->first)) {
#ifdef __ANDROID__
            auto *entry = fca_window_from_sdl(window);
            updated = entry && fca_present_window(*entry) && updated;
#else
            updated = SDL_GetWindowSurface(window) && SDL_UpdateWindowSurface(window) == 0 && updated;
#endif
            ++it;
        } else {
            it = window_contexts.erase(it);
        }
    }
    return updated;
}

HGDIOBJ GetStockObject(INT objectIndex) {
    if (objectIndex >= 0 && objectIndex < static_cast<INT>(std::size(stock_brushes))) {
        return &stock_brushes[objectIndex];
    }
    if (objectIndex >= 6 && objectIndex <= 8) {
        return &stock_pens[objectIndex - 6];
    }
    if (objectIndex == DC_BRUSH) {
        return &stock_dc_brush;
    }
    if (objectIndex == DC_PEN) {
        return &stock_dc_pen;
    }
    return objectIndex == 13 || objectIndex == 17 ? &stock_font : nullptr;
}

HBRUSH CreateSolidBrush(COLORREF color) {
    try {
        return reinterpret_cast<HBRUSH>(store_object(brushes, Brush{color}));
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

HPEN CreatePen(INT style, INT, COLORREF color) {
    try {
        return reinterpret_cast<HPEN>(store_object(pens, Pen{color, style == PS_NULL}));
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

BOOL Rectangle(HDC dc, INT left, INT top, INT right, INT bottom) {
    return draw_shape(dc, left, top, right, bottom, false);
}

BOOL Ellipse(HDC dc, INT left, INT top, INT right, INT bottom) {
    return draw_shape(dc, left, top, right, bottom, true);
}

BOOL MoveToEx(HDC dc, INT x, INT y, POINT *previous) {
    auto *state = context(dc);
    if (!state) {
        return FALSE;
    }
    if (previous) {
        *previous = state->position;
    }
    state->position = {x, y};
    return TRUE;
}

BOOL LineTo(HDC dc, INT x, INT y) {
    auto *state = context(dc);
    if (!state) {
        return FALSE;
    }
    DrawingTarget target(dc);
    const auto &raster = target.raster;
    if (!raster.pixels) {
        return FALSE;
    }
    const auto start = std::exchange(state->position, POINT{x, y});
    if (!state->pen->hollow) {
        const auto pixel = color_pixel(state->pen->device_color ? state->pen_color : state->pen->color);
        const double dx = double(x) - start.x, dy = double(y) - start.y;
        const auto steps = static_cast<int64_t>(std::max(std::abs(dx), std::abs(dy)));
        for (int64_t step = 0; step < std::min<int64_t>(steps, 1 << 16); ++step) {
            const auto px = static_cast<int64_t>(std::llround(start.x + dx * step / steps));
            const auto py = static_cast<int64_t>(std::llround(start.y + dy * step / steps));
            if (raster.contains(px, py)) {
                raster.write(static_cast<INT>(px), static_cast<INT>(py), pixel);
            }
        }
    }
    return target.present();
}

INT FillRect(HDC dc, LPCRECT rect, HBRUSH brush) {
    const auto *selected = find_brush(brush);
    if (!rect || !selected) {
        return 0;
    }
    DrawingTarget target(dc);
    const auto &raster = target.raster;
    if (!raster.pixels) {
        return 0;
    }
    if (!selected->hollow) {
        const auto left = std::max<LONG>(0, rect->left);
        const auto top = std::max<LONG>(0, rect->top);
        const auto right = std::min<LONG>(raster.width, rect->right);
        const auto bottom = std::min<LONG>(raster.height, rect->bottom);
        const auto *state = context(dc);
        const auto pixel = color_pixel(selected->device_color && state ? state->brush_color : selected->color);
        for (auto y = top; y < bottom; ++y) {
            for (auto x = left; x < right; ++x) {
                raster.write(x, y, pixel);
            }
        }
    }
    return target.present();
}

COLORREF SetPixel(HDC dc, INT x, INT y, COLORREF color) {
    DrawingTarget target(dc);
    const auto &raster = target.raster;
    if (!raster.contains(x, y)) {
        return invalid_color;
    }
    const auto pixel = color_pixel(color);
    raster.write(x, y, pixel);
    const auto stored = raster.read(x, y);
    return target.present() ? RGB(stored.red, stored.green, stored.blue) : invalid_color;
}

COLORREF GetPixel(HDC dc, INT x, INT y) {
    DrawingTarget target(dc);
    const auto &raster = target.raster;
    if (!raster.contains(x, y)) {
        return invalid_color;
    }
    const auto pixel = raster.read(x, y);
    return RGB(pixel.red, pixel.green, pixel.blue);
}

INT SetBkMode(HDC dc, INT mode) {
    auto *state = context(dc);
    return state && (mode == TRANSPARENT || mode == OPAQUE)
        ? std::exchange(state->background_mode, mode) : 0;
}

COLORREF SetTextColor(HDC dc, COLORREF color) {
    auto *state = context(dc);
    return state ? std::exchange(state->text_color, color & 0x00ffffffu) : invalid_color;
}

HFONT CreateFontW(INT height, INT, INT, INT, INT weight, DWORD, DWORD, DWORD, DWORD, DWORD,
                  DWORD, DWORD, DWORD, LPCWSTR face) {
    if (height == INT32_MIN) {
        return nullptr;
    }
    const auto magnitude = height < 0 ? -height : height;
    try {
        return reinterpret_cast<HFONT>(store_object(
            fonts, Font{magnitude ? magnitude : 16, weight, face ? face : L""}));
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

BOOL TextOutW(HDC dc, INT x, INT y, LPCWSTR text, INT length) {
    const auto *state = context(dc);
    if (!state || length < 0 || (!text && length)) {
        return FALSE;
    }
    DrawingTarget target(dc);
    const auto &raster = target.raster;
    if (!raster.pixels) {
        return FALSE;
    }
    const auto height = int64_t{state->font->height};
    const auto left = std::max<int64_t>(0, x);
    const auto top = std::max<int64_t>(0, y);
    const auto right = std::min<int64_t>(raster.width, x + length * height / 2);
    const auto bottom = std::min<int64_t>(raster.height, y + height);
    const auto ink = color_pixel(state->text_color);
    const auto background = color_pixel(stock_brushes[1].color);
    for (auto py = top; py < bottom; ++py) {
        const auto glyph_y = (py - y) * 8 / height;
        const auto past_y = std::max(glyph_y + 1, (py - y + 1) * 8 / height);
        for (auto px = left; px < right; ++px) {
            const auto offset = px - x;
            const auto index = (offset * 2 + 1) / height;
            const auto start = index * height / 2;
            const auto width = (index + 1) * height / 2 - start;
            const auto glyph_x = 2 + (offset - start) * 6 / width;
            const auto past_x = std::max(glyph_x + 1, 2 + (offset - start + 1) * 6 / width);
            bool covered = false;
            for (auto gy = glyph_y; gy < past_y; ++gy) {
                for (auto gx = glyph_x; gx < past_x; ++gx) {
                    covered |= glyph_pixel(text[index], gx, gy);
                }
            }
            if (covered) {
                raster.write(px, py, ink);
            } else if (state->background_mode == OPAQUE) {
                raster.write(px, py, background);
            }
        }
    }
    return target.present();
}

BOOL GetTextExtentPoint32W(HDC dc, LPCWSTR text, INT length, LPSIZE size) {
    const auto *state = context(dc);
    if (!state || !size || length < 0 || (!text && length)) {
        return FALSE;
    }
    const auto height = state->font->height;
    const auto width = int64_t{length} * height / 2;
    if (width > INT32_MAX) {
        return FALSE;
    }
    *size = {static_cast<LONG>(width), height};
    return TRUE;
}

INT GetObjectW(HANDLE object, INT bufferSize, LPVOID buffer) {
    auto *bitmap = find_bitmap(object);
    if (!bitmap || bufferSize < static_cast<INT>(sizeof(BITMAP)) || !buffer) {
        return 0;
    }
    const auto &layout = bitmap->layout;
    const BITMAP description{0, layout.width, layout.height, layout.pitch, 1, layout.depth,
                             bitmap->pixels.data()};
    std::memcpy(buffer, &description, sizeof(description));
    return sizeof(description);
}

HFONT CreateFontA(INT height, INT width, INT escapement, INT orientation, INT weight,
                  DWORD italic, DWORD underline, DWORD strikeOut, DWORD charSet, DWORD outPrecision,
                  DWORD clipPrecision, DWORD quality, DWORD pitchAndFamily, LPCSTR face) {
    const auto name = fca_wide_from_utf8(face, face ? std::strlen(face) : 0);
    return CreateFontW(height, width, escapement, orientation, weight, italic, underline, strikeOut,
                       charSet, outPrecision, clipPrecision, quality, pitchAndFamily, name.c_str());
}

BOOL TextOutA(HDC dc, INT x, INT y, LPCSTR text, INT length) {
    if (length < 0 || (!text && length)) {
        return FALSE;
    }
    const auto converted = fca_wide_from_utf8(text, static_cast<size_t>(length));
    return TextOutW(dc, x, y, converted.data(), static_cast<INT>(converted.size()));
}

BOOL GetTextExtentPoint32A(HDC dc, LPCSTR text, INT length, LPSIZE size) {
    if (length < 0 || (!text && length)) {
        return FALSE;
    }
    const auto converted = fca_wide_from_utf8(text, static_cast<size_t>(length));
    return GetTextExtentPoint32W(dc, converted.data(), static_cast<INT>(converted.size()), size);
}

INT GetObjectA(HANDLE object, INT bufferSize, LPVOID buffer) {
    return GetObjectW(object, bufferSize, buffer);
}

COLORREF SetDCBrushColor(HDC dc, COLORREF color) {
    auto *state = context(dc);
    return state ? std::exchange(state->brush_color, color & 0x00ffffffu) : invalid_color;
}

COLORREF SetDCPenColor(HDC dc, COLORREF color) {
    auto *state = context(dc);
    return state ? std::exchange(state->pen_color, color & 0x00ffffffu) : invalid_color;
}

HBITMAP CreateCompatibleBitmap(HDC dc, INT width, INT height) {
    if (!context(dc) || width <= 0 || height <= 0 || width > 16384 || height > 16384) {
        return nullptr;
    }
    try {
        const DibLayout layout{width, height, width * 4, 32, false};
        return reinterpret_cast<HBITMAP>(store_object(
            bitmaps, Bitmap{layout, std::vector<BYTE>(static_cast<size_t>(layout.pitch) * height)}));
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

BOOL AlphaBlend(HDC dest, INT destX, INT destY, INT destWidth, INT destHeight,
                HDC source, INT sourceX, INT sourceY, INT sourceWidth, INT sourceHeight, BLENDFUNCTION blend) {
    const auto *memory = find_object(memory_contexts, source);
    if (!memory || !memory->bitmap || blend.BlendOp != AC_SRC_OVER || destWidth <= 0 || destHeight <= 0
        || sourceWidth <= 0 || sourceHeight <= 0) {
        return FALSE;
    }
    const auto &bitmap = *memory->bitmap;
    const auto input = dib_raster(bitmap.layout, bitmap.pixels.data(), 0, bitmap.layout.height);
    DrawingTarget target(dest);
    const auto &raster = target.raster;
    if (!raster.pixels) {
        return FALSE;
    }
    const int constant = blend.SourceConstantAlpha;
    const bool per_pixel = blend.AlphaFormat & AC_SRC_ALPHA;
    for (auto y = std::max<int64_t>(0, destY); y < std::min<int64_t>(raster.height, int64_t{destY} + destHeight); ++y) {
        for (auto x = std::max<int64_t>(0, destX); x < std::min<int64_t>(raster.width, int64_t{destX} + destWidth); ++x) {
            const auto sx = sourceX + (x - destX) * sourceWidth / destWidth;
            const auto sy = sourceY + (y - destY) * sourceHeight / destHeight;
            if (!input.contains(sx, sy) || !raster.contains(x, y)) {
                continue;
            }
            const auto top = input.read(sx, sy);
            auto pixel = raster.read(x, y);
            const int keep = 255 - (per_pixel ? top.alpha * constant / 255 : constant);
            const auto mix = [&](BYTE over, BYTE under) {
                return static_cast<BYTE>(std::min(255, (over * constant + under * keep) / 255));
            };
            pixel = {mix(top.red, pixel.red), mix(top.green, pixel.green), mix(top.blue, pixel.blue), 255};
            raster.write(x, y, pixel);
        }
    }
    return target.present();
}

// shortcut: no word wrap and no clipping to the rectangle; add them when a program's text overflows.
INT DrawTextW(HDC dc, LPCWSTR text, INT length, RECT *rect, UINT format) {
    const auto *state = context(dc);
    if (!state || !text || !rect) {
        return 0;
    }
    const size_t count = length < 0 ? std::wcslen(text) : static_cast<size_t>(length);
    std::vector<std::wstring> lines(1);
    for (size_t index = 0; index < count; ++index) {
        wchar_t character = text[index];
        if (character == L'\n' && !(format & DT_SINGLELINE)) {
            lines.emplace_back();
            continue;
        }
        if (character == L'\r' || character == L'\n') {
            continue;
        }
        if (character == L'&' && !(format & DT_NOPREFIX)) {
            if (++index >= count) {
                break;
            }
            character = text[index];
        }
        lines.back() += character;
    }
    const INT height = state->font->height;
    const INT total = height * static_cast<INT>(lines.size());
    const auto width = [height](const std::wstring &line) { return static_cast<INT>(line.size()) * height / 2; };
    if ((format & DT_END_ELLIPSIS) && (format & DT_SINGLELINE) && !(format & DT_CALCRECT)
        && width(lines[0]) > rect->right - rect->left) {
        const INT fits = std::max<INT>(0, (rect->right - rect->left) * 2 / height - 3);
        lines[0] = lines[0].substr(0, fits) + L"...";
    }
    if (format & DT_CALCRECT) {
        INT widest = 0;
        for (const auto &line : lines) {
            widest = std::max(widest, width(line));
        }
        rect->right = rect->left + widest;
        rect->bottom = rect->top + total;
        return total;
    }
    INT y = rect->top;
    if (format & DT_SINGLELINE) {
        if (format & DT_VCENTER) {
            y += (rect->bottom - rect->top - total) / 2;
        } else if (format & DT_BOTTOM) {
            y = rect->bottom - total;
        }
    }
    for (const auto &line : lines) {
        INT x = rect->left;
        if (format & DT_CENTER) {
            x += (rect->right - rect->left - width(line)) / 2;
        } else if (format & DT_RIGHT) {
            x = rect->right - width(line);
        }
        TextOutW(dc, x, y, line.c_str(), static_cast<INT>(line.size()));
        y += height;
    }
    return y - rect->top;
}

INT DrawTextA(HDC dc, LPCSTR text, INT length, RECT *rect, UINT format) {
    if (!text) {
        return 0;
    }
    const auto converted = fca_wide_from_utf8(text, length < 0 ? std::strlen(text) : static_cast<size_t>(length));
    return DrawTextW(dc, converted.data(), static_cast<INT>(converted.size()), rect, format);
}

}
