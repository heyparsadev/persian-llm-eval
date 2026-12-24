# Persian Eval — Frontier model benchmark report

**Runs:** Claude 4.x and GPT-5 / 5.5 on 2026-05-14, Claude 5.5 on 2026-10-08.
**Dataset:** v1.2 (December 2026): 149 `public_eval`, 145 `hard`, 150
`practical`, and 100 `challenge` questions.
**Scoring:** version 2. The saved answers of all 51 runs were scored again; no
model was called.

> **These questions are too easy for strong models.** With the wrong keys and
> broken questions fixed, 7 of the 17 runs get every compared question of
> `public_eval` and `hard` right, and every Opus 5.5 setting is at 0.98 or more
> on the two newer splits. The benchmark still separates small models, and the
> thinking levels of Sonnet 5.5. It cannot rank the models at the top.

The tables are filled from `results/` by `scripts/build_tables.py`. The number
after a column name is how many questions the column counts.

## Which answers count

An answer to an older wording of a question says nothing about the new one.
Every saved answer therefore carries a hash of the exact text the model was
sent. Once that text changes, the answer stays in the result file
(`outdated_samples`) but is not scored, and the question is left out for every
run of its split, so that all rows are compared on the same questions.

This currently leaves out 73 of the 544 questions: 25 in `public_eval`, 29 in
`hard`, 6 in `practical`, and 13 in `challenge`. Some were reworded in v1.2, and
the others after the May runs. Running the models on v1.2 brings them back.

## What changed in dataset v1.2

169 of the 554 items changed. 37 questions have a new wording and 142 keys were
corrected; some items have both.

| Problem | Fix | Items |
|---|---|---:|
| The key still answered the wording before May 2026 (`hard-math-017`, `-019`, `-025`) | The keys are 65, 1/6, and 25 | 3 |
| A rewrite of May 2026 broke the question: it no longer fitted its options, asked two things, or gave the answer away | The earlier wording is back | 4 |
| The keyed answer did not follow: a premise was missing, «باید» was read as a fact, or the passage contradicted itself | Reworded | 6 |
| The key enforced a word limit that the question never mentions | The question states it (23), or the key drops it where no reply came near it (23) | 46 |
| The key allowed more words than the question does (60 stated, 80 allowed) | The key uses the stated number | 42 |
| The key rejected correct answers, such as «هجری شمسی», `-4%`, or «ابر» for a sponge | More answers accepted | 14 |
| The key did not check a rule the question states: a forbidden word, an opening, a minimum | Checked | 4 |
| An email had to start with a greeting, and a subject line above it failed the item | The question asks for the text without a subject line | 2 |
| The reading tracks were scored by token F1, which grades wording | Scored by key ideas (below) | 61 |

New rules in `scripts/validate_dataset.py` catch most of these mistakes from now
on. One of them ties an approval to the text that was approved: an accepted item
whose question or key changes fails CI until somebody approves it again.

**What it does to the scores.** Among the answers that still match their
question, the mean of the reading tracks goes from 0.83–0.85 to 0.99–1.00 in all
three model families. On the other tracks, 52 answers go up and 16 down: Claude
5.5 +49 / −16, GPT +3 / 0, Claude 4.x 0 / 0. The 16 are replies over the word limit their question
states. Claude 5.5 moves most because only it has runs on `practical` and
`challenge`, where most of the narrow keys were.

**Key ideas for the reading tracks.** Each question lists the one to three ideas
that a right answer contains, with the wordings that express them, and the score
is the share of ideas found. To test the lists on answers they were not written
for, another model that had not seen them wrote 366 right and 244 wrong answers
in wording as varied as it could manage. On the 145 of these that were held back
until the lists were nearly final, right answers averaged 0.79 and wrong ones
0.28. Token F1 gave them 0.35 and 0.24, so it could hardly tell them apart. The
method sees which ideas a reply mentions but not how it relates them: 14 of the
58 wrong answers held back, most of which reverse a relation in the right words,
got full marks.

The published runs have an advantage here: their right replies were used to
complete the lists, and a new model gets no such help. One right answer that the
lists miss costs about 1 pp on `hard`, so read a new run's reading replies below
1.0 before comparing it.

## Scoring version 2

Version 1 of the scorer failed many correct answers. Checking all 7,183 saved
answers led to the rules below. Each one is a test built from the reply that
exposed it ([`tests/test_scoring_v2.py`](../tests/test_scoring_v2.py)).

| Problem in version 1 | Example | Answers changed |
|---|---|---:|
| A ZWNJ compound counted as two words, which pushed replies over their word limit | «بچه‌های بازیگوش بالاخره بستنی بزرگ بخریدند.» is six words and counted as seven | 104 up |
| A closing full stop or bold broke "must end with" | must end with «است»; the reply ends «… در تنهایی است.» | 28 up |
| Explaining a sentence failed the sentence | a correct palindrome, then «کلمه‌ها به ترتیب: …» | 21 up |
| Spacing counted as spelling | «سی‌وسه‌پل» for «سی و سه پل» | 14 up |
| Forbidden words matched inside other words | «حتما» found in «احتمالی» | 6 up |
| Numbers lost their decimal point, slash, sign, and percent | `57.142857` failed for `57.14`, while `35` would have passed for `3.5` | 5 up |
| An invisible character or `<br>` hid the option label | `<br>الف` | 4 up |
| Bold around a required opening word | `**هشدار:** …` | 2 up |
| A number from an earlier line of working passed as the answer | the reply concludes «۱۹ مارس ۲۰۲۵»; the key is 20 March | 2 down |
| Naming two options passed | «الف و ب» | 1 down |

In total 187 answers changed, 184 up and 3 down.

**Claude gained the most from it.** Claude 5.5 had +116 / −2 of 3,808 answers,
Claude 4.x +46 / −1 of 1,317, and GPT +22 / −0 of 2,058. Every family writes ZWNJ
at the same rate, but on the instruction tracks Claude fills 80–84% of the word
limit and GPT 59%, so counting compounds twice mostly pushed Claude over it.

A Claude model wrote these scoring rules and the v1.2 fixes, and it saw which
replies failed. Both deserve a second look: the scores before and after are in
the git history of `results/`, and the reason for each changed item of
`public_eval` and `hard` is in its `metadata.review.notes`.

## How the combined score moved

Mean of `public_eval` and `hard`. The last column covers fewer questions than the
other two. This table is a record and is not regenerated.

| Run | scorer 1, dataset 1.1 | scorer 2, dataset 1.1 | scorer 2, dataset 1.2 |
|---|:---:|:---:|:---:|
| claude-opus-5.5 · low | 0.912 | 0.942 | 1.000 |
| claude-opus-5.5 · medium | 0.899 | 0.932 | 1.000 |
| gpt-5 | 0.928 | 0.948 | 1.000 |
| gpt-5 + thinking (medium) | 0.913 | 0.933 | 1.000 |
| gpt-5.5 | 0.940 | 0.947 | 1.000 |
| gpt-5.5 + thinking (high) | 0.945 | 0.948 | 1.000 |
| gpt-5.5 + thinking (medium) | 0.940 | 0.947 | 1.000 |
| claude-sonnet-5.5 · high | 0.889 | 0.926 | 0.996 |
| gpt-5-mini | 0.927 | 0.937 | 0.996 |
| claude-opus-5.5 · high | 0.906 | 0.929 | 0.992 |
| claude-sonnet-5.5 · medium | 0.874 | 0.918 | 0.991 |
| claude-opus-4-7 | 0.903 | 0.947 | 0.987 |
| claude-sonnet-5.5 · low | 0.869 | 0.920 | 0.987 |
| claude-sonnet-5.5 · no thinking | 0.876 | 0.923 | 0.984 |
| claude-sonnet-4-6 | 0.920 | 0.934 | 0.983 |
| gpt-5-nano | 0.895 | 0.902 | 0.965 |
| claude-haiku-4-5 | 0.833 | 0.866 | 0.912 |

**Earlier conclusions that no longer hold:**

- *GPT-5.5 is the strongest model,* or any other order among the first rows.
- *Sonnet 4.6 beats Opus 4.7.* They are 0.4 pp apart, within noise.
- *More thinking makes Opus 4.7 worse.* Its four settings score 0.975–1.000 on
  `hard`, and none differs from standard mode by more than noise.
- *Opus 4.7 loses points to verbosity.* Its replies were inside the limits;
  version 1 miscounted the words.
- *Ambiguity is the hardest challenge track.* Its questions hid a word limit.
- *Reading is a weak spot of every model.* Token F1 graded their wording.

## Known problems

1. **The questions are too easy for strong models.** Every run answers 202 of
   the 240 compared `public_eval` and `hard` questions correctly, so only 38 can
   separate anything. Rerunning strong models on these splits will mostly give
   more scores of 1.000. Harder questions, or smaller models, would tell more.
2. **Some answers are missing.** The 73 questions left out above need new runs.
   The word limits of `challenge_ambiguity` are now stated, so its scores after a
   new run can be lower than the 1.000 of today, which covers only its
   multiple-choice half.
3. **The two newer splits await a full native-speaker review.** Their items are
   marked `pending_review`.
4. **Key ideas can be fooled** by an answer that uses the right words in the
   wrong relation (see above).
5. **The runs used different token limits.** Claude 4.x without thinking had 256
   tokens per answer, GPT 2,048 to 4,096, and Claude 5.5 4,096 plus thinking.
   Seven Claude 4.x replies on `hard` look cut off. It cost them no points, but
   the next runs should share one setting.

## Phase 1 (October 2026): Claude Opus 5.5 and Sonnet 5.5

Seven settings over all four splits (544 items each): Opus 5.5 at `low`,
`medium`, and `high` effort, and Sonnet 5.5 without thinking and at the same
three efforts. Every run went through Anthropic's own API as a Message Batch
(`configs/anthropic_models.json`), `max_new_tokens` 4096 plus the effort
headroom. `max` effort is left for phase 2.

<!-- table:claude-5.5-tokens -->
| Setting | practical (144) | challenge (87) | hard (116) | public_eval (124) | mean | cost (USD) | output tokens / item |
|---|:---:|:---:|:---:|:---:|:---:|---:|---:|
| Opus 5.5 · low | **1.000** | **0.990** | **1.000** | **1.000** | **0.998** | 0.91 | 125 |
| Opus 5.5 · medium | 0.993 | 0.980 | **1.000** | **1.000** | 0.993 | 1.10 | 161 |
| Opus 5.5 · high | 0.987 | **0.990** | 0.992 | 0.991 | 0.990 | 1.17 | 174 |
| Sonnet 5.5 · no thinking | 0.898 | 0.868 | 0.985 | 0.983 | 0.933 | 0.31 | 72 |
| Sonnet 5.5 · low | 0.938 | 0.940 | **1.000** | 0.974 | 0.963 | 0.37 | 94 |
| Sonnet 5.5 · medium | 0.909 | 0.950 | **1.000** | 0.983 | 0.961 | 0.38 | 99 |
| Sonnet 5.5 · high | 0.991 | 0.980 | 0.991 | **1.000** | 0.991 | 0.59 | 173 |
<!-- /table -->

Costs are batch prices for all 544 items; output tokens include thinking. The
intervals quoted below are paired: they compare two settings item by item over
the four splits.

**1. Run Opus 5.5 at `low` effort.** It is the cheapest setting and none of the
others scores higher: `medium` is 0.4 pp behind (95% interval 0.0 to 1.1) and
`high` 0.7 pp (0.2 to 1.5). They cost 20–30% more and gain nothing.

**2. Sonnet 5.5 needs `high` effort.** `high` beats `medium` by 3.0 pp (1.4 to
4.8) for about 55% more cost. It is then only 0.7 pp behind Opus 5.5 · low (0.0
to 1.4) at two thirds of the price. Without thinking, Sonnet scores 0.933 for
$0.31, the cheapest result by far.

**3. Only word play and constrained writing separate the settings.**
`challenge_wordplay` runs from 0.45 (Sonnet without thinking) to 1.00 (Opus),
`practical_creative` from 0.64 to 1.00, and `practical_writing` from 0.74 to
1.00. On every other track of the two newer splits, all seven settings score
0.90 or more; `challenge_grounding`, `practical_extraction`, and
`practical_pragmatics` are at 1.0 throughout.

**4. Opus 5.5's safety classifier refuses mistyped Persian.** The
wrong-keyboard-layout items in `practical_editing` (`003`–`005`, Persian typed
on an English layout) were declined with `stop_reason: refusal`, category
`cyber`: three refusals across Opus `medium` and `high`, while Opus `low` and
every Sonnet setting answered them. Refusals score 0, which costs Opus `high`
8 pp on that track (2 of 25 items). It is a real false positive
for a common Persian user habit.

**5. The cost estimate was more than ten times too high.** The whole phase cost
**$4.83** against an estimate of about $55. The models think far less than
assumed on these short items (72–174 output tokens per item, answer
included, against 600–4,000 assumed thinking tokens), and Claude 5.5 reads
about 1.4 Persian characters per token, not 1.0.

**Data fix found by this run.** The prompt of `peval-hard-reading-025` had
been replaced by a reviewer note during the v1.1 review pass (commit
`5b390f7`), so phase-1 models saw no passage (Opus declined it twice as
`reasoning_extraction`). The prompt is restored, with the reviewer's
suggested constraint added, so no run has a valid answer to this item yet.
Opus 5.5 `high` also returned two MCQ answers with no text block (3 output
tokens, `end_turn`); the backend now records the content block types of
empty answers.

## All models on public_eval and hard

<!-- table:all-models -->
| Rank | Run | public_eval (124) | hard (116) | combined |
|:---:|---|:---:|:---:|:---:|
| 1 | claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** |
| 1 | claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5 | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5.5 | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** |
| 8 | claude-sonnet-5.5 · high | **1.000** | 0.991 | 0.996 |
| 8 | gpt-5-mini | **1.000** | 0.992 | 0.996 |
| 10 | claude-opus-5.5 · high | 0.991 | 0.992 | 0.992 |
| 11 | claude-sonnet-5.5 · medium | 0.983 | **1.000** | 0.991 |
| 12 | claude-opus-4-7 | 0.991 | 0.982 | 0.987 |
| 12 | claude-sonnet-5.5 · low | 0.974 | **1.000** | 0.987 |
| 14 | claude-sonnet-5.5 · no thinking | 0.983 | 0.985 | 0.984 |
| 15 | claude-sonnet-4-6 | 0.991 | 0.975 | 0.983 |
| 16 | gpt-5-nano | 0.986 | 0.943 | 0.965 |
| 17 | claude-haiku-4-5 | 0.940 | 0.885 | 0.912 |
<!-- /table -->

Scores are macro-averages over the five tracks of a split; `combined` is the
plain mean of the two splits, and rows with the same score share a rank. The
first 13 rows cannot be told apart from the first one (paired bootstrap, 95%).
The last four can.

![Overall score of every run on the hard split with its 95% interval](charts/overall_hard.png)

A run without a single mistake has an interval of zero width, because resampling
its answers changes nothing. It does not mean certainty: 116 right answers out of
116 still fit a true error rate of up to about 2.5%.

## Per-track scores

### public_eval

<!-- table:tracks-public_eval -->
| Run | culture (27) | instruction (23) | knowledge (23) | reading (29) | short_qa (22) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.5 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5-mini | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-4-7 | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-opus-5.5 · high | **1.000** | **1.000** | 0.957 | **1.000** | **1.000** | 0.991 |
| claude-sonnet-4-6 | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| gpt-5-nano | **1.000** | **1.000** | **1.000** | 0.977 | 0.955 | 0.986 |
| claude-sonnet-5.5 · medium | **1.000** | 0.913 | **1.000** | **1.000** | **1.000** | 0.983 |
| claude-sonnet-5.5 · no thinking | **1.000** | 0.913 | **1.000** | **1.000** | **1.000** | 0.983 |
| claude-sonnet-5.5 · low | **1.000** | 0.870 | **1.000** | **1.000** | **1.000** | 0.974 |
| claude-haiku-4-5 | 0.963 | 0.870 | 0.957 | **1.000** | 0.909 | 0.940 |
<!-- /table -->

### hard

<!-- table:tracks-hard -->
| Run | culture (26) | instruction (23) | math (26) | reading (21) | reasoning (20) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-4-7 + thinking (high) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.5 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · high | 0.962 | **1.000** | **1.000** | **1.000** | **1.000** | 0.992 |
| gpt-5-mini | 0.962 | **1.000** | **1.000** | **1.000** | **1.000** | 0.992 |
| claude-sonnet-5.5 · high | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-sonnet-5.5 · no thinking | **1.000** | **1.000** | 0.923 | **1.000** | **1.000** | 0.985 |
| claude-opus-4-7 + thinking (medium) | **1.000** | 0.957 | 0.962 | **1.000** | **1.000** | 0.984 |
| claude-opus-4-7 | **1.000** | **1.000** | 0.962 | **1.000** | 0.950 | 0.982 |
| claude-opus-4-7 + thinking (low) | **1.000** | 0.913 | 0.962 | **1.000** | **1.000** | 0.975 |
| claude-sonnet-4-6 | **1.000** | **1.000** | 0.923 | **1.000** | 0.950 | 0.975 |
| gpt-5-nano | 0.962 | **1.000** | **1.000** | 0.905 | 0.850 | 0.943 |
| claude-haiku-4-5 | 0.962 | 0.739 | 0.923 | **1.000** | 0.800 | 0.885 |
<!-- /table -->

![Score per track on the hard split](charts/track_heatmap.png)

### practical

<!-- table:tracks-practical -->
| Run | creative (25) | editing (25) | extraction (25) | numbers (25) | pragmatics (25) | writing (19) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · medium | **1.000** | 0.960 | **1.000** | **1.000** | **1.000** | **1.000** | 0.993 |
| claude-sonnet-5.5 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 0.947 | 0.991 |
| claude-opus-5.5 · high | **1.000** | 0.920 | **1.000** | **1.000** | **1.000** | **1.000** | 0.987 |
| claude-sonnet-5.5 · low | 0.880 | **1.000** | **1.000** | 0.960 | **1.000** | 0.789 | 0.938 |
| claude-sonnet-5.5 · medium | 0.760 | **1.000** | **1.000** | 0.960 | **1.000** | 0.737 | 0.909 |
| claude-sonnet-5.5 · no thinking | 0.640 | **1.000** | **1.000** | 0.960 | **1.000** | 0.789 | 0.898 |
<!-- /table -->

### challenge

<!-- table:tracks-challenge -->
| Run | ambiguity (10) | grounding (20) | multihop (17) | premise (20) | wordplay (20) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-5.5 · high | **1.000** | **1.000** | **1.000** | **0.950** | **1.000** | **0.990** |
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **0.950** | **1.000** | **0.990** |
| claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** | 0.900 | **1.000** | 0.980 |
| claude-sonnet-5.5 · high | **1.000** | **1.000** | **1.000** | **0.950** | 0.950 | 0.980 |
| claude-sonnet-5.5 · medium | **1.000** | **1.000** | **1.000** | 0.900 | 0.850 | 0.950 |
| claude-sonnet-5.5 · low | **1.000** | **1.000** | **1.000** | 0.900 | 0.800 | 0.940 |
| claude-sonnet-5.5 · no thinking | **1.000** | **1.000** | 0.941 | **0.950** | 0.450 | 0.868 |
<!-- /table -->

Regenerate the charts with `python3 scripts/build_charts.py` (requires
`pip install -e ".[viz]"`).

## Key findings

### 1. The older splits cannot rank strong models
Seven runs from three models are at exactly 1.000 on 240 questions, and 13 of
the 17 rows are statistically level. The gaps published before December 2026
came from the scorer and from broken questions: of the 263 answers on which
these seven runs had lost points, 184 were reading answers marked down for their
wording and 73 belong to questions that have been reworded since.

### 2. The small models do fall behind
gpt-5-nano is 3.5 pp behind the first rows (95% interval 1.3 to 6.1) and
claude-haiku-4-5 is 8.8 pp behind (5.6 to 12.5). Haiku loses most on
`hard_instruction` (0.739) and `hard_reasoning` (0.800), nano on
`hard_reasoning` (0.850) and `hard_reading` (0.905).

### 3. More thinking makes no measurable difference here, except for Sonnet 5.5
On `hard`, Opus 4.7 scores 0.982 without thinking and 0.975, 0.984, and 1.000 at
low, medium, and high effort. gpt-5 and gpt-5.5 are at 1.000 with and without it.
Sonnet 5.5 is the exception (see phase 1).

### 4. gpt-5-mini is the value pick among the GPT models
At 0.996 combined it is 0.4 pp behind gpt-5, within noise, at a fraction of the
cost.

## Methodology notes

### Prompt
For `exact`, `f1`, and `concepts` scoring the prompt ends with:
> فقط پاسخ نهایی را در یک خط بنویس. بدون توضیح، بدون فرمول، بدون
> مارک‌داون، بدون پیشوند «پاسخ:».

The prompt is identical across every model and mode.

### Scoring
- MCQ — first label or first matched choice text wins; two labels score 0.
- exact — the line that states the final answer must give an accepted answer,
  so "...بنابراین عدد پنجم ۲۰ است" scores against accepted "۲۰", and a number
  that appears only in earlier lines of working does not.
- concepts — the share of the answer's key ideas that the reply mentions, in any
  of the listed wordings, whatever the spacing or word ending (reading tracks).
- f1 — best F1 between the prediction and any accepted answer, evaluated
  both on the full candidate and on every sliding window of size |gold| (only
  the five Finglish items of `practical_editing`).
- instruction — strict pass/fail on the constraint dict; partial credit is
  not given.

### Cost (approximate)

| Model | Per split | Both splits |
|---|:---:|:---:|
| claude-haiku-4-5 | $0.11 | $0.22 |
| gpt-5-nano | ~$0.05 | ~$0.10 |
| gpt-5-mini | ~$0.15 | ~$0.30 |
| claude-sonnet-4-6 | $0.32 | $0.64 |
| gpt-5 standard | ~$0.40 | ~$0.80 |
| gpt-5.5 standard | ~$0.50 | ~$1.00 |
| claude-opus-4-7 | $1.58 | $3.16 |
| gpt-5 / 5.5 +thinking | ~$1–4 | ~$2–8 |

Total spend across this report (Claude + every GPT variant): under $25.

### Operational notes from the Codex run
- Chat Completions for the GPT-5 family required swapping `max_tokens` →
  `max_completion_tokens`; Codex did this transparently with a local proxy.
- Several reasoning runs needed `max_new_tokens=2048` or more — the
  default 512 produced empty outputs.
- gpt-5-nano on `hard` has 3 empty predictions out of 150 (in
  `hard_reasoning` and `hard_instruction`); all three are scored 0. Wall-time
  for the full Codex job was about three hours, dominated by the
  reasoning-mode runs.

### Review log
Every v1.1 item that was previously `pending_review` went through a
model-assisted review pass. The proposals are captured in
`scripts/review_pending_items.py` output (gitignored at
`data/review_proposals.jsonl`) and applied via
`scripts/apply_review_decisions.py`. Summary of decisions:

- **85 items** accepted as-is (only rubric tweaks proposed).
- **44 items** accepted with no content change (rubric notes only).
- **66 items** had safe additions applied (extra accepted-answer
  phrasings, loosened word bounds).
- **45 items** had `rewrite_prompt` proposals applied for clarity.
- **14 items** got individual decisions: 4 reasoning/math items had
  genuinely wrong labelled answers and were fixed; 5 culture MCQ items
  had stylistic replacement suggestions that would have broken the
  MCQ choice match, so the suggestion was rejected; 5 instruction/
  reading items needed only metadata tweaks.
- **6 items** rejected and removed from the dataset entirely: factual
  or logical errors that penalised correct model answers
  (`peval-public-shortqa-027`, `peval-hard-reasoning-014`,
  `peval-hard-reading-028`, `peval-hard-culture-012`,
  `peval-hard-math-029`, `peval-hard-culture-008`).

In December 2026 the maintainer approved the v1.2 changes: the new wordings, the
changed keys, the key ideas of all 61 reading items, and the 38 rewrites of May
2026 that v1.2 keeps. The changed items of `dev`, `public_eval`, and `hard` are
`accepted` again; `practical` and `challenge` stay `pending_review` as a whole.

### Next run

The next revision adds two splits — `practical` (150 everyday-use and
creative items) and `challenge` (100 items on false premises, unanswerable
questions, ambiguity, chained knowledge, and word play) — and runs a new
model matrix — Claude Fable 5.1 and Opus 5.5, GPT-6 Astra / Sol / Luna,
Gemini, Grok, DeepSeek — through OpenRouter with per-call cost tracking
(estimated at about $102 for all four splits). A Claude-only matrix runs on
Anthropic's own API as Message Batches: Opus 5.5 at low, medium, and high
effort and Sonnet 5.5 without thinking and at the same three levels; its
results are in "Phase 1" above (actual cost $4.83). Max effort for both
follows in phase 2. See [`ROADMAP_FA.md`](ROADMAP_FA.md),
`configs/openrouter_models.json`, and `configs/anthropic_models.json`. The
OpenRouter matrix has not been run yet.

### Limitations
- 20 to 30 items per track keep the bootstrap CI of one track at roughly ±5 to
  ±7 percentage points.
- Open-weight model results from earlier in the repo
  (`results/legacy/qwen*.json`, `results/legacy/llama*.json`, etc.) were
  run against the v1 baseline (20 items, strict scoring) and are
  **not** comparable to this report. Smaller open-weight models are where the
  benchmark still has room to separate, so running them on v1.2 is worthwhile.
- The review pass was model-assisted; a strong reviewer (Sonnet 4.6 /
  Haiku 4.5) flagged issues and proposed fixes, and a human applied the
  decisions in bulk. Edge cases were inspected individually but the
  bulk of the changes are still essentially model-graded. The three wrong
  keys and the four broken rewrites fixed in v1.2 come from that step, and
  the reviewer models are also among the ranked ones. A second human pass
  is needed.
