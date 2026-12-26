package app.pulse.pcmonitor;

import android.app.Activity;
import android.os.Bundle;
import android.Manifest;
import android.os.Build;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.app.NotificationManager;
import android.graphics.Color;
import android.webkit.*;
import android.widget.*;
import android.net.*;
import java.io.*;
import java.util.Locale;

@SuppressWarnings("deprecation")
public class MainActivity extends Activity {
    private WebView monitor;
    private LinearLayout root;
    private ConnectivityManager network;
    private boolean active;
    private final ConnectivityManager.NetworkCallback callback = new ConnectivityManager.NetworkCallback() {
        public void onAvailable(Network n) {
            runOnUiThread(() -> refresh());
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(16,19,23));
        root.setFitsSystemWindows(true);
        setContentView(root);
        String host = AlertJob.store(this).getString("pc",getPreferences(0).getString("pc",""));
        if(validHost(host)) AlertJob.store(this).edit().putString("pc",host).apply();
        else host="";
        if (host.isEmpty()) setup(); else connect(host);
        network = getSystemService(ConnectivityManager.class);
        network.registerDefaultNetworkCallback(callback);
    }

    static boolean validHost(String host) {
        return host.length()<=253 && host.matches("[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net");
    }
    static boolean validCode(String code) {
        return code.matches("https://[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net/#[A-Za-z0-9_-]{43}") && code.length()<307;
    }
    private void save(String host,String key) {
        if(!host.equals(AlertJob.store(this).getString("pc",""))) AlertJob.schedule(this,false);
        AlertJob.store(this).edit().putString("pc",host).putString("key",key).apply();
        connect(host);
    }
    private void scan(){
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.CAMERA},1);
        else startActivityForResult(new Intent(this,ScanActivity.class),10);
    }
    private boolean alertsEnabled(){
        return AlertJob.store(this).getBoolean("alerts",false) && getSystemService(NotificationManager.class).areNotificationsEnabled();
    }
    private void alerts(){
        if(Build.VERSION.SDK_INT>=33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},2);
            return;
        }
        boolean on=AlertJob.schedule(this,!alertsEnabled());
        Toast.makeText(this,on?"Periodic checks enabled":"Periodic checks off",Toast.LENGTH_SHORT).show();
        refresh();
    }
    @Override public void onRequestPermissionsResult(int code,String[] names,int[] grants){
        super.onRequestPermissionsResult(code,names,grants);
        if(grants.length>0 && grants[0]==PackageManager.PERMISSION_GRANTED) {
            if(code==1) scan(); else if(code==2) alerts();
        } else Toast.makeText(this,"Permission declined. You can change it in Settings.",Toast.LENGTH_LONG).show();
    }
    @Override protected void onActivityResult(int id,int result,Intent data){
        super.onActivityResult(id,result,data);
        if(id==10 && result==RESULT_OK && data!=null){
            String code=data.getStringExtra("code");
            if(code!=null&&validCode(code)) save(Uri.parse(code).getHost(),Uri.parse(code).getFragment());
        }
    }
    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private void setup() {
        root.removeAllViews();
        if (monitor!=null) { monitor.destroy(); monitor=null; }
        ScrollView scroll = new ScrollView(this);
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(24),dp(40),dp(24),dp(24));
        scroll.addView(form);
        root.addView(scroll);
        ImageView logo = new ImageView(this);
        logo.setImageDrawable(getApplicationInfo().loadIcon(getPackageManager()));
        form.addView(logo,dp(64),dp(64));
        TextView title = new TextView(this);
        title.setText("Pair your PC");
        title.setTextSize(27);
        title.setPadding(0,dp(24),0,dp(12));
        title.setTextColor(Color.WHITE);
        form.addView(title);
        TextView help = new TextView(this);
        help.setText("1   Sign in to Tailscale on this phone and your PC with the same account.\n\n2   Open Pulse on Windows. Scan the private QR code on its dashboard.");
        help.setTextSize(16);
        help.setPadding(0,0,0,dp(25));
        form.addView(help);
        Button qr=new Button(this);
        qr.setText("Scan QR code");
        qr.setTextColor(Color.rgb(16,19,23));
        qr.setBackgroundColor(Color.rgb(101,231,211));
        qr.setOnClickListener(v->scan());
        form.addView(qr);
        Button vpn=new Button(this);
        vpn.setText("Get Tailscale");
        vpn.setOnClickListener(v->{
            try {startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://tailscale.com/download/android")));}
            catch(android.content.ActivityNotFoundException e) { Toast.makeText(this,"Open tailscale.com in a browser.",Toast.LENGTH_LONG).show(); }
        });
        form.addView(vpn);
        TextView alt=new TextView(this);
        alt.setText("Or enter a PC address for read-only access");
        alt.setPadding(0,dp(24),0,dp(6));
        form.addView(alt);
        EditText address = new EditText(this);
        address.setHint("desktop.example.ts.net");
        address.setSingleLine();
        address.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        address.setText(AlertJob.store(this).getString("pc",""));
        form.addView(address);
        Button start = new Button(this);
        start.setText("View PC");
        start.setTextColor(Color.rgb(16,19,23));
        start.setBackgroundColor(Color.rgb(191,206,220));
        start.setOnClickListener(v -> {
            String h=address.getText().toString().trim().toLowerCase(Locale.ROOT)
                .replaceFirst("^https://","").replaceFirst("/$","");
            if (!validHost(h)) {
                address.setError("Enter the full PC address ending in .ts.net");
                return;
            }
            save(h,"");
        });
        form.addView(start);
    }

    // Serve the APK's interface even while the private network is warming up.
    // Only the two same-origin API routes can go to the network.
    private void connect(final String host) {
        root.removeAllViews();
        monitor=new WebView(this);
        WebSettings options=monitor.getSettings();
        options.setJavaScriptEnabled(true);
        options.setAllowFileAccess(false);
        options.setAllowContentAccess(false);
        options.setUserAgentString(options.getUserAgentString()+" PulseAndroid");
        monitor.setWebChromeClient(new WebChromeClient());
        monitor.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView v,String url) {
                v.evaluateJavascript("window.alertsEnabled="+alertsEnabled(),null);
                if(getIntent().getBooleanExtra("alerts",false)) {
                    getIntent().removeExtra("alerts");
                    v.evaluateJavascript("if(typeof showTab==='function')showTab('alerts')",null);
                }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                if (req.isForMainFrame() && ("https://"+host+"/change-pc").equals(req.getUrl().toString()))
                    v.post(() -> setup());
                if (req.isForMainFrame() && ("https://"+host+"/toggle-alerts").equals(req.getUrl().toString()))
                    v.post(() -> alerts());
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req) {
                Uri u=req.getUrl();
                if ("https".equals(u.getScheme()) && host.equals(u.getAuthority())) {
                    String path=u.getPath();
                    if (path==null) return new WebResourceResponse("text/plain","UTF-8",null);
                    if (path.startsWith("/icon/") || "/live".equals(path) || "/end".equals(path)) return null;
                    String file, mime;
                    switch(path) {
                        case "/": file="index.html"; mime="text/html"; break;
                        case "/theme.css": file="theme.css"; mime="text/css"; break;
                        case "/rig.svg": file="rig.svg"; mime="image/svg+xml"; break;
                        case "/app.js": file="app.js"; mime="text/javascript"; break;
                        case "/192.png": file="192.png"; mime="image/png"; break;
                        case "/manifest.webmanifest": file="manifest.webmanifest"; mime="application/manifest+json"; break;
                        default: return new WebResourceResponse("text/plain","UTF-8",null);
                    }
                    try {
                        return new WebResourceResponse(mime,"UTF-8",getAssets().open(file));
                    } catch(IOException ignored) {}
                }
                return new WebResourceResponse("text/plain","UTF-8",null);
            }
        });
        root.addView(monitor,-1,-1);
        monitor.loadUrl("https://"+host+"/#"+AlertJob.store(this).getString("key",""));
    }

    private void refresh() {
        if(active && monitor!=null)
            monitor.evaluateJavascript("window.alertsEnabled="+alertsEnabled()+";if(typeof restart==='function') restart()",null);
    }
    @Override protected void onResume() {
        super.onResume();
        active=true;
        if(monitor!=null) { monitor.onResume(); refresh(); }
    }
    @Override protected void onPause() {
        active=false;
        if(monitor!=null) monitor.onPause();
        super.onPause();
    }
    @Override public void onBackPressed() {
        if(monitor==null) super.onBackPressed();
        else monitor.evaluateJavascript("typeof handleBack==='function'&&handleBack()",r->{
            if(!"true".equals(r)) moveTaskToBack(true);
        });
    }
    @Override protected void onDestroy() {
        network.unregisterNetworkCallback(callback);
        root.removeAllViews();
        if(monitor!=null) monitor.destroy();
        super.onDestroy();
    }
}
