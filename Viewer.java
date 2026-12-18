package local.pebble.display;

import android.app.Activity;
import android.app.KeyguardManager;
import android.os.PowerManager;
import android.util.Log;
import android.graphics.*;
import android.net.*;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.concurrent.ArrayBlockingQueue;

public class Viewer extends Activity {
    private ImageView screen;
    private TextView status;
    private final ArrayBlockingQueue<String> events = new ArrayBlockingQueue<String>(16);
    private volatile LocalSocket peer;
    private volatile LocalServerSocket listener;
    private volatile boolean closed;
    private float downX, downY;
    private KeyguardManager.KeyguardLock slideLock;
    private PowerManager.WakeLock wake;
    private boolean startedDisplay;

    // Run on the UI thread only after verifying the ADB peer.
    private void beginDisplay() {
        if (closed || isFinishing()) return;
        startedDisplay = true;
        PowerManager power = (PowerManager)getSystemService(POWER_SERVICE);
        try {
            wake = power.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK |
                    PowerManager.ACQUIRE_CAUSES_WAKEUP, "PebbleDisplay:USB");
            wake.setReferenceCounted(false);
            renewWake();
        } catch (SecurityException e) { Log.w("PebbleDisplay","Wake refused",e); }
        final boolean overlay = "yes".equals(getIntent().getStringExtra("showLocked"));
        if (!overlay) {
            try {
                KeyguardManager km = (KeyguardManager)getSystemService(KEYGUARD_SERVICE);
                slideLock = km.newKeyguardLock("PebbleDisplay:USB");
                slideLock.disableKeyguard();
            } catch (SecurityException e) { Log.w("PebbleDisplay","Swipe dismissal refused",e); }
        }
        // In overlay mode only this USB viewer can appear in front of the keyguard.
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON |
                             (overlay ? WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED :
                                        WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD) |
                             WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        screen.postDelayed(new Runnable() {
            public void run() {
                if (closed) return;
                PowerManager pm = (PowerManager)getSystemService(POWER_SERVICE);
                KeyguardManager km = (KeyguardManager)getSystemService(KEYGUARD_SERVICE);
                Log.i("PebbleDisplay","screenOn="+pm.isScreenOn()+
                    " keyguard="+km.inKeyguardRestrictedInputMode()+" focused="+hasWindowFocus());
                // Fire OS 10.5.1 accepts MENU for the KFOT's slide-only lock.
                // Ask once per verified session, only while blocked by the keyguard.
                if (overlay && pm.isScreenOn() && km.inKeyguardRestrictedInputMode()
                        && !hasWindowFocus() && events.isEmpty()) {
                    events.offer("slide-lock");
                }
            }
        },1800);
    }

    // Renew during a live session only. A stalled app cannot hold the screen indefinitely.
    private void renewWake() {
        if (closed || wake == null) return;
        wake.acquire(60000L);
        screen.postDelayed(new Runnable() {
            public void run() { renewWake(); }
        }, 30000L);
    }

    private void restoreLock() {
        if (screen != null) screen.setImageDrawable(null);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED);
        if (slideLock != null) {
            try { slideLock.reenableKeyguard(); }
            catch (SecurityException e) { Log.w("PebbleDisplay","Keyguard restore refused",e); }
            slideLock = null;
        }
        if (wake != null && wake.isHeld()) wake.release();
        wake = null;
    }


    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        final String name = getIntent().getStringExtra("channel");
        if (name == null || !name.matches("pebble[0-9a-f]{32}")) { finish(); return; }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        FrameLayout layout = new FrameLayout(this);
        screen = new ImageView(this);
        screen.setScaleType(ImageView.ScaleType.FIT_CENTER);
        status = new TextView(this);
        status.setGravity(Gravity.CENTER);
        status.setText("Waiting for the Pebble over USB");
        layout.addView(screen);
        layout.addView(status);
        setContentView(layout);
        // A locked display can stop the activity before ADB has connected.
        screen.postDelayed(new Runnable() {
            public void run() { if (!startedDisplay) { shutdown(); finish(); } }
        },15000);
        screen.setOnTouchListener(new View.OnTouchListener() {
            public boolean onTouch(View view, MotionEvent event) {
                float x = event.getX(), y = event.getY();
                if (event.getAction() == MotionEvent.ACTION_DOWN) { downX = x; downY = y; }
                if (event.getAction() == MotionEvent.ACTION_UP && peer != null) {
                    if (Math.abs(y-downY) > 32) events.offer(y < downY ? "down" : "up");
                    else if (Math.abs(x-downX) < 24) {
                        float scale = Math.min(view.getWidth()/1024f,view.getHeight()/600f);
                        int px = Math.round((x-view.getWidth()/2f)/scale + 512);
                        int py = Math.round((y-view.getHeight()/2f)/scale + 300);
                        if (px>=0 && py>=0 && px<1024 && py<600) events.offer("tap "+px+" "+py);
                    }
                }
                return true;
            }
        });
        new Thread(new Runnable() {
            public void run() {
                try {
                    listener = new LocalServerSocket(name);
                    if (closed) return;
                    peer = listener.accept();
                    int uid = peer.getPeerCredentials().getUid();
                    if (uid != 0 && uid != 2000) throw new IOException("Expected ADB");
                    peer.setSoTimeout(12000);
                    runOnUiThread(new Runnable() { public void run() { beginDisplay(); } });
                    DataInputStream input = new DataInputStream(peer.getInputStream());
                    OutputStream output = peer.getOutputStream();
                    output.write("PEBBLE1\n".getBytes("US-ASCII"));
                    byte[] buf = new byte[1024 * 1024];
                    while (!closed) {
                        int length = input.readInt();
                        if (length < 0 || length > buf.length) throw new IOException();
                        if (length != 0) {
                            input.readFully(buf,0,length);
                            final Bitmap image = BitmapFactory.decodeByteArray(buf,0,length);
                            if (image == null) throw new IOException();
                            runOnUiThread(new Runnable() {
                                public void run() {
                                    if (!closed) { screen.setImageBitmap(image); status.setVisibility(View.GONE); }
                                }
                            });
                        }
                        String action = events.poll();
                        output.write(((action==null ? "ok" : action)+"\n").getBytes("US-ASCII"));
                    }
                } catch (IOException ignored) {
                } finally {
                    shutdown();
                    runOnUiThread(new Runnable() { public void run() { restoreLock(); finish(); } });
                }
            }
        }).start();
    }
    private void shutdown() {
        closed = true;
        try { if (peer != null) peer.close(); } catch (IOException ignored) {}
        try { if (listener != null) listener.close(); } catch (IOException ignored) {}
    }
    @Override protected void onStop() {
        super.onStop();
        if (startedDisplay || isFinishing()) { restoreLock(); shutdown(); finish(); }
    }
    @Override protected void onDestroy() { restoreLock(); shutdown(); super.onDestroy(); }
}
