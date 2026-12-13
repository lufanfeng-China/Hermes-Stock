import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ACTIVE_UTF8_FILES = (
    ROOT / "app" / "handler.py",
    ROOT / "scripts" / "build_good_stock_undervaluation_current.py",
)


def test_active_json_text_reads_specify_utf8() -> None:
    missing: list[str] = []
    for path in ACTIVE_UTF8_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Attribute) or node.func.attr != "read_text":
                continue
            has_encoding = any(keyword.arg == "encoding" for keyword in node.keywords)
            if not has_encoding:
                missing.append(f"{path.relative_to(ROOT)}:{node.lineno}")

    assert missing == [], f"active JSON reads rely on the Windows locale: {missing}"
