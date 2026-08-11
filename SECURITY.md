# Security Policy

## Supported Version

只支持 `main` 分支的最新版本和最新 GitHub Release。

## Reporting A Vulnerability

请使用本仓库的 GitHub Private Vulnerability Reporting（Security -> Report a
vulnerability），不要在公开 Issue 中披露可利用细节。报告应包含影响版本、复现
步骤、实际影响和建议修复方案。

请不要在报告中附加真实微信读书 Cookie、会话票据、账号信息或未授权的文章
内容。维护者会在 7 天内确认收到，并在验证后协调修复和披露时间。

## Security Boundaries

- 项目不读取、导出或保存浏览器 Cookie。
- 浏览器脚本只允许在 `weread.qq.com` 的已登录页面内运行。
- 正文 URL 限定为 `https://mp.weixin.qq.com/s...`。
- 图片只从受信任的腾讯/微信 HTTPS 域名下载，并通过文件头验证为支持的
  栅格图片格式。
