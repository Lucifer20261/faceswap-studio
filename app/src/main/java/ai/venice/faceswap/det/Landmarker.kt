package ai.venice.faceswap.det

import ai.venice.faceswap.ort.Models
import android.content.Context
import android.graphics.Bitmap
import android.graphics.PointF
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker

class Landmarker(ctx: Context) {

    private val landmarker: FaceLandmarker

    init {
        // MediaPipe resolves asset paths against the assets root, not assets/models.
        val base = BaseOptions.builder()
            .setModelAssetPath("models/" + Models.LANDMARKER)
            .build()
        landmarker = FaceLandmarker.createFromOptions(ctx,
            FaceLandmarker.FaceLandmarkerOptions.builder()
                .setBaseOptions(base)
                .setRunningMode(RunningMode.IMAGE)
                .setNumFaces(1)
                .setMinFaceDetectionConfidence(0.4f)
                .setMinFacePresenceConfidence(0.4f)
                .setMinTrackingConfidence(0.4f)
                .setOutputFaceBlendshapes(false)
                .build())
    }

    /** 478 landmarks in full-frame coordinates (offset applied). */
    fun detect(crop: Bitmap, ox: Int, oy: Int): List<PointF>? {
        val res = landmarker.detect(BitmapImageBuilder(crop).build())
        val faces = res.faceLandmarks()
        if (faces.isEmpty()) return null
        val cw = crop.width.toFloat()
        val ch = crop.height.toFloat()
        return faces[0].map { PointF(it.x() * cw + ox, it.y() * ch + oy) }
    }

    fun close() = landmarker.close()
}