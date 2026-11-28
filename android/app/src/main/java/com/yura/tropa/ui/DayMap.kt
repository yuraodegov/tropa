package com.yura.tropa.ui

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.yura.tropa.data.Day
import org.json.JSONArray
import org.json.JSONObject
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.style.expressions.Expression
import org.maplibre.android.style.layers.CircleLayer
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.Property
import org.maplibre.android.style.layers.PropertyFactory
import org.maplibre.android.style.layers.SymbolLayer
import org.maplibre.android.style.sources.GeoJsonSource

// OpenFreeMap: free vector tiles from OSM data, no API key, attribution comes with the style
private const val STYLE_URL = "https://tiles.openfreemap.org/styles/liberty"

private const val SRC_STOPS = "tropa-stops"
private const val SRC_ROUTE = "tropa-route"
private const val LAYER_ROUTE = "tropa-route-line"
private const val LAYER_CIRCLES = "tropa-stop-circles"
private const val LAYER_LABELS = "tropa-stop-labels"

private const val COLOR_SIGHT = "#2E7D32"
private const val COLOR_FOOD = "#E65100"

/**
 * Map of one day: numbered stops, dashed line in visiting order.
 * The line is straight between stops on purpose: real walking paths come in phase 4.
 */
@Composable
fun DayMap(
    day: Day,
    focusedIndex: Int?,
    onStopClick: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    val mapView = rememberMapViewWithLifecycle()
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    var style by remember { mutableStateOf<Style?>(null) }
    // The click listener is registered once; this keeps it calling the latest lambda
    val currentOnStopClick by rememberUpdatedState(onStopClick)
    val paddingPx = with(LocalDensity.current) { 40.dp.roundToPx() }

    AndroidView(
        modifier = modifier,
        factory = {
            mapView.apply {
                getMapAsync { m ->
                    m.uiSettings.isRotateGesturesEnabled = false
                    m.uiSettings.isTiltGesturesEnabled = false
                    m.setStyle(Style.Builder().fromUri(STYLE_URL)) { s ->
                        addTropaLayers(s)
                        style = s
                    }
                    m.addOnMapClickListener { latLng ->
                        val point = m.projection.toScreenLocation(latLng)
                        val index = m.queryRenderedFeatures(point, LAYER_CIRCLES)
                            .firstOrNull()?.getNumberProperty("i")?.toInt()
                        if (index != null) currentOnStopClick(index)
                        index != null // consume the click only when a stop was hit
                    }
                    map = m
                }
            }
        },
    )

    // New day (or style just loaded): replace data and fit the camera to all stops
    LaunchedEffect(day, style) {
        val m = map ?: return@LaunchedEffect
        val s = style ?: return@LaunchedEffect
        s.getSourceAs<GeoJsonSource>(SRC_STOPS)?.setGeoJson(stopsGeoJson(day))
        s.getSourceAs<GeoJsonSource>(SRC_ROUTE)?.setGeoJson(routeGeoJson(day))
        fitDay(m, day, paddingPx)
    }

    // Card tapped in the list: fly to that stop
    LaunchedEffect(focusedIndex, style) {
        val m = map ?: return@LaunchedEffect
        val stop = focusedIndex?.let { day.stops.getOrNull(it) } ?: return@LaunchedEffect
        m.animateCamera(
            CameraUpdateFactory.newLatLngZoom(LatLng(stop.place.lat, stop.place.lon), 16.0),
            600,
        )
    }
}

private fun addTropaLayers(style: Style) {
    style.addSource(GeoJsonSource(SRC_ROUTE, emptyCollection()))
    style.addSource(GeoJsonSource(SRC_STOPS, emptyCollection()))

    // Dashed = "approximate": straight segments, not streets
    style.addLayer(
        LineLayer(LAYER_ROUTE, SRC_ROUTE).withProperties(
            PropertyFactory.lineColor(COLOR_SIGHT),
            PropertyFactory.lineWidth(4f),
            PropertyFactory.lineOpacity(0.7f),
            PropertyFactory.lineCap(Property.LINE_CAP_ROUND),
            PropertyFactory.lineJoin(Property.LINE_JOIN_ROUND),
            PropertyFactory.lineDasharray(arrayOf(1f, 1.5f)),
        ),
    )
    style.addLayer(
        CircleLayer(LAYER_CIRCLES, SRC_STOPS).withProperties(
            PropertyFactory.circleRadius(13f),
            PropertyFactory.circleColor(Expression.toColor(Expression.get("color"))),
            PropertyFactory.circleStrokeColor("#FFFFFF"),
            PropertyFactory.circleStrokeWidth(2f),
        ),
    )
    // Fonts must exist in the style's glyph set; "Noto Sans Bold" is in OpenFreeMap styles
    style.addLayer(
        SymbolLayer(LAYER_LABELS, SRC_STOPS).withProperties(
            PropertyFactory.textField(Expression.get("n")),
            PropertyFactory.textFont(arrayOf("Noto Sans Bold")),
            PropertyFactory.textSize(12f),
            PropertyFactory.textColor("#FFFFFF"),
            PropertyFactory.textAllowOverlap(true),
            PropertyFactory.textIgnorePlacement(true),
        ),
    )
}

private fun fitDay(map: MapLibreMap, day: Day, paddingPx: Int) {
    val points = day.stops.map { LatLng(it.place.lat, it.place.lon) }
    when {
        points.isEmpty() -> return
        points.size == 1 -> map.easeCamera(CameraUpdateFactory.newLatLngZoom(points[0], 15.0), 600)
        else -> {
            val bounds = LatLngBounds.Builder().apply { points.forEach { include(it) } }.build()
            map.easeCamera(CameraUpdateFactory.newLatLngBounds(bounds, paddingPx), 600)
        }
    }
}

// GeoJSON is built as text with org.json (part of Android): no extra geometry classes needed

private fun emptyCollection(): String =
    JSONObject().put("type", "FeatureCollection").put("features", JSONArray()).toString()

private fun stopsGeoJson(day: Day): String {
    val features = JSONArray()
    day.stops.forEachIndexed { i, stop ->
        val isFood = stop.place.category == "restaurant" || stop.place.category == "cafe"
        features.put(
            JSONObject()
                .put("type", "Feature")
                .put("geometry", JSONObject()
                    .put("type", "Point")
                    // GeoJSON order is [lon, lat]
                    .put("coordinates", JSONArray().put(stop.place.lon).put(stop.place.lat)))
                .put("properties", JSONObject()
                    .put("i", i)
                    .put("n", (i + 1).toString())
                    .put("color", if (isFood) COLOR_FOOD else COLOR_SIGHT)),
        )
    }
    return JSONObject().put("type", "FeatureCollection").put("features", features).toString()
}

private fun routeGeoJson(day: Day): String {
    val coords = JSONArray()
    day.stops.forEach { coords.put(JSONArray().put(it.place.lon).put(it.place.lat)) }
    if (coords.length() < 2) return emptyCollection()
    return JSONObject()
        .put("type", "Feature")
        .put("geometry", JSONObject().put("type", "LineString").put("coordinates", coords))
        .put("properties", JSONObject())
        .toString()
}

/** MapView needs the Activity lifecycle forwarded to it, or it leaks and stops rendering. */
@Composable
private fun rememberMapViewWithLifecycle(): MapView {
    val context = LocalContext.current
    val mapView = remember { createMapView(context) }
    val lifecycle = LocalLifecycleOwner.current.lifecycle

    DisposableEffect(lifecycle, mapView) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> mapView.onStart()
                Lifecycle.Event.ON_RESUME -> mapView.onResume()
                Lifecycle.Event.ON_PAUSE -> mapView.onPause()
                Lifecycle.Event.ON_STOP -> mapView.onStop()
                Lifecycle.Event.ON_DESTROY -> mapView.onDestroy()
                else -> Unit
            }
        }
        lifecycle.addObserver(observer) // replays ON_START/ON_RESUME for the current state
        onDispose {
            // Leaving the plan screen while the Activity lives on: shut the map down ourselves
            lifecycle.removeObserver(observer)
            mapView.onPause()
            mapView.onStop()
            mapView.onDestroy()
        }
    }
    return mapView
}

private fun createMapView(context: Context): MapView {
    MapLibre.getInstance(context) // must run before the first MapView is created
    return MapView(context).apply { onCreate(null) }
}
