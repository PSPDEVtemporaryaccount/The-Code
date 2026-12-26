package org.thecode.ai

import android.os.Bundle
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import com.chaquo.python.Python
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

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

private data class TeacherInfo(
    val id: String,
    val name: String,
    val model: String,
    val baseUrl: String,
    val status: String
)

private data class TeacherConfig(
    val id: String,
    val name: String,
    val baseUrl: String = "",
    val model: String = "",
    val apiKey: String = ""
)

private data class PendingRecord(
    val id: String,
    val teacher: String,
    val model: String,
    val prompt: String,
    val response: String
)

private data class TrainingStats(val collected: Int = 0, val approved: Int = 0)

private object SecureTeacherStore {
    private const val ALIAS = "the_code_teacher_credentials_v1"
    private const val FILE_NAME = "teacher-config.enc"

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = store.getKey(ALIAS, null) as? SecretKey
        if (existing != null) return existing

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return generator.generateKey()
    }

    fun save(directory: File, configs: List<TeacherConfig>) {
        val json = JSONArray()
        configs.forEach { config ->
            json.put(JSONObject().apply {
                put("id", config.id)
                put("name", config.name)
                put("baseUrl", config.baseUrl)
                put("model", config.model)
                put("apiKey", config.apiKey)
            })
        }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val encrypted = cipher.doFinal(json.toString().toByteArray(Charsets.UTF_8))
        val combined = cipher.iv + encrypted
        File(directory, FILE_NAME).writeBytes(combined)
    }

    fun load(directory: File): List<TeacherConfig> {
        val file = File(directory, FILE_NAME)
        if (!file.exists()) return emptyList()
        val bytes = file.readBytes()
        require(bytes.size > 12) { "Fichier de configuration chiffré invalide." }
        val iv = bytes.copyOfRange(0, 12)
        val encrypted = bytes.copyOfRange(12, bytes.size)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
        val json = JSONArray(String(cipher.doFinal(encrypted), Charsets.UTF_8))
        return buildList {
            for (index in 0 until json.length()) {
                val item = json.getJSONObject(index)
                add(
                    TeacherConfig(
                        id = item.optString("id"),
                        name = item.optString("name"),
                        baseUrl = item.optString("baseUrl"),
                        model = item.optString("model"),
                        apiKey = item.optString("apiKey")
                    )
                )
            }
        }
    }
}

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
    var records by remember { mutableStateOf(emptyList<PendingRecord>()) }
    var prompt by remember {
        mutableStateOf("Écris une fonction Python qui trie une liste de nombres, explique sa complexité et propose trois tests.")
    }
    var notice by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var editingTeacher by remember { mutableStateOf<TeacherConfig?>(null) }

    suspend fun refresh() {
        val data = refreshPythonData()
        stats = data.first
        teachers = data.second
        records = data.third
    }

    LaunchedEffect(Unit) {
        try {
            withContext(Dispatchers.IO) {
                val module = Python.getInstance().getModule("mobile_api")
                module.callAttr(
                    "initialize",
                    File(context.filesDir, "thecode").absolutePath
                )
                val saved = SecureTeacherStore.load(context.filesDir)
                saved.forEach { config ->
                    module.callAttr(
                        "configure_teacher_json",
                        config.id,
                        config.baseUrl,
                        config.model,
                        config.apiKey
                    )
                }
            }
            engineStatus = "Moteur Python prêt"
            refresh()
        } catch (error: Exception) {
            engineStatus = "Erreur moteur : ${error.message ?: "inconnue"}"
        }
    }

    fun testTeacher(teacher: TeacherInfo) {
        scope.launch {
            busy = true
            notice = "Test de connexion à ${teacher.name}…"
            try {
                val result = withContext(Dispatchers.IO) {
                    Python.getInstance().getModule("mobile_api")
                        .callAttr("test_teacher_json", teacher.id).toString()
                }
                val json = JSONObject(result)
                notice = if (json.optBoolean("ok")) {
                    "${teacher.name} répond correctement. Modèle : ${json.optString("model")}."
                } else {
                    "Échec ${teacher.name} : ${json.optString("error", "Erreur inconnue")}"
                }
            } catch (error: Exception) {
                notice = "Erreur de test : ${error.message ?: "inconnue"}"
            } finally {
                busy = false
            }
        }
    }

    fun collectFromTeachers() {
        scope.launch {
            if (prompt.trim().length < 8) {
                notice = "Écris une consigne d'au moins 8 caractères."
                return@launch
            }
            busy = true
            notice = "Les enseignants travaillent…"
            try {
                val result = withContext(Dispatchers.IO) {
                    Python.getInstance().getModule("mobile_api")
                        .callAttr("collect_json", prompt.trim()).toString()
                }
                val json = JSONObject(result)
                val data = json.optJSONObject("data") ?: JSONObject()
                if (json.optInt("status") == 200) {
                    notice = "Collecte terminée : ${data.optInt("received")} réponse(s) reçue(s) sur ${data.optInt("requested")}."
                } else {
                    notice = data.optString("detail", "La collecte a échoué.")
                }
                refresh()
            } catch (error: Exception) {
                notice = "Erreur de collecte : ${error.message ?: "inconnue"}"
            } finally {
                busy = false
            }
        }
    }

    fun approveRecord(record: PendingRecord) {
        scope.launch {
            busy = true
            try {
                val result = withContext(Dispatchers.IO) {
                    Python.getInstance().getModule("mobile_api")
                        .callAttr("approve_json", record.id).toString()
                }
                val json = JSONObject(result)
                if (json.optInt("status") == 200) {
                    notice = "Réponse de ${record.teacher} approuvée pour le dataset."
                    refresh()
                } else {
                    val data = json.optJSONObject("data")
                    notice = data?.optString("detail") ?: "Approbation impossible."
                }
            } catch (error: Exception) {
                notice = "Erreur : ${error.message ?: "inconnue"}"
            } finally {
                busy = false
            }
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
                Text(
                    "THE CODE",
                    modifier = Modifier.padding(horizontal = 22.dp),
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.Bold
                )
                Text(
                    "Code-1 · Studio",
                    modifier = Modifier.padding(start = 22.dp, bottom = 18.dp),
                    color = Cyan
                )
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
                                },
                                contentDescription = null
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
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding)
                    .padding(18.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                when (page) {
                    "Accueil" -> HomePage(engineStatus, stats, teachers.count { it.status == "configured" })
                    "Entraînement" -> TrainingPage(
                        engineStatus = engineStatus,
                        stats = stats,
                        teachers = teachers,
                        records = records,
                        prompt = prompt,
                        notice = notice,
                        busy = busy,
                        onPromptChange = { prompt = it },
                        onConfigure = { teacher ->
                            val saved = runCatching { SecureTeacherStore.load(context.filesDir) }
                                .getOrDefault(emptyList())
                                .firstOrNull { it.id == teacher.id }
                            editingTeacher = TeacherConfig(
                                id = teacher.id,
                                name = teacher.name,
                                baseUrl = saved?.baseUrl ?: teacher.baseUrl,
                                model = saved?.model ?: teacher.model,
                                apiKey = saved?.apiKey ?: ""
                            )
                        },
                        onTest = ::testTeacher,
                        onCollect = ::collectFromTeachers,
                        onApprove = ::approveRecord,
                        onRefresh = {
                            scope.launch {
                                try {
                                    refresh()
                                    notice = "Données actualisées."
                                } catch (error: Exception) {
                                    notice = "Actualisation impossible : ${error.message}"
                                }
                            }
                        }
                    )
                    "Agents" -> AgentsPage()
                    else -> SettingsPage()
                }
            }
        }
    }

    editingTeacher?.let { config ->
        TeacherConfigDialog(
            config = config,
            onDismiss = { editingTeacher = null },
            onSave = { updated ->
                scope.launch {
                    busy = true
                    try {
                        val existing = SecureTeacherStore.load(context.filesDir)
                            .filterNot { it.id == updated.id }
                        val all = existing + updated
                        SecureTeacherStore.save(context.filesDir, all)
                        val result = withContext(Dispatchers.IO) {
                            Python.getInstance().getModule("mobile_api")
                                .callAttr(
                                    "configure_teacher_json",
                                    updated.id,
                                    updated.baseUrl,
                                    updated.model,
                                    updated.apiKey
                                ).toString()
                        }
                        val json = JSONObject(result)
                        if (!json.optBoolean("ok")) {
                            notice = json.optString("error", "Configuration refusée.")
                        } else {
                            notice = "${updated.name} enregistré sur cet appareil."
                            refresh()
                            editingTeacher = null
                        }
                    } catch (error: Exception) {
                        notice = "Impossible d'enregistrer : ${error.message ?: "erreur inconnue"}"
                    } finally {
                        busy = false
                    }
                }
            }
        )
    }
}

private suspend fun refreshPythonData(): Triple<TrainingStats, List<TeacherInfo>, List<PendingRecord>> {
    return withContext(Dispatchers.IO) {
        val module = Python.getInstance().getModule("mobile_api")
        val statsJson = JSONObject(module.callAttr("stats_json").toString())
        val teacherJson = JSONObject(module.callAttr("teachers_json").toString())
        val pendingJson = JSONObject(module.callAttr("pending_json").toString())

        val stats = TrainingStats(
            statsJson.optInt("collected"),
            statsJson.optInt("approved")
        )
        val teachersArray = teacherJson.optJSONArray("teachers")
        val teachers = buildList {
            if (teachersArray != null) {
                for (i in 0 until teachersArray.length()) {
                    val item = teachersArray.getJSONObject(i)
                    add(
                        TeacherInfo(
                            id = item.optString("id"),
                            name = item.optString("name"),
                            model = item.optString("model"),
                            baseUrl = item.optString("base_url"),
                            status = item.optString("status")
                        )
                    )
                }
            }
        }
        val recordsArray = pendingJson.optJSONArray("records")
        val records = buildList {
            if (recordsArray != null) {
                for (i in 0 until recordsArray.length()) {
                    val item = recordsArray.getJSONObject(i)
                    add(
                        PendingRecord(
                            id = item.optString("id"),
                            teacher = item.optString("teacher"),
                            model = item.optString("model"),
                            prompt = item.optString("prompt"),
                            response = item.optString("response")
                        )
                    )
                }
            }
        }
        Triple(stats, teachers, records)
    }
}

@Composable
private fun HomePage(status: String, stats: TrainingStats, configuredCount: Int) {
    Text(
        "Bienvenue dans THE CODE",
        style = MaterialTheme.typography.headlineSmall,
        color = Color.White,
        fontWeight = FontWeight.Bold
    )
    Text("Le studio de développement de Code-1.", color = Muted)
    InfoCard("Moteur intégré", status, Icons.Default.Memory)
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        MetricCard("Réponses", stats.collected.toString(), Modifier.weight(1f))
        MetricCard("Validées", stats.approved.toString(), Modifier.weight(1f))
    }
    InfoCard("Enseignants connectés/configurés", "$configuredCount / 5", Icons.Default.School)
    Text(
        "Les modèles et adresses API sont préremplis quand un service hébergé existe. Les clés restent à fournir, puis chaque connexion doit être testée. StarCoder nécessite un endpoint hébergé séparément.",
        color = Muted,
        style = MaterialTheme.typography.bodyMedium
    )
}

@Composable
private fun TrainingPage(
    engineStatus: String,
    stats: TrainingStats,
    teachers: List<TeacherInfo>,
    records: List<PendingRecord>,
    prompt: String,
    notice: String,
    busy: Boolean,
    onPromptChange: (String) -> Unit,
    onConfigure: (TeacherInfo) -> Unit,
    onTest: (TeacherInfo) -> Unit,
    onCollect: () -> Unit,
    onApprove: (PendingRecord) -> Unit,
    onRefresh: () -> Unit
) {
    Text(
        "Fais enseigner THE CODE",
        style = MaterialTheme.typography.headlineSmall,
        color = Color.White,
        fontWeight = FontWeight.Bold
    )
    Text("Les modèles enseignants répondent à une même consigne. Tu peux comparer et approuver leurs réponses.", color = Muted)
    InfoCard("Moteur Python", engineStatus, Icons.Default.Memory)

    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        MetricCard("Collectées", stats.collected.toString(), Modifier.weight(1f))
        MetricCard("Approuvées", stats.approved.toString(), Modifier.weight(1f))
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text("Modèles enseignants", color = Color.White, fontWeight = FontWeight.SemiBold)
        TextButton(onClick = onRefresh, enabled = !busy) {
            Icon(Icons.Default.Refresh, contentDescription = null)
            Text("Actualiser")
        }
    }

    teachers.forEach { teacher ->
        Card(
            colors = CardDefaults.cardColors(containerColor = Panel),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(
                Modifier.padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(teacher.name, color = Color.White, fontWeight = FontWeight.SemiBold)
                    Text(
                        when (teacher.status) {
                            "configured" -> "CONFIGURÉ · À TESTER"
                            "needs_key" -> "CLÉ API À AJOUTER"
                            else -> "ENDPOINT À CHOISIR"
                        },
                        color = if (teacher.status == "configured") Cyan else Muted,
                        style = MaterialTheme.typography.labelSmall
                    )
                }
                if (teacher.model.isNotBlank()) {
                    Text(teacher.model, color = Muted, style = MaterialTheme.typography.bodySmall)
                }
                if (teacher.id == "starcoder") {
                    Text(
                        "StarCoder2 n'a pas de fournisseur d'inférence hébergé prêt à l'emploi : il faut fournir un serveur compatible.",
                        color = Muted,
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { onConfigure(teacher) }, enabled = !busy) {
                        Icon(Icons.Default.Tune, contentDescription = null)
                        Text("Configurer")
                    }
                    Button(
                        onClick = { onTest(teacher) },
                        enabled = !busy && teacher.status == "configured"
                    ) {
                        Icon(Icons.Default.WifiTethering, contentDescription = null)
                        Text("Tester")
                    }
                }
            }
        }
    }

    Text("Nouvelle leçon", color = Color.White, fontWeight = FontWeight.SemiBold)
    OutlinedTextField(
        value = prompt,
        onValueChange = onPromptChange,
        modifier = Modifier.fillMaxWidth(),
        minLines = 4,
        label = { Text("Consigne envoyée aux enseignants") },
        placeholder = { Text("Ex. : explique les coroutines Kotlin avec un exemple testé…") },
        colors = OutlinedTextFieldDefaults.colors(
            focusedTextColor = Color.White,
            unfocusedTextColor = Color.White,
            focusedBorderColor = Cyan,
            unfocusedBorderColor = Muted,
            focusedLabelColor = Cyan,
            unfocusedLabelColor = Muted,
            cursorColor = Cyan
        )
    )
    Button(
        onClick = onCollect,
        enabled = !busy && teachers.any { it.status == "configured" },
        modifier = Modifier.fillMaxWidth()
    ) {
        Icon(Icons.Default.School, contentDescription = null)
        Spacer(Modifier.width(8.dp))
        Text(if (busy) "Travail en cours…" else "Interroger les enseignants")
    }

    if (notice.isNotBlank()) {
        InfoCard("Activité", notice, Icons.Default.Info)
    }

    Text("Réponses à examiner", color = Color.White, fontWeight = FontWeight.SemiBold)
    if (records.isEmpty()) {
        Text("Aucune réponse en attente. Ajoute les clés API requises, teste les enseignants, puis lance une leçon.", color = Muted)
    } else {
        records.asReversed().forEach { record ->
            Card(
                colors = CardDefaults.cardColors(containerColor = Panel),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text(record.teacher, color = Cyan, fontWeight = FontWeight.SemiBold)
                    if (record.model.isNotBlank()) {
                        Text(record.model, color = Muted, style = MaterialTheme.typography.labelSmall)
                    }
                    Text("Consigne", color = Muted, fontWeight = FontWeight.SemiBold)
                    Text(record.prompt, color = Color.White)
                    HorizontalDivider(color = Muted.copy(alpha = 0.2f))
                    Text("Réponse de l'enseignant", color = Muted, fontWeight = FontWeight.SemiBold)
                    Text(record.response, color = Color.White)
                    Button(
                        onClick = { onApprove(record) },
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Icon(Icons.Default.Verified, contentDescription = null)
                        Spacer(Modifier.width(8.dp))
                        Text("Approuver pour entraîner Code-1")
                    }
                }
            }
        }
    }

    Text(
        "Une réponse approuvée est ajoutée au dataset. Cela ne modifie pas instantanément les poids de Code-1 : le fine-tuning devra ensuite être lancé sur un GPU cloud.",
        color = Muted,
        style = MaterialTheme.typography.bodySmall
    )
}

@Composable
private fun TeacherConfigDialog(
    config: TeacherConfig,
    onDismiss: () -> Unit,
    onSave: (TeacherConfig) -> Unit
) {
    var baseUrl by remember(config.id) { mutableStateOf(config.baseUrl) }
    var model by remember(config.id) { mutableStateOf(config.model) }
    var apiKey by remember(config.id) { mutableStateOf(config.apiKey) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Panel,
        title = { Text("Configurer ${config.name}", color = Color.White) },
        text = {
            Column(
                modifier = Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text(
                    "Utilise un endpoint compatible avec l'API Chat Completions du fournisseur. L'adresse doit être en HTTPS.",
                    color = Muted,
                    style = MaterialTheme.typography.bodySmall
                )
                OutlinedTextField(
                    value = baseUrl,
                    onValueChange = { baseUrl = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("URL de base HTTPS") },
                    placeholder = { Text("https://exemple.com/v1") },
                    singleLine = true
                )
                OutlinedTextField(
                    value = model,
                    onValueChange = { model = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("Identifiant du modèle") },
                    placeholder = { Text("nom-du-modele") },
                    singleLine = true
                )
                OutlinedTextField(
                    value = apiKey,
                    onValueChange = { apiKey = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("Clé API (si nécessaire)") },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true
                )
                Text(
                    "La clé est chiffrée dans le stockage privé Android avec Android Keystore. N'utilise que des accès autorisés et gérés par un parent ou l'administrateur du compte si le fournisseur l'exige.",
                    color = Muted,
                    style = MaterialTheme.typography.bodySmall
                )
            }
        },
        confirmButton = {
            TextButton(
                onClick = {
                    onSave(
                        config.copy(
                            baseUrl = baseUrl.trim(),
                            model = model.trim(),
                            apiKey = apiKey.trim()
                        )
                    )
                },
                enabled = baseUrl.isBlank() && model.isBlank() || baseUrl.isNotBlank() && model.isNotBlank()
            ) {
                Text("Enregistrer", color = Cyan)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Annuler", color = Muted) }
        }
    )
}

@Composable
private fun AgentsPage() {
    Text(
        "Les six agents internes",
        style = MaterialTheme.typography.headlineSmall,
        color = Color.White,
        fontWeight = FontWeight.Bold
    )
    val agents = listOf(
        "Code Agent" to "Écrit et structure le code.",
        "Code Reviewer" to "Relit et signale les problèmes.",
        "Test Agent" to "Prépare et vérifie les tests.",
        "Design Agent" to "Conçoit l'architecture et l'interface.",
        "Debug Agent" to "Analyse les erreurs et propose des corrections.",
        "Chat Agent" to "Gère les échanges avec l'utilisateur."
    )
    agents.forEach { agent ->
        InfoCard(agent.first, agent.second, Icons.Default.SmartToy)
    }
}

@Composable
private fun SettingsPage() {
    Text(
        "Paramètres",
        style = MaterialTheme.typography.headlineSmall,
        color = Color.White,
        fontWeight = FontWeight.Bold
    )
    InfoCard(
        "Clés des enseignants",
        "Les identifiants sont enregistrés chiffrés sur l'appareil grâce à Android Keystore.",
        Icons.Default.Lock
    )
    InfoCard(
        "Stockage du dataset",
        "Les réponses reçues et les exemples approuvés restent dans l'espace privé de THE CODE.",
        Icons.Default.Folder
    )
    InfoCard(
        "Entraînement du modèle",
        "L'application prépare les données. Le fine-tuning de Code-1 s'effectue séparément sur un GPU cloud.",
        Icons.Default.Cloud
    )
}

@Composable
private fun InfoCard(
    title: String,
    detail: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector
) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Panel),
        modifier = Modifier.fillMaxWidth()
    ) {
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
            Text(
                value,
                color = Cyan,
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold
            )
        }
    }
}
