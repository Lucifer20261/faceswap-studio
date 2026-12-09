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
 * SCRFD-10G. The nine outputs arrive as (score, bbox, kps) triples in stride
 * order, so the triple position is authoritative and the channel count is only
 * a fallback check. Two anchors share every grid location, which means an
 * anchor index maps to a location by division, not by modulo.
 */
class Scrfd(ctx: Context, private val inputSize: Int = 640,
            private val scoreThresh: Float = 0.5f, private val nmsThresh: Float = 0.4f) {

    private val runner = OrtRunner.load(ctx, Models.DETECTOR, threads = 4)
    private val strides = IntArray(3)
    private val grids = IntArray(3)
    private val perLoc = IntArray(3) { 1 }
    private val scoreIdx = IntArray(3) { -1 }
    private val bboxIdx = IntArray(3) { -1 }
    private val kpsIdx = IntArray(3) { -1 }
    private val anchorCount = IntArray(3)

    init {
        val shapes = runner.outputNames.map { runner.outputShape(it) }
        for ((idx, sh) in shapes.withIndex())
            Logx.d("SCRFD out[" + idx + "] shape=" + (sh?.contentToString() ?: "null"))
        for (i in 0 until 3) {
            scoreIdx[i] = pick(shapes, 2L, i * 3)
            bboxIdx[i] = pick(shapes, 8L, i * 3)
            kpsIdx[i] = pick(shapes, 10L, i * 3)
            if (scoreIdx[i] < 0 || bboxIdx[i] < 0 || kpsIdx[i] < 0) continue
            val n = shapes[scoreIdx[i]]?.getOrNull(0) ?: 0L
            if (n <= 0L) continue
            anchorCount[i] = n.toInt()
            val g = sqrt(n / 2.0).toInt().coerceAtLeast(1)
            grids[i] = g
            perLoc[i] = (n / (g.toLong() * g)).toInt().coerceAtLeast(1)
            strides[i] = (inputSize / g).coerceAtLeast(1)
        }
        Logx.d("SCRFD strides=" + strides.contentToString() +
            " grids=" + grids.contentToString() +
            " perLoc=" + perLoc.contentToString())
    }

    /** Prefer the positional slot of the triple, fall back to any tensor with that channel count. */
    private fun pick(shapes: List<LongArray?>, channel: Long, base: Int): Int {
        val end = minOf(base + 3, shapes.size)
        for (k in base until end) if (shapes[k]?.getOrNull(1) == channel) return k
        return shapes.indexOfFirst { it?.getOrNull(1) == channel }
    }

    fun detect(src: Bitmap): List<Detection> {
        if (src.width < 8 || src.height < 8) return emptyList()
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
                    if (scoreIdx[s] < 0 || bboxIdx[s] < 0 || kpsIdx[s] < 0) continue
                    val stride = strides[s]
                    if (stride <= 0) continue
                    val grid = grids[s]
                    val ap = perLoc[s]
                    val scores = (out.get(scoreIdx[s]).value as Array<*>)[0] as FloatArray
                    val bbox = (out.get(bboxIdx[s]).value as Array<*>)[0] as FloatArray
                    val kps = (out.get(kpsIdx[s]).value as Array<*>)[0] as FloatArray
                    if (scores.size < anchorCount[s]) continue
                    if (bbox.size < anchorCount[s] * 4 || kps.size < anchorCount[s] * 10) continue
                    for (a in 0 until anchorCount[s]) {
                        val sc = scores[a]
                        if (sc < scoreThresh) continue
                        val loc = a / ap
                        val ax = ((loc % grid) * stride).toFloat()
                        val ay = ((loc / grid) * stride).toFloat()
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