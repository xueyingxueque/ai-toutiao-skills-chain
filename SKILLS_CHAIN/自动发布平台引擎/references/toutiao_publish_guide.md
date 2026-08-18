# 头条号发布 SOP · 自动发布平台引擎

> **本文件用途**：头条号 adapter 的**唯一权威**操作规格。包含登录态检测、扫码登录、文章/微头条/视频三种发布的已验证步骤与 DOM 选择器。文章发布的 CDP 命令细节见 `toutiao_article_workflow.md`。
> 标 ✅ = 已真实跑通；标 🚧 = 尚未实测，步骤为推断占位，上线前需联调修订。

## 0. 前置依赖

- CDP Chrome 9222 实例已运行，且**带 `--remote-allow-origins=*` 启动参数**（见 architecture.md §3.2；Chrome 150+ 强制，否则直连被拒）
- 登录态持久化在 `~/.workbuddy/browser-cdp/chrome` profile
- 调用方提供已过 `validate_payload.py` 校验的 `publish_task.json`
- 驱动方式：直连 CDP 9222（推荐，参考 `_workbuddy_runtime/cdp_helper.py`）或 agent-browser CLI
- 截图目录统一：`<WORKSPACE>/_workbuddy_runtime/publish_shots/YYYY-MM-DD/<task_id>/`（见 SKILL.md 铁律 8）

## 0.5 ★ 发布调度铁律（2026-08-15 用户硬规 · 不可违反）

> **绝不一股脑全发**。同一批次多个成品，逐条发布，相邻两条间隔必须满足：

| 内容类型 | 定时发布 | 间隔下限 | 说明 |
|---|---|---|---|
| article（长文章） | ✅ 支持 `scheduled_at` | ≥ 3600s（1h） | 页面点「定时发布」选时间 |
| video（视频） | ✅ 支持 `scheduled_at` | ≥ 3600s（1h） | 页面点「定时发布」选时间 |
| micro（微头条） | ❌ 不支持定时 | ≥ 900s（15min） | 只能即时发，靠间隔避免批量秒发 |

**执行规则**：
1. 一批内容按类型排布顺序：**先长文章/视频（可定时错峰）→ 后微头条（间隔即时发）**
2. article/video 带 `scheduled_at` → 走页面「定时发布」设置；不带 → 即时发布但**发布完成后 sleep 到满足间隔再发下一条**
3. micro 一律即时发，**两条之间 sleep ≥ 900s**（或 `min_gap_seconds`），严禁连点
4. 间隔是**硬闸**：宁可停在这条等时间，也不提前发——批量秒发=风控高危（见 §7 特性表）

## 1. 登录态检测（能力 1）

**目标**：5 秒内判定是否已登录头条号后台。

**步骤**：
1. 访问 `https://mp.toutiao.com/profile_v4/graphic/profile`
2. 等加载（≤5s）
3. 判定：
   - 已登录：URL 仍在 `profile_v4/...`，DOM 含 `.user-info` 或 `.avatar-img`
   - 未登录：URL 跳 `auth/index.html` 或页面含登录表单（`input[name=account]` / `.login-container`）

**返回**：`{ "logged_in": true, "username": "..." }` 或 `{ "logged_in": false, "username": null }`

## 2. 扫码登录（能力 2 + 3）

**目标**：未登录时截二维码 → 展示 → 轮询至登录成功。

**步骤**：
1. 访问 `https://mp.toutiao.com/auth/index.html`
2. 等二维码渲染（检测 `.qrcode-img` / `[class*=qr]`，≤10s）
3. 截图存 `<task_id>/qr_login.png`
4. `present_files` 展示，提示「用手机头条 App → 我的 → 左上角扫一扫」
5. 每 2 秒重跑 §1 检测，最长 120s；成功 → Cookie 写入 profile → 继续；超时 → 返回 `LOGIN_TIMEOUT`

> 登录页改版频繁，选择器失效时优先用 CDP `extract`/截图找含 `qr` 元素更新本文件。

## 3. 文章发布（能力 4 · article）— ✅ 已验证

> 首次真实发布 pgc_id=7673235405323485738。核心：**base64 内联 HTML 整体粘贴 → 头条自动上传全部图片**；封面粘贴后自动取首图。完整 CDP 命令见 `toutiao_article_workflow.md`。

| 步骤 | 操作 | 已验证要点 |
|---|---|---|
| 1 导航 | `https://mp.toutiao.com/profile_v4/graphic/publish` | 等 ≤7s |
| 2 标题 | `textarea[placeholder*='请输入文章标题']` | native setter + InputEvent('input') |
| 3 正文 | **粘贴前先清空草稿**：`Ctrl+A + Delete` 彻底清空 `.ProseMirror`（防旧草稿残留/重复内容/提交冲突）→ base64 内联 HTML → ClipboardEvent('paste', text/html) | 3s 内 `data:` → `https:` 自动上传 |
| 4 封面 | 粘贴带图正文后头条**自动取首图作封面**，无需手动上传 | 封面不对才点「更换封面」 |
| 5 AI 标注 | 发文设置面板找「引用AI/AI辅助创作」→ 未选中则勾选 | 找不到 → 截图 + `ELEMENT_NOT_FOUND` 不硬发 |
| 6 标签 | 从「创作灵感」模块匹配最相关 1-2 个（≤5） | 写入 payload.tags |
| 7 发布 | 点 `.publish-btn-last`（「预览并发布」）→ 预览弹层 → 点「确认发布」 | **★ 带 `scheduled_at` 时：预览弹层里先切「定时发布」选时间再确认**（article 支持定时） |
| 8 验收 | **URL 跳 `profile_v4/graphic/articles` 即成功，立即返回**——不再反复查 tab/找 post_id | 截图文章列表留痕即可（8/14 优化：原验证环节浪费 6min） |

**异常处理**：标题 10s 未出现 / 正文注入失败 / 提交 30s 未跳转 → 截图 + `ELEMENT_NOT_FOUND` 或 `SUBMIT_FAILED`。

## 4. 微头条发布（能力 4 · micro）— ✅ 已验证

> **正确入口 = `https://mp.toutiao.com/profile_v4/weitoutiao/publish`**

**步骤**：
1. 访问 `https://mp.toutiao.com/profile_v4/weitoutiao/publish`
2. **填内容**：把封装好的 HTML（含 base64 图片）整体 ClipboardEvent paste 进 `.ProseMirror` → 图片自动上传 + **`#xxx#` 文本自动识别为话题标签**（无需单独填）
3. **AI 声明**：微头条编辑器无独立「引用AI」checkbox，提交时**自动追加「本文由 AI 辅助创作」声明**，合规满足
4. 点「发布」→ 成功提示 / URL 留在 weitoutiao 页 = 成功

**关键选择器**：编辑区 `.ProseMirror` / `[contenteditable=true]`；发布按钮 `button:has-text("发布")`

**失败降级**：入口空白 2 次 → 报 blocked，改有头窗口或人工 App 发布。

## 5. 视频发布（能力 4 · video）— ✅ 已验证

> 视频封面不会自动生成，须单独处理（详见 workflow 附录A 视频封面处理）。

**步骤**：
1. 访问 `https://mp.toutiao.com/profile_v4/xigua/upload-video`（旧 `video/upload` 无反应，勿用）
2. **上传视频**：`input[type=file][accept*=video]` → CDP `setFileInputFiles`/`Page.setInterceptFileChooser` 喂 `payload.video_path`；轮询进度到 100%（≤ `timeout_seconds`，每 5s 记进度）
3. **填标题**：`input.title` / `input[placeholder*=标题]`，5-30 字
4. **填描述**（可选）：`textarea.description`
5. **封面**（建议提供）：视频封面不自动生成，走「上传封面」→ 截帧 → 二次确认（详见 workflow 附录A 视频封面处理）
6. **标签**（可选）：逐个添加，1-5 个
7. **话题**：填入 `payload.topic`（默认 `#头条视频激励企划#`）；平台无此话题联想 → 截图 + warning 不阻断
8. **AI 标注**：找「引用AI/AI辅助创作」勾选；找不到 → `ELEMENT_NOT_FOUND` 不硬发
9. **发布**：点「发布」→ 提交成功（进入转码/审核队列）即返回。**★ 带 `scheduled_at` 时：发布面板先设「定时发布」时间再提交**（video 支持定时）
10. **返回（不验证 · 8/14 用户二次确认）**：视频发布成功后**不做任何验证**——不获取 URL、不等转码、不提取 post_id。只需**截图发布成功页留痕**，返回 `status: "已提交审核"` 即可。全部验证（URL/转码/post_id）留给用户/后续人工环节，不占用发布 Agent 时间

**特殊处理**：timeout 默认 600s；上传中 60s 无进度更新视为失败；失败清理临时上传状态。

### 5.1 ★ 视频封面上传实战细节（2026-08-16 真实发布实测）

> 引擎 P0 声明视频发布已闭合，但封面环节的真实 DOM 路径在此补全——这是发布成败的唯一硬卡点，缺一不可。

**封面弹窗正确操作链（已实测通过）**：

| 步骤 | 操作 | 踩坑点 |
|---|---|---|
| 1 开弹窗 | JS click `.fake-upload-trigger`（不是 `.xigua-poster-editor`，后者不触发监听） | 用 `.xigua-poster-editor` 点不开弹窗 |
| 2 切本地 | JS click 文本=`本地上传`（LI 标签，class `selected`） | 只切 tab，此时还没激活 file input |
| 3 **激活 input** | **必须用 CDP 真实鼠标点击** `.byte-upload-trigger-picture`（或 `.byte-upload-trigger`） | ⚠️ JS `el.click()` 不触发 hidden file input 的 onChange 监听，图片永远传不上去 |
| 4 注入文件 | `DOM.setFileInputFiles` 到 `input[type=file][accept*=image]`（accept=image/jpg,image/png...） | 点击上传区域后重新 `DOM.querySelector` 取 nodeId（input 可能被动态替换） |
| 5 等图显 | 轮询主预览区出现封面图（body 不再含「点击上传」/「拖入此区域」） | 图片上传有延迟，不要秒点下一步 |
| 6 确认① | 点弹窗右下「确定」(class `btn-l btn-sure ml16`) | 点了会弹出**二次确认**而非直接关闭 |
| 7 确认② | 二次确认框「完成后无法继续编辑，是否确定完成？」→ 点红色「确定」(class `m-button red`) | 不点第二层弹窗关不掉 |
| 8 关弹窗 | 两层确认后弹窗关闭，发布页「上传封面」文案消失 = 封面就绪 | 用 DOM 选择器判弹窗关，勿信 innerText（headless 下 innerText 时序不可靠） |

**发布提交**：CDP 真实点击 `.byte-btn-primary.action-footer-btn.submit`（class 含 `submit`，位置右下）；提交成功 = URL 跳 `profile_v4/xigua/content-manage-v2` 或 body 含「审核中」。

**话题字段限制（实测）**：话题框本质是**单话题**，≤12 字符（如 `DeepSeek`）。把它当多 tag 拼接（如「DeepSeekAI大模型」）会超长 → 表单校验挡发（VALIDATION_ERROR）。不要用 `arco-input-tag-input` 拼多标签，只填一个。

**成功判定铁律（沿用 8/14）**：发布后**不做任何验证**——不获取 URL、不等转码、不提取 post_id，只截图发布成功页留痕，返回 `status: "已提交审核"`。

**CDP 通用注意**：
- Chrome 150+ 直连须带 `--remote-allow-origins=*`，否则 `connect` 被拒
- `Input.enable` 在 Chrome 150+ 报 `-32601`（已被引擎废弃），注释掉仍可正常 `Input.dispatchMouseEvent`
- headless 下状态判断优先用 `document.querySelector` 选择器，慎用 `innerText` 全文匹配（弹窗/异步渲染时不可靠）

## 6. 内容包校验（能力 5）

由 `scripts/validate_payload.py` 统一实现，规则见 `content_schema.md` §6。

头条号特有校验：
- article 的 content_html 禁含 `<script>` / `<iframe>`
- micro 的 text 不能为纯空白
- video 的 video_path 扩展名必须 `.mp4`/`.mov`，缺失 topic 仅 warning

## 7. 头条号平台特性备忘

| 特性 | 说明 |
|------|------|
| 登录方式 | 手机头条 App 扫码 |
| 标题字数 | 5-30 字 |
| 文章正文字数 | 50-65535 字 |
| 封面图 | 建议 1.77:1，最小 480×270，最大 5MB，JPG/PNG |
| 视频大小 | ≤ 4GB，时长 3s-60min，MP4/MOV |
| 标签数量 | 1-5 个 |
| 风控触发 | 频繁删除/重发、同 IP 多账号、内容重复度高 |
| 原创声明 | 需账号开通原创权限，未开通勾选无效 |

## 8. 故障排查

### 8.1 选择器失效
1. CDP 截图当前页 2. `extract` 扫描疑似元素 3. 找到新选择器更新本文件对应行 4. 在今日记忆/工作记忆记录改版日期。
### 8.2 上传卡住
查网络/文件大小/格式 → 截图 → 刷新重试（首期不自动重试，返回失败由调用方决策）。

### 8.3 风控拦截
立即停手 → 截图 → 返回 `SUBMIT_FAILED` + 弹窗文字 → 不绕过，人工评估。

---

> 本 SOP 随平台改版持续更新，每次选择器变化必须同步修订本文件。
