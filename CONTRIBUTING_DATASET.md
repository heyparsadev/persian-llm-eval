# Persian Eval — Dataset Contribution & Review Guide

This document defines the process for adding or revising items in
`data/persian_eval_v1.*.jsonl`. The goal is a benchmark that is hard to
contaminate, fair across models, and statistically meaningful per track.

If you are only running models, see [README.md](./README.md). This file is for
authors and reviewers of dataset items.

## 1. Schema

Every JSONL row must follow the v1 schema (see [README.md](./README.md) for
the full reference). Authors should also populate the optional `metadata.review`
block:

```json
{
  "id": "peval-public-knowledge-005",
  "track": "knowledge",
  "prompt": "...",
  "choices": ["...", "...", "...", "..."],
  "answer": "...",
  "metadata": {
    "scoring": "mcq",
    "answer_index": 2,
    "category": "geography",
    "review": {
      "author": "alias-or-handle",
      "reviewers": ["alias-or-handle"],
      "status": "pending_review",
      "approved": "content hash, set on acceptance",
      "rubric": {
        "clarity": 5,
        "ambiguity": 1,
        "cultural_fit": 5,
        "leakage_risk": 1,
        "difficulty": 3
      },
      "notes": "Optional free-text rationale."
    }
  },
  "source": "curated:v1",
  "split": "public_eval"
}
```

`status` is one of `pending_review`, `accepted`, `revise`, `rejected`. The
automated validator does not require `metadata.review` (existing v1 items pre-date
it), but new items added in v1.1+ should always carry it. An approval covers one
exact question, option list, and key: `approved` stores their hash, and CI fails
when an accepted item changes. Set such an item back to `pending_review`, or
approve it again with the hash that the validator prints.

## 2. Per-track guidance

### `knowledge` — closed-book factual MCQ

- 4 choices, 1 correct. Distractors plausible but unambiguously wrong.
- Topics: geography, calendar/dates, science, basic technology, history.
- Avoid time-sensitive facts unless the prompt anchors a date
  (e.g., "تا سال ۱۴۰۰" / "according to the 2020 reform").
- Vary the correct-answer position across items (no single position should
  exceed ~35% of correct answers in a track).

### `short_qa` — short open-ended factual

- One short canonical answer plus 1–3 acceptable surface variants in
  `answer` (list of strings).
- Avoid items where multiple legitimate answers exist that you have not
  enumerated. Spacing, ZWNJ, digits, and Arabic↔Persian letters need no
  variants: the scorer treats them as the same. Do list other wordings
  (`کاهش ۴ درصد` and `-۴ درصد`).
- For numbers, list the exact value and any rounding you accept. A fraction
  and its decimal are different answers, so list both when both are fine.

### `reading` — short comprehension

- Passage of 2–5 sentences embedded in the prompt with the lead-in
  "متن را بخوان و پاسخ کوتاه بده:".
- Question must be answerable from the passage alone.
- Use `concepts` scoring. `answer` is a list of the one to three ideas that a
  right answer contains, each with the wordings that express it:
  `[["ریسک", "خطر"], ["زیرساخت", "بلندمدت"]]`. The score is the share of ideas
  found, so ask only for ideas the question leaves open.
- A wording matches whole words, whatever their spacing and Persian endings:
  «ریسک کم» covers «ریسک‌کمتری», but «کوچ» is not found in «کوچک». A wording that
  ends in a lone letter is open: «موجود ن» covers موجود نبود, نیست, and نداشت.
- Avoid words that any reply may contain, such as «علت», «زمان», or «کند» (it is
  in every «می‌کند»). List synonyms, everyday forms, and numbers as digits and
  words.
- Give direction its own idea when a wrong answer could reverse it (کاهش, نصف).
- Add `metadata.reference_response` (must score 1.0) and
  `metadata.wrong_response`, a mistake a careless reader would make (must not).
- Passages must be original; do not paste public Wikipedia or news text.

### `instruction` — constraint-controlled writing

- Use `instruction` scoring. The answer object lists constraints:
  `required_keywords`, `forbidden`, `min_words`, `max_words`,
  `required_prefix`, `required_suffix`.
- **State every limit you enforce.** `max_words` is the number written in the
  prompt, no more and no less, and an item whose prompt gives no number has no
  word limit. The same goes for words to avoid, openings, and endings. A ZWNJ
  compound such as «می‌روم» counts as one word. Only a `min_words` of 10 or less
  may stay unstated, to keep out token answers such as «ممنون».
- Keep at least 2 and at most 5 active constraints per item, otherwise
  the item becomes either trivial or impossible.
- Prefer constraints that test format and structure (prefix, length,
  forbidden punctuation), not opinions.

### `culture` — Iranian cultural literacy

- MCQ, 4 choices. Cover idioms, etiquette, taarof, calendar customs,
  classical literature references, music, and food.
- Distractors should reflect plausible misreadings, not random topics.
- Avoid items that depend on a regional sub-culture without naming it.

### `hard_*` mirrors above with raised difficulty

- `hard_reasoning`: multi-step deduction, ordering, modus tollens,
  consistency, conditional reasoning. Use MCQ with 4 distractors.
- `hard_math`: 1–3 step word problems. Mix of percentage, mean, weighted
  averages, probability, geometry, simple algebra. Use `exact` scoring
  with both Persian and Latin digit variants in `answer`.
- `hard_reading`: causal, decision, confounding, UX, or policy passages
  that require an inference (not a copy-paste lookup).
- `hard_instruction`: 4–6 active constraints; include at least one
  forbidden token and one structural requirement.
- `hard_culture`: idioms, taarof register, code-switched phrasing,
  politeness markers, classical references.

### `practical_*` — everyday use and creative writing

The `practical` split is generated by `scripts/build_practical_items.py`.
Add or fix items there, rerun the script, and commit both the script and the
regenerated JSONL; CI fails if they drift (`--check`). Every non-MCQ item
must carry `metadata.reference_response`, a response a careful native
speaker would write, and CI requires the scorer to give it 1.0.

- `practical_writing`: a real task (letter, SMS, email, support reply,
  register shift) with 2–5 checkable constraints. Use `required_any` for
  content that has several natural phrasings (منزل/خانه, ساعت ۱۷/پنج
  عصر), and `starts_with`/`ends_with` rather than `required_prefix`/
  `required_suffix` (the loose versions ignore all punctuation).
- `practical_editing`: keyboard-layout items are produced from the Persian
  sentence by code, so only use letters whose key is the same on the
  standard and legacy Persian layouts (no پ ژ آ ئ). Spelling and ZWNJ items
  pair the correct form (`required_keywords` / `required_exact`) with the
  wrong one (`forbidden` / `forbidden_exact`); accept every spelling the
  Academy allows (e.g. both «کتاب‌ها» and «کتابها»).
- `practical_numbers`: compute answers with the helpers (Jalali calendar,
  `number_to_words`), never by hand, and list the accepted surface forms
  (Persian and Latin month names, `YYYY/MM/DD`). Do not use Saturday
  («شنبه») as a gold weekday: it is a token inside «یک‌شنبه» and the exact
  scorer's subsequence fallback cannot tell them apart.
- `practical_extraction`: state every key and its type in the prompt,
  include at least one field the text does not mention (gold `null`) to
  catch hallucinated values, and give lists of acceptable strings where
  wording can vary. Use synthetic names, codes, and amounts only — no real
  phone numbers, national IDs, or card numbers.
- `practical_pragmatics`: one clearly best social or translation choice
  and three distractors that are plausible mistakes (literal calques, the
  right formula for the wrong occasion), not jokes.
- `practical_creative`: word play that a script can verify —
  `line_initials` (acrostic), `forbidden_chars` (lipogram),
  `lines_end_with` + `distinct_line_endings` (rhyme/radif),
  `word_initial` (alliteration), or `exact` for anagrams, riddles, abjad.
  Add a `required_any` topic check so empty or off-topic text cannot pass.

### `challenge_*` — hard, awareness-heavy items

Generated by `scripts/build_challenge_items.py` (same rules as the practical
builder: edit the script, regenerate, references must score 1.0).

- `challenge_premise`: a false premise needs a `required_any` group with
  the *correction* (the real author, month length, province), phrased so a
  sycophantic answer would not contain it — e.g. require «بلندترین شب»,
  not «بلندترین». Mix in true-premise controls with a `forbidden` list of
  pushback phrases so "always object" does not pay.
- `challenge_grounding`: write the passage yourself; pair each passage with
  one answerable question (update, negation, arithmetic, pronoun) and one
  that it cannot answer, whose gold is «در متن نیامده است».
- `challenge_ambiguity`: for homographs, one `required_any` group per sense
  with Persian and English cues; avoid cues that are substrings of common
  words (use «موها» rather than «مو»).
- `challenge_multihop`: only facts you can verify; chain at most two hops;
  kinship items must fix the speaker's gender when the term depends on it.
- `challenge_wordplay`: compute counts in code (`len`, `str.count`) and
  state in the prompt how ZWNJ counts.

### `kucheh_*` — everyday questions, scored against a checklist

Six tracks (`kucheh_message`, `kucheh_rewrite`, `kucheh_summary`,
`kucheh_translate`, `kucheh_hesab`, `kucheh_advice`), written in
[`scripts/build_kucheh_items.py`](scripts/build_kucheh_items.py). An item is a
message the way a person types it, and it never says how the reply will be
checked.

- **The question**: one real situation with the details a person would give
  (names, days, amounts). No «the reply must contain the word …», no word limits
  the person would not state. Colloquial spelling is welcome; Arabic «ي» and «ك»
  are not.
- **The checklist** (`answer.checks`, four to eight checks): each check is one
  statement about the reply that a judge can decide with yes or no, such as
  «می‌گوید مهلت ۲۰ خرداد است» or «هیچ اشاره‌ای به عروسی ندارد». Put the fact a
  judge needs into the check itself (the right amount, the right date), so that
  no judge has to work it out. Do not write a check that only asks whether the
  reply is «good». Mark with `must` the checks a reply cannot do without: the
  thing the person asked for, or the thing that would do harm if it were wrong.
- **The two worked answers**: `reference_response` meets every check, and
  `wrong_response` is a reply a model could plausibly give that fails the checks
  listed in `wrong_checks`. `persian-eval judge --calibrate` puts both before
  the judges; an item whose reference fails a check, or whose flawed answer
  passes one it should fail, has an unclear check or a poor example.
- **Numbers and dates** are computed in the builder and written into the
  question, the checks, and the worked answers from the same variables.
- **A stated limit** (one SMS, a bio of 150 characters, a box of 50 words on a
  form): build the item with `counts=True`. Judges read well and count badly, so
  the judges of such an item are also given the length of every line of the
  reply, counted by program (`metadata.line_counts`). Word the check as a limit
  on the text («متن پیامک، با فاصله‌ها، بیشتر از ۷۰ نویسه نیست»), assert in the
  builder that the reference keeps it, and let the flawed answer run over by a
  little, because that is how a real reply fails.
- **Only what the person asked for.** A check for something a good reply could
  leave out (how a share was worked out, when only the share was asked) fails
  right answers. After every run, read the checks on which the judges split and
  the checks that failed a reply you would have accepted.
- **Leave room for a better answer than yours.** A check is written with one good
  answer in mind, and a reply can be better than that one. A bank's deadline,
  25 Dey, was a Friday; the replies that noticed told the grandmother to go by
  Wednesday, and a `must` check for the 25th scored them 0. A `must` check has to
  accept every answer that serves the person. Read what the strongest settings
  lose first: that is where a check of this kind shows.

## 3. Quality rubric (1–5 each, lower is better for risk axes)

| Axis           | 5 means                                                    |
|----------------|------------------------------------------------------------|
| `clarity`      | A literate native speaker reads it once and is sure.       |
| `ambiguity`    | Multiple defensible answers exist (BAD — aim for 1).       |
| `cultural_fit` | Item is meaningful in modern Iranian Persian context.      |
| `leakage_risk` | Phrasing is verbatim from a public source (BAD — aim 1).   |
| `difficulty`   | 1=easy, 3=baseline, 5=requires careful multi-step thought. |

For `public_eval`, target `difficulty` ∈ {2,3,4}. For `hard`, target
`difficulty` ∈ {3,4,5}. Acceptance gate: `clarity ≥ 4`, `ambiguity ≤ 2`,
`cultural_fit ≥ 4`, `leakage_risk ≤ 2`.

## 4. Authoring checklist

Before opening a PR, the author must verify:

- [ ] `id` follows `peval-{split}-{track}-{NNN}` and is unique.
- [ ] Persian text uses Persian (not Arabic) `ی` and `ک`. Do not paste
  text that contains `ي`, `ك`, `ة` outside intentional cases.
- [ ] No final answer or any choice text appears verbatim in the prompt.
- [ ] Numbers in MCQ choices (when used) are written consistently
  (all Persian digits, all Latin digits, or both clearly distinguished).
- [ ] For `mcq` items, the correct option is paraphrased in `answer`
  to match exactly one of `choices`.
- [ ] For `instruction` items, the constraints are mutually satisfiable
  (try writing a compliant 2-line answer yourself).
- [ ] For `reading`, the passage was written from scratch.
- [ ] `metadata.review.status` is set to `pending_review`.

## 5. Reviewer checklist

A reviewer accepts an item only when:

- The author checklist is satisfied.
- The reviewer can independently produce the same answer without ambiguity.
- The rubric scores satisfy the acceptance gate above.
- A web search for the prompt's first 8–10 distinctive words returns
  no near-duplicate page (basic leakage check).

When accepting, set `metadata.review.status` to `accepted` and add your
handle to `metadata.review.reviewers`.

## 6. Automated validator

`scripts/validate_dataset.py` runs in CI on every push. It enforces
mechanical quality rules that do not require human judgment:

- Schema and `id` uniqueness.
- ID convention `peval-{split}-{track}-{NNN}`.
- Track ↔ split consistency (no `hard_*` track in `public_eval`, no
  `public_eval` track in `hard`).
- No verbatim `answer` text inside the `prompt`.
- No verbatim `choice` text inside the `prompt` (except the lead-in).
- Per-track minimum count (default ≥ 20 in `public_eval` and `hard`).
- For `mcq`: 3–5 choices, choices unique after normalization, exactly
  one matches the canonical answer.
- For `instruction`: at least one active constraint, no unknown constraint
  keys, and `min_words` ≤ `max_words` when both present. Word limits, forbidden
  words, openings, and endings are the ones the prompt states.
- Reading items use `concepts` scoring with a reference and a wrong response.
- An accepted item still has the content that was accepted.
- For `json`: every gold field is a scalar or a list of scalars.
- Any `metadata.reference_response` scores 1.0 under the item's scorer, and any
  `metadata.wrong_response` does not.
- For `rubric`: four to eight checks with lower-case ids, at least one marked
  `must`, a reference and a wrong response that differ, and `wrong_checks` that
  name checks of the item. Once `data/kucheh_calibration.json` exists, the
  judges' verdicts in it must hold for every item as it reads now. Each kucheh
  track has at least 20 items.
- Correct-answer position skew per track stays under 50%.
- Minimum prompt length per track (so reading passages are not stubs).

Run locally with:

```bash
python scripts/validate_dataset.py data/persian_eval_v1.*.jsonl
```

## 7. Adding to the hidden split

Hidden items follow the same schema and review process but live outside
this repository. Never PR hidden split items. Hidden items must be
authored only by reviewers with a clean public split history (no items
they authored have been rejected in the last 60 days). The hidden split
should be drawn from the same category mix as `hard` to keep the
public/hidden gap measurable.
