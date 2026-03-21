# Admin Data Browser Design

## Overview

为管理员提供一个通用数据浏览器，可查看、新建、编辑、删除所有 18 张数据库表的记录。

## Backend API

### 路由文件
`api/v1/admin_data.py`，所有端点受 `get_current_admin_user` 保护。

### 端点

| Method | Path | 说明 |
|--------|------|------|
| GET | `/admin/data/tables` | 返回所有表名 + schema |
| GET | `/admin/data/{table}/records` | 分页列表，支持 search/sort/page/page_size |
| GET | `/admin/data/{table}/records/{id}` | 单条记录 |
| POST | `/admin/data/{table}/records` | 创建记录 |
| PUT | `/admin/data/{table}/records/{id}` | 更新记录 |
| DELETE | `/admin/data/{table}/records/{id}` | 删除记录 |

### Schema 自省
- 遍历 SQLAlchemy `Base.registry.mappers` 提取模型信息
- 列类型映射：String→string, Integer/Float→number, Boolean→boolean, DateTime→datetime, JSON→json, Text→text
- 输出：列名、前端类型、is_primary_key、is_nullable、foreign_key（如 "users.id"）
- 表名白名单校验防注入

### 搜索
对所有 String/Text 列做 `ILIKE %keyword%` OR 查询。

### 排序
按指定列 asc/desc 排序，默认按 id desc。

## Frontend

### 路由
- `/admin/data` → `AdminData.tsx`（表列表页）
- `/admin/data/:tableName` → `AdminDataTable.tsx`（数据浏览页）

### 组件

#### AdminData.tsx
表列表首页，按类别分组展示：
- 核心数据：users, sources, raw_posts, opportunities, daily_reports
- 用户画像：user_facts, user_preference_profiles, user_interactions
- Pipeline：pipeline_runs, pipeline_user_runs
- 机会增强：opportunity_notes, opportunity_feedback, opportunity_links, opportunity_snapshots, opportunity_embeddings
- 系统：notifications, translations

每张表显示为卡片，展示表名 + 记录数，点击进入数据浏览页。

#### AdminDataTable.tsx
核心数据浏览页：
- 顶部：表名、记录总数、搜索框、"新建" 按钮
- 中间：数据表格，列头可排序，长文本/JSON 截断显示（前 100 字符）
- 底部：分页器（10/20/50/100 每页）
- 行操作：编辑按钮（打开表单对话框）、删除按钮（二次确认）

#### RecordFormDialog.tsx
新建/编辑对话框，根据 schema 动态生成表单：
- string → Input
- text → Textarea
- number → NumberInput
- boolean → Switch
- datetime → DateTimePicker input
- json → JsonEditor 组件
- PK 字段编辑模式下只读
- 必填校验：non-nullable 且无 default 的列

#### JsonEditor.tsx
基于 textarea 的轻量 JSON 编辑器：
- 格式化显示（JSON.stringify with indent）
- 保存时校验 JSON 语法
- 不引入 Monaco 等重量级依赖

### 侧边栏
admin 菜单区新增 "Database"（Database icon）→ `/admin/data`

## 交互细节

- 默认每页 20 条
- 删除需 AlertDialog 二次确认
- 操作结果 toast 提示
- 后端约束错误（unique 等）友好返回

## 不做的事
- 不做外键关联跳转
- 不做批量操作
- 不做数据导出
- OpportunityEmbeddings 的 vector 列只读展示维度数
