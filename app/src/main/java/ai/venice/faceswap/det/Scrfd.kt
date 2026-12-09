package ai.venice.faceswap.det

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import ai.venice.faceswap.util.Logx
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

data class Detection(val box: RectF, val kps: FloatArray, val score: Float)

/**
 * SCRFD-10G. Output tensors are classified by channel count:
 * 2 = scores, 8 = box deltas, 10 = keypoint deltas.
 */
class Scrfd(ctx: Context, private val inputSize: Int = 640,
            private val scoreThresh: Float = 0.5f, private val nmsThresh: Float = 0.4f) {

    private val runner = OrtRunner.load(ctx, Models.DETECTOR, threads = 4)
    private val strides = IntArray(3)
    private val scoreIdx = IntArray(3)
    private val bboxIdx = IntArray(3)
    private val kpsIdx = IntArray(3)
    private val anchorCount = IntArray(3)

    init {
        val shapes = runner.outputNames.map { runner.outputShape(it) }
        for (i in 0 until 3) {
            val ch = shapes.mapNotNull { it?.getOrNull(1) }
            if (ch.size < 3) break
            scoreIdx[i] = shapes.indexOfFirst { it?.getOrNull(1) == 2L }
            bboxIdx[i] = shapes.indexOfFirst { it?.getOrNull(1) == 8L }
            kpsIdx[i] = shapes.indexOfFirst { it?.getOrNull(1) == 10L }
            val n = shapes[scoreIdx[i]]?.getOrNull(0) ?: 0L
            anchorCount[i] = n.toInt()
            val grid = sqrt((n / 2.0))
            strides[i] = (inputSize / grid).toInt()
        }
        Logx.d("SCRFD strides=" + strides.contentToString() + " anchors=" + anchorCount.contentToString())
    }

    fun detect(src: Bitmap): List<Detection> {
        val scale = min(inputSize.toFloat() / src.width, inputSize.toFloat() / src.height)
        val nw = (src.width * scale).toInt().coerceAtLeast(1)
        val nh = (src.height * scale).toInt().coerceAtLeast(1)
        val padX = (inputSize - nw) / 2
        val padY = (inputSize - nh) / 2

        val canvasBmp = Bitmap.createBitmap(inputSize, inputSize, Bitmap.Config.ARGB_8888)
        Canvas(canvasBmp).apply {
            drawColor(0xFF000000.toInt())
            drawBitmap(src, null, Rect(padX, padY, padX + nw, padY + nh),
                Paint(Paint.FILTER_BITMAP_FLAG))
        }

        val pixels = IntArray(inputSize * inputSize)
        canvasBmp.getPixels(pixels, 0, inputSize, 0, 0, inputSize, inputSize)
        canvasBmp.recycle()

        val n = inputSize * inputSize
        val chw = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = pixels[i]
            chw[i] = ((c and 0xFF) - 127.5f) / 128f
            chw[n + i] = (((c shr 8) and 0xFF) - 127.5f) / 128f
            chw[2 * n + i] = (((c shr 16) and 0xFF) - 127.5f) / 128f
        }

        val results = ArrayList<Detection>(8)
        runner.tensor(chw, longArrayOf(1, 3, inputSize.toLong(), inputSize.toLong())).use { input ->
            runner.run(mapOf(runner.inputNames[0] to input)).use { out ->
                for (s in 0 until 3) {
                    val stride = strides[s]
                    if (stride == 0) continue
                    val scores = (out.get(scoreIdx[s]).value as Array<*>)[0] as FloatArray
                    val bbox = (out.get(bboxIdx[s]).value as Array<*>)[0] as FloatArray
                    val kps = (out.get(kpsIdx[s]).value as Array<*>)[0] as FloatArray
                    val cols = anchorCount[s] / 2
                    for (a in 0 until anchorCount[s]) {
                        val sc = scores[a]
                        if (sc < scoreThresh) continue
                        val ax = ((a % cols) * stride).toFloat()
                        val ay = ((a / cols) * stride).toFloat()
                        val x1 = (ax - bbox[a * 4] * stride - padX) / scale
                        val y1 = (ay - bbox[a * 4 + 1] * stride - padY) / scale
                        val x2 = (ax + bbox[a * 4 + 2] * stride - padX) / scale
                        val y2 = (ay + bbox[a * 4 + 3] * stride - padY) / scale
                        val pts = FloatArray(10)
                        for (k in 0 until 5) {
                            pts[k * 2] = (ax + kps[a * 10 + k * 2] * stride - padX) / scale
                            pts[k * 2 + 1] = (ay + kps[a * 10 + k * 2 + 1] * stride - padY) / scale
                        }
                        results += Detection(
                            RectF(x1.coerceIn(0f, src.width.toFloat()),
                                y1.coerceIn(0f, src.height.toFloat()),
                                x2.coerceIn(0f, src.width.toFloat()),
                                y2.coerceIn(0f, src.height.toFloat())),
                            pts, sc)
                    }
                }
            }
        }
        return nms(results)
    }

    private fun nms(list: List<Detection>): List<Detection> {
        val sorted = list.sortedByDescending { it.score }.toMutableList()
        val keep = ArrayList<Detection>()
        while (sorted.isNotEmpty()) {
            val best = sorted.removeAt(0)
            keep += best
            sorted.removeAll { iou(best.box, it.box) > nmsThresh }
        }
        return keep
    }

    private fun iou(a: RectF, b: RectF): Float {
        val ix = max(0f, min(a.right, b.right) - max(a.left, b.left))
        val iy = max(0f, min(a.bottom, b.bottom) - max(a.top, b.top))
        val inter = ix * iy
        val uni = a.width() * a.height() + b.width() * b.height() - inter
        return if (uni <= 0f) 0f else inter / uni
    }

    fun close() = runner.close()
}
