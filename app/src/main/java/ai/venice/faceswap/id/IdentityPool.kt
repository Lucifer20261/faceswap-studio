package ai.venice.faceswap.id

import android.graphics.Bitmap
import kotlin.math.sqrt

/**
 * Embeddings of the source face from several photos. Matching takes the max
 * cosine over the pool, which tolerates pose and lighting variation far better
 * than a single averaged vector.
 */
class IdentityPool(val embeddings: List<FloatArray>, val sources: List<Bitmap>) {

    val centroid: FloatArray by lazy {
        val acc = FloatArray(embeddings[0].size)
        for (e in embeddings) for (i in e.indices) acc[i] += e[i]
        var s = 0f
        for (x in acc) s += x * x
        s = sqrt(s).coerceAtLeast(1e-6f)
        for (i in acc.indices) acc[i] /= s
        acc
    }

    fun bestCos(probe: FloatArray): Float {
        var best = -1f
        for (e in embeddings) {
            var d = 0f
            for (i in e.indices) d += e[i] * probe[i]
            if (d > best) best = d
        }
        return best
    }

    /** Closest-angle source crop for a probe. */
    fun bestSource(probe: FloatArray): Bitmap {
        var best = -1f
        var idx = 0
        for ((i, e) in embeddings.withIndex()) {
            var d = 0f
            for (k in e.indices) d += e[k] * probe[k]
            if (d > best) { best = d; idx = i }
        }
        return sources[idx]
    }

    fun recycle() = sources.forEach { if (!it.isRecycled) it.recycle() }
}
