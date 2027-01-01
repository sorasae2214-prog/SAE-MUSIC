package com.saemusic.app

import android.media.MediaPlayer
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

private const val API_BASE = "https://sae-music-api.onrender.com"
private val Navy = Color(0xFF101827)
private val Panel = Color(0xFF1B2638)
private val Orange = Color(0xFFFF8A32)
private val Muted = Color(0xFF9EACC0)

private object SaeApi {
    fun installationId(context: android.content.Context): String {
        val prefs = context.getSharedPreferences("sae_music", android.content.Context.MODE_PRIVATE)
        val existing = prefs.getString("installation_id", null)
        if (!existing.isNullOrBlank()) return existing
        val created = UUID.randomUUID().toString()
        prefs.edit().putString("installation_id", created).apply()
        return created
    }

    private fun request(path: String, method: String = "GET", body: JSONObject? = null, clientId: String): JSONObject {
        val connection = (URL(API_BASE + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 20000
            readTimeout = 90000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("x-client-id", clientId)
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            val json = if (text.isBlank()) JSONObject() else JSONObject(text)
            if (code !in 200..299) {
                throw IllegalStateException(json.optString("detail", "خطای سرور ($code)"))
            }
            return json
        } finally {
            connection.disconnect()
        }
    }

    fun health(clientId: String) = request("/health", clientId = clientId)
    fun quota(clientId: String) = request("/api/v1/quota", clientId = clientId)
    fun generateLyrics(prompt: String, style: String, language: String, singer: String, clientId: String) =
        request("/api/v1/songwriting/generate", "POST", JSONObject()
            .put("prompt", prompt).put("style", style).put("language", language).put("singer", singer), clientId)

    fun startSong(lyrics: String, style: String, singer: String, clientId: String) =
        request("/api/v1/songs", "POST", JSONObject()
            .put("mode", "lyrics").put("lyrics", lyrics).put("style", style)
            .put("singer", singer).put("output_format", "mp3").put("duration", 150), clientId)

    fun status(taskId: String, clientId: String) =
        request("/api/v1/songs/$taskId/status", clientId = clientId)

    fun result(taskId: String, clientId: String) =
        request("/api/v1/songs/$taskId/result", clientId = clientId)
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { SaeMusicApp() }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SaeMusicApp() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val clientId = remember { SaeApi.installationId(context) }
    var prompt by remember { mutableStateOf("") }
    var lyrics by remember { mutableStateOf("") }
    var style by remember { mutableStateOf("پاپ احساسی") }
    var language by remember { mutableStateOf("فارسی") }
    var singer by remember { mutableStateOf("مرد") }
    var selectedTab by remember { mutableIntStateOf(0) }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("در حال بررسی اتصال سرور...") }
    var remaining by remember { mutableIntStateOf(5) }
    var taskId by remember { mutableStateOf("") }
    var audioUrl by remember { mutableStateOf("") }
    var playing by remember { mutableStateOf(false) }
    val mediaPlayer = remember { MediaPlayer() }
    DisposableEffect(Unit) { onDispose { runCatching { mediaPlayer.release() } } }
    val styles = listOf("پاپ احساسی", "پاپ مدرن", "راک", "سنتی ایرانی", "بندری", "الکترونیک", "آرام و سینمایی")

    LaunchedEffect(Unit) {
        runCatching {
            val health = withContext(Dispatchers.IO) { SaeApi.health(clientId) }
            val quota = withContext(Dispatchers.IO) { SaeApi.quota(clientId) }
            remaining = quota.optInt("remaining", 5)
            status = if (health.optString("engine_status") == "online") "سرور SAE MUSIC و ACE-Step متصل هستند"
                else "API متصل است؛ سرور GPU ACE-Step هنوز تنظیم نشده است"
        }.onFailure { status = "خطای اتصال: ${it.message}" }
    }

    MaterialTheme(colorScheme = darkColorScheme(
        primary = Orange, background = Navy, surface = Panel,
        onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(
            containerColor = Navy,
            bottomBar = {
                NavigationBar(containerColor = Panel, contentColor = Color.White) {
                    NavigationBarItem(selected = selectedTab == 0, onClick = { selectedTab = 0 },
                        icon = { Icon(Icons.Default.AutoAwesome, null) }, label = { Text("ساخت موسیقی") })
                    NavigationBarItem(selected = selectedTab == 1, onClick = { selectedTab = 1 },
                        icon = { Icon(Icons.Default.LibraryMusic, null) }, label = { Text("کتابخانه") })
                    NavigationBarItem(selected = selectedTab == 2, onClick = { selectedTab = 2 },
                        icon = { Icon(Icons.Default.Settings, null) }, label = { Text("تنظیمات") })
                }
            }
        ) { padding ->
            if (selectedTab == 0) {
                Column(
                    Modifier.fillMaxSize().padding(padding).verticalScroll(rememberScrollState())
                        .background(Brush.verticalGradient(listOf(Navy, Color(0xFF17243A))))
                        .padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp)
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Surface(shape = RoundedCornerShape(16.dp), color = Orange, modifier = Modifier.size(52.dp)) {
                            Box(contentAlignment = Alignment.Center) {
                                Icon(Icons.Default.GraphicEq, null, tint = Navy, modifier = Modifier.size(32.dp))
                            }
                        }
                        Spacer(Modifier.width(12.dp))
                        Column {
                            Text("SAE MUSIC", fontSize = 25.sp, fontWeight = FontWeight.Black, color = Color.White)
                            Text("استودیوی هوشمند موسیقی", color = Muted, fontSize = 12.sp)
                        }
                        Spacer(Modifier.weight(1f))
                        Icon(Icons.Default.AccountCircle, null, tint = Muted, modifier = Modifier.size(30.dp))
                    }
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text("ایده آهنگت را بنویس", fontSize = 19.sp, fontWeight = FontWeight.Bold)
                            OutlinedTextField(
                                value = prompt, onValueChange = { prompt = it },
                                modifier = Modifier.fillMaxWidth(), minLines = 3,
                                placeholder = { Text("مثلاً یک آهنگ عاشقانه و پرانرژی درباره انتظار...") },
                                shape = RoundedCornerShape(14.dp), colors = fieldColors()
                            )
                            Text("سبک موسیقی", color = Muted)
                            var expanded by remember { mutableStateOf(false) }
                            ExposedDropdownMenuBox(expanded = expanded, onExpandedChange = { expanded = !expanded }) {
                                OutlinedTextField(value = style, onValueChange = {}, readOnly = true,
                                    modifier = Modifier.menuAnchor().fillMaxWidth(),
                                    trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded) },
                                    colors = fieldColors(), shape = RoundedCornerShape(12.dp))
                                ExposedDropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                                    styles.forEach { item ->
                                        DropdownMenuItem(text = { Text(item) }, onClick = { style = item; expanded = false })
                                    }
                                }
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                ChoiceField("زبان", language, listOf("فارسی", "English", "دو زبانه"), Modifier.weight(1f)) { language = it }
                                ChoiceField("خواننده", singer, listOf("مرد", "زن"), Modifier.weight(1f)) { singer = it }
                            }
                            Button(
                                enabled = !busy && prompt.trim().length >= 5,
                                onClick = {
                                    scope.launch {
                                        busy = true
                                        status = "در حال ساخت ترانه..."
                                        try {
                                            val data = withContext(Dispatchers.IO) {
                                                SaeApi.generateLyrics(prompt.trim(), style, language, singer, clientId)
                                            }
                                            lyrics = data.optString("lyrics")
                                            remaining = data.optInt("remaining", remaining)
                                            status = "ترانه ساخته شد؛ متن را می‌توانی ویرایش کنی."
                                        } catch (e: Exception) { status = "خطا: ${e.message}" }
                                        finally { busy = false }
                                    }
                                },
                                modifier = Modifier.fillMaxWidth().height(54.dp),
                                shape = RoundedCornerShape(14.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Orange)
                            ) {
                                if (busy) CircularProgressIndicator(modifier = Modifier.size(20.dp), color = Navy, strokeWidth = 2.dp)
                                else Icon(Icons.Default.AutoAwesome, null, tint = Navy)
                                Spacer(Modifier.width(8.dp))
                                Text("ساخت ترانه با هوش مصنوعی", color = Navy, fontWeight = FontWeight.Bold)
                            }
                            Text("سهمیه باقی‌مانده امروز: $remaining از ۵", color = Muted, fontSize = 12.sp)
                        }
                    }
                    if (lyrics.isNotBlank()) {
                        Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                Text("متن ترانه (قابل ویرایش)", fontWeight = FontWeight.Bold)
                                OutlinedTextField(value = lyrics, onValueChange = { lyrics = it },
                                    modifier = Modifier.fillMaxWidth(), minLines = 8, colors = fieldColors())
                                Button(
                                    enabled = !busy && lyrics.trim().length >= 10,
                                    onClick = {
                                        scope.launch {
                                            busy = true
                                            audioUrl = ""
                                            try {
                                                status = "در حال ارسال آهنگ به صف ACE-Step..."
                                                val started = withContext(Dispatchers.IO) {
                                                    SaeApi.startSong(lyrics, style, singer, clientId)
                                                }
                                                taskId = started.optString("task_id", started.optString("request_id"))
                                                remaining = started.optInt("remaining", remaining)
                                                status = "در صف تولید موسیقی؛ شناسه: $taskId"
                                                var finished = false
                                                for (attempt in 0 until 180) {
                                                    delay(5000)
                                                    val current = withContext(Dispatchers.IO) { SaeApi.status(taskId, clientId) }
                                                    val state = current.optString("status")
                                                    if (state == "failed") throw IllegalStateException(current.optString("error", "تولید ناموفق بود"))
                                                    if (state == "succeeded") {
                                                        val result = withContext(Dispatchers.IO) { SaeApi.result(taskId, clientId) }
                                                        audioUrl = API_BASE + result.optString("audio_url")
                                                        status = "آهنگ آماده پخش است."
                                                        finished = true
                                                        break
                                                    }
                                                    status = "در حال تولید موسیقی... ($state)"
                                                }
                                                if (!finished) status = "هنوز در صف تولید است؛ بعداً دوباره وضعیت را بررسی کن."
                                            } catch (e: Exception) { status = "خطا در تولید آهنگ: ${e.message}" }
                                            finally { busy = false }
                                        }
                                    },
                                    modifier = Modifier.fillMaxWidth().height(54.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = Orange),
                                    shape = RoundedCornerShape(14.dp)
                                ) {
                                    Icon(Icons.Default.MusicNote, null, tint = Navy)
                                    Spacer(Modifier.width(8.dp))
                                    Text("ساخت آهنگ کامل با ACE-Step", color = Navy, fontWeight = FontWeight.Bold)
                                }
                            }
                        }
                    }
                    if (audioUrl.isNotBlank()) {
                        Button(onClick = {
                            try {
                                mediaPlayer.reset()
                                mediaPlayer.setDataSource(context, Uri.parse(audioUrl))
                                mediaPlayer.setOnPreparedListener { it.start(); playing = true }
                                mediaPlayer.setOnCompletionListener { playing = false }
                                mediaPlayer.prepareAsync()
                                status = "در حال آماده‌سازی پخش..."
                            } catch (e: Exception) { status = "خطای پخش: ${e.message}" }
                        }, modifier = Modifier.fillMaxWidth()) {
                            Icon(if (playing) Icons.Default.VolumeUp else Icons.Default.PlayArrow, null)
                            Spacer(Modifier.width(8.dp))
                            Text("پخش آهنگ ساخته‌شده")
                        }
                    }
                    Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Default.CloudQueue, null, tint = Orange)
                            Spacer(Modifier.width(10.dp))
                            Text(status, color = Muted, fontSize = 12.sp)
                        }
                    }
                    Text("تولید موسیقی نیازمند اتصال سرور GPU ACE-Step است.", color = Muted, fontSize = 11.sp)
                }
            } else {
                Box(Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.Center) {
                    Text(if (selectedTab == 1) "کتابخانه پروژه‌ها در نسخه بعدی تکمیل می‌شود" else "تنظیمات SAE MUSIC",
                        color = Color.White)
                }
            }
        }
    }
}

@Composable
private fun fieldColors() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = Orange, unfocusedBorderColor = Color(0xFF43516A),
    focusedTextColor = Color.White, unfocusedTextColor = Color.White,
    focusedPlaceholderColor = Muted, unfocusedPlaceholderColor = Muted
)

@Composable
private fun ChoiceField(title: String, value: String, options: List<String>, modifier: Modifier = Modifier, onSelect: (String) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Column(modifier) {
        Text(title, color = Muted, fontSize = 12.sp)
        Box {
            OutlinedButton(onClick = { expanded = true }, modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White)) {
                Text(value)
                Spacer(Modifier.weight(1f))
                Icon(Icons.Default.ExpandMore, null)
            }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                options.forEach { option ->
                    DropdownMenuItem(text = { Text(option) }, onClick = { onSelect(option); expanded = false })
                }
            }
        }
    }
}
