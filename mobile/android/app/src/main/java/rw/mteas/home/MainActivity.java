package rw.mteas.home;

import android.os.Bundle;
import android.view.WindowManager;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(EarsPlugin.class);
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        // a home device: the screen stays on while the app is open, so the alert's state is
        // readable and the server keeps hearing from the phone
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }
}
