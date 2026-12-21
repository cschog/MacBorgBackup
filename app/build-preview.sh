#!/bin/bash
set -euo pipefail
umask 022
APP_ROOT="$(cd "$(dirname "$0")" && pwd)"
PROJECT="$(cd "$APP_ROOT/.." && pwd)"
BUILD="$APP_ROOT/build"
STAGING="$(/usr/bin/mktemp -d /private/tmp/macborg-app.XXXXXXXX)"
trap '/bin/rm -rf "$STAGING"' EXIT
BUNDLE="$STAGING/MacBorgBackup Preview.app"
mkdir -p "$BUILD/ModuleCache" "$BUNDLE/Contents/MacOS" "$BUNDLE/Contents/Resources"
/usr/bin/xcrun swiftc -swift-version 6 -parse-as-library -target arm64-apple-macosx14.0 \
    -module-cache-path "$BUILD/ModuleCache" -framework SwiftUI -framework AppKit \
    "$APP_ROOT"/Sources/MacBorgBackup/*.swift -o "$BUNDLE/Contents/MacOS/MacBorgBackup"
/bin/cp "$APP_ROOT/Info.plist" "$BUNDLE/Contents/Info.plist"
/usr/bin/xcrun swiftc -module-cache-path "$BUILD/ModuleCache" -framework AppKit "$APP_ROOT/Tools/MakeIcon.swift" -o "$BUILD/MakeIcon"
"$BUILD/MakeIcon" "$BUILD/AppIcon.png" "$BUNDLE/Contents/Resources/AppIcon.icns"
/usr/bin/xattr -cr "$BUNDLE"
/usr/bin/codesign --force --sign - "$BUNDLE"
/usr/bin/ditto --noextattr --norsrc "$BUNDLE" "$PROJECT/releases/MacBorgBackup Preview.app"
BUNDLE="$PROJECT/releases/MacBorgBackup Preview.app"
/bin/cp "$APP_ROOT/Tools/Start-MacBorgBackup.command" "$PROJECT/releases/Start-MacBorgBackup.command"
/bin/chmod 755 "$PROJECT/releases/Start-MacBorgBackup.command"
printf 'Erstellt: %s\n' "$BUNDLE"
