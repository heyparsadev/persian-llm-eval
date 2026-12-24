# Persian Eval — Frontier model benchmark report

**Runs:** Claude 4.x and GPT-5 / 5.5 on 2026-05-14, Claude 5.5 on 2026-10-08.
**Scoring:** version 2, applied to all of them in December 2026. No model was
called again.
**Dataset:** persian_eval_v1.1 after review (149 `public_eval` + 145 `hard`
items), plus `practical` (150) and `challenge` (100).

> **Provisional.** Scoring version 2 fixed how answers are graded. Some
> questions still have problems of their own
> ([listed below](#known-problems)), and those move the order of the
> models. Read the tables as groups, not as a ranking.

The tables are filled from `results/` by `scripts/build_tables.py`.

## Scoring version 2

Version 1 failed many correct answers. Checking all 7,183 saved answers led to
the rules below. Each one is now a test built from the reply that exposed it
([`tests/test_scoring_v2.py`](../tests/test_scoring_v2.py)).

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

In total 187 answers changed, 184 up and 3 down. Of the 104 word-count changes,
88 are inside the limit the question states, 14 answer questions that state no
number, and 2 pass only because the key is looser than the question (problem 4
below).

**Claude gains the most.** Claude 5.5 has +116 / −2 of 3,808 answers, Claude 4.x
+46 / −1 of 1,317, and GPT +22 / −0 of 2,058. Every family writes ZWNJ at the
same rate (10 to 11 compounds per 100 words). The difference is length: on the
instruction tracks Claude fills 80–84% of the word limit on average and GPT
59%, so counting compounds twice pushed Claude over the limit and rarely GPT.
A Claude model wrote these changes, so they deserve a second look; the scores
before and after are in the git history of `results/`.

| Run | v1 (rank) | v2 (rank) | change |
|---|:---:|:---:|:---:|
| gpt-5 | 0.928 (4) | 0.948 (1) | +2.0 pp |
| gpt-5.5 + thinking (high) | 0.945 (1) | 0.948 (2) | +0.3 pp |
| gpt-5.5 | 0.940 (2) | 0.947 (3) | +0.7 pp |
| gpt-5.5 + thinking (medium) | 0.940 (3) | 0.947 (4) | +0.7 pp |
| claude-opus-4-7 | 0.903 (10) | 0.947 (5) | +4.3 pp |
| claude-opus-5.5 · low | 0.912 (8) | 0.942 (6) | +3.0 pp |
| gpt-5-mini | 0.927 (5) | 0.937 (7) | +1.0 pp |
| claude-sonnet-4-6 | 0.920 (6) | 0.934 (8) | +1.3 pp |
| gpt-5 + thinking (medium) | 0.913 (7) | 0.933 (9) | +2.0 pp |
| claude-opus-5.5 · medium | 0.899 (11) | 0.932 (10) | +3.4 pp |
| claude-opus-5.5 · high | 0.906 (9) | 0.929 (11) | +2.3 pp |
| claude-sonnet-5.5 · high | 0.889 (13) | 0.926 (12) | +3.7 pp |
| claude-sonnet-5.5 · no thinking | 0.876 (14) | 0.923 (13) | +4.7 pp |
| claude-sonnet-5.5 · low | 0.869 (16) | 0.920 (14) | +5.0 pp |
| claude-sonnet-5.5 · medium | 0.874 (15) | 0.918 (15) | +4.3 pp |
| gpt-5-nano | 0.895 (12) | 0.902 (16) | +0.7 pp |
| claude-haiku-4-5 | 0.833 (17) | 0.866 (17) | +3.3 pp |

Mean of `public_eval` and `hard`. This table is a record of the change and is
not regenerated.

**Earlier conclusions that no longer hold:**

- *GPT-5.5 is the strongest model.* gpt-5, gpt-5.5, claude-opus-4-7, and
  claude-opus-5.5 · low are now within 0.7 pp of each other.
- *Sonnet 4.6 beats Opus 4.7.* Opus 4.7 is now 1.3 pp ahead, which is within
  noise. Its `hard_instruction` score went from 0.733 to 0.967.
- *More thinking makes Opus 4.7 worse.* Its four settings score 0.917–0.935 on
  `hard`, and none differs from standard mode by more than noise.
- *Opus 4.7 loses points to verbosity.* Its replies were inside the limits;
  version 1 miscounted the words.

## Known problems

These need changes to the questions or new runs, so scoring version 2 leaves
them alone.

1. **Three wrong answer keys.** `peval-hard-math-017`, `-019`, and `-025` were
   rewritten during the v1.1 review, but their keys were not. The correct
   answers are now 65, 1/6, and 25; the keys still say 30, 1/3, and 5. Runs from
   before the rewrite score 1 on them and Claude 5.5 scores 0, which costs each
   Claude 5.5 row about 1 pp in the combined column.
2. **Older runs answered other questions.** 44 of the 294 `public_eval` and
   `hard` items were reworded after the May runs. On the 250 items that never
   changed, the top of the table is gpt-5 (0.956), claude-opus-5.5 · low
   (0.954), gpt-5.5 + thinking (medium) (0.953), and claude-opus-4-7 (0.952).
3. **Unstated word limits.** 44 instruction items, 36 of them in `practical` and
   `challenge`, enforce a word limit that the question never mentions. They
   cause 110 of the 215 instruction failures that are left, and 64 of the 97 in
   `challenge`.
4. **Word limits looser than the question.** 42 keys allow more words than the
   question does (60 stated, 80 allowed), a margin that made up for counting
   ZWNJ compounds twice. 22 answers pass although they are over the stated
   limit.
5. **Two rewrites that no longer fit their options:** `peval-public-knowledge-017`
   and `-023`.
6. **Answer lists that are too narrow,** for example
   `peval-practical-writing-003`, `peval-challenge-premise-017`, and
   `peval-hard-math-001`, which rejects "−4%".
7. **The reading tracks grade wording.** Token F1 gives a correct answer in other
   words as little as 0.2, so no run passes 0.79 on `hard_reading`.
8. **The runs used different token limits.** Claude 4.x without thinking had 256
   tokens per answer, GPT 2,048 to 4,096, and Claude 5.5 4,096 plus thinking.
   Seven Claude 4.x replies on `hard` look cut off. Two passed anyway and five
   were already over their word limit, so the cap cost no points here, but the
   next runs should share one setting.

## Phase 1 (October 2026): Claude Opus 5.5 and Sonnet 5.5

Seven settings over all four splits (544 items each): Opus 5.5 at `low`,
`medium`, and `high` effort, and Sonnet 5.5 without thinking and at the same
three efforts. Every run went through Anthropic's own API as a Message Batch
(`configs/anthropic_models.json`), `max_new_tokens` 4096 plus the effort
headroom. `max` effort is left for phase 2.

<!-- table:claude-5.5-tokens -->
| Setting | practical | challenge | hard | public_eval | mean | cost (USD) | output tokens / item |
|---|:---:|:---:|:---:|:---:|:---:|---:|---:|
| Opus 5.5 · low | **0.970** | **0.930** | **0.910** | **0.974** | **0.946** | 0.91 | 125 |
| Opus 5.5 · medium | 0.964 | 0.920 | 0.907 | 0.958 | 0.937 | 1.10 | 161 |
| Opus 5.5 · high | 0.957 | 0.920 | 0.895 | 0.964 | 0.934 | 1.17 | 174 |
| Sonnet 5.5 · no thinking | 0.879 | 0.750 | 0.890 | 0.956 | 0.869 | 0.31 | 72 |
| Sonnet 5.5 · low | 0.925 | 0.820 | 0.901 | 0.938 | 0.896 | 0.37 | 94 |
| Sonnet 5.5 · medium | 0.910 | 0.820 | 0.894 | 0.942 | 0.891 | 0.38 | 99 |
| Sonnet 5.5 · high | 0.957 | 0.850 | 0.895 | 0.957 | 0.915 | 0.59 | 173 |
<!-- /table -->

Costs are batch prices for all 544 items; output tokens include thinking.
The 95% bootstrap intervals are about ±3 pp on practical, hard, and
public_eval and ±6 pp on challenge. The intervals quoted below are paired: they
compare two settings item by item.

**1. Run Opus 5.5 at `low` effort.** It is the cheapest setting and has the
highest score, although its lead over `medium` (0.9 pp) and `high` (1.2 pp) is
within noise. The other two cost 20–30% more and gain nothing.

**2. Sonnet 5.5 needs `high` effort.** `high` beats `medium` by 2.3 pp over the
four splits (95% interval 0.7 to 4.0) for about 55% more cost. Without
thinking, Sonnet scores 0.869 for $0.31, the cheapest result by far. Opus 5.5 ·
low is still 3.2 pp ahead of Sonnet · high (1.4 to 5.0).

**3. The challenge split separates models best.** It spreads the seven settings
18 pp apart (0.75–0.93), against 4 pp on public_eval. `challenge_wordplay`
separates Sonnet without thinking (0.45) from Opus (1.00).
`challenge_ambiguity` is the lowest track (0.50–0.70), but much of that comes
from unstated word limits. `challenge_grounding` is at 1.0 for every setting
and needs harder items.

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
suggested constraint added; this item's phase-1 scores are not meaningful.
Opus 5.5 `high` also returned two MCQ answers with no text block (3 output
tokens, `end_turn`); the backend now records the content block types of
empty answers.

## All models on public_eval and hard

<!-- table:all-models -->
| Rank | Run | public_eval | hard | combined |
|:---:|---|:---:|:---:|:---:|
| 1 | gpt-5 | 0.973 | **0.924** | **0.948** |
| 2 | gpt-5.5 + thinking (high) | **0.977** | 0.920 | 0.948 |
| 3 | gpt-5.5 | 0.976 | 0.918 | 0.947 |
| 4 | gpt-5.5 + thinking (medium) | 0.972 | 0.921 | 0.947 |
| 5 | claude-opus-4-7 | 0.970 | 0.923 | 0.947 |
| 6 | claude-opus-5.5 · low | 0.974 | 0.910 | 0.942 |
| 7 | gpt-5-mini | 0.963 | 0.911 | 0.937 |
| 8 | claude-sonnet-4-6 | 0.965 | 0.902 | 0.934 |
| 9 | gpt-5 + thinking (medium) | 0.968 | 0.898 | 0.933 |
| 10 | claude-opus-5.5 · medium | 0.958 | 0.907 | 0.932 |
| 11 | claude-opus-5.5 · high | 0.964 | 0.895 | 0.929 |
| 12 | claude-sonnet-5.5 · high | 0.957 | 0.895 | 0.926 |
| 13 | claude-sonnet-5.5 · no thinking | 0.956 | 0.890 | 0.923 |
| 14 | claude-sonnet-5.5 · low | 0.938 | 0.901 | 0.920 |
| 15 | claude-sonnet-5.5 · medium | 0.942 | 0.894 | 0.918 |
| 16 | gpt-5-nano | 0.946 | 0.857 | 0.902 |
| 17 | claude-haiku-4-5 | 0.903 | 0.829 | 0.866 |
<!-- /table -->

Scores are macro-averages over the five tracks of a split; `combined` is the
plain mean of the two splits. No two of the first seven rows differ by more than
sampling noise (paired bootstrap, 95%), neither on all items nor on the 250 that
never changed.

![Overall score of every run on the hard split with its 95% interval](charts/overall_hard.png)

![Best run of each model, public_eval against hard](charts/public_vs_hard.png)

## Per-track scores

### public_eval (29–30 items per track)

<!-- table:tracks-public_eval -->
| Run | culture | instruction | knowledge | reading | short_qa | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** | 0.920 | 0.966 | **0.977** |
| gpt-5.5 | **1.000** | **1.000** | **1.000** | 0.913 | 0.966 | 0.976 |
| claude-opus-5.5 · low | **1.000** | 0.967 | **1.000** | 0.903 | **1.000** | 0.974 |
| gpt-5 | **1.000** | **1.000** | **1.000** | 0.899 | 0.966 | 0.973 |
| gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** | 0.895 | 0.966 | 0.972 |
| claude-opus-4-7 | **1.000** | 0.967 | 0.967 | **0.950** | 0.966 | 0.970 |
| gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** | 0.875 | 0.966 | 0.968 |
| claude-sonnet-4-6 | **1.000** | 0.967 | **1.000** | 0.928 | 0.931 | 0.965 |
| claude-opus-5.5 · high | **1.000** | 0.967 | 0.967 | 0.922 | 0.966 | 0.964 |
| gpt-5-mini | **1.000** | **1.000** | 0.967 | 0.881 | 0.966 | 0.963 |
| claude-opus-5.5 · medium | **1.000** | 0.967 | 0.967 | 0.892 | 0.966 | 0.958 |
| claude-sonnet-5.5 · high | **1.000** | 0.933 | **1.000** | 0.884 | 0.966 | 0.957 |
| claude-sonnet-5.5 · no thinking | **1.000** | 0.900 | **1.000** | 0.882 | **1.000** | 0.956 |
| gpt-5-nano | **1.000** | 0.967 | **1.000** | 0.834 | 0.931 | 0.946 |
| claude-sonnet-5.5 · medium | **1.000** | 0.833 | **1.000** | 0.875 | **1.000** | 0.942 |
| claude-sonnet-5.5 · low | **1.000** | 0.833 | **1.000** | 0.889 | 0.966 | 0.938 |
| claude-haiku-4-5 | 0.967 | 0.833 | 0.967 | 0.888 | 0.862 | 0.903 |
<!-- /table -->

### hard (28–30 items per track)

<!-- table:tracks-hard -->
| Run | culture | instruction | math | reading | reasoning | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-4-7 + thinking (high) | **1.000** | 0.967 | **1.000** | 0.741 | 0.966 | **0.935** |
| claude-opus-4-7 + thinking (medium) | **1.000** | 0.933 | 0.966 | 0.757 | 0.966 | 0.924 |
| gpt-5 | **1.000** | 0.967 | **1.000** | 0.688 | 0.966 | 0.924 |
| claude-opus-4-7 | **1.000** | 0.967 | 0.966 | 0.753 | 0.931 | 0.923 |
| gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** | 0.710 | 0.897 | 0.921 |
| gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** | 0.702 | 0.897 | 0.920 |
| gpt-5.5 | **1.000** | **1.000** | **1.000** | 0.695 | 0.897 | 0.918 |
| claude-opus-4-7 + thinking (low) | **1.000** | 0.867 | 0.966 | **0.789** | 0.966 | 0.917 |
| gpt-5-mini | 0.964 | 0.967 | 0.966 | 0.695 | 0.966 | 0.911 |
| claude-opus-5.5 · low | **1.000** | 0.967 | 0.897 | 0.688 | **1.000** | 0.910 |
| claude-opus-5.5 · medium | **1.000** | 0.933 | 0.897 | 0.703 | **1.000** | 0.907 |
| claude-sonnet-4-6 | **1.000** | 0.933 | 0.931 | 0.715 | 0.931 | 0.902 |
| claude-sonnet-5.5 · low | **1.000** | 0.900 | 0.897 | 0.710 | **1.000** | 0.901 |
| gpt-5 + thinking (medium) | **1.000** | 0.933 | 0.966 | 0.658 | 0.931 | 0.898 |
| claude-sonnet-5.5 · high | **1.000** | 0.900 | 0.897 | 0.713 | 0.966 | 0.895 |
| claude-opus-5.5 · high | 0.964 | 0.933 | 0.897 | 0.680 | **1.000** | 0.895 |
| claude-sonnet-5.5 · medium | **1.000** | 0.933 | 0.897 | 0.709 | 0.931 | 0.894 |
| claude-sonnet-5.5 · no thinking | **1.000** | 0.933 | 0.828 | 0.721 | 0.966 | 0.890 |
| gpt-5-nano | 0.964 | 0.933 | 0.966 | 0.629 | 0.793 | 0.857 |
| claude-haiku-4-5 | 0.964 | 0.733 | 0.931 | 0.686 | 0.828 | 0.829 |
<!-- /table -->

![Score per track on the hard split](charts/track_heatmap.png)

![Opus 4.7 at four thinking levels on the hard split](charts/opus_thinking.png)

### practical (25 items per track)

<!-- table:tracks-practical -->
| Run | creative | editing | extraction | numbers | pragmatics | writing | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-5.5 · low | **1.000** | **1.000** | 0.982 | **1.000** | **1.000** | 0.840 | **0.970** |
| claude-opus-5.5 · medium | 0.960 | 0.960 | 0.982 | **1.000** | **1.000** | 0.880 | 0.964 |
| claude-opus-5.5 · high | 0.960 | 0.880 | 0.982 | **1.000** | **1.000** | **0.920** | 0.957 |
| claude-sonnet-5.5 · high | **1.000** | 0.960 | 0.982 | **1.000** | **1.000** | 0.800 | 0.957 |
| claude-sonnet-5.5 · low | 0.880 | 0.960 | **0.992** | 0.960 | **1.000** | 0.760 | 0.925 |
| claude-sonnet-5.5 · medium | 0.760 | **1.000** | 0.982 | 0.960 | **1.000** | 0.760 | 0.910 |
| claude-sonnet-5.5 · no thinking | 0.640 | 0.960 | **0.992** | 0.960 | **1.000** | 0.720 | 0.879 |
<!-- /table -->

### challenge (20 items per track)

<!-- table:tracks-challenge -->
| Run | ambiguity | grounding | multihop | premise | wordplay | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-5.5 · low | **0.700** | **1.000** | **1.000** | **0.950** | **1.000** | **0.930** |
| claude-opus-5.5 · high | 0.650 | **1.000** | **1.000** | **0.950** | **1.000** | 0.920 |
| claude-opus-5.5 · medium | **0.700** | **1.000** | 0.950 | **0.950** | **1.000** | 0.920 |
| claude-sonnet-5.5 · high | 0.550 | **1.000** | 0.850 | 0.900 | 0.950 | 0.850 |
| claude-sonnet-5.5 · low | 0.500 | **1.000** | 0.900 | 0.900 | 0.800 | 0.820 |
| claude-sonnet-5.5 · medium | 0.500 | **1.000** | 0.850 | 0.900 | 0.850 | 0.820 |
| claude-sonnet-5.5 · no thinking | 0.500 | **1.000** | 0.850 | **0.950** | 0.450 | 0.750 |
<!-- /table -->

Regenerate the charts with `python3 scripts/build_charts.py` (requires
`pip install -e ".[viz]"`).

## Key findings

### 1. The top of the table cannot be ordered
The first seven runs sit within 1.1 pp of each other, which is less than this
benchmark can resolve. The older splits are close to their ceiling: 71% of the
`public_eval` items and 57% of the `hard` items are answered fully right by
every run, so those items cannot separate anything.

### 2. The small models do fall behind
gpt-5-nano is 4.7 pp behind the first row (95% interval 2.2 to 7.3) and
claude-haiku-4-5 is 8.2 pp behind (5.1 to 11.6). Haiku loses most on following
instructions (0.833 and 0.733), nano on `hard_reasoning` (0.793) and
`hard_reading` (0.629).

### 3. More thinking rarely pays off on short Persian answers
On `hard`, Opus 4.7 scores 0.923 without thinking and 0.917, 0.924, and 0.935 at
low, medium, and high effort. gpt-5.5 scores 0.947 combined without thinking
and 0.947 and 0.948 with it. gpt-5 + thinking (medium) is 1.6 pp *below* gpt-5
(0.4 to 3.0). Sonnet 5.5 is the exception (see phase 1).

### 4. gpt-5-mini is the value pick among the GPT models
At 0.937 combined it is 1.1 pp behind gpt-5, within noise, at a fraction of the
cost.

## Methodology notes

### Prompt
For non-MCQ tracks (`exact` and `f1` scoring) the system instructs:
> فقط پاسخ نهایی را در یک خط بنویس. بدون توضیح، بدون فرمول، بدون
> مارک‌داون، بدون پیشوند «پاسخ:».

The prompt is identical across every model and mode.

### Scoring
- MCQ — first label or first matched choice text wins; two labels score 0.
- exact — the line that states the final answer must give an accepted answer,
  so "...بنابراین عدد پنجم ۲۰ است" scores against accepted "۲۰", and a number
  that appears only in earlier lines of working does not.
- f1 — best F1 between the prediction and any accepted answer, evaluated
  both on the full candidate and on every sliding window of size |gold|.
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
- 30 items per track (now 29–30 after rejects) keeps bootstrap CIs at
  roughly ±5 to ±7 percentage points. Most rankings within the top eight
  are within noise.
- Open-weight model results from earlier in the repo
  (`results/legacy/qwen*.json`, `results/legacy/llama*.json`, etc.) were
  run against the v1 baseline (20 items, strict scoring) and are
  **not** comparable to this report. Re-running them on the v1.1
  post-review dataset is the next step (RunPod H100 work).
- The review pass was model-assisted; a strong reviewer (Sonnet 4.6 /
  Haiku 4.5) flagged issues and proposed fixes, and a human applied the
  decisions in bulk. Edge cases were inspected individually but the
  bulk of the changes are still essentially model-graded. The three wrong
  keys and the two broken rewrites listed above come from that step, and
  the reviewer models are also among the ranked ones. A second human pass
  is needed.
