# Independent audit: package and protocol

## Protocol

1. The auditor is a **separate agent** that did not take part in building the system. It starts with no conversation
   history from the developer.
2. It receives: the project objectives (the user's directive, `docs/independent-audit/objectives.md`), this
   repository on branch `dev/chess-understanding`, the architecture description (`docs/architecture/`), the code,
   the tests and the raw result files in `benchmarks/`.
3. It does **not** receive the developer's conclusions. Those were written before the audit started and kept
   outside the repository until the auditor's report was finished (`developer-conclusions.md`, added afterwards,
   with the time it was written).
4. The auditor runs the tests and its own checks, reconstructs the reasoning, and answers the ten questions of the
   directive in `audit-report.md`.
5. The developer then writes `comparison.md` (agreement, disagreement, unresolved, corrections) and applies the
   corrections; the auditor's report is not edited.

## Ten questions (from the directive)

1. What is this system trying to achieve?
2. Is the proposed architecture logically sound?
3. Are the underlying chess concepts represented correctly?
4. Does the PCA approach have a defensible purpose?
5. Are the engine-analysis results being interpreted correctly?
6. Can the system genuinely identify chess ideas?
7. Are the puzzle results convincing?
8. What are the biggest weaknesses?
9. What would they change?
10. Do they reach the same conclusions as the original developer?

## Limits of this audit

The auditor is another instance of the same model family as the developer. It is independent in information
(no shared context, no access to the developer's conclusions) but not in training. A human chess expert's review
remains the stronger test; the user's own review of game notes plays that role for the explanation quality.
