from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def test_requested_pages_match_stock_filter_1660px_width_contract() -> None:
    analysis_css = (WEB / "stock-analysis-preview.css").read_text(encoding="utf-8")
    strategy_html = (WEB / "strategy-pool.html").read_text(encoding="utf-8")
    watchlist_html = (WEB / "watchlist.html").read_text(encoding="utf-8")
    concept_html = (WEB / "concept-temperature.html").read_text(encoding="utf-8")

    shell_contract = "width:100%; max-width:1660px; padding-left:24px; padding-right:24px;"
    assert f".preview-page .app-shell {{ {shell_contract} }}" in analysis_css
    assert f".app-shell{{{shell_contract}}}" in strategy_html
    assert f".app-shell{{{shell_contract}}}" in watchlist_html
    assert ".strategy-pool-page{max-width:1740px;margin:0 auto;padding:18px 0 28px}" in strategy_html
    assert "main{max-width:1660px;margin:0 auto;padding:24px 24px 96px}" in concept_html


def test_stock_filter_reference_width_remains_1660px_with_24px_padding() -> None:
    stock_filter_html = (WEB / "stock-filter.html").read_text(encoding="utf-8")
    assert ".stock-filter-page { max-width:1660px; margin:0 auto; padding:24px; }" in stock_filter_html
