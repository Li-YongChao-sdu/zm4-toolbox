plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "com.zm4.toolbox"
    compileSdk = 35

    defaultConfig {
        applicationId = if (providers.gradleProperty("collabTest").isPresent) "com.zm4.toolbox.collabtest" else "com.zm4.toolbox"
        manifestPlaceholders["appLabel"] = if (providers.gradleProperty("collabTest").isPresent) "造四工具箱（协作测试）" else "@string/app_name"
        minSdk = 24
        targetSdk = 34
        versionCode = 28
        versionName = "0.4.26-collab2"

        // 先只打 arm64（现在手机基本都是 64 位），体积和构建时间都省一半
        ndk {
            abiFilters += if (providers.gradleProperty("collabEmulator").isPresent) listOf("x86_64") else listOf("arm64-v8a")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    packaging {
        jniLibs { useLegacyPackaging = true }
    }
}

chaquopy {
    defaultConfig {
        // 手机里运行的 Python 版本（必须和 buildPython 的次版本一致）
        version = "3.12"
        buildPython(System.getenv("ZM4_BUILD_PYTHON") ?: "python")
        pip {
            // 只装纯 Python 依赖；pycryptodome 是 C 扩展，安卓端先用 Cookie 登录即可
            install("requests")
        }
    }
}

val checkPythonSourceData by tasks.registering {
    doLast {
        val runtimeFiles = fileTree("src/main/python") {
            include("**/logs/**", "**/accounts/**", "**/runtime/**", "**/mobile_data/**")
            include("**/*.log", "**/*.jsonl", "**/*.sqlite3", "**/*private*.json", "**/account*.json")
        }.files
        check(runtimeFiles.isEmpty()) { "Python源码目录含本地运行数据，请移走后再打包。" }
    }
}
tasks.named("preBuild") { dependsOn(checkPythonSourceData) }
