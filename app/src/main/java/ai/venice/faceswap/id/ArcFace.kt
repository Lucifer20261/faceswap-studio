package ai.venice.faceswap.id

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import android.content.Context
import android.graphics.Bitmap
import kotlin.math.sqrt

class ArcFace(ctx: Context) {

    private val runner = OrtRunner.load(ctx, Models.RECOGNIZER, threads = 2)

    /** [aligned] must be 112x112 aligned to Models.TEMPLATE_112. */
    fun embed(aligned: Bitmap): FloatArray {
        val px = IntArray(112 * 112)
        aligned.getPixels(px, 0, 112, 0, 0, 112, 112)
        val n = 112 * 112
        val chw = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = px[i]
            chw[i] = (((c shr 16) and 0xFF) - 127.5f) / 127.5f
            chw[n + i] = (((c shr 8) and 0xFF) - 127.5f) / 127.5f
            chw[2 * n + i] = ((c and 0xFF) - 127.5f) / 127.5f
        }
        var out = FloatArray(512)
        runner.tensor(chw, longArrayOf(1, 3, 112, 112)).use { t ->
            runner.run(mapOf(runner.inputNames[0] to t)).use { r ->
                @Suppress("UNCHECKED_CAST")
                out = ((r.get(0).value as Array<Array<FloatArray>>)[0])[0]
            }
        }
        return l2(out)
    }

    private fun l2(v: FloatArray): FloatArray {
        var s = 0f
        for (x in v) s += x * x
        s = sqrt(s).coerceAtLeast(1e-6f)
        for (i in v.indices) v[i] /= s
        return v
    }

    fun close() = runner.close()
}
