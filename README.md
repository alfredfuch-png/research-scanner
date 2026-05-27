# 行业及竞品扫描 (Research Scanner)

追踪 AI 垂类模型与 Agent 在**内容文娱、心理情感、金融**等领域的进展，支持手动扫描、历史报告与每 3 天自动邮件提醒。

**本地访问：** http://127.0.0.1:17890

**GitHub：** https://github.com/alfredfuch-png/research-scanner

---

## 功能

- 中英文 Tavily 搜索 + LLM 筛选 5–10 篇文章（Relevant / Others）
- 3–5 条深度分析（高 / 中 / 低）
- 可选模型（默认 DeepSeek 自有 API）
- 历史报告、删除、导出 Markdown / PDF
- 每 3 天上午 11:00 自动扫描 + 163 邮件（含文章链接）
- 开机自启、休眠唤醒后补跑、失败重试与告警邮件

---

## 快速开始

### 1. 安装依赖

```powershell
cd "c:\Users\alfre\.cursor\Research scan"
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env` 并填写：

| 变量 | 说明 |
|------|------|
| `AI_BUILDER_TOKEN` | AI Builders Space API（搜索） |
| `DEEPSEEK_API_KEY` | DeepSeek API（默认分析模型） |
| `SMTP_USER` / `SMTP_PASSWORD` | 163 邮箱与 **SMTP 授权码**（非登录密码） |
| `AUTO_SCAN_EMAIL_TO` | 收件人，默认 `alfredfuch@163.com` |
| `PORT` | 默认 `17890` |

163 邮箱：设置 → POP3/SMTP/IMAP → 开启 **SMTP** → 获取授权码。

### 3. 启动

```powershell
.\run.ps1
```

浏览器打开 http://127.0.0.1:17890

### 4. 开机自启（可选）

```powershell
.\install-autostart.ps1
```

---

## 扫描规则与关键词

- **扫描规则**：编辑 **`行业及竞品扫描.md`**（筛选标准、报告结构），保存后**重启服务**生效
- **搜索关键词**：编辑 **`keywords.json`** 中的 `base_keywords` 数组，保存后**重启服务**生效

---

## 自动扫描说明

- **每天 11:00**（`Asia/Shanghai`）检查是否满 3 天
- **每小时 :05** 与 **开机时** 检查逾期未跑并补扫（覆盖关机/休眠）
- 失败时最多重试 2 次（间隔约 90s、180s），仍失败则发**告警邮件**
- 需保持本机服务运行（计划任务 `ResearchScan-AutoStart`）

手动测试自动扫描：

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:17890/api/auto-scan/trigger?force=true" -Method POST
```

---

## 导出报告

历史报告详情页可下载 **Markdown** 或 **PDF**（PDF 依赖 Windows 系统中文字体，如微软雅黑）。

API：

- `GET /api/reports/{id}/export/markdown`
- `GET /api/reports/{id}/export/pdf`

---

## 项目结构

```
app.py                 # FastAPI 入口
config.py              # 配置
行业及竞品扫描.md      # 扫描规则说明（LLM 提示依据）
keywords.json          # 可编辑内置关键词
services/
  pipeline.py          # 扫描流水线
  search.py            # Tavily 搜索
  auto_scan.py         # 自动扫描与补跑
  email_notify.py      # 邮件
  export_report.py     # 导出
static/                # 前端
data/reports/          # 本地报告（不提交 git）
```

---

## 安全提示

- `.env` 与 `data/` 已在 `.gitignore` 中，**勿提交密钥与报告**
- 服务仅监听 `127.0.0.1`，不对外网暴露
