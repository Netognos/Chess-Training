// Training curriculum: 7 pillars × themes × 10 levels, as data.
// Phase 1 (curriculum + mapping proposal). No puzzles are stored here: puzzle records are
// imported later, after the mapping below has been reviewed and approved.
//
// Educational reference: the Steps Method (Stappenmethode, Brunia & van Wijgerden), steps 1–6.
// Only lesson TITLES are referenced (as a map of what is taught when); no exercises,
// diagrams or texts from the books are used.

export const CURRICULUM_VERSION = 1;

// ---------------------------------------------------------------- levels
// Starting bands from the brief. Not playing ratings: a level says how hard an exercise is.
export const LEVELS = [
  { level: 1, min: 0, max: 799, label: "Level 1", steps: [1] },
  { level: 2, min: 800, max: 999, label: "Level 2", steps: [1, 2] },
  { level: 3, min: 1000, max: 1199, label: "Level 3", steps: [2] },
  { level: 4, min: 1200, max: 1399, label: "Level 4", steps: [2, 3] },
  { level: 5, min: 1400, max: 1549, label: "Level 5", steps: [3] },
  { level: 6, min: 1550, max: 1699, label: "Level 6", steps: [3, 4] },
  { level: 7, min: 1700, max: 1849, label: "Level 7", steps: [4, 5] },
  { level: 8, min: 1850, max: 1999, label: "Level 8", steps: [5, 6] },
  { level: 9, min: 2000, max: 2199, label: "Level 9", steps: [6] },
  { level: 10, min: 2200, max: 9999, label: "Level 10", steps: [6] },
];
export const levelOfRating = (r) => (LEVELS.find((l) => r >= l.min && r <= l.max) || LEVELS[LEVELS.length - 1]).level;

// ---------------------------------------------------------------- Steps Method (lesson titles only)
// step → lessons, each with the theme ids it introduces or extends
export const CHESS_STEPS = {
  1: { rating: "up to ~800", lessons: [
    ["The board and pieces", []], ["How the pieces move", []], ["Attack and capture", ["hanging"]], ["The pawn", ["promotion-pawn"]],
    ["Defending", ["defensive"]], ["Check", ["mating"]], ["Mate (1)", ["mating"]], ["Mate (2)", ["mating"]], ["Castling", ["castling"]],
    ["The profitable exchange", ["hanging", "exchanges"]], ["The twofold attack", ["fork"]], ["Draw", ["stalemate"]],
    ["Mating with the queen", ["basic-mates"]], ["Taking en passant", []], ["The notation", []]] },
  2: { rating: "up to ~1000–1200", lessons: [
    ["Activity of pieces", ["activity"]], ["Double attack: queen (1)", ["fork"]], ["Double attack: queen (2)", ["fork"]], ["The pin", ["pin"]],
    ["Elimination of the defence", ["remove-defender"]], ["The 3 golden rules", ["principles", "development", "centre"]], ["Mate in two", ["mating", "calculation"]],
    ["Double attack: knight", ["fork"]], ["Mating with the rook", ["basic-mates"]], ["Double attack: RBQK", ["fork"]], ["Discovered attack", ["discovered"]],
    ["Defending against mate", ["defensive"]], ["The short notation", []]] },
  3: { rating: "up to ~1400–1600", lessons: [
    ["Finishing the opening", ["development", "king-safety-op", "transition-mg"]], ["Discovered and double check", ["discovered", "double-check"]],
    ["Attack on a pinned piece", ["pin"]], ["Mate in two (access)", ["mating", "castled-king"]], ["The square of the pawn", ["pawn-race", "passed"]],
    ["Eliminating the defence", ["remove-defender"]], ["Defending against the double attack", ["defensive"]], ["Mini plan", ["mini-plans"]], ["Draw", ["stalemate", "perpetual"]],
    ["X-ray", ["xray"]], ["The opening", ["principles", "opening-mistakes"]], ["Defending against the pin", ["defensive", "pin"]], ["Mobility", ["activity", "restrict"]],
    ["Key squares (1)", ["key-squares-p", "key-squares-e"]], ["Pinned pieces", ["pin"]], ["Threats", ["prophylaxis", "defensive"]], ["Key squares (2)", ["key-squares-p", "key-squares-e"]]] },
  4: { rating: "up to ~1600–1750", lessons: [
    ["Opening advantage", ["development-adv", "opening-tactics"]], ["Interfering", ["interference"]], ["Luring", ["decoy"]], ["Blocking", ["remove-defender", "interference"]],
    ["Thinking ahead", ["calculation"]], ["Placing the front and back piece", ["pin", "skewer"]], ["The passed pawn", ["passed"]], ["Eliminating the defence", ["remove-defender"]],
    ["The magnet", ["decoy", "king-attack"]], ["Weak pawns", ["isolated", "doubled", "backward", "weaknesses"]], ["Material advantage", ["material-adv", "conversion"]],
    ["Chasing and aiming", ["fork", "decoy"]], ["Attack on the king", ["king-attack", "castled-king"]], ["Seventh rank", ["seventh"]], ["Endgame strategy", ["kp-endings", "conversion"]],
    ["Clearing", ["clearance"]], ["Queen against pawn", ["queen-endings"]]] },
  5: { rating: "up to ~1750–1900", lessons: [
    ["Material and time", ["development-adv", "initiative"]], ["Mate", ["mating", "combinations"]], ["Breakthrough", ["breakthrough"]], ["Using pawns", ["pawn-breaks", "majority"]],
    ["Pawn race", ["pawn-race"]], ["Seventh rank", ["seventh"]], ["Discovered attack", ["discovered"]], ["Pin", ["pin"]], ["The opening", ["opening-structures", "move-orders"]],
    ["Rook against pawn", ["rook-vs-pawn"]], ["Strong square", ["strong-squares", "outposts"]], ["Defending", ["defensive", "positional-defence"]], ["Rook ending", ["rook-endings", "lucena", "philidor"]],
    ["Attack on the king", ["king-attack", "castled-king"]], ["Open file", ["open-files"]], ["Draw", ["fortress", "perpetual", "stalemate"]]] },
  6: { rating: "up to ~2100", lessons: [
    ["The king in the middle", ["king-safety-op", "king-attack"]], ["The passed pawn", ["passed", "outside-passed"]], ["Strategy", ["planning", "evaluation"]], ["Mobility", ["activity", "restrict"]],
    ["Draw", ["fortress", "perpetual", "defensive-endings"]], ["The opening", ["preparation", "repertoire"]], ["Tactics", ["combinations", "calculation"]], ["Pawn ending", ["kp-endings", "triangulation", "zugzwang-p"]],
    ["Bishop or knight?", ["b-vs-n", "good-bad"]], ["King's attack", ["king-attack", "castled-king"]], ["Advantage in the ending", ["conversion"]], ["Bishops", ["bishop-endings", "good-bad"]],
    ["Defending", ["defence-vs-attack", "positional-defence"]], ["Rook endgame", ["rook-endings"]]] },
};

// ---------------------------------------------------------------- pillars and themes
// t(id, name, [minLevel, maxLevel], sources)
//   lichess: Lichess puzzle tags that make a puzzle belong here (see LICHESS_MAP for precedence)
//   source:  where exercises come from when Lichess doesn't cover it ("lichess", "generated", "own-games", "curated", "scenario")
const t = (id, name, lv, source, extra = {}) => ({ id, name, levels: lv, source, ...extra });

export const PILLARS = [
  { id: "tactics", name: "Tactics", icon: "⚔", themes: [
    t("hanging", "Hanging pieces", [1, 3], ["lichess"], { lichess: ["hangingPiece"], note: "Added: Steps 1 'attack and capture' / 'profitable exchange'. Not in the brief's list; proposed as the first tactics theme." }),
    t("fork", "Double attack / Fork", [1, 9], ["lichess"], { lichess: ["fork"] }),
    t("pin", "Pin", [2, 9], ["lichess"], { lichess: ["pin"] }),
    t("skewer", "Skewer", [3, 9], ["lichess"], { lichess: ["skewer"] }),
    t("discovered", "Discovered attack", [3, 9], ["lichess"], { lichess: ["discoveredAttack", "discoveredCheck"] }),
    t("double-check", "Double check", [4, 9], ["lichess"], { lichess: ["doubleCheck"] }),
    t("deflection", "Deflection", [4, 10], ["lichess"], { lichess: ["deflection"] }),
    t("interference", "Interference", [5, 10], ["lichess"], { lichess: ["interference"] }),
    t("clearance", "Clearance", [6, 10], ["lichess"], { lichess: ["clearance"] }),
    t("zwischenzug", "Zwischenzug", [5, 10], ["lichess"], { lichess: ["intermezzo"] }),
    t("remove-defender", "Removing the defender", [3, 10], ["lichess"], { lichess: ["capturingDefender"] }),
    t("decoy", "Decoy / Luring", [5, 10], ["lichess"], { lichess: ["attraction"] }),
    t("trapping", "Trapping pieces", [3, 9], ["lichess"], { lichess: ["trappedPiece"] }),
    t("sacrifice", "Tactical sacrifice", [5, 10], ["lichess"], { lichess: ["sacrifice"], note: "Lichess 'sacrifice' is almost always combined with a motif: primary only when no motif tag is present." }),
    t("mating", "Mating patterns", [1, 10], ["lichess"], { lichess: ["mateIn1", "mateIn2", "mateIn3", "mateIn4", "mateIn5", "backRankMate", "smotheredMate", "anastasiaMate", "arabianMate", "bodenMate", "doubleBishopMate", "dovetailMate", "hookMate", "epauletteMate", "operaMate", "pillsburysMate", "morphysMate", "vukovicMate", "killBoxMate", "balestraMate", "blindSwineMate", "cornerMate", "swallowstailMate", "triangleMate"] }),
    t("combinations", "Tactical combinations", [5, 10], ["lichess"], { lichess: [], note: "Puzzles with 2+ motif tags and length long/veryLong." }),
    t("defensive", "Defensive tactics", [2, 10], ["lichess"], { lichess: ["defensiveMove"] }),
    t("calculation", "Calculation", [4, 10], ["lichess", "curated"], { lichess: [], note: "long/veryLong puzzles; plus the app's existing deep-calculation test positions." }),
    t("xray", "X-ray attack", [5, 10], ["lichess"], { lichess: ["xRayAttack"] }),
    t("promotion", "Promotion tactics", [2, 9], ["lichess"], { lichess: ["promotion", "underPromotion"] }),
  ] },
  { id: "strategy", name: "Strategy", icon: "♟", themes: [
    t("evaluation", "Position evaluation", [5, 10], ["generated", "curated"]),
    t("prophylaxis", "Prophylaxis", [6, 10], ["curated", "generated"]),
    t("activity", "Piece activity", [2, 9], ["generated", "curated"]),
    t("coordination", "Piece coordination", [5, 10], ["generated"]),
    t("strong-squares", "Strong and weak squares", [5, 10], ["generated", "curated"]),
    t("weaknesses", "Weaknesses", [5, 10], ["generated"]),
    t("structure-eval", "Pawn structure evaluation", [6, 10], ["generated", "curated"]),
    t("initiative", "Initiative", [6, 10], ["generated", "curated"]),
    t("space", "Space advantage", [6, 10], ["generated", "curated"]),
    t("material-adv", "Material advantage", [4, 8], ["lichess", "generated"], { lichess: [], note: "Lichess endgame puzzles with goal 'crushing' and no motif tag." }),
    t("positional-sac", "Positional sacrifices", [8, 10], ["curated"]),
    t("planning", "Strategic planning", [7, 10], ["curated"]),
    t("mini-plans", "Mini-plans", [5, 8], ["curated", "generated"]),
    t("improving", "Improving piece placement", [4, 9], ["generated"], { lichess: [], note: "Lichess 'quietMove' without other motif is a candidate source." }),
    t("long-term", "Long-term advantages", [7, 10], ["curated"]),
    t("restrict", "Restricting opponent activity", [6, 10], ["generated", "curated"]),
    t("create-weak", "Creating weaknesses", [7, 10], ["generated", "curated"]),
    t("positional-defence", "Positional defence", [7, 10], ["curated"]),
  ] },
  { id: "pawns", name: "Pawns", icon: "♙", themes: [
    t("passed", "Passed pawns", [3, 10], ["lichess", "generated"], { lichess: ["advancedPawn"] }),
    t("isolated", "Isolated pawns", [6, 10], ["generated"]),
    t("doubled", "Doubled pawns", [5, 9], ["generated"]),
    t("backward", "Backward pawns", [6, 10], ["generated"]),
    t("connected", "Connected pawns", [4, 9], ["generated"]),
    t("chains", "Pawn chains", [5, 9], ["generated", "curated"]),
    t("majority", "Pawn majorities", [6, 10], ["generated", "tablebase"]),
    t("pawn-breaks", "Pawn breaks", [6, 10], ["generated", "curated"]),
    t("breakthrough", "Pawn breakthroughs", [5, 9], ["tablebase", "curated", "lichess"], { lichess: [], note: "Pawn endgame + advancedPawn + sacrifice in Lichess; plus the app's breakthrough drill." }),
    t("pawn-race", "Pawn races", [3, 8], ["tablebase", "lichess"], { lichess: [], note: "pawnEndgame + promotion/advancedPawn" }),
    t("promotion-pawn", "Pawn promotion", [1, 5], ["lichess", "tablebase"]),
    t("pawn-sac", "Pawn sacrifices", [6, 10], ["curated"]),
    t("islands", "Pawn islands", [5, 9], ["generated"]),
    t("pawn-endings", "Pawn endings", [3, 10], ["lichess", "tablebase"], { lichess: ["pawnEndgame"] }),
    t("opposition-p", "Opposition", [3, 8], ["tablebase", "curated"]),
    t("key-squares-p", "Key squares", [4, 8], ["tablebase", "curated"]),
    t("zugzwang-p", "Zugzwang", [5, 10], ["lichess", "tablebase"], { lichess: ["zugzwang"], note: "Only with pawnEndgame; other zugzwang puzzles go to Endgame." }),
    t("outside-passed", "Outside passed pawns", [5, 9], ["tablebase", "curated"]),
  ] },
  { id: "opening", name: "Opening", icon: "📖", themes: [
    t("principles", "Opening principles", [1, 5], ["curated", "own-games"]),
    t("development", "Development", [1, 5], ["curated", "own-games"]),
    t("centre", "Centre control", [1, 5], ["curated"]),
    t("king-safety-op", "King safety", [2, 7], ["lichess", "own-games"], { lichess: [], note: "opening + exposedKing" }),
    t("castling", "Castling", [1, 4], ["lichess", "curated"], { lichess: ["castling"] }),
    t("traps", "Opening traps", [2, 8], ["lichess", "curated"], { lichess: [], note: "opening + short + crushing/mate within the first 12 moves" }),
    t("opening-tactics", "Opening tactics", [2, 9], ["lichess"], { lichess: ["attackingF2F7"], note: "Any motif with the 'opening' phase tag lands here (proposal, see review notes)." }),
    t("opening-mistakes", "Opening mistakes", [2, 8], ["own-games"]),
    t("preparation", "Opening preparation", [7, 10], ["own-games", "explorer"]),
    t("repertoire", "Repertoire", [4, 10], ["own-games", "explorer"]),
    t("move-orders", "Move orders", [6, 10], ["explorer", "curated"]),
    t("opening-structures", "Opening structures", [6, 10], ["curated", "generated"]),
    t("development-adv", "Development advantage", [4, 9], ["lichess", "generated"]),
    t("transition-mg", "Transition to middlegame", [5, 10], ["generated", "curated"]),
  ] },
  { id: "middlegame", name: "Middlegame", icon: "♞", themes: [
    t("king-attack", "King attacks", [4, 10], ["lichess"], { lichess: ["kingsideAttack", "queensideAttack", "exposedKing"] }),
    t("king-safety-mg", "King safety", [3, 9], ["generated", "own-games"]),
    t("attack-defence", "Attacking and defending", [5, 10], ["lichess", "curated"]),
    t("coordination-mg", "Piece coordination", [5, 10], ["generated"]),
    t("open-files", "Open files", [5, 9], ["generated", "curated"]),
    t("seventh", "Seventh rank", [5, 9], ["generated", "lichess"]),
    t("outposts", "Outposts", [5, 9], ["generated"]),
    t("rook-activity", "Rook activity", [5, 9], ["generated"]),
    t("exchanges", "Exchanges", [2, 9], ["generated", "curated"]),
    t("good-bad", "Good and bad pieces", [6, 10], ["generated", "curated"]),
    t("space-mg", "Space", [6, 10], ["generated"]),
    t("initiative-mg", "Initiative", [6, 10], ["generated", "curated"]),
    t("counterplay", "Counterplay", [7, 10], ["curated"]),
    t("castled-king", "Attack against castled king", [4, 10], ["lichess"], { lichess: [], note: "middlegame + kingsideAttack + mate/sacrifice" }),
    t("defence-vs-attack", "Defence against attacks", [5, 10], ["lichess", "curated"], { lichess: [], note: "middlegame + defensiveMove" }),
    t("transition-eg", "Transition to endgame", [6, 10], ["generated", "curated"]),
  ] },
  { id: "endgame", name: "Endgame", icon: "♔", themes: [
    t("kp-endings", "King and pawn endings", [2, 10], ["lichess", "tablebase", "drills"], { lichess: ["pawnEndgame"], note: "Shared with Pawns: technique/king positions here, pawn play in Pawns." }),
    t("rook-endings", "Rook endings", [4, 10], ["lichess", "tablebase", "drills"], { lichess: ["rookEndgame"] }),
    t("queen-endings", "Queen endings", [5, 10], ["lichess", "tablebase"], { lichess: ["queenEndgame", "queenRookEndgame"] }),
    t("bishop-endings", "Bishop endings", [6, 10], ["lichess", "tablebase"], { lichess: ["bishopEndgame"] }),
    t("knight-endings", "Knight endings", [6, 10], ["lichess", "tablebase"], { lichess: ["knightEndgame"] }),
    t("b-vs-n", "Bishop versus knight", [7, 10], ["tablebase", "curated"]),
    t("rook-vs-pawn", "Rook versus pawn", [6, 10], ["tablebase", "drills"]),
    t("rp-vs-r", "Rook and pawn versus rook", [6, 10], ["tablebase", "drills"]),
    t("opposition-e", "Opposition", [3, 8], ["tablebase", "drills"]),
    t("key-squares-e", "Key squares", [4, 8], ["tablebase", "drills"]),
    t("zugzwang-e", "Zugzwang", [5, 10], ["lichess", "tablebase"], { lichess: ["zugzwang"] }),
    t("triangulation", "Triangulation", [7, 10], ["tablebase", "drills"]),
    t("lucena", "Lucena position", [6, 9], ["tablebase", "drills"]),
    t("philidor", "Philidor position", [6, 9], ["tablebase", "drills"]),
    t("fortress", "Fortresses", [8, 10], ["curated", "tablebase"]),
    t("stalemate", "Stalemate resources", [3, 10], ["lichess", "tablebase"], { lichess: [], note: "Lichess goal 'equality' in an endgame where the solution leaves no legal move = stalemate (checked on import)." }),
    t("perpetual", "Perpetual check", [4, 10], ["lichess"], { lichess: [], note: "goal 'equality' + repeated checks in the solution (checked on import)." }),
    t("conversion", "Conversion of advantages", [5, 10], ["lichess", "own-games"]),
    t("defensive-endings", "Defensive endgames", [6, 10], ["tablebase", "lichess"]),
    t("basic-mates", "Basic mating techniques", [1, 4], ["tablebase", "drills", "lessons"]),
  ] },
  { id: "time", name: "Time", icon: "⏱", note: "Practical scenarios, not ordinary puzzles.", themes: [
    t("time-management", "Time management", [3, 10], ["scenario", "own-games"]),
    t("clock-awareness", "Clock awareness", [2, 8], ["scenario"]),
    t("time-allocation", "Time allocation", [4, 10], ["scenario", "own-games"]),
    t("time-pressure", "Playing under time pressure", [3, 10], ["scenario"], { note: "Timed solving of easy positions (speed rounds)." }),
    t("decisions-pressure", "Decision-making under time pressure", [5, 10], ["scenario"]),
    t("avoid-calc", "Avoiding unnecessary calculations", [5, 10], ["scenario"], { note: "Positions with one obvious move: the score rewards answering fast." }),
    t("practical-blitz", "Practical decisions in blitz and rapid", [4, 10], ["scenario", "own-games"]),
    t("critical", "Recognising critical positions", [6, 10], ["scenario", "own-games"], { note: "Is this the moment to think long? Built from own games where the eval swings." }),
    t("time-advantage", "Managing time advantages", [5, 10], ["scenario"]),
  ] },
];

export const THEME_INDEX = Object.fromEntries(PILLARS.flatMap((p) => p.themes.map((th) => [th.id, { ...th, pillar: p.id }])));

// ---------------------------------------------------------------- Lichess tag map
// Every official Lichess puzzle theme (lila PuzzleTheme.scala) is listed exactly once.
// kind: motif (decides the primary theme), mate, phase (decides the pillar only when no motif), special,
//       meta (used for level/quality only: length, goal, origin)
export const LICHESS_MAP = {
  // motifs, in precedence order (first match = primary theme; others = secondary)
  doubleCheck: { kind: "motif", theme: "double-check", rank: 1 },
  smotheredMate: { kind: "mate", theme: "mating", rank: 2 }, backRankMate: { kind: "mate", theme: "mating", rank: 2 },
  anastasiaMate: { kind: "mate", theme: "mating", rank: 2 }, arabianMate: { kind: "mate", theme: "mating", rank: 2 }, bodenMate: { kind: "mate", theme: "mating", rank: 2 },
  doubleBishopMate: { kind: "mate", theme: "mating", rank: 2 }, dovetailMate: { kind: "mate", theme: "mating", rank: 2 }, hookMate: { kind: "mate", theme: "mating", rank: 2 },
  epauletteMate: { kind: "mate", theme: "mating", rank: 2 }, operaMate: { kind: "mate", theme: "mating", rank: 2 }, pillsburysMate: { kind: "mate", theme: "mating", rank: 2 },
  morphysMate: { kind: "mate", theme: "mating", rank: 2 }, vukovicMate: { kind: "mate", theme: "mating", rank: 2 }, killBoxMate: { kind: "mate", theme: "mating", rank: 2 },
  balestraMate: { kind: "mate", theme: "mating", rank: 2 }, blindSwineMate: { kind: "mate", theme: "mating", rank: 2 }, cornerMate: { kind: "mate", theme: "mating", rank: 2 },
  swallowstailMate: { kind: "mate", theme: "mating", rank: 2 }, triangleMate: { kind: "mate", theme: "mating", rank: 2 },
  interference: { kind: "motif", theme: "interference", rank: 3 }, clearance: { kind: "motif", theme: "clearance", rank: 3 },
  deflection: { kind: "motif", theme: "deflection", rank: 3 }, attraction: { kind: "motif", theme: "decoy", rank: 3 },
  intermezzo: { kind: "motif", theme: "zwischenzug", rank: 3 }, xRayAttack: { kind: "motif", theme: "xray", rank: 3 },
  capturingDefender: { kind: "motif", theme: "remove-defender", rank: 4 }, skewer: { kind: "motif", theme: "skewer", rank: 4 },
  discoveredAttack: { kind: "motif", theme: "discovered", rank: 4 }, discoveredCheck: { kind: "motif", theme: "discovered", rank: 4 },
  pin: { kind: "motif", theme: "pin", rank: 4 }, fork: { kind: "motif", theme: "fork", rank: 4 },
  trappedPiece: { kind: "motif", theme: "trapping", rank: 5 }, zugzwang: { kind: "motif", theme: "zugzwang-e", rank: 5 },
  promotion: { kind: "motif", theme: "promotion", rank: 5 }, underPromotion: { kind: "motif", theme: "promotion", rank: 5 },
  defensiveMove: { kind: "motif", theme: "defensive", rank: 6 },
  attackingF2F7: { kind: "motif", theme: "opening-tactics", rank: 6 },
  hangingPiece: { kind: "motif", theme: "hanging", rank: 7 },
  sacrifice: { kind: "motif", theme: "sacrifice", rank: 8 },
  quietMove: { kind: "motif", theme: "improving", rank: 9, weak: true },
  advancedPawn: { kind: "motif", theme: "passed", rank: 9, weak: true },
  kingsideAttack: { kind: "motif", theme: "king-attack", rank: 9, weak: true }, queensideAttack: { kind: "motif", theme: "king-attack", rank: 9, weak: true },
  exposedKing: { kind: "motif", theme: "king-attack", rank: 9, weak: true },
  // mates by length (theme "mating" when no named pattern)
  mate: { kind: "mate", theme: "mating", rank: 2 }, mateIn1: { kind: "mate", theme: "mating", rank: 2 }, mateIn2: { kind: "mate", theme: "mating", rank: 2 },
  mateIn3: { kind: "mate", theme: "mating", rank: 2 }, mateIn4: { kind: "mate", theme: "mating", rank: 2 }, mateIn5: { kind: "mate", theme: "mating", rank: 2 },
  // phases
  opening: { kind: "phase", pillar: "opening" }, middlegame: { kind: "phase", pillar: "middlegame" }, endgame: { kind: "phase", pillar: "endgame" },
  pawnEndgame: { kind: "phase", pillar: "endgame", theme: "kp-endings" }, rookEndgame: { kind: "phase", pillar: "endgame", theme: "rook-endings" },
  bishopEndgame: { kind: "phase", pillar: "endgame", theme: "bishop-endings" }, knightEndgame: { kind: "phase", pillar: "endgame", theme: "knight-endings" },
  queenEndgame: { kind: "phase", pillar: "endgame", theme: "queen-endings" }, queenRookEndgame: { kind: "phase", pillar: "endgame", theme: "queen-endings" },
  // special moves
  castling: { kind: "special", theme: "castling" }, enPassant: { kind: "special", theme: null },
  // meta (no theme)
  oneMove: { kind: "length", plies: 1 }, short: { kind: "length", plies: 2 }, long: { kind: "length", plies: 3 }, veryLong: { kind: "length", plies: 4 },
  equality: { kind: "goal" }, advantage: { kind: "goal" }, crushing: { kind: "goal" },
  master: { kind: "origin" }, masterVsMaster: { kind: "origin" }, superGM: { kind: "origin" },
  mix: { kind: "ignore" }, collinearMove: { kind: "ignore" }, checkFirst: { kind: "ignore" },
};

// ---------------------------------------------------------------- deterministic classification
// Input: one Lichess puzzle row ({ id, fen, moves, rating, ratingDeviation, popularity, nbPlays, themes: [] })
// Output: { pillar, theme, secondary: [], level, confidence, reasons } — or { rejected: reason } when uncertain.
export const QUALITY = { minPlays: 300, maxRatingDeviation: 90, minPopularity: 60 };

export function classifyLichess(row) {
  const tags = row.themes || [];
  const unknown = tags.filter((x) => !LICHESS_MAP[x]);
  if (unknown.length) return { rejected: `unknown tag(s): ${unknown.join(",")}` };
  if ((row.nbPlays ?? 0) < QUALITY.minPlays) return { rejected: "too few plays" };
  if ((row.ratingDeviation ?? 999) > QUALITY.maxRatingDeviation) return { rejected: "rating not settled" };
  if ((row.popularity ?? -100) < QUALITY.minPopularity) return { rejected: "low popularity" };
  const has = (x) => tags.includes(x);
  const motifs = tags.map((x) => ({ x, ...LICHESS_MAP[x] })).filter((m) => m.kind === "motif" || m.kind === "mate").sort((a, b) => a.rank - b.rank);
  const phase = tags.map((x) => LICHESS_MAP[x]).find((m) => m.kind === "phase" && m.theme) || tags.map((x) => LICHESS_MAP[x]).find((m) => m.kind === "phase");
  const len = Math.max(0, ...tags.map((x) => LICHESS_MAP[x].plies || 0));
  const strong = motifs.filter((m) => !m.weak);
  const reasons = [];
  let theme = null, pillar = null;

  // 1. special cases that move a puzzle out of Tactics
  if (has("zugzwang") && has("pawnEndgame")) { theme = "zugzwang-p"; reasons.push("zugzwang in a pawn ending → Pawns"); }
  else if (has("opening") && strong.length && !strong.some((m) => m.kind === "mate")) { theme = "opening-tactics"; reasons.push("tactic in the opening phase → Opening"); }
  else if (has("castling") && !strong.length) { theme = "castling"; reasons.push("castling is the point"); }
  // only a defensive move in an endgame: endgame defence, not a tactic
  else if (phase?.pillar === "endgame" && strong.length === 1 && strong[0].x === "defensiveMove") { theme = "defensive-endings"; reasons.push("defensive move in an endgame → Endgame"); }
  // 2. the strongest motif decides
  else if (strong.length) {
    const named = strong.find((m) => m.kind === "mate" && !/^mate(In\d)?$/.test(m.x));
    theme = (named || strong[0]).theme; reasons.push(`motif: ${(named || strong[0]).x}`);
    if (strong.filter((m) => m.kind === "motif").length >= 2 && len >= 3 && theme !== "mating") { theme = "combinations"; reasons.push("2+ motifs in a long line → combination"); }
  }
  // 3. no strong motif: phase + weak motif
  else if (phase && phase.theme) { theme = phase.theme; reasons.push(`endgame type: ${tags.find((x) => LICHESS_MAP[x] === phase)}`); }
  else if (motifs.length) { theme = motifs[0].theme; reasons.push(`weak motif only: ${motifs[0].x}`); }
  else if (len >= 3) { theme = "calculation"; reasons.push("long line without a tagged motif"); }
  if (!theme) return { rejected: "no usable theme (would be a forced guess)" };
  pillar = THEME_INDEX[theme].pillar;

  // secondary themes: every other mapped theme, plus the endgame type
  const same = { "zugzwang-p": "zugzwang-e", "kp-endings": "pawn-endings" };
  const secondary = [...new Set([...motifs.map((m) => m.theme), ...(phase?.theme ? [phase.theme] : [])].filter((x) => x && x !== theme && same[theme] !== x && !(theme === "defensive-endings" && x === "defensive")))];

  // level: source rating first, then adjust for what makes it harder or easier than its rating says
  let level = levelOfRating(row.rating);
  if (len >= 4 && level < 10) { level++; reasons.push("very long line: +1 level"); }
  if (len === 1 && has("mateIn1") && level > 1) { level--; reasons.push("mate in one: −1 level"); }
  const th = THEME_INDEX[theme];
  if (level < th.levels[0]) reasons.push(`below the theme's usual range (${th.levels.join("–")})`);
  const confidence = strong.length && !secondary.length ? "high" : strong.length ? "medium" : "low";
  return { pillar, theme, secondary, level, confidence, reasons };
}
