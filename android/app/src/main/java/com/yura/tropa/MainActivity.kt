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

// Green "trail" palette; Material3 derives the remaining colors
private val TrailGreen = Color(0xFF2E7D32)
private val TrailGreenLight = Color(0xFF81C784)

@Composable
fun TropaTheme(content: @Composable () -> Unit) {
    val colors = if (isSystemInDarkTheme()) {
        darkColorScheme(primary = TrailGreenLight, onPrimary = Color(0xFF003910))
    } else {
        lightColorScheme(primary = TrailGreen, onPrimary = Color.White)
    }
    MaterialTheme(colorScheme = colors, content = content)
}
