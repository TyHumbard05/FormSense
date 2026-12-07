package com.formsense.app.ui.results

import android.content.Context
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.formsense.app.data.model.ExerciseType
import com.formsense.app.data.model.RecentSession
import com.formsense.app.data.repository.SessionRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.json.JSONObject

data class AiRepetitionReport(
    val repNumber: Int,
    val endMillis: Long,
    val durationMs: Long,
    val minAngle: Double,
    val maxAngle: Double,
)

data class AiCoachingReport(
    val timeSeconds: Double,
    val text: String,
)

data class ResultsUiState(
    val isLoading: Boolean = true,
    val session: RecentSession? = null,
    val recentSessions: List<RecentSession> = emptyList(),
    val isDeleting: Boolean = false,
    val errorMessage: String? = null,
    val aiRepetitions: List<AiRepetitionReport> = emptyList(),
    val aiCoaching: List<AiCoachingReport> = emptyList(),
)

sealed interface ResultsEvent {
    data object Deleted : ResultsEvent
}

@HiltViewModel
class ResultsViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val sessionRepository: SessionRepository,
    @param:ApplicationContext private val context: Context,
) : ViewModel() {
    private val sessionId = savedStateHandle.get<String>("sessionId")?.toLongOrNull() ?: -1L
    private val operationState = MutableStateFlow(ResultsOperationState())

    private val _events = Channel<ResultsEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    val uiState = combine(
        sessionRepository.observeSession(sessionId),
        sessionRepository.observeRecentSessions(),
        operationState.asStateFlow(),
    ) { session, recent, operation ->
        val aiReps = mutableListOf<AiRepetitionReport>()
        val aiCoach = mutableListOf<AiCoachingReport>()

        if (session != null) {
            runCatching {
                val fileName = when (session.exercise) {
                    ExerciseType.Squat -> "reports/squat_report.json"
                    ExerciseType.BicepCurl -> "reports/bicep_curl_report.json"
                    ExerciseType.ShoulderRaise -> "reports/shoulder_raise_report.json"
                }
                val jsonStr = context.assets.open(fileName).bufferedReader().use { it.readText() }
                val json = JSONObject(jsonStr)
                val repsArr = json.optJSONArray("repetitions")
                if (repsArr != null) {
                    for (i in 0 until repsArr.length()) {
                        val obj = repsArr.getJSONObject(i)
                        aiReps.add(
                            AiRepetitionReport(
                                repNumber = obj.optInt("repNumber"),
                                endMillis = obj.optLong("endMillis"),
                                durationMs = obj.optLong("estimatedDurationMs"),
                                minAngle = obj.optDouble("motionMinAngleDegrees"),
                                maxAngle = obj.optDouble("motionMaxAngleDegrees"),
                            )
                        )
                    }
                }
                val coachArr = json.optJSONArray("coachingSuggestions")
                if (coachArr != null) {
                    for (i in 0 until coachArr.length()) {
                        val obj = coachArr.getJSONObject(i)
                        aiCoach.add(
                            AiCoachingReport(
                                timeSeconds = obj.optDouble("timeSeconds"),
                                text = obj.optString("text"),
                            )
                        )
                    }
                }
            }
        }

        ResultsUiState(
            isLoading = false,
            session = session,
            recentSessions = recent,
            isDeleting = operation.isDeleting,
            errorMessage = operation.errorMessage,
            aiRepetitions = aiReps,
            aiCoaching = aiCoach,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = ResultsUiState(),
    )

    fun deleteSession() {
        if (sessionId <= 0 || operationState.value.isDeleting) return
        operationState.update { it.copy(isDeleting = true, errorMessage = null) }
        viewModelScope.launch {
            runCatching { sessionRepository.deleteSession(sessionId) }
                .onSuccess { _events.send(ResultsEvent.Deleted) }
                .onFailure { error ->
                    operationState.update {
                        it.copy(
                            isDeleting = false,
                            errorMessage = error.message ?: "Unable to delete this session.",
                        )
                    }
                }
        }
    }
}

private data class ResultsOperationState(
    val isDeleting: Boolean = false,
    val errorMessage: String? = null,
)
