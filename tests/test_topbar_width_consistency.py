from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def test_stock_filter_and_financial_report_topbars_use_page_width_shell() -> None:
    contract = ".topbar{width:calc(100% - 48px);max-width:1612px;margin-left:auto;margin-right:auto}"
    stock_filter = (WEB / "stock-filter.html").read_text(encoding="utf-8")
    financial_report = (WEB / "financial-report.html").read_text(encoding="utf-8")
    assert contract in stock_filter
    assert contract in financial_report
    assert "padding-left:24px;padding-right:24px" not in stock_filter.split(".topbar{", 1)[1].split("}", 1)[0]
    assert "padding-left:24px;padding-right:24px" not in financial_report.split(".topbar{", 1)[1].split("}", 1)[0]


def test_reference_stock_analysis_topbar_remains_inside_1660px_padded_shell() -> None:
    html = (WEB / "stock-analysis.html").read_text(encoding="utf-8")
    css = (WEB / "stock-analysis-preview.css").read_text(encoding="utf-8")
    assert '<main class="app-shell">' in html
    assert '<header class="topbar">' in html
    assert '.preview-page .app-shell { width:100%; max-width:1660px; padding-left:24px; padding-right:24px; }' in css
