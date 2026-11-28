package com.yura.tropa.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ScrollableTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.yura.tropa.R
import com.yura.tropa.data.Day
import com.yura.tropa.data.PlanResponse
import com.yura.tropa.data.Stop
import java.util.Locale

/** Category from the backend -> (emoji, label). Unknown categories fall back to "sight". */
private val CATEGORY: Map<String, Pair<String, Int>> = mapOf(
    "sight" to ("🏛" to R.string.cat_sight),
    "museum" to ("🖼" to R.string.cat_museum),
    "viewpoint" to ("🔭" to R.string.cat_viewpoint),
    "park" to ("🌳" to R.string.cat_park),
    "restaurant" to ("🍝" to R.string.cat_restaurant),
    "cafe" to ("☕" to R.string.cat_cafe),
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlanScreen(plan: PlanResponse, isDemo: Boolean, onBack: () -> Unit) {
    // remember(plan): a new plan always opens on day 1
    var selected by remember(plan) { mutableIntStateOf(0) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    val title = if (isDemo) stringResource(R.string.demo_title, plan.city) else plan.city
                    Text(title)
                },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = stringResource(R.string.back))
                    }
                },
            )
        },
    ) { padding ->
        Column(Modifier.padding(padding)) {
            if (plan.days.size > 1) {
                ScrollableTabRow(selectedTabIndex = selected, edgePadding = 8.dp) {
                    plan.days.forEachIndexed { i, d ->
                        Tab(
                            selected = i == selected,
                            onClick = { selected = i },
                            text = { Text(stringResource(R.string.day_tab, d.day)) },
                        )
                    }
                }
            }
            plan.days.getOrNull(selected)?.let { DayList(it) }
        }
    }
}

@Composable
private fun DayList(day: Day) {
    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item(key = "header") {
            Column(Modifier.padding(bottom = 8.dp)) {
                Text(day.title, style = MaterialTheme.typography.titleLarge)
                Text(
                    stringResource(
                        R.string.day_summary,
                        String.format(Locale.US, "%.1f", day.totalWalkKm),
                        day.stops.size,
                    ),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        itemsIndexed(day.stops, key = { _, stop -> stop.place.id }) { index, stop ->
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                // Walk leg is drawn above every stop except the first one of the day
                if (index > 0) WalkLeg(stop)
                StopCard(number = index + 1, stop = stop)
            }
        }
    }
}

@Composable
private fun WalkLeg(stop: Stop) {
    Text(
        stringResource(R.string.walk_leg, stop.walkFromPrevMin, stop.walkFromPrevM),
        style = MaterialTheme.typography.labelMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(start = 12.dp),
    )
}

@Composable
private fun StopCard(number: Int, stop: Stop) {
    val (emoji, label) = CATEGORY[stop.place.category] ?: CATEGORY.getValue("sight")
    Card(Modifier.fillMaxWidth()) {
        Row(Modifier.padding(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .background(MaterialTheme.colorScheme.primary, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    number.toString(),
                    color = MaterialTheme.colorScheme.onPrimary,
                    style = MaterialTheme.typography.labelLarge,
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("$emoji ${stop.place.name}", style = MaterialTheme.typography.titleMedium)
                Text(
                    stringResource(label),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (stop.note.isNotBlank()) {
                    Text(stop.note, style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }
}
