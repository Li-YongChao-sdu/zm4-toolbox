# 造梦西游4工具箱 Android

Android WebView 界面，内嵌 Python 3.12 核心。

## 构建

需要 JDK 17、Android SDK 35 和桌面 Python 3.12。
设置 `JAVA_HOME`、`ANDROID_HOME`；Python 不在 PATH 时，将 `ZM4_BUILD_PYTHON` 设为 Python 可执行文件路径。

```powershell
.\gradlew.bat -PcollabTest assembleDebug
```

默认构建 ARM64 APK，输出位于 `app/build/outputs/apk/debug/`。
`-PcollabTest` 使用独立包名 `com.zm4.toolbox.collabtest`，可与原版并存。
模拟器版本可另加 `-PcollabEmulator`，构建 x86_64 APK。

应用源码位于 `app/src/main/`；Python 核心和网页位于 `app/src/main/python/`。
首次构建需要下载 Gradle、Android 插件及 Python 依赖。
