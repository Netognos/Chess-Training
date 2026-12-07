# Master Project Directive: Chess Understanding Engine – Research, Architecture, Implementation & Independent Validation

## Execution instructions

You are operating as a senior research engineer, software architect, chess researcher, AI developer and independent technical auditor.

Use Claude Opus with High effort.

You have access to an existing GitHub repository containing previous work, an existing chess coach, ideas, documentation and potentially reusable infrastructure.

Your task is to turn the existing work into a coherent, documented, functional and independently validated chess-understanding system.

This is a substantial research and engineering project. Do not approach it as a simple coding task.

**You are expected to investigate, understand, document, implement, test, challenge and independently audit the entire system.**

Do not assume that previous ideas are correct simply because they are already documented. Equally, do not discard potentially valuable ideas without investigating them.

The objective is to determine whether we can build a system that translates chess engine analysis into meaningful human chess understanding.

---

# 1. Initial repository audit and reconstruction

Before implementing anything, perform a complete audit of the existing GitHub repository.

Investigate:

- Existing architecture and infrastructure.
- Existing chess coach implementation.
- Existing LLM integration.
- Existing Stockfish or other engine integrations.
- Existing game analysis functionality.
- Existing puzzle infrastructure.
- Existing datasets and training material.
- Existing documentation and research notes.
- Previous experiments, hypotheses and conclusions.
- Dependencies, APIs, frameworks and reusable components.
- Existing tests and their actual coverage.
- Known limitations and unfinished functionality.

Read the relevant code and documentation rather than relying solely on README files.

Identify which components can be reused, which require modification and which need to be developed from scratch.

Do not unnecessarily rebuild functionality that already exists.

### Required deliverables

Create a repository audit containing:

1. Current architecture.
2. Existing functionality.
3. Reusable components.
4. Missing components.
5. Technical limitations.
6. Contradictions or questionable assumptions in existing documentation.
7. Recommended development roadmap.

Preserve the existing working functionality.

Use version control properly, create a dedicated development branch and make meaningful commits.

---

# 2. Establish the theoretical foundation: Chess knowledge database

A major requirement is to build a structured knowledge base of established chess concepts.

The system cannot properly explain chess if it only understands engine evaluations and variations.

It needs access to the underlying concepts that human players use to understand positions.

Research and import as much relevant material as legally and technically possible from books, open-source resources, public-domain works, research papers and established chess literature.

Pay particular attention to:

### A. General chess principles

- Piece activity and coordination.
- King safety.
- Pawn structure.
- Weak squares.
- Outposts.
- Open and semi-open files.
- Space advantage.
- Development.
- Initiative.
- Tempo.
- Prophylaxis.
- Piece exchanges.
- Good and bad bishops.
- Knight versus bishop.
- Color complexes.
- Restriction.
- Transformation of advantages.
- Static versus dynamic advantages.
- Positional sacrifices.
- Tactical motifs.
- Calculation and candidate moves.
- Strategic planning.

### B. Positional and tactical concepts

Build a structured catalogue of concepts, including:

- Pins.
- Forks.
- Skewers.
- Discovered attacks.
- Deflections.
- Decoys.
- Interference.
- Overloading.
- Clearance.
- Zwischenzug.
- Back-rank weaknesses.
- Trapped pieces.
- Deflection of defenders.
- Clearance sacrifices.
- Pawn breaks.
- Minority attacks.
- Exchange sacrifices.
- Defensive resources.

### C. Endgame knowledge

This is especially important.

Import and structure established endgame knowledge, including:

- King and pawn endings.
- Opposition.
- Distant opposition.
- Corresponding squares.
- Triangulation.
- Zugzwang.
- Outside passed pawns.
- Protected passed pawns.
- Rook endings.
- Lucena position.
- Philidor position.
- Vancura position.
- Rook activity.
- Rook behind passed pawns.
- Bishop versus knight endings.
- Opposite-colored bishops.
- Same-colored bishop endings.
- Queen endings.
- Theoretical drawing positions.
- Basic mating patterns.
- Fortresses.
- Perpetual check.

Use established endgame references and tablebases wherever possible.

### D. Opening knowledge

Build a structured opening knowledge base.

Include:

- Opening names and classifications.
- Typical pawn structures.
- Common plans.
- Piece placement.
- Standard pawn breaks.
- Typical tactical ideas.
- Common strategic mistakes.
- Middlegame transitions.
- Typical endgames.
- Historical and theoretical development where useful.

The goal is not simply to memorise opening moves.

The goal is to understand why moves are played and what plans are associated with particular structures.

### Sources and licensing

Investigate resources such as:

- Lichess studies and open-source infrastructure.
- Lichess opening explorer and available datasets.
- Stockfish and its documentation.
- Syzygy tablebases.
- Chess programming literature.
- Public-domain chess books.
- Open-access academic research.
- Established chess instruction resources.
- Available openly licensed PGN collections.

Respect copyright and licensing.

Do not copy copyrighted chess books wholesale or assume that publicly accessible content is automatically reusable.

Maintain source attribution and licensing information for every imported resource.

### Knowledge database structure

Create a consistent structure for each concept:

- Concept name.
- Category.
- Definition.
- Explanation.
- Preconditions.
- Position characteristics.
- Typical examples.
- Relevant FEN positions.
- Related concepts.
- Common misconceptions.
- How to identify the concept.
- How it affects decision-making.
- Source and licensing information.

Where possible, connect concepts to one another.

For example:

Pawn structure → Minority attack → Weak pawn → Restricted piece activity → Potential endgame advantage.

The system should eventually understand these relationships rather than treating every concept as an isolated definition.

---

# 3. Core research direction: Translating engine analysis into human chess understanding

The central hypothesis is:

**Can we use engine analysis, chess knowledge and an LLM to explain the underlying chess ideas behind a position, rather than merely repeating the engine's preferred moves?**

The engine provides objective positional and tactical information.

The chess knowledge database provides established concepts.

The LLM interprets the available information and translates it into understandable chess language.

These components should remain separate and independently testable.

### Proposed architecture

Engine analysis → Position features → Chess concept identification → Strategic interpretation → Human-readable explanation.

The engine should not be expected to explain chess by itself.

Likewise, the LLM should not invent positional evaluations or tactical claims without supporting evidence.

Every explanation should ideally be traceable to:

- Engine analysis.
- Concrete position features.
- Recognised chess concepts.
- Relevant variations.
- Supporting chess knowledge.

### Important distinction

The system must distinguish between:

1. The engine's best move.
2. Other objectively strong moves.
3. The underlying idea behind those moves.
4. The human strategic plan.
5. The practical difficulty of finding the move.
6. The consequences of choosing an alternative.

An important research question is whether several different moves can achieve the same strategic objective.

The system should not assume that the engine's first choice is the only correct expression of a chess idea.

---

# 4. PCA research direction: Continue investigating, do not prematurely discard

PCA and the previously discussed dimensionality-reduction ideas remain an important research direction.

Revisit the previous PCA discussions, experiments and hypotheses in the repository and available project documentation.

Reconstruct the original reasoning before modifying the approach.

Investigate whether PCA or related techniques can help identify underlying positional characteristics that are not immediately obvious from individual engine features.

### Research questions

1. Can we represent chess positions using a structured feature vector?
2. Can PCA identify recurring combinations of positional characteristics?
3. Can it reduce redundant positional features?
4. Can it reveal latent positional patterns?
5. Can similar positions be grouped even when their exact piece placement differs?
6. Can it help identify strategic plans or recurring positional imbalances?
7. Can it distinguish positions that look similar but require fundamentally different plans?
8. Can dimensionality reduction improve the LLM's interpretation?

Potential input features include:

- Material balance.
- Pawn structure.
- King safety.
- Piece activity.
- Mobility.
- Space.
- Center control.
- Pawn weaknesses.
- Passed pawns.
- Piece coordination.
- King activity.
- Tactical vulnerability.
- Engine evaluation.
- Evaluation volatility.
- Best-move characteristics.
- Search stability.
- Relevant positional features.

Investigate PCA alongside alternatives such as:

- Feature clustering.
- UMAP.
- Autoencoders.
- Contrastive representations.
- Embedding-based similarity.
- Supervised classification.
- Other appropriate statistical or machine-learning methods.

Do not use dimensionality reduction simply because it is technically interesting.

Test whether it produces useful information that improves chess understanding.

### Required PCA experiments

Build a repeatable experimental framework.

Compare:

A. Raw chess features.

B. PCA-reduced features.

C. Alternative feature representations.

D. Combined approaches.

Evaluate:

- Interpretability.
- Feature redundancy.
- Clustering quality.
- Generalisation to unseen positions.
- Ability to identify chess concepts.
- Improvement in explanation quality.
- Computational cost.

Document the limitations of PCA, particularly the fact that principal components maximise variance rather than necessarily representing meaningful chess concepts.

Do not claim that a component represents a particular strategic idea without validating that interpretation.

Keep PCA as an independent research track until the evidence supports retaining or rejecting it.

---

# 5. High-performance chess analysis infrastructure

The existing game analysis process reportedly takes approximately 15 minutes per game.

This is not acceptable as the standard analysis experience.

We need a substantially faster engine-analysis pipeline comparable in principle to Lichess analysis.

Investigate how Lichess and Stockfish implement their analysis infrastructure and reuse appropriate open-source components.

### Requirements

Implement a fast and reliable engine analysis system that:

- Accepts PGN games.
- Processes every position efficiently.
- Uses Stockfish or an appropriate engine.
- Supports configurable analysis depth or node limits.
- Supports multi-threading where appropriate.
- Uses transposition tables efficiently.
- Supports MultiPV analysis.
- Identifies blunders, mistakes and inaccuracies.
- Tracks evaluation changes.
- Identifies critical positions.
- Stores analysis results.
- Avoids repeatedly analysing identical positions unnecessarily.
- Supports background analysis.
- Allows users to retrieve completed analysis.
- Separates engine analysis from the chess-understanding layer.

Investigate the most efficient approach for caching, parallelisation and position deduplication.

### Lichess-style analysis

The system should provide:

- Evaluation graph.
- Best move.
- Principal variations.
- Alternative moves.
- Move classifications.
- Critical moments.
- Position exploration.
- Game replay with engine analysis.

Do not simply recreate the Lichess interface.

Investigate the architecture and identify which existing open-source components can be reused.

### Benchmarking

Measure actual performance.

Test with different game lengths and different analysis settings.

Record:

- Total processing time.
- Average time per position.
- Positions processed per second.
- CPU utilisation.
- Memory usage.
- Cache effectiveness.
- Difference in engine accuracy between analysis configurations.

Compare the new pipeline with the existing implementation.

The goal is to establish a meaningful speed improvement without silently sacrificing analysis quality.

---

# 6. Chess understanding and explanation layer

Once the engine pipeline is operational, connect the existing chess coach to the new infrastructure.

The coach should use engine analysis as its foundation, but it should not merely repeat engine variations.

For every important position, attempt to identify:

- What changed?
- What is the opponent threatening?
- What is the main positional problem?
- Which pieces are poorly placed?
- What strategic objective should be pursued?
- Which candidate moves address the problem?
- Why is one plan preferable?
- What would a human player need to recognise?

The explanation should distinguish between tactical and strategic reasoning.

For example:

Instead of:

"Stockfish recommends moving the knight to e5."

The system should aim to explain:

"White improves the knight to an active outpost, increases pressure on the kingside and restricts Black's central pawn break. The move is not immediately tactical; its value comes from improving the position and limiting the opponent's counterplay."

The system must only produce such explanations when the position and analysis actually support them.

### Alternative-move understanding

A particularly important feature is the ability to identify multiple valid approaches.

If three moves maintain approximately the same evaluation but pursue different plans, the system should be able to explain those differences.

Test whether the system can identify the shared strategic objective behind different engine-approved moves.

---

# 7. Independent puzzle understanding benchmark

This is one of the most important validation components.

We want to determine whether the system actually understands chess ideas or simply learns to reproduce expected engine moves.

Build a puzzle benchmark using legally reusable chess puzzles.

Investigate available Lichess puzzle datasets and other appropriate sources.

### Central experiment

Give the system a puzzle position without providing the expected solution or the exact engine-preferred line.

The system must independently identify:

- Whether the position contains a tactical opportunity.
- The underlying tactical or strategic motif.
- The relevant pieces.
- The target.
- The opponent's defensive resources.
- The objective of the solution.
- Why the idea works.

The system should not be told the exact move sequence it is expected to find.

### Blind evaluation

Create two separate components:

**Component A: Puzzle solver**

Receives only the position and permitted contextual information.

**Component B: Independent evaluator**

Receives the puzzle, the solver's explanation and the ground-truth solution separately.

The evaluator should assess whether the explanation identifies the actual idea, even if the solver finds a different but equally valid move sequence.

Do not evaluate solely on exact move matching.

### Puzzle difficulty testing

Test across different difficulty ranges.

Include:

- Basic tactical motifs.
- Intermediate combinations.
- Advanced tactical sequences.
- Defensive puzzles.
- Quiet moves.
- Positional solutions.
- Multi-move combinations.
- Endgame studies.

Record:

- Number of puzzles tested.
- Difficulty distribution.
- Correct motif identification.
- Correct strategic objective.
- Valid solution rate.
- Exact solution rate.
- Alternative valid solution rate.
- Explanation accuracy.
- Hallucination rate.
- Performance by difficulty.

### Success criteria

A puzzle should only count as successfully understood when the system identifies the underlying idea correctly.

Finding the correct first move without understanding why it works should not automatically count as success.

Similarly, a correct explanation should not be marked incorrect solely because it proposes a different valid move.

Use an independent evaluator, and manually inspect a representative sample to establish whether the evaluator itself is reliable.

Report results honestly.

Do not inflate performance through repeated exposure to the same puzzles or tuning against the test set.

---

# 8. Game-level evaluation

Beyond puzzles, test the system on complete chess games.

Use games from different skill levels and playing styles.

The system should identify:

- Opening plans.
- Strategic transitions.
- Critical decisions.
- Tactical opportunities.
- Positional mistakes.
- Missed defensive resources.
- Endgame transitions.
- Key strategic themes.

For selected positions, compare its explanations with:

1. Engine analysis.
2. Established chess knowledge.
3. Human annotations where available.
4. Independent chess-expert assessments.

Determine whether the system provides explanations that are both objectively correct and useful to a human player.

An engine evaluation is not itself a sufficient explanation.

---

# 9. Independent third-party audit

This is a mandatory requirement.

I want an independent audit performed by a separate agent that has not participated in developing the system.

The purpose is to determine whether the conclusions are reproducible without relying on the original agent's assumptions.

### Independence requirements

The auditor should:

- Receive the original project objectives.
- Receive the implemented system and relevant documentation.
- Have access to the code and tests.
- Be given a clean explanation of the intended architecture.
- Independently inspect the implementation.
- Independently reconstruct the theoretical reasoning.
- Run the tests themselves.
- Challenge assumptions and conclusions.
- Identify unsupported claims.
- Look for hidden dependencies on the original developer's reasoning.

Where possible, do not initially provide the auditor with the original developer's final conclusions.

Ask them to independently answer:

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

### Blind comparison

Produce a comparison between:

- Original developer's conclusions.
- Independent auditor's conclusions.
- Areas of agreement.
- Areas of disagreement.
- Unresolved questions.
- Required corrections.

The auditor must not merely approve the work.

A critical audit is more valuable than a positive one.

If an independent agent cannot be accessed or invoked through the available environment, do not pretend that an independent audit has taken place. Document the limitation and prepare an audit package that can be given to a genuinely separate agent.

---

# 10. Documentation and research archive

Documentation is a major deliverable, not an afterthought.

I want as much useful documentation as reasonably possible regarding the concepts, technologies, previous research and experiments explored throughout this project.

Create a structured documentation section in GitHub.

Suggested structure:

/docs
  /architecture
  /chess-knowledge
    /tactics
    /strategy
    /endgames
    /openings
  /engine
  /llm
  /pca-research
  /experiments
  /benchmarks
  /puzzles
  /validation
  /independent-audit
  /datasets
  /decisions

Include:

- Technical architecture.
- Research papers and summaries.
- Chess concept references.
- Data sources and licensing.
- Previous hypotheses.
- Experimental methodology.
- Failed experiments.
- Successful experiments.
- Negative results.
- Limitations.
- Benchmark results.
- Architectural decisions.
- Reproducibility instructions.
- Known issues.
- Future research directions.

For every significant experiment, document:

1. What question was being investigated?
2. Why was it worth investigating?
3. What was the hypothesis?
4. What data was used?
5. What methodology was used?
6. What were the results?
7. What conclusions can actually be drawn?
8. What are the limitations?
9. What should be tested next?

Maintain a distinction between established chess knowledge, research hypotheses and experimentally validated findings.

Do not present speculation as established fact.

---

# 11. Testing and quality assurance

Every major component must have meaningful tests.

At minimum:

### Engine tests
- Correct FEN handling.
- Correct PGN parsing.
- Correct engine communication.
- Reliable evaluation extraction.
- Correct MultiPV handling.
- Reproducible analysis settings.
- Cache correctness.

### Chess knowledge tests
- Correct identification of known tactical motifs.
- Correct identification of established endgame positions.
- Correct relationships between concepts.
- Correct opening-plan identification.

### LLM tests
- Grounded explanations.
- No unsupported tactical claims.
- Correct interpretation of engine variations.
- Recognition of multiple valid moves.
- Appropriate uncertainty when evidence is insufficient.

### Puzzle tests
- Blind motif identification.
- Solution correctness.
- Alternative solution handling.
- Difficulty-based performance.

### Integration tests
- Full PGN analysis.
- Engine-to-feature pipeline.
- Feature-to-concept pipeline.
- Concept-to-LLM pipeline.
- Full end-to-end explanation.

Use automated tests where possible and manual inspection where necessary.

A passing unit test does not automatically mean the system works as intended.

---

# 12. Development methodology

Do not attempt to implement the entire system in one uncontrolled development pass.

Divide the work into logical phases.

## Phase 1 – Repository audit and reconstruction

Understand everything that already exists.

Deliver architecture documentation, reusable components and a gap analysis.

## Phase 2 – Research and knowledge foundation

Build the chess knowledge database, source archive and theoretical documentation.

## Phase 3 – Engine infrastructure

Implement and benchmark the faster analysis pipeline.

## Phase 4 – Chess understanding architecture

Connect engine analysis, chess features, knowledge representation and the existing coach.

## Phase 5 – PCA and alternative research

Reconstruct previous PCA ideas and perform controlled experiments.

## Phase 6 – Puzzle benchmark

Build the blind puzzle-understanding benchmark and establish baseline results.

## Phase 7 – Full-game analysis

Test strategic explanations across complete games.

## Phase 8 – Independent audit

Have a separate agent independently investigate the system and compare conclusions.

## Phase 9 – Refinement

Address identified weaknesses, rerun tests and update documentation.

## Phase 10 – Final report

Provide a complete account of what has been built, what works, what does not and what should happen next.

---

# 13. Final deliverables

At completion, the GitHub repository should contain:

1. A documented and reusable architecture.
2. A structured chess knowledge database.
3. An opening, tactics, strategy and endgame reference collection.
4. A significantly faster game-analysis pipeline.
5. An integrated engine-analysis interface.
6. An improved chess coach.
7. A structured chess feature extraction system.
8. The PCA research implementation and experimental results.
9. Comparisons against alternative feature representations.
10. A blind puzzle-understanding benchmark.
11. Puzzle performance and difficulty reports.
12. Full-game analysis benchmarks.
13. Automated tests.
14. Research and technical documentation.
15. An independent audit report.
16. A prioritised list of future improvements.

### Final report format

When finished, provide:

**A. What existed before**
- Original architecture and functionality.

**B. What was built**
- New functionality.
- Reused infrastructure.
- Significant architectural changes.

**C. Research findings**
- PCA findings.
- Alternative approaches.
- Chess knowledge findings.
- Engine-analysis findings.

**D. Performance**
- Analysis speed before and after.
- Benchmark results.
- Puzzle-solving performance.
- Explanation accuracy.

**E. Independent audit**
- Auditor's conclusions.
- Agreements and disagreements.
- Identified weaknesses.
- Corrections made.

**F. Remaining limitations**
- What still does not work.
- What cannot yet be reliably achieved.
- What requires additional data or research.

**G. Next steps**
- Prioritised roadmap based on actual findings.

---

# 14. Non-negotiable principles

1. Do not assume previous work is correct.
2. Do not discard previous work without investigating it.
3. Reuse existing infrastructure whenever appropriate.
4. Do not confuse engine move prediction with chess understanding.
5. Do not evaluate explanations solely by matching Stockfish's first move.
6. Do not claim that PCA works without experimental evidence.
7. Do not train and evaluate on the same puzzle positions without explicitly accounting for leakage.
8. Do not invent benchmark results.
9. Do not claim an independent audit took place unless a genuinely separate agent performed it.
10. Document negative results as carefully as positive results.
11. Preserve reproducibility.
12. Prioritise objective validation over impressive demonstrations.
13. Keep the system modular so individual components can be replaced or improved.
14. Never sacrifice correctness merely to make the system faster.
15. Be explicit about uncertainty.

## Final objective

The ultimate goal is to create a system that can look at a chess position, understand the relevant engine information, recognise the underlying chess concepts, identify the strategic or tactical idea and explain it in a way that a human chess player can understand.

It should be able to do this without simply memorising expected moves or reproducing existing annotations.

We want to investigate whether the combination of chess engines, structured chess knowledge, statistical methods such as PCA and LLM reasoning can produce something that goes beyond conventional engine analysis.

**Start by auditing the existing GitHub repository. Build on what is already there, establish the research foundation, and proceed through the phases systematically.**

Do not stop after producing a roadmap. Execute the work, implement the components, run the experiments and tests, and deliver the results.

If a task cannot be completed because of access, infrastructure, licensing or resource limitations, document exactly what is missing, what was attempted and what is needed to continue.

The final result must be a working, tested and independently scrutinised project, not merely a collection of promising ideas.