package com.zm4.toolbox

import android.content.Context
import android.content.res.AssetManager
import java.io.File
import java.io.FileOutputStream

/**
 * 把 APK 里 assets/config_bundle 的配置表解压到应用私有目录。
 *
 * Chaquopy 不同版本对"非 .py 数据文件"的运行时解压行为不完全一致，
 * 这里直接自己解一份，Python 启动时再补进模块目录，保证配置一定读得到。
 */
object ConfigAssets {

    private const val VERSION = "0.4.26"

    fun ensure(context: Context) {
        val root = File(context.filesDir, "config_bundle")
        val marker = File(root, ".version")
        if (marker.isFile && marker.readText() == VERSION) return

        root.deleteRecursively()
        root.mkdirs()
        copyDir(context.assets, "config_bundle", root)
        marker.writeText(VERSION)
    }

    private fun copyDir(assets: AssetManager, path: String, target: File) {
        val children = assets.list(path) ?: return
        if (children.isEmpty()) {
            copyFile(assets, path, target)
            return
        }
        target.mkdirs()
        for (child in children) {
            copyDir(assets, "$path/$child", File(target, child))
        }
    }

    private fun copyFile(assets: AssetManager, path: String, target: File) {
        target.parentFile?.mkdirs()
        assets.open(path).use { input ->
            FileOutputStream(target).use { output ->
                input.copyTo(output, 64 * 1024)
            }
        }
    }
}
