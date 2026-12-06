#!/usr/bin/env bash
# Build the basemap files for R2 /tiles/ (P1-MAP-01, ARCHITECTURE §6.8).
#
#   infra/tiles/extract.sh [OUT_DIR] [BUILD_DATE]
#
# Produces in OUT_DIR (default ./tiles-out):
#   southasia.pmtiles             Protomaps extract, bbox 40,0,110,55, zoom 0-10 (about 460 MB)
#   fonts/{fontstack}/{range}.pbf Noto Sans Regular/Medium/Italic + Devanagari
#   sprites/night{,@2x}.{json,png} the Protomaps "dark" sprite sheet, renamed
# then upload the whole folder to R2 under tiles/ (immutable cache headers).
#
# Needs: curl, tar, git, and the `pmtiles` CLI (https://github.com/protomaps/go-pmtiles).
# Set PMTILES=/path/to/pmtiles if it is not on PATH. Pass `--sample` as the third argument
# for the tiny (zoom <= 5, about 3.5 MB) extract used by data/sample/tiles.
set -euo pipefail

OUT="${1:-./tiles-out}"
BUILD="${2:-}"
MODE="${3:-full}"
PMTILES="${PMTILES:-pmtiles}"
BBOX="40,0,110,55"
MAXZOOM=10
ASSETS_REPO="https://github.com/protomaps/basemaps-assets"
# Pin the assets commit for reproducible output (update deliberately).
ASSETS_REF="${ASSETS_REF:-main}"

if [[ "$MODE" == "--sample" ]]; then MAXZOOM=5; fi
command -v "$PMTILES" >/dev/null || { echo "pmtiles CLI not found (set PMTILES=...)" >&2; exit 1; }

if [[ -z "$BUILD" ]]; then
  BUILD="$(curl -fsS https://build-metadata.protomaps.dev/builds.json \
    | python3 -c 'import sys,json; print(json.load(sys.stdin)[-1]["key"])')"
else
  BUILD="${BUILD%.pmtiles}.pmtiles"
fi
echo "Protomaps build: $BUILD (maxzoom $MAXZOOM)"

mkdir -p "$OUT"
"$PMTILES" extract "https://build.protomaps.com/$BUILD" "$OUT/southasia.pmtiles" \
  --bbox="$BBOX" --maxzoom="$MAXZOOM"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
git clone -q --depth 1 --branch "$ASSETS_REF" "$ASSETS_REPO" "$TMP/assets" 2>/dev/null \
  || git clone -q --depth 1 "$ASSETS_REPO" "$TMP/assets"

mkdir -p "$OUT/fonts" "$OUT/sprites"
for stack in "Noto Sans Regular" "Noto Sans Medium" "Noto Sans Italic" "Noto Sans Devanagari Regular v1"; do
  if [[ "$MODE" == "--sample" ]]; then
    # only the glyph ranges the sample views need: Latin, Cyrillic, Arabic, Devanagari, punctuation
    mkdir -p "$OUT/fonts/$stack"
    for r in 0-255 256-511 512-767 1024-1279 1280-1535 1536-1791 1792-2047 2304-2559 8192-8447; do
      [[ -f "$TMP/assets/fonts/$stack/$r.pbf" ]] && cp "$TMP/assets/fonts/$stack/$r.pbf" "$OUT/fonts/$stack/"
    done
  else
    cp -r "$TMP/assets/fonts/$stack" "$OUT/fonts/"
  fi
done
cp "$TMP/assets/fonts/OFL.txt" "$OUT/fonts/OFL.txt"

# "night" is the Protomaps dark sprite sheet under our own name
for f in json png; do
  cp "$TMP/assets/sprites/v4/dark.$f" "$OUT/sprites/night.$f"
  cp "$TMP/assets/sprites/v4/dark@2x.$f" "$OUT/sprites/night@2x.$f"
done

echo "Done: $OUT"
du -sh "$OUT"/*
