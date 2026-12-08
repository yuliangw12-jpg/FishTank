#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DIST_DIR="$SCRIPT_DIR/dist"
APP_BUNDLE="$DIST_DIR/鱼缸.app"
CONTENTS_DIR="$APP_BUNDLE/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
SWIFT_SOURCE="$SCRIPT_DIR/FishTankApp.swift"
ICON_SOURCE="$SCRIPT_DIR/AppIcon.icns"
BINARY_PATH="$MACOS_DIR/FishTank"
PLIST_PATH="$CONTENTS_DIR/Info.plist"

if [ ! -f "$SWIFT_SOURCE" ]; then
  echo "ERROR: Missing source file: $SWIFT_SOURCE" >&2
  exit 1
fi

if [ ! -f "$ICON_SOURCE" ]; then
  echo "ERROR: Missing icon file: $ICON_SOURCE" >&2
  exit 1
fi

echo "==> Building 鱼缸.app at $APP_BUNDLE"
rm -rf "$APP_BUNDLE"
mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

echo "==> Compiling FishTankApp.swift"
/usr/bin/swiftc -O -framework Cocoa -framework WebKit "$SWIFT_SOURCE" -o "$BINARY_PATH"
chmod +x "$BINARY_PATH"

echo "==> Writing Info.plist"
cat > "$PLIST_PATH" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleDisplayName</key>
  <string>鱼缸</string>
  <key>CFBundleExecutable</key>
  <string>FishTank</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIdentifier</key>
  <string>com.fishtank.desktop</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>鱼缸</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>0.2.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSAppTransportSecurity</key>
  <dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
  </dict>
</dict>
</plist>
PLIST

echo "==> Copying AppIcon.icns"
cp "$ICON_SOURCE" "$RESOURCES_DIR/AppIcon.icns"

echo "==> Ad-hoc code signing 鱼缸.app"
xattr -cr "$APP_BUNDLE" 2>/dev/null || true
codesign --force --deep --sign - "$APP_BUNDLE"

echo "==> Running self-test"
SELF_TEST_OUT="$("$BINARY_PATH" --self-test)"
echo "$SELF_TEST_OUT"
if [[ "$SELF_TEST_OUT" != *"FISHTANK_APP_SELF_TEST_OK"* ]]; then
  echo "ERROR: Self-test output did not contain FISHTANK_APP_SELF_TEST_OK" >&2
  exit 1
fi

echo "==> Build succeeded: $APP_BUNDLE"
