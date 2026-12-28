from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api import documents, feedback, folders, search
from app.core.config import settings
from app.db.database import SessionLocal, init_db
from app.services.search_engine import search_engine
from app.services.seeder import seed_sample_documents
from app.services.summarizer import build_summarizer

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    init_db()
    search_engine.set_summarizer(build_summarizer(settings))
    db = SessionLocal()
    try:
        if settings.AUTO_SEED_SAMPLE_DOCS:
            seed_sample_documents(
                db=db,
                sample_dir=settings.sample_docs_path,
                chunk_size=settings.CHUNK_SIZE,
                chunk_overlap=settings.CHUNK_OVERLAP,
            )
        search_engine.rebuild_from_db(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    version=settings.APP_VERSION,
    description=(
        "외부 API 키 없이 100% 로컬에서 동작하는 문서(PDF·DOCX·XLSX·Markdown·TXT) 지식 검색 & "
        "출처 하이라이트 엔진입니다. BM25 + TF-IDF char_wb 하이브리드 스코어링, "
        "엑셀 지표 분석, 별점 피드백 학습형 리랭킹, 안전한 로컬 폴더 증분 동기화를 제공합니다."
    ),
    lifespan=lifespan,
    # The bundled docs pages load assets from a CDN; `/docs` below serves local copies instead.
    docs_url=None,
    redoc_url=None,
    openapi_tags=[
        {"name": "Search", "description": "하이브리드 검색 및 근거 요약 API"},
        {"name": "Documents", "description": "문서 업로드·조회·청크·엑셀 분석·삭제 API"},
        {"name": "Folders", "description": "로컬 폴더 재귀 스캔 및 증분 동기화 API"},
        {"name": "Feedback", "description": "별점(1~5점) 피드백 학습형 리랭킹 API"},
        {"name": "System", "description": "통계, 검색 히스토리, 헬스 체크 API"},
    ],
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app.include_router(documents.router)
app.include_router(search.router)
app.include_router(feedback.router)
app.include_router(folders.router)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@app.middleware("http")
async def block_cross_site_writes(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Reject state-changing requests that another website sends through the user's browser.

    Browsers attach `Origin` to such requests. Clients without it (curl, scripts) are not affected.
    """
    origin = request.headers.get("origin")
    if request.method not in _SAFE_METHODS and origin is not None:
        same_origin = urlsplit(origin).netloc.lower() == request.headers.get("host", "").lower()
        if not same_origin and origin.rstrip("/").lower() not in settings.allowed_origin_set:
            return JSONResponse(
                status_code=403,
                content={"detail": "다른 사이트에서 보낸 요청이라 차단했습니다."},
            )
    return await call_next(request)


@app.exception_handler(Exception)
async def unexpected_error(_: Request, __: Exception) -> JSONResponse:
    """Return JSON so the UI can show a readable message; the traceback is still logged."""
    return JSONResponse(
        status_code=500,
        content={"detail": "서버에서 예상하지 못한 오류가 발생했습니다. 실행 창의 로그를 확인해 주세요."},
    )


@app.get("/docs", include_in_schema=False)
def swagger_docs() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url=app.openapi_url or "/openapi.json",
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/static/vendor/swagger-ui-bundle.js",
        swagger_css_url="/static/vendor/swagger-ui.css",
        swagger_favicon_url="data:,",
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": settings.APP_NAME,
            "default_top_k": settings.DEFAULT_TOP_K,
            "default_alpha": settings.DEFAULT_ALPHA,
        },
    )
