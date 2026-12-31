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
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;
import org.vosk.LibVosk;
import org.vosk.LogLevel;
import org.vosk.Model;
import org.vosk.Recognizer;

/**
 * The microphone and the offline recogniser. The page asks for one recording at a time, may end it
 * early, and gets back loudness numbers and recognised words. Audio is only ever held in memory: it is never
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
    private volatile int finished = 0; // the recording the page has ended early
    private static final int REPORT_EVERY = 4; // blocks between progress reports, about 93 ms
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
        final JSArray grammar = call.getArray("grammar"); // a short word list for a second reading
        final int alternatives = call.getInt("alternatives", 0); // open guesses wanted as well
        final JSArray onlyWith = call.getArray("onlyWith"); // second reading only if one of these was heard
        final JSArray unlessWith = call.getArray("unlessWith"); // and not if one of these was
        final int id = call.getInt("id", 0); // given: report progress, and finish(id) ends it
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
                // held in memory until this call ends, for the second reading
                short[] audio = recognise && grammar != null ? new short[ms * (RATE / 1000) + BLOCK] : null;
                int length = 0;
                StringBuilder text = new StringBuilder();
                JSArray fresh = new JSArray(); // loudness not yet reported
                finished = 0;
                for (int left = ms * (RATE / 1000); left > 0 && mine == session && (id == 0 || finished != id); ) {
                    int n = mic.read(block, 0, BLOCK);
                    if (n <= 0) throw new IOException("read " + n);
                    left -= n;
                    if (audio != null) {
                        System.arraycopy(block, 0, audio, length, n);
                        length += n;
                    }
                    double loudness = Loudness.of(block, n);
                    energies.put(loudness);
                    fresh.put(loudness);
                    if (recognizer != null && recognizer.acceptWaveForm(block, n)) {
                        append(text, recognizer.getResult());
                    }
                    if (id != 0 && fresh.length() >= REPORT_EVERY) {
                        JSObject progress = new JSObject();
                        progress.put("id", id);
                        progress.put("energies", fresh);
                        progress.put("text", text.toString().trim());
                        progress.put("partial", recognizer == null ? "" : partial(recognizer.getPartialResult()));
                        notifyListeners("progress", progress);
                        fresh = new JSArray();
                    }
                }
                if (mine != session) {
                    call.reject("Closed.");
                    return;
                }
                if (recognizer != null) append(text, recognizer.getFinalResult());
                // only when the answer can use it: it costs as long again as reading the recording
                boolean again = audio != null
                    && SecondReading.needed(text.toString().trim(), strings(onlyWith), strings(unlessWith));
                String listed = again ? readAgain(audio, length, grammar) : "";
                JSArray guesses = again && alternatives > 0 ? guesses(audio, length, alternatives) : new JSArray();
                JSObject result = new JSObject();
                result.put("energies", energies);
                result.put("text", text.toString().trim());
                result.put("listed", listed);
                result.put("guesses", guesses);
                call.resolve(result);
            } catch (Throwable e) {
                release();
                call.reject("The microphone stopped.");
            }
        });
    }

    /** The page has heard enough of recording `id`: it ends at the next block. */
    @PluginMethod
    public void finish(PluginCall call) {
        finished = call.getInt("id", 0); // not on the worker: that is busy recording
        call.resolve();
    }

    private static String partial(String json) {
        try {
            return new JSONObject(json).optString("partial");
        } catch (org.json.JSONException e) {
            return "";
        }
    }

    private static List<String> strings(JSArray array) {
        List<String> out = new ArrayList<>();
        for (int i = 0; array != null && i < array.length(); i++) out.add(array.optString(i));
        return out;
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

    /** The same recording, with only the words of the list to choose from. */
    private String readAgain(short[] audio, int length, JSArray grammar) throws IOException {
        try (Recognizer recognizer = new Recognizer(model, (float) RATE, grammar.toString())) {
            StringBuilder text = new StringBuilder();
            for (String result : feed(recognizer, audio, length)) append(text, result);
            return text.toString().trim();
        }
    }

    /** The open reading's best few guesses at what the recording said. */
    private JSArray guesses(short[] audio, int length, int most) throws IOException {
        try (Recognizer recognizer = new Recognizer(model, (float) RATE)) {
            recognizer.setMaxAlternatives(most);
            JSArray guesses = new JSArray();
            for (String result : feed(recognizer, audio, length)) {
                JSONArray found = new JSONObject(result).optJSONArray("alternatives");
                for (int i = 0; found != null && i < found.length(); i++) {
                    guesses.put(found.getJSONObject(i).optString("text").trim());
                }
            }
            return guesses;
        } catch (org.json.JSONException e) {
            return new JSArray(); // then the list's word is not backed
        }
    }

    private static List<String> feed(Recognizer recognizer, short[] audio, int length) {
        List<String> results = new ArrayList<>();
        short[] block = new short[BLOCK];
        for (int at = 0; at < length; at += BLOCK) {
            int n = Math.min(BLOCK, length - at);
            System.arraycopy(audio, at, block, 0, n);
            if (recognizer.acceptWaveForm(block, n)) results.add(recognizer.getResult());
        }
        results.add(recognizer.getFinalResult());
        return results;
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
