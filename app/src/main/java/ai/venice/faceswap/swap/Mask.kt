package ai.venice.faceswap.swap

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PointF
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode

object Mask {

    private fun hull(pts: List<PointF>): List<PointF> {
        val p = pts.sortedWith(compareBy({ it.x }, { it.y }))
        if (p.size < 3) return p
        fun cross(o: PointF, a: PointF, b: PointF) =
            (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
        val lower = ArrayList<PointF>()
        for (q in p) {
            while (lower.size >= 2 && cross(lower[lower.size - 2], lower.last(), q) <= 0f) lower.removeAt(lower.size - 1)
            lower += q
        }
        val upper = ArrayList<PointF>()
        for (q in p.asReversed()) {
            while (upper.size >= 2 && cross(upper[upper.size - 2], upper.last(), q) <= 0f) upper.removeAt(upper.size - 1)
            upper += q
        }
        lower.removeAt(lower.size - 1); upper.removeAt(upper.size - 1)
        return lower + upper
    }

    /** Soft alpha mask in [size]x[size] template space. */
    fun build(size: Int, landmarksInTemplate: List<PointF>?, shrink: Float = 0.06f, feather: Int = 7): Bitmap {
        val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bmp)
        val cx = size / 2f; val cy = size / 2f

        val path = Path()
        val hullPts = if (landmarksInTemplate != null && landmarksInTemplate.size > 8)
            hull(landmarksInTemplate) else emptyList()

        if (hullPts.size >= 3) {
            for ((i, p) in hullPts.withIndex()) {
                val x = cx + (p.x - cx) * (1f - shrink)
                val y = cy + (p.y - cy) * (1f - shrink)
                if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
            }
            path.close()
        } else {
            path.addOval(cx - size * 0.33f, cy - size * 0.40f,
                cx + size * 0.33f, cy + size * 0.40f, Path.Direction.CW)
        }

        canvas.drawPath(path, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE })

        var soft = bmp
        for (i in 0 until feather) {
            val small = Bitmap.createScaledBitmap(soft, size / 2, size / 2, true)
            val back = Bitmap.createScaledBitmap(small, size, size, true)
            small.recycle()
            if (soft !== bmp) soft.recycle()
            soft = back
        }
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        val c2 = Canvas(out)
        c2.drawColor(Color.BLACK)
        c2.drawBitmap(soft, 0f, 0f, Paint(Paint.FILTER_BITMAP_FLAG).apply {
            xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
        })
        if (soft !== bmp) soft.recycle()
        bmp.recycle()
        return out
    }
}
