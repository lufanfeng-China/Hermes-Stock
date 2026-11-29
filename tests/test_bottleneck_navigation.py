from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "web" / "bottleneck.html"
NAV_PATH = ROOT / "web" / "nav.js"


def test_bottleneck_uses_current_global_navigation_without_legacy_links() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    nav = NAV_PATH.read_text(encoding="utf-8")
    assert '<header class="topbar">' in html
    assert '<div class="topbar-actions" id="global-nav"></div>' in html
    assert '<script src="/nav.js"></script>' in html
    assert html.index('<script src="/nav.js"></script>') < html.index('src="/bottleneck.js')
    for obsolete in ('href="/">RPS', '/stock-realtime-screener.html', 'href="/kanban.html"'):
        assert obsolete not in html
    for label in ('股票分析', '股票筛选', '策略池', '财报分析', '自选股', '概念温度', '瓶颈股发现', '数据更新'):
        assert f"label: '{label}'" in nav


def test_bottleneck_topbar_matches_current_width_and_preserves_workflow_actions() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    assert '.topbar{width:calc(100% - 48px);max-width:1612px;margin-left:auto;margin-right:auto}' in html
    assert '<div class="bottleneck-actions">' in html
    assert 'onclick="toggleHistory()"' in html
    assert 'onclick="startAuto()"' in html
    assert '📋 历史报告' in html
    assert '⚡ 一键全自动' in html
