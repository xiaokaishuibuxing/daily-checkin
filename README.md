# daily-checkin

每天自动签到领积分（GitHub Actions 云端运行，电脑不用开机）。
共 15 个模块：原 13 个 + 可灵 Kling + 即梦/Seedance。

**重要**：这些都是各客户端的非公开接口（官方未发布签到 API），来自公开开源项目的实测记录，随时可能改版失效；**目前没有任何一个用真实账号验证过**，配好令牌后看 Actions 日志逐个确认。令牌只放仓库 Secrets，绝不写进代码、绝不发聊天。没配 Secret 的模块自动跳过，不报错。

状态说明：`待令牌验证`=接口已写、等配令牌实测；`占位待接口确认`=接口不确定，只留可配置 URL+令牌；`云端不适合`=需手动/本地。

## 模块一览

| 软件 | 签到内容 | 需要的 Secret | 令牌怎么拿 | 云端 | 状态 |
|---|---|---|---|---|---|
| WorkBuddy | 每日约 100 积分 | `WORKBUDDY_TOKEN`（可选 `WORKBUDDY_BASE`） | Mac 桌面版 `~/Library/Application Support/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` 里的 accessToken（新版可能加密） | 可 | 待令牌验证 |
| Qoder | 每日 100 Credits（10:00 刷新，试用/付费可领） | `QODER_TOKEN` | 桌面端登录态 access token；或官网个人访问令牌换取（待验证） | 可 | 待令牌验证 |
| Trae | 免费 100/付费 200 积分 | `TRAE_TOKEN` + `TRAE_DEVICE_ID` | 桌面端 storage.json 登录态（加密信封）+ 设备号；按设备计名额 | 可（设备绑定） | 待令牌验证 |
| 华为 CodeArts 码道 | 每日 50–150 积分（以套餐为准） | `CODEARTS_AK` + `CODEARTS_SK`（可选 `CODEARTS_SECURITY_TOKEN`/`CODEARTS_PATH_PREFIX`） | 华为云控制台→我的凭证→访问密钥。**云账号级密钥，建议最小权限 IAM 用户** | 可（最稳） | 待令牌验证 |
| WPS 灵犀 | 100 智点/天，连签第 7 天起 200 | `WPS_LINGXI_COOKIE` | 客户端 Cookies 库取 `wps_sid`（macOS `~/Library/Application Support/WPS 灵犀/Cookies`） | 可 | 待令牌验证 |
| 百度 DuMate | 每日积分（活动口径不一） | `DUMATE_COOKIE` | 浏览器登录 console.bce.baidu.com 后复制含 `bce-sessionid`+`bce-user-info` 的 Cookie | 可 | 待令牌验证 |
| 星火 AStudio | 每日登录积分 100/200/400 | `ASTUDIO_CREDENTIALS`（格式 `accountId,token,ssoSessionId`） | `~/.acode/acode/userdata/astron-session.json` 三个字段 | 可 | 待令牌验证 |
| 豆包工作 | 每日签到积分（活动制，约 200/天，以活动页为准） | `DOUBAO_COOKIE` | 网页版 doubao.com 登录后，开发者工具 Network 复制完整 Cookie（须含 `sessionid` 或 `sessionid_ss`）。先读活动状态、已签不重复领、领取后回读确认；个别账号需官方活动页 SDK 参数时日志会提示需在豆包电脑版手点一次 | 可（海外 IP 风控未知） | 已实现安全流程，待令牌验证 |
| 天翼 TeleAgent | 每日约 100 积分 | `TELEAGENT_OPERATION_TOKEN` | 浏览器登录后复制 `operationToken` Cookie，约 7 天过期需更新 | 勉强（每周换令牌） | 待令牌验证 |
| 商汤小浣熊 | 每日 300 积分（标准模型） | `XIAOHUANXIONG_TOKEN` | 浏览器登录 xiaohuanxiong.com 复制 `xhx_token`。2026-12-09 起领取需客户端验证，心跳可能不够 | 不确定 | 待令牌验证 |
| 即梦/Seedance | 即梦每日赠送积分（当天清零，Seedance 本身无签到） | `JIMENG_SESSIONID` | Chrome 登录 jimeng.jianying.com，开发者工具 Application→Cookies 复制 `sessionid`。裸调可能被签名/风控拦；积分当天不用就没了 | 不稳定 | 待令牌验证 |
| MiniMax Code | 七天一轮共 4000 积分 | `MINIMAX_TOKEN` + `MINIMAX_CHECKIN_URL` | `~/.minimax/auth/.../auth.json`；接口需客户端签名盐、refresh 一次性轮换，未复现 | 不适合 | 占位待接口确认 |
| OfficeAce | 每日签到积分（数额不一） | `OFFICEACE_TOKEN` + `OFFICEACE_CHECKIN_URL` | 华为云 OAuth 临时凭据，一次性 refresh 轮换，云端无状态易失效 | 不适合 | 占位待接口确认 |
| Epic 免费游戏 | 每周免费游戏（非签到积分） | 无（可选 `EPIC_TOKEN`+`EPIC_CHECKIN_URL`） | 自动领取需浏览器自动化+过验证码，有封号风险 | 不适合，手动领 | 云端不适合 |
| 可灵 Kling | 每日首次登录赠灵感值（当天过期） | 无（可选 `KLING_COOKIE`+`KLING_CHECKIN_URL`） | 未找到公开领取接口，官方 API 账本与灵感值不互通 | 无接口 | 占位待接口确认 |

## 配置

仓库 Settings → Secrets and variables → Actions → New repository secret，按上表逐个添加。
只配你真正在用的软件即可，其余自动跳过。Cookie/令牌过期后重新复制更新 Secret。

## 运行

每天北京时间 10:05 自动运行（Qoder 10:00 刷新之后），也可在 Actions 页手动 Run workflow。
日志每行一个模块：`[ok]` 成功/已签，`[skip]` 未配令牌或无可领，`[fail]` 已配但失败（需看日志处理）。

## 说明

- 接口信息参考公开项目（如 Daily-Auto、dsh-checkin-all）的实测记录，代码为独立实现，未复制第三方代码。
- 自动化调用非公开接口可能违反各平台条款，有账号风控风险，自行评估。
- 本仓库公开，Secrets 加密存储不在代码中；华为 AK/SK 等高权限密钥请用最小权限账号。
