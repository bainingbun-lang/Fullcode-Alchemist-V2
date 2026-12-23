package org.fca.jme;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** On-screen stick (arrow keys) and buttons, sent to the game as the keyboard keys named in assets/fca-touch.json. */
final class FcaTouchPad extends View {
    private static final class Button {
        final int key;
        final String label;
        final boolean top;
        float x, y, radius;

        Button(JSONObject json, boolean top) throws JSONException {
            int code = KeyEvent.keyCodeFromString("KEYCODE_" + json.getString("key"));
            // jME's Android table stops before ESCAPE and turns BACK into it
            key = code == KeyEvent.KEYCODE_ESCAPE ? KeyEvent.KEYCODE_BACK : code;
            label = json.getString("label");
            this.top = top;
        }
    }

    private final View target;
    private final List<Button> buttons = new ArrayList<>();
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private Set<Integer> held = new HashSet<>();
    private float stickX, stickY, stickRadius;
    private int topCount;

    FcaTouchPad(Context context, View target) {
        super(context);
        this.target = target;
        try (InputStream in = context.getAssets().open("fca-touch.json")) {
            byte[] data = new byte[in.available()];
            new java.io.DataInputStream(in).readFully(data);
            JSONObject layout = new JSONObject(new String(data, StandardCharsets.UTF_8));
            add(layout.optJSONArray("buttons"), false);
            add(layout.optJSONArray("top"), true);
        } catch (IOException | JSONException e) {
            throw new IllegalStateException("bad fca-touch.json", e);
        }
    }

    private void add(JSONArray list, boolean top) throws JSONException {
        for (int i = 0; list != null && i < list.length(); i++) {
            buttons.add(new Button(list.getJSONObject(i), top));
            if (top) {
                topCount++;
            }
        }
    }

    @Override
    protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        float u = height / 10f;
        stickX = 2.3f * u;
        stickY = height - 2.5f * u;
        stickRadius = 1.6f * u;
        int low = 0, high = 0;
        for (Button b : buttons) {
            if (b.top) {
                b.radius = 0.55f * u;
                // corner, so a centred scoreboard stays visible
                b.x = width - 0.8f * u - (topCount - 1 - high++) * 1.3f * u;
                b.y = 0.8f * u;
            } else {
                b.radius = 0.9f * u;
                b.x = width - 1.4f * u - (low % 2) * 2.1f * u;
                b.y = height - 1.4f * u - (low / 2) * 2.1f * u;
                low++;
            }
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        Set<Integer> now = new HashSet<>();
        int action = event.getActionMasked();
        for (int i = 0; i < event.getPointerCount(); i++) {
            boolean lifted = action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL
                    || action == MotionEvent.ACTION_POINTER_UP && i == event.getActionIndex();
            if (!lifted) {
                press(event.getX(i), event.getY(i), now);
            }
        }
        for (int key : held) {
            if (!now.contains(key)) {
                target.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, key));
            }
        }
        for (int key : now) {
            if (!held.contains(key)) {
                target.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, key));
            }
        }
        held = now;
        invalidate();
        return true;
    }

    private void press(float x, float y, Set<Integer> keys) {
        float dx = x - stickX, dy = y - stickY;
        if (Math.hypot(dx, dy) < stickRadius * 1.8f) {
            float dead = stickRadius * 0.3f;
            if (dy < -dead) {
                keys.add(KeyEvent.KEYCODE_DPAD_UP);
            }
            if (dy > dead) {
                keys.add(KeyEvent.KEYCODE_DPAD_DOWN);
            }
            if (dx < -dead) {
                keys.add(KeyEvent.KEYCODE_DPAD_LEFT);
            }
            if (dx > dead) {
                keys.add(KeyEvent.KEYCODE_DPAD_RIGHT);
            }
            return;
        }
        for (Button b : buttons) {
            if (Math.hypot(x - b.x, y - b.y) < b.radius * 1.15f) {
                keys.add(b.key);
            }
        }
    }

    @Override
    protected void onDraw(Canvas canvas) {
        circle(canvas, stickX, stickY, stickRadius, "+", held.contains(KeyEvent.KEYCODE_DPAD_UP)
                || held.contains(KeyEvent.KEYCODE_DPAD_DOWN) || held.contains(KeyEvent.KEYCODE_DPAD_LEFT)
                || held.contains(KeyEvent.KEYCODE_DPAD_RIGHT));
        for (Button b : buttons) {
            circle(canvas, b.x, b.y, b.radius, b.label, held.contains(b.key));
        }
    }

    private void circle(Canvas canvas, float x, float y, float radius, String label, boolean down) {
        paint.setColor(down ? 0x99FFFFFF : 0x44FFFFFF);
        canvas.drawCircle(x, y, radius, paint);
        paint.setColor(0xDDFFFFFF);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTextSize(radius * (label.length() > 4 ? 0.4f : 0.55f));
        canvas.drawText(label, x, y - (paint.ascent() + paint.descent()) / 2, paint);
    }
}
