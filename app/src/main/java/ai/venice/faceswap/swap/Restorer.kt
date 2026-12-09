package ai.venice.faceswap.swap

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint

/** GFPGAN 1.4 at 512x512, input and output in -1..1. */
class Restorer(ctx: Context) {

    private val runner = OrtRunner.load(ctx, Models.RESTORER, threads = 4)
    private val size = 512

    fun restore(face128: Bitmap, targetSize: Int): Bitmap {
        val up = Bitmap.createScaledBitmap(face128, size, size, true)
        val n = size * size
        val px = IntArray(n)
        up.getPixels(px, 0, size, 0, 0, size, size)
        up.recycle()
        val f = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = px[i]
            f[i] = (((c shr 16) and 0xFF) / 127.5f) - 1f
            f[n + i] = (((c shr 8) and 0xFF) / 127.5f) - 1f
            f[2 * n + i] = ((c and 0xFF) / 127.5f) - 1f
        }
        val outPx = IntArray(n)
        runner.tensor(f, longArrayOf(1, 3, size.toLong(), size.toLong())).use { t ->
            runner.run(mapOf(runner.inputNames[0] to t)).use { r ->
                @Suppress("UNCHECKED_CAST")
                val arr = ((r.get(0).value as Array<Array<FloatArray>>)[0])
                for (i in 0 until n) {
                    val rr = ((arr[0][i] + 1f) * 127.5f).toInt().coerceIn(0, 255)
                    val gg = ((arr[1][i] + 1f) * 127.5f).toInt().coerceIn(0, 255)
                    val bb = ((arr[2][i] + 1f) * 127.5f).toInt().coerceIn(0, 255)
                    outPx[i] = (0xFF shl 24) or (rr shl 16) or (gg shl 8) or bb
                }
            }
        }
        val full = Bitmap.createBitmap(outPx, size, size, Bitmap.Config.ARGB_8888)
        val resized = Bitmap.createScaledBitmap(full, targetSize, targetSize, true)
        full.recycle()
        return resized
    }

    fun blend(restored: Bitmap, original: Bitmap, alpha: Float): Bitmap {
        val out = Bitmap.createBitmap(original.width, original.height, Bitmap.Config.ARGB_8888)
        Canvas(out).apply {
            drawBitmap(original, 0f, 0f, null)
            drawBitmap(restored, 0f, 0f, Paint().apply { this.alpha = (alpha * 255).toInt() })
        }
        return out
    }

    fun close() = runner.close()
}
