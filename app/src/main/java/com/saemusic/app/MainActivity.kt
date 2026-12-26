package com.saemusic.app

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
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val Navy = Color(0xFF101827)
private val Panel = Color(0xFF1B2638)
private val Orange = Color(0xFFFF8A32)
private val Muted = Color(0xFF9EACC0)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { SaeMusicApp() }
    }
}

@Composable
fun SaeMusicApp() {
    var prompt by remember { mutableStateOf("") }
    var lyrics by remember { mutableStateOf("") }
    var style by remember { mutableStateOf("پاپ احساسی") }
    var language by remember { mutableStateOf("فارسی") }
    var singer by remember { mutableStateOf("مرد") }
    var selectedTab by remember { mutableIntStateOf(0) }
    val styles = listOf("پاپ احساسی", "پاپ مدرن", "راک", "سنتی ایرانی", "بندری", "الکترونیک", "آرام و سینمایی")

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
                                ChoiceField("زبان", language, listOf("فارسی", "English", "دو زبانه")) { language = it }
                                ChoiceField("خواننده", singer, listOf("مرد", "زن")) { singer = it }
                            }
                            Button(
                                onClick = { lyrics = "برای تولید ترانه، ابتدا سرور SAE MUSIC را متصل کنید." },
                                modifier = Modifier.fillMaxWidth().height(54.dp),
                                shape = RoundedCornerShape(14.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Orange)
                            ) {
                                Icon(Icons.Default.AutoAwesome, null, tint = Navy)
                                Spacer(Modifier.width(8.dp))
                                Text("ساخت ترانه با هوش مصنوعی", color = Navy, fontWeight = FontWeight.Bold)
                            }
                            Text("سهمیه رایگان: ۵ تولید در روز", color = Muted, fontSize = 12.sp)
                        }
                    }
                    if (lyrics.isNotBlank()) {
                        Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                            Column(Modifier.padding(16.dp)) {
                                Text("نتیجه", fontWeight = FontWeight.Bold)
                                Spacer(Modifier.height(8.dp))
                                Text(lyrics, color = Muted)
                            }
                        }
                    }
                    Text("نسخه آغازین رابط کاربری • موتور تولید آنلاین پس از اتصال امن سرور فعال می‌شود",
                        color = Muted, fontSize = 11.sp)
                }
            } else {
                Box(Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.Center) {
                    Text(if (selectedTab == 1) "کتابخانه پروژه‌ها به‌زودی فعال می‌شود" else "تنظیمات SAE MUSIC",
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
private fun ChoiceField(title: String, value: String, options: List<String>, onSelect: (String) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Column(Modifier.weight(1f)) {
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
