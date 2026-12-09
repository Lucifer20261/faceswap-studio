package ai.venice.faceswap.swap

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import android.content.Context
import android.graphics.Bitmap

/** inswapper_128. Source RGB, target BGR, both 1x3x128x128 in 0..1. */
class Swapper(ctx: Context) {

    private val runner = OrtRunner.load(ctx, Models.SWAPPER, threads = 4)

    fun swap(source128: Bitmap, target128: Bitmap): Bitmap {
        val src = toChw(source128, bgr = false)
        val tgt = toChw(target128, bgr = true)
        val out = FloatArray(128 * 128 * 3)
        runner.tensor(src, longArrayOf(1, 3, 128, 128)).use { s ->
            runner.tensor(tgt, longArrayOf(1, 3, 128, 128)).use { t ->
                runner.run(mapOf(runner.inputNames[0] to t, runner.inputNames[1] to s)).use { r ->
                    @Suppress("UNCHECKED_CAST")
                    val arr = ((r.get(0).value as Array<Array<FloatArray>>)[0])
                    for (c in 0 until 3) for (i in 0 until 128 * 128) out[c * 128 * 128 + i] = arr[c][i]
                }
            }
        }
        return fromChw(out, 128, 128)
    }

    private fun toChw(bmp: Bitmap, bgr: Boolean): FloatArray {
        val n = 128 * 128
        val px = IntArray(n)
        bmp.getPixels(px, 0, 128, 0, 0, 128, 128)
        val f = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = px[i]
            val r = ((c shr 16) and 0xFF) / 255f
            val g = ((c shr 8) and 0xFF) / 255f
            val b = (c and 0xFF) / 255f
            if (bgr) { f[i] = b; f[n + i] = g; f[2 * n + i] = r }
            else { f[i] = r; f[n + i] = g; f[2 * n + i] = b }
        }
        return f
    }

    private fun fromChw(f: FloatArray, w: Int, h: Int): Bitmap {
        val n = w * h
        val px = IntArray(n)
        for (i in 0 until n) {
            val b = (f[i] * 255f).toInt().coerceIn(0, 255)
            val g = (f[n + i] * 255f).toInt().coerceIn(0, 255)
            val r = (f[2 * n + i] * 255f).toInt().coerceIn(0, 255)
            px[i] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
        }
        return Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
    }

    fun close() = runner.close()
}
