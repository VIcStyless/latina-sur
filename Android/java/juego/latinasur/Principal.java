package juego.latinasur;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

/** Abre la versión ligera del juego, que va entera dentro de la aplicación, a pantalla completa. */
public final class Principal extends Activity {
  private static final String CASA = "juego.local";
  private static final Map<String, String> TIPO = new HashMap<>();
  static {
    TIPO.put("html", "text/html"); TIPO.put("js", "text/javascript"); TIPO.put("css", "text/css"); TIPO.put("json", "application/json");
    TIPO.put("webmanifest", "application/manifest+json"); TIPO.put("webp", "image/webp"); TIPO.put("png", "image/png"); TIPO.put("woff", "font/woff");
    TIPO.put("mp3", "audio/mpeg"); TIPO.put("txt", "text/plain"); TIPO.put("bin", "application/octet-stream");
  }
  private FrameLayout caja;
  private WebView web;

  @Override protected void onCreate(Bundle guardado) {
    super.onCreate(guardado);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    if (Build.VERSION.SDK_INT >= 28) {
      WindowManager.LayoutParams p = getWindow().getAttributes();
      p.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
      getWindow().setAttributes(p);
    }
    caja = new FrameLayout(this);
    caja.setBackgroundColor(0xFF14202B);
    setContentView(caja);
    abre();
  }

  private void abre() {
    try { web = new WebView(this); } catch (RuntimeException sinVisor) { avisa(); return; }
    web.setBackgroundColor(0xFF14202B);
    web.setOverScrollMode(View.OVER_SCROLL_NEVER);
    web.setVerticalScrollBarEnabled(false);
    web.setHorizontalScrollBarEnabled(false);
    WebSettings s = web.getSettings();
    s.setJavaScriptEnabled(true);
    s.setDomStorageEnabled(true);
    s.setMediaPlaybackRequiresUserGesture(false);
    s.setAllowFileAccess(false);
    s.setAllowContentAccess(false);
    s.setGeolocationEnabled(false);
    s.setSupportZoom(false);
    s.setTextZoom(100);
    s.setCacheMode(WebSettings.LOAD_NO_CACHE);
    web.setWebViewClient(new Visor());
    web.setWebChromeClient(new WebChromeClient() {
      @Override public boolean onConsoleMessage(ConsoleMessage m) { android.util.Log.i("LatinaSur", m.message() + " (" + m.sourceId() + ":" + m.lineNumber() + ")"); return true; }
    });
    caja.addView(web, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
    web.loadUrl("https://" + CASA + "/juego/index.html");
    web.requestFocus();
  }

  private void avisa() {
    TextView t = new TextView(this);
    t.setText(R.string.visor); t.setTextColor(0xFFF3E9DC); t.setTextSize(20); t.setPadding(80, 80, 80, 80);
    caja.removeAllViews(); caja.addView(t);
  }

  /** Lo que pide la página sale de los ficheros de la aplicación. Lo de fuera se abre en el navegador del teléfono. */
  private final class Visor extends WebViewClient {
    @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest q) {
      Uri u = q.getUrl();
      if (!CASA.equals(u.getHost())) return nada(403, "Fuera de la aplicacion");
      String f = u.getPath() == null ? "/" : u.getPath();
      if (f.endsWith("/")) f += "index.html";
      f = f.substring(1);
      if (f.contains("..")) return nada(400, "Ruta no valida");
      String t = TIPO.get(f.substring(f.lastIndexOf('.') + 1));
      try {
        Map<String, String> c = new HashMap<>();
        c.put("Cache-Control", "no-store");
        boolean texto = t != null && (t.startsWith("text/") || t.contains("json"));
        return new WebResourceResponse(t == null ? "application/octet-stream" : t, texto ? "utf-8" : null, 200, "OK", c, getAssets().open("web/" + f));
      } catch (IOException noEsta) { return nada(404, "No esta"); }
    }
    @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest q) {
      Uri u = q.getUrl();
      if (CASA.equals(u.getHost())) return !String.valueOf(u.getPath()).startsWith("/juego/");
      try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (RuntimeException sinNavegador) { /* no hay con qué abrirlo */ }
      return true;
    }
    /** Si el sistema cierra el visor por falta de memoria, se vuelve a abrir: la partida está guardada. */
    @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
      caja.removeView(v); v.destroy(); web = null; caja.post(Principal.this::abre); return true;
    }
    private WebResourceResponse nada(int codigo, String porque) { return new WebResourceResponse("text/plain", "utf-8", codigo, porque, new HashMap<>(), new ByteArrayInputStream(new byte[0])); }
  }

  private void llena() {
    View d = getWindow().getDecorView();
    if (Build.VERSION.SDK_INT >= 30) {
      getWindow().setDecorFitsSystemWindows(false);
      WindowInsetsController c = d.getWindowInsetsController();
      if (c != null) { c.hide(WindowInsets.Type.systemBars()); c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE); }
    } else d.setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
  }

  @Override public void onWindowFocusChanged(boolean tiene) { super.onWindowFocusChanged(tiene); if (tiene) llena(); }
  @Override protected void onPause() { if (web != null) web.onPause(); super.onPause(); }
  @Override protected void onResume() { super.onResume(); if (web != null) web.onResume(); }
  @Override protected void onDestroy() { if (web != null) { caja.removeAllViews(); web.destroy(); web = null; } super.onDestroy(); }

  /** Atrás cierra lo que haya abierto o pone la pausa; desde la portada, sale. */
  @Override public void onBackPressed() {
    if (web == null) { finish(); return; }
    web.evaluateJavascript("!!(window.LS && LS.atras())", r -> { if (!"true".equals(r)) finish(); });
  }
}
