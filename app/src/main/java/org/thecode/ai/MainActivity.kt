package org.thecode.ai

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import com.chaquo.python.Python
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.File

private val Ink = Color(0xFF10131C)
private val Panel = Color(0xFF1A2030)
private val Cyan = Color(0xFF55D6E8)
private val Muted = Color(0xFF9AA7BC)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { TheCodeApp() }
    }
}

private data class TeacherInfo(val name: String, val status: String)
private data class TrainingStats(val collected: Int = 0, val approved: Int = 0)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TheCodeApp() {
    val context = LocalContext.current
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf("Accueil") }
    var engineStatus by remember { mutableStateOf("Démarrage du moteur Python…") }
    var stats by remember { mutableStateOf(TrainingStats()) }
    var teachers by remember { mutableStateOf(emptyList<TeacherInfo>()) }

    LaunchedEffect(Unit) {
        try {
            val result = withContext(Dispatchers.IO) {
                val py = Python.getInstance()
                val module = py.getModule("mobile_api")
                module.callAttr("initialize", File(context.filesDir, "thecode").absolutePath).toString()
            }
            val health = JSONObject(result)
            engineStatus = if (health.optBoolean("ok")) "Moteur Python prêt" else "Moteur indisponible"
            refreshPythonData(
                onStats = { stats = it },
                onTeachers = { teachers = it }
            )
        } catch (error: Exception) {
            engineStatus = "Erreur Python : ${error.message ?: "inconnue"}"
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(
                drawerContainerColor = Panel,
                drawerContentColor = Color.White
            ) {
                Spacer(Modifier.height(22.dp))
                Text("THE CODE", modifier = Modifier.padding(horizontal = 22.dp),
                    style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                Text("Code-1 · Studio", modifier = Modifier.padding(start = 22.dp, bottom = 18.dp),
                    color = Cyan)
                HorizontalDivider(color = Muted.copy(alpha = 0.2f))
                listOf("Accueil", "Entraînement", "Agents", "Paramètres").forEach { item ->
                    NavigationDrawerItem(
                        label = { Text(item) },
                        selected = page == item,
                        onClick = {
                            page = item
                            scope.launch { drawerState.close() }
                        },
                        icon = {
                            Icon(
                                when (item) {
                                    "Accueil" -> Icons.Default.Home
                                    "Entraînement" -> Icons.Default.School
                                    "Agents" -> Icons.Default.Groups
                                    else -> Icons.Default.Settings
                                }, contentDescription = null
                            )
                        },
                        modifier = Modifier.padding(NavigationDrawerItemDefaults.ItemPadding),
                        colors = NavigationDrawerItemDefaults.colors(
                            selectedContainerColor = Cyan.copy(alpha = 0.16f),
                            selectedTextColor = Cyan,
                            selectedIconColor = Cyan,
                            unselectedTextColor = Color.White,
                            unselectedIconColor = Muted
                        )
                    )
                }
                Spacer(Modifier.weight(1f))
                Text("Version 0.1.0 · Alpha", modifier = Modifier.padding(22.dp), color = Muted)
            }
        }
    ) {
        Scaffold(
            containerColor = Ink,
            topBar = {
                TopAppBar(
                    title = { Text(page, fontWeight = FontWeight.SemiBold) },
                    navigationIcon = {
                        IconButton(onClick = { scope.launch { drawerState.open() } }) {
                            Icon(Icons.Default.Menu, contentDescription = "Ouvrir le menu")
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = Ink,
                        titleContentColor = Color.White,
                        navigationIconContentColor = Color.White
                    )
                )
            }
        ) { padding ->
            Column(
                modifier = Modifier.fillMaxSize().padding(padding).padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                when (page) {
                    "Accueil" -> HomePage(engineStatus, stats, teachers.size)
                    "Entraînement" -> TrainingPage(engineStatus, stats, teachers)
                    "Agents" -> AgentsPage()
                    else -> SettingsPage()
                }
            }
        }
    }
}

private suspend fun refreshPythonData(
    onStats: (TrainingStats) -> Unit,
    onTeachers: (List<TeacherInfo>) -> Unit
) {
    withContext(Dispatchers.IO) {
        val module = Python.getInstance().getModule("mobile_api")
        val statsJson = JSONObject(module.callAttr("stats_json").toString())
        val teacherJson = JSONObject(module.callAttr("teachers_json").toString())
        val stats = TrainingStats(statsJson.optInt("collected"), statsJson.optInt("approved"))
        val array = teacherJson.optJSONArray("teachers")
        val teachers = buildList {
            if (array != null) for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                add(TeacherInfo(item.optString("name"), item.optString("status")))
            }
        }
        withContext(Dispatchers.Main) {
            onStats(stats)
            onTeachers(teachers)
        }
    }
}

@Composable
private fun HomePage(status: String, stats: TrainingStats, teacherCount: Int) {
    Text("Bienvenue dans THE CODE", style = MaterialTheme.typography.headlineSmall,
        color = Color.White, fontWeight = FontWeight.Bold)
    Text("Le studio de développement de Code-1.", color = Muted)
    InfoCard("Moteur intégré", status, Icons.Default.Memory)
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        MetricCard("Réponses", stats.collected.toString(), Modifier.weight(1f))
        MetricCard("Validées", stats.approved.toString(), Modifier.weight(1f))
    }
    InfoCard("Enseignants configurés", "$teacherCount / 5", Icons.Default.School)
    Text("Le fine-tuning du modèle étudiant sera lancé sur un GPU cloud, pas sur le téléphone.",
        color = Muted, style = MaterialTheme.typography.bodyMedium)
}

@Composable
private fun TrainingPage(status: String, stats: TrainingStats, teachers: List<TeacherInfo>) {
    Text("Centre d'entraînement", style = MaterialTheme.typography.headlineSmall,
        color = Color.White, fontWeight = FontWeight.Bold)
    Text("Collecte, vérification et préparation du dataset de Code-1.", color = Muted)
    InfoCard("Moteur Python", status, Icons.Default.Memory)
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        MetricCard("Collectées", stats.collected.toString(), Modifier.weight(1f))
        MetricCard("Approuvées", stats.approved.toString(), Modifier.weight(1f))
    }
    Text("Modèles enseignants", color = Color.White, fontWeight = FontWeight.SemiBold)
    if (teachers.isEmpty()) {
        Text("Chargement de la configuration…", color = Muted)
    } else {
        teachers.forEach { teacher ->
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(teacher.name, color = Color.White)
                Text(
                    if (teacher.status == "configured") "CONFIGURÉ" else "À CONFIGURER",
                    color = if (teacher.status == "configured") Cyan else Muted,
                    style = MaterialTheme.typography.labelSmall
                )
            }
        }
    }
    InfoCard("Étape suivante", "Configurer les modèles enseignants, puis collecter et valider des réponses.",
        Icons.Default.Timeline)
    Text("Le bouton de lancement du fine-tuning sera activé uniquement depuis un environnement GPU compatible.",
        color = Muted, style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun AgentsPage() {
    Text("Les six agents internes", style = MaterialTheme.typography.headlineSmall,
        color = Color.White, fontWeight = FontWeight.Bold)
    val agents = listOf(
        "Code Agent" to "Écrit et structure le code.",
        "Code Reviewer" to "Relit et signale les problèmes.",
        "Test Agent" to "Prépare et vérifie les tests.",
        "Design Agent" to "Conçoit l'architecture et l'interface.",
        "Debug Agent" to "Analyse les erreurs et propose des corrections.",
        "Chat Agent" to "Gère les échanges avec l'utilisateur."
    )
    agents.forEachIndexed { index, agent ->
        InfoCard(agent.first, agent.second, Icons.Default.SmartToy)
    }
}

@Composable
private fun SettingsPage() {
    Text("Paramètres", style = MaterialTheme.typography.headlineSmall,
        color = Color.White, fontWeight = FontWeight.Bold)
    InfoCard("Configuration des enseignants",
        "Les formulaires de connexion des fournisseurs seront ajoutés dans la prochaine étape.",
        Icons.Default.Tune)
    InfoCard("Stockage", "Les données d'entraînement sont conservées dans l'espace privé de l'application.",
        Icons.Default.Folder)
    InfoCard("Confidentialité", "Aucune clé API n'est intégrée au code source de l'application.",
        Icons.Default.Lock)
}

@Composable
private fun InfoCard(title: String, detail: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, contentDescription = null, tint = Cyan, modifier = Modifier.size(26.dp))
            Spacer(Modifier.width(14.dp))
            Column {
                Text(title, color = Color.White, fontWeight = FontWeight.SemiBold)
                Text(detail, color = Muted, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun MetricCard(label: String, value: String, modifier: Modifier = Modifier) {
    Card(modifier = modifier, colors = CardDefaults.cardColors(containerColor = Panel)) {
        Column(Modifier.padding(16.dp)) {
            Text(label, color = Muted, style = MaterialTheme.typography.labelMedium)
            Text(value, color = Cyan, style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold)
        }
    }
}
