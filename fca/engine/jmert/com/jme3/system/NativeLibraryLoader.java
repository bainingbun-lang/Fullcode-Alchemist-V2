package com.jme3.system;

/** The desktop loader lives in jme3-desktop; on Android the libraries are inside the APK. */
public final class NativeLibraryLoader {
    private NativeLibraryLoader() {
    }

    public static java.io.File loadNativeLibrary(String name, boolean required) {
        try {
            System.loadLibrary(name);
        } catch (UnsatisfiedLinkError e) {
            if (required) {
                throw e;
            }
        }
        return null;
    }
}
