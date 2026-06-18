#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
CONDA_ENV_NAME="${CONDA_ENV_NAME:-benchtester}"

resolve_python_bin() {
	if [[ -n "${PYTHON_BIN:-}" && -x "${PYTHON_BIN}" ]]; then
		echo "$PYTHON_BIN"
		return 0
	fi

	if [[ -n "${CONDA_PREFIX:-}" && -x "${CONDA_PREFIX}/bin/python" && -n "${CONDA_DEFAULT_ENV:-}" && ( "${CONDA_DEFAULT_ENV}" = "${CONDA_ENV_NAME}" || "${CONDA_DEFAULT_ENV}" != "base" ) ]]; then
		echo "${CONDA_PREFIX}/bin/python"
		return 0
	fi

	if command -v conda >/dev/null 2>&1; then
		local conda_base candidate

		conda_base="$(conda info --base 2>/dev/null || true)"
		candidate="${conda_base}/envs/${CONDA_ENV_NAME}/bin/python"
		if [[ -x "$candidate" ]]; then
			echo "$candidate"
			return 0
		fi

		candidate="$(conda run -n "$CONDA_ENV_NAME" python -c 'import sys; print(sys.executable)' 2>/dev/null | tail -n 1 || true)"
		if [[ -n "$candidate" && -x "$candidate" ]]; then
			echo "$candidate"
			return 0
		fi
	fi

	if command -v python3 >/dev/null 2>&1; then
		command -v python3
		return 0
	fi

	if command -v python >/dev/null 2>&1; then
		command -v python
		return 0
	fi

	return 1
}

if [[ -z "${PYTHON_BIN:-}" ]]; then
	PYTHON_BIN="$(resolve_python_bin)" || {
		echo "[build] failed to locate python. Activate a conda env, install conda, or pass PYTHON_BIN=/path/to/python" >&2
		exit 1
	}
fi

case "$(uname -m)" in
	arm64|aarch64)
		ARCH_NAME="arm64"
		;;
	x86_64|amd64)
		ARCH_NAME="x86_64"
		;;
	*)
		ARCH_NAME="$(uname -m | tr '[:upper:]' '[:lower:]')"
		;;
esac

case "$(uname -s)" in
	Darwin)
		BINARY_NAME="benchtester_mac_${ARCH_NAME}"
		;;
	Linux)
		BINARY_NAME="benchtester_linux_${ARCH_NAME}"
		;;
	MINGW*|MSYS*|CYGWIN*)
		BINARY_NAME="benchtester_windows_${ARCH_NAME}.exe"
		;;
	*)
		echo "[build] unsupported operating system: $(uname -s)" >&2
		exit 1
		;;
esac

cd "$ROOT_DIR"

echo "[build] using python: $PYTHON_BIN"
"$PYTHON_BIN" -m pip install --upgrade pyinstaller

echo "[build] cleaning old artifacts (keep dist except target binary)"
rm -rf build "$BINARY_NAME.spec"
mkdir -p dist
rm -f "dist/$BINARY_NAME"

echo "[build] building onefile binary: $BINARY_NAME"
"$PYTHON_BIN" -m PyInstaller --onefile --name "$BINARY_NAME" src/__main__.py

echo "[build] done: $ROOT_DIR/dist/$BINARY_NAME"
