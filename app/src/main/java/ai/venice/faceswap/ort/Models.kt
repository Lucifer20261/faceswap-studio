package ai.venice.faceswap.ort

object Models {
    const val DETECTOR = "det_10g.onnx"
    const val RECOGNIZER = "w600k_r50.onnx"
    const val SWAPPER = "inswapper_128.onnx"
    const val RESTORER = "gfpgan_1.4.onnx"
    const val LANDMARKER = "face_landmarker.task"

    /** ArcFace 5-point template: leftEye, rightEye, nose, leftMouth, rightMouth. */
    val TEMPLATE_112 = floatArrayOf(
        38.2946f, 51.6963f,
        73.5318f, 51.5014f,
        56.0252f, 71.7366f,
        41.5493f, 92.3655f,
        70.7299f, 92.2041f
    )

    fun templateFor(size: Int): FloatArray {
        val k = size / 112f
        return FloatArray(10) { TEMPLATE_112[it] * k }
    }
}
