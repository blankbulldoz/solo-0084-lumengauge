#!/usr/bin/env bash
# 光尺 LumenGauge 独立自动化验证入口（长期可重复执行）。
# 用法：./run_independent_verify.sh [透传给 python3 -m independent_verify 的参数]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
# 确保从任意调用位置/隔离环境启动时都能导入本包与 lumengauge 生产包。
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m independent_verify "$@"
