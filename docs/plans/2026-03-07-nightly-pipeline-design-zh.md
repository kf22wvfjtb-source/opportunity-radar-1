# 夜间流水线与晨间报告推送设计

## 概述

将当前按用户独立调度的分析流水线替换为全局统一的夜间运行。系统每天北京时间 03:00 运行一次，为所有活跃用户生成个性化报告，并通过三个渠道推送，确保用户每天早上醒来就有新鲜报告等着。

## 现状分析

- `scheduler.py`：基于 APScheduler 的按用户 CronTrigger 调度，每个用户独立执行完整流水线
- 流水线已有共享/个人两阶段拆分（Stage 1-2 共享，Stage 3-4 个性化），但调度器没有利用这一点 —— N 个用户 = N 次重复的采集 + 过滤 + 聚类
- `NotificationService` 已存在 `notify_report_ready` / `notify_report_failed` 方法
- `pipeline_runs` / `pipeline_user_runs` 表已跟踪共享和个人阶段状态
- 从 `failed_stage` 恢复执行已实现

## 设计方案

### 1. 全局夜间调度

**单个 CronJob** 替代所有用户级任务：
- **执行时间**：北京时间 03:00（UTC 19:00）
- **可配置项**：`NIGHTLY_PIPELINE_HOUR=3`、`NIGHTLY_PIPELINE_MINUTE=0`、`NIGHTLY_PIPELINE_TIMEZONE=Asia/Shanghai`

调度器变更：
- 移除 `add_user_job` / `remove_user_job` / 按用户加载调度的逻辑
- 启动时添加单个 `add_nightly_job()`
- 保留 `remove_user_job` 做兼容性过渡（空操作）

### 2. 执行流程

```
03:00  共享阶段（仅运行一次）
       从所有数据源采集
       -> Stage 1：过滤
       -> Stage 2：聚类 + 证据提取 + 市场调研

03:04  按用户扇出（并发，最多 5 个）
       对每个活跃用户（并发数=5，可配置）：
         -> Stage 2.7：画像预匹配
         -> Stage 3：深度分析 + 综合评估
         -> Stage 4：报告生成
         -> 通知（站内 + 邮件）

03:05+ 全部完成（典型情况）
```

**并发控制**：`asyncio.Semaphore(settings.nightly_fan_out_concurrency)`（默认值：5）。每个用户的 Stage 3-4 独立运行；一个用户的失败不影响其他用户。

### 3. 重试策略

- **最大重试次数**：3（共 4 次尝试）
- **重试间隔**：10 分钟
- **恢复方式**：从 `failed_stage` 恢复，不从头开始（利用已有的 `pipeline_runs` 检查点机制）
- **重试范围**：共享阶段失败重试整个流水线；个人阶段失败只重试该用户的阶段

```
03:00  第 1 次尝试
03:10  第 2 次尝试（如失败，从 failed_stage 恢复）
03:20  第 3 次尝试
03:30  第 4 次尝试
03:40  放弃 -> 通知管理员，用户回退到上一次成功的报告
```

最坏情况 03:40 完成，远在早高峰之前。

### 4. 三层通知体系

每个用户的报告生成后：

#### 4a. 站内通知
- 写入 `notifications` 表（使用现有的 `notify_report_ready`）
- 无需改动现有实现

#### 4b. 邮件推送
- 通过阿里云 DirectMail 发送摘要邮件（基础设施已在账户系统中就绪）
- 内容：简要摘要（机会数量、Top 3 亮点），附带 CTA 按钮打开完整报告
- **用户可控**：在设置中开关（`notification_preferences.email_enabled`，默认开启）
- 仅在报告成功生成时发送

#### 4c. 登录弹窗（新增）
- 用户打开 Web 应用时，检查今天是否有未读的报告就绪通知
- 如果有：展示弹窗 —— "今日报告已就绪：发现 N 个机会，其中 M 个高优先级"
- CTA 按钮："查看报告" -> 跳转到报告页面
- 关闭弹窗标记通知为已读（不会再次弹出）
- 流水线失败时**不展示**弹窗（没有今日报告）

### 5. 报告页面展示逻辑

| 场景 | 用户看到的内容 |
|------|---------------|
| 今日报告已生成 | 今日报告，无额外 UI |
| 今日报告缺失（流水线失败/处理中） | 上一次成功的报告 + 提示横幅："今日报告正在处理中" |
| 今日报告缺失 + 用户是管理员 | 同上 + "重新分析"按钮（通过现有 `/analyze/stream` 触发手动流水线） |
| 完全没有报告（新用户） | 空状态页面附说明文字 |

**关键规则：**
- "重新分析"按钮**仅管理员可见**（检查 `user.is_admin` 或等效角色）
- 提示横幅为信息性质，避免制造焦虑
- 上一次成功的报告从 `daily_reports` 表中取最近一条 `status=completed` 的记录

### 6. 管理员告警

当 4 次尝试全部失败时：
- 记录包含完整堆栈的错误日志
- 在 `notifications` 表中创建管理员通知（类型：`pipeline_failed_alert`）
- 可选：通过 DirectMail 向管理员发送邮件
- 在 `pipeline_runs` 表中存储失败详情（已有 `failed_stage`、`error_message` 字段）

### 7. 配置项

`config.py` 中新增配置：

```python
# 夜间流水线
nightly_pipeline_hour: int = 3          # 北京时间
nightly_pipeline_minute: int = 0
nightly_pipeline_timezone: str = "Asia/Shanghai"
nightly_fan_out_concurrency: int = 5
nightly_max_retries: int = 3
nightly_retry_interval_minutes: int = 10
```

移除（或废弃）：
- `analysis_cron_hour` / `analysis_cron_minute`（被 nightly_pipeline_* 替代）
- 按用户的 `notification_preferences.schedule.hour/minute/timezone`（保留 `email_enabled` 开关）

### 8. 数据模型变更

**User 模型**：新增 `is_admin: bool` 字段（默认 False），用于管理员专属功能如重新分析按钮。

**notification_preferences**：从按用户调度简化为仅保留推送偏好：
```json
{
  "email_enabled": true,
  "popup_enabled": true
}
```

### 9. 需要修改的文件

**后端：**
- `services/scheduler.py` —— 重写：单个全局任务，重试循环，扇出编排
- `services/pipeline_factory.py` —— 新增 `run_nightly_pipeline()` 函数（共享阶段 + 扇出）
- `services/pipeline.py` —— 新增 `run_shared_stages()` 和 `run_user_stages(shared_result)` 方法
- `services/notification_service.py` —— 新增 `send_report_email()`、`notify_admin_pipeline_failed()`
- `config.py` —— 新增 nightly_pipeline_* 配置项，移除旧的 cron 配置
- `models/user.py` —— 新增 `is_admin` 字段
- `api/v1/reports.py` —— 新增回退到上一次报告的逻辑
- `api/v1/notifications.py` —— 新增检查今日未读报告通知的接口

**前端：**
- 新增 `ReportReadyPopup` 组件 —— 登录时今日报告就绪弹窗
- `App.tsx` 或布局组件 —— 挂载时检查未读报告通知，展示弹窗
- 报告页面 —— 新增提示横幅 + 管理员重新分析按钮（条件展示）
- 设置页面 —— 用邮件/弹窗开关替代调度时间选择器

### 10. 边界情况与架构备注

#### 10a. 手动触发与夜间批处理冲突
如果用户在 03:00 前后（或任何时候）手动触发分析，而夜间批处理也尝试为该用户运行个人阶段，可能产生重复报告。**解决方案**：运行个人阶段前，检查 `pipeline_user_runs` —— 如果该用户今天已有正在运行或已完成的记录，在夜间批处理中跳过。

#### 10b. 重试幂等性
部分失败后重试时，部分用户可能已收到报告。重试必须**只处理失败或尚未处理的用户**。在扇出前检查当前 `run_id` 的 `pipeline_user_runs` 状态：跳过 `status=completed` 的用户。

#### 10c. 按用户隔离数据库会话
当前 `create_pipeline()` 在所有 repo 间共享一个 `async_session()`。夜间批处理 N 个用户时，单个长期存活的会话有连接超时和事务膨胀风险。**解决方案**：在扇出循环中为每个用户创建独立的 `async_session()`，该用户阶段完成后关闭。

#### 10d. 邮件发送时机
报告在 ~03:05 完成，但凌晨 3 点发邮件用户体验差，且批量发送可能触发垃圾邮件过滤。**解决方案**：将报告生成与邮件发送解耦。03:00 生成报告，邮件排队，通过独立调度任务在北京时间 07:00-08:00 发送。站内通知和登录弹窗即时生效。

#### 10e. 进程重启恢复
如果服务器在流水线执行中途重启（部署、OOM、崩溃），内存中的状态会丢失。**解决方案**：启动时检查 `pipeline_runs` 中是否有今天 `status=running` 且 `started_at` 在今天的记录。如有，自动恢复执行而非等待下一个 03:00 触发。

#### 10f. 休眠用户优化
7 天以上未登录的用户在夜间批处理中跳过，节省 LLM token。当休眠用户重新登录时，系统**自动触发流水线运行**（无需按钮）—— 前端展示与新手引导一致的进度动画（"正在为您生成最新报告..."）。报告完成后，用户直接看到最新报告页面。

这意味着"重新分析"按钮的逻辑是：
- **普通用户，今日报告存在**：不显示按钮
- **普通用户，今日报告缺失（流水线失败）**：不显示按钮，展示上次报告 + 提示横幅
- **普通用户，休眠回归**：不显示按钮，自动触发流水线并展示进度动画
- **管理员，今日报告缺失**："重新分析"按钮可见

#### 10g. 扩展性边界（已知，不紧急）
并发数=5 时，每个用户的 Stage 3-4 约需 1 分钟：100 用户 = 20 分钟，500 用户 = 100 分钟，1000 用户 = 200 分钟。约 500+ 用户时流水线可能无法在 07:00 邮件窗口前完成。届时的缓解方案：提高并发数、分片到多个 worker、或错峰扇出。早期阶段无需担心。

#### 10h. 报告日期语义
03:00 在 3 月 8 日生成的报告标注为 **3 月 8 日报告**（"今日晨间简报"）。包含过去 24 小时采集的数据。日期反映的是用户阅读的时间，而非数据发布的时间。

### 11. 迁移路径

1. 新的夜间调度器与旧的按用户调度器并行部署
2. 迁移 `notification_preferences` 到新格式
3. 移除旧的按用户调度器代码
4. Alembic 迁移：`is_admin` 字段 + 偏好设置清理
