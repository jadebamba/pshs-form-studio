#!/bin/sh
# Build "PSHS Form Studio.app" from the Python app in ../
#
#   ./build-app.sh                 -> build/PSHS Form Studio.app
#   ./build-app.sh /Applications   -> builds it straight into /Applications
#
# The bundle is self-contained: the compiled window, the Python sources, the
# layout profile. On first launch it creates a private venv (pypdf) under
# ~/Library/Application Support/PSHS Form Studio, so the app itself stays signed
# and replaceable.
set -e
cd "$(dirname "$0")"

DEST_DIR="${1:-build}"
APP_NAME="PSHS Form Studio"
APP="$DEST_DIR/$APP_NAME.app"
SRC=..                      # dtr-app/

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/app"

echo "compiling…"
mkdir -p build/modules
swiftc -O -module-cache-path build/modules \
  -o "$APP/Contents/MacOS/PSHSFormStudio" main.swift \
  -framework Cocoa -framework WebKit

echo "copying the engine…"
for f in dtrgen.py wsp.py leave.py rfq.py feedback.py server.py ui.html requirements.txt README.md; do
  cp "$SRC/$f" "$APP/Contents/Resources/app/"
done
cp -R "$SRC/profiles" "$APP/Contents/Resources/app/"
cp -R "$SRC/assets" "$APP/Contents/Resources/app/"
cp -R "$SRC/schedules" "$APP/Contents/Resources/app/"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>PSHS Form Studio</string>
  <key>CFBundleDisplayName</key><string>PSHS Form Studio</string>
  <key>CFBundleIdentifier</key><string>ph.local.pshsformstudio</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleExecutable</key><string>PSHSFormStudio</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <!-- the window loads http://127.0.0.1:<port>/ ; without this ATS refuses
       plain http inside WKWebView and the page never appears -->
  <key>NSAppTransportSecurity</key>
  <dict>
    <key>NSAllowsLocalNetworking</key><true/>
    <key>NSAllowsArbitraryLoads</key><true/>
  </dict>
  <key>NSPrincipalClass</key><string>NSApplication</string>
</dict>
</plist>
PLIST

if [ -f build/AppIcon.icns ]; then
  cp build/AppIcon.icns "$APP/Contents/Resources/"
fi

echo "signing (ad hoc)…"
codesign --force --deep --sign - "$APP" 2>/dev/null || \
  echo "  (codesign skipped — the app still runs locally)"

echo
echo "built: $APP"
du -sh "$APP" | sed 's/^/  size: /'
