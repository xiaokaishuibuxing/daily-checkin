# AGENTS.md

公开仓库：15 个服务的每日签到脚本，GitHub Actions 每天北京时间 10:05 运行（`.github/workflows/checkin.yml`，cron `5 2 * * *` UTC），也可手动 Run workflow。

## 怎么跑 / 怎么测

- 入口只有 `checkin.py`，无第三方依赖：`python checkin.py`（Python 3.12）。
- 令牌从环境变量读；本地不设环境变量跑一遍，各模块应输出 `[skip]` 不报错，这是改完代码的最低验证。
- 日志每行一个模块：`[ok]` 成功/已签、`[skip]` 未配令牌或无可领、`[fail]` 已配但失败。
- 真实验证看 Actions 日志，不要为了测试把真实令牌放进本地文件或命令行历史。

## 凭据红线

- 令牌、Cookie、AK/SK 只进仓库 Settings → Secrets and variables → Actions，绝不写进代码、README、提交信息或聊天。
- 本仓库公开，Actions 日志也公开：日志必须脱敏，接口响应不要原文输出，只输出状态和脱敏摘要。
- 华为 AK/SK 是云账号级密钥，只能用最小权限 IAM 子用户，不要建议用主账号密钥。

## 权限边界

- Muse 的 GitHub App 没有 workflows 权限：改 `.github/workflows/` 下文件推不上去，需 Kevin 在网页端改或走其他已授权路径，不要反复重试推送。
- 普通文件（`checkin.py`、`README.md`、本文件）可正常推送，每次写操作需 Kevin 批准。

## 当前状态（改状态时同步更新 README 模块表）

- Qoder、WorkBuddy 已配令牌并跑通（Qoder 每天 100 Credits）。
- 豆包工作令牌已配，但该账号暂无签到活动，脚本每天自动检查、有活动再领，不要当故障修。
- MiniMax、OfficeAce、可灵为占位待接口确认；Epic 手动领，不要做自动领取。
- 其余模块未配令牌自动跳过；接口多为非公开接口，随时可能失效，改接口前先查公开实测记录，不复制第三方代码。

## 提醒规矩

- 成功不打扰；只有失败时才经 Bark 提醒（`BARK_KEY` Secret，未配则不发）。
- GitHub 定时可能延迟或丢弃；补跑前先确认当天没有成功运行，避免重复签到。
