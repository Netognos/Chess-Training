# Mathematical framework

Notation: position *p*, side to move *stm(p)*, root position *p₀* with mover *R*.

## 1. Perspectives (the #1 source of bugs)

| Quantity | Native perspective | Convert to root mover R |
|---|---|---|
| NNUE eval, search score, accumulator `l1` | side to move | multiply by σ(p) = +1 if stm(p)=R else −1 |
| Classical SF 15.1 terms | White | multiply by +1 if R=White else −1 |
| Features `<name>_diff` (us − them) | side to move | multiply by σ(p) |

Only *difference* concepts are tracked along lines, because they convert by a sign flip.
NNUE accumulator layout: `l1[0:1536]` = side to move's half, `l1[1536:3072]` = opponent's half.

## 2. Classical term blending (SF 15.1)

phase = clamp((NPM − 3915) · 128 / (15258 − 3915), 0, 128), where NPM = non-pawn material (N 781, B 825, R 1276, Q 2538).

term_blended = (MG · phase + EG · (128 − phase)) / 128  (pawn units; ignores SF's endgame scale factor).

## 3. Activation matrices

For layer L ∈ {l1 (3072), l2 (30), ac1 (32)}: **X** ∈ ℝ^(n×d), one row per position.
Analyse per NNUE bucket b = ⌊(pieces − 1)/4⌋ when using layers after `l1`. Those layers belong to 8 separate sub-networks, so pooling them mixes different functions.
Standardise columns on the training split: x̃ = (x − μ_train)/σ_train.

## 4. PCA (exploration only)

X̃ = UΣVᵀ. Component k: direction v_k, score t_k = X̃ v_k, explained ratio λ_k / Σλ.

**Stability:** split the *games* into halves A and B, fit PCA on each, then match components with the Hungarian algorithm on |cos(v_i^A, v_j^B)|. Only interpret components with matched |cos| ≥ 0.8.
(Demo: PC1 0.97, PC2 0.94, PC3–5 ≈ 0.75, PC6+ < 0.6.)

**Partial correlation** (concept c, controls Z = material, piece count):
r(t_k, c | Z) = corr(t_k − Ẑβ₁, c − Ẑβ₂), with each side regressed on Z first.

**Mutual information** I(t_k; c) is estimated with k-NN (sklearn) and catches non-linear links.

## 5. Concept probes → concept directions (main tool)

Ridge: w_c = argmin_w ‖y_c − X̃w‖² + α‖w‖², with α chosen by cross-validation.
**Concept score** of any position: s_c(x) = w_c · (x − μ)/σ + b.
This replaces the raw PCA axes: one direction per concept, with a single meaning.

Reported per probe (all on held-out **test games**):

* R²_test
* 95% CI from a **cluster bootstrap** that resamples games, not positions
* R²_controls: the concept predicted from controls only
* ΔR² = R²(X + controls) − R²(controls): what the network adds beyond material
* R²_shuffled: the probe trained on shuffled labels (must be ≈ 0)

**Counterfactual agreement** over N single edits (remove a piece, move a pawn):
A_c = (1/N) Σ 𝟙[sign(Δs_c) = sign(Δf_c)], counting only edits where the measured feature changes, |Δf_c| ≥ 0.5.
(Demo: mobility probe A = 0.85.)

## 6. Evidence levels

| Level | Rule |
|---|---|
| verified | R²_test ≥ 0.5, CI_low ≥ 0.4, ΔR² ≥ 0.05, **and** A_c ≥ 0.8 |
| probable | R²_test ≥ 0.25, CI_low ≥ 0.15 |
| weak | R²_test ≥ 0.10 |
| rejected / unidentified | otherwise |

Thresholds are starting values. Recalibrate them once the real dataset exists (100k+ positions).

## 7. Classical ↔ neural mapping (CCA)

max_(a,b) corr(aᵀ X_pca, bᵀ C), where C = classical term vector. Fit on train, report canonical correlations on test, and inspect b (classical loadings) to see which term mixes the network encodes together.
(Demo: test canonical correlations 0.88, 0.75, 0.57, 0.34.)

## 8. Discovery of unfamiliar patterns

Sparse coding: min_(D,A) ‖X̃ − AD‖² + λ‖A‖₁ (MiniBatchDictionaryLearning, CPU).
Sparse autoencoder (GPU/Colab): h = ReLU(W_e x + b_e), x̂ = W_d h, loss = ‖x − x̂‖² + λ‖h‖₁.
Protocol for a component or atom *j*:

1. Take the top-k activating positions (one per game).
2. Compute Cohen's d of every feature, top-10% vs bottom-10%.
3. Make counterfactual edits on the recurring pattern.
4. Write a provisional label.
5. Validate on new games.

## 9. Variation deltas

For a line p₀ … p_K, in the root perspective: Δ_c(k) = c(p_k) − c(p₀), standardised as z_c(k) = Δ_c(k) / σ_c (σ_c = dataset std).

**Quiet endpoint** K* = last ply that (a) was not reached by a capture, (b) is not check, and (c) is not followed by a PV capture. Use Δ_c(K*), not Δ_c(K), so a line cut off mid-exchange doesn't fake a material or structure swing.

**Sustained change:** Δ_c(K*) ≠ 0, sign(Δ_c(3)) = sign(Δ_c(K*)) and |Δ_c(3)| ≥ ½|Δ_c(K*)|.

## 10. Move classification

| Tag | Test |
|---|---|
| tactical | \|G\| ≥ 150 cp, where G = E_search(p₁) − E_static(p₁) |
| sacrifice | min_(k≤3) ΔMaterial(k) ≤ −2 and score ≥ best − 50 cp |
| wins_material | ΔMaterial(K*) ≥ +2 |
| mating_attack | PV ends in our mate |
| prevents_threat | T = E(move) − E(pass) ≥ 75 cp, where E(pass) comes from the **null-move** search |
| positional | none of the above |

Primary reason, in this order: mate > material > sacrifice > tactical > prevention > positional.

**Concepts protected by the move** (prophylaxis): c qualifies if z_c(threat line, ≤3 plies) ≤ −1 **and** z_c(move, 3) − z_c(threat) ≥ 1.
**Null-move caveats:** not allowed in check. In zugzwang endgames passing can be the best option, so flag those positions (for example few pieces with T < 0).
