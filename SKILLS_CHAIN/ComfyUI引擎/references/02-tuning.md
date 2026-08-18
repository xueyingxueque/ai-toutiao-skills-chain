# 02 · 调优引擎（一等公民）

> 目标：让 ComfyUI 在本机 RTX 4070S 12GB 上**自动变快变稳**，经验沉淀成机器可读 `tuning_profile.json`。

## 0 · 启动铁律（最高优先级 · 大魔王 2026-08-09 纠正）
> **启动 ComfyUI 必须走本机调优启动脚本，禁止手动拼 `main.py` 参数！**
- 正确入口：`D:\AITools\comfy-agent\launch_comfyui.ps1`（桌面「ComfyUI 生视频 (MiniMax-H3)」/「ComfyUI 生图 (Qwen-Image)」/「ComfyUI 开关」快捷方式本质就是它）。
- **统一档（v3.4 起不再区分视频/图片，一套参数跑所有模型）**：`-Profile` 参数仅作日志标识，不再影响启动参数。
- 脚本职责：停旧实例 → 用 `.venv\Scripts\python.exe`（torch cu130 环境）→ 拼**统一**调优参数 → `UseShellExecute=True` 完全独立后台进程（关窗口不杀进程）→ 自动开浏览器。
- **为什么不能手动拼**：① 手动 `python main.py` 易走错解释器（uv shim），进程不独立、关窗口会被连带杀；② `> log 2>&1` 重定向会触发 tqdm stderr `OSError [Errno 22]` 已知坑（见 `ComfyUI_调优档案.md` 6.3）；③ 漏掉脚本的自动停旧 + 健康检查。
- 引擎内 `scripts/comfy.py health` 只做健康检查；**真正启动一律委托 `launch_comfyui.ps1`**。

## 三层调优体系
### A. 启动档（统一档 · 不分视频/图片）
> **2026-08-10 大魔王明确：调优不再区分视频/图片档，一律统一参数。**

本机**唯一启动参数**（生图 + 视频通用 · 2026-08-10 黑图真凶锁定后定稿）：
```
--use-pytorch-cross-attention --cache-lru 1 --reserve-vram 1
```
| 项 | 值 | 理由 |
|---|---|---|
| `--use-pytorch-cross-attention` | **必开（定稿）** | ⚠️ **黑图真凶实证(2026-08-10)**：`--use-sage-attention` 在 Qwen-Image/AuraFlow 生图上输出纯黑图(mean=0.0/std=0.0/100%黑)；切回 pytorch SDPA 即正常(mean=68.2/std=55.8)。统一参数一律 pytorch-cross-attention，sage 仅 H3 视频场景单独考虑 |
| 智能显存 | 保持默认开（不主动 `--disable-smart-memory`） | 12GB 卡不轻易强制卸载到 RAM |
| `--reserve-vram 1` | 留 1GB 给系统 | 桌面/系统余量 |
| `--cache-lru 1` | KV 缓存 | 加速复用 |
| async weight offloading | **保持默认开（不显式 `--disable-async-offload`）** | v0.31.0 新增默认；对 Flux 大模型安全兜底。关掉 H3 更快但 Flux 有 OOM 风险，**不轻易关** |

> ⚠️ ~~`--use-sage-attention`~~ **已从统一启动档移除**：Sage Attention 对本机 Qwen-Image/AuraFlow 生图输出纯黑图，黑图根因复盘见下方。

> ⚠️ **黑图根因复盘（2026-08-10，三轮实验锁定真凶）**：
> - **真凶 = `--use-sage-attention` 对 Qwen-Image/AuraFlow 生图输出纯黑图**（同工作流 303-2512，sage 下 PNG mean=0.0/std=0.0/100%黑像素）。社区早有同警告：qumge 启动旗标库「Sage gives black output on some models」+ SECourses Patreon「Sage Attention may reduce quality or cause black output on some models rarely」。
> - **对照实验**：同样 303-2512 + 同 prompt，切到 `--use-pytorch-cross-attention` 后立即正常（PNG mean=68.2/std=55.8，输出完整亚洲女性肖像，135ms 肉眼确认）。
> - **排除项**：`--disable-smart-memory` **不是真凶**（去掉它单独验证仍黑）；ComfyUI 升级 v0.31.0 master **不是真凶**（pytorch-cross-attention 下不黑）。
> - **教训**：① 启动参数用**最高质量注意力** pytorch-cross-attention 兜底生图；② Sage Attention 仅 H3 视频场景单独考虑（且本机 H3 视频 sage 下也未观测到黑图，但 pytorch-cross 下 H3 会更慢 ~40%，需权衡）；③ 蒸馏来源：qumge.com/en/skills/artokun/comfyui-mcp/comfyui-launch-flags（June 2026 验证 cli_args.py）+ SECourses Patreon + DeepWiki + ComfyUI LTS。

**OOM 降级链**：normalvram → reserve-vram → lowvram → novram（逐级降，命中即停并记 profile）。

### B. 量化加载库（2026 矩阵，按模型+显存自动选最优 loader）
- GGUF（svdq-int4 / Q-series）/ int8_convrot（cu130 硬件反量化）/ NVFP4 AWQ（省 ~10GB，NVIDIA 受益，**待实测**）/ fp8_scaled / svdq-int4。
- 本机已验证：Flux-INT4（Nunchaku，12-15s）；Wan2.2 I2V 用 **Q4**（9GB）非 FP8（13.3GB）。
- **GGUF↔int8 量化互换免下载**：同模型有另一种量化版时换 Load Diffusion Model 加载器即可跑（如 qwen-image-2512-Q6_K.gguf ↔ int8-ConvRot.safetensors）。

### C. 注意力 / 加速栈
- SageAttention（auto→Flash→SDPA，KJNodes 节点级）、TeaCache（Wan 提速 1.5-2x 几乎无损）、torch.compile、async offload（2026 新，NVIDIA 视频受益最大，**待验证**）。
- 可叠加：Sage + TeaCache + torch.compile 实测 Wan 81 帧 ~5:30。

### D. 版本红利（ComfyUI v0.31.0+/master 对本机 H3 的直接利好 · 2026-08-10 升级）
- **int8_convrot VAE for MiniMax-H3**（#15334）：H3 音频 VAE 支持 int8_convrot 量化（省显存；当前 308/305 仍用 fp32 音频 VAE，可后续尝鲜）。
- **Fix MiniMax H3 audio corruption with EasyCache**（#15390）：开 EasyCache 加速**不再损坏 H3 音频**——H3 可安全用 EasyCache 提速。
- **Optimize MiniMax-H3 VAE**（#15446，master 滚动版）：H3 VAE 解码优化，出片更快。
- **res_multistep 跳过无效噪波**（#15339）：采样提速。
- **更多采样器 + 音频采样器修复**（#15243）：H3 可选 `er_sde` / `sa_solver` 等 sampler（turbo LoRA 推荐）。
- **结论**：升 v0.31.0+/master 后 H3 出片更快更稳，EasyCache 提速对 H3 安全可用。

## 自动调优闭环
1. 监控真实指标：耗时 / 显存峰值 / 输出质量（人工或视觉抽检）。
2. OOM → 自动降级（降档 / 换量化 / 降分辨率）+ 记 profile。
3. 慢 → 自动试加速栈（TeaCache → Sage → compile），命中即沉淀基线。
4. 基线回写 `tuning_profile.json`，下次同模型直接套用。

## tuning_profile.json 结构
```json
{
  "model": "wan2.2_i2v",
  "profile": {"startup": "video", "quant": "q4", "accel": ["teacache"]},
  "baseline": {"elapsed_s": 250, "vram_peak_gb": 11.7, "frames": 17, "res": "832x480"},
  "history": [{"ts": "...", "action": "degrade_to_lowvram", "reason": "OOM"}],
  "notes": "待实测 async offload"
}
```

## 本机已验证基线（入库）
- Qwen-Image 生图 ~36s；MiniMax-H3 ~4.9s/it（RTX 4070S）。
- 视频默认基线：17 帧 / 832×480 / Q4（实测入库 tuning_profile.json，非硬性铁律）；OOM 走降级链而非固定约束。

## 诚实边界
- async offload / NVFP4 未实测 → 标「待验证」；「质量自动评估」初版以耗时/显存为主指标，需人工或后续视觉模型抽检。
