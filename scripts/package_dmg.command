#!/bin/zsh
set -eu
cd "${0:A:h}/.."

APP_PATH="${1:A}"
OUTPUT_DIR="${2:A}"
DMG_PATH="${OUTPUT_DIR}/SlideFlow.dmg"
if [[ -e "${DMG_PATH}" || -L "${DMG_PATH}" ]]; then
  echo "Thư mục đích đã có SlideFlow.dmg."
  exit 1
fi
BUNDLE_ID="$(plutil -extract CFBundleIdentifier raw -o - "${APP_PATH}/Contents/Info.plist")"
[[ "${BUNDLE_ID}" == "com.buihuuduc.slideflow" ]]
codesign --verify --deep --strict "${APP_PATH}"
VERSION="$(plutil -extract CFBundleShortVersionString raw -o - "${APP_PATH}/Contents/Info.plist")"
EXPECTED_VERSION="$(.venv/bin/python -c 'from app_version import APP_VERSION; print(APP_VERSION)')"
if [[ "${VERSION}" != "${EXPECTED_VERSION}" ]]; then
  echo "Phiên bản ứng dụng khác với phiên bản mã nguồn phát hành."
  exit 1
fi

BUILD_DIR="$(mktemp -d "${TMPDIR:-/tmp}/slideflow-dmg.XXXXXX")"
trap 'rm -rf "${BUILD_DIR}"' EXIT
STAGING_DIR="${BUILD_DIR}/payload"
EXTENSION_PAYLOAD="${STAGING_DIR}/SlideFlow Chrome Extension"
mkdir -p "${OUTPUT_DIR}" "${EXTENSION_PAYLOAD}/icons"
ditto "${APP_PATH}" "${STAGING_DIR}/SlideFlow.app"
cp chrome_extension/manifest.json "${EXTENSION_PAYLOAD}/manifest.json"
cp chrome_extension/background.js "${EXTENSION_PAYLOAD}/background.js"
cp chrome_extension/icons/*.png "${EXTENSION_PAYLOAD}/icons/"
cp chrome_extension/install_host.command "${STAGING_DIR}/Cài tiện ích Chrome.command"
chmod 755 "${STAGING_DIR}/Cài tiện ích Chrome.command"
ln -s /Applications "${STAGING_DIR}/Applications"
printf '%s\n' \
  'CÀI SLIDEFLOW' \
  '' \
  '1. Kéo SlideFlow.app vào lối tắt Applications.' \
  '2. Nhấp đúp “Cài tiện ích Chrome.command”.' \
  '3. Trong Chrome, bật Developer mode, chọn Load unpacked rồi chọn thư mục Finder vừa mở.' \
  '' \
  'Trình cài tiện ích chép dữ liệu vào Application Support, nên có thể tháo DMG sau khi cài.' \
  > "${STAGING_DIR}/Hướng dẫn cài đặt.txt"

DMG_TEMP_PATH="${BUILD_DIR}/SlideFlow.dmg"
hdiutil create \
  -volname "SlideFlow ${VERSION}" \
  -srcfolder "${STAGING_DIR}" \
  -format UDZO \
  -imagekey zlib-level=9 \
  "${DMG_TEMP_PATH}"
hdiutil verify "${DMG_TEMP_PATH}"
mv -n "${DMG_TEMP_PATH}" "${DMG_PATH}"
[[ ! -e "${DMG_TEMP_PATH}" ]]
echo "Built: ${DMG_PATH}"
