package ai.venice.faceswap.pipeline

import android.content.Context
import org.json.JSONObject
import java.io.File

/** Survives process death so a long render resumes instead of restarting. */
class Checkpoint(ctx: Context, key: String) {

    private val file = File(ctx.filesDir, "ckpt_" + key + ".json")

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
}
