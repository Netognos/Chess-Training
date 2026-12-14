# Games to review

Put PGN files here (one or many games per file). On GitHub: **Add file → Upload files**. The *Review games*
workflow (`.github/workflows/review-games.yml`) then reviews every new game and commits the result to `reviews/`;
after a few minutes it shows up in the app under **Analyse → Coach review**.

On your own computer you can do the same without GitHub:

    python research/scripts/review_game.py games/my-game.pgn --html --me YourName

See `docs/coach-review.md`.
