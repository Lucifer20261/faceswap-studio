package ai.venice.faceswap.pipeline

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
}