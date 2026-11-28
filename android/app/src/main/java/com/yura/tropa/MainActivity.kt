package com.yura.tropa

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.lifecycle.viewmodel.compose.viewModel
import com.yura.tropa.ui.ErrorScreen
import com.yura.tropa.ui.FormScreen
import com.yura.tropa.ui.LoadingScreen
import com.yura.tropa.ui.PlanScreen
import com.yura.tropa.ui.PlanViewModel
import com.yura.tropa.ui.UiState

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            TropaTheme {
                Surface(Modifier.fillMaxSize()) { TropaApp() }
            }
        }
    }
}

@Composable
fun TropaApp(vm: PlanViewModel = viewModel()) {
    // System "back" from any non-form screen returns to the form instead of closing the app
    if (vm.state !is UiState.Form) BackHandler { vm.backToForm() }

    when (val s = vm.state) {
        UiState.Form -> FormScreen(vm)
        UiState.Loading -> LoadingScreen(onCancel = vm::backToForm)
        is UiState.Result -> PlanScreen(s.plan, s.isDemo, onBack = vm::backToForm)
        is UiState.Error -> ErrorScreen(
            message = s.message,
            onRetry = vm::buildPlan,
            onDemo = vm::showDemo,
            onBack = vm::backToForm,
        )
    }
}

// Green "trail" palette. Without explicit containers Material3 falls back to
// its default lavender for chips and cards, which clashes with the green.
private val TrailGreen = Color(0xFF2E7D32)
private val TrailGreenLight = Color(0xFF81C784)

private val LightColors = lightColorScheme(
    primary = TrailGreen,
    onPrimary = Color.White,
    secondaryContainer = Color(0xFFC8E6C9),   // selected chips
    onSecondaryContainer = Color(0xFF0B3D0F),
    surfaceVariant = Color(0xFFEDF3EC),       // cards
    onSurfaceVariant = Color(0xFF4A574A),
    background = Color(0xFFFAFDF8),
    surface = Color(0xFFFAFDF8),
)

private val DarkColors = darkColorScheme(
    primary = TrailGreenLight,
    onPrimary = Color(0xFF003910),
    secondaryContainer = Color(0xFF1E4D24),
    onSecondaryContainer = Color(0xFFC8E6C9),
    surfaceVariant = Color(0xFF2A322A),
    onSurfaceVariant = Color(0xFFBFCABD),
)

@Composable
fun TropaTheme(content: @Composable () -> Unit) {
    val colors = if (isSystemInDarkTheme()) DarkColors else LightColors
    MaterialTheme(colorScheme = colors, content = content)
}
