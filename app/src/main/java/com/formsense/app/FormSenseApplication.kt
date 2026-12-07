package com.formsense.app

import android.app.Application
import com.formsense.app.data.local.FormSenseDatabase
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

@HiltAndroidApp
class FormSenseApplication : Application() {
    @Inject
    lateinit var database: FormSenseDatabase

    override fun onCreate() {
        super.onCreate()
        // Ensure guest session history (user_id = 0L) is cleared when app starts up / restarts
        CoroutineScope(Dispatchers.IO).launch {
            runCatching {
                database.workoutSessionDao().deleteAllForUser(0L)
            }
        }
    }
}
