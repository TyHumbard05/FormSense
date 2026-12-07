package com.formsense.app.data.local

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.sqlite.db.SupportSQLiteDatabase
import com.formsense.app.data.local.dao.UserDao
import com.formsense.app.data.local.dao.WorkoutSessionDao
import com.formsense.app.data.local.entity.RepetitionEntity
import com.formsense.app.data.local.entity.UserEntity
import com.formsense.app.data.local.entity.WorkoutSessionEntity

@Database(
    entities = [WorkoutSessionEntity::class, RepetitionEntity::class, UserEntity::class],
    version = 3,
    exportSchema = true,
)
abstract class FormSenseDatabase : RoomDatabase() {
    abstract fun workoutSessionDao(): WorkoutSessionDao
    abstract fun userDao(): UserDao

    companion object {
        fun buildCallback() = object : Callback() {
            override fun onCreate(db: SupportSQLiteDatabase) {
                super.onCreate(db)
                seedDatabase(db)
            }

            override fun onOpen(db: SupportSQLiteDatabase) {
                super.onOpen(db)
                seedDatabase(db)
            }
        }

        private fun seedDatabase(db: SupportSQLiteDatabase) {
            db.execSQL("INSERT OR IGNORE INTO users (id, full_name, email, password_hash, age, weight, height, goal) VALUES (1, 'FormSense User', 'user', 'Password', '25', '165 lbs', '5 ft 10 in', 'Muscle Building & Form')")
            db.execSQL("INSERT OR IGNORE INTO workout_sessions (id, user_id, exercise_route, started_at_millis, ended_at_millis, target_reps, completed_reps, average_score, model_version) VALUES (1, 1, 'squat', ${System.currentTimeMillis() - 100000}, ${System.currentTimeMillis() - 80000}, 10, 10, 88, 'MediaPipe Full + Qualcomm Stream-VLM')")
            db.execSQL("INSERT OR IGNORE INTO workout_sessions (id, user_id, exercise_route, started_at_millis, ended_at_millis, target_reps, completed_reps, average_score, model_version) VALUES (2, 1, 'bicep-curl', ${System.currentTimeMillis() - 200000}, ${System.currentTimeMillis() - 170000}, 10, 5, 82, 'MediaPipe Full + Qualcomm Stream-VLM')")
            db.execSQL("INSERT OR IGNORE INTO workout_sessions (id, user_id, exercise_route, started_at_millis, ended_at_millis, target_reps, completed_reps, average_score, model_version) VALUES (3, 1, 'shoulder-raise', ${System.currentTimeMillis() - 300000}, ${System.currentTimeMillis() - 270000}, 10, 0, 75, 'MediaPipe Full + Qualcomm Stream-VLM')")
        }
    }
}