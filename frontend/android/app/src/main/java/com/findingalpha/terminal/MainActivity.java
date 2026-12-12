package com.findingalpha.terminal;

import android.content.Intent;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    private boolean shareBridgeAdded = false;

    @Override
    public void onStart() {
        super.onStart();
        if (getBridge() != null && getBridge().getWebView() != null) {
            WebView webView = getBridge().getWebView();
            WebSettings settings = webView.getSettings();
            settings.setSupportZoom(true);
            settings.setBuiltInZoomControls(true);
            settings.setDisplayZoomControls(false);
            settings.setUseWideViewPort(true);
            settings.setLoadWithOverviewMode(true);

            if (!shareBridgeAdded) {
                webView.addJavascriptInterface(new AndroidShareBridge(), "AndroidShare");
                shareBridgeAdded = true;
            }
        }
    }

    private class AndroidShareBridge {
        @JavascriptInterface
        public boolean share(final String title, final String text, final String url) {
            runOnUiThread(() -> {
                String safeTitle = (title == null || title.trim().isEmpty()) ? "Finding Alpha" : title.trim();
                StringBuilder body = new StringBuilder();
                if (text != null && !text.trim().isEmpty()) {
                    body.append(text.trim());
                }
                if (url != null && !url.trim().isEmpty()) {
                    if (body.length() > 0) {
                        body.append("\n\n");
                    }
                    body.append(url.trim());
                }
                Intent sendIntent = new Intent(Intent.ACTION_SEND);
                sendIntent.setType("text/plain");
                sendIntent.putExtra(Intent.EXTRA_SUBJECT, safeTitle);
                sendIntent.putExtra(Intent.EXTRA_TEXT, body.toString());
                Intent chooser = Intent.createChooser(sendIntent, "Share via");
                startActivity(chooser);
            });
            return true;
        }
    }
}
