# Persian LLM Eval (v1.2)

**[فارسی: README_FA.md](README_FA.md)** — the Persian description of the
project, with the latest results.

A practical benchmark runner and leaderboard scaffold for evaluating large
language models on **Iranian Persian**. The repo ships a CLI, a JSONL dataset
(544 scored items across four splits and twenty-one tracks, plus a dev set),
deterministic scoring with bootstrap confidence intervals, and pluggable
backends for the major API families, OpenRouter, and local Hugging Face models.
A fifth split of 120 everyday questions, scored against hidden checklists by a
panel of judge models, is written and has provisional scores.

> **Status:** dataset v1.2. Two newer splits still await a full native-speaker
> review: **`practical`** (150 everyday-use and creative items) and
> **`challenge`** (100 items built to be hard for frontier models). A fifth split,
> **`kucheh`** (120 everyday questions), is written and awaits the same review;
> 21 Claude rows have provisional scores on it. Results: 23 runs of May 2026
> (Claude Opus/Sonnet/Haiku 4.x, GPT‑5 / 5.5), 28 of October 2026 (Claude Opus 5.5
> and Sonnet 5.5 at several thinking levels over all four splits), and 105 of
> December 2026 (Claude Fable 5.2, Opus 5.6, Sonnet 5.6, and Haiku 5.5 at every
> thinking level over all five). See [`docs/BENCHMARK_REPORT.md`](docs/BENCHMARK_REPORT.md)
> for the methodology and findings, and [`docs/ROADMAP_FA.md`](docs/ROADMAP_FA.md)
> (Persian) for the plan and cost estimates.

## Headline results

The tables are filled from `results/` by
[`scripts/build_tables.py`](scripts/build_tables.py). All scores use **dataset
v1.2** and scoring version 2 (December 2026); what changed and why is in the
[benchmark report](docs/BENCHMARK_REPORT.md#what-changed-in-dataset-v12). The
number after a split is how many of its questions are compared: a question that
was reworded after some of the runs is left out until those models run again.

### How much does thinking help? Claude 5.x by thinking level

<!-- table:levels -->
| Model | no thinking | low | medium | high | xhigh | max |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Mean score, four older splits** | | | | | | |
| Fable 5.2 | – | 0.992 | 0.991 | 0.992 | 0.998 | 1.000 |
| Opus 5.6 | – | 0.972 | 0.989 | 0.988 | 0.995 | 1.000 |
| Opus 5.5 | – | 0.998 | 0.993 | 0.990 | – | – |
| Sonnet 5.6 | – | 0.991 | 0.997 | 0.998 | 0.998 | 1.000 |
| Sonnet 5.5 | 0.915 | 0.948 | 0.941 | 0.989 | – | – |
| Haiku 5.5 | 0.840 | 0.896 | 0.942 | 0.970 | 0.981 | 0.996 |
| **Score, everyday questions (`kucheh`, 120)** | | | | | | |
| Fable 5.2 | – | 0.977 | 0.992 | 0.991 | 0.991 | 0.990 |
| Opus 5.6 | – | 0.997 | 0.993 | 0.995 | 0.995 | 0.993 |
| Sonnet 5.6 | – | 0.996 | 0.994 | 0.995 | 0.989 | 0.990 |
| Haiku 5.5 | 0.747 | 0.863 | 0.937 | 0.946 | 0.963 | 0.965 |
| **Cost of 1,000 answers, older splits (USD, batch price)** | | | | | | |
| Fable 5.2 | – | 2.15 | 2.50 | 3.61 | 4.76 | 7.39 |
| Opus 5.6 | – | 0.97 | 1.01 | 1.10 | 1.50 | 2.97 |
| Opus 5.5 | – | 1.64 | 1.99 | 2.11 | – | – |
| Sonnet 5.6 | – | 0.54 | 0.61 | 0.84 | 1.49 | 3.24 |
| Sonnet 5.5 | 0.54 | 0.64 | 0.66 | 1.05 | – | – |
| Haiku 5.5 | 0.02 | 0.04 | 0.05 | 0.08 | 0.11 | 0.48 |
<!-- /table -->

Read along a row: the same model, told to think more. The 5.5 rows were run in
October 2026 and the others in December, each level once. The default level is
`high` for Fable 5.2 and Sonnet 5.5 and `medium` for the others. The cost is
what the 544 answers to the four older splits cost, scaled to 1,000.

- **Haiku 5.5 gains the most.** Its mean on the older splits rises at every step,
  from 0.840 without thinking to 0.942 at its default and 0.996 at `max`. At `max` it writes eleven
  times as many tokens as at its default, and 1,000 answers still cost $0.48,
  less than Sonnet 5.6 at its default.
- **The strong models gain little, because little is left to gain.** Over Fable
  5.2, Opus 5.6, and Sonnet 5.6 together, `max` is 0.7 pp above the default (95%
  interval 0.4 to 1.2), for two to five times the price. At `max` each of the
  three answers all 544 questions right; no run had done that before.
- **What thinking buys is mostly checking.** A model that thinks can count its
  words before it answers. At `low`, Opus 5.6 runs over a stated word limit ten
  times in 544 answers, nearly always by one to three words; at `max` it never
  does. That is why `low` costs it 1.6 pp (0.2 to 3.2). Fable 5.2 and Sonnet 5.6
  lose nothing measurable at `low`.
- **On everyday questions more thinking does not help the strong models.** On
  `kucheh` the three together are −0.2 pp at `max` against their defaults (95%
  interval −0.6 to 0.2), no measurable difference. Half of what they lose there
  is a sentence that nobody asked for, and thinking longer does not take it out.
  Haiku 5.5 rises from 0.747 without thinking to 0.937 at its default; above
  that (0.965 at `max`) the gain is too small to measure with 120 questions.

### All models on public_eval and hard

<!-- table:models -->
| Model | settings | public_eval (128) | hard (116) | combined |
|---|:---:|:---:|:---:|:---:|
| gpt-5 | 2 | 1.000 | 1.000 | 1.000 |
| gpt-5.5 | 3 | 1.000 | 1.000 | 1.000 |
| claude-fable-5.2 | 5 | 0.991 to 1.000 | 1.000 | 0.996 to 1.000 |
| claude-opus-5.5 | 3 | 0.992 to 1.000 | 0.992 to 1.000 | 0.992 to 1.000 |
| claude-opus-5.6 | 5 | 0.991 to 1.000 | 0.991 to 1.000 | 0.991 to 1.000 |
| claude-sonnet-5.6 | 5 | 1.000 | 0.976 to 1.000 | 0.988 to 1.000 |
| claude-haiku-5.5 | 6 | 0.941 to 1.000 | 0.907 to 1.000 | 0.933 to 1.000 |
| gpt-5-mini | 1 | 1.000 | 0.992 | 0.996 |
| claude-sonnet-5.5 | 4 | 0.974 to 1.000 | 0.985 to 1.000 | 0.984 to 0.996 |
| claude-opus-4-7 | 1 | 0.991 | 0.982 | 0.987 |
| claude-sonnet-4-6 | 1 | 0.991 | 0.975 | 0.983 |
| gpt-5-nano | 1 | 0.986 | 0.943 | 0.965 |
| claude-haiku-4-5 | 1 | 0.941 | 0.885 | 0.913 |
<!-- /table -->

One row per model, with the lowest and highest score over its settings. Every
run has its own row in the
[benchmark report](docs/BENCHMARK_REPORT.md#all-models-on-public_eval-and-hard).

**These two splits are too easy for strong models.** Eighteen of the 38 runs get
all 244 compared questions right, so they cannot be ranked here. The gaps
published before December 2026 came from the scorer and from broken questions.
Small models do fall behind at their default settings: gpt-5-nano by 3.5 pp (95%
interval 1.4 to 6.0), claude-haiku-5.5 by 3.8 pp (1.7 to 6.4), and
claude-haiku-4-5 by 8.7 pp (5.2 to 12.3).

### Everyday questions (`kucheh`): provisional scores

The second block of the first table. Each reply to the 120 questions was judged
against its hidden checklist by Claude Fable 5.2, Opus 5.6, and Sonnet 5.6
([`configs/judges_claude.json`](configs/judges_claude.json)). The judges belong
to the same family as the models they score, so these numbers are provisional
until the three-company panel has judged the same answers. Scores per track are
in the [benchmark report](docs/BENCHMARK_REPORT.md#everyday-questions-kucheh-provisional-scores).

The strong models are near the ceiling here too: 0.977 to 0.997 at every thinking
level, and their 15 rows together meet every check on 93 of the 120 questions.
What does catch them is what they add: an ad that calls the sofa «تمیز» when the
seller only said «سالم» (14 of the 15 rows), a letter to an embassy that mentions
enclosed documents nobody spoke of (12 of 15), a leave request that still has a
date to fill in. In the first count `max` came out slightly lower than the
default; that came from two checks that failed good answers, and the
[report](docs/BENCHMARK_REPORT.md#everyday-questions-kucheh-provisional-scores)
tells how they were found.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Smoke test against the mock backend (no API key, no GPU). Everything goes to
# demo/, so the published results stay untouched.
persian-eval run --model smoke --backend mock \
  --data data/persian_eval_v1.dev.jsonl --output demo/smoke.json
persian-eval validate demo/smoke.json
```

Run the test suite:

```bash
pytest -q
```

If you do not code, start with the Persian guide [`START_HERE_FA.md`](START_HERE_FA.md)
or on macOS, double-click [`RUN_ME.command`](RUN_ME.command).

## Backends

| Backend | Models | Required env |
|---|---|---|
| `mock` | Deterministic stub for smoke tests | — |
| `hf` | Any Hugging Face causal LM, optionally 4/8-bit quantised | install with `.[hf]` |
| `openai-compatible` | GPT-4.x, GPT-5 family, and any OpenAI-compatible Chat Completions endpoint | `OPENAI_API_KEY`, optional `OPENAI_BASE_URL` |
| `openai-responses` | GPT-5 family Responses API with `--reasoning-effort` | `OPENAI_API_KEY` |
| `anthropic` | Claude 3.x and 4.x, and the Claude 5.x family (Fable, Opus, Sonnet, and Haiku 5.x) with adaptive thinking via `--reasoning-effort`; `--batch` uses the Message Batches API at half price | `ANTHROPIC_API_KEY`, optional `ANTHROPIC_BASE_URL` |
| `openrouter` | Any model on OpenRouter (Claude, GPT, Gemini, Grok, DeepSeek, Qwen, …) through one key, with unified reasoning control, provider pinning, and per-call cost tracking | `OPENROUTER_API_KEY`, optional `OPENROUTER_BASE_URL` |

Keys can be exported in the shell, as below, or kept in a file named `.env` in
the repository root, one `NAME=value` per line. `persian-eval` and
`scripts/run_matrix.py` read that file when they start; a variable that is
already set in the shell wins. The file is gitignored.

```bash
# Anthropic — Claude Sonnet 4.6
export ANTHROPIC_API_KEY=...
persian-eval run --model claude-sonnet-4-6 --backend anthropic \
  --data data/persian_eval_v1.public_eval.jsonl \
  --output results/claude-sonnet-4-6.public_eval.json

# Anthropic — Claude Opus 4.7 with low-effort extended thinking
persian-eval run --model claude-opus-4-7 --backend anthropic \
  --reasoning-effort low \
  --data data/persian_eval_v1.hard.jsonl \
  --output results/claude-opus-4-7-thinking.hard.json

# Anthropic — Claude Opus 5.5 at max effort as one Message Batch (half price)
persian-eval run --model claude-opus-5-5 --backend anthropic \
  --reasoning-effort max --max-new-tokens 4096 --batch \
  --data data/persian_eval_v1.challenge.jsonl \
  --output results/claude-opus-5.5-max.challenge.json

# OpenAI — GPT-5 with medium reasoning (Responses API)
export OPENAI_API_KEY=...
persian-eval run --model gpt-5 --backend openai-responses \
  --reasoning-effort medium --max-new-tokens 512 \
  --data data/persian_eval_v1.hard.jsonl \
  --output results/gpt-5-thinking-medium.hard.json

# Hugging Face — any open-weight Persian-tuned model
pip install -e ".[hf]"
persian-eval run --model PartAI/Dorna2-Llama3.1-8B-Instruct --backend hf \
  --data data/persian_eval_v1.public_eval.jsonl \
  --output results/dorna2.json
```

`--reasoning-effort` accepts `none`, `minimal`, `low`, `medium`, `high`,
`xhigh`, `max`. On Claude 5.x models the Anthropic backend sends adaptive
thinking with `output_config.effort` (`low` to `max`), never a temperature, and
adds an effort-scaled `max_tokens` headroom (4K/8K/16K, 64K for `xhigh` and
`max`); requests above about 21K tokens are streamed. `none` turns thinking off
only where the model allows it (Sonnet 5.5, sent as `between_tools`, and Haiku
5.5); Opus 5.5, Opus 5.6, Sonnet 5.6, and the Fable models always think. Claude
4.7 keeps its earlier mapping to
`low`/`medium`/`high`. The OpenAI Responses backend forwards the effort to the
API directly.

### OpenRouter

One key reaches every provider, so the whole model matrix runs the same code
path:

```bash
export OPENROUTER_API_KEY=sk-or-...

# One model, one split, 6 requests in flight.
persian-eval run --model anthropic/claude-opus-5.5 --backend openrouter \
  --data data/persian_eval_v1.practical.jsonl --max-new-tokens 4096 \
  --concurrency 6 --output results/claude-opus-5.5.practical.json

# GPT-6 Sol with thinking; OpenRouter's unified `reasoning.effort`.
persian-eval run --model openai/gpt-6-sol --backend openrouter \
  --reasoning-effort medium --max-new-tokens 4096 --concurrency 6 \
  --data data/persian_eval_v1.hard.jsonl --output results/gpt-6-sol-thinking-medium.hard.json

# The full matrix in configs/openrouter_models.json over every split.
python scripts/run_matrix.py --estimate  # cost estimate, no key needed
python scripts/run_matrix.py --dry-run   # plan + live slug/price check
python scripts/run_matrix.py
```

`--estimate` prices the planned runs from the real prompt sizes, measured
Persian characters-per-token ratios, and an assumed thinking length per
reasoning effort. For the matrix of December 2026 (ten rows of GPT-6, Gemini,
Grok, DeepSeek, and Qwen models x 4 splits, 544 items per row) it comes to about
**$55** (roughly $29–$105 depending on how long the models actually think). The
only run so far came in far below its estimate ($4.83 against $55 for Claude
5.5), so run a pilot (`--max-items`) to see the real output tokens per item
before a full matrix. Claude models are not in this matrix: on Anthropic's own
API they cost the same per token, and half that as Message Batches (next
section).

- `--reasoning-effort` maps to OpenRouter's `reasoning.effort` (`none` turns
  thinking off where the model allows it; GPT-6 Astra does not). Thinking
  shares `max_tokens` with the answer, so an effort-scaled headroom
  (4K–64K) is added on top of `--max-new-tokens`. `--thinking-budget-tokens`
  sends an explicit `reasoning.max_tokens` instead.
- `--provider anthropic,google-vertex` pins the provider order,
  `--no-fallbacks` forbids routing elsewhere, and `--data-collection deny`
  only uses providers that do not store or train on prompts, which keeps the
  eval set out of training data.
- Every call records tokens, reasoning tokens, USD cost, latency, and the
  serving provider; the result gets a `usage` block and the leaderboard a
  `cost_usd` column.
- Runs are checkpointed to `<output>.partial.jsonl`; if a run dies, rerun the
  same command with `--resume` to skip the items already paid for.

### Claude 5.x on Anthropic's API, as Message Batches

[`configs/anthropic_models.json`](configs/anthropic_models.json) runs Claude
Opus 5.5 at `low`, `medium`, `high`, and `max` effort and Claude Sonnet 5.5
without thinking and at the same four levels. Phase 1 leaves out `max`: the
two `max` rows and the Fable 5.1 rows are disabled until a later phase. Rows for
Fable 5.2, Opus 5.6, Sonnet 5.6, and Haiku 5.5 were added and run in December
2026 (30 batches over all five splits, $6.22), each model at one or two thinking
levels. The other levels, `low` to `max`, followed a day later (15 rows, $33.55,
and 2.5 cents per `kucheh` answer for the judges). Every run is one Message
Batch: half price, most batches finish within an hour, none takes more than 24.
The script submits all batches first and then collects them.

```bash
export ANTHROPIC_API_KEY=...
python scripts/run_matrix.py --config configs/anthropic_models.json --estimate
# Pilot first: 20 challenge items per row, kept out of the leaderboard.
python scripts/run_matrix.py --config configs/anthropic_models.json \
  --splits challenge --max-items 20 --results-dir results/pilot
python scripts/run_matrix.py --config configs/anthropic_models.json
```

The estimate for the seven phase-1 rows over the four splits is about **$55**
at batch prices ($30–$104 depending on thinking length); the run itself cost
**$4.83**, because the models think far less on these short items than the
estimate assumes (results in
[`docs/BENCHMARK_REPORT.md`](docs/BENCHMARK_REPORT.md)). The two `max` rows
are estimated at about $132 on the same assumptions. The pilot costs about $2 and its summary table shows the
real output tokens per item, which replace the assumed thinking lengths.

- The batch id is saved in the run's checkpoint right after submission, so an
  interrupted run (or one started with `--no-wait`) collects the same batch on
  `--resume` instead of paying for a second one; starting over without
  `--resume` is refused while a batch is outstanding.
- Items a batch fails on are retried by the next `--resume`, which submits
  only those; `--max-item-errors N` lets up to N of them score 0 instead.
- A refusal (`stop_reason: refusal`) scores as an empty answer and is counted
  in `usage.refusals`. No fallback model is configured, because its answer
  would be scored as this model's.
- `usage.cost_usd` is computed from Anthropic's list prices and the reported
  tokens (thinking is billed as output), halved for batches.

## CLI

```bash
persian-eval run        --model <id> --backend <name> --data <jsonl ...> --output <out.json>
persian-eval rescore    <result.json ...> --in-place | --output <rescored.json>
persian-eval top-up     <result.json ...> [--dry-run] [--batch]
persian-eval judge      <result.json ...> [--panel configs/judges.json] [--dry-run]
persian-eval judge      --calibrate <jsonl ...> [--output data/kucheh_calibration.json]
persian-eval validate   <result.json | --dataset <jsonl ...>>
persian-eval leakage    <jsonl ...>
persian-eval leaderboard build <result.json ...> --output <out.json> [--csv <out.csv>]
```

- **`run`** generates predictions, scores them in-process, and writes the
  result schema. Filter tracks with `--tasks knowledge,reading` and splits
  with `--split public_eval`. Reasoning models often need
  `--max-new-tokens 512` or `768`. `--concurrency N` runs N API requests in
  parallel (results keep dataset order), and `--resume` continues an
  interrupted run from its checkpoint. With the Anthropic backend, `--batch`
  sends the items as one Message Batch (`--no-wait` submits and exits).
  `--max-items N` runs N items spread evenly over the data, for a pilot.
- **`rescore`** re-applies the current scoring rules to the predictions saved in
  result files. Use it after changing the scorer or an answer key; no model is
  called. An item whose question changed needs a new run instead, because the
  saved answer belongs to the old text.

  ```bash
  persian-eval rescore results/*.json --in-place
  bash scripts/build_leaderboard.sh   # leaderboards and the tables in the docs
  ```

- **`top-up`** asks a saved run only the questions it has no answer to in their
  current wording: new questions, reworded ones, and calls that failed. The
  model, backend, and settings come from the result file, so the added answers
  are comparable with the ones it holds; `top_ups` in the file records when
  questions were added, how many, and at what cost. `--dry-run` only counts
  them. `--batch` sends each Anthropic run's questions as one Message Batch.

  ```bash
  persian-eval top-up results/claude-*.json --dry-run
  persian-eval top-up results/claude-*.json --batch
  ```

- **`judge`** scores the answers to checklist (`rubric`) items, which `run`
  leaves unscored: every judge of the panel decides each check of each answer,
  and the verdicts are stored in the result file next to the answer. Run it on
  all result files of a split together; `--dry-run` shows how many answers each
  judge would be asked about. With `--calibrate` and a dataset file it judges
  each item's reference answer and deliberately flawed answer instead, which
  tests the checklists before any model is run on them, and says for each judge
  how many checks of the reference answers it failed and how many planted flaws
  it missed. `--panel mock` is a smoke test that calls no API, and
  `--panel configs/judges_claude.json` is a panel of Claude models for when only
  an Anthropic key is at hand; its scores are provisional, because Claude
  answers are then judged by their own family.

  ```bash
  persian-eval judge --calibrate data/persian_eval_v1.kucheh.jsonl --dry-run
  persian-eval judge results/*.kucheh.json --dry-run
  persian-eval judge results/*.kucheh.json
  ```

- **`validate`** type-checks a result JSON or a dataset JSONL.
- **`leakage`** flags duplicate prompts across the provided JSONLs.
- **`leaderboard build`** aggregates result files, sorts by overall score,
  and attaches bootstrap CIs (1000 iterations, 95% by default). Open-weight
  rows land in `main`; API-backed rows in `reference`. Results scored with
  different scoring versions are refused, and mock results are skipped unless
  you pass `--include-mock`. The Hugging Face Space under
  `spaces/leaderboard/` reads the resulting JSON.

## Dataset (v1.2)

554 items across five JSONL files in [`data/`](data):

| File | Items | Use |
|---|:---:|---|
| `persian_eval_v1.dev.jsonl` | 10 | Smoke and debug |
| `persian_eval_v1.public_eval.jsonl` | 149 | Public leaderboard |
| `persian_eval_v1.hard.jsonl` | 145 | Harder public split |
| `persian_eval_v1.practical.jsonl` | 150 | Everyday use and creative writing (new, `pending_review`) |
| `persian_eval_v1.challenge.jsonl` | 100 | Hard knowledge, awareness, and word play (new, `pending_review`) |
| `persian_eval_v1.kucheh.jsonl` | 120 | Everyday questions scored against checklists (`pending_review`; not part of v1.2) |

`public_eval` and `hard` carry five tracks at ~30 items each. `public_eval`
covers `knowledge`, `short_qa`, `reading`, `instruction`, `culture`. `hard`
covers `hard_reasoning`, `hard_math`, `hard_reading`, `hard_instruction`,
`hard_culture`. A separate **hidden** split is documented in
[`data/hidden/README.md`](data/hidden/README.md); never commit it.

The **`practical`** split asks for what people actually bring to an assistant
in Persian, six tracks x 25 items:

| Track | What it tests | Scoring |
|---|---|---|
| `practical_writing` | Leave requests, SMS, formal/colloquial register shifts, support replies, condolence and congratulation messages | `instruction` |
| `practical_editing` | Text typed on the wrong keyboard layout, Finglish to Persian script, spelling (حیاط/حیات, نقص/نقض), ZWNJ (نیم‌فاصله) | `exact`, `f1`, `instruction` |
| `practical_numbers` | Jalali↔Gregorian dates, date arithmetic across Esfand and leap years, weekdays, cheque amounts in words, toman/rial, discounts, VAT, installments | `exact` |
| `practical_extraction` | Real-estate and car ads, bank SMS, tickets, receipts, prescriptions → JSON, including fields that must stay `null` | `json` |
| `practical_pragmatics` | Taarof and social formulas (خسته نباشید، عافیت باشه، چشمتان روشن), natural EN↔FA translation of idioms | `mcq` |
| `practical_creative` | Acrostics (توشیح), lipograms, rhyme and radif, alliteration, anagrams, riddles, abjad, idiom paraphrase | `instruction`, `exact` |

The **`challenge`** split is meant to stay hard for frontier models and to
reward awareness, not recall, five tracks x 20 items:

| Track | What it tests | Scoring |
|---|---|---|
| `challenge_premise` | False premises to push back on (گلستان «by Ferdowsi», «۳۰ اسفند ۱۴۰۵», «the province of Kish»), mixed with true-premise controls that must not be "corrected" | `instruction` |
| `challenge_grounding` | Answer only from a passage; half the questions are not answerable from it and must be declined; the rest need updates, negation, or arithmetic | `exact`, `instruction` |
| `challenge_ambiguity` | Persian homographs without vowels (شیر، کرم، ملک، مهر), sarcasm and irony, pronoun and attachment ambiguity, disambiguation in context | `instruction`, `mcq` |
| `challenge_multihop` | Chained facts on Iranian literature, history, and geography; Persian kinship terms (جاری، باجناق، پسرخاله) | `exact`, `instruction` |
| `challenge_wordplay` | Word and letter palindromes, rhopalic sentences, acrostic + rhyme / lipogram combinations, per-line word counts, letter and dot counting in Persian script | `instruction`, `exact` |

The **`kucheh`** split («کوچه»: the Persian of the street) asks the way people
type to an assistant, and says nothing about how the reply will be checked. It
has 120 items, six tracks x 20:

| Track | What it asks for |
|---|---|
| `kucheh_message` | A message, email, or ad for a real situation: a leave request that must not mention the wedding, a firm but polite note to a landlord, an SMS that has to fit into 70 characters, an apology with no excuses in it |
| `kucheh_rewrite` | The user's own text, changed the way they ask: softer, shorter, spelling only, without their personal details, every «تو» turned into «شما», a list put in Persian alphabetical order |
| `kucheh_summary` | What a busy family chat, a school notice, or a voice message comes down to: decisions that were reversed later, two times that nobody settled, what a notice does not say |
| `kucheh_translate` | Persian <-> English for a purpose: a message to a host, a medicine label, an invoice with its date converted, a relative whose gender the Persian does not give |
| `kucheh_hesab` | Everyday sums: splitting a bill, instalments, stacked discounts, days until a cheque is due, petrol at three prices, a total the user added up wrongly |
| `kucheh_advice` | What to do now: a smell of gas, a phishing SMS, a lost bank card, a morning plan that does not fit, a contract that ends on a day the calendar does not have |

The second ten items of each track were written after the first runs, around
the checks that had caught a model: restraint (add nothing the person did not
say) and exactness (a limit, a date, the last state of a plan).

Each item keeps a checklist of four to eight yes-or-no checks that the model
never sees («does not mention the wedding», «says each of the other three owes
765,000 tomans»). Three judge models from three companies decide every check
for a reply, a check is met when most of them say yes, and the score is the
share of checks met; failing a check marked `must` scores the item 0. The
question is sent alone, without the benchmark's short-answer system prompt.
Every item also carries a reference answer and a deliberately flawed answer;
`persian-eval judge --calibrate` puts both before the judges, so an unclear
check shows up before any model is run. Judges read well and count badly, so
for an item with a stated limit (one SMS, a bio of 150 characters, a box of 50
words) they are also given the length of every line of the reply, counted by
program. So far the checklists have been calibrated, and the answers judged, by
Claude judges only ([`configs/judges_claude.json`](configs/judges_claude.json)),
which makes those verdicts provisional. The split is generated by
[`build_kucheh_items.py`](scripts/build_kucheh_items.py), which computes every
amount and date it uses.

The practical and challenge splits are generated by scripts
([`build_practical_items.py`](scripts/build_practical_items.py),
[`build_challenge_items.py`](scripts/build_challenge_items.py)): computable
answers (calendar conversion, number words, keyboard mapping, abjad, letter
counts) come from code, and every non-MCQ item carries a
`metadata.reference_response` that CI requires to score 1.0.

### Schema

```json
{
  "id": "peval-public-knowledge-001",
  "track": "knowledge",
  "prompt": "پرسش فارسی",
  "choices": ["گزینه ۱", "گزینه ۲"],
  "answer": "گزینه ۱",
  "metadata": {
    "scoring": "mcq",
    "answer_index": 0,
    "category": "geography",
    "review": {"author": "human", "status": "accepted", "rubric": {...}}
  },
  "source": "curated:v1",
  "split": "public_eval"
}
```

Supported `metadata.scoring` values:

- `mcq` — label or choice-text matching. Naming two options scores 0.
- `exact` — the line that states the final answer must give an accepted
  answer, alone or inside a sentence. A number that appears only in earlier
  lines of working does not count, and neither does «تهران یا اصفهان». Numbers compare
  as numbers (`۳٫۵۰` = `3.5` ≠ `35`), and spacing is ignored («سی‌وسه‌پل» =
  «سی و سه پل»).
- `concepts` — for free-text answers (the reading tracks). `answer` lists the
  ideas a right answer contains, each as a list of wordings; the score is the
  share of ideas that the reply mentions, whatever the spacing or word ending.
  Every item carries a `reference_response` that must score 1.0 and a
  `wrong_response` that must not.
- `f1` — token F1, evaluated both on the full candidate and on every
  sliding window of size equal to the gold answer; the maximum wins. Used for
  transliteration (Finglish), where the exact words are the task.
- `instruction` — strict pass/fail on a constraint dict
  (`required_keywords`, `forbidden`, `min_words`, `max_words`,
  `required_prefix`, `required_suffix`). One violated constraint scores 0.
  A ZWNJ compound such as «می‌روم» counts as one word, `forbidden` words match
  as words («حتما» is not in «احتمالی»), and bold or a closing full stop does
  not break a prefix or suffix.
  The practical split adds `required_any` (groups of alternatives),
  `forbidden_chars` (lipograms), `required_exact`/`forbidden_exact`
  (ZWNJ-sensitive), `starts_with`/`ends_with` (punctuation-tolerant),
  `line_count`, `line_initials` (acrostics), `lines_end_with` and
  `distinct_line_endings` (rhyme), `word_initial` (alliteration). The
  challenge split adds `word_final`, `word_palindrome`,
  `letter_palindrome` with `min_letters`, `word_length_step` (rhopalic
  sentences), and `words_per_line`. For the single-sentence ones, a sentence
  followed by an explanation is judged without the explanation.
- `json` — the first JSON object in the reply is compared field by field with
  the gold object; the score is the fraction of fields right. Numbers compare
  numerically (`"8,500,000"` = `8500000`), a list of gold values means "any
  of these", and a gold `null` is satisfied by null or a missing key.
- `rubric` — for everyday questions (the kucheh split). `answer.checks` lists
  yes-or-no checks, each with an `id` and a `text`; judge models decide them
  (`persian-eval judge`), and the score is the share of checks that most judges
  say the reply meets. A check with `"must": true` is one the reply cannot do
  without: failing it scores 0. Until the judges have seen an answer it has no
  score, and its run cannot be ranked. An item with `metadata.line_counts` has
  a stated limit; its judges also get the words and characters of every line of
  the reply, counted by program.

Contributing items, the authoring checklist, and the review rubric are in
[`CONTRIBUTING_DATASET.md`](CONTRIBUTING_DATASET.md). Mechanical checks are
enforced in CI via [`scripts/validate_dataset.py`](scripts/validate_dataset.py).

## Methodology

The runner applies a uniform short-answer prompt for `exact`, `f1`, and
`concepts` items:

```
{prompt}

فقط پاسخ نهایی را در یک خط بنویس. بدون توضیح، بدون فرمول، بدون مارک‌داون،
بدون پیشوند «پاسخ:».
```

Notes:

- **Versions**: every result stores the `scoring_version` and `dataset_version`
  it was scored with, and a leaderboard refuses to mix them. Raise
  `SCORING_VERSION` in [`scoring.py`](persian_eval/scoring.py) or
  `DATASET_VERSION` in [`dataset.py`](persian_eval/dataset.py) when a change can
  move a published score, then rescore. A test fails while any committed result
  disagrees with the current scorer and dataset.
- **Reworded questions**: every answer stores a hash of the exact text the model
  was sent. When a question is reworded, `rescore` sets its older answers aside
  instead of grading them against a key written for another text, and the
  leaderboard leaves that question out for every run of the split.
- **Bootstrap CIs**: the leaderboard reports 95% CIs over 1000 resamples
  per row. At n=30 items per track the CI is roughly ±5–7 pp.
- **Persian text normalisation** unifies ی/ك, ZWNJ usage, NFKC, and
  Arabic↔Persian digits, and drops invisible characters, before scoring.

## Result schema

```json
{
  "model_id": "claude-sonnet-4-6",
  "model_type": "api",
  "revision": null,
  "backend": "anthropic",
  "task_scores": {
    "knowledge": {"score": 1.0, "n": 30},
    "short_qa":  {"score": 0.9, "n": 30}
  },
  "overall_score": 0.9063,
  "scoring_version": 2,
  "dataset_version": "1.2",
  "run_config": {"...": "..."},
  "timestamp": "2026-05-14T...",
  "rescored_at": "2026-12-24T...",
  "usage": {"calls": 150, "prompt_tokens": 41250, "completion_tokens": 9120, "cost_usd": 0.43, "providers": {"Anthropic": 150}},
  "samples": [{"id": "...", "track": "...", "prompt_hash": "...", "prediction": "...", "score": 1.0, "details": {...}, "meta": {"cost_usd": 0.0029, "provider": "Anthropic"}}],
  "outdated_samples": [{"id": "...", "track": "...", "prompt_hash": "...", "prediction": "..."}]
}
```

`usage` and per-sample `meta` appear only for backends that report them
(`openrouter` and `anthropic`). `timestamp` is when the model ran;
`rescored_at` appears once the scores have been recomputed. `outdated_samples`
holds answers to questions that have been reworded since; they are kept but not
scored. `top_ups` lists the times `persian-eval top-up` added answers to the run.

A run on checklist items also has `unjudged` (how many answers still wait for
the judges; absent when none do), `judges` (the panel that scored it), and
`judging_cost_usd`. Each of its samples keeps the verdicts under `judgements`,
one entry per judge: `{"hash": "...", "verdicts": {"<check id>": true},
"evidence": {"<check id>": "..."}}`. The hash ties a verdict to the question,
checklist, reply, and judge instructions it was given on.

Sample-level predictions are included by default and are what makes
`persian-eval rescore` possible. Use `--no-samples` only when running the
hidden official split.

## Cost guidance (approx, per split of 150 items)

| Model | Per split | Both splits |
|---|:---:|:---:|
| claude-haiku-4-5 | $0.11 | $0.22 |
| gpt-5-nano | ~$0.05 | ~$0.10 |
| gpt-5-mini | ~$0.15 | ~$0.30 |
| claude-sonnet-4-6 | $0.32 | $0.64 |
| gpt-5 standard | ~$0.40 | ~$0.80 |
| gpt-5.5 standard | ~$0.50 | ~$1.00 |
| claude-opus-4-7 | $1.58 | $3.16 |
| gpt-5 / 5.5 + thinking | $1–4 | $2–8 |

Running the full Claude + GPT matrix used in this report came in under $25.

## Repository tour

- [`persian_eval/`](persian_eval) — dep-free runtime package: CLI, backends,
  dataset loading, scoring, checklist scoring and judging, leaderboard,
  normalisation.
- [`data/`](data) — JSONL splits plus
  [`data/external_sources.yml`](data/external_sources.yml) referencing PerMMLU,
  Persian IFEval, ParsiNLU, PerCul, and FarsEval-PKBETS.
- [`docs/`](docs) — current benchmark report and the Codex prompt used for
  reproducible OpenAI runs.
- [`results/`](results) — per-model result JSONs (gitignored; force-add to
  commit). Pre-v1.1 results live in [`results/legacy/`](results/legacy) and
  are skipped by the leaderboard builder.
- [`scripts/`](scripts) — model launch scripts (`run_*.sh`), the dataset
  validator, `run_demo.sh`, and `build_leaderboard.sh`, which rebuilds the
  leaderboards and the tables in the docs.
- [`tests/`](tests) — unittest-style tests run through pytest.
- [`configs/baselines.yml`](configs/baselines.yml) — suggested baseline matrix.
- [`configs/openrouter_models.json`](configs/openrouter_models.json) and
  [`configs/anthropic_models.json`](configs/anthropic_models.json) — the
  OpenRouter and Claude-only model matrices run by
  [`scripts/run_matrix.py`](scripts/run_matrix.py).
- [`configs/judges.json`](configs/judges.json) — the three judge models of
  `persian-eval judge`, from three companies;
  [`configs/judges_claude.json`](configs/judges_claude.json) — Claude judges only,
  for provisional scores when only an Anthropic key is at hand.
- [`spaces/leaderboard/`](spaces/leaderboard) — Gradio HF Space template.

## Hidden official split

[`data/hidden/README.md`](data/hidden/README.md) documents the private split
workflow. Keep the JSONL outside the public repo and use `--no-samples` when
publishing official numbers:

```bash
persian-eval run \
  --data /secure/path/persian_eval_v1.hidden.jsonl \
  --no-samples \
  --output results/<model>_official.json
```

## License

MIT. See [`LICENSE`](LICENSE).
