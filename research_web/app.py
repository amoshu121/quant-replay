from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .schemas import RunBacktestRequest
from .service import list_run_history, load_run_detail, run_backtest_for_web

BASE_DIR = Path(__file__).resolve().parent


def create_app() -> FastAPI:
    app = FastAPI(
        title="Event-Driven LLM Quant Engine Research Platform",
        version="0.1.0",
    )
    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request) -> HTMLResponse:
        defaults = RunBacktestRequest().model_dump()
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={"defaults": defaults, "history": list_run_history()},
        )

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/history")
    async def history(limit: int = 12) -> dict[str, list[dict]]:
        return {"runs": list_run_history(limit=limit)}

    @app.get("/api/history/{run_id}")
    async def history_detail(run_id: str):
        try:
            return load_run_detail(run_id)
        except FileNotFoundError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.post("/api/run")
    async def run(payload: RunBacktestRequest) -> dict:
        return await run_backtest_for_web(payload)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("research_web.app:app", host="127.0.0.1", port=8000, reload=False)
