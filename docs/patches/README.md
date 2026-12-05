# 0.4.26 → 0.4.26-collab2 Android 补丁

基线为原 mobile (4).rar / mobile (5).rar 的 mobile/android/ 目录。先备份并确认使用该基线；已自行修改的文件须手动合并。

方式一：将 overlay/ 内文件覆盖到原 mobile/android/ 目录（或独立Android工程根目录）。包含新增Gradle wrapper，可运行 .\gradlew.bat -PcollabTest assembleDebug。

方式二：在相同目录执行 git apply --check --ignore-space-change android-0.4.26-collab2.patch，通过后 git apply --ignore-space-change android-0.4.26-collab2.patch；再从 overlay/ 复制 gradle/wrapper/gradle-wrapper.jar（此二进制不在文本差异中）。

manifest.json 列出改动文件的原始/目标SHA256；换行变化会影响原始字节哈希。此补丁不删除旧文件，旧build_apk.ps1、sync_python.py等依赖桌面工程的入口不适用于独立发布，改用README中的wrapper构建命令。

补丁只包含应用及构建源码变更；测试记录和改动说明另列附件。APK目标源码提交见manifest，不含账号或运行数据。
