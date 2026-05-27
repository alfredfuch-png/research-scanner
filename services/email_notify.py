import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from config import (
    APP_BASE_URL,
    AUTO_SCAN_EMAIL_TO,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USER,
)


def _importance_label(value: str) -> str:
    return value or "中"


def build_report_email(report: dict[str, Any]) -> tuple[str, str, str]:
    """Return (subject, plain_text, html)."""
    created = (report.get("created_at") or "")[:10]
    articles = report.get("phase1", {}).get("articles", [])
    analyses = report.get("phase2", {}).get("analyses", [])
    report_id = report.get("id", "")
    local_url = f"{APP_BASE_URL.rstrip('/')}/?report={report_id}"

    subject = f"【行业及竞品扫描】自动报告 {created}"

    lines = [
        "行业及竞品扫描 · 自动报告",
        f"生成时间：{report.get('created_at', '')}",
        f"本地查看：{local_url}",
        "",
        f"=== 信息扫描（{len(articles)} 条）===",
    ]
    for i, art in enumerate(articles, 1):
        lines.append(f"{i}. [{art.get('category', 'Others')}] {art.get('title', '')}")
        lines.append(f"   {art.get('url', '')}")
        if art.get("summary"):
            lines.append(f"   {art.get('summary', '')[:200]}")
        lines.append("")

    lines.append(f"=== 深入分析（{len(analyses)} 条）===")
    for i, item in enumerate(analyses, 1):
        lines.append(f"{i}. [重要程度·{_importance_label(item.get('importance'))}]")
        lines.append(f"   {item.get('analysis', '')}")
        if item.get("explanation"):
            lines.append(f"   解释：{item.get('explanation', '')}")
        lines.append("")

    plain = "\n".join(lines)

    article_html = "".join(
        f'<li style="margin-bottom:12px;">'
        f'<span style="color:#64748b;">[{art.get("category", "Others")}]</span> '
        f'<a href="{art.get("url", "#")}">{art.get("title", "（无标题）")}</a>'
        f'<div style="color:#475569;font-size:13px;margin-top:4px;">{art.get("summary", "")}</div>'
        f"</li>"
        for art in articles
    ) or "<li>暂无文章</li>"

    analysis_html = "".join(
        f'<li style="margin-bottom:12px;">'
        f'<strong>[{_importance_label(item.get("importance"))}]</strong> '
        f'{item.get("analysis", "")}'
        f'<div style="color:#64748b;font-size:13px;margin-top:4px;">解释：{item.get("explanation", "")}</div>'
        f"</li>"
        for item in analyses
    ) or "<li>暂无分析</li>"

    html = f"""<!DOCTYPE html>
<html><body style="font-family:Segoe UI,PingFang SC,sans-serif;color:#1e293b;max-width:720px;">
  <h2 style="color:#1d4ed8;">行业及竞品扫描 · 自动报告</h2>
  <p>生成时间：{report.get("created_at", "")}</p>
  <p><a href="{local_url}">在本地打开完整报告</a>（需本机服务运行中）</p>
  <h3>信息扫描（{len(articles)} 条）</h3>
  <ul>{article_html}</ul>
  <h3>深入分析（{len(analyses)} 条）</h3>
  <ul>{analysis_html}</ul>
</body></html>"""

    return subject, plain, html


def send_report_email(report: dict[str, Any]) -> None:
    if not SMTP_USER or not SMTP_PASSWORD:
        raise ValueError("未配置 SMTP_USER / SMTP_PASSWORD，无法发送邮件")
    if not AUTO_SCAN_EMAIL_TO:
        raise ValueError("未配置 AUTO_SCAN_EMAIL_TO")

    subject, plain, html = build_report_email(report)
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = AUTO_SCAN_EMAIL_TO
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, [AUTO_SCAN_EMAIL_TO], msg.as_string())


def send_failure_alert_email(error_message: str, *, attempt: int | None = None) -> None:
    """Send alert when auto scan fails after all retries."""
    if not SMTP_USER or not SMTP_PASSWORD or not AUTO_SCAN_EMAIL_TO:
        return

    subject = "【行业及竞品扫描】自动扫描失败告警"
    attempt_line = f"尝试次数：{attempt}\n" if attempt else ""
    plain = (
        "行业及竞品扫描自动任务执行失败。\n\n"
        f"{attempt_line}"
        f"错误信息：\n{error_message}\n\n"
        f"请检查本机服务、API 密钥与网络后，访问 {APP_BASE_URL} 手动扫描。"
    )
    html = (
        f"<p>行业及竞品扫描<strong>自动任务失败</strong>。</p>"
        f"<pre style='background:#f1f5f9;padding:12px;'>{error_message}</pre>"
        f"<p><a href='{APP_BASE_URL}'>打开本地控制台</a></p>"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = AUTO_SCAN_EMAIL_TO
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, [AUTO_SCAN_EMAIL_TO], msg.as_string())
