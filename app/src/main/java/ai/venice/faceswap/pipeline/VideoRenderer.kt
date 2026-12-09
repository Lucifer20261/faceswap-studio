package ai.venice.faceswap.pipeline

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
                if (++attempts > 200) Logx.e("encoder starved")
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
