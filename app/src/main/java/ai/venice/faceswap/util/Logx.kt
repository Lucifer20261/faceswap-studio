package ai.venice.faceswap.util

import android.util.Log

object Logx {
    const val TAG = "FaceSwap"
    fun d(m: String) = Log.d(TAG, m)
    fun e(m: String, t: Throwable? = null) = Log.e(TAG, m, t)
}
