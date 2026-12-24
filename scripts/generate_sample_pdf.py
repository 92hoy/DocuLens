"""Generate a valid, lightweight 3-page sample PDF 1.4 handbook for DocuLens."""

from pathlib import Path

PAGES = [
    [
        ("Platform SLA Handbook & Operational Targets", 16, True),
        ("Document Version: 2.1 | Audience: Platform & API Engineering", 10, False),
        ("", 8, False),
        ("1. Service Level Agreement (SLA) Targets", 13, True),
        ("DocuLens Platform commits to strict availability and latency targets for all", 10, False),
        ("production API endpoints serving internal knowledge search workflows.", 10, False),
        ("- Monthly Uptime SLA: 99.95% availability (max 21.6 minutes downtime/month).", 10, False),
        ("- Search Latency Target (p50): Under 40 ms for local corpora up to 10,000 chunks.", 10, False),
        ("- Search Latency Target (p95): Under 180 ms including summary generation.", 10, False),
        ("- Document Upload & Indexing: Under 3 seconds per 1 MB PDF or Markdown file.", 10, False),
        ("- Backup Recovery Point Objective (RPO): 15 minutes for SQLite metadata snapshots.", 10, False),
        ("- Recovery Time Objective (RTO): 30 minutes for full service restoration.", 10, False),
        ("", 8, False),
        ("Error Budget Policy", 12, True),
        ("If more than 50 percent of the monthly error budget is consumed in a single week,", 10, False),
        ("non-urgent feature deployments are frozen until reliability tasks are completed.", 10, False),
    ],
    [
        ("2. API Rate Limits & Traffic Protection", 16, True),
        ("Consistent rate limiting prevents cascading failures and protects search latency.", 10, False),
        ("", 8, False),
        ("Tiered Quota Limits", 13, True),
        ("- Standard Internal Client: 120 requests per minute per API consumer.", 10, False),
        ("- Search Endpoint (POST /api/search): 60 requests per minute, burst up to 15.", 10, False),
        ("- Upload Endpoint (POST /api/documents/upload): 15 requests per minute, max 15 MB.", 10, False),
        ("- Stats & Health Endpoints: 300 requests per minute for monitoring probes.", 10, False),
        ("", 8, False),
        ("Throttling Response Headers", 12, True),
        ("When a client exceeds its quota, the gateway returns HTTP 429 Too Many Requests", 10, False),
        ("along with Retry-After, X-RateLimit-Limit, and X-RateLimit-Remaining headers.", 10, False),
        ("Clients should implement exponential backoff with jitter starting at 500 ms.", 10, False),
        ("", 8, False),
        ("Circuit Breaker Thresholds", 12, True),
        ("Downstream optional LLM summarizers time out after 3.0 seconds and fall back", 10, False),
        ("automatically to the local ExtractiveSummarizer so search never fails hard.", 10, False),
    ],
    [
        ("3. Zero-Downtime Rollback & Observability", 16, True),
        ("Safe deployments require fast rollback paths and actionable telemetry.", 10, False),
        ("", 8, False),
        ("Zero-Downtime Rollback Procedure", 13, True),
        ("1. Verify regression via /api/health and error-rate spike alerts (> 1.0% 5xx).", 10, False),
        ("2. Route 100% of ingress traffic back to the previous immutable container tag.", 10, False),
        ("3. Rebuild in-memory BM25 and TF-IDF indexes from the persistent database store.", 10, False),
        ("4. Validate Korean and English golden queries return HTTP 200 with <mark> highlights.", 10, False),
        ("5. Publish rollback confirmation and schedule a blameless postmortem within 48 hours.", 10, False),
        ("", 8, False),
        ("Core Observability Metrics", 12, True),
        ("- http_requests_total partitioned by endpoint, method, and status code.", 10, False),
        ("- doculens_search_latency_ms histogram (p50, p95, p99).", 10, False),
        ("- doculens_indexed_chunks_total gauge updated on every upload and delete.", 10, False),
        ("- Structured JSON logs exclude raw document contents and personal secrets.", 10, False),
    ],
]


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf(output_path: Path) -> None:
    objects: list[bytes] = []

    def add_object(content: bytes) -> int:
        objects.append(content)
        return len(objects)

    # 1: Catalog (placeholder updated later), 2: Pages (placeholder)
    catalog_id = add_object(b"")
    pages_id = add_object(b"")
    font_regular_id = add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []

    for lines in PAGES:
        commands: list[str] = []
        y = 750
        for text, size, is_bold in lines:
            if not text:
                y -= size
                continue
            font_ref = "/F2" if is_bold else "/F1"
            escaped = _escape_pdf_text(text)
            commands.append(f"BT {font_ref} {size} Tf 54 {y} Td ({escaped}) Tj ET")
            y -= size + (9 if is_bold else 6)

        stream_data = "\n".join(commands).encode("latin-1")
        content_obj = (
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream"
        )
        content_id = add_object(content_obj)

        page_obj = (
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(add_object(page_obj))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode(
        "ascii"
    )
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]

    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{idx} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")

    xref_pos = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        output.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "sample_docs" / "platform_sla_handbook.pdf"
    build_pdf(target)
    print(f"Generated {target} ({target.stat().st_size} bytes)")
