#include <android/log.h>
#include <android/native_activity.h>
#include <android/native_window.h>
#include <android/native_window_jni.h>
#include <stdint.h>
#include <string.h>

#define LOG_TAG "FullCodeSmoke"
#define MESSAGE "Hola mundo"

static const uint8_t *glyph(char c) {
    static const uint8_t H[] = {17,17,17,31,17,17,17};
    static const uint8_t O[] = {14,17,17,17,17,17,14};
    static const uint8_t L[] = {16,16,16,16,16,16,31};
    static const uint8_t A[] = {14,17,17,31,17,17,17};
    static const uint8_t M[] = {17,27,21,21,17,17,17};
    static const uint8_t U[] = {17,17,17,17,17,17,14};
    static const uint8_t N[] = {17,25,25,21,19,19,17};
    static const uint8_t D[] = {30,17,17,17,17,17,30};
    switch (c) {
        case 'H': return H; case 'O': return O; case 'L': return L; case 'A': return A;
        case 'M': return M; case 'U': return U; case 'N': return N; case 'D': return D;
        default: return 0;
    }
}

static void draw_message(ANativeWindow *window) {
    if (!window) {
        __android_log_write(ANDROID_LOG_ERROR, LOG_TAG, "SMOKE_RENDER_ERROR=no_window");
        return;
    }
    int geometry_result = ANativeWindow_setBuffersGeometry(window, 0, 0, WINDOW_FORMAT_RGBA_8888);
    if (geometry_result != 0) {
        __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, "SMOKE_RENDER_ERROR=set_geometry:%d", geometry_result);
        return;
    }
    ANativeWindow_Buffer b;
    int lock_result = ANativeWindow_lock(window, &b, 0);
    if (lock_result != 0) {
        __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, "SMOKE_RENDER_ERROR=lock:%d", lock_result);
        return;
    }
    uint32_t *pixels = (uint32_t *)b.bits;
    for (int y = 0; y < b.height; ++y)
        for (int x = 0; x < b.width; ++x)
            pixels[y * b.stride + x] = 0xff14202b;

    int scale = b.width / ((int)strlen(MESSAGE) * 6);
    int by_height = b.height / 10;
    if (scale > by_height) scale = by_height;
    if (scale < 1) scale = 1;
    int text_w = (int)strlen(MESSAGE) * 6 * scale - scale;
    int text_h = 7 * scale;
    int ox = (b.width - text_w) / 2;
    int oy = (b.height - text_h) / 2;
    for (int i = 0; MESSAGE[i]; ++i) {
        const uint8_t *rows = glyph(MESSAGE[i] >= 'a' && MESSAGE[i] <= 'z' ? MESSAGE[i] - 32 : MESSAGE[i]);
        if (!rows) continue;
        for (int gy = 0; gy < 7; ++gy) {
            for (int gx = 0; gx < 5; ++gx) {
                if (!(rows[gy] & (1u << (4 - gx)))) continue;
                for (int sy = 0; sy < scale; ++sy)
                    for (int sx = 0; sx < scale; ++sx) {
                        int x = ox + (i * 6 + gx) * scale + sx;
                        int y = oy + gy * scale + sy;
                        if (x >= 0 && x < b.width && y >= 0 && y < b.height)
                            pixels[y * b.stride + x] = 0xff62e6c8;
                    }
            }
        }
    }
    int post_result = ANativeWindow_unlockAndPost(window);
    if (post_result != 0) {
        __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, "SMOKE_RENDER_ERROR=post:%d", post_result);
        return;
    }
    __android_log_print(ANDROID_LOG_INFO, LOG_TAG, "SMOKE_VISIBLE_MESSAGE=%s", MESSAGE);
}

static void on_window_created(ANativeActivity *activity, ANativeWindow *window) {
    (void)activity;
    draw_message(window);
}


void ANativeActivity_onCreate(ANativeActivity *activity, void *saved_state, size_t saved_state_size) {
    (void)saved_state;
    (void)saved_state_size;
    activity->callbacks->onNativeWindowCreated = on_window_created;
}
