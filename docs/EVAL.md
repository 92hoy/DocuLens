# DocuLens 요약 엔진 평가 리포트 (`EVAL.md`)

이 문서는 `sample_docs/` 기준 대표 질문 10개로 **추출 요약(`ExtractiveSummarizer`)**과 **로컬 LLM(`OllamaSummarizer`)**을 동일한 검색 결과(`top_k=5`, `alpha=0.55`)에서 비교하기 위한 벤치마크 리포트입니다.

## 1. 측정 결과 요약

| 엔진 | 측정 상태 | 평균 응답 (ms) | P95 응답 (ms) | 유효 인용률 (%) | 폴백 발생률 (%) | 근거 충족 질의율 (%) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `extractive-hybrid-v1` | 실측 완료 (로컬 CPU) | 8.08 | 11.97 | 100.0% | 0.0% | 100.0% |
| `ollama:qwen2.5:3b` | 측정 대기 (로컬 Ollama 실행 필요) | — | — | — | — | — |

> **정직성 원칙**: Ollama 서버와 모델이 없는 원격/CI 환경에서는 LLM 수치를 임의로 추정하거나 목(mock) 수치를 실측치로 기록하지 않습니다. 로컬 PC에서 아래 명령을 실행하면 실제 측정값으로 자동 갱신됩니다.

## 2. 로컬 실측 실행 방법

```bash
ollama pull qwen2.5:3b
.venv/bin/python scripts/eval_summarizers.py --provider both --model qwen2.5:3b --write-md docs/EVAL.md
```

오프라인/CI에서 스크립트 동작만 검증하려면 `--mock` 플래그를 추가하세요.

```bash
.venv/bin/python scripts/eval_summarizers.py --provider both --model qwen2.5:3b --mock
```

## 3. 평가 지표 정의

| 지표 | 정의 |
| :--- | :--- |
| **평균 / P95 응답 (ms)** | 하이브리드 검색 + 요약 + 인용 검증 전체 소요 시간의 평균 및 95백분위수 |
| **유효 인용률 (%)** | 생성된 모든 요약 문장 중 인용 번호가 실제 검색 결과 `rank` 범위 안에 있고 1개 이상 존재하는 비율 |
| **폴백 발생률 (%)** | Ollama 연결 실패·타임아웃·JSON 오류·근거 검증 탈락 등으로 추출 요약으로 자동 전환된 비율 |
| **근거 충족 질의율 (%)** | 응답의 모든 문장이 유효 인용을 갖춘 질의의 비율 |

## 4. 평가 질문셋 (10문항 · `sample_docs/` 기준)

| # | 질문 | 주요 참조 문서 |
| :---: | :--- | :--- |
| 1 | 장애 발생 시 대응 절차는? | `incident_response_playbook.md` |
| 2 | P0 장애 상황실 개설 기준 시간은? | `incident_response_playbook.md` |
| 3 | 신규 입사자 개발 환경 세팅 | `onboarding_guide.md` |
| 4 | 입사 첫 주 필수 보안 설정 항목은? | `onboarding_guide.md` |
| 5 | 배포 전 보안 체크리스트 | `security_deployment_policy.md` |
| 6 | 시크릿 키 관리 및 유출 대응 원칙 | `security_deployment_policy.md` |
| 7 | API rate limit and SLA targets | `platform_sla_handbook.pdf` |
| 8 | Enterprise availability uptime SLA percentage | `platform_sla_handbook.pdf` |
| 9 | 제품 릴리스 명세 주요 일정과 기능 범위 | `product_release_spec.docx` |
| 10 | Q4 월별 매출 및 부서별 운영비 지표 | `q4_service_metrics.xlsx` |
