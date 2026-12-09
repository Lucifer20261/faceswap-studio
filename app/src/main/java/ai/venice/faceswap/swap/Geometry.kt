package ai.venice.faceswap.swap

import ai.venice.faceswap.ort.Models
import android.graphics.Matrix
import android.graphics.PointF
import android.graphics.RectF
import kotlin.math.atan2
import kotlin.math.hypot

object Geometry {

    /** Similarity transform mapping 5 detected keypoints onto the ArcFace template. */
    fun alignMatrix(kps: FloatArray, size: Int): Matrix {
        val tpl = Models.templateFor(size)
        val srcMidX = (kps[0] + kps[2]) / 2f
        val srcMidY = (kps[1] + kps[3]) / 2f
        val dstMidX = (tpl[0] + tpl[2]) / 2f
        val dstMidY = (tpl[1] + tpl[3]) / 2f
        val srcAng = atan2(kps[3] - kps[1], kps[2] - kps[0])
        val dstAng = atan2(tpl[3] - tpl[1], tpl[2] - tpl[0])
        val srcD = hypot((kps[2] - kps[0]).toDouble(), (kps[3] - kps[1]).toDouble()).toFloat()
        val dstD = hypot((tpl[2] - tpl[0]).toDouble(), (tpl[3] - tpl[1]).toDouble()).toFloat()
        val s = if (srcD < 1e-3f) 1f else dstD / srcD
        val m = Matrix()
        m.postTranslate(-srcMidX, -srcMidY)
        m.postScale(s, s)
        m.postRotate(Math.toDegrees((dstAng - srcAng).toDouble()).toFloat())
        m.postTranslate(dstMidX, dstMidY)
        return m
    }

    fun expandBox(box: RectF, factor: Float, w: Int, h: Int): RectF {
        val cx = box.centerX(); val cy = box.centerY()
        val hw = box.width() * factor / 2f
        val hh = box.height() * factor / 2f
        return RectF(
            (cx - hw).coerceAtLeast(0f), (cy - hh).coerceAtLeast(0f),
            (cx + hw).coerceAtMost(w.toFloat()), (cy + hh).coerceAtMost(h.toFloat()))
    }

    fun toTemplateSpace(pts: List<PointF>, m: Matrix): List<PointF> {
        val arr = FloatArray(pts.size * 2)
        for ((i, p) in pts.withIndex()) { arr[i * 2] = p.x; arr[i * 2 + 1] = p.y }
        m.mapPoints(arr)
        return List(pts.size) { PointF(arr[it * 2], arr[it * 2 + 1]) }
    }
}
