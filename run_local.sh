#!/usr/bin/env bash

set -euo pipefail

# 切换到脚本所在目录，确保从项目根目录启动服务。
cd "$(dirname "$0")"

cleanup() {
  # 退出时关闭后台启动的服务进程，避免残留占用端口。
  if [[ -n "${API_PID:-}" ]]; then
    kill "$API_PID" >/dev/null 2>&1 || true
  fi
  if [[ -n "${STREAMLIT_PID:-}" ]]; then
    kill "$STREAMLIT_PID" >/dev/null 2>&1 || true
  fi
}

trap cleanup EXIT INT TERM

# 后端服务监听 8000 端口，供 Streamlit 页面调用接口。
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

# 前端页面监听 8501 端口，浏览器访问后即可提交咨询内容。
python3 -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501 &
STREAMLIT_PID=$!

wait "$API_PID" "$STREAMLIT_PID"
