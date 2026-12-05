#!/bin/bash
set -euo pipefail
APP_ROOT="$(cd "$(dirname "$0")" && pwd)"
PROJECT="$(cd "$APP_ROOT/.." && pwd)"
BUILD="$APP_ROOT/build"
mkdir -p "$BUILD/ModuleCache"
/usr/bin/xcrun swiftc -swift-version 6 -parse-as-library -module-cache-path "$BUILD/ModuleCache" -framework AppKit \
    "$APP_ROOT/Sources/MacBorgBackup/Models.swift" "$APP_ROOT/Sources/MacBorgBackup/AppModel.swift" \
    "$PROJECT/installer/native/EventRules.swift" "$APP_ROOT/Tests/ModelTests.swift" -o "$BUILD/ModelTests"
TEST_ROOT="$(/usr/bin/mktemp -d /private/tmp/macborg-ui-tests.XXXXXXXX)"
trap '/bin/rm -rf "$TEST_ROOT"' EXIT
/opt/homebrew/bin/python3 "$APP_ROOT/Tests/make_fixture.py" "$PROJECT" "$TEST_ROOT"
"$BUILD/ModelTests" "$TEST_ROOT"
