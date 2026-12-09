package ai.venice.faceswap.id

import ai.venice.faceswap.det.Scrfd
import ai.venice.faceswap.swap.Geometry
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Aligns each supplied photo to 128 and builds the identity pool. */
class Enroller(ctx: Context) {

    private val ctx = ctx.applicationContext
    private val detector = Scrfd(ctx)
    private val arcface = ArcFace(ctx)

    suspend fun enroll(uris: List<Uri>): Result<IdentityPool> = withContext(Dispatchers.Default) {
        try {
            val embs = ArrayList<FloatArray>()
            val crops = ArrayList<Bitmap>()
            for (u in uris) {
                val bmp = decode(u) ?: continue
                val dets = detector.detect(bmp)
                val best = dets.maxByOrNull { it.box.width() * it.box.height() }
                if (best == null) { bmp.recycle(); continue }
                val aligned128 = align(bmp, best.kps, 128)
                val aligned112 = align(bmp, best.kps, 112)
                embs += arcface.embed(aligned112)
                crops += aligned128
                aligned112.recycle()
                bmp.recycle()
            }
            if (embs.isEmpty()) Result.failure(IllegalStateException("No face found in any photo"))
            else Result.success(IdentityPool(embs, crops))
        } catch (t: Throwable) {
            Result.failure(t)
        } finally {
            runCatching { detector.close() }
            runCatching { arcface.close() }
        }
    }

    private fun decode(u: Uri): Bitmap? = runCatching {
        ctx.contentResolver.openInputStream(u)!!.use { BitmapFactory.decodeStream(it) }
    }.getOrNull()

    private fun align(src: Bitmap, kps: FloatArray, size: Int): Bitmap {
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        Canvas(out).drawBitmap(src, Geometry.alignMatrix(kps, size),
            Paint(Paint.FILTER_BITMAP_FLAG))
        return out
    }
}
