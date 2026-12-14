#!/bin/sh
# Builds review.bundle.js (review.js + board.js + chess.js, global ChessCoachReview) for the self-contained review
# pages that research/scripts/review_game.py --html writes. Needs Node; run from the repo root.
exec npx --yes esbuild@0.24 review.js --bundle --format=iife --global-name=ChessCoachReview --minify \
  --target=es2020 --legal-comments=inline --outfile=review.bundle.js
