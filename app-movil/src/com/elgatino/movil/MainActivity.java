/*
 * Elgatino - app-movil/src/com/elgatino/movil/MainActivity.java
 * Unica pantalla de la app: abre el panel del PC a pantalla completa, en horizontal y sin que
 * se apague la pantalla. Guarda la direccion del panel y tiene un menu con el boton Atras.
 */
package com.elgatino.movil;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.text.InputType;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;

/**
 * Muestra Elgatino a pantalla completa: sin botones de Android (modo inmersivo),
 * sin barra de direccion y con la pantalla siempre encendida.
 * Desliza desde el borde para ver los botones; "Atras" abre el menu de la app.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "panel";
    private static final String KEY_URL = "url";
    private static final String WAITING_PAGE =
        "<html><body style='background:#0e1116;color:#8b93a1;font-family:sans-serif;"
        + "text-align:center;padding-top:18%'><h2 style='color:#e6e8eb'>Esperando al PC&hellip;</h2>"
        + "<p>Comprueba que el panel est&aacute; abierto en el PC y que el m&oacute;vil est&aacute; en la misma Wi-Fi.</p>"
        + "<p>Se reintenta solo cada 5 segundos.</p></body></html>";

    private WebView web;
    private final Handler handler = new Handler();
    private boolean failed = false;

    private final Runnable retry = new Runnable() {
        public void run() { loadPanel(); }
    };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
            | WindowManager.LayoutParams.FLAG_FULLSCREEN);

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0e1116"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebChromeClient(new WebChromeClient());  // para alert() y confirm()
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return false;  // todo se abre dentro de la app
            }

            @Override
            public void onReceivedError(WebView view, int code, String desc, String url) {
                failed = true;
                view.loadDataWithBaseURL(null, WAITING_PAGE, "text/html", "utf-8", null);
                handler.removeCallbacks(retry);
                handler.postDelayed(retry, 5000);
            }
        });
        setContentView(web);

        saveUrlFromIntent(getIntent());
        if (getUrl().length() == 0) askUrl(); else loadPanel();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (saveUrlFromIntent(intent)) loadPanel();
    }

    /** Permite fijar la direccion desde el PC: am start ... --es url "http://..." */
    private boolean saveUrlFromIntent(Intent intent) {
        String url = intent == null ? null : intent.getStringExtra(KEY_URL);
        if (url == null || url.length() == 0) return false;
        prefs().edit().putString(KEY_URL, url.trim()).apply();
        return true;
    }

    private SharedPreferences prefs() { return getSharedPreferences(PREFS, MODE_PRIVATE); }

    private String getUrl() { return prefs().getString(KEY_URL, ""); }

    private void loadPanel() {
        handler.removeCallbacks(retry);
        failed = false;
        String url = getUrl();
        if (url.length() > 0) web.loadUrl(url);
    }

    private void askUrl() {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(getUrl().length() > 0 ? getUrl() : "http://");
        new AlertDialog.Builder(this)
            .setTitle("Dirección del panel")
            .setMessage("La que muestra el PC al instalar Elgatino (empieza por http://). "
                + "Truco: escanea el QR del PC con la cámara, copia el enlace y pégalo aquí.")
            .setView(input)
            .setPositiveButton("Guardar", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    prefs().edit().putString(KEY_URL, input.getText().toString().trim()).apply();
                    loadPanel();
                    hideBars();
                }
            })
            .setNegativeButton("Cancelar", null)
            .show();
    }

    private void showMenu() {
        String[] items = {"Recargar el panel", "Cambiar la dirección", "Salir de la app"};
        new AlertDialog.Builder(this)
            .setTitle("Elgatino")
            .setItems(items, new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int which) {
                    if (which == 0) loadPanel();
                    else if (which == 1) askUrl();
                    else finish();
                }
            })
            .setOnDismissListener(new DialogInterface.OnDismissListener() {
                public void onDismiss(DialogInterface d) { hideBars(); }
            })
            .show();
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) { showMenu(); return true; }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideBars();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        hideBars();
        if (failed) loadPanel();
    }

    @Override
    protected void onPause() {
        web.onPause();
        super.onPause();
    }

    /** Modo inmersivo de Android 4.4: oculta las barras hasta que se desliza desde el borde. */
    private void hideBars() {
        getWindow().getDecorView().setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }
}
