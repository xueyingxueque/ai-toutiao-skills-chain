# 05 · 高质量视频/图片自动生成管线

> 目标：**无人值守**自动产出高质量视频/图片（核心诉求）。吸收 2026 最佳实践（Wan 官方指南 / 社区实测）。

## 图片高质量
- 基底：Flux-INT4（写实最高画质）/ Illustrious（动漫）/ Qwen-Image（中文文字/海报）。
- 精修：SUPIR / 4x-UltraSharp / UltimateSDUpscale（重绘+放大）。
- 提示词：主体+风格+光影+构图+负面词；Qwen 系描述式长句+文字引号；动漫系 danbooru tag。

## 视频高质量（单镜头）
- 起步小：16-32 帧 / 512²-832×480 / 8-12 fps / 固定 seed 便于对比。
- **Wan2.2：RTX 4070S 12GB → TI2V-5B（Q5 GGUF 或 FP8/Q-quant）+ 文本编码器 offload CPU**；480p 832×480 × 81 帧为质量起点；I2V 用 Q4。
- 提示词结构（80-120 词）：`主体+动作+运镜+光影+风格`（例："close-up of a woman walking neon street, slow dolly in, cinematic teal-orange, 24fps film look"）；负面词列常见瑕疵（flickering / morphing faces / inconsistent lighting / watermark）。
- I2V 提示词只写动作不重述画面；FLF2V 首尾帧做平滑连续变换。

## 长视频：尾帧接首帧链式
- 生成 clip A → 取尾帧 → 作 clip B 的 I2V 输入 → 重复。保视觉连续，长程 coherence 有限；叙事内容建议分镜剪辑（多镜头拼接）。

## 后处理增强链
- 补帧：RIFE 24→60fps（ComfyUI-Frame-Interpolation，~30s/5s clip）。
- 调色：全帧统一 LUT（成片质感）。

### 视频放大四方案选型（2026-08-09 大魔王拍板 · 权威决策）
> 放大不是越贵越好——按**场景**选。四档从「快稳」到「顶配重绘」：

| 方案 | 特点 | 适合场景 | 代价 |
|---|---|---|---|
| **RTX VSR**（RTXVideoSuperResolution） | 速度快、要求低、保真度优先 | 赶时间 / 硬件有限 / 原片保真优先 | 提升幅度小 |
| **SeedVR2**（真超分） | 肉眼可见的细节重塑，色彩光影**电影级提升** | 追求极致画质、不计时间和硬件的**创意短片** | 渲染慢、显存需求高、**动态纹理可能闪烁** |
| **FlashVSR** | **时序一致性更好**、细节增强克制自然、速度比 SeedVR2 快得多 | 动态镜头较多、需要**兼顾效率与画质** | 提升幅度中等 |
| **Wan2.2 重绘**（图生视频重绘放大） | **画质天花板**：人物皮肤/细节全电影级 | 宣传级素材、能接受"改头换面" | 渲染非常慢、显存需求最高、**与原片差异最大** |

**决策口诀**：赶时间保真 → RTX VSR；创意短片要质感 → SeedVR2（注意闪烁）；动态镜头求稳 → FlashVSR；宣传大片可改头换面 → Wan2.2 重绘。

**12GB 显存实操**（实测）：SeedVR2 走 int8（`diffusion_models/seedvr2_7b_int8_convrot` + VAE 复制到 `models/vae/`）+ `batch_size=1` + **eager 无 torch.compile**（Windows `--cuda-malloc` 下 compile 必崩）；单段 512² 约 18min 慢但稳。

## 三档预设（与 04 模板策略呼应）
| 档 | 配置 | 用途 |
|---|---|---|
| preview | 16 帧/低分辨率/无后处理 | 快速验证 |
| balanced | 24-48 帧/标准输出 | 常规出片 |
| final | RIFE 补帧 + Real-ESRGAN 放大 + LUT + 高质量编码 | 成片 |

## 一致性（角色/IP）
- IP-Adapter + ControlNet（角色/构图锁定）；NanoBanana / Flux2Klein 角色一致性。

## 自动出片闭环（方向）
用户一句话/分镜 → 路由选型 → 套三档预设 → 批量生成（串行+显存释放）→ 后处理链 → 拼接+BGM → 质检 → 交付。批量消费 `shots.json`（prompt/neg/motion/frames/w/h/fps），产出多镜头成片。
