package app.pulse.pcmonitor;
import android.app.Activity;
import android.os.Bundle;
import android.hardware.Camera;
import android.view.*;
import android.widget.*;
import android.content.Intent;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

// One frame in flight. Decode entirely on-device and release the camera on pause.
@SuppressWarnings("deprecation")
public class ScanActivity extends Activity implements SurfaceHolder.Callback {
    private Camera camera;
    private SurfaceView preview;
    private final ExecutorService decoder=Executors.newSingleThreadExecutor();
    private final AtomicBoolean busy=new AtomicBoolean();
    private TextView hint;
    private boolean active;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setFitsSystemWindows(true);
        preview=new SurfaceView(this);
        preview.getHolder().addCallback(this);
        root.addView(preview,new LinearLayout.LayoutParams(-1,0,1));
        hint=new TextView(this);
        hint.setText("Center the QR code shown by Pulse on your PC.");
        hint.setTextSize(17);
        hint.setPadding(40,44,40,44);
        root.addView(hint);
        Button back=new Button(this);
        back.setText("Enter address instead");
        back.setOnClickListener(v -> finish());
        root.addView(back);
        setContentView(root);
    }
    private void startPreview() {
        if(camera!=null||!active||!preview.getHolder().getSurface().isValid()) return;
        try {
            camera=Camera.open();
            Camera.Parameters params=camera.getParameters();
            Camera.Size pick=null;
            for(Camera.Size size:params.getSupportedPreviewSizes()) {
                if(size.width<=1280 && (pick==null || size.width>pick.width)) pick=size;
            }
            if(pick!=null) params.setPreviewSize(pick.width,pick.height);
            if(params.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            camera.setParameters(params);
            camera.setDisplayOrientation(90);
            camera.setPreviewDisplay(preview.getHolder());
            final Camera.Size size=camera.getParameters().getPreviewSize();
            camera.setPreviewCallback((bytes,source)->{
                if(bytes==null||!active||!busy.compareAndSet(false,true)) return;
                final byte[] frame=java.util.Arrays.copyOf(bytes,size.width*size.height);
                decoder.execute(()->{
                    try {
                        PlanarYUVLuminanceSource y=new PlanarYUVLuminanceSource(frame,size.width,size.height,0,0,size.width,size.height,false);
                        String value=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(y))).getText();
                        runOnUiThread(()->{
                            if(!active) return;
                            if(MainActivity.validCode(value)) {
                                active=false;
                                setResult(RESULT_OK,new Intent().putExtra("code",value));
                                finish();
                            } else hint.setText("Use the private QR code in the Pulse dashboard.");
                        });
                    } catch(ReaderException | RuntimeException ignored) {
                        // A partial frame is normal as the camera focuses.
                    } finally { busy.set(false); }
                });
            });
            camera.startPreview();
        } catch(Exception e) {
            release();
            hint.setText("Camera unavailable. Enter your PC address instead.");
        }
    }
    private void release() {
        if(camera!=null) {
            camera.setPreviewCallback(null);
            camera.release();
            camera=null;
        }
    }
    public void surfaceCreated(SurfaceHolder h){ startPreview(); }
    public void surfaceChanged(SurfaceHolder h,int fmt,int w,int height){}
    public void surfaceDestroyed(SurfaceHolder h){ release(); }
    @Override protected void onPause(){ active=false; release(); super.onPause(); }
    @Override protected void onResume(){ super.onResume(); active=true; startPreview(); }
    @Override protected void onDestroy(){ decoder.shutdownNow(); super.onDestroy(); }
}
