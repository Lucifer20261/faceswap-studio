package ai.venice.faceswap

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
import androidx.activity.result.PickVisualMediaRequest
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
