# RFC-001: Smart Resume-to-Job Matching Architecture (`resume-matcher-ai`)

- **Status:** Proposed (Week 1 • Task 2)
- **Target Scale:** 50,000 candidates, 5,000 active jobs (CPU-only, zero paid external APIs)
- **Latency Budget:** Stage 1 `< 25 ms` (top-100 recall) • Stage 2 `< 125 ms` (explainable re-ranking)

---

## 1. Two-Stage Architecture Flow

To avoid scoring all `50,000 × 5,000` (`250M`) pairs on every request while keeping match explanations transparent, retrieval and scoring are split into two deterministic stages:

```text
Candidate Resume ─► [Skill Normalizer] ─► Stage 1: Recall (<25ms) ─► Top-100 Jobs
                                                                           │
Explainable JSON ◄─ [API Contract] ◄─ Stage 2: Re-Ranker (<125ms) ◄────────┘
```

* **Stage 1 — Fast Recall (`< 25 ms`, Top-100 Jobs):**
  * Combines a **canonical skill inverted index** (exact/alias token posting lists for fast set-intersection filtering) with **precomputed CPU-friendly dense/lexical embeddings** (e.g., quantized MiniLM or TF-IDF-SVD stored in memory / `mmap` NumPy arrays).
  * Filters out ineligible postings (such as closed roles) and emits the **top-100 candidate job IDs**.
* **Stage 2 — Explainable Re-Ranker (`< 125 ms`, 0–100 Score + Diffs):**
  * Evaluates only the 100 shortlisted jobs, computing **required-skill coverage**, **nice-to-have overlap**, **experience-band alignment**, and **calibrated lightweight ML/linear scoring**.
  * Outputs a `0–100` integer score, explicit `matched_required` and `missing_required` lists, per-component `score_breakdown`, and a deterministic `upskilling_tip`.

---

## 2. Canonical Skill Taxonomy Design

Raw resumes and job descriptions contain casing noise, trailing whitespace, and naming variants. Every skill passes through `src/matcher/taxonomy/` (`strip` → `lowercase` → alias lookup → canonical ID) before indexing or scoring.

### Concrete Alias Mappings (10 Examples)

| Raw / Variant Input | Canonical Skill ID |
| :--- | :--- |
| `Vue3`, `Vue.js`, `vuejs` | `vue` |
| `scikit-learn`, `sklearn`, `SciKit Learn` | `scikit-learn` |
| `Postgres`, `PostgreSQL`, `psql` | `postgresql` |
| `Node.js`, `NodeJS`, `node` | `nodejs` |
| `Py`, `python3`, `Python ` | `python` |
| `Fast API`, `fastapi` | `fastapi` |
| `TF`, `TensorFlow2`, `tensorflow` | `tensorflow` |
| `k8s`, `Kubernetes` | `kubernetes` |
| `TS`, `Type Script` | `typescript` |
| `GH Actions`, `GitHub-Actions` | `github-actions` |

### Separating Mandatory vs. Nice-to-Have Skills

* **Schema Separation:** Job records store `required_skills` (core expectations) and `preferred_skills` (nice-to-have bonuses) as disjoint canonical sets.
* **Scoring & Gating:**
  * Mandatory skills carry the primary weight in the score breakdown (`required_skill_coverage`).
  * Missing mandatory skills are surfaced in `missing_required` and drive `upskilling_tip` (highlighting the highest-impact missing skill).
  * Nice-to-have skills add positive lift when matched (`matched_preferred`) and never penalize `missing_required`.

---

## 3. Explainable API JSON Contract (Week 3 FastAPI)

`GET /api/v1/matches/{candidate_id}` (or `POST /api/v1/match`) returns a self-describing payload so employers and candidates see *why* a score occurred:

```json
{
  "candidate_id": "CAND-0042",
  "job_id": "JOB-0118",
  "model_version": "matcher-v0.2.0-cpu",
  "score": 78,
  "matched_required": [
    "python",
    "fastapi",
    "postgresql"
  ],
  "missing_required": [
    "kubernetes"
  ],
  "matched_preferred": [
    "github-actions"
  ],
  "score_breakdown": {
    "required_skill_coverage": 0.75,
    "preferred_skill_coverage": 0.50,
    "experience_alignment": 0.85,
    "semantic_similarity": 0.74,
    "weights": {
      "required_skill_coverage": 0.45,
      "preferred_skill_coverage": 0.15,
      "experience_alignment": 0.20,
      "semantic_similarity": 0.20
    }
  },
  "upskilling_tip": "Adding 'kubernetes' covers the only remaining required skill for JOB-0118 and can lift your match score into the 85+ band."
}
```

---

## 4. Anti-Leakage Split, Fairness & Fallback Policy

### Chronological Anti-Leakage Split
* Historical applications are split strictly by `applied_at` timestamp (**Jan–Apr train**, **May validation**, **Jun test**) rather than random splitting.
* Random splits leak future hiring demand shifts and repeated candidate/job interactions across train and test, inflating offline evaluation metrics.
* Pair deduplication ensures no `(candidate_id, job_id)` overlap crosses split boundaries, and all transformers/scalers/IDF tables are fit **only** on the training split.

### Excluded Proxy & Protected Features
The scoring pipeline **excludes and never ingests**:
* **Gender / sex** or name-based gender inferences
* **Age / birth year / graduation year** (outside explicit role experience-band rules)
* **City or neighborhood stereotypes** / demographic location proxies
* **University or institution prestige** (no school-tier rankings or multipliers)

### Embedding Model Fallback Policy
If the primary embedding model fails to load at startup or exceeds CPU latency thresholds:
1. **Log & Flag:** Log a structured warning and expose `degraded_mode: "lexical_tfidf"` in telemetry/headers.
2. **Deterministic Lexical Fallback:** Compute text similarity via pre-fit **TF-IDF cosine similarity** combined with the **canonical skill inverted index** and experience-band alignment—staying within the `< 125 ms` Stage 2 SLA without returning 500 errors.
3. **Recovery:** Continue serving requests in degraded mode while retrying model initialization asynchronously with backoff.