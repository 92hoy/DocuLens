#!/usr/bin/env python3
"""Evaluate DocuLens summarizers (`extractive` vs `ollama`) over sample_docs/.

Examples:
    # Real local benchmark comparing extractive vs Ollama (requires running Ollama):
    .venv/bin/python scripts/eval_summarizers.py --provider both --model qwen2.5:3b --write-md docs/EVAL.md

    # Measure extractive baseline only (no Ollama required):
    .venv/bin/python scripts/eval_summarizers.py --provider extractive

    # Dry-run full comparison pipeline with deterministic mock HTTP responses (CI / offline):
    .venv/bin/python scripts/eval_summarizers.py --provider both --mock
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
import tempfile
import time

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.config import settings
from app.db.database import Base
from app.services.ollama_summarizer import OllamaSummarizer
from app.services.search_engine import HybridSearchEngine
from app.services.seeder import seed_sample_documents
from app.services.summarizer import BaseSummarizer, ExtractiveSummarizer

EVAL_QUESTIONS: list[tuple[str, str]] = [
    ("장애 발생 시 대응 절차는?", "incident_response_playbook.md"),
    ("P0 장애 상황실 개설 기준 시간은?", "incident_response_playbook.md"),
    ("신규 입사자 개발 환경 세팅", "onboarding_guide.md"),
    ("입사 첫 주 필수 보안 설정 항목은?", "onboarding_guide.md"),
    ("배포 전 보안 체크리스트", "security_deployment_policy.md"),
    ("시크릿 키 관리 및 유출 대응 원칙", "security_deployment_policy.md"),
    ("API rate limit and SLA targets", "platform_sla_handbook.pdf"),
    ("Enterprise availability uptime SLA percentage", "platform_sla_handbook.pdf"),
    ("제품 릴리스 명세 주요 일정과 기능 범위", "product_release_spec.docx"),
    ("Q4 월별 매출 및 부서별 운영비 지표", "q4_service_metrics.xlsx"),
]


@dataclass(slots=True)
class ProviderMetrics:
    name: str
    queries: int
    mean_ms: float
    p95_ms: float
    valid_citation_rate: float
    fallback_rate: float
    grounded_query_rate: float
    note: str = ""


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((p / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def _make_mock_ollama_client(model: str) -> httpx.Client:
    """Deterministic mock transport for offline pipeline verification only."""
    counter = {"n": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        counter["n"] += 1
        # Simulate one bad citation payload to exercise fallback accounting.
        if counter["n"] == 9:
            payload = {"grounded": True, "sentences": [{"text": "미검증 답변", "citations": [99]}]}
        else:
            payload = {
                "grounded": True,
                "sentences": [
                    {"text": "문서 근거에 기반한 요약 문장입니다.", "citations": [1]},
                ],
            }
        return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

    return httpx.Client(transport=httpx.MockTransport(handler))


def _evaluate_provider(
    engine: HybridSearchEngine,
    session_factory,
    summarizer: BaseSummarizer,
    label: str,
    note: str = "",
) -> ProviderMetrics:
    engine.set_summarizer(summarizer)
    latencies: list[float] = []
    total_sentences = 0
    valid_sentences = 0
    fallbacks = 0
    grounded_queries = 0

    db = session_factory()
    try:
        for query, _ in EVAL_QUESTIONS:
            t0 = time.perf_counter()
            resp = engine.search(
                db=db,
                query=query,
                top_k=5,
                alpha=settings.DEFAULT_ALPHA,
                use_feedback_rerank=False,
                log_search=False,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(elapsed_ms)

            valid_ranks = {item.rank for item in resp.results}
            summary = resp.summary
            if summary.engine.startswith("extractive-fallback("):
                fallbacks += 1

            sents = summary.sentences or []
            if sents and all(
                bool(s.citations) and all(c in valid_ranks for c in s.citations) for s in sents
            ):
                grounded_queries += 1

            for s in sents:
                total_sentences += 1
                if s.citations and all(c in valid_ranks for c in s.citations):
                    valid_sentences += 1
    finally:
        db.close()

    n = len(EVAL_QUESTIONS)
    return ProviderMetrics(
        name=label,
        queries=n,
        mean_ms=round(sum(latencies) / n, 2),
        p95_ms=round(_percentile(latencies, 95), 2),
        valid_citation_rate=round((valid_sentences / total_sentences * 100.0) if total_sentences else 0.0, 1),
        fallback_rate=round((fallbacks / n) * 100.0, 1),
        grounded_query_rate=round((grounded_queries / n) * 100.0, 1),
        note=note,
    )


def _format_markdown(results: list[ProviderMetrics], include_template: bool, model: str) -> str:
    lines = [
        "# DocuLens 요약 엔진 평가 리포트 (`EVAL.md`)",
        "",
        "이 문서는 `sample_docs/` 기준 대표 질문 10개로 **추출 요약(`ExtractiveSummarizer`)**과 **로컬 LLM(`OllamaSummarizer`)**을 동일한 검색 결과(`top_k=5`, `alpha=0.55`)에서 비교하기 위한 벤치마크 리포트입니다.",
        "",
        "## 1. 측정 결과 요약",
        "",
        "| 엔진 | 측정 상태 | 평균 응답 (ms) | P95 응답 (ms) | 유효 인용률 (%) | 폴백 발생률 (%) | 근거 충족 질의율 (%) |",
        "| :--- | :---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in results:
        status = r.note or "실측 완료"
        lines.append(
            f"| `{r.name}` | {status} | {r.mean_ms:.2f} | {r.p95_ms:.2f} | "
            f"{r.valid_citation_rate:.1f}% | {r.fallback_rate:.1f}% | {r.grounded_query_rate:.1f}% |"
        )
    if include_template:
        lines.append(
            f"| `ollama:{model}` | 측정 대기 (로컬 Ollama 실행 필요) | — | — | — | — | — |"
        )

    lines.extend(
        [
            "",
            "> **정직성 원칙**: Ollama 서버와 모델이 없는 원격/CI 환경에서는 LLM 수치를 임의로 추정하거나 목(mock) 수치를 실측치로 기록하지 않습니다. 로컬 PC에서 아래 명령을 실행하면 실제 측정값으로 자동 갱신됩니다.",
            "",
            "## 2. 로컬 실측 실행 방법",
            "",
            "```bash",
            f"ollama pull {model}",
            f".venv/bin/python scripts/eval_summarizers.py --provider both --model {model} --write-md docs/EVAL.md",
            "```",
            "",
            "오프라인/CI에서 스크립트 동작만 검증하려면 `--mock` 플래그를 추가하세요.",
            "",
            "```bash",
            f".venv/bin/python scripts/eval_summarizers.py --provider both --model {model} --mock",
            "```",
            "",
            "## 3. 평가 지표 정의",
            "",
            "| 지표 | 정의 |",
            "| :--- | :--- |",
            "| **평균 / P95 응답 (ms)** | 하이브리드 검색 + 요약 + 인용 검증 전체 소요 시간의 평균 및 95백분위수 |",
            "| **유효 인용률 (%)** | 생성된 모든 요약 문장 중 인용 번호가 실제 검색 결과 `rank` 범위 안에 있고 1개 이상 존재하는 비율 |",
            "| **폴백 발생률 (%)** | Ollama 연결 실패·타임아웃·JSON 오류·근거 검증 탈락 등으로 추출 요약으로 자동 전환된 비율 |",
            "| **근거 충족 질의율 (%)** | 응답의 모든 문장이 유효 인용을 갖춘 질의의 비율 |",
            "",
            "## 4. 평가 질문셋 (10문항 · `sample_docs/` 기준)",
            "",
            "| # | 질문 | 주요 참조 문서 |",
            "| :---: | :--- | :--- |",
        ]
    )
    for idx, (query, doc_name) in enumerate(EVAL_QUESTIONS, start=1):
        lines.append(f"| {idx} | {query} | `{doc_name}` |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare extractive vs Ollama summarizers.")
    parser.add_argument(
        "--provider",
        choices=["extractive", "ollama", "both"],
        default="both",
        help="Which summarizer(s) to evaluate.",
    )
    parser.add_argument("--model", default=settings.OLLAMA_MODEL, help="Ollama model name.")
    parser.add_argument("--base-url", default=settings.OLLAMA_BASE_URL, help="Ollama base URL.")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use deterministic mock HTTP responses for offline/CI script verification.",
    )
    parser.add_argument(
        "--write-md",
        default=None,
        help="Optional output path to write the Markdown benchmark report.",
    )
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "eval.db"
        sql_engine = create_engine(
            f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(bind=sql_engine)
        session_factory = sessionmaker(autocommit=False, autoflush=False, bind=sql_engine)

        db = session_factory()
        try:
            seed_sample_documents(
                db=db,
                sample_dir=settings.sample_docs_path,
                chunk_size=settings.CHUNK_SIZE,
                chunk_overlap=settings.CHUNK_OVERLAP,
            )
            search_idx = HybridSearchEngine()
            search_idx.rebuild_from_db(db)
        finally:
            db.close()

        results: list[ProviderMetrics] = []
        if args.provider in {"extractive", "both"}:
            results.append(
                _evaluate_provider(
                    search_idx,
                    session_factory,
                    ExtractiveSummarizer(),
                    label="extractive-hybrid-v1",
                    note="실측 완료 (로컬 CPU)",
                )
            )

        if args.provider in {"ollama", "both"}:
            mock_client = _make_mock_ollama_client(args.model) if args.mock else None
            ollama = OllamaSummarizer(
                base_url=args.base_url,
                model=args.model,
                timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
                max_hits=settings.LLM_MAX_HITS,
                max_context_chars=settings.LLM_MAX_CONTEXT_CHARS,
                client=mock_client,
            )
            results.append(
                _evaluate_provider(
                    search_idx,
                    session_factory,
                    ollama,
                    label=f"ollama:{args.model}",
                    note="모의 응답 검증 (--mock)" if args.mock else "실측 완료 (로컬 Ollama)",
                )
            )

        sql_engine.dispose()

    markdown = _format_markdown(
        results=results,
        include_template=(args.provider == "extractive"),
        model=args.model,
    )
    print(markdown)

    if args.write_md:
        out_path = Path(args.write_md)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(markdown, encoding="utf-8")
        print(f"\nSaved report to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
