package ai.venice.faceswap.media

import android.graphics.Bitmap
import android.media.Image

object Yuv {

    fun imageToBitmap(img: Image): Bitmap {
        val w = img.width
        val h = img.height
        val yp = img.planes[0]
        val up = img.planes[1]
        val vp = img.planes[2]
        val yBuf = yp.buffer
        val uBuf = up.buffer
        val vBuf = vp.buffer
        val out = IntArray(w * h)
        for (row in 0 until h) {
            val yBase = row * yp.rowStride
            val uvRow = row / 2
            val uBase = uvRow * up.rowStride
            val vBase = uvRow * vp.rowStride
            for (col in 0 until w) {
                val yy = yBuf.get(yBase + col * yp.pixelStride).toInt() and 0xFF
                val uu = (uBuf.get(uBase + (col / 2) * up.pixelStride).toInt() and 0xFF) - 128
                val vv = (vBuf.get(vBase + (col / 2) * vp.pixelStride).toInt() and 0xFF) - 128
                val r = (yy + 1.402f * vv).toInt().coerceIn(0, 255)
                val g = (yy - 0.344136f * uu - 0.714136f * vv).toInt().coerceIn(0, 255)
                val b = (yy + 1.772f * uu).toInt().coerceIn(0, 255)
                out[row * w + col] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
            }
        }
        return Bitmap.createBitmap(out, w, h, Bitmap.Config.ARGB_8888)
    }

    /** Writes an ARGB bitmap into an encoder input Image (flexible YUV420). */
    fun bitmapToImage(bmp: Bitmap, img: Image) {
        val w = bmp.width
        val h = bmp.height
        val argb = IntArray(w * h)
        bmp.getPixels(argb, 0, w, 0, 0, w, h)
        val yp = img.planes[0]; val up = img.planes[1]; val vp = img.planes[2]
        for (row in 0 until h) {
            val yBase = row * yp.rowStride
            for (col in 0 until w) {
                val c = argb[row * w + col]
                val r = (c shr 16) and 0xFF
                val g = (c shr 8) and 0xFF
                val b = c and 0xFF
                val y = ((66 * r + 129 * g + 25 * b + 128) shr 8) + 16
                yp.buffer.put(yBase + col * yp.pixelStride, y.coerceIn(0, 255).toByte())
                if (row % 2 == 0 && col % 2 == 0) {
                    val u = ((-38 * r - 74 * g + 112 * b + 128) shr 8) + 128
                    val v = ((112 * r - 94 * g - 18 * b + 128) shr 8) + 128
                    up.buffer.put((row / 2) * up.rowStride + (col / 2) * up.pixelStride,
                        u.coerceIn(0, 255).toByte())
                    vp.buffer.put((row / 2) * vp.rowStride + (col / 2) * vp.pixelStride,
                        v.coerceIn(0, 255).toByte())
                }
            }
        }
    }

    /** Planar I420 fallback used when the encoder exposes no input Image. */
    fun bitmapToI420(bmp: Bitmap): ByteArray {
        val w = bmp.width
        val h = bmp.height
        val argb = IntArray(w * h)
        bmp.getPixels(argb, 0, w, 0, 0, w, h)
        val out = ByteArray(w * h * 3 / 2)
        var uOff = w * h
        var vOff = uOff + (w * h / 4)
        for (row in 0 until h) {
            for (col in 0 until w) {
                val c = argb[row * w + col]
                val r = (c shr 16) and 0xFF
                val g = (c shr 8) and 0xFF
                val b = c and 0xFF
                val y = ((66 * r + 129 * g + 25 * b + 128) shr 8) + 16
                out[row * w + col] = y.coerceIn(0, 255).toByte()
                if (row % 2 == 0 && col % 2 == 0) {
                    val u = ((-38 * r - 74 * g + 112 * b + 128) shr 8) + 128
                    val v = ((112 * r - 94 * g - 18 * b + 128) shr 8) + 128
                    out[uOff++] = u.coerceIn(0, 255).toByte()
                    out[vOff++] = v.coerceIn(0, 255).toByte()
                }
            }
        }
        return out
    }
}
