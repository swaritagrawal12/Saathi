package com.saathi.care;

import android.os.Bundle;
import android.webkit.WebSettings;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        if (this.getBridge() != null && this.getBridge().getWebView() != null) {
            WebSettings webSettings = this.getBridge().getWebView().getSettings();
            webSettings.setMediaPlaybackRequiresUserGesture(false);
        }
    }
}
