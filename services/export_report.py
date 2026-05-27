from pathlib import Path
from typing import Any

from config import APP_BASE_URL

_WIN_FONTS = [
    Path(r"C:\Windows\Fonts\msyh.ttc"),
    Path(r"C:\Windows\Fonts\msyhbd.ttc"),
    Path(r"C:\Windows\Fonts\simhei.ttf"),
]


def report_to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# 行业及竞品扫描报告",
        "",
        f"- 生成时间：{report.get('created_at', '')}",
        f"- 模型：{report.get('model', '')}",
        f"- 来源：{report.get('meta', {}).get('source', 'manual')}",
        f"- 本地查看：{APP_BASE_URL.rstrip('/')}/?report={report.get('id', '')}",
        "",
        "## 第一部分 · 信息扫描",
        "",
    ]
    articles = report.get("phase1", {}).get("articles", [])
    if not articles:
        lines.append("（无）")
    for i, art in enumerate(articles, 1):
        lines.extend(
            [
                f"### {i}. {art.get('title', '（无标题）')}",
                "",
                f"- 分类：{art.get('category', 'Others')}",
                f"- 链接：{art.get('url', '')}",
                f"- 关键词：{art.get('source_keyword', '')}",
                f"- 语言：{art.get('language', '')}",
                "",
                art.get("summary", ""),
                "",
            ]
        )

    lines.extend(["## 第二部分 · 深入分析", ""])
    analyses = report.get("phase2", {}).get("analyses", [])
    if not analyses:
        lines.append("（无）")
    for i, item in enumerate(analyses, 1):
        lines.extend(
            [
                f"### {i}. 重要程度：{item.get('importance', '中')}",
                "",
                item.get("analysis", ""),
                "",
                f"**解释：** {item.get('explanation', '')}",
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _find_cjk_font() -> Path | None:
    for path in _WIN_FONTS:
        if path.exists():
            return path
    return None


def report_to_pdf(report: dict[str, Any]) -> bytes:
    font_path = _find_cjk_font()
    if not font_path:
        raise ValueError(
            "未找到系统中文字体，无法生成 PDF。请使用 Markdown 导出"
        )

    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.add_font("cjk", "", str(font_path))
    pdf.set_font("cjk", size=11)

    def writeln(text: str, h: float = 7) -> None:
        pdf.multi_cell(0, h, text or "")
        pdf.ln(1)

    writeln("行业及竞品扫描报告", h=9)
    writeln(f"生成时间：{report.get('created_at', '')}")
    writeln(f"模型：{report.get('model', '')}")
    writeln("")

    writeln("【信息扫描】", h=8)
    for i, art in enumerate(report.get("phase1", {}).get("articles", []), 1):
        writeln(f"{i}. [{art.get('category', '')}] {art.get('title', '')}")
        url = art.get("url", "")
        if url:
            writeln(url)
        summary = art.get("summary", "")
        if summary:
            writeln(summary[:500])
        writeln("")

    writeln("【深入分析】", h=8)
    for i, item in enumerate(report.get("phase2", {}).get("analyses", []), 1):
        writeln(f"{i}. [{item.get('importance', '中')}]")
        writeln(item.get("analysis", ""))
        exp = item.get("explanation", "")
        if exp:
            writeln(f"解释：{exp}")
        writeln("")

    out = pdf.output()
    return out if isinstance(out, bytes) else out.encode("latin-1")
