package ai.venice.faceswap.track

import android.graphics.PointF
import android.graphics.RectF
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/**
 * Greedy nearest-centre association plus per-track exponential smoothing.
 * Association is what makes smoothing work: a stable integer id lets state
 * accumulate instead of resetting every frame.
 */
class TrackSmoother(private val alpha: Float = 0.55f) {

    private class State {
        var box: RectF? = null
        var kps: FloatArray? = null
        var frames: Int = 0
        var lastSeen: Long = 0
    }

    private val states = HashMap<Int, State>()
    private var nextId = 0

    /** Nearest recent track within 1.5x its own size, else a new id. */
    fun matchOrCreate(box: RectF, frameIndex: Long, maxAge: Long = 30): Int {
        var bestId = -1
        var bestD = Float.MAX_VALUE
        for ((id, s) in states) {
            val b = s.box ?: continue
            if (frameIndex - s.lastSeen > maxAge) continue
            val d = hypot((b.centerX() - box.centerX()).toDouble(),
                          (b.centerY() - box.centerY()).toDouble()).toFloat()
            val radius = max(b.width(), b.height()) * 1.5f
            if (d < radius && d < bestD) { bestD = d; bestId = id }
        }
        if (bestId >= 0) return bestId
        return nextId++
    }

    fun smooth(trackId: Int, box: RectF, kps: FloatArray, frameIndex: Long): Pair<RectF, FloatArray> {
        val s = states.getOrPut(trackId) { State() }
        s.lastSeen = frameIndex
        s.frames++
        val a = if (s.frames < 5) min(0.9f, alpha + s.frames * 0.08f) else alpha
        val prevBox = s.box
        val prevKps = s.kps
        val newBox = if (prevBox == null) RectF(box) else RectF(
            prevBox.left + (box.left - prevBox.left) * (1f - a),
            prevBox.top + (box.top - prevBox.top) * (1f - a),
            prevBox.right + (box.right - prevBox.right) * (1f - a),
            prevBox.bottom + (box.bottom - prevBox.bottom) * (1f - a))
        val newKps = if (prevKps == null) kps.copyOf() else FloatArray(10) {
            prevKps[it] + (kps[it] - prevKps[it]) * (1f - a)
        }
        s.box = newBox; s.kps = newKps
        return newBox to newKps
    }

    fun prune(frameIndex: Long, maxAge: Long = 90) {
        states.entries.removeAll { frameIndex - it.value.lastSeen > maxAge }
    }

    fun reset() = states.clear()

    fun smoothLandmarks(prev: List<PointF>?, now: List<PointF>, a: Float = 0.6f): List<PointF> {
        if (prev == null || prev.size != now.size) return now
        return List(now.size) { i ->
            PointF(prev[i].x + (now[i].x - prev[i].x) * (1f - a),
                   prev[i].y + (now[i].y - prev[i].y) * (1f - a))
        }
    }
}
