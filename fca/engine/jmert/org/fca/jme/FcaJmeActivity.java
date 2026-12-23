package org.fca.jme;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.PixelFormat;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.TextView;

import javax.microedition.khronos.egl.EGL10;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.egl.EGLDisplay;
import javax.microedition.khronos.egl.EGLSurface;

import com.jme3.app.LegacyApplication;
import com.jme3.input.InputManager;
import com.jme3.input.Joystick;
import com.jme3.input.android.AndroidInputHandler;
import com.jme3.input.android.AndroidInputHandler14;
import com.jme3.input.android.AndroidJoyInput14;
import com.jme3.system.AppSettings;
import com.jme3.system.SystemListener;
import com.jme3.system.android.AndroidConfigChooser;
import com.jme3.system.android.JmeAndroidSystem;
import com.jme3.system.android.OGLESContext;

import java.io.IOException;
import java.lang.reflect.Field;
import java.util.logging.FileHandler;
import java.util.logging.Level;
import java.util.logging.Logger;
import java.util.logging.SimpleFormatter;

/** Runs a jMonkeyEngine application in its own process. Override createApplication for custom constructors. */
public class FcaJmeActivity extends Activity implements SystemListener {
    private static final String TAG = "FcaJme";

    protected LegacyApplication app;
    private GLSurfaceView view;
    private int frames;
    private TextView loading;
    private long since;

    /** Call before anything else in a launcher activity: where rewritten relative paths point, and the log file. */
    public static void start(Context context) {
        String folder = context.getFilesDir().getAbsolutePath();
        // Android ignores changes to user.dir
        System.setProperty("fca.dir", folder);
        try {
            FileHandler log = new FileHandler(folder + "/fca-" + Application.getProcessName().replace(':', '_') + ".log");
            log.setFormatter(new SimpleFormatter());
            Logger.getLogger("").addHandler(log);
        } catch (IOException e) {
            Log.w(TAG, "no log file", e);
        }
        Thread.UncaughtExceptionHandler crash = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            Logger.getLogger(TAG).log(Level.SEVERE, "uncaught in " + thread.getName(), error);
            crash.uncaughtException(thread, error);
        });
    }

    protected LegacyApplication createApplication() throws Exception {
        String name = getPackageManager().getApplicationInfo(getPackageName(), PackageManager.GET_META_DATA)
                .metaData.getString("fca.app");
        return (LegacyApplication) Class.forName(name).getDeclaredConstructor().newInstance();
    }

    protected void configure(AppSettings settings) {
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        start(this);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        DisplayMetrics metrics = new DisplayMetrics();
        getWindowManager().getDefaultDisplay().getRealMetrics(metrics);
        AppSettings settings = new AppSettings(true);
        settings.setAudioRenderer(AppSettings.ANDROID_OPENAL_SOFT);
        settings.setResolution(metrics.widthPixels, metrics.heightPixels);
        settings.setUseJoysticks(true);
        // without it jME drops every key, from the touch pad and from real keyboards
        settings.setEmulateKeyboard(true);
        settings.setBitsPerPixel(24);
        settings.setAlphaBits(0);
        settings.setDepthBits(24);
        settings.setSamples(0);
        settings.setFrameRate(60);
        configure(settings);
        try {
            app = createApplication();
        } catch (Exception e) {
            throw new IllegalStateException("cannot create the application", e);
        }
        app.setSettings(settings);
        app.start();
        view = createView((OGLESContext) app.getContext(), settings, metrics);
        JmeAndroidSystem.setView(view);
        ((OGLESContext) app.getContext()).setSystemListener(this);
        FrameLayout root = new FrameLayout(this);
        root.addView(view);
        root.addView(new FcaTouchPad(this, view));
        // assets load for several seconds on a black screen
        loading = new TextView(this);
        loading.setText("Cargando…");
        loading.setTextColor(0xFFFFFFFF);
        loading.setTextSize(22);
        root.addView(loading, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT,
                FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        setContentView(root);
    }

    /** Height the game is rendered at, scaled up to the screen; 0 keeps the native resolution. */
    protected int renderHeight() {
        return 720;
    }

    /**
     * Does what OGLESContext.createView does, which starts the GL thread before anyone can ask for an sRGB surface.
     * Desktop windows encode linear colour to sRGB; Android surfaces only do it if asked when created.
     */
    private GLSurfaceView createView(OGLESContext context, AppSettings settings, DisplayMetrics screen) {
        GLSurfaceView surface = new GLSurfaceView(this);
        AndroidInputHandler input = new Input();
        input.setView(surface);
        input.loadSettings(settings);
        try {
            Field field = OGLESContext.class.getDeclaredField("androidInput");
            field.setAccessible(true);
            field.set(context, input);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("unsupported jMonkeyEngine version", e);
        }
        surface.setEGLContextClientVersion(3);
        surface.setFocusableInTouchMode(true);
        surface.setFocusable(true);
        surface.getHolder().setFormat(PixelFormat.OPAQUE);
        surface.setEGLConfigChooser(new AndroidConfigChooser(settings));
        if (settings.isGammaCorrection()) {
            surface.setEGLWindowSurfaceFactory(new SrgbSurface());
        }
        surface.setRenderer(context);
        surface.setPreserveEGLContextOnPause(true);
        if (renderHeight() > 0 && screen.heightPixels > renderHeight()) {
            surface.getHolder().setFixedSize(screen.widthPixels * renderHeight() / screen.heightPixels, renderHeight());
        }
        return surface;
    }

    /** jME offers the phone's motion sensors as a gamepad; desktop games would hand them to a player. */
    private static final class Input extends AndroidInputHandler14 {
        Input() {
            joyInput = new AndroidJoyInput14(this) {
                @Override
                public Joystick[] loadJoysticks(InputManager manager) {
                    super.loadJoysticks(manager);
                    joystickList.removeIf(stick -> stick.getName().equals("AndroidSensorsJoystick"));
                    return joystickList.toArray(new Joystick[0]);
                }
            };
        }
    }

    private static final class SrgbSurface implements GLSurfaceView.EGLWindowSurfaceFactory {
        @Override
        public EGLSurface createWindowSurface(EGL10 egl, EGLDisplay display, EGLConfig config, Object window) {
            int[] srgb = {0x309D /* EGL_GL_COLORSPACE_KHR */, 0x3089 /* SRGB */, EGL10.EGL_NONE};
            EGLSurface surface = egl.eglCreateWindowSurface(display, config, window, srgb);
            if (surface == null || surface == EGL10.EGL_NO_SURFACE) {
                Logger.getLogger(TAG).warning("no sRGB surface, colours will look dark");
                surface = egl.eglCreateWindowSurface(display, config, window, null);
            }
            return surface;
        }

        @Override
        public void destroySurface(EGL10 egl, EGLDisplay display, EGLSurface surface) {
            egl.eglDestroySurface(display, surface);
        }
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        view.onResume();
        if (app.getAudioRenderer() != null) {
            app.getAudioRenderer().resumeAll();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        view.onPause();
        if (app.getAudioRenderer() != null) {
            app.getAudioRenderer().pauseAll();
        }
    }

    @Override
    public void onBackPressed() {
        view.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_BACK));
        view.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, KeyEvent.KEYCODE_BACK));
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        // native physics and audio state do not survive a second start in the same process
        android.os.Process.killProcess(android.os.Process.myPid());
    }

    @Override
    public void initialize() {
        app.initialize();
    }

    @Override
    public void reshape(int width, int height) {
        app.reshape(width, height);
    }

    @Override
    public void update() {
        app.update();
        frames++;
        if (loading != null) {
            TextView shown = loading;
            loading = null;
            runOnUiThread(() -> shown.setVisibility(View.GONE));
        }
        long now = System.nanoTime();
        if (now - since > 10_000_000_000L) {
            if (since != 0) {
                Logger.getLogger(TAG).info("fps " + Math.round(frames * 1e9 / (now - since)));
            }
            since = now;
            frames = 0;
        }
    }

    @Override
    public void requestClose(boolean wait) {
        app.requestClose(wait);
    }

    @Override
    public void gainFocus() {
        app.gainFocus();
    }

    @Override
    public void loseFocus() {
        app.loseFocus();
    }

    @Override
    public void handleError(String message, Throwable error) {
        Logger.getLogger(TAG).log(Level.SEVERE, message, error);
        throw new IllegalStateException(message, error);
    }

    @Override
    public void destroy() {
        app.destroy();
        finish();
    }
}
