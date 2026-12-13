#!/usr/bin/env bash
set -euo pipefail

# Build an untethered Capacitor Android APK pointing at your deployed HTTPS backend.
# Usage:
#   BACKEND_URL="https://saathi-api.onrender.com" ./scripts/build-untethered-apk.sh

BACKEND_URL="${BACKEND_URL:-${NEXT_PUBLIC_API_URL:-https://saathi-api.onrender.com}}"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"

echo "Building untethered Android APK with NEXT_PUBLIC_API_URL=$BACKEND_URL"
cd "$FRONTEND_DIR"
CAPACITOR_BUILD=true NEXT_PUBLIC_API_URL="$BACKEND_URL" npx next build
npx cap sync android
cd "$FRONTEND_DIR/android"
./gradlew assembleDebug

OUT_APK="$FRONTEND_DIR/android/saathi-untethered-debug.apk"
cp "$FRONTEND_DIR/android/app/build/outputs/apk/debug/app-debug.apk" "$OUT_APK"
echo "Built untethered APK: $OUT_APK"
