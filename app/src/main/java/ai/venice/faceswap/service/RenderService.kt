package ai.venice.faceswap.service

import ai.venice.faceswap.id.Enroller
import ai.venice.faceswap.pipeline.Checkpoint
import ai.venice.faceswap.pipeline.Quality
import ai.venice.faceswap.pipeline.RenderProgress
import ai.venice.faceswap.pipeline.RenderRequest
import ai.venice.faceswap.pipeline.VideoRenderer
import ai.venice.faceswap.swap.SwapOptions
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.provider.MediaStore
import androidx.core.app.NotificationCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import java.io.File

class RenderService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private var job: Job? = null
    private var wake: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> start(intent)
            ACTION_CANCEL -> { job?.cancel(); stopSelf() }
        }
        return START_NOT_STICKY
    }

    private fun start(i: Intent) {
        val videoUri = Uri.parse(i.getStringExtra(EXTRA_VIDEO)!!)
        val faces = i.getStringArrayListExtra(EXTRA_FACES)!!.map(Uri::parse)
        val quality = Quality.valueOf(i.getStringExtra(EXTRA_QUALITY) ?: "BALANCED")
        val threshold = i.getFloatExtra(EXTRA_THRESHOLD, 0.42f)

        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH, "Rendering", NotificationManager.IMPORTANCE_LOW))
        val notif = build("Preparing models", 0)
        if (Build.VERSION.SDK_INT >= 34)
            startForeground(ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(ID, notif)

        wake = (getSystemService(POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "FaceSwap:render").apply {
                setReferenceCounted(false); acquire(8 * 60 * 60 * 1000L)
            }

        job = scope.launch {
            val out = File(cacheDir, "out_" + System.currentTimeMillis() + ".mp4")
            val opts = SwapOptions(
                useRestorer = quality != Quality.FAST,
                restorerStrength = 0.85f,
                blendStrength = 0.92f)
            val req = RenderRequest(videoUri, faces, quality,
                when (quality) {
                    Quality.BEST -> null
                    Quality.BALANCED -> 1080
                    Quality.FAST -> 720
                }, threshold, opts)

            val pool = Enroller(this@RenderService).enroll(faces).getOrElse {
                publish("Enrollment failed: " + it.message, 0)
                wake?.release(); stopSelf(); return@launch
            }

            val renderer = VideoRenderer(this@RenderService, this, pool, req,
                Checkpoint(this@RenderService, videoUri.hashCode().toString()))
            try {
                val done = renderer.render(out) { p -> publishProgress(p) }
                val published = publishToGallery(done)
                broadcastDone(published.toString())
                done.delete()
            } catch (t: Throwable) {
                publish("Failed: " + t.message, 0)
            } finally {
                renderer.close()
                pool.recycle()
                wake?.release()
                stopSelf()
            }
        }
    }

    private suspend fun publishProgress(p: RenderProgress) {
        publish("Rendering " + p.percent + "% - " + "%.1f".format(p.fps) +
            " fps, ETA " + (p.etaSeconds / 60) + " min", p.percent)
        sendBroadcast(Intent(ACTION_PROGRESS)
            .putExtra(EXTRA_PERCENT, p.percent)
            .putExtra(EXTRA_FPS, p.fps)
            .putExtra(EXTRA_ETA, p.etaSeconds)
            .setPackage(packageName))
    }

    private fun publish(text: String, pct: Int) {
        getSystemService(NotificationManager::class.java).notify(ID, build(text, pct))
    }

    private fun build(text: String, pct: Int): Notification =
        NotificationCompat.Builder(this, CH)
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setContentTitle("FaceSwap Studio")
            .setContentText(text)
            .setProgress(100, pct, pct == 0)
            .setOngoing(true)
            .addAction(0, "Cancel", PendingIntent.getService(this, 0,
                Intent(this, RenderService::class.java).setAction(ACTION_CANCEL),
                PendingIntent.FLAG_IMMUTABLE))
            .build()

    private fun publishToGallery(f: File): Uri {
        val name = "FaceSwap_" + System.currentTimeMillis() + ".mp4"
        val cv = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, name)
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            put(MediaStore.Video.Media.RELATIVE_PATH, "Movies/FaceSwapStudio")
            if (Build.VERSION.SDK_INT >= 29) put(MediaStore.Video.Media.IS_PENDING, 1)
        }
        val uri = contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, cv)!!
        contentResolver.openOutputStream(uri)!!.use { o -> f.inputStream().use { it.copyTo(o) } }
        if (Build.VERSION.SDK_INT >= 29) {
            cv.clear(); cv.put(MediaStore.Video.Media.IS_PENDING, 0)
            contentResolver.update(uri, cv, null, null)
        }
        return uri
    }

    private fun broadcastDone(uri: String) {
        sendBroadcast(Intent(ACTION_DONE).putExtra(EXTRA_RESULT, uri).setPackage(packageName))
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    companion object {
        const val CH = "render"
        const val ID = 42
        const val ACTION_START = "ai.venice.faceswap.START"
        const val ACTION_CANCEL = "ai.venice.faceswap.CANCEL"
        const val ACTION_DONE = "ai.venice.faceswap.DONE"
        const val ACTION_PROGRESS = "ai.venice.faceswap.PROGRESS"
        const val EXTRA_VIDEO = "video"
        const val EXTRA_FACES = "faces"
        const val EXTRA_QUALITY = "quality"
        const val EXTRA_THRESHOLD = "threshold"
        const val EXTRA_RESULT = "result"
        const val EXTRA_PERCENT = "percent"
        const val EXTRA_FPS = "fps"
        const val EXTRA_ETA = "eta"

        fun start(ctx: Context, video: Uri, faces: List<Uri>, quality: String, threshold: Float) {
            val i = Intent(ctx, RenderService::class.java).setAction(ACTION_START)
                .putExtra(EXTRA_VIDEO, video.toString())
                .putStringArrayListExtra(EXTRA_FACES, ArrayList(faces.map(Uri::toString)))
                .putExtra(EXTRA_QUALITY, quality)
                .putExtra(EXTRA_THRESHOLD, threshold)
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
        }
    }
}
