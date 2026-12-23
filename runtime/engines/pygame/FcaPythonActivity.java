package org.fca.pygame;

import android.os.Bundle;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.libsdl.app.SDLActivity;

public class FcaPythonActivity extends SDLActivity {
    @Override
    protected String[] getLibraries() {
        return new String[] {"SDL2", "python3.14", "main"};
    }

    @Override
    protected void onCreate(Bundle state) {
        unpack();
        super.onCreate(state);
    }

    private void unpack() {
        File root = new File(getFilesDir(), "python");
        File marker = new File(root, ".stamp");
        String stamp;
        try {
            stamp = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime);
            if (marker.exists() && new String(java.nio.file.Files.readAllBytes(marker.toPath())).equals(stamp)) return;
            delete(root);
            try (InputStream in = getAssets().open("python.zip"); ZipInputStream zip = new ZipInputStream(in)) {
                ZipEntry entry;
                byte[] buffer = new byte[65536];
                while ((entry = zip.getNextEntry()) != null) {
                    File out = new File(root, entry.getName());
                    if (entry.isDirectory()) {
                        out.mkdirs();
                        continue;
                    }
                    out.getParentFile().mkdirs();
                    try (OutputStream os = new FileOutputStream(out)) {
                        int n;
                        while ((n = zip.read(buffer)) > 0) os.write(buffer, 0, n);
                    }
                }
            }
            try (OutputStream os = new FileOutputStream(marker)) {
                os.write(stamp.getBytes());
            }
        } catch (Exception e) {
            throw new RuntimeException("No se pudo preparar Python", e);
        }
    }

    private static void delete(File file) {
        File[] children = file.listFiles();
        if (children != null) for (File child : children) delete(child);
        file.delete();
    }
}
