"""脉宽控制面：只回 title/summary/lines/table/report 与裁决结构化块，
禁止把原始结构包甩给页面。"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from harness import suite

app = FastAPI(title="脉宽", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 裁决板/旁路灯/验收报告等结构化块是给页面表格与灯控用的可读摘要，
# 不属于“原始结构包”，随 ui_only 一并放行。
_UI_PASSTHROUGH = ("policy", "board", "lights", "acceptance", "wording")


def ui_only(payload: dict) -> dict:
    out: dict[str, Any] = {
        "title": payload.get("title") or "",
        "summary": payload.get("summary") or "",
        "lines": list(payload.get("lines") or []),
    }
    if payload.get("table") is not None:
        out["table"] = payload["table"]
    if payload.get("report"):
        out["report"] = payload["report"]
    if "ok" in payload:
        out["ok"] = bool(payload["ok"])
    for key in _UI_PASSTHROUGH:
        if key in payload:
            out[key] = payload[key]
    return out


class PolicyIn(BaseModel):
    mode: str


@app.get("/api/health")
def health():
    return ui_only(
        {
            "title": "健康",
            "summary": "脉宽控制面可用",
            "lines": ["周期占空观测就绪", "裁决口径与样本板已装载"],
            "ok": True,
        }
    )


@app.get("/api/catalog")
def api_catalog():
    return ui_only(suite.catalog_view())


@app.get("/api/period")
def api_period():
    return ui_only(suite.period_view())


@app.post("/api/duty")
def api_duty():
    return ui_only(suite.run_duty())


@app.get("/api/edges")
def api_edges():
    return ui_only(suite.edges_view())


@app.post("/api/dead")
def api_dead():
    return ui_only(suite.run_dead())


@app.post("/api/mid")
def api_mid():
    return ui_only(suite.run_mid())


@app.post("/api/neighbor")
def api_neighbor():
    return ui_only(suite.neighbor_view())


@app.get("/api/neighbor/lights")
def api_neighbor_lights():
    return ui_only(suite.neighbor_lights_view())


@app.post("/api/batch")
def api_batch():
    return ui_only(suite.batch_view())


@app.post("/api/wave")
def api_wave():
    return ui_only(suite.wave_view())


@app.post("/api/synth")
def api_synth():
    return ui_only(suite.run_synth())


@app.post("/api/suite")
def api_suite():
    return ui_only(suite.run_suite())


@app.get("/api/verdict")
def api_verdict():
    return ui_only(suite.verdict_board_view())


@app.post("/api/verdict/policy")
def api_verdict_policy(body: PolicyIn):
    try:
        return ui_only(suite.set_verdict_policy_view(body.mode))
    except ValueError as exc:
        from fastapi import HTTPException

        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/verdict/acceptance")
def api_verdict_acceptance():
    return ui_only(suite.verdict_acceptance_view())


@app.get("/api/guide")
def api_guide():
    return ui_only(suite.guide_view())
