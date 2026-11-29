from __future__ import annotations

import io
import json
from http import HTTPStatus
from pathlib import Path

import app.handler as handler
from app.strategy_pool import StrategyPoolStore


def make_target(path: str, body: dict | None = None):
    target = object.__new__(handler.StockDashboardHandler)
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b""
    target.path = path
    target.headers = {"Content-Length": str(len(raw)), "Content-Type": "application/json"}
    target.rfile = io.BytesIO(raw)
    target.responses = []
    target.respond_json = lambda status, payload: target.responses.append((status, payload))
    target.send_error = lambda status: target.responses.append((status, None))
    return target


def valid_plan() -> dict:
    return {
        "name": "代码升序强势股",
        "scope": {"stock_scope": "all", "industry_l2_codes": [], "concept_codes": []},
        "steps": [{"id": "s1", "name": "MRS", "conditions": [
            {"field": "mrs_score", "operator": "range", "min": 70, "max": None}
        ]}],
    }


def test_strategy_pool_get_routes_return_capabilities_and_plans(tmp_path: Path, monkeypatch) -> None:
    store = StrategyPoolStore(tmp_path / "plans.json")
    monkeypatch.setattr(handler, "strategy_pool_store", lambda: store)

    capabilities = make_target("/api/strategy-pool/capabilities")
    capabilities.do_GET()
    plans = make_target("/api/strategy-pool/plans")
    plans.do_GET()

    assert capabilities.responses[-1][0] == HTTPStatus.OK
    assert capabilities.responses[-1][1]["schema_version"] == "strategy-pool-capabilities-v1"
    assert plans.responses[-1] == (HTTPStatus.OK, {
        "schema_version": "strategy-pool-plans-v1", "updated_at": None, "plans": []
    })


def test_strategy_pool_post_save_and_delete_use_json_store(tmp_path: Path, monkeypatch) -> None:
    store = StrategyPoolStore(tmp_path / "plans.json")
    monkeypatch.setattr(handler, "strategy_pool_store", lambda: store)
    save = make_target("/api/strategy-pool/plans/save", valid_plan())

    save.do_POST()

    assert save.responses[-1][0] == HTTPStatus.CREATED
    created = save.responses[-1][1]["plan"]
    delete = make_target("/api/strategy-pool/plans/delete", {"id": created["id"]})
    delete.do_POST()
    assert delete.responses[-1][0] == HTTPStatus.OK
    assert delete.responses[-1][1]["deleted"]["id"] == created["id"]
    assert store.list_plans()["plans"] == []
