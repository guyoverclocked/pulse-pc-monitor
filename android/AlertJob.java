package app.pulse.pcmonitor;
import android.app.*;
import android.app.job.*;
import android.content.*;
import android.graphics.Color;
import android.Manifest;
import android.os.Build;
import android.content.pm.PackageManager;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import java.io.*;
import org.json.*;

public class AlertJob extends JobService {
    static final int ID=404;
    private volatile HttpsURLConnection current;
    private volatile boolean stopped;
    static SharedPreferences store(Context c){ return c.getSharedPreferences("pulse",MODE_PRIVATE); }

    static boolean schedule(Context c,boolean on) {
        JobScheduler jobs=c.getSystemService(JobScheduler.class);
        jobs.cancel(ID);
        boolean ok=on && jobs.schedule(new JobInfo.Builder(ID,new ComponentName(c,AlertJob.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true)
                .setPeriodic(15*60*1000L).build())==JobScheduler.RESULT_SUCCESS;
        store(c).edit().putBoolean("alerts",ok).putLong("since",System.currentTimeMillis()).apply();
        return ok;
    }

    @Override public boolean onStartJob(JobParameters params) {
        stopped=false;
        new Thread(()->{
            SharedPreferences p=store(this);
            String host=p.getString("pc","");
            try {
                if(!p.getBoolean("alerts",false)||!MainActivity.validHost(host)) return;
                HttpsURLConnection con=(HttpsURLConnection)new URL("https://"+host+"/alerts").openConnection();
                current=con;
                con.setConnectTimeout(5000);
                con.setReadTimeout(5000);
                con.setInstanceFollowRedirects(false);
                if(con.getResponseCode()!=200) return;
                ByteArrayOutputStream out=new ByteArrayOutputStream();
                try(InputStream in=con.getInputStream()){
                    byte[] b=new byte[2048];
                    for(int n;(n=in.read(b))!=-1;) {
                        if(out.size()+n>65536) return;
                        out.write(b,0,n);
                    }
                }
                JSONArray alerts=new JSONArray(out.toString("UTF-8"));
                long since=p.getLong("since",0),last=since;
                String message="";
                int n=0;
                for(int i=0;i<alerts.length();i++){
                    JSONObject a=alerts.getJSONObject(i);
                    long when=a.getLong("at");
                    if(when>since) n++;
                    if(when>last){last=when;message=a.getString("text");}
                }
                if(n==0||stopped||!p.getBoolean("alerts",false)||!host.equals(p.getString("pc",""))) return;
                if(Build.VERSION.SDK_INT>=33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED) return;
                NotificationManager m=getSystemService(NotificationManager.class);
                m.createNotificationChannel(new NotificationChannel("health","PC alerts",NotificationManager.IMPORTANCE_DEFAULT));
                PendingIntent tap=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class).putExtra("alerts",true),
                        PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
                m.notify(ID,new Notification.Builder(this,"health").setContentTitle(n==1?"Pulse · Hardware alert":"Pulse · "+n+" hardware alerts")
                        .setContentText(message).setWhen(last).setSmallIcon(android.R.drawable.stat_notify_error)
                        .setColor(Color.rgb(30,170,152)).setAutoCancel(true).setContentIntent(tap).build());
                p.edit().putLong("since",last).apply();
            } catch(Exception ignored) {
                // The PC can be asleep. Leave the cursor unchanged for the next job.
            } finally {
                if(current!=null) current.disconnect();
                if(!stopped) jobFinished(params,false);
            }
        },"pulse-alerts").start();
        return true;
    }
    @Override public boolean onStopJob(JobParameters p) {
        stopped=true;
        if(current!=null) current.disconnect();
        return false;
    }
}
