package ai.venice.faceswap.pipeline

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
