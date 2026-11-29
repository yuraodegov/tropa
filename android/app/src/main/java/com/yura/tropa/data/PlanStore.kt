package com.yura.tropa.data

import android.content.Context
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.File
import java.util.UUID

/** A plan kept on the phone: planned at home, opened in the city without the server. */
@Serializable
data class SavedPlan(
    val id: String,
    val savedAt: Long, // epoch millis
    val plan: PlanResponse,
)

/**
 * One JSON file per plan in the app's private storage (filesDir/plans).
 * Plain files instead of a database: a few dozen plans, read whole, never queried.
 * Survives app restarts and updates; removed only on uninstall or "clear data".
 */
class PlanStore(context: Context) {

    private val dir = File(context.filesDir, "plans").apply { mkdirs() }
    private val json = Json { ignoreUnknownKeys = true }

    fun save(plan: PlanResponse): SavedPlan {
        val saved = SavedPlan(UUID.randomUUID().toString(), System.currentTimeMillis(), plan)
        // Temp file + rename: a crash mid-write never leaves a broken plan behind
        val tmp = File(dir, "${saved.id}.tmp")
        tmp.writeText(json.encodeToString(SavedPlan.serializer(), saved))
        tmp.renameTo(File(dir, "${saved.id}.json"))
        return saved
    }

    /** Newest first. Unreadable files (e.g. from an old app version) are skipped. */
    fun list(): List<SavedPlan> =
        dir.listFiles { f -> f.extension == "json" }.orEmpty()
            .mapNotNull { f ->
                runCatching { json.decodeFromString(SavedPlan.serializer(), f.readText()) }.getOrNull()
            }
            .sortedByDescending { it.savedAt }

    fun delete(id: String) {
        File(dir, "$id.json").delete()
    }
}
