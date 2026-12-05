# Android 0.4.26-collab2 测试记录

整理日期：2026-12-05。业务记录采集于 2026-12-02 至 2026-12-04。
APK 对应源码提交：`83d6e5ebdd66c0f61996a15c277b1e605490c070`。本次补充文档和离线用例，没有修改 APK 业务源码。

## 验证范围

- 初始目录 92 个分组、275 个按钮；114 个入口有在线尝试，36 个有本地离线回调记录，去重后 147 个入口有执行证据。
- 208 项可写控件检查通过，另有 1 项只读控件；控件检查不能代替在线业务验证。
- 在线测试使用与 APK 相同的 Python 核心在电脑上执行。安卓 x86_64 模拟器已安装、启动并观察到登录页面及 92 分组、275 按钮；模拟器未登录游戏，尚未验证实体手机上的完整业务流程。
- 常规实测仅使用免费次数和免费领奖。付费、删除、分解、装备改动列为待测。另有明确授权的材料出售和宠物队伍配置：售出6个木材并重登核验；宠物队伍配置重登核验，空桑谷两关有通关记录，后续连接受阻。
- 连接/DNS/TLS失败、背包空间不足、活动未开放、凭据或对象缺失均保留为失败、阻塞或待核查，不计为通过。

## 逐入口最终状态

| 状态 | 数量 |
| --- | ---: |
| `passed_live_reported` | 10 |
| `failed_server_response` | 3 |
| `not_run` | 128 |
| `passed_local_stop_event_only` | 13 |
| `blocked_server_condition` | 29 |
| `passed_readonly` | 10 |
| `readonly_snapshot_needs_ui_verification` | 22 |
| `needs_review` | 19 |
| `local_callback_unverified` | 3 |
| `observed_local_ui_changes` | 8 |
| `response_received_unverified` | 5 |
| `blocked_login_precondition` | 9 |
| `desktop_window_created_not_mobile_verified` | 3 |
| `interrupted_unconfirmed` | 1 |
| `blocked_by_test_policy` | 7 |
| `failed_network_or_request` | 5 |

`passed_live_reported` 表示服务器接受且业务日志明确报告成功，缺少通用的前后库存核对，不能扩大为所有奖励已验证。
`passed_readonly` 仅证明查询；`response_received_unverified` 和回调结束均不代表业务成功。
`passed_local_stop_event_only` 只检查停止事件，不证明运行中业务可即时停止。
`not_run` 为未在线执行，不能计为已通过。逐项页面、入口和状态见 coverage.csv / coverage.json。

## 离线回归与构建

此前46项离线回归已通过，覆盖验证码会话和取消、日常方案、停止保护、Treeview、背包/仓库、打造刷新、连接复用回退、联盟配置和日志结果识别。对应模拟用例已整理到仓库 tests/；运行方式：

```powershell
python -m pip install requests
python -B -m unittest discover -s tests -q
```

2026-12-05 从干净的独立 Android 工程构建 ARM64 APK 成功；ZIP 完整性和 APK v2 签名校验通过，嵌入 Python 归档未发现运行日志、账号目录或运行数据库。

## 公开记录范围

本目录由原覆盖报告按字段白名单重新导出，保留入口、分类、状态、次数和统计；未包含账号昵称/ID、密码、Cookie、会话、原始回包、库存快照和本地绝对路径。
宠物补充记录见 pet-followup.json，独立于初始275入口统计。模拟器启动记录见 android-startup.json。
