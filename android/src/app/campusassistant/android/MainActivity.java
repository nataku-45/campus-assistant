package app.campusassistant.android;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

public final class MainActivity extends Activity {
    private static final String HOST = "campus-151-247-219-34.sslip.io";
    private static final String START_URL = "https://" + HOST + "/calendar";
    private static final String APK_URL = "https://" + HOST + "/downloads/vneuchebka-android.apk";
    private static final int PICK_FILE = 101;

    private WebView web;
    private ProgressBar progress;
    private LinearLayout errorPanel;
    private ValueCallback<Uri[]> pendingFiles;
    private String loadingUrl = START_URL;
    private String failedUrl;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.campus_paper));
        setContentView(root);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController controller = getWindow().getInsetsController();
            if (controller != null) {
                int lightBars = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                        | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                controller.setSystemBarsAppearance(lightBars, lightBars);
            }
            root.setOnApplyWindowInsetsListener((v, windowInsets) -> {
                Insets safe = windowInsets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return windowInsets;
            });
            root.requestApplyInsets();
        }

        web = new WebView(this);
        root.addView(web, matchParent());
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setWebViewClient(new CampusClient());
        web.setWebChromeClient(new CampusChromeClient());
        web.setDownloadListener(this::download);

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setVisibility(View.GONE);
        FrameLayout.LayoutParams barParams = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, dp(4), Gravity.TOP);
        root.addView(progress, barParams);

        errorPanel = new LinearLayout(this);
        errorPanel.setOrientation(LinearLayout.VERTICAL);
        errorPanel.setGravity(Gravity.CENTER);
        errorPanel.setPadding(dp(24), dp(24), dp(24), dp(24));
        errorPanel.setBackgroundColor(getColor(R.color.campus_paper));
        errorPanel.setClickable(true);
        errorPanel.setVisibility(View.GONE);
        TextView heading = new TextView(this);
        heading.setText("Не удалось открыть Campus Assistant");
        heading.setTextSize(21);
        heading.setGravity(Gravity.CENTER);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            heading.setAccessibilityHeading(true);
        }
        errorPanel.addView(heading);
        TextView hint = new TextView(this);
        hint.setText("Проверьте подключение к интернету. Если с ним всё в порядке, сервис может быть временно недоступен.");
        hint.setTextSize(16);
        hint.setGravity(Gravity.CENTER);
        hint.setPadding(0, dp(10), 0, dp(20));
        errorPanel.addView(hint);
        Button retry = new Button(this);
        retry.setText("Повторить");
        retry.setOnClickListener(v -> web.loadUrl(isCampus(failedUrl) ? failedUrl : START_URL));
        errorPanel.addView(retry);
        root.addView(errorPanel, matchParent());

        if (state == null || web.restoreState(state) == null) web.loadUrl(START_URL);
    }

    private static boolean isCampus(String url) {
        return url != null && isCampus(Uri.parse(url));
    }

    private static boolean isCampus(Uri uri) {
        return "https".equalsIgnoreCase(uri.getScheme()) && HOST.equalsIgnoreCase(uri.getHost())
                && uri.getUserInfo() == null && (uri.getPort() == -1 || uri.getPort() == 443);
    }

    private void openInBrowser(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "Нет приложения для открытия ссылки", Toast.LENGTH_SHORT).show();
        }
    }

    private final class CampusClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            if (!request.isForMainFrame()) return false;
            Uri uri = request.getUrl();
            if (request.hasGesture() && APK_URL.equals(uri.toString())) {
                openInBrowser(uri);
                return true;
            }
            if (isCampus(uri)) return false;
            if (request.hasGesture() && "https".equalsIgnoreCase(uri.getScheme()) && uri.getHost() != null) {
                openInBrowser(uri);
            } else if (!request.hasGesture()) {
                showError(loadingUrl);
            }
            return true;
        }

        @Override
        public void onPageStarted(WebView view, String url, android.graphics.Bitmap icon) {
            if (!isCampus(url)) {
                view.stopLoading();
                showError(START_URL);
                return;
            }
            loadingUrl = url;
            failedUrl = null;
            errorPanel.setVisibility(View.GONE);
            web.setVisibility(View.VISIBLE);
            progress.setProgress(0);
            progress.setVisibility(View.VISIBLE);
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            if (url.equals(loadingUrl)) progress.setVisibility(View.GONE);
            CookieManager.getInstance().flush();
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame()) showError(request.getUrl().toString());
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
            if (request.isForMainFrame()) showError(request.getUrl().toString());
        }
    }

    private final class CampusChromeClient extends WebChromeClient {
        @Override
        public void onProgressChanged(WebView view, int percent) {
            progress.setProgress(percent);
        }

        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> files, FileChooserParams params) {
            if (!isCampus(view.getUrl())) return false;
            finishPicker(null);
            pendingFiles = files;
            try {
                startActivityForResult(params.createIntent().addCategory(Intent.CATEGORY_OPENABLE), PICK_FILE);
            } catch (ActivityNotFoundException e) {
                finishPicker(null);
                Toast.makeText(MainActivity.this, "Не удалось открыть выбор файла", Toast.LENGTH_SHORT).show();
            }
            return true;
        }
    }

    private void showError(String url) {
        failedUrl = url;
        web.setVisibility(View.INVISIBLE);
        progress.setVisibility(View.GONE);
        errorPanel.setVisibility(View.VISIBLE);
    }

    private void download(String url, String userAgent, String disposition, String mime, long size) {
        Uri uri = Uri.parse(url);
        if (APK_URL.equals(url)) {
            openInBrowser(uri);
            return;
        }
        if (!isCampus(uri) || uri.getPath() == null || !uri.getPath().matches("/api/events/[^/]+/calendar\\.ics")) return;
        String name = "campus-event-" + System.currentTimeMillis() + ".ics";
        try {
            DownloadManager.Request request = new DownloadManager.Request(uri)
                    .setTitle(name).setMimeType("text/calendar")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            // Calendar files are public. Do not pass editor session cookies to the downloader.
            String cookies = CookieManager.getInstance().getCookie(url);
            if (cookies != null) {
                for (String cookie : cookies.split(";")) {
                    String trimmed = cookie.trim();
                    if (trimmed.startsWith("serveo-skip-browser-warning=")) {
                        request.addRequestHeader("Cookie", trimmed);
                        break;
                    }
                }
            }
            if (userAgent != null) request.addRequestHeader("User-Agent", userAgent);
            if (Build.VERSION.SDK_INT >= 29) {
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            } else {
                request.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name);
            }
            getSystemService(DownloadManager.class).enqueue(request);
            Toast.makeText(this, "Скачивается файл календаря", Toast.LENGTH_SHORT).show();
        } catch (RuntimeException e) {
            Toast.makeText(this, "Не удалось скачать файл календаря", Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == PICK_FILE) {
            Uri[] selected = WebChromeClient.FileChooserParams.parseResult(result, data);
            if (!isCampus(web.getUrl())) selected = null;
            if (selected != null) {
                for (Uri uri : selected) {
                    if (uri == null || !"content".equals(uri.getScheme())) {
                        selected = null;
                        break;
                    }
                }
            }
            finishPicker(selected);
        }
    }

    private void finishPicker(Uri[] result) {
        ValueCallback<Uri[]> callback = pendingFiles;
        pendingFiles = null;
        if (callback != null) callback.onReceiveValue(result);
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        web.saveState(state);
        super.onSaveInstanceState(state);
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        finishPicker(null);
        if (web.getParent() instanceof FrameLayout) ((FrameLayout) web.getParent()).removeView(web);
        web.destroy();
        super.onDestroy();
    }

    private int dp(int units) {
        return Math.round(units * getResources().getDisplayMetrics().density);
    }

    private static FrameLayout.LayoutParams matchParent() {
        return new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT);
    }
}
