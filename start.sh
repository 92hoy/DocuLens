#!/usr/bin/env bash
set -euo pipefail

# Move to the repository root so double-clicking or calling from any folder works.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

HOST="127.0.0.1"
PORT="8000"
URL="http://${HOST}:${PORT}"
VENV_DIR=".venv"
STAMP_FILE="${VENV_DIR}/.requirements.sha256"

echo ""
echo "=============================================="
echo "  DocuLens 원클릭 실행을 시작합니다"
echo "=============================================="
echo ""

# 1. Check Python 3 installation
if ! command -v python3 >/dev/null 2>&1; then
  echo "[안내] Python 3가 설치되어 있지 않습니다."
  echo "  아래 공식 페이지에서 Python 3.11 이상을 설치한 뒤 다시 실행해 주세요."
  echo "  https://www.python.org/downloads/"
  exit 1
fi
echo "[1/4] Python 확인 완료: $(python3 --version)"

# 2. Create virtual environment if missing
if [ ! -x "${VENV_DIR}/bin/python" ]; then
  echo "[2/4] 전용 실행 환경(.venv)을 처음 만드는 중입니다..."
  python3 -m venv "$VENV_DIR"
else
  echo "[2/4] 기존 실행 환경(.venv)을 사용합니다."
fi

# 3. Install or update dependencies when requirements.txt changes
REQ_HASH="$("${VENV_DIR}/bin/python" -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest())")"
PREV_HASH=""
if [ -f "$STAMP_FILE" ]; then
  PREV_HASH="$(cat "$STAMP_FILE")"
fi

if [ "$REQ_HASH" != "$PREV_HASH" ] || [ ! -x "${VENV_DIR}/bin/uvicorn" ]; then
  echo "[3/4] 필요한 프로그램을 설치하고 있습니다 (최초 1회 약 1분 소요)..."
  "${VENV_DIR}/bin/python" -m pip install --upgrade pip -q
  "${VENV_DIR}/bin/pip" install -r requirements.txt -q
  printf '%s' "$REQ_HASH" > "$STAMP_FILE"
else
  echo "[3/4] 필요한 프로그램이 이미 모두 준비되어 있습니다."
fi

# 4. Create default .env file if missing
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[4/4] 기본 설정 파일(.env)을 자동으로 생성했습니다."
else
  echo "[4/4] 설정 파일(.env) 준비 완료."
fi

# Open browser automatically after 2 seconds (unless disabled via env var)
if [ "${DOCULENS_NO_BROWSER:-0}" != "1" ]; then
  (
    sleep 2
    if command -v open >/dev/null 2>&1; then
      open "$URL" >/dev/null 2>&1 || true
    elif command -v xdg-open >/dev/null 2>&1; then
      xdg-open "$URL" >/dev/null 2>&1 || true
    fi
  ) &
fi

echo ""
echo "  DocuLens 주소: ${URL}"
echo "  잠시 후 기본 브라우저가 자동으로 열립니다."
echo "  종료하려면 이 창에서 Ctrl + C 를 누르세요."
echo ""

exec "${VENV_DIR}/bin/uvicorn" app.main:app --host "$HOST" --port "$PORT"
