package ai.venice.faceswap.swap

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.PointF
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RectF

data class SwapOptions(
    val restorerStrength: Float = 0.85f,
    val blendStrength: Float = 0.92f,
    val colorStrength: Float = 0.8f,
    val useRestorer: Boolean = true,
    val maskShrink: Float = 0.06f
)

object FaceCompositor {

    fun composite(
        frame: Bitmap,
        swapped128: Bitmap,
        kps: FloatArray,
        landmarks: List<PointF>?,
        opts: SwapOptions
    ): Bitmap {
        val size = 128
        val align = Geometry.alignMatrix(kps, size)
        val inverse = Matrix().also { align.invert(it) }

        val corners = floatArrayOf(0f, 0f, size.toFloat(), 0f, size.toFloat(), size.toFloat(), 0f, size.toFloat())
        inverse.mapPoints(corners)
        val box = RectF(corners[0], corners[1], corners[0], corners[1])
        for (i in 2 until corners.size step 2) {
            box.left = minOf(box.left, corners[i]); box.top = minOf(box.top, corners[i + 1])
            box.right = maxOf(box.right, corners[i]); box.bottom = maxOf(box.bottom, corners[i + 1])
        }
        box.intersect(0f, 0f, frame.width.toFloat(), frame.height.toFloat())

        val left = box.left.toInt().coerceIn(0, frame.width - 1)
        val top = box.top.toInt().coerceIn(0, frame.height - 1)
        val right = box.right.toInt().coerceIn(left + 1, frame.width)
        val bottom = box.bottom.toInt().coerceIn(top + 1, frame.height)
        val cropW = right - left
        val cropH = bottom - top
        if (cropW < 2 || cropH < 2) return frame

        val backWarp = Matrix(align)
        backWarp.postTranslate(-left.toFloat(), -top.toFloat())

        val warped = Bitmap.createBitmap(cropW, cropH, Bitmap.Config.ARGB_8888)
        Canvas(warped).drawBitmap(swapped128, backWarp, Paint(Paint.FILTER_BITMAP_FLAG))

        val finalFace = if (opts.useRestorer && cropW > 64 && RestorerHolder.restorer != null) {
            val r = RestorerHolder.restorer!!
            val side = maxOf(cropW, cropH).coerceAtMost(512)
            val restored = r.restore(swapped128, side)
            val scaled = Bitmap.createScaledBitmap(restored, cropW, cropH, true)
            restored.recycle()
            val b = r.blend(scaled, warped, 1f - opts.restorerStrength)
            scaled.recycle()
            b
        } else warped

        val lmsInTpl = landmarks?.let { Geometry.toTemplateSpace(it, align) }
        val maskTpl = Mask.build(size, lmsInTpl, opts.maskShrink)
        val maskCrop = Bitmap.createBitmap(cropW, cropH, Bitmap.Config.ARGB_8888)
        Canvas(maskCrop).drawBitmap(maskTpl, backWarp, Paint(Paint.FILTER_BITMAP_FLAG))
        maskTpl.recycle()

        val frameCrop = Bitmap.createBitmap(frame, left, top, cropW, cropH)
        val matched = ColorTransfer.apply(finalFace, frameCrop, maskCrop, opts.colorStrength)
        frameCrop.recycle()

        val masked = Bitmap.createBitmap(cropW, cropH, Bitmap.Config.ARGB_8888)
        val c = Canvas(masked)
        c.drawBitmap(matched, 0f, 0f, null)
        c.drawBitmap(maskCrop, 0f, 0f, Paint().apply {
            xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN)
        })

        val out = Bitmap.createBitmap(frame.width, frame.height, Bitmap.Config.ARGB_8888)
        val oc = Canvas(out)
        oc.drawBitmap(frame, 0f, 0f, null)
        oc.drawBitmap(masked, left.toFloat(), top.toFloat(),
            Paint(Paint.FILTER_BITMAP_FLAG).apply { alpha = (opts.blendStrength * 255).toInt() })

        matched.recycle(); masked.recycle(); maskCrop.recycle()
        if (finalFace !== warped) finalFace.recycle()
        warped.recycle()
        return out
    }

    object RestorerHolder {
        var restorer: Restorer? = null
    }
}
