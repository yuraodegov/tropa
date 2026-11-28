package com.yura.tropa.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

/** Backend answered with an HTTP error; [message] is FastAPI's "detail" text. */
class ApiException(val code: Int, message: String) : Exception(message)

class TropaApi(private val baseUrl: String) {

    // ignoreUnknownKeys: the backend may add fields before the app knows them
    private val json = Json { ignoreUnknownKeys = true }

    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        // The first request for a city can take minutes: public Overpass is slow.
        // Later requests hit the backend cache and answer in under a second.
        .readTimeout(5, TimeUnit.MINUTES)
        .callTimeout(6, TimeUnit.MINUTES)
        .build()

    /** POST /plan. Throws ApiException (HTTP error), IOException (no connection),
     *  SerializationException (unexpected JSON). */
    suspend fun plan(req: PlanRequest): PlanResponse = withContext(Dispatchers.IO) {
        val body = json.encodeToString(PlanRequest.serializer(), req)
            .toRequestBody("application/json".toMediaType())
        val request = Request.Builder().url("$baseUrl/plan").post(body).build()

        client.newCall(request).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) throw ApiException(resp.code, extractDetail(text))
            json.decodeFromString(PlanResponse.serializer(), text)
        }
    }

    /** FastAPI errors look like {"detail": "..."}; validation errors carry a list. */
    private fun extractDetail(text: String): String = runCatching {
        when (val detail = json.parseToJsonElement(text).jsonObject["detail"]) {
            is JsonPrimitive -> detail.content
            null -> text
            else -> detail.toString()
        }
    }.getOrDefault(text).take(300)

    companion object {
        private const val DEMO_ASSET = "demo_plan_rome.json"

        /** Bundled sample answer: lets the UI work without a running backend. */
        fun loadDemo(context: Context): PlanResponse {
            val text = context.assets.open(DEMO_ASSET).bufferedReader().use { it.readText() }
            return Json { ignoreUnknownKeys = true }
                .decodeFromString(PlanResponse.serializer(), text)
        }
    }
}
