package com.yura.tropa.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Mirrors backend/app/models.py. Field names there are snake_case,
// so @SerialName maps them to Kotlin camelCase.

@Serializable
data class PlanRequest(
    val city: String,
    val days: Int,
    val interests: List<String>,
    val lang: String = "ru",
)

@Serializable
data class Place(
    val id: String,
    val name: String,
    val category: String, // sight | museum | viewpoint | park | restaurant | cafe
    val lat: Double,
    val lon: Double,
    val tags: Map<String, String> = emptyMap(),
    val popularity: Int = 0,
)

@Serializable
data class Stop(
    val place: Place,
    val note: String,
    @SerialName("walk_from_prev_m") val walkFromPrevM: Int = 0,
    @SerialName("walk_from_prev_min") val walkFromPrevMin: Int = 0,
)

@Serializable
data class Day(
    val day: Int,
    val title: String,
    val stops: List<Stop>,
    @SerialName("total_walk_km") val totalWalkKm: Double = 0.0,
)

@Serializable
data class PlanResponse(
    val city: String,
    @SerialName("center_lat") val centerLat: Double,
    @SerialName("center_lon") val centerLon: Double,
    val days: List<Day>,
    @SerialName("candidates_count") val candidatesCount: Int = 0,
)
