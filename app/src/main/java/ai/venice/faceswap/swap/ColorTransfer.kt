package ai.venice.faceswap.swap

import android.graphics.Bitmap
import kotlin.math.cbrt
import kotlin.math.pow
import kotlin.math.sqrt

/** Mean/std matching in CIE-Lab, applied only inside the mask. */
object ColorTransfer {

    private fun srgbToLinear(c: Float): Float {
        val v = c / 255f
        return if (v <= 0.04045f) v / 12.92f else ((v + 0.055f) / 1.055f).pow(2.4f)
    }

    private fun rgbToLab(r: Int, g: Int, b: Int): FloatArray {
        val rl = srgbToLinear(r.toFloat())
        val gl = srgbToLinear(g.toFloat())
        val bl = srgbToLinear(b.toFloat())
        val x = (0.4124f * rl + 0.3576f * gl + 0.1805f * bl) / 0.95047f
        val y = (0.2126f * rl + 0.7152f * gl + 0.0722f * bl)
        val z = (0.0193f * rl + 0.1192f * gl + 0.9505f * bl) / 1.08883f
        fun f(t: Float) = if (t > 0.008856f) cbrt(t.toDouble()).toFloat() else (7.787f * t + 16f / 116f)
        val fx = f(x); val fy = f(y); val fz = f(z)
        return floatArrayOf(116f * fy - 16f, 500f * (fx - fy), 200f * (fy - fz))
    }

    private fun labToRgb(l: Float, a: Float, b: Float): Int {
        val fy = (l + 16f) / 116f
        val fx = a / 500f + fy
        val fz = fy - b / 200f
        fun inv(t: Float) = if (t.pow(3) > 0.008856f) t.pow(3) else (t - 16f / 116f) / 7.787f
        val x = inv(fx) * 0.95047f
        val y = inv(fy)
        val z = inv(fz) * 1.08883f
        val r = 3.2406f * x - 1.5372f * y - 0.4986f * z
        val g = -0.9689f * x + 1.8758f * y + 0.0415f * z
        val bl = 0.0557f * x - 0.2040f * y + 1.0570f * z
        fun gamma(v: Float): Int {
            val c = if (v <= 0.0031308f) 12.92f * v else 1.055f * v.pow(1f / 2.4f) - 0.055f
            return (c * 255f).toInt().coerceIn(0, 255)
        }
        return (0xFF shl 24) or (gamma(r) shl 16) or (gamma(g) shl 8) or gamma(bl)
    }

    private class Stats(val mean: FloatArray, val std: FloatArray)

    private fun stats(bmp: Bitmap, mask: Bitmap?): Stats {
        val w = bmp.width; val h = bmp.height
        val px = IntArray(w * h); bmp.getPixels(px, 0, w, 0, 0, w, h)
        val mk = if (mask != null) IntArray(w * h).also { mask.getPixels(it, 0, w, 0, 0, w, h) } else null
        val sum = FloatArray(3); val sumSq = FloatArray(3); var n = 0
        for (i in px.indices) {
            if (mk != null && ((mk[i] shr 16) and 0xFF) < 40) continue
            val c = px[i]
            val lab = rgbToLab((c shr 16) and 0xFF, (c shr 8) and 0xFF, c and 0xFF)
            for (k in 0 until 3) { sum[k] += lab[k]; sumSq[k] += lab[k] * lab[k] }
            n++
        }
        if (n == 0) return Stats(FloatArray(3), FloatArray(3) { 1f })
        val mean = FloatArray(3) { sum[it] / n }
        val std = FloatArray(3) { sqrt((sumSq[it] / n - mean[it] * mean[it]).coerceAtLeast(1e-4f)) }
        return Stats(mean, std)
    }

    fun apply(swapped: Bitmap, target: Bitmap, mask: Bitmap, strength: Float = 0.8f): Bitmap {
        val s = stats(swapped, mask)
        val t = stats(target, null)
        val w = swapped.width; val h = swapped.height
        val px = IntArray(w * h); swapped.getPixels(px, 0, w, 0, 0, w, h)
        val mk = IntArray(w * h); mask.getPixels(mk, 0, w, 0, 0, w, h)
        for (i in px.indices) {
            val a = ((mk[i] shr 16) and 0xFF) / 255f
            if (a <= 0.01f) continue
            val c = px[i]
            val lab = rgbToLab((c shr 16) and 0xFF, (c shr 8) and 0xFF, c and 0xFF)
            val outLab = FloatArray(3) { k ->
                val v = (lab[k] - s.mean[k]) / s.std[k] * t.std[k] + t.mean[k]
                lab[k] + (v - lab[k]) * strength * a
            }
            px[i] = labToRgb(outLab[0], outLab[1], outLab[2])
        }
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        out.setPixels(px, 0, w, 0, 0, w, h)
        return out
    }
}
