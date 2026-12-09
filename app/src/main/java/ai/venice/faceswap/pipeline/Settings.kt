package ai.venice.faceswap.pipeline

import android.net.Uri

enum class Quality { BEST, BALANCED, FAST }

data class RenderRequest(
    val videoUri: Uri,
    val faceUris: List<Uri>,
    val quality: Quality,
    val maxOutputHeight: Int?,
    val swapThreshold: Float,
    val opts: ai.venice.faceswap.swap.SwapOptions
)

data class RenderProgress(
    val frame: Long,
    val totalFrames: Long,
    val fps: Float,
    val etaSeconds: Long,
    val facesSwapped: Int
) {
    val percent: Int get() = if (totalFrames <= 0) 0 else ((frame * 100) / totalFrames).toInt().coerceIn(0, 100)
}
