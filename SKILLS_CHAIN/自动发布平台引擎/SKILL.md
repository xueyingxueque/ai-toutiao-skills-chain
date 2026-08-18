---
name: 自动发布平台引擎
description: 自动发布平台引擎。把上游 Agent 已生产好的内容包自动发布到今日头条/抖音/小红书/音乐人等平台。当用户或上游 Agent 提交 publish_task.json 要求发布到指定平台、触发「自动发布/发布到头条/发布到抖音/批量发布/扫码登录头条号」等场景时使用本技能。复用 CDP Chrome 9222 持久 profile 实现登录态跨会话复用，支持文章/微头条/视频等内容类型，返回结构化发布结果。新增平台只需按 adapter 规范在 references/ 加一份平台发布 SOP。前置 Agent 只需产出内容包 + 一句指令，浏览器操作由本引擎完成。
agent_created: true
disable-model-invocation: false
---

# 自动发布平台引擎

> **本文件用途**：技能主入口。定义边界、给上游 Agent 的调用方式、统一的 5 步发布工作流、不可违反的约束、失败处理。执行细节在 `references/` 对应文件，按需加载（见 §7）。

## 1. 这是什么（定位与边界）

**一句话**：内容工厂的「发布执行器」——输入标准化内容包 `publish_task.json` + 复用已登录的 CDP Chrome 实例，自动完成多平台发布，返回结构化 `PublishResult`。

**首期覆盖**：今日头条（头条号）— 文章 ✅已验证 / 微头条 ✅已验证 / 视频 ✅已验证
**预留扩展**：抖音 / 小红书 / QQ音乐人 / 网易云音乐人 / 汽水音乐人

**不做的事（边界）**：内容生产（上游 Agent 负责）、账号注册/养号（运营线）、发布后数据回流（增长线）、定时排期调度（调用方负责）。

## 2. 调用方快速上手（上游 Agent / 用户必读）

> 你是上游内容生产 Agent（头条副业引擎、音乐副业 Agent、短视频团等）。你**不亲自操作浏览器**，只需产出内容包 + 一句指令，本引擎通过 CDP 自动发布并回传结果。

### 2.1 三步调用

```
① 产出 publish_task.json（符合 references/content_schema.md 规范，字段见 §2.3）
② 派遣发布 Agent：装载本技能 + 指定内容包绝对路径 + 目标平台
③ 回收 PublishResult JSON（success/failure + post_url/错误码/截图）
```

### 2.2 常用功能速查

| 你想干什么 | 怎么发指令 | 引擎做什么 |
|---|---|---|
| 发长文章 | `按 <path>/publish_task_article.json 发布到 toutiao` | 校验 → 登录检测 → base64 粘贴正文 → 自动封面 → **AI标注** → 预览并发布 → 确认 |
| 发微头条 | `按 <path>/publish_task_micro.json 发布到 toutiao` | 校验 → 登录检测 → 粘贴 HTML → **自动 AI 声明** → 发布 |
| 发视频 | `按 <path>/publish_task_video.json 发布到 toutiao` | 校验 → 登录检测 → 上传视频 → 标题/封面 → **AI标注** → 发布 |
| 查登录态 | `检测头条号登录态` | 返回 已登录 / 未登录 |
| 扫码登录 | `需要扫码登录头条号` | 截二维码展示 → 你扫码 → Cookie 持久化 |

> 长文章完整 CDP 步骤见 `references/toutiao_article_workflow.md`（已验证）。

### 2.3 内容包最小模板

```json
// 文章（article）
{
  "task_id": "toutiao-article-20260814-001",
  "platform": "toutiao",
  "content_type": "article",
  "payload": {
    "title": "标题 5-30 字",
    "content_html": "<h2>含 base64 内联图片的完整 HTML</h2><p>正文≥50字</p>",
    "tags": ["AI工具", "独立开发"],
    "ai_disclosure": true
  },
  "options": { "timeout_seconds": 120 }
}

// 微头条（micro）
{
  "task_id": "toutiao-micro-20260814-001",
  "platform": "toutiao",
  "content_type": "micro",
  "payload": {
    "text": "正文 1-2000 字，话题用 #xxx# 写在文本里即可自动识别",
    "topic": "AI资讯"
  },
  "options": { "timeout_seconds": 60 }
}
```

完整字段与校验规则见 `references/content_schema.md`。

### 2.4 ⭐ 合规硬性 · AI 引用标注（全内容默认生效）

> **所有发布内容在提交前，必须找到「引用AI / AI辅助创作」选项并默认选中。**
> 理由：AI 生成/辅助内容按平台规范须标注，漏标有合规风险。
> 执行：提交前检查对应选项，未选中则勾选；**找不到该选项 → 截图 + 报 `ELEMENT_NOT_FOUND`，不硬发**（宁可停发也不漏标）。微头条编辑器无独立 checkbox 时，自动追加「本文由 AI 辅助创作」声明视为满足。

## 3. 标准发布工作流（5 步）

接到发布任务后按顺序执行。每步失败都截图 + 返回结构化结果，不自动重试。

### Step 1 · 内容包校验
读取 `publish_task.json`，调用校验脚本：
```bash
cd ~/.workbuddy/skills/自动发布平台引擎/scripts && python validate_payload.py <publish_task.json>
```
- 通过 → Step 2；失败 → 返回 `PAYLOAD_INVALID`，不进入发布流程。
- 校验规则详 `references/content_schema.md` §6。

### Step 2 · 登录态检测
按目标平台 guide 的「登录态检测」章节访问探测 URL，判定是否已登录（以 toutiao 为例：访问 `profile_v4/graphic/profile`，不跳登录页即已登录）。
- 已登录 → Step 4
- 未登录 → Step 3
- 异常/超时 → 截图 + 返回 `LOGIN_EXPIRED`

### Step 3 · 扫码登录引导（仅未登录时）
> 本技能运行始终有用户在场，故默认自动引导扫码，不卡等。
1. 打开平台登录页，截二维码（保存到 §4 约定的截图目录）
2. `present_files` 展示二维码，提示「用手机对应 App 扫一扫」
3. 每 2 秒轮询登录态，最长 120 秒
4. 成功 → Cookie 写入持久 profile → Step 4；超时 → 返回 `LOGIN_TIMEOUT`，由调用方决策

**重要**：扫码成功后 Cookie 持久化，下次发布免重扫。

### Step 4 · 执行发布
按 `platform + content_type` 走对应 guide 的发布章节（toutiao 见 `references/toutiao_publish_guide.md`）：
- article / micro / video 各有独立流程
- 关键节点截图（受 `options.screenshot_steps` 控制）
- **⭐ AI 引用标注**：见 §2.4，找不到选项即 `ELEMENT_NOT_FOUND` 不硬发
- **⭐ 视频类**：发布成功**不做任何验证**（不取 URL/不等转码/不取 post_id），截图留痕 + 返回 `status: "已提交审核"`（铁律 10）
- 任何步骤失败立即截图 + 返回对应错误码
- **⭐ 防重复提交（铁律 6，8/15 用户铁律）**：同一内容**只能有一次「提交/确认发布」动作**。点击「确认发布」后立即截图 + 返回结果（无论 success），**禁止因验证失败再点第二遍 / 重开编辑页重发**。误判验证失败 → 返回 `VERIFY_UNCERTAIN`（调用方人工核对），不是自动重发

### Step 5 · 返回结构化结果
用 `scripts/publish_result.py` 格式化，输出 `PublishResult`（结构见 `references/content_schema.md` §4）：
```bash
python publish_result.py success --task-id <id> --platform toutiao --content-type article \
  --post-id <id> --post-url <url> --screenshot <path> --output <result.json>
python publish_result.py failure --task-id <id> --platform toutiao --content-type video \
  --code <错误码> --message <描述> --step <步骤> --screenshot <path> --output <result.json>
```

## 4. 关键约束（铁律 · 不可违反）

1. **浏览器零下载**：复用本机 CDP Chrome 9222 实例，禁止下载/安装任何新浏览器
2. **启动前提**：9222 的 headless Chrome 必须带 `--remote-allow-origins=*` 才能被本机脚本直连（Chrome 150+ 强制）；web-access 拉起的实例已含此参数，手动重启务必带上
3. **路径铁律**：一律盘符绝对路径（`C:/...`、`<LOCAL_D>/...`），禁止 leading-slash 写法
4. **文件卫生**：临时文件统一出口 `<WORKSPACE>/_workbuddy_runtime/`，用后清理
5. **登录态不外传**：Cookie/profile 只存本机，禁止写入日志/截图/返回结果
6. **不自动重试 + 禁止重复提交（8/15 用户铁律，强化）**：发布流程**每步失败只截图 + 返回结构化结果**，不自动重试；**任一内容一旦完成一次「提交/确认发布」动作（无论结果 success 与否、验证是否通过），绝对禁止第二次提交同一内容**——`success=false` 大多是验证逻辑误判（URL 未跳转/找不到成功标记），不代表未发布，擅自重发 = 头条号出现重复文章 = 降权/风控风险。`success=false` 时只截图留痕返回结果，由调用方人工核对头条号后台是否已存在，**绝不自动补发**（首期 + 8/15 用户二次确认）
7. **不跳过校验**：任何发布前必须跑 `validate_payload.py`（铁律 1）
8. **失败必有截图**：所有失败步骤截图保存到 `<WORKSPACE>/_workbuddy_runtime/publish_shots/YYYY-MM-DD/<task_id>/`，并在结果 JSON 引用绝对路径
9. **AI 引用标注默认选中**（见 §2.4，合规硬性）
10. **视频发布不验证（8/14 用户二次确认）**：视频发布成功后**不做任何验证**——不获取 URL、不等转码、不提取 post_id。提交成功（进转码/审核队列）即返回，只截图留痕 + 返回 `status: "已提交审核"`。验证留给用户/后续人工，不占用发布 Agent 时间

### 截图目录统一约定（铁律 8）
```
<WORKSPACE>/_workbuddy_runtime/publish_shots/YYYY-MM-DD/<task_id>/
  qr_login.png        # 登录二维码
  <step>.png          # 各步骤/失败截图，如 title.png / submit.png / err_submit.png
  success.png         # 成功页
```

## 5. 失败处理

错误码与处理策略（详 `references/architecture.md` §5）。常见错误：

| 错误码 | 含义 | 调用方建议 |
|--------|------|-----------|
| VERIFY_UNCERTAIN | 提交动作已点击但结果无法确认（URL 未跳转等） | **人工核对头条号后台是否已存在，绝不自动补发**（8/15 用户铁律） |
| PAYLOAD_INVALID | 内容包校验失败 | 修复内容包后重试 |
| LOGIN_EXPIRED | 登录态失效/异常 | 触发扫码登录后重试 |
| LOGIN_TIMEOUT | 扫码超时 | 提醒用户重新扫码 |
| ELEMENT_NOT_FOUND | 页面元素/AI标注项未找到 | 可能平台改版，更新选择器或停发 |
| SUBMIT_FAILED | 提交失败/风控弹窗 | 看截图判断 |
| TASK_TIMEOUT | 整体超时 | 检查文件大小/网络 |
| UNKNOWN_ERROR | 未知异常 | 看截图与堆栈，人工介入 |

## 6. 平台支持矩阵与扩展

| platform | 平台名 | content_type | 状态 | 详细 SOP |
|----------|--------|--------------|------|---------|
| toutiao | 今日头条（头条号） | article ✅ / micro ✅ / video ✅ | ✅ P0（文章+微头条+视频已跑通） | references/toutiao_publish_guide.md · toutiao_article_workflow.md |
| douyin | 抖音 | video / article | 🚧 P1 | 待新增 |
| xiaohongshu | 小红书 | image_text / video | 🚧 P1 | 待新增 |
| qqmusic / netease / qishui | 音乐人平台 | single / album | 🚧 P2 | 待新增 |

**新增平台 adapter**（详 `references/architecture.md` §2.2，不动主流程）：
1. `references/<platform>_publish_guide.md` 按「登录态检测 / 扫码 / 发布 / 校验」章节填写
2. `references/content_schema.md` §2 矩阵加行 + §3 加 schema 段
3. 本文件 §6 矩阵加一行
4. `assets/examples/<platform>_<content_type>.json` 示例
5. `scripts/validate_payload.py` 的 `VALIDATORS` 注册校验函数
6. 手动跑通验证 5 个能力

## 7. 配套文件索引（按需加载）

| 文件 | 用途 | 何时加载 |
|------|------|---------|
| references/PRD.md | 产品边界与验收标准 | 回顾产品范围/验收时 |
| references/architecture.md | 架构、登录方案、失败机制、adapter 规范 | 了解架构/扩展新平台/排错时 |
| references/content_schema.md | 输入/输出 JSON 规范与校验规则 | 构造或校验内容包时 |
| references/toutiao_publish_guide.md | 头条号 adapter 权威 SOP（文章/微头条/视频） | 执行头条号发布时（必读） |
| references/toutiao_article_workflow.md | 长文章已验证 CDP 全链路细节 | 发头条文章、需 CDP 命令细节时 |
| scripts/validate_payload.py | 内容包校验（Step 1 必跑） | 发布前 |
| scripts/publish_result.py | 结果格式化（Step 5 必用） | 发布后 |
| assets/examples/*.json | 内容包示例 | 需要参考格式时 |

## 8. 与现有体系的关系

| 现有能力 | 关系 |
|---------|------|
| web-access skill | 依赖其 CDP 自动就绪机制（含 `--remote-allow-origins=*`），不重复实现 |
| agent-browser skill | 备选页面操作方式；实测直连 CDP 9222 更稳定，二者皆可 |
| 头条副业引擎 | 上游内容生产 Agent，调用本引擎发布 |
| OPC 运营规范 | 遵守文件卫生/路径铁律 |
| user memory · CDP 铁律 | 直接复用，不重写登录管理 |

---

**维护规则**：每次平台改版导致选择器失效，必须同步修订对应平台 guide；每次新增平台按 §6 流程操作；PRD/架构调整在对应 references 留痕。

## 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v2.4 | 2026-08-15 | **发布调度铁律（用户：每天0点自动生成，发布不要一股脑全发）**。① content_schema：顶层新增 `scheduled_at`（仅 article/video 支持，micro 禁止）+ `options.min_gap_seconds` 间隔下限；article/video/micro 三处 schema 同步；② toutiao_publish_guide：新增 §0.5「发布调度铁律」——article/video 支持定时发布（间隔≥1h）、micro 不支持定时只能即时发（间隔≥15min）、先长文/视频错峰后微头条间隔发、间隔是硬闸宁可等待不秒发；③ 文章步骤7/视频步骤9 补定时发布操作提示。配套：AI今日头条副业引擎 v6.4 同步调度模板。 |
| v2.3 | 2026-08-15 | **防重复提交铁律（用户：#23 后长文章重复发布，确立「发布后无论成不成功都不发第二遍」）**。定位：技能铁律 6 原「不自动重试」被发布 Agent 违反——`success=false` 但已 CLICKED:确认发布，Agent 仍跑了 4 轮（article→fix→retry→v2/v3）重发，重复文章风险。硬化：①铁律 6 升级为「不自动重试 + 禁止重复提交」——任一内容仅允许一次提交/确认动作，`success=false` 多为验证误判，禁止二次提交；②Step 4 加「防重复提交」节点——确认发布后立即截图返回，不因验证失败重开重发；③错误码表新增 `VERIFY_UNCERTAIN`——提交已点但结果不确定，调用方人工核对后台，绝不自动补发 |
| v2.2 | 2026-08-14 | **视频发布不取 URL 固化**（用户确认）：铁律新增第 10 条 + Step 4 说明 + guide 视频章节改「返回 post_id + status，不获取/不验证 post_url（审核期取不到）」+ content_schema PublishResult 标注视频 post_url 恒 null |
| v2.1 | 2026-08-14 | **视频发布验证通过 + 清理已废弃标注**：①视频全流程翻为 ✅已验证（SKILL §1/§6、PRD F06/验收、guide §5、content_schema §2/§3.1.3 一致）；②删除 `wendao/publish` 已废弃说明、`§4.5` 失效交叉引用、`setFileInputFiles 手动封面` 旧方法叙述等历史补丁；③workflow 一句话摘要改自动封面 |
| v1.2 | 2026-08-14 | 配套真实发布（长文章+3微头条）：微头条入口修正为 `weitoutiao/publish`、封面自动生成、标签从创作灵感匹配 |
| v1.1 | 2026-08-13 | 新增长文章已验证工作流 + 调用方快速上手章节 + AI 引用标注合规硬性 |
