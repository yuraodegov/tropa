import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.serialization")
}

// Backend address. Default = the cloud server on Render (what CI APKs use).
// Override per machine in local.properties (not in git), e.g. for local work:
//   tropa.backendUrl=http://10.0.2.2:8000       <- emulator -> this computer
//   tropa.backendUrl=http://192.168.1.20:8000   <- real phone -> laptop IP
// Render shows the real URL on the service page: fix it here if it differs.
val defaultBackendUrl = "https://tropa-backend.onrender.com"
val localProps = Properties().apply {
    val f = rootProject.file("local.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
val backendUrl: String = localProps.getProperty("tropa.backendUrl", defaultBackendUrl)

android {
    namespace = "com.yura.tropa"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.yura.tropa"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "0.1"

        buildConfigField("String", "BACKEND_URL", "\"$backendUrl\"")
    }

    // No native code, but AGP downloads an NDK unless a version is pinned
    ndkVersion = "26.1.10909125"

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    composeOptions {
        // Must match Kotlin 1.9.24 exactly, otherwise the build fails
        kotlinCompilerExtensionVersion = "1.5.14"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.06.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")

    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.2")

    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    // 1.6.x is the last line built for Kotlin 1.9
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.6.3")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")

    // Map: 11.x is the line built for Kotlin 1.9 / AGP 8.5 (13.x needs a newer toolchain)
    implementation("org.maplibre.gl:android-sdk:11.0.0")
}
