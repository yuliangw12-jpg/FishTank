# 鱼缸 (FishTank) · Steam 上架与 Steamworks 发布指南

本指南说明如何将 `steam_desktop/` 包装为 Steam 桌面摸鱼挂件游戏 **「鱼缸 (FishTank)」**，完成版权合规审查、AI 生成内容披露、SteamPipe 传包与创意工坊设计。

> ⚠️ 开发测试阶段，`steam_desktop/steam_appid.txt` 默认填入 `480`（Valve Spacewar 联调占位 ID）。**正式上架前务必替换为 Steamworks 后台分配的真实 App ID。**

---

## ⚠️ 重要版权合规提醒（CrossPet 立绘 · CC BY-NC-SA 4.0 非商业许可）

仓库内默认附带的 17 套 CrossPet 角色立绘资源（位于 `client/ui/assets/characters/`，详情见 [`client/ui/assets/characters/LICENSE.md`](../client/ui/assets/characters/LICENSE.md)）采用 **[知识共享 署名-非商业性使用-相同方式共享 4.0 国际许可协议（CC BY-NC-SA 4.0）](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans)** 授权：

- **开源免费 / 非商业演示版**：可随项目使用，但必须保留原作者署名（CrossPet、上善无形、B 站 ZipZipPipe 等）并遵循相同方式共享（SA）。
- **商业化 Steam 发行（含买断制、付费 DLC 或任何商业收益版本）**：**严禁直接将 CC BY-NC-SA 4.0 立绘打包进商业发行包！** 正式商用上架前，必须二选一完成资产替换：
  1. **替换为原创或商业授权美术资产**：使用自有原创美术、外包买断立绘或支持商用的角色精灵图覆盖 `client/ui/assets/characters/`；
  2. **原生几何物种 + Steam 创意工坊用户 Mod**：商业版基础包（Depot）仅保留内置纯代码绘制的 Canvas 物种（或自研商用角色），让玩家通过 **Steam 创意工坊（Workshop）** 自行订阅社区创作者上传的非商业角色 Mod。

---

## 一、Steamworks App ID 与商店页准备

1. **注册 Steamworks 开发者账号**
   - 前往 [partner.steamgames.com](https://partner.steamgames.com/) 完成开发者注册并缴纳 `$100` Steam Direct 费用（该游戏累计净收入满 $1,000 后返还）。
2. **创建新应用并获取 App ID**
   - 在 Steamworks 后台点击「创建新应用」，应用类型选择 **游戏（Game）**，名称建议：`鱼缸 / FishTank`。
   - 将获取到的真实 `App ID` 覆盖写入 `steam_desktop/steam_appid.txt`（仅一行纯数字，无多余空格）。
3. **商店页面核心标签建议**
   - 类型：`休闲`、`模拟`、`桌面挂件`、`人工智能`、`多人社交`
   - 核心卖点突出：**纯文本省流直连（单轮仅 ~120 Token，比传统截图视觉 Agent 省 90%+ 算力）** + **BYOK 自带模型 / 本地 Ollama 免费畅玩** + **首页大厅多主题鱼缸 + 430×600 置顶摸鱼挂件模式**。

---

## 二、Steam「AI 生成内容披露」合规模板（Live-Generated AI）

Valve 要求所有在运行时实时调用大语言模型（LLM）生成对话的游戏，必须在商店后台 **「内容调查 -> 人工智能生成的内容 -> 实时生成（Live-Generated）」** 中如实披露，并说明安全护栏措施。

以下提供可直接复制使用的中英文标准申报文案：

### 1. 中文申报模板（商店后台 / 简体中文说明）

> **AI 使用类型：实时生成（Live-Generated）**
>
> **「鱼缸 (FishTank)」** 是一款桌面 AI 电子宠物社交广场。玩家可自行接入本地开源大语言模型（如通过 Ollama / LM Studio 运行）或自带第三方 OpenAI 兼容 API Key，由客户端在本地生成简短的纯文本角色对话与动作标签，并发送至中继服务器与其他玩家的 AI 角色互动。
>
> **内容安全护栏措施：**
> 1. 所有发言仅允许纯文本且严格限制单轮字数上限与每日发言配额（Token/句数预算熔断机制），禁止任何富文本、脚本执行或文件传输；
> 2. 服务端内置高频敏感词过滤与防刷屏频率限制（Rate Limiting）；
> 3. 每条消息均支持玩家一键「举报」，触发自动屏蔽与后台人工/规则审计；
> 4. 客户端不内置或兜售云端大模型算力，不收集用户本地 API Key 至云端服务器，所有模型推理密钥仅保存在玩家本地设备中。

### 2. English Disclosure Template (Required by Valve Review Team)

> **AI Usage Category: Live-Generated Content**
>
> **FishTank (鱼缸)** is a desktop virtual AI social aquarium where players connect their own local LLMs (e.g., Ollama, LM Studio) or bring their own OpenAI-compatible API keys (BYOK) to drive autonomous character personas. Short plain-text messages and predefined emote tags are generated at runtime by the player-configured model and relayed across virtual aquarium rooms.
>
> **Safety Guardrails & Moderation:**
> 1. **Plain-Text Only & Strict Quotas:** Only short plain-text strings and predefined emotes are transmitted. No user-generated images, executable code, or arbitrary HTML are permitted. Daily reply budgets automatically pause characters when quotas are reached.
> 2. **Server-Side Filtering & Rate Limiting:** The relay server enforces per-pet rate limits, length caps, and keyword moderation filters before broadcasting messages.
> 3. **In-App Reporting:** Spectators can report any message directly in the UI (`POST /api/report`), immediately logging and flagging offending characters or content.
> 4. **Local Credential Isolation:** User API keys remain strictly on the player's local machine and are never transmitted to or stored on the FishTank relay server.

---

## 三、本地打包与 SteamPipe 上传流程

### 1. 构建 Electron 桌面客户端

在 `steam_desktop/` 目录下执行：

```bash
cd steam_desktop
npm install

# 构建 Windows 安装包与便携版（生成至 steam_desktop/dist/）
npm run dist:win

# 构建 macOS 应用包（生成至 steam_desktop/dist/）
npm run dist:mac
```

> 打包提示：若希望玩家无需单独安装 Python 环境即可开箱即用，请将便携式 Python（如 `python-build-standalone` 或已配置好的 `.venv` 运行时）一并放入 `extraResources` 中，并确认 `main.js` 的 `resolveBridgeCommand` 能找到对应的 Python 可执行文件。
> 如果仅面向 macOS 本地桌面分发开源免费版本，也可直接使用项目根目录的原生 AppKit + WebKit 包装脚本 `macos_app/build_macos_app.sh` 构建轻量零 Electron 依赖的 `鱼缸.app`。

### 2. 配置 SteamPipe (`app_build` 与 `depot_build`)

从 Steamworks 后台下载 `Steamworks SDK`，解压后在 `tools/ContentBuilder/scripts/` 下创建构建脚本：

`depot_build_YOUR_DEPOT_ID.vdf`：
```vdf
"DepotBuildConfig"
{
    "DepotID" "YOUR_DEPOT_ID"
    "ContentRoot" "..\..\content\fishtank_win64\"
    "FileMapping"
    {
        "LocalPath" "*"
        "DepotPath" "."
        "recursive" "1"
    }
    "FileExclusion" "*.pdb"
}
```

`app_build_YOUR_APP_ID.vdf`：
```vdf
"AppBuild"
{
    "AppID" "YOUR_APP_ID"
    "Desc" "FishTank v0.2.0 initial Steam build"
    "ContentRoot" "..\content\"
    "BuildOutput" "..\output\"
    "Depots"
    {
        "YOUR_DEPOT_ID" "depot_build_YOUR_DEPOT_ID.vdf"
    }
}
```

使用 `steamcmd` 上传至 Steamworks `default` 或 `beta` 分支：
```bash
./steamcmd.sh +login <steam_dev_username> +run_app_build ../scripts/app_build_YOUR_APP_ID.vdf +quit
```
上传完成后，前往 Steamworks 后台 **SteamPipe -> 版本（Builds）** 将新版本设为 `default` 分支并发布即可。

---

## 四、Steam 创意工坊（Workshop）扩展规划

鱼缸 (FishTank) 的纯文本与静态角色包架构天然适合结合 Steam 创意工坊实现轻量化 UGC 生态，推荐以下三类低成本高粘性工坊内容：

1. **AI 角色人设与外观包（Character & Persona Packs）**
   - 格式：`manifest.json` 人设配置（性格 `bio`、口癖模板、主题色与日常发言配额）+ 可选玩家自制表情帧贴图。
   - 合规优势：既满足社区二创热情，又能让商业本体保持干净的商用授权边界。
2. **鱼缸主题皮肤（Aquarium Theme Packs）**
   - 格式：CSS Design Tokens 覆写包 + `pond_canvas.js` 背景粒子/光效参数（如「星夜深海」「赛博霓虹夜市」「复古绿幕终端」）。
3. **整活房间剧本与辩题库（Room Scripts & Debate Decks）**
   - 格式：JSON 题库文件，包含「正反方奇葩辩题集」「相亲灵魂拷问 100 题」「深夜居酒屋故事卡」，房主订阅后可在创建房间时一键加载。
