#!/bin/sh
set -eu

# Keep native packaging separate from an existing Intel development environment.
export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-$PWD/sidecar/build/arm64-venv}"
export UV_PYTHON="${UV_PYTHON:-cpython-3.11-macos-aarch64-none}"
export CSC_IDENTITY_AUTO_DISCOVERY=false
app='release/mac-arm64/Photo Scorer.app'

npm run build
npm run build:sidecar
lipo -verify_arch arm64 sidecar-dist/bundle/sidecar
lipo -verify_arch arm64 node_modules/electron/dist/Electron.app/Contents/MacOS/Electron
npm run pack -- --mac --arm64 --publish never --config.electronDist=node_modules/electron/dist
codesign --force --deep --sign - --timestamp=none "$app"
codesign --verify --deep --strict "$app"

# Keep a single app bundle. Expose it and a portable archive in packages/release.
mkdir -p ../release
shortcut='../release/Photo Scorer.app'
if [ ! -e "$shortcut" ] && [ ! -L "$shortcut" ]; then
  ln -s "../desktop/$app" "$shortcut"
fi
archive='Photo-Scorer-mac-arm64.zip'
report='Photo-Scorer-Selection-Eval.html'
staging=$(mktemp -d 'release/archive.XXXXXXXX')
cp dist/renderer/selection-report.html "$staging/$report"
ditto -c -k --sequesterRsrc --keepParent "$app" "$staging/$archive"
mv "$staging/$archive" "../release/$archive"
mv "$staging/$report" "../release/$report"
rmdir "$staging"
printf 'Built %s, %s and %s\n' "$app" "../release/$archive" "../release/$report"
