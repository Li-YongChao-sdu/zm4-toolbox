package com.zm4.toolbox

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import android.webkit.WebView
import android.webkit.WebViewClient
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

/**
 * 极简外壳：启动内嵌 CPython -> 在本机 127.0.0.1 起 HTTP 服务 -> WebView 加载手机版界面。
 * 业务代码全部是仓库里原有的 Python，安卓端没有重写协议。
 */
class MainActivity : Activity() {

    private var webView: WebView? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 后台保持连接：前台服务 + 唤醒锁，锁屏/切后台也不断线
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
        val service = Intent(this, RunService::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(service)
        } else {
            startService(service)
        }
        showLoading()

        Thread {
            try {
                ConfigAssets.ensure(this@MainActivity)
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(this))
                }
                val port = Python.getInstance()
                    .getModule("zm4_android")
                    .callAttr("start", filesDir.absolutePath)
                    .toInt()
                runOnUiThread { loadApp(port) }
            } catch (error: Throwable) {
                val text = error.stackTraceToString()
                runOnUiThread { showError(text) }
            }
        }.start()
    }

    private fun showLoading() {
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(48, 48, 48, 48)
        }
        layout.addView(ProgressBar(this))
        layout.addView(TextView(this).apply {
            text = "正在启动内置 Python 环境…\n首次启动需要 10–30 秒"
            gravity = Gravity.CENTER
            setPadding(0, 24, 0, 0)
        })
        setContentView(layout)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun loadApp(port: Int) {
        val view = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = false
            settings.loadWithOverviewMode = true
            settings.useWideViewPort = false
            settings.textZoom = 100
            webViewClient = WebViewClient()
            loadUrl("http://127.0.0.1:$port/")
        }
        webView = view
        setContentView(view)
    }

    private fun showError(detail: String) {
        val scroll = ScrollView(this)
        val text = TextView(this).apply {
            text = "启动失败\n\n$detail"
            setTextIsSelectable(true)
            setPadding(32, 48, 32, 48)
            textSize = 12f
        }
        scroll.addView(text)
        setContentView(scroll)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        val view = webView
        if (view != null && view.canGoBack()) view.goBack() else super.onBackPressed()
    }

    override fun onDestroy() {
        webView?.destroy()
        webView = null
        super.onDestroy()
    }
}
