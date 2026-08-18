# 今日头条长文章发布工作流（v1.0 · 2026-08-13 实战验证）

> **状态**：✅ 已验证可复用（首次真实发布 pgc_id=7673235405323485738，审核中）。
> **用途**：上游 Agent 按此工作流把长文章发布到头条号。配套 `toutiao_publish_guide.md §3`（已验证文章 SOP）。
> **一句话**：base64 HTML 整体粘贴 → 自动上传图片 → 头条自动取首图作封面 → 预览并发布 → 确认发布。

---

## 0. 前置条件（不满足先补齐，再进入 Step 1）

| 项 | 检查 | 不满足处理 |
|---|---|---|
| CDP Chrome 9222 | `curl -s http://127.0.0.1:9222/json/version` | 等 web-access 自动拉起 |
| 登录态 | 访问 `mp.toutiao.com/profile_v4/graphic/profile` 不跳登录页 | 弹真实窗口扫码（login-helper） |
| publish_task.json | 已过 `validate_payload.py` 校验 | 修复内容包 |
| 正文 HTML | 图片已 base64 内联（本地路径浏览器读不到） | 重生成 HTML |

> **合规硬性（8/13 前置备注）**：所有发布内容在提交前必须**找到「引用AI / AI辅助创作」选项并默认选中**。找不到该选项 → 截图 + 报 `ELEMENT_NOT_FOUND`，不硬发。

---

## 1. 输入

```json
// publish_task_article.json（示例）
{
  "task_id": "toutiao-article-20260813-001",
  "platform": "toutiao",
  "content_type": "article",
  "payload": {
    "title": "深夜双响炮，国产开源的门彻底踹开了",
    "content_html": "<h1>...</h1><p>...</p><img src=\"data:image/png;base64,...\">",
    "cover_image": "<LOCAL_D>/.../img/hero.png",
    "tags": ["AI", "大模型", "阿里", "DeepSeek", "开源"],
    "ai_disclosure": true          // ★ AI 引用标注，默认 true
  }
}
```

---

## 2. 执行步骤（已验证 DOM 全链路）

> 环境：headless CDP 9222。全程 `Runtime.evaluate` + `DOM.setFileInputFiles`，不触发系统文件对话框。

### Step A · 导航 + 填标题

```
导航 https://mp.toutiao.com/profile_v4/graphic/publish（等 7s）
标题 = textarea[placeholder*='请输入文章标题']
   → native setter（Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set）
   → dispatchEvent(new InputEvent('input', {bubbles:true, data:title, inputType:'insertText'}))
```

### Step B · 填正文（base64 整体粘贴 → 自动上传）

```
编辑器 = .ProseMirror
   → pm.focus()
   → 清空：document.execCommand('selectAll') + 'delete'
   → DataTransfer 构造：
       dt.setData('text/html', bodyHtml)          // base64 内联的完整 HTML
       dt.setData('text/plain', 去标签文本)
   → pm.dispatchEvent(new ClipboardEvent('paste', {clipboardData:dt, bubbles:true, cancelable:true}))
轮询：img src 从 data: 全部变为 https://（约 3s，最长 60s）→ 上传完成
```

### Step C · 封面（自动生成，无需手动上传 · v1.2 简化）

> **封面自动生成**：粘贴带图片的 HTML 之后，头条自动从首图生成封面，无需手动打开封面区上传——直接跳过此步。

```
粘贴正文（Step B）后，img src 全部由 data: → https:（即头条已上传全部图片）
   → 头条默认取首图作为封面（在预览弹层可见）
   → 无需任何手动操作
   → 若预览弹层封面为空/不对：回到发文设置面板 → 点「更换封面」按钮，按 §附录视频封面处理
```

### Step D · 设 AI 引用标注（★ 默认选中）

```
在发文设置面板找「引用AI / AI辅助创作 / 内容声明」相关选项
   → 若 checkbox 未选中：el.click() 选中
   → 找不到：截图 + 记录 ELEMENT_NOT_FOUND（合规硬性，不硬发）
```

### Step E · 标签（★ 自动从创作灵感匹配）

```
标签来源：头条号首页"创作灵感"模块（路径：mp.toutiao.com → 首页/创作灵感），
  内置多组推荐话题，按内容主题选 1-2 个最匹配的（标签上限 5 个）。
  标签需满足：≥2 字、≤5 个、与文章内容强相关。
  写入 publish_task.json payload.tags（若 engine 未填则 Agent 补）。
```

### Step F · 发布 + 确认

```
点 .publish-btn-last（文案"预览并发布"）→ 预览弹层
   → 弹层底部找「确认发布」按钮 → 点击
轮询：URL 跳转 mp.toutiao.com/profile_v4/graphic/articles = 成功
```

### Step G · 验收（简化 · 8/14 优化）

```
URL 跳转 profile_v4/graphic/articles = 发布成功，立即返回
截图文章列表留痕 → _workbuddy_runtime/publish_shots/YYYY-MM-DD/<task_id>/
不再反复查 tab / 不强制提取 pgc_id（省 ~6min；pgc_id 可从列表"查看"链接 preview?pgc_id=<id> 顺带拿到，非必需）
```

---

## 3. 失败处理速查

| 症状 | 处理 |
|---|---|
| 标题 10s 未出现 | 截图 + `ELEMENT_NOT_FOUND` |
| 正文粘贴后 img 仍 data: | 等 60s；仍不行 → 截图 + `SUBMIT_FAILED`（图过大可压缩后再试） |
| 封面弹层无 file input | 截图 + `ELEMENT_NOT_FOUND`（改版需更新选择器） |
| AI 引用选项找不到 | 截图 + `ELEMENT_NOT_FOUND`（合规硬性，不硬发） |
| 点发布后 30s 未跳转 | 截图 + `SUBMIT_FAILED`（可能弹验证/风控，看截图） |
| 弹层确认按钮文案变化 | 找含「确认」/「发布」的红色按钮兜底 |

---

## 4. 产物（发布结果）

```json
{
  "task_id": "toutiao-article-20260813-001",
  "success": true,
  "platform": "toutiao",
  "content_type": "article",
  "post_id": "7673235405323485738",
  "post_url": "https://www.toutiao.com/article/7673235405323485738/",
  "published_at": "2026-08-13T04:12:00+08:00",
  "screenshot": "<WORKSPACE>/_workbuddy_runtime/publish_success/xxx.png"
}
```

---

## 5. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.2 | 2026-08-14 | **封面流程简化**：删除 setFileInputFiles 手动传封面，改为"粘贴带图片正文后头条自动从首图生成封面"。新增 Step E 标签指引 + 附录视频封面处理 |
| v2.0 | 2026-08-14 | 附录B 微头条入口修正为 `weitoutiao/publish`（与 toutiao_publish_guide.md §3 一致），废弃旧 `wendao/publish` 错误入口 |
| v2.1 | 2026-08-14 | 视频验证通过 + 清理已废弃标注：删 `wendao/publish` 已废弃说明、`§4.5` 失效引用、`setFileInputFiles 手动封面` 旧方法叙述；一句话摘要改自动封面 |
| v1.0 | 2026-08-13 | 实战验证沉淀：base64 粘贴 + 预览并发布 + AI 引用标注默认选中 |

---

## 附录 A · 视频封面处理流程（视频必走 · v1.2 新增）

> **视频**：视频必须单独上传封面（封面不会自动生成），且封面截取有二次确认弹窗。

```
1. 点「上传封面」按钮
2. 在弹窗里选「封面截取」→ 默认第一帧（系统自动）
3. 点「下一步」进入封面编辑页面
4. 在封面编辑页面点「确认」按钮
   → 会再弹出一个小窗口（确认发布）
   → 再点一次「确认」按钮
   → 等几秒（封面处理 + 上传）
   → 页面跳转 = 成功
```

> 注意：Step 4 有**两次确认**（封面编辑 + 最终发布确认），必须等弹出第二个小窗口并再次确认，**不可漏掉任何一次**。

---

## 附录 B · 微头条 HTML 封装（v1.2 新增）

> **目的**：微头条也需要快速发布。封装成 HTML 含配图 base64，Agent 直接复制带图片内容粘贴 → 头条自动上传图片。

### 文件命名

每条微头条独立一个 HTML 文件：
- `微头条1.html` / `微头条2.html` / `微头条3.html`
- 图片：`img/微头条1.png` / `img/微头条2.png` / `img/微头条3.png`

### HTML 模板

```html
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body>
<h2>{标题}</h2>
<p>{正文段落 1}</p>
<p>{正文段落 2}</p>
...
<div><img src="data:image/png;base64,..." style="width:100%;"></div>
</body>
</html>
```

### Agent 发布步骤

```
1. 导航到微头条发布入口：https://mp.toutiao.com/profile_v4/weitoutiao/publish
2. 把 HTML 内容（含文本段 + img）整体 ClipboardEvent paste 进 .ProseMirror
   → 头条自动上传图片并替换为 CDN，不需要单独 setFileInputFiles
3. 话题直接写在文本里用 #xxx# 包裹，头条自动识别为标签；无需单独填
4. AI 引用声明由平台自动追加「本文由 AI 辅助创作」，无需手动勾选
5. 点「发布」
```

---

## 附录 C · 创作灵感标签匹配（v1.2 新增）

> 标签来源：头条号首页"创作灵感"模块（`mp.toutiao.com` → 首页/创作灵感），内置多组推荐话题。

### 常见推荐话题（按主题分类）

**AI 大模型主题**：
- `#大模型为何免费开源#` ← 开源生态类文章首选
- `#AI真正的赢家变了吗#` ← 国产 AI 崛起类文章首选
- `#AI繁荣背后结构性分化加剧#` ← 算力/生态分化类文章
- `#阿里在AI竞争中押注的策略明智吗#` ← 阿里/通义类文章
- `#对于AI威胁人类你担忧吗#` ← AI 治理类文章

### 选标签原则

- 上限 5 个，建议 1-2 个最匹配的
- 与文章核心主题强相关（不强凑数）
- 在"创作灵感"页确认话题存在（避免过时话题）
