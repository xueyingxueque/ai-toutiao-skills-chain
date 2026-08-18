# 架构设计 · 自动发布平台引擎

> **本文件用途**：定义引擎的分层架构、登录态持久化方案、失败处理机制、adapter 扩展规范。执行细节在 `toutiao_publish_guide.md`，输入/输出结构在 `content_schema.md`。

## 1. 总体架构

### 1.1 分层模型

```
调用层：上游 Agent / 用户 / 自动化任务
        （头条副业引擎 / 音乐副业 Agent / 短视频生产团）
            │ 提交 publish_task.json
            ▼
引擎核心（SKILL.md 工作流）
    ┌──────────┬──────────┬──────────┬──────────┐
    │ 内容校验  │ 登录检测  │ 调度分发  │ 结果汇总  │
    └──────────┴──────────┴──────────┴──────────┘
            │ 按 platform 路由到 adapter
            ▼
Adapter 层（每平台一个 references/<platform>_publish_guide.md）
    ┌───────────┬───────────┬───────────┬───────────┐
    │ toutiao   │ douyin    │ xiaohongshu│ music    │
    │ (P0✅)    │ (P1)      │ (P1)      │ (P2)     │
    └───────────┴───────────┴───────────┴───────────┘
            │ CDP 命令
            ▼
基础设施层
    CDP Chrome 9222 + 持久 profile（user memory 铁律）
    直连 CDP（推荐，稳定）/ agent-browser skill CLI（备选）
```

### 1.2 核心设计原则

1. **单入口多 adapter**：所有发布走 SKILL.md 统一工作流，按 `platform` 路由
2. **登录态与发布解耦**：登录检测/扫码是独立步骤，任何 adapter 复用同一套登录基础设施
3. **DOM 选择器外置**：每平台选择器集中在 `references/<platform>_publish_guide.md`，改版只改一个文件
4. **失败可追溯**：每关键节点截图 + 日志，结果含足够信息让调用方决策
5. **不重写底层浏览器逻辑**：复用 user memory 已固化的 CDP Chrome 铁律，本引擎只做发布业务逻辑

## 2. Adapter 规范

### 2.1 一个 adapter 必含的章节

每个平台在 `references/<platform>_publish_guide.md` 中提供以下章节（函数签名为概念映射，实际由 CDP 命令实现）：

| 能力 | 概念签名 | 说明 |
|------|---------|------|
| 登录态检测 | `check_login() -> {logged_in, username?}` | 访问探测 URL，判定是否已登录 |
| 扫码登录 | `trigger_qr_login() -> {qr_screenshot}` + `wait_for_login(timeout) -> {success}` | 截二维码 + 轮询 |
| 发布 | `publish(payload) -> PublishResult` | 执行发布主流程 |
| 校验 | `validate_payload(payload) -> {valid, errors}` | 字段校验（统一由 `validate_payload.py` 实现） |

### 2.2 新增平台 adapter 流程

1. `references/<platform>_publish_guide.md` 按 §2.1 章节填写（已验证选择器优先，未验证标 🚧）
2. `references/content_schema.md` §2 矩阵加行 + §3 加 schema 段
3. SKILL.md §6 矩阵加一行
4. `assets/examples/<platform>_<content_type>.json` 示例
5. `scripts/validate_payload.py` 的 `VALIDATORS` 注册校验函数
6. 手动跑通验证 5 个能力

**不需**改主流程、改 `publish_result.py`、改 PRD。

### 2.3 实现技术栈

| 场景 | 工具 | 何时用 |
|------|------|--------|
| 页面导航/点击/填表/截图/上传 | 直连 CDP 9222（推荐）或 agent-browser CLI | 直连最稳，CLI 备选 |
| 高频批量操作 | Python + CDP 直连（如 `_workbuddy_runtime/cdp_helper.py`） | 视频上传进度轮询、多元素批量填充 |
| 内容包校验 | `validate_payload.py` | 字段类型/必填校验 |
| 结果格式化 | `publish_result.py` | 统一结果结构 |

## 3. 登录态持久化方案

### 3.1 核心方案 · 复用 CDP Chrome 铁律

本引擎**不**自建登录管理，直接复用 user memory 已固化的统一 CDP Chrome 实例：

| 项目 | 值 |
|------|-----|
| Chrome 端口 | 9222 |
| 运行模式 | `--headless=new`（后台运行） |
| Profile 路径 | `~/.workbuddy/browser-cdp/chrome`（持久化） |
| 登录态写入 | 扫码后 Cookie 写入 profile 磁盘，跨会话/重启不丢 |
| 多窗口共用 | 所有浏览器技能共用同一实例 |

### 3.2 ⚠️ 实测前提 · `--remote-allow-origins=*`

> Chrome 150+ 在 9222 上默认**拒绝带 Origin 的 WebSocket 连接**。必须让该 headless Chrome 带 `--remote-allow-origins=*` 启动，否则本机 Python/脚本直连会被拒（`403 Forbidden`）。
> - web-access 的 `check-deps.mjs` 拉起的实例已含此参数；
> - 若手动重启 Chrome，命令务必带上 `--remote-allow-origins=*`：
>   `"C:/Program Files/Google/Chrome/Application/chrome.exe" --remote-debugging-port=9222 --user-data-dir=<HOME>/.workbuddy/browser-cdp/chrome --headless=new --remote-allow-origins=* about:blank`
> - 直连驱动参考 `_workbuddy_runtime/cdp_helper.py`（`new_tab` 用 `PUT /json/new?<url>`，`connect` 带 `origin="null"`）。

### 3.3 各平台登录态检测策略

`check_login()` 执行：
1. 访问平台登录态探测 URL（头条号：`https://mp.toutiao.com/profile_v4/graphic/profile`，看是否跳登录页）
2. 检测 DOM 中是否出现用户名/头像元素
3. 5 秒超时未确认 → 视为未登录

### 3.4 扫码登录流程（统一规则）

> **规则**：本技能运行始终有用户在场，故登录态失效时**默认自动进入扫码引导**（与 SKILL.md §3 Step 3 一致），不卡等、不返回 `login_expired` 后停等。
> 仅在「无人值守自动化」场景（未来）才改为返回 `login_expired` 交由调度方决策。

```
[check_login 返回 false]
      ▼
[trigger_qr_login] 打开登录页 → 等二维码渲染 → 截图
      ▼
[present_files 展示二维码] 提示用户用 App 扫一扫
      ▼
[wait_for_login] 每 2 秒检测，最长 120 秒
   ├─ 成功 → Cookie 写入 profile → 继续发布
   └─ 超时 → 返回 LOGIN_TIMEOUT，调用方决策
```

## 4. 与其他 Agent 的协作接口

### 4.1 调用契约
1. 上游按 `content_schema.md` 生成 `publish_task.json`（路径建议 `<WORKSPACE>/_workbuddy_runtime/`）
2. 对话中明确「按 <路径>/publish_task.json 发布到 <platform>」
3. 本引擎返回 `PublishResult` JSON

### 4.2 协作模式

| 上游 Agent | 协作 |
|-----------|------|
| 头条副业引擎 | 产出长文章/微头条/问答稿，每份独立调用本引擎 |
| 音乐副业 Agent | 走 P2 音乐人 adapter |
| 短视频生产团 | 视频包调用本引擎发抖音/视频号 |

### 4.3 不做的事
不主动拉内容（被动接收）、不做内容质量审核（上游已过合规闸门）、不做数据回流、不做发布调度。

## 5. 失败处理机制

### 5.1 错误码与处理

| 失败类型 | 错误码 | 处理 |
|---------|--------|------|
| 内容包校验失败 | `PAYLOAD_INVALID` | 直接返回，不进发布流程 |
| 登录态失效/异常 | `LOGIN_EXPIRED` | 截图 + 返回，触发扫码后重试 |
| 扫码超时 | `LOGIN_TIMEOUT` | 返回超时，调用方决策重试或放弃 |
| 页面元素/AI标注项未找到 | `ELEMENT_NOT_FOUND` | 截图 + 返回，可能平台改版 |
| 提交失败/风控弹窗 | `SUBMIT_FAILED` | 截图 + 返回，含平台错误信息 |
| 整体超时 | `TASK_TIMEOUT` | 截图 + 返回，含已完成步骤 |
| 未知异常 | `UNKNOWN_ERROR` | 截图 + 完整堆栈，人工介入 |

### 5.2 失败截图规范

- 路径：`<WORKSPACE>/_workbuddy_runtime/publish_shots/YYYY-MM-DD/<task_id>/`（与 SKILL.md 铁律 8 一致）
- 命名：`<step>.png` 或 `err_<step>.png`，如 `title.png` / `err_submit.png` / `qr_login.png` / `success.png`
- 结果 JSON 的 `screenshot` 字段引用绝对路径

### 5.3 不自动重试的理由（首期）
发布失败原因复杂（账号风控/内容违规/平台故障），盲目重试可能加重风控；调用方更了解上下文，由其决策更合理。

## 6. 扩展性设计

- **多平台串行发布（P1）**：一份内容包路由到多 adapter 依次发布，汇总结果
- **定时发布（P2）**：自动化任务到点生成内容包调用本引擎
- **发布历史归档（P2）**：每次发布后 `publish_task.json` + `PublishResult` 归档到 `_workbuddy_runtime/publish_history/YYYY-MM-DD/<task_id>/`

## 7. 文件结构总览

```
~/.workbuddy/skills/自动发布平台引擎/
├── SKILL.md                              # 主入口（工作流总览 + 调用方快速上手）
├── references/
│   ├── PRD.md                            # 产品需求文档（边界/验收）
│   ├── architecture.md                   # 本文件（架构/登录/失败/adapter规范）
│   ├── toutiao_publish_guide.md          # 头条号 adapter 权威 SOP
│   ├── toutiao_article_workflow.md       # 长文章已验证 CDP 细节
│   └── content_schema.md                 # 输入/输出 JSON 规范
├── scripts/
│   ├── validate_payload.py               # 内容包字段校验
│   └── publish_result.py                 # 统一结果格式化
└── assets/examples/
    ├── toutiao_article.json
    ├── toutiao_micro.json
    └── toutiao_video.json
```

> 注：登录态检测逻辑内置于各平台 guide 的 `check_login` 章节 + 驱动脚本，无独立 `check_login.py`；故障排查并入各 guide §故障排查，无独立 `troubleshooting.md`。

## 8. 与现有体系的边界

| 现有能力 | 关系 |
|---------|------|
| web-access skill | 依赖其 CDP 自动就绪机制（含 `--remote-allow-origins=*`），不重复实现 |
| agent-browser skill | 备选页面操作方式，实测直连 CDP 更稳定 |
| 头条副业引擎 | 上游内容生产 Agent |
| OPC 运营规范 | 遵守文件卫生/路径铁律 |
| user memory · CDP 铁律 | 直接复用，不重写登录管理 |
