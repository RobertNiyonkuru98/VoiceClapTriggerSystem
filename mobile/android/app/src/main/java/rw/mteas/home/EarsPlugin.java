package rw.mteas.home;

import android.Manifest;
import android.content.Context;
import android.content.res.AssetManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;
import org.vosk.LibVosk;
import org.vosk.LogLevel;
import org.vosk.Model;
import org.vosk.Recognizer;

/**
 * The microphone and the offline recogniser. The page asks for one recording at a time and gets
 * back loudness numbers and recognised words. Audio is only ever held in memory: it is never
 * written to a file, logged or sent. What to do with the numbers and words is in lib/voice.js.
 */
@CapacitorPlugin(
    name = "Ears",
    permissions = { @Permission(alias = "microphone", strings = { Manifest.permission.RECORD_AUDIO }) }
)
public class EarsPlugin extends Plugin {

    private static final String MODEL = "vosk-model-small-en-us-0.15";
    private static final int RATE = 16000;
    private static final int BLOCK = 372; // about 23 ms, the block of the home device

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private volatile int session = 0; // close() moves it on: a running recording gives up
    private Model model;
    private AudioRecord mic;

    @PluginMethod
    public void open(PluginCall call) {
        if (getPermissionState("microphone") != PermissionState.GRANTED) {
            call.reject("The microphone is not allowed.");
            return;
        }
        final int mine = session;
        worker.execute(() -> {
            try {
                if (model == null) {
                    LibVosk.setLogLevel(LogLevel.WARNINGS);
                    model = new Model(unpack().getAbsolutePath());
                }
                if (mine != session) {
                    call.reject("Closed.");
                    return;
                }
                startMic();
                call.resolve();
            } catch (Throwable e) { // a missing native library is an Error
                release();
                call.reject("Voice could not start on this phone.");
            }
        });
    }

    @PluginMethod
    public void capture(PluginCall call) {
        final int ms = Math.min(Math.max(call.getInt("ms", 1000), 100), 10000);
        final boolean recognise = Boolean.TRUE.equals(call.getBoolean("recognise", false));
        final int mine = session;
        worker.execute(() -> {
            if (mic == null || mine != session) {
                call.reject("The microphone is not open.");
                return;
            }
            try (Recognizer recognizer = recognise ? new Recognizer(model, (float) RATE) : null) {
                short[] block = new short[BLOCK];
                // throw away what piled up since the last recording (our own voice, mostly)
                for (int i = 0; i < 1000 && mic.read(block, 0, BLOCK, AudioRecord.READ_NON_BLOCKING) > 0; i++);
                JSArray energies = new JSArray();
                StringBuilder text = new StringBuilder();
                for (int left = ms * (RATE / 1000); left > 0 && mine == session; ) {
                    int n = mic.read(block, 0, BLOCK);
                    if (n <= 0) throw new IOException("read " + n);
                    left -= n;
                    energies.put(Loudness.of(block, n));
                    if (recognizer != null && recognizer.acceptWaveForm(block, n)) {
                        append(text, recognizer.getResult());
                    }
                }
                if (mine != session) {
                    call.reject("Closed.");
                    return;
                }
                if (recognizer != null) append(text, recognizer.getFinalResult());
                JSObject result = new JSObject();
                result.put("energies", energies);
                result.put("text", text.toString().trim());
                call.resolve(result);
            } catch (Throwable e) {
                release();
                call.reject("The microphone stopped.");
            }
        });
    }

    @PluginMethod
    public void close(PluginCall call) {
        session++;
        worker.execute(() -> {
            release();
            call.resolve();
        });
    }

    /** Off screen: the microphone is let go, whatever the page is doing. */
    @Override
    protected void handleOnStop() {
        session++;
        worker.execute(this::release);
    }

    @Override
    protected void handleOnDestroy() {
        handleOnStop();
    }

    private static void append(StringBuilder text, String json) {
        try {
            text.append(' ').append(new JSONObject(json).optString("text"));
        } catch (org.json.JSONException e) {
            // nothing recognised
        }
    }

    // the permission is checked in open()
    @SuppressWarnings("MissingPermission")
    private void startMic() {
        release();
        int smallest = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        // VOICE_RECOGNITION: no automatic gain, so a clap stays much louder than the room
        mic = new AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            Math.max(smallest, RATE * 2) // one second
        );
        mic.startRecording();
        if (mic.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) throw new IllegalStateException("no microphone");
    }

    private void release() {
        if (mic == null) return;
        try {
            mic.stop();
        } catch (IllegalStateException e) {
            // it never started
        }
        mic.release();
        mic = null;
    }

    /** Vosk needs real files: copy the model out of the APK once. */
    private File unpack() throws IOException {
        Context context = getContext();
        File done = new File(context.getNoBackupFilesDir(), MODEL);
        if (done.isDirectory()) return done;
        File partial = new File(context.getNoBackupFilesDir(), MODEL + ".partial");
        copy(context.getAssets(), MODEL, partial);
        if (!partial.renameTo(done)) throw new IOException("could not keep the model");
        return done;
    }

    private static void copy(AssetManager assets, String from, File to) throws IOException {
        String[] inside = assets.list(from);
        if (inside != null && inside.length > 0) {
            if (!to.isDirectory() && !to.mkdirs()) throw new IOException("no folder");
            for (String name : inside) copy(assets, from + "/" + name, new File(to, name));
            return;
        }
        try (InputStream in = assets.open(from); OutputStream out = new FileOutputStream(to)) {
            byte[] buffer = new byte[65536];
            for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
        }
    }
}
