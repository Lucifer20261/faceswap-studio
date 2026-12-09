package ai.venice.faceswap.ort

import android.content.Context
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import ai.onnxruntime.TensorInfo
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

    fun outputShape(name: String): LongArray? =
        (session.outputInfo[name]?.info as? TensorInfo)?.shape

    fun run(inputs: Map<String, OnnxTensor>): OrtSession.Result = session.run(inputs)

    fun tensor(data: FloatArray, shape: LongArray): OnnxTensor =
        OnnxTensor.createTensor(env, FloatBuffer.wrap(data), shape)

    override fun close() = session.close()
}
