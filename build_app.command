#!/bin/zsh
set -eu
cd "${0:A:h}"

MODE="${1:---install}"
if [[ "${MODE}" != "--install" && "${MODE}" != "--app-only" && "${MODE}" != "--dmg" ]] ||
   [[ "$#" -gt 2 || ( "${MODE}" == "--install" && "$#" -gt 1 ) ]]; then
  echo "Cách dùng: ./build_app.command [--install | --app-only [thư_mục] | --dmg [thư_mục]]"
  exit 2
fi

if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -c 'import PyInstaller' >/dev/null 2>&1; then
  echo "Thiếu môi trường đóng gói. Hãy chạy: ./setup.command --dev"
  exit 1
fi

OUTPUT_DIR="${2:-${PWD}/dist}"
if [[ "${MODE}" == "--app-only" && -e "${OUTPUT_DIR}/SlideFlow.app" ]] ||
   [[ "${MODE}" == "--dmg" && -e "${OUTPUT_DIR}/SlideFlow.dmg" ]]; then
  echo "Thư mục đích đã có bản đóng gói. Hãy chọn thư mục khác."
  exit 1
fi
BUILD_DIR="$(mktemp -d "${TMPDIR:-/tmp}/slideflow-build.XXXXXX")"
APP_PATH="${BUILD_DIR}/dist/SlideFlow.app"

cleanup() {
  rm -rf "${BUILD_DIR}"
}
trap cleanup EXIT

export PYINSTALLER_CONFIG_DIR="${BUILD_DIR}/pyinstaller"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python scripts/make_icon.py
.venv/bin/python -m PyInstaller --noconfirm --clean \
  --workpath "${BUILD_DIR}/work" --distpath "${BUILD_DIR}/dist" SlideFlow.spec
xcrun clang \
  -std=c11 \
  -O2 \
  -Wall \
  -Wextra \
  -Werror \
  -arch arm64 \
  -mmacosx-version-min=13.0 \
  chrome_native_host.c \
  -o "${APP_PATH}/Contents/MacOS/SlideFlowChromeHost"
codesign --force --sign - "${APP_PATH}/Contents/MacOS/SlideFlowChromeHost"
xattr -cr "${APP_PATH}"
codesign --force --deep --sign - "${APP_PATH}"
codesign --verify --deep --strict "${APP_PATH}"
# codesign and local security services can add provenance metadata while the
# bundle is assembled. Keep the developer build clean so Finder does not treat
# bundled Python.framework as a separately downloaded item.
xattr -cr "${APP_PATH}"

if [[ "${MODE}" == "--install" ]]; then
  .venv/bin/python scripts/install_local_app.py "${APP_PATH}"
  exit 0
fi
mkdir -p "${OUTPUT_DIR}"
if [[ "${MODE}" == "--app-only" ]]; then
  DESTINATION="${OUTPUT_DIR}/SlideFlow.app"
  if [[ -e "${DESTINATION}" || -L "${DESTINATION}" ]]; then
    echo "Thư mục đích đã có SlideFlow.app."
    exit 1
  fi
  ditto "${APP_PATH}" "${DESTINATION}"
  echo "Built: ${OUTPUT_DIR}/SlideFlow.app"
  exit 0
fi

/bin/zsh scripts/package_dmg.command "${APP_PATH}" "${OUTPUT_DIR}"
