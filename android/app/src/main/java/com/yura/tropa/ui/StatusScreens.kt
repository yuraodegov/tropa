package com.yura.tropa.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.yura.tropa.R

@Composable
private fun CenteredColumn(content: @Composable () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .safeDrawingPadding()
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) { content() }
}

@Composable
fun LoadingScreen(onCancel: () -> Unit) = CenteredColumn {
    CircularProgressIndicator()
    Text(stringResource(R.string.loading_title), style = MaterialTheme.typography.titleMedium)
    Text(
        stringResource(R.string.loading_hint),
        style = MaterialTheme.typography.bodyMedium,
        textAlign = TextAlign.Center,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    OutlinedButton(onClick = onCancel) { Text(stringResource(R.string.cancel)) }
}

@Composable
fun ErrorScreen(message: String, onRetry: () -> Unit, onDemo: () -> Unit, onBack: () -> Unit) =
    CenteredColumn {
        Text(stringResource(R.string.error_title), style = MaterialTheme.typography.titleLarge)
        // Server text is shown as is: it already says which service failed and why
        Text(message, style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center)
        Button(onClick = onRetry, modifier = Modifier.fillMaxWidth()) { Text(stringResource(R.string.retry)) }
        OutlinedButton(onClick = onDemo, modifier = Modifier.fillMaxWidth()) {
            Text(stringResource(R.string.demo_button))
        }
        TextButton(onClick = onBack) { Text(stringResource(R.string.back)) }
    }
