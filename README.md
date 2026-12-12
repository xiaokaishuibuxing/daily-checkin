# daily-checkin

每天自动签到领积分（GitHub Actions 云端运行，电脑不用开机）。

## 支持
- WorkBuddy：每日签到 +100 积分
- Qoder CN：每日 100 Credits（需试用/付费资格，10:00 刷新）

## 配置（令牌只放 Secrets，绝不写进代码）
仓库 Settings → Secrets and variables → Actions → New repository secret：
- `WORKBUDDY_TOKEN`：WorkBuddy 登录令牌
- `QODER_TOKEN`：Qoder 登录令牌
- `QODER_CHECKIN_URL`：Qoder 领取接口地址

## 运行
每天北京时间 10:05 自动运行，也可在 Actions 页手动 Run workflow。
