package com.yura.tropa.ui

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.yura.tropa.BuildConfig
import com.yura.tropa.R
import kotlin.math.roundToInt

/** key = word the backend understands (see INTEREST_CATEGORIES in rule.py). */
private data class Interest(val key: String, @StringRes val label: Int)

private val INTERESTS = listOf(
    Interest("history", R.string.interest_history),
    Interest("art", R.string.interest_art),
    Interest("food", R.string.interest_food),
    Interest("nature", R.string.interest_nature),
    Interest("views", R.string.interest_views),
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun FormScreen(vm: PlanViewModel) {
    Scaffold(topBar = { TopAppBar(title = { Text(stringResource(R.string.app_name)) }) }) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            OutlinedTextField(
                value = vm.city,
                onValueChange = { vm.city = it },
                label = { Text(stringResource(R.string.city_label)) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )

            Text(stringResource(R.string.days_label, vm.days), style = MaterialTheme.typography.titleMedium)
            // Backend accepts 1..5 days; steps = 3 gives the 3 stops between 1 and 5
            Slider(
                value = vm.days.toFloat(),
                onValueChange = { vm.days = it.roundToInt() },
                valueRange = 1f..5f,
                steps = 3,
            )

            Text(stringResource(R.string.interests_label), style = MaterialTheme.typography.titleMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                INTERESTS.forEach { interest ->
                    val selected = interest.key in vm.interests
                    FilterChip(
                        selected = selected,
                        onClick = { vm.toggleInterest(interest.key) },
                        label = { Text(stringResource(interest.label)) },
                        // Check mark: color alone is not enough to see what is selected
                        leadingIcon = if (selected) {
                            { Icon(Icons.Filled.Check, contentDescription = null, Modifier.size(FilterChipDefaults.IconSize)) }
                        } else null,
                    )
                }
            }

            Button(
                onClick = vm::buildPlan,
                enabled = vm.city.isNotBlank(),
                modifier = Modifier.fillMaxWidth(),
            ) { Text(stringResource(R.string.build_button)) }

            TextButton(onClick = vm::showDemo, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.demo_button))
            }

            Text(
                stringResource(R.string.server_hint, BuildConfig.BACKEND_URL),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
