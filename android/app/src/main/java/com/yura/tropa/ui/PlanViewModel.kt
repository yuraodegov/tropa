package com.yura.tropa.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.yura.tropa.BuildConfig
import com.yura.tropa.R
import com.yura.tropa.data.ApiException
import com.yura.tropa.data.PlanRequest
import com.yura.tropa.data.PlanResponse
import com.yura.tropa.data.PlanStore
import com.yura.tropa.data.SavedPlan
import com.yura.tropa.data.TropaApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.serialization.SerializationException
import java.io.IOException

/** What the app shows right now. One screen per state, no navigation library needed. */
sealed interface UiState {
    data object Form : UiState
    data object Loading : UiState
    data class Result(val plan: PlanResponse, val isDemo: Boolean) : UiState
    data class Error(val message: String) : UiState
}

class PlanViewModel(app: Application) : AndroidViewModel(app) {

    private val api = TropaApi(BuildConfig.BACKEND_URL)
    private val store = PlanStore(app)
    private var job: Job? = null

    var state by mutableStateOf<UiState>(UiState.Form)
        private set

    /** Plans kept on the phone, newest first; shown on the form screen. */
    var savedPlans by mutableStateOf(store.list())
        private set

    // Form fields live in the ViewModel: they survive rotation and "back" from a result
    var city by mutableStateOf("Rome")
    var days by mutableIntStateOf(2)
    var interests by mutableStateOf(setOf("history", "food"))
        private set

    fun toggleInterest(key: String) {
        interests = if (key in interests) interests - key else interests + key
    }

    fun buildPlan() {
        if (city.isBlank()) return
        job?.cancel()
        state = UiState.Loading
        job = viewModelScope.launch {
            val req = PlanRequest(city = city.trim(), days = days, interests = interests.toList())
            // CancellationException is not caught here on purpose: "Cancel" must stay silent
            state = try {
                val plan = api.plan(req)
                // Every built plan is kept: in the city it opens without the server
                store.save(plan)
                savedPlans = store.list()
                UiState.Result(plan, isDemo = false)
            } catch (e: ApiException) {
                UiState.Error(text(R.string.error_http, e.code, e.message.orEmpty()))
            } catch (e: IOException) {
                UiState.Error(text(R.string.error_network, BuildConfig.BACKEND_URL))
            } catch (e: SerializationException) {
                UiState.Error(text(R.string.error_format))
            }
        }
    }

    fun showDemo() {
        job?.cancel()
        state = runCatching { UiState.Result(TropaApi.loadDemo(getApplication()), isDemo = true) }
            .getOrElse { UiState.Error(it.message ?: "demo") }
    }

    fun openSaved(saved: SavedPlan) {
        job?.cancel()
        state = UiState.Result(saved.plan, isDemo = false)
    }

    fun deleteSaved(saved: SavedPlan) {
        store.delete(saved.id)
        savedPlans = store.list()
    }

    fun backToForm() {
        job?.cancel()
        state = UiState.Form
    }

    private fun text(id: Int, vararg args: Any): String =
        getApplication<Application>().getString(id, *args)
}
