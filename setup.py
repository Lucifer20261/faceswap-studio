#!/usr/bin/env python3
"""
FaceSwap Studio - one-shot project writer (regenerated, all fixes baked in).

    python3 setup.py            # JDK 17 + Android SDK + wrapper + all source files
    python3 setup.py --models   # the above, plus model download and GFPGAN export

Then:
    ./gradlew :app:assembleDebug
"""
import sys, os, glob, subprocess, shutil
from pathlib import Path

FILES = {}

SHIM = """Compatibility shim.

torchvision removed torchvision.transforms.functional_tensor in 0.17, but
basicsr 1.4.2 imports from it at module import time. Re-export the modern
functional surfaces under the old module name so those imports resolve.
"""

FILES["settings.gradle.kts"] = """pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = "FaceSwapStudio"
include(":app")
"""

FILES["build.gradle.kts"] = """plugins {
    id("com.android.application") version "8.5.2" apply false
    id("org.jetbrains.kotlin.android") version "2.0.20" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.0.20" apply false
}
"""

FILES["gradle.properties"] = """org.gradle.jvmargs=-Xmx4096m -Dfile.encoding=UTF-8
android.useAndroidX=true
android.nonTransitiveRClass=true
kotlin.code.style=official
"""

FILES[".gitignore"] = """.gradle/
build/
local.properties
app/build/
app/src/main/assets/models/*.onnx
app/src/main/assets/models/*.task
!app/src/main/assets/models/.gitkeep
experiments/
tools/*.zip
"""

FILES["app/build.gradle.kts"] = """plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "ai.venice.faceswap"
    compileSdk = 34

    defaultConfig {
        applicationId = "ai.venice.faceswap"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "1.0"
        multiDexEnabled = true
        ndk { abiFilters += listOf("arm64-v8a") }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true }
    androidResources { noCompress += listOf("onnx", "task") }
    packaging { resources.excludes += "/META-INF/{AL2.0,LGPL2.1}" }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-compose:1.9.2")
    implementation(platform("androidx.compose:compose-bom:2024.09.02"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.6")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.6")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    implementation("androidx.media3:media3-exoplayer:1.4.1")
    implementation("androidx.media3:media3-ui:1.4.1")
    implementation("com.google.mediapipe:tasks-vision:0.10.14")
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.18.0")
    implementation("io.coil-kt:coil-compose:2.7.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
"""

FILES["app/proguard-rules.pro"] = """-keep class ai.onnxruntime.** { *; }
-keep class com.google.mediapipe.** { *; }
-dontwarn ai.onnxruntime.**
"""

FILES["app/src/main/AndroidManifest.xml"] = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.READ_MEDIA_VIDEO" />
    <uses-permission android:name="android.permission.READ_MEDIA_IMAGES" />
    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE"
        android:maxSdkVersion="32" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC" />
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.WAKE_LOCK" />

    <application
        android:name=".App"
        android:label="FaceSwap Studio"
        android:largeHeap="true"
        android:theme="@style/Theme.FaceSwap">

        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:theme="@style/Theme.FaceSwap">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>

        <service
            android:name=".service.RenderService"
            android:exported="false"
            android:foregroundServiceType="dataSync" />
    </application>
</manifest>
"""

FILES["app/src/main/res/values/themes.xml"] = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="Theme.FaceSwap" parent="android:Theme.Material.NoActionBar">
        <item name="android:statusBarColor">#0B0B0F</item>
        <item name="android:navigationBarColor">#0B0B0F</item>
    </style>
</resources>
"""

FILES["app/src/main/java/ai/venice/faceswap/util/Logx.kt"] = """package ai.venice.faceswap.util

import android.util.Log

object Logx {
    const val TAG = "FaceSwap"
    fun d(m: String) = Log.d(TAG, m)
    fun e(m: String, t: Throwable? = null) = Log.e(TAG, m, t)
}
"""

FILES["app/src/main/java/ai/venice/faceswap/ort/OrtRunner.kt"] = """package ai.venice.faceswap.ort

import android.content.Context
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.io.File
import java.nio.FloatBuffer

/** Wraps an ONNX session with NNAPI -> XNNPACK -> CPU fallback and model staging. */
class OrtRunner private constructor(private val session: OrtSession) : AutoCloseable {

    companion object {
        val env: OrtEnvironment by lazy { OrtEnvironment.getEnvironment() }

        fun load(ctx: Context, assetName: String, threads: Int = 4): OrtRunner {
            val dir = File(ctx.filesDir, "models").apply { mkdirs() }
            val f = File(dir, assetName)
            if (!f.exists() || f.length() == 0L) {
                ctx.assets.open("models/$assetName").use { i ->
                    f.outputStream().use { o -> i.copyTo(o) }
                }
            }
            val so = OrtSession.SessionOptions()
            so.setIntraOpNumThreads(threads)
            so.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
            val ok = runCatching { so.addNnapi() }.isSuccess ||
                     runCatching { so.addXnnpack(mapOf("intra_op_num_threads" to threads.toString())) }.isSuccess
            if (!ok) so.setIntraOpNumThreads(threads)
            return OrtRunner(env.createSession(f.absolutePath, so))
        }
    }

    val inputNames: List<String> = session.inputNames.toList()
    val outputNames: List<String> = session.outputNames.toList()

    fun outputShape(name: String): LongArray? = session.outputInfo[name]?.shape

    fun run(inputs: Map<String, OnnxTensor>): OrtSession.Result = session.run(inputs)

    fun tensor(data: FloatArray, shape: LongArray): OnnxTensor =
        OnnxTensor.createTensor(env, FloatBuffer.wrap(data), shape)

    override fun close() = session.close()
}
"""

FILES["app/src/main/java/ai/venice/faceswap/ort/Models.kt"] = """package ai.venice.faceswap.ort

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
"""

FILES["app/src/main/java/ai/venice/faceswap/media/Yuv.kt"] = """package ai.venice.faceswap.media

import android.graphics.Bitmap
import android.media.Image

object Yuv {

    fun imageToBitmap(img: Image): Bitmap {
        val w = img.width
        val h = img.height
        val yp = img.planes[0]
        val up = img.planes[1]
        val vp = img.planes[2]
        val yBuf = yp.buffer
        val uBuf = up.buffer
        val vBuf = vp.buffer
        val out = IntArray(w * h)
        for (row in 0 until h) {
            val yBase = row * yp.rowStride
            val uvRow = row / 2
            val uBase = uvRow * up.rowStride
            val vBase = uvRow * vp.rowStride
            for (col in 0 until w) {
                val yy = yBuf.get(yBase + col * yp.pixelStride).toInt() and 0xFF
                val uu = (uBuf.get(uBase + (col / 2) * up.pixelStride).toInt() and 0xFF) - 128
                val vv = (vBuf.get(vBase + (col / 2) * vp.pixelStride).toInt() and 0xFF) - 128
                val r = (yy + 1.402f * vv).toInt().coerceIn(0, 255)
                val g = (yy - 0.344136f * uu - 0.714136f * vv).toInt().coerceIn(0, 255)
                val b = (yy + 1.772f * uu).toInt().coerceIn(0, 255)
                out[row * w + col] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
            }
        }
        return Bitmap.createBitmap(out, w, h, Bitmap.Config.ARGB_8888)
    }

    /** Writes an ARGB bitmap into an encoder input Image (flexible YUV420). */
    fun bitmapToImage(bmp: Bitmap, img: Image) {
        val w = bmp.width
        val h = bmp.height
        val argb = IntArray(w * h)
        bmp.getPixels(argb, 0, w, 0, 0, w, h)
        val yp = img.planes[0]; val up = img.planes[1]; val vp = img.planes[2]
        for (row in 0 until h) {
            val yBase = row * yp.rowStride
            for (col in 0 until w) {
                val c = argb[row * w + col]
                val r = (c shr 16) and 0xFF
                val g = (c shr 8) and 0xFF
                val b = c and 0xFF
                val y = ((66 * r + 129 * g + 25 * b + 128) shr 8) + 16
                yp.buffer.put(yBase + col * yp.pixelStride, y.coerceIn(0, 255).toByte())
                if (row % 2 == 0 && col % 2 == 0) {
                    val u = ((-38 * r - 74 * g + 112 * b + 128) shr 8) + 128
                    val v = ((112 * r - 94 * g - 18 * b + 128) shr 8) + 128
                    up.buffer.put((row / 2) * up.rowStride + (col / 2) * up.pixelStride,
                        u.coerceIn(0, 255).toByte())
                    vp.buffer.put((row / 2) * vp.rowStride + (col / 2) * vp.pixelStride,
                        v.coerceIn(0, 255).toByte())
                }
            }
        }
    }

    /** Planar I420 fallback used when the encoder exposes no input Image. */
    fun bitmapToI420(bmp: Bitmap): ByteArray {
        val w = bmp.width
        val h = bmp.height
        val argb = IntArray(w * h)
        bmp.getPixels(argb, 0, w, 0, 0, w, h)
        val out = ByteArray(w * h * 3 / 2)
        var uOff = w * h
        var vOff = uOff + (w * h / 4)
        for (row in 0 until h) {
            for (col in 0 until w) {
                val c = argb[row * w + col]
                val r = (c shr 16) and 0xFF
                val g = (c shr 8) and 0xFF
                val b = c and 0xFF
                val y = ((66 * r + 129 * g + 25 * b + 128) shr 8) + 16
                out[row * w + col] = y.coerceIn(0, 255).toByte()
                if (row % 2 == 0 && col % 2 == 0) {
                    val u = ((-38 * r - 74 * g + 112 * b + 128) shr 8) + 128
                    val v = ((112 * r - 94 * g - 18 * b + 128) shr 8) + 128
                    out[uOff++] = u.coerceIn(0, 255).toByte()
                    out[vOff++] = v.coerceIn(0, 255).toByte()
                }
            }
        }
        return out
    }
}
"""

FILES["app/src/main/java/ai/venice/faceswap/det/Scrfd.kt"] = """package ai.venice.faceswap.det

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
}"""

FILES["app/src/main/java/ai/venice/faceswap/det/Landmarker.kt"] = """package ai.venice.faceswap.det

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
}"""

FILES["app/src/main/java/ai/venice/faceswap/id/ArcFace.kt"] = """package ai.venice.faceswap.id

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import android.content.Context
import android.graphics.Bitmap
import kotlin.math.sqrt

class ArcFace(ctx: Context) {

    private val runner = OrtRunner.load(ctx, Models.RECOGNIZER, threads = 2)

    /** [aligned] must be 112x112 aligned to Models.TEMPLATE_112. */
    fun embed(aligned: Bitmap): FloatArray {
        val px = IntArray(112 * 112)
        aligned.getPixels(px, 0, 112, 0, 0, 112, 112)
        val n = 112 * 112
        val chw = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = px[i]
            chw[i] = (((c shr 16) and 0xFF) - 127.5f) / 127.5f
            chw[n + i] = (((c shr 8) and 0xFF) - 127.5f) / 127.5f
            chw[2 * n + i] = ((c and 0xFF) - 127.5f) / 127.5f
        }
        var out = FloatArray(512)
        runner.tensor(chw, longArrayOf(1, 3, 112, 112)).use { t ->
            runner.run(mapOf(runner.inputNames[0] to t)).use { r ->
                @Suppress("UNCHECKED_CAST")
                out = ((r.get(0).value as Array<Array<FloatArray>>)[0])[0]
            }
        }
        return l2(out)
    }

    private fun l2(v: FloatArray): FloatArray {
        var s = 0f
        for (x in v) s += x * x
        s = sqrt(s).coerceAtLeast(1e-6f)
        for (i in v.indices) v[i] /= s
        return v
    }

    fun close() = runner.close()
}
"""

FILES["app/src/main/java/ai/venice/faceswap/id/IdentityPool.kt"] = """package ai.venice.faceswap.id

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
"""

FILES["app/src/main/java/ai/venice/faceswap/id/Enroller.kt"] = """package ai.venice.faceswap.id

import ai.venice.faceswap.det.Scrfd
import ai.venice.faceswap.swap.Geometry
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Aligns each supplied photo to 128 and builds the identity pool. */
class Enroller(ctx: Context) {

    private val ctx = ctx.applicationContext
    private val detector = Scrfd(ctx)
    private val arcface = ArcFace(ctx)

    suspend fun enroll(uris: List<Uri>): Result<IdentityPool> = withContext(Dispatchers.Default) {
        try {
            val embs = ArrayList<FloatArray>()
            val crops = ArrayList<Bitmap>()
            for (u in uris) {
                val bmp = decode(u) ?: continue
                val dets = detector.detect(bmp)
                val best = dets.maxByOrNull { it.box.width() * it.box.height() }
                if (best == null) { bmp.recycle(); continue }
                val aligned128 = align(bmp, best.kps, 128)
                val aligned112 = align(bmp, best.kps, 112)
                embs += arcface.embed(aligned112)
                crops += aligned128
                aligned112.recycle()
                bmp.recycle()
            }
            if (embs.isEmpty()) Result.failure(IllegalStateException("No face found in any photo"))
            else Result.success(IdentityPool(embs, crops))
        } catch (t: Throwable) {
            Result.failure(t)
        } finally {
            runCatching { detector.close() }
            runCatching { arcface.close() }
        }
    }

    private fun decode(u: Uri): Bitmap? = runCatching {
        ctx.contentResolver.openInputStream(u)!!.use { BitmapFactory.decodeStream(it) }
    }.getOrNull()

    private fun align(src: Bitmap, kps: FloatArray, size: Int): Bitmap {
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        Canvas(out).drawBitmap(src, Geometry.alignMatrix(kps, size),
            Paint(Paint.FILTER_BITMAP_FLAG))
        return out
    }
}
"""

FILES["app/src/main/java/ai/venice/faceswap/swap/Geometry.kt"] = """package ai.venice.faceswap.swap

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
"""

FILES["app/src/main/java/ai/venice/faceswap/swap/Mask.kt"] = """package ai.venice.faceswap.swap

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
"""

FILES["app/src/main/java/ai/venice/faceswap/swap/ColorTransfer.kt"] = """package ai.venice.faceswap.swap

import android.graphics.Bitmap
import kotlin.math.cbrt
import kotlin.math.pow
import kotlin.math.sqrt

/** Mean/std matching in CIE-Lab, applied only inside the mask. */
object ColorTransfer {

    private fun srgbToLinear(c: Float): Float {
        val v = c / 255f
        return if (v <= 0.04045f) v / 12.92f else ((v + 0.055f) / 1.055f).pow(2.4f)
    }

    private fun rgbToLab(r: Int, g: Int, b: Int): FloatArray {
        val rl = srgbToLinear(r.toFloat())
        val gl = srgbToLinear(g.toFloat())
        val bl = srgbToLinear(b.toFloat())
        val x = (0.4124f * rl + 0.3576f * gl + 0.1805f * bl) / 0.95047f
        val y = (0.2126f * rl + 0.7152f * gl + 0.0722f * bl)
        val z = (0.0193f * rl + 0.1192f * gl + 0.9505f * bl) / 1.08883f
        fun f(t: Float) = if (t > 0.008856f) cbrt(t.toDouble()).toFloat() else (7.787f * t + 16f / 116f)
        val fx = f(x); val fy = f(y); val fz = f(z)
        return floatArrayOf(116f * fy - 16f, 500f * (fx - fy), 200f * (fy - fz))
    }

    private fun labToRgb(l: Float, a: Float, b: Float): Int {
        val fy = (l + 16f) / 116f
        val fx = a / 500f + fy
        val fz = fy - b / 200f
        fun inv(t: Float) = if (t.pow(3) > 0.008856f) t.pow(3) else (t - 16f / 116f) / 7.787f
        val x = inv(fx) * 0.95047f
        val y = inv(fy)
        val z = inv(fz) * 1.08883f
        val r = 3.2406f * x - 1.5372f * y - 0.4986f * z
        val g = -0.9689f * x + 1.8758f * y + 0.0415f * z
        val bl = 0.0557f * x - 0.2040f * y + 1.0570f * z
        fun gamma(v: Float): Int {
            val c = if (v <= 0.0031308f) 12.92f * v else 1.055f * v.pow(1f / 2.4f) - 0.055f
            return (c * 255f).toInt().coerceIn(0, 255)
        }
        return (0xFF shl 24) or (gamma(r) shl 16) or (gamma(g) shl 8) or gamma(bl)
    }

    private class Stats(val mean: FloatArray, val std: FloatArray)

    private fun stats(bmp: Bitmap, mask: Bitmap?): Stats {
        val w = bmp.width; val h = bmp.height
        val px = IntArray(w * h); bmp.getPixels(px, 0, w, 0, 0, w, h)
        val mk = if (mask != null) IntArray(w * h).also { mask.getPixels(it, 0, w, 0, 0, w, h) } else null
        val sum = FloatArray(3); val sumSq = FloatArray(3); var n = 0
        for (i in px.indices) {
            if (mk != null && ((mk[i] shr 16) and 0xFF) < 40) continue
            val c = px[i]
            val lab = rgbToLab((c shr 16) and 0xFF, (c shr 8) and 0xFF, c and 0xFF)
            for (k in 0 until 3) { sum[k] += lab[k]; sumSq[k] += lab[k] * lab[k] }
            n++
        }
        if (n == 0) return Stats(FloatArray(3), FloatArray(3) { 1f })
        val mean = FloatArray(3) { sum[it] / n }
        val std = FloatArray(3) { sqrt((sumSq[it] / n - mean[it] * mean[it]).coerceAtLeast(1e-4f)) }
        return Stats(mean, std)
    }

    fun apply(swapped: Bitmap, target: Bitmap, mask: Bitmap, strength: Float = 0.8f): Bitmap {
        val s = stats(swapped, mask)
        val t = stats(target, null)
        val w = swapped.width; val h = swapped.height
        val px = IntArray(w * h); swapped.getPixels(px, 0, w, 0, 0, w, h)
        val mk = IntArray(w * h); mask.getPixels(mk, 0, w, 0, 0, w, h)
        for (i in px.indices) {
            val a = ((mk[i] shr 16) and 0xFF) / 255f
            if (a <= 0.01f) continue
            val c = px[i]
            val lab = rgbToLab((c shr 16) and 0xFF, (c shr 8) and 0xFF, c and 0xFF)
            val outLab = FloatArray(3) { k ->
                val v = (lab[k] - s.mean[k]) / s.std[k] * t.std[k] + t.mean[k]
                lab[k] + (v - lab[k]) * strength * a
            }
            px[i] = labToRgb(outLab[0], outLab[1], outLab[2])
        }
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        out.setPixels(px, 0, w, 0, 0, w, h)
        return out
    }
}
"""

FILES["app/src/main/java/ai/venice/faceswap/swap/Swapper.kt"] = """package ai.venice.faceswap.swap

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import android.content.Context
import android.graphics.Bitmap

/** inswapper_128. Source RGB, target BGR, both 1x3x128x128 in 0..1. */
class Swapper(ctx: Context) {

    private val runner = OrtRunner.load(ctx, Models.SWAPPER, threads = 4)

    fun swap(source128: Bitmap, target128: Bitmap): Bitmap {
        val src = toChw(source128, bgr = false)
        val tgt = toChw(target128, bgr = true)
        val out = FloatArray(128 * 128 * 3)
        runner.tensor(src, longArrayOf(1, 3, 128, 128)).use { s ->
            runner.tensor(tgt, longArrayOf(1, 3, 128, 128)).use { t ->
                runner.run(mapOf(runner.inputNames[0] to t, runner.inputNames[1] to s)).use { r ->
                    @Suppress("UNCHECKED_CAST")
                    val arr = ((r.get(0).value as Array<Array<FloatArray>>)[0])
                    for (c in 0 until 3) for (i in 0 until 128 * 128) out[c * 128 * 128 + i] = arr[c][i]
                }
            }
        }
        return fromChw(out, 128, 128)
    }

    private fun toChw(bmp: Bitmap, bgr: Boolean): FloatArray {
        val n = 128 * 128
        val px = IntArray(n)
        bmp.getPixels(px, 0, 128, 0, 0, 128, 128)
        val f = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = px[i]
            val r = ((c shr 16) and 0xFF) / 255f
            val g = ((c shr 8) and 0xFF) / 255f
            val b = (c and 0xFF) / 255f
            if (bgr) { f[i] = b; f[n + i] = g; f[2 * n + i] = r }
            else { f[i] = r; f[n + i] = g; f[2 * n + i] = b }
        }
        return f
    }

    private fun fromChw(f: FloatArray, w: Int, h: Int): Bitmap {
        val n = w * h
        val px = IntArray(n)
        for (i in 0 until n) {
            val b = (f[i] * 255f).toInt().coerceIn(0, 255)
            val g = (f[n + i] * 255f).toInt().coerceIn(0, 255)
            val r = (f[2 * n + i] * 255f).toInt().coerceIn(0, 255)
            px[i] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
        }
        return Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
    }

    fun close() = runner.close()
}
"""

FILES["app/src/main/java/ai/venice/faceswap/swap/Restorer.kt"] = """package ai.venice.faceswap.swap

import ai.venice.faceswap.ort.Models
import ai.venice.faceswap.ort.OrtRunner
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint

/** GFPGAN 1.4 at 512x512, input and output in -1..1. */
class Restorer(ctx: Context) {

    private val runner = OrtRunner.load(ctx, Models.RESTORER, threads = 4)
    private val size = 512

    fun restore(face128: Bitmap, targetSize: Int): Bitmap {
        val up = Bitmap.createScaledBitmap(face128, size, size, true)
        val n = size * size
        val px = IntArray(n)
        up.getPixels(px, 0, size, 0, 0, size, size)
        up.recycle()
        val f = FloatArray(3 * n)
        for (i in 0 until n) {
            val c = px[i]
            f[i] = (((c shr 16) and 0xFF) / 127.5f) - 1f
            f[n + i] = (((c shr 8) and 0xFF) / 127.5f) - 1f
            f[2 * n + i] = ((c and 0xFF) / 127.5f) - 1f
        }
        val outPx = IntArray(n)
        runner.tensor(f, longArrayOf(1, 3, size.toLong(), size.toLong())).use { t ->
            runner.run(mapOf(runner.inputNames[0] to t)).use { r ->
                @Suppress("UNCHECKED_CAST")
                val arr = ((r.get(0).value as Array<Array<FloatArray>>)[0])
                for (i in 0 until n) {
                    val rr = ((arr[0][i] + 1f) * 127.5f).toInt().coerceIn(0, 255)
                    val gg = ((arr[1][i] + 1f) * 127.5f).toInt().coerceIn(0, 255)
                    val bb = ((arr[2][i] + 1f) * 127.5f).toInt().coerceIn(0, 255)
                    outPx[i] = (0xFF shl 24) or (rr shl 16) or (gg shl 8) or bb
                }
            }
        }
        val full = Bitmap.createBitmap(outPx, size, size, Bitmap.Config.ARGB_8888)
        val resized = Bitmap.createScaledBitmap(full, targetSize, targetSize, true)
        full.recycle()
        return resized
    }

    fun blend(restored: Bitmap, original: Bitmap, alpha: Float): Bitmap {
        val out = Bitmap.createBitmap(original.width, original.height, Bitmap.Config.ARGB_8888)
        Canvas(out).apply {
            drawBitmap(original, 0f, 0f, null)
            drawBitmap(restored, 0f, 0f, Paint().apply { this.alpha = (alpha * 255).toInt() })
        }
        return out
    }

    fun close() = runner.close()
}
"""

FILES["app/src/main/java/ai/venice/faceswap/swap/FaceCompositor.kt"] = """package ai.venice.faceswap.swap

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
"""

FILES["app/src/main/java/ai/venice/faceswap/track/TrackSmoother.kt"] = """package ai.venice.faceswap.track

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
"""

FILES["app/src/main/java/ai/venice/faceswap/pipeline/Settings.kt"] = """package ai.venice.faceswap.pipeline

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
"""

FILES["app/src/main/java/ai/venice/faceswap/pipeline/Checkpoint.kt"] = """package ai.venice.faceswap.pipeline

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/** Survives process death so a long render resumes instead of restarting. */
class Checkpoint(ctx: Context, uri: String) {

    private val file = File(ctx.filesDir, "ckpt_" + key(uri) + ".json")

    private fun key(s: String): String =
        MessageDigest.getInstance("MD5").digest(s.toByteArray())
            .joinToString("") { "%02x".format(it) }

    fun save(ptsUs: Long, frameIndex: Long, framesSwapped: Long) {
        file.writeText(JSONObject().apply {
            put("ptsUs", ptsUs); put("frame", frameIndex); put("swapped", framesSwapped)
        }.toString())
    }

    fun load(): Triple<Long, Long, Long>? {
        if (!file.exists()) return null
        return runCatching {
            val j = JSONObject(file.readText())
            Triple(j.getLong("ptsUs"), j.getLong("frame"), j.getLong("swapped"))
        }.getOrNull()
    }

    fun clear() { file.delete() }
}"""

FILES["app/src/main/java/ai/venice/faceswap/pipeline/AudioCopier.kt"] = """package ai.venice.faceswap.pipeline

import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.net.Uri
import kotlin.concurrent.thread
import java.nio.ByteBuffer
import java.util.concurrent.CountDownLatch

/**
 * Stream-copies the source audio into the muxer without re-encoding.
 * The thread is created in start() and blocks on a gate until the muxer has
 * started, so track order and start timing are deterministic. prepare() is
 * idempotent: the format is read once and cached.
 */
class AudioCopier(
    private val ctx: Context,
    private val uri: Uri,
    private val track: Int
) {
    private var extractor: MediaExtractor? = null
    private var prepared: MediaFormat? = null
    private lateinit var format: MediaFormat
    private val gate = CountDownLatch(1)
    private var worker: Thread? = null
    var failure: Throwable? = null
        private set

    /** Opens the extractor once and caches the format. Safe to call repeatedly. */
    fun prepare(): MediaFormat {
        prepared?.let { return it }
        val e = MediaExtractor()
        e.setDataSource(ctx, uri, null)
        e.selectTrack(track)
        format = e.getTrackFormat(track)
        extractor = e
        prepared = format
        return format
    }

    fun start(muxer: MediaMuxer, muxTrack: Int, lock: Any) {
        worker = thread(name = "audio-copy") {
            try {
                gate.await()
                val e = extractor ?: return@thread
                val buf = ByteBuffer.allocateDirect(256 * 1024)
                val info = MediaCodec.BufferInfo()
                while (true) {
                    val sz = e.readSampleData(buf, 0)
                    if (sz < 0) break
                    info.offset = 0
                    info.size = sz
                    info.presentationTimeUs = e.sampleTime
                    info.flags = if (e.sampleFlags and MediaExtractor.SAMPLE_FLAG_SYNC != 0)
                        MediaCodec.BUFFER_FLAG_KEY_FRAME else 0
                    synchronized(lock) { muxer.writeSampleData(muxTrack, buf, info) }
                    e.advance()
                }
            } catch (t: Throwable) {
                failure = t
            }
        }
    }

    fun release() = gate.countDown()

    fun join() = worker?.join()

    fun close() {
        runCatching { extractor?.release() }
        extractor = null
        prepared = null
    }
}
"""

FILES["app/src/main/java/ai/venice/faceswap/pipeline/VideoRenderer.kt"] = """package ai.venice.faceswap.pipeline

import ai.venice.faceswap.det.Landmarker
import ai.venice.faceswap.det.Scrfd
import ai.venice.faceswap.id.ArcFace
import ai.venice.faceswap.id.IdentityPool
import ai.venice.faceswap.media.Yuv
import ai.venice.faceswap.swap.FaceCompositor
import ai.venice.faceswap.swap.Geometry
import ai.venice.faceswap.swap.Restorer
import ai.venice.faceswap.swap.Swapper
import ai.venice.faceswap.track.TrackSmoother
import ai.venice.faceswap.util.Logx
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ensureActive
import java.io.File
import kotlin.math.min

/**
 * Decode -> swap -> encode -> mux. Audio is stream-copied. Exactly one frame is
 * in flight, so an hour-long source costs no more memory than a 10s one.
 */
class VideoRenderer(
    private val ctx: Context,
    private val scope: CoroutineScope,
    private val pool: IdentityPool,
    private val req: RenderRequest,
    private val checkpoint: Checkpoint
) {
    private val detector = Scrfd(ctx)
    private val arcface = ArcFace(ctx)
    private val swapper = Swapper(ctx)
    private val landmarker = Landmarker(ctx)
    private val restorer = Restorer(ctx)
    private val smoother = TrackSmoother()

    private lateinit var outFile: File

    suspend fun render(outPath: File, onProgress: suspend (RenderProgress) -> Unit): File {
        outFile = outPath
        FaceCompositor.RestorerHolder.restorer = restorer

        val extractor = MediaExtractor()
        extractor.setDataSource(ctx, req.videoUri, null)

        var videoTrack = -1
        var audioTrack = -1
        var srcW = 0
        var srcH = 0
        var srcBitrate = 0
        var durationUs = 0L
        var srcFps = 30
        var rotation = 0
        for (i in 0 until extractor.trackCount) {
            val f = extractor.getTrackFormat(i)
            val mime = f.getString(MediaFormat.KEY_MIME) ?: continue
            if (mime.startsWith("video/") && videoTrack < 0) {
                videoTrack = i
                srcW = f.getInteger(MediaFormat.KEY_WIDTH)
                srcH = f.getInteger(MediaFormat.KEY_HEIGHT)
                if (f.containsKey(MediaFormat.KEY_BIT_RATE)) srcBitrate = f.getInteger(MediaFormat.KEY_BIT_RATE)
                if (f.containsKey(MediaFormat.KEY_DURATION)) durationUs = f.getLong(MediaFormat.KEY_DURATION)
                if (f.containsKey(MediaFormat.KEY_FRAME_RATE))
                    srcFps = f.getInteger(MediaFormat.KEY_FRAME_RATE).coerceIn(1, 120)
                if (f.containsKey(MediaFormat.KEY_ROTATION)) rotation = f.getInteger(MediaFormat.KEY_ROTATION)
            } else if (mime.startsWith("audio/")) audioTrack = i
        }
        require(videoTrack >= 0) { "No video track" }
        if (srcBitrate <= 0) srcBitrate = srcW * srcH * 4

        val scale = if (req.maxOutputHeight != null && srcH > req.maxOutputHeight)
            req.maxOutputHeight.toFloat() / srcH else 1f
        val rotSwap = rotation == 90 || rotation == 270
        var outW = (((srcW * scale).toInt() / 2) * 2).coerceAtLeast(2)
        var outH = (((srcH * scale).toInt() / 2) * 2).coerceAtLeast(2)
        if (rotSwap) { val t = outW; outW = outH; outH = t }
        val outBitrate = (srcBitrate * scale * scale).toInt().coerceAtLeast(2_000_000)
        val frameDurUs = 1_000_000L / srcFps.coerceAtLeast(1)
        val totalFrames = if (durationUs > 0) durationUs / frameDurUs else 0L

        val muxer = MediaMuxer(outFile.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
        val muxLock = Object()
        var muxVideoTrack = -1
        var muxStarted = false

        val audioCopier = if (audioTrack >= 0) AudioCopier(ctx, req.videoUri, audioTrack) else null
        audioCopier?.prepare()

        val videoFormat = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, outW, outH).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible)
            setInteger(MediaFormat.KEY_BIT_RATE, outBitrate)
            setInteger(MediaFormat.KEY_FRAME_RATE, srcFps)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            setInteger(MediaFormat.KEY_BITRATE_MODE,
                MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_VBR)
        }

        val decoder = MediaCodec.createDecoderByType(
            extractor.getTrackFormat(videoTrack).getString(MediaFormat.KEY_MIME)!!)
        val encoder = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        decoder.configure(extractor.getTrackFormat(videoTrack), null, null, 0)
        encoder.configure(videoFormat, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        decoder.start(); encoder.start()

        val ck = checkpoint.load()
        var startPtsUs = 0L
        var frameIndex = 0L
        var swappedCount = 0L
        if (ck != null) {
            extractor.seekTo(ck.first, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
            startPtsUs = ck.first; frameIndex = ck.second; swappedCount = ck.third
            Logx.d("resume from pts=" + startPtsUs + " frame=" + frameIndex)
        }

        val info = MediaCodec.BufferInfo()
        var inputDone = false
        var outputDone = false
        var framesThisSecond = 0
        var lastSecond = System.currentTimeMillis()
        var measuredFps = 0f

        while (!outputDone) {
            scope.ensureActive()

            if (!inputDone) {
                val inIdx = decoder.dequeueInputBuffer(10_000)
                if (inIdx >= 0) {
                    val buf = decoder.getInputBuffer(inIdx)!!
                    val sz = extractor.readSampleData(buf, 0)
                    if (sz < 0) {
                        decoder.queueInputBuffer(inIdx, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                        inputDone = true
                    } else {
                        decoder.queueInputBuffer(inIdx, 0, sz, extractor.sampleTime, 0)
                        extractor.advance()
                    }
                }
            }

            val dIdx = decoder.dequeueOutputBuffer(info, 10_000)
            if (dIdx >= 0) {
                val img = if (info.size > 0) decoder.getOutputImage(dIdx) else null
                if (img != null) {
                    var frame = Yuv.imageToBitmap(img)
                    img.close()
                    decoder.releaseOutputBuffer(dIdx, false)

                    if (info.presentationTimeUs >= startPtsUs) {
                        var scaled = if (scale != 1f)
                            Bitmap.createScaledBitmap(frame, outW, outH, true) else frame
                        if (scaled !== frame) frame.recycle()
                        frame = scaled
                        if (rotation != 0) {
                            val r = rotate(frame, rotation)
                            frame.recycle()
                            frame = r
                        }

                        val processed = processFrame(frame, frameIndex)
                        val finalBmp = if (processed !== frame) { frame.recycle(); processed } else frame
                        encodeFrame(encoder, finalBmp, info.presentationTimeUs)
                        finalBmp.recycle()

                        frameIndex++
                        framesThisSecond++
                        val now = System.currentTimeMillis()
                        if (now - lastSecond >= 1000) {
                            measuredFps = framesThisSecond * 1000f / (now - lastSecond)
                            framesThisSecond = 0
                            lastSecond = now
                            val remain = if (measuredFps > 0f)
                                ((totalFrames - frameIndex) / measuredFps).toLong().coerceAtLeast(0) else 0
                            onProgress(RenderProgress(frameIndex, totalFrames, measuredFps, remain, swappedCount.toInt()))
                            if (frameIndex % 120 == 0L)
                                checkpoint.save(info.presentationTimeUs, frameIndex, swappedCount)
                        }
                        if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) inputDone = true
                    }
                } else {
                    decoder.releaseOutputBuffer(dIdx, false)
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) inputDone = true
                }
            }

            val eIdx = encoder.dequeueOutputBuffer(info, 0)
            if (eIdx >= 0) {
                val buf = encoder.getOutputBuffer(eIdx)!!
                val isConfig = info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0
                if (info.size > 0 || isConfig) {
                    synchronized(muxLock) {
                        if (!muxStarted) {
                            muxVideoTrack = muxer.addTrack(encoder.outputFormat)
                            val audioMuxTrack = audioCopier?.let { muxer.addTrack(it.prepare()) }
                            muxer.start()
                            muxStarted = true
                            if (audioCopier != null && audioMuxTrack != null)
                                audioCopier.start(muxer, audioMuxTrack, muxLock)
                            audioCopier?.release()
                        }
                        if (!isConfig && info.size > 0 && muxVideoTrack >= 0) {
                            buf.position(info.offset)
                            buf.limit(info.offset + info.size)
                            muxer.writeSampleData(muxVideoTrack, buf, info)
                        }
                    }
                }
                encoder.releaseOutputBuffer(eIdx, false)
                if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) outputDone = true
            }
        }

        runCatching { decoder.stop(); decoder.release() }
        runCatching { encoder.stop(); encoder.release() }
        audioCopier?.join()
        audioCopier?.close()
        runCatching { muxer.stop(); muxer.close() }
        extractor.release()
        checkpoint.clear()
        onProgress(RenderProgress(frameIndex, totalFrames, measuredFps, 0, swappedCount.toInt()))
        return outFile
    }

    private fun rotate(src: Bitmap, degrees: Int): Bitmap {
        val m = Matrix().apply { postRotate(degrees.toFloat()) }
        return Bitmap.createBitmap(src, 0, 0, src.width, src.height, m, true)
    }

    private fun encodeFrame(encoder: MediaCodec, bmp: Bitmap, ptsUs: Long) {
        var attempts = 0
        while (true) {
            scope.ensureActive()
            val idx = encoder.dequeueInputBuffer(10_000)
            if (idx < 0) {
                if (++attempts > 200) throw IllegalStateException("encoder starved")
                continue
            }
            val img = encoder.getInputImage(idx)
            if (img != null) {
                Yuv.bitmapToImage(bmp, img)
                encoder.queueInputBuffer(idx, 0, img.width * img.height * 3 / 2, ptsUs, 0)
                return
            }
            val buf = encoder.getInputBuffer(idx)!!
            val bytes = Yuv.bitmapToI420(bmp)
            buf.clear()
            buf.put(bytes)
            encoder.queueInputBuffer(idx, 0, bytes.size, ptsUs, 0)
            return
        }
    }

    private fun processFrame(frame: Bitmap, frameIndex: Long): Bitmap {
        var current = frame
        val dets = detector.detect(frame)
        if (dets.isEmpty()) { smoother.prune(frameIndex); return current }

        for (d in dets) {
            if (d.score < 0.5f) continue
            val box = d.box
            if (box.width() < 36f) continue

            val aligned112 = cropAligned(current, d.kps, 112)
            val emb = arcface.embed(aligned112)
            if (pool.bestCos(emb) < req.swapThreshold) { aligned112.recycle(); continue }

            val pb = Geometry.expandBox(box, 1.6f, current.width, current.height)
            val px = pb.left.toInt().coerceIn(0, current.width - 1)
            val py = pb.top.toInt().coerceIn(0, current.height - 1)
            val cw = min(pb.width().toInt().coerceAtLeast(1), current.width - px)
            val ch = min(pb.height().toInt().coerceAtLeast(1), current.height - py)
            val padBmp = Bitmap.createBitmap(current, px, py, cw, ch)
            val lms = landmarker.detect(padBmp, px, py)
            padBmp.recycle()

            val tid = smoother.matchOrCreate(box, frameIndex)
            val (_, skps) = smoother.smooth(tid, box, d.kps, frameIndex)

            val src128 = pool.bestSource(emb)
            val tgt128 = cropAligned(current, skps, 128)
            val swapped = swapper.swap(src128, tgt128)
            val composed = FaceCompositor.composite(current, swapped, skps, lms, req.opts)

            if (current !== frame) current.recycle()
            current = composed
            swapped.recycle(); tgt128.recycle(); aligned112.recycle()
        }
        smoother.prune(frameIndex)
        return current
    }

    private fun cropAligned(src: Bitmap, kps: FloatArray, size: Int): Bitmap {
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        Canvas(out).drawBitmap(src, Geometry.alignMatrix(kps, size),
            Paint(Paint.FILTER_BITMAP_FLAG))
        return out
    }

    fun close() {
        runCatching { detector.close() }
        runCatching { arcface.close() }
        runCatching { swapper.close() }
        runCatching { landmarker.close() }
        runCatching { restorer.close() }
        FaceCompositor.RestorerHolder.restorer = null
    }
}
"""

FILES["app/src/main/java/ai/venice/faceswap/service/RenderService.kt"] = """package ai.venice.faceswap.service

import ai.venice.faceswap.id.Enroller
import ai.venice.faceswap.pipeline.Checkpoint
import ai.venice.faceswap.pipeline.Quality
import ai.venice.faceswap.pipeline.RenderProgress
import ai.venice.faceswap.pipeline.RenderRequest
import ai.venice.faceswap.pipeline.VideoRenderer
import ai.venice.faceswap.swap.SwapOptions
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.provider.MediaStore
import androidx.core.app.NotificationCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import java.io.File

class RenderService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private var job: Job? = null
    private var wake: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> start(intent)
            ACTION_CANCEL -> { job?.cancel(); stopSelf() }
        }
        return START_NOT_STICKY
    }

    private fun start(i: Intent) {
        val videoUri = Uri.parse(i.getStringExtra(EXTRA_VIDEO)!!)
        val faces = i.getStringArrayListExtra(EXTRA_FACES)!!.map(Uri::parse)
        val quality = Quality.valueOf(i.getStringExtra(EXTRA_QUALITY) ?: "BALANCED")
        val threshold = i.getFloatExtra(EXTRA_THRESHOLD, 0.42f)

        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH, "Rendering", NotificationManager.IMPORTANCE_LOW))
        val notif = build("Preparing models", 0)
        if (Build.VERSION.SDK_INT >= 34)
            startForeground(ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(ID, notif)

        wake = (getSystemService(POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "FaceSwap:render").apply {
                setReferenceCounted(false); acquire(8 * 60 * 60 * 1000L)
            }

        job = scope.launch {
            val out = File(cacheDir, "out_" + System.currentTimeMillis() + ".mp4")
            val opts = SwapOptions(
                useRestorer = quality != Quality.FAST,
                restorerStrength = 0.85f,
                blendStrength = 0.92f)
            val req = RenderRequest(videoUri, faces, quality,
                when (quality) {
                    Quality.BEST -> null
                    Quality.BALANCED -> 1080
                    Quality.FAST -> 720
                }, threshold, opts)

            val pool = Enroller(this@RenderService).enroll(faces).getOrElse {
                publish("Enrollment failed: " + it.message, 0)
                wake?.release(); stopSelf(); return@launch
            }

            val renderer = VideoRenderer(this@RenderService, this, pool, req,
                Checkpoint(this@RenderService, videoUri.toString()))
            try {
                val done = renderer.render(out) { p -> publishProgress(p) }
                val published = publishToGallery(done)
                broadcastDone(published.toString())
                done.delete()
            } catch (t: Throwable) {
                publish("Failed: " + t.message, 0)
            } finally {
                renderer.close()
                pool.recycle()
                wake?.release()
                stopSelf()
            }
        }
    }

    private suspend fun publishProgress(p: RenderProgress) {
        publish("Rendering " + p.percent + "% - " + "%.1f".format(p.fps) +
            " fps, ETA " + (p.etaSeconds / 60) + " min", p.percent)
        sendBroadcast(Intent(ACTION_PROGRESS)
            .putExtra(EXTRA_PERCENT, p.percent)
            .putExtra(EXTRA_FPS, p.fps)
            .putExtra(EXTRA_ETA, p.etaSeconds)
            .setPackage(packageName))
    }

    private fun publish(text: String, pct: Int) {
        getSystemService(NotificationManager::class.java).notify(ID, build(text, pct))
    }

    private fun build(text: String, pct: Int): Notification =
        NotificationCompat.Builder(this, CH)
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setContentTitle("FaceSwap Studio")
            .setContentText(text)
            .setProgress(100, pct, pct == 0)
            .setOngoing(true)
            .addAction(0, "Cancel", PendingIntent.getService(this, 0,
                Intent(this, RenderService::class.java).setAction(ACTION_CANCEL),
                PendingIntent.FLAG_IMMUTABLE))
            .build()

    private fun publishToGallery(f: File): Uri {
        val name = "FaceSwap_" + System.currentTimeMillis() + ".mp4"
        val cv = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, name)
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            put(MediaStore.Video.Media.RELATIVE_PATH, "Movies/FaceSwapStudio")
            if (Build.VERSION.SDK_INT >= 29) put(MediaStore.Video.Media.IS_PENDING, 1)
        }
        val uri = contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, cv)!!
        contentResolver.openOutputStream(uri)!!.use { o -> f.inputStream().use { it.copyTo(o) } }
        if (Build.VERSION.SDK_INT >= 29) {
            cv.clear(); cv.put(MediaStore.Video.Media.IS_PENDING, 0)
            contentResolver.update(uri, cv, null, null)
        }
        return uri
    }

    private fun broadcastDone(uri: String) {
        sendBroadcast(Intent(ACTION_DONE).putExtra(EXTRA_RESULT, uri).setPackage(packageName))
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    companion object {
        const val CH = "render"
        const val ID = 42
        const val ACTION_START = "ai.venice.faceswap.START"
        const val ACTION_CANCEL = "ai.venice.faceswap.CANCEL"
        const val ACTION_DONE = "ai.venice.faceswap.DONE"
        const val ACTION_PROGRESS = "ai.venice.faceswap.PROGRESS"
        const val EXTRA_VIDEO = "video"
        const val EXTRA_FACES = "faces"
        const val EXTRA_QUALITY = "quality"
        const val EXTRA_THRESHOLD = "threshold"
        const val EXTRA_RESULT = "result"
        const val EXTRA_PERCENT = "percent"
        const val EXTRA_FPS = "fps"
        const val EXTRA_ETA = "eta"

        fun start(ctx: Context, video: Uri, faces: List<Uri>, quality: String, threshold: Float) {
            val i = Intent(ctx, RenderService::class.java).setAction(ACTION_START)
                .putExtra(EXTRA_VIDEO, video.toString())
                .putStringArrayListExtra(EXTRA_FACES, ArrayList(faces.map(Uri::toString)))
                .putExtra(EXTRA_QUALITY, quality)
                .putExtra(EXTRA_THRESHOLD, threshold)
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
        }
    }
}
"""

FILES["app/src/main/java/ai/venice/faceswap/App.kt"] = """package ai.venice.faceswap

import android.app.Application

class App : Application()
"""

FILES["app/src/main/java/ai/venice/faceswap/MainActivity.kt"] = """package ai.venice.faceswap

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.PickVisualMediaRequest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import ai.venice.faceswap.service.RenderService
import coil.compose.AsyncImage

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = darkColorScheme()) { Screen() } }
    }

    @Composable
    private fun Screen() {
        var video by remember { mutableStateOf<Uri?>(null) }
        var faces by remember { mutableStateOf(listOf<Uri>()) }
        var quality by remember { mutableStateOf("BALANCED") }
        var threshold by remember { mutableStateOf(0.42f) }
        var result by remember { mutableStateOf<Uri?>(null) }
        var percent by remember { mutableStateOf(-1) }
        var status by remember { mutableStateOf("") }

        val perms = rememberLauncherForActivityResult(
            ActivityResultContracts.RequestMultiplePermissions()) {}
        LaunchedEffect(Unit) {
            val need = mutableListOf(Manifest.permission.READ_MEDIA_VIDEO,
                Manifest.permission.READ_MEDIA_IMAGES,
                Manifest.permission.POST_NOTIFICATIONS)
            if (Build.VERSION.SDK_INT < 33)
                need += listOf(Manifest.permission.READ_EXTERNAL_STORAGE)
            perms.launch(need.filter {
                ContextCompat.checkSelfPermission(this@MainActivity, it) != PackageManager.PERMISSION_GRANTED
            }.toTypedArray())
        }

        DisposableEffect(Unit) {
            val r = object : BroadcastReceiver() {
                override fun onReceive(c: Context?, i: Intent?) {
                    when (i?.action) {
                        RenderService.ACTION_DONE -> {
                            i.getStringExtra(RenderService.EXTRA_RESULT)?.let { result = Uri.parse(it) }
                            percent = -1; status = ""
                        }
                        RenderService.ACTION_PROGRESS -> {
                            percent = i.getIntExtra(RenderService.EXTRA_PERCENT, 0)
                            val fps = i.getFloatExtra(RenderService.EXTRA_FPS, 0f)
                            val eta = i.getLongExtra(RenderService.EXTRA_ETA, 0L)
                            status = "%.1f".format(fps) + " fps, ETA " + (eta / 60) + " min"
                        }
                    }
                }
            }
            ContextCompat.registerReceiver(this@MainActivity, r,
                IntentFilter().apply {
                    addAction(RenderService.ACTION_DONE)
                    addAction(RenderService.ACTION_PROGRESS)
                }, ContextCompat.RECEIVER_NOT_EXPORTED)
            onDispose { unregisterReceiver(r) }
        }

        val videoPick = rememberLauncherForActivityResult(
            ActivityResultContracts.PickVisualMedia()) { video = it }
        val facePick = rememberLauncherForActivityResult(
            ActivityResultContracts.PickMultipleVisualMedia(20)) { uris ->
            faces = (faces + uris).distinct().take(20)
        }

        Column(Modifier.fillMaxSize().padding(16.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("FaceSwap Studio", style = MaterialTheme.typography.headlineMedium)
            Text("Local, private, on-device video face swap.",
                style = MaterialTheme.typography.bodySmall, color = Color.Gray)

            Button(onClick = {
                videoPick.launch(PickVisualMediaRequest(
                    ActivityResultContracts.PickVisualMedia.VideoOnly))
            }, modifier = Modifier.fillMaxWidth()) {
                Text(if (video == null) "1. Choose video" else "Video selected - replace")
            }

            Button(onClick = {
                facePick.launch(PickVisualMediaRequest(
                    ActivityResultContracts.PickVisualMedia.ImageOnly))
            }, modifier = Modifier.fillMaxWidth()) {
                Text("2. Add face photos (" + faces.size + "/20)")
            }
            Text("Add 8-15 photos: front, both profiles, 3/4 turns, varied light.",
                style = MaterialTheme.typography.bodySmall, color = Color.Gray)

            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(faces) { u ->
                    AsyncImage(u, null, modifier = Modifier.size(72.dp),
                        contentScale = ContentScale.Crop)
                }
            }

            Text("3. Quality")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("BEST" to "Best", "BALANCED" to "Balanced", "FAST" to "Fast").forEach { (k, label) ->
                    FilterChip(selected = quality == k, onClick = { quality = k },
                        label = { Text(label) })
                }
            }

            Text("4. Match strictness: " + "%.2f".format(threshold))
            Slider(value = threshold, onValueChange = { threshold = it }, valueRange = 0.25f..0.65f)

            Button(enabled = video != null && faces.isNotEmpty(), onClick = {
                RenderService.start(this@MainActivity, video!!, faces, quality, threshold)
                percent = 0
            }, modifier = Modifier.fillMaxWidth()) {
                Text("5. Start render")
            }

            if (percent >= 0) {
                LinearProgressIndicator(progress = { percent / 100f },
                    modifier = Modifier.fillMaxWidth())
                Text(percent.toString() + "%  " + status,
                    style = MaterialTheme.typography.bodySmall)
            }

            result?.let { r ->
                Text("Done - saved to Movies/FaceSwapStudio", color = Color(0xFF7CD992))
                AsyncImage(r, null, modifier = Modifier.fillMaxWidth().height(220.dp),
                    contentScale = ContentScale.Fit)
            }
            Spacer(Modifier.height(40.dp))
        }
    }
}
"""

FILES["tools/download_models.py"] = """#!/usr/bin/env python3
import os, sys, zipfile, shutil, urllib.request

OUT = os.path.join("app", "src", "main", "assets", "models")
os.makedirs(OUT, exist_ok=True)
WANT = {"det_10g.onnx", "w600k_r50.onnx"}


def get(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print("skip", dest)
        return
    print("downloading", url)
    urllib.request.urlretrieve(url, dest)


def have_all_wanted():
    for n in WANT:
        p = os.path.join(OUT, n)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return False
    return True


get("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task",
    os.path.join(OUT, "face_landmarker.task"))

if have_all_wanted():
    print("skip buffalo_l.zip (both detector files already present)")
else:
    zip_path = "tools/buffalo_l.zip"
    get("https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip",
        zip_path)
    with zipfile.ZipFile(zip_path) as z:
        got = set()
        for info in z.infolist():
            base = os.path.basename(info.filename)
            if base in WANT and base not in got:
                with z.open(info) as src, open(os.path.join(OUT, base), "wb") as dst:
                    shutil.copyfileobj(src, dst)
                got.add(base)
                print("extracted", base, info.file_size, "bytes")
        missing = WANT - got
        if missing:
            print("missing from archive:", sorted(missing))
            print("archive contains:", [i.filename for i in z.infolist()])
            sys.exit(1)

get("https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx",
    os.path.join(OUT, "inswapper_128.onnx"))
print("done")
"""

FILES["tools/export_gfpgan.py"] = """#!/usr/bin/env python3
import torch
from gfpgan import GFPGANer

OUT = "app/src/main/assets/models/gfpgan_1.4.onnx"
PTH = "experiments/pretrained_models/GFPGANv1.4.pth"


class Wrap(torch.nn.Module):
    def __init__(self, net):
        super().__init__()
        self.net = net

    def forward(self, x):
        out = self.net(x)
        if isinstance(out, (tuple, list)):
            out = out[0]
        return out


restorer = GFPGANer(model_path=PTH, upscale=1, arch="clean",
                    channel_multiplier=2, bg_upsampler=None)

net = restorer.gfpgan.eval()
m = Wrap(net).eval()

dummy = torch.randn(1, 3, 512, 512)

with torch.no_grad():
    y = m(dummy)
print("dry run ok", tuple(y.shape))

torch.onnx.export(
    m, dummy, OUT,
    input_names=["input"],
    output_names=["output"],
    opset_version=17,
    do_constant_folding=True,
    dynamo=False,
)
print("exported", OUT)"""


def die(msg):
    print()
    print("FATAL: " + msg)
    sys.exit(1)


def w(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def find_or_install_jdk():
    for cand in sorted(glob.glob("/usr/lib/jvm/java-17-openjdk-*")) + [str(Path.home() / "jdk17")]:
        if (Path(cand) / "bin" / "java").exists():
            return cand
    print("JDK 17 absent, fetching from Adoptium")
    tgz = "/tmp/jdk17.tar.gz"
    r = subprocess.run(["curl", "-sSL", "-o", tgz,
        "https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse"])
    if r.returncode != 0 or not Path(tgz).exists() or Path(tgz).stat().st_size < 1_000_000:
        die("JDK download failed; run: sudo apt-get install -y openjdk-17-jdk")
    tmp = Path.home() / "jdk17tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    subprocess.run(["tar", "-xzf", tgz, "-C", str(tmp)], check=True)
    inner = sorted(p for p in tmp.iterdir() if p.is_dir() and p.name.startswith("jdk-17"))
    if not inner:
        die("unexpected JDK archive layout")
    target = Path.home() / "jdk17"
    shutil.rmtree(target, ignore_errors=True)
    shutil.move(str(inner[0]), str(target))
    return str(target)


def pin_jdk():
    jdk = find_or_install_jdk()
    v = subprocess.run([jdk + "/bin/java", "-version"], capture_output=True, text=True)
    out = (v.stdout or "") + (v.stderr or "")
    if '"17.' not in out:
        die("JDK at %s is not 17:\n%s" % (jdk, out.strip()))
    Path("/usr/lib/jvm").mkdir(parents=True, exist_ok=True)
    link = Path("/usr/lib/jvm/java-17-openjdk-amd64")
    subprocess.run(["sudo", "ln", "-sfn", jdk, str(link)], check=False)
    gp = Path("gradle.properties")
    lines = [l for l in gp.read_text().splitlines() if not l.startswith("org.gradle.java.home")]
    lines.append("org.gradle.java.home=" + jdk)
    gp.write_text("\n".join(lines) + "\n", newline="\n")
    os.environ["JAVA_HOME"] = jdk
    os.environ["PATH"] = jdk + "/bin:" + os.environ.get("PATH", "")
    print("JDK 17 pinned:", jdk)


def make_wrapper():
    if Path("gradlew").exists() and Path("gradle/wrapper/gradle-wrapper.jar").exists():
        print("wrapper already present")
        return
    g = Path("/tmp/gradle-8.7/bin/gradle")
    if not g.exists():
        print("fetching gradle 8.7")
        subprocess.run(["bash", "-lc",
            "curl -sSLo /tmp/g.zip https://services.gradle.org/distributions/gradle-8.7-bin.zip"
            " && unzip -q -o /tmp/g.zip -d /tmp"], check=True)
    subprocess.run([str(g), "wrapper", "--gradle-version", "8.7",
                    "--distribution-type", "bin"], check=True)
    os.chmod("gradlew", 0o755)
    print("wrapper generated")


def ensure_sdk():
    home = Path.home() / "android-sdk"
    if (home / "platforms" / "android-34").exists() and (home / "build-tools" / "34.0.0").exists():
        print("SDK already installed")
        return str(home)
    ct = home / "cmdline-tools"
    ct.mkdir(parents=True, exist_ok=True)
    if not (ct / "latest" / "bin" / "sdkmanager").exists():
        subprocess.run(["bash", "-lc",
            'cd "$HOME/android-sdk/cmdline-tools" && curl -sSLo cl.zip '
            'https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip'
            ' && unzip -q cl.zip && mv cmdline-tools latest && rm cl.zip'], check=True)
    env = dict(os.environ)
    env["ANDROID_HOME"] = str(home)
    env["PATH"] = str(ct / "latest" / "bin") + ":" + env.get("PATH", "")
    subprocess.run(["bash", "-lc", "yes | sdkmanager --licenses >/dev/null"], env=env)
    r = subprocess.run(["sdkmanager", "platforms;android-34", "build-tools;34.0.0", "platform-tools"],
                       env=env)
    if r.returncode != 0 or not (home / "platforms" / "android-34").exists():
        die("SDK install failed")
    print("SDK installed at", home)
    return str(home)


def local_props(sdk):
    Path("local.properties").write_text("sdk.dir=" + sdk + "\n", newline="\n")
    print("local.properties ->", sdk)


def fetch_models():
    subprocess.run(["python3", "-m", "pip", "install", "-q", "--upgrade", "pip"], check=True)
    subprocess.run(["python3", "-m", "pip", "install", "-q", "gfpgan==1.3.8", "onnx==1.15.0",
                    "torch==2.1.0", "torchvision==0.16.0",
                    "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
    Path("experiments/pretrained_models").mkdir(parents=True, exist_ok=True)
    subprocess.run(["curl", "-sSLo", "experiments/pretrained_models/GFPGANv1.4.pth",
        "https://github.com/TencentARC/GFPGAN/releases/download/v1.3.4/GFPGANv1.4.pth"], check=True)
    subprocess.run(["python3", "tools/download_models.py"], check=True)
    subprocess.run(["python3", "tools/export_gfpgan.py"], check=True)


def read(p):
    q = Path(p)
    return q.read_text() if q.is_file() else ""


def verify():
    need = ["settings.gradle.kts", "build.gradle.kts", "gradle.properties", ".gitignore",
            "app/build.gradle.kts", "app/proguard-rules.pro",
            "app/src/main/AndroidManifest.xml", "app/src/main/res/values/themes.xml",
            "tools/download_models.py", "tools/export_gfpgan.py",
            "gradlew", "gradle/wrapper/gradle-wrapper.jar"]
    bad = 0
    for f in need:
        p = Path(f)
        if p.is_file() and p.stat().st_size > 0:
            print("OK  ", f)
        else:
            print("MISS", f); bad += 1
    man = read("app/src/main/AndroidManifest.xml")
    if "dataSync" not in man:
        print("MISS dataSync in manifest"); bad += 1
    if "mediaProcessing" in man:
        print("STALE mediaProcessing in manifest"); bad += 1
    if "FOREGROUND_SERVICE_DATA_SYNC" not in man:
        print("MISS DATA_SYNC permission"); bad += 1
    svc = read("app/src/main/java/ai/venice/faceswap/service/RenderService.kt")
    if "FOREGROUND_SERVICE_TYPE_DATA_SYNC" not in svc:
        print("MISS DATA_SYNC service constant"); bad += 1
    ac = read("app/src/main/java/ai/venice/faceswap/pipeline/AudioCopier.kt")
    if "prepared?.let { return it }" not in ac:
        print("MISS idempotent prepare()"); bad += 1
    if not list((Path.home() / "gfpgan-venv").glob(
            "lib/python*/site-packages/torchvision/transforms/functional_tensor.py")):
        print("MISS torchvision shim"); bad += 1
    lm = read("app/src/main/java/ai/venice/faceswap/det/Landmarker.kt")
    if '"models/" + Models.LANDMARKER' not in lm:
        print("MISS landmarker asset prefix"); bad += 1
    sc = read("app/src/main/java/ai/venice/faceswap/det/Scrfd.kt")
    if "perLoc" not in sc:
        print("MISS scrfd anchor decode"); bad += 1
    kt = len(list(Path("app/src/main/java").rglob("*.kt")))
    models = len([p for p in Path("app/src/main/assets/models").glob("*")
                  if p.suffix in (".onnx", ".task")])
    print("kotlin files:", kt, "(need 23)")
    print("model files :", models, "(need 5)")
    if kt != 23: bad += 1
    if models != 5: bad += 1
    return bad


def main():
    print("writing", len(FILES), "files into", Path.cwd())
    for path, text in FILES.items():
        w(path, text)
    w("app/src/main/assets/models/.gitkeep", "")
    print("files written")
    pin_jdk()
    make_wrapper()
    sdk = ensure_sdk()
    local_props(sdk)
    if "--models" in sys.argv or "--full" in sys.argv:
        fetch_models()
    bad = verify()
    print()
    if bad:
        print("INCOMPLETE - fix the MISS/STALE/short counts above.")
        if "--models" not in sys.argv:
            print("Models need: python3 setup.py --models")
        sys.exit(1)
    print("ALL CHECKS PASSED. Build with:")
    print("  export ANDROID_HOME=$HOME/android-sdk")
    print("  export JAVA_HOME=$HOME/jdk17")
    print("  ./gradlew --stop && ./gradlew :app:assembleDebug")
    print("APK: app/build/outputs/apk/debug/app-debug.apk")


if __name__ == "__main__":
    main()
