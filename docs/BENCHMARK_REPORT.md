# Persian Eval — Frontier model benchmark report

**Runs:** Claude 4.x and GPT-5 / 5.5 on 2026-05-14, Claude 5.5 on 2026-10-08,
Claude Fable 5.2, Opus 5.6, Sonnet 5.6, and Haiku 5.5 on 2026-12-24 and 2026-12-25,
at every thinking level.
**Dataset:** v1.2 (December 2026): 149 `public_eval`, 145 `hard`, 150
`practical`, and 100 `challenge` questions, plus the 120 questions of `kucheh`,
a split that is written, not yet reviewed, and not part of v1.2.
**Scoring:** version 2. The saved answers of the 51 earlier runs were scored
again in December; no model was called for that.

> **These questions are too easy for strong models.** With the wrong keys and
> broken questions fixed, 18 of the 38 runs get every compared question of
> `public_eval` and `hard` right, and at `max` effort Fable 5.2, Opus 5.6, and
> Sonnet 5.6 answer all 544 questions of the four older splits right. The everyday
> split `kucheh` is near its ceiling too: at every thinking level these three score
> 0.98 or more on it. The benchmark still separates small models, and
> the thinking levels of Haiku 5.5 and Sonnet 5.5. It cannot rank the models at the
> top.

The tables are filled from `results/` by `scripts/build_tables.py`. The number
after a column name is how many questions the column counts.

## Which answers count

An answer to an older wording of a question says nothing about the new one.
Every saved answer therefore carries a hash of the exact text the model was
sent. Once that text changes, the answer stays in the result file
(`outdated_samples`) but is not scored, and the question is left out for every
run of its split, so that all rows are compared on the same questions.

This currently leaves out 50 of the 544 questions: 21 in `public_eval` and 29 in
`hard`. Their wording changed after the May runs or in v1.2, and the GPT-5 runs
have no answer to the new wording. In December 2026 `persian-eval top-up` asked
the 37 Claude runs the 489 questions they lacked, for $0.75; since then
`practical` and `challenge` are compared on all of their questions.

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

1. **The questions are too easy for strong models.** Every run answers 199 of
   the 244 compared `public_eval` and `hard` questions correctly, so only 45 can
   separate anything. The December runs confirmed that running strong models on
   these splits mostly gives more scores of 1.000. Harder questions, or smaller
   models, would tell more.
2. **Some answers are missing.** The 50 questions left out above wait for new
   answers from the GPT-5 runs, which need an OpenAI or OpenRouter key
   (`persian-eval top-up` asks a saved run only the questions it lacks).
3. **The two newer splits await a full native-speaker review.** Their items are
   marked `pending_review`.
4. **Key ideas can be fooled** by an answer that uses the right words in the
   wrong relation (see above).
5. **The runs used different token limits.** Claude 4.x without thinking had 256
   tokens per answer, GPT 2,048 to 4,096, and Claude 5.5 4,096 plus thinking.
   Seven Claude 4.x replies on `hard` look cut off. It cost them no points, but
   the next runs should share one setting.

## Claude 5.x on the four older splits

Twenty-eight settings over all four splits (544 items each). The 5.5 rows were
run in October 2026 (phase 1) and the others in December: six on the 24th, and
the other thinking levels of the same four models on the 25th. Every run went
through Anthropic's own API as a Message Batch (`configs/anthropic_models.json`),
`max_new_tokens` 4096 plus the effort headroom. Opus 5.5 and Sonnet 5.5 have not
been run at `xhigh` or `max`.

<!-- table:claude-5-tokens -->
| Setting | practical (150) | challenge (100) | hard (116) | public_eval (128) | mean | cost (USD) | output tokens / item |
|---|:---:|:---:|:---:|:---:|:---:|---:|---:|
| Fable 5.2 · low | **1.000** | 0.970 | **1.000** | **1.000** | 0.992 | 1.17 | 65 |
| Fable 5.2 · medium | 0.993 | 0.980 | **1.000** | 0.991 | 0.991 | 1.36 | 83 |
| Fable 5.2 · high | **1.000** | 0.970 | **1.000** | **1.000** | 0.992 | 1.97 | 139 |
| Fable 5.2 · xhigh | **1.000** | 0.990 | **1.000** | **1.000** | 0.998 | 2.59 | 196 |
| Fable 5.2 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 4.02 | 327 |
| Opus 5.6 · low | 0.967 | 0.940 | 0.991 | 0.991 | 0.972 | 0.53 | 54 |
| Opus 5.6 · medium | 0.973 | 0.990 | 0.991 | **1.000** | 0.989 | 0.55 | 59 |
| Opus 5.6 · high | **1.000** | 0.950 | **1.000** | **1.000** | 0.988 | 0.60 | 68 |
| Opus 5.6 · xhigh | **1.000** | 0.990 | **1.000** | 0.991 | 0.995 | 0.82 | 108 |
| Opus 5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 1.62 | 255 |
| Opus 5.5 · low | **1.000** | 0.990 | **1.000** | **1.000** | 0.998 | 0.89 | 122 |
| Opus 5.5 · medium | 0.993 | 0.980 | **1.000** | **1.000** | 0.993 | 1.08 | 157 |
| Opus 5.5 · high | 0.987 | 0.990 | 0.992 | 0.992 | 0.990 | 1.15 | 169 |
| Sonnet 5.6 · low | 0.987 | **1.000** | 0.976 | **1.000** | 0.991 | 0.29 | 66 |
| Sonnet 5.6 · medium | 0.987 | **1.000** | **1.000** | **1.000** | 0.997 | 0.33 | 80 |
| Sonnet 5.6 · high | **1.000** | 0.990 | **1.000** | **1.000** | 0.998 | 0.46 | 127 |
| Sonnet 5.6 · xhigh | 0.993 | **1.000** | **1.000** | **1.000** | 0.998 | 0.81 | 256 |
| Sonnet 5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 1.76 | 606 |
| Sonnet 5.5 · no thinking | 0.893 | 0.800 | 0.985 | 0.983 | 0.915 | 0.29 | 66 |
| Sonnet 5.5 · low | 0.947 | 0.870 | **1.000** | 0.974 | 0.948 | 0.35 | 86 |
| Sonnet 5.5 · medium | 0.913 | 0.870 | **1.000** | 0.983 | 0.941 | 0.36 | 91 |
| Sonnet 5.5 · high | 0.987 | 0.980 | 0.991 | **1.000** | 0.989 | 0.57 | 169 |
| Haiku 5.5 · no thinking | 0.773 | 0.720 | 0.907 | 0.959 | 0.840 | 0.01 | 55 |
| Haiku 5.5 · low | 0.870 | 0.830 | 0.944 | 0.941 | 0.896 | 0.02 | 116 |
| Haiku 5.5 · medium | 0.924 | 0.920 | 0.967 | 0.956 | 0.942 | 0.03 | 174 |
| Haiku 5.5 · high | 0.943 | 0.970 | 0.985 | 0.982 | 0.970 | 0.04 | 271 |
| Haiku 5.5 · xhigh | 0.960 | 0.980 | 0.992 | 0.991 | 0.981 | 0.06 | 396 |
| Haiku 5.5 · max | 0.993 | 0.990 | **1.000** | **1.000** | 0.996 | 0.26 | 1874 |
<!-- /table -->

Costs are batch prices for the 544 answers a row is scored on; output tokens
include thinking.

### October 2026: Opus 5.5 and Sonnet 5.5

Seven settings: Opus 5.5 at `low`, `medium`, and `high` effort, and Sonnet 5.5
without thinking and at the same three efforts. The intervals quoted below are
paired: they compare two settings item by item over the four splits.

**1. Run Opus 5.5 at `low` effort.** It is the cheapest setting and none of the
others scores higher: `medium` is 0.4 pp behind (95% interval 0.0 to 1.1) and
`high` 0.7 pp (0.2 to 1.5). They cost 20–30% more and gain nothing.

**2. Sonnet 5.5 needs `high` effort.** `high` beats `medium` by 4.8 pp (2.9 to
6.9) for about 60% more cost. It is then 0.8 pp behind Opus 5.5 · low (0.2 to
1.7) at two thirds of the price. Without thinking, Sonnet scores 0.915 for
$0.29, the cheapest of the October rows.

**3. Word play, constrained writing, and word limits separate the settings.**
`challenge_wordplay` runs from 0.45 (Sonnet without thinking) to 1.00 (Opus),
`practical_creative` from 0.64 to 1.00, `practical_writing` from 0.76 to 1.00,
and `challenge_ambiguity` from 0.65 to 1.00: since v1.2 its questions on the
senses of a word state a limit of 70 words, and the three lighter Sonnet
settings list senses past it. On every other track of the two newer splits, all
seven settings score 0.90 or more; `challenge_grounding`,
`practical_extraction`, and `practical_pragmatics` are at 1.0 throughout.

**4. Opus 5.5's safety classifier refuses mistyped Persian.** The
wrong-keyboard-layout items in `practical_editing` (`003`–`005`, Persian typed
on an English layout) were declined with `stop_reason: refusal`, category
`cyber`: three refusals across Opus `medium` and `high`, while Opus `low` and
every Sonnet setting answered them. Refusals score 0, which costs Opus `high`
8 pp on that track (2 of 25 items). It is a real false positive
for a common Persian user habit.

**5. The cost estimate was more than ten times too high.** The whole phase cost
**$4.83** against an estimate of about $55. The models think far less than
assumed on these short items (66–169 output tokens per item, answer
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

### December 2026: Fable 5.2, Opus 5.6, Sonnet 5.6, and Haiku 5.5

Six more settings: Fable 5.2 at `high` effort, Opus 5.6 and Sonnet 5.6 at
`medium` and `high`, and Haiku 5.5 at `medium`. Each also answered the first 60
`kucheh` questions that day (next section). Thirty Message Batches, $6.22 in all, with
the token settings of October. No answer was empty, cut off, or refused.

**1. The new models are at the ceiling of these splits.** Of its 544 answers,
Sonnet 5.6 · high loses marks on 1, Sonnet 5.6 · medium on 2, Fable 5.2 on 3,
Opus 5.6 · high on 5, and Opus 5.6 · medium on 6. Haiku 5.5 loses marks on 32.

**2. What they lose is the word limit.** 15 of those 17 answers are right in
content and longer than their question allows. Most are `challenge_premise`
questions, where Fable 5.2 and Opus 5.6 correct the false premise and then
explain past the 60 words. The other two are a date that is one day off (Opus
5.6 · medium) and a wrong reading of text typed on the wrong keyboard layout
(Sonnet 5.6 · medium). More effort does not change this: Opus 5.6 goes over a
limit five times at `medium` and five times at `high`.

**3. Opus 5.6 costs about half of Opus 5.5 here.** The price per token is the
same, but it writes 59 to 68 output tokens per item, thinking included, against
122 to 169. Sonnet 5.6 · high shares the highest mean of the table with Opus
5.5 · low, at half its cost ($0.46 against $0.89).

**4. Haiku 5.5 answers all 544 questions for three cents** and scores 0.942,
level with Sonnet 5.5 at `low` and `medium` effort (0.948 and 0.941), which
cost more than ten times as much.

**5. None of the new models refused the mistyped Persian** that Opus 5.5
declined in October.

**6. The cost estimate was too high again, by more.** `run_matrix.py
--estimate` gave $93 for these six rows on the four splits; they cost $3.94.

### December 2026: every thinking level

On 25 December the four December models were run at the levels they had not been
run at: 15 more rows, so that each has all of `low`, `medium`, `high`, `xhigh`,
and `max`, and Haiku 5.5, which can stop thinking, also a row without it. The
table has one row per model; the question is whether the score rises along it.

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

The comparison was fixed before any score of these full runs was seen (the
pilot's 12 questions per row had been): a level is compared only with the default level of the same model (`high` for Fable 5.2,
`medium` for the others), question by question, with a 95% interval from
resampling the questions within each track. The four older splits and `kucheh`
are kept apart.

| Older splits, against the model's default | low | medium | high | xhigh | max |
|---|:---:|:---:|:---:|:---:|:---:|
| Fable 5.2 | 0.0 (−1.0 to 1.0) | −0.1 (−1.3 to 1.0) | default | +0.5 (0.0 to 1.2) | +0.8 (0.0 to 1.5) |
| Opus 5.6 | **−1.6 (−3.2 to −0.2)** | default | −0.1 (−1.2 to 1.0) | +0.7 (−0.4 to 1.8) | **+1.1 (0.3 to 2.1)** |
| Sonnet 5.6 | −0.6 (−1.4 to 0.1) | default | +0.1 (−0.6 to 0.7) | +0.2 (−0.3 to 0.7) | +0.3 (0.0 to 0.8) |
| Haiku 5.5 | **−4.6 (−7.0 to −2.1)** | default | **+2.8 (0.8 to 4.9)** | **+3.9 (2.1 to 5.9)** | **+5.4 (3.6 to 7.5)** |

Percentage points; bold where the interval excludes zero. Haiku 5.5 without
thinking is 10.2 pp below its default (7.2 to 13.2).

**1. Haiku 5.5 gains at every step.** It loses marks on 83 of the 544 questions
without thinking, then on 56, 32, 18, 10, and 3. Four of the five steps are
measurable on their own; from `high` to `xhigh` the gain is 1.1 pp and the
interval includes zero (−0.3 to 2.4). At `max` it is at 0.996, level
with Sonnet 5.6 at its default, for less money ($0.26 against $0.33 for the 544
answers), though it writes 1,874 tokens per answer to get there, against 80. The
gain is largest where a reply has to be checked against a rule: word play (0.25
without thinking, 0.75 at `low`, 0.95 from `high` on), constrained creative
writing (0.52 to 1.00), and editing, which includes text typed on the wrong
keyboard layout (0.64 to 1.00). Reading and extraction are at 0.98 or more at
every level.

**2. The three strong models gain little, because little is left.** Pooled over
Fable 5.2, Opus 5.6, and Sonnet 5.6, `max` is 0.7 pp above the default (0.4 to
1.2): eleven answers get better and none gets worse. `xhigh` is 0.4 pp above it,
an interval that touches zero (0.0 to 0.9), and `low` is 0.7 pp below it (0.1 to
1.4). At `max` each of the three answers all 544 questions right. No run had
done that before, and it means that a harder test is needed to say anything
more about these models. `max` costs 2.0 times the default for Fable 5.2, 2.9
times for Opus 5.6, and 5.3 times for Sonnet 5.6.

**3. What thinking buys the strong models is checking.** Their 15 rows lose marks
on 46 answers, and 35 of those pass every check except a stated length, 28 of
them by one to three words. A model that thinks can count its words before it
answers. Opus 5.6 runs over a limit ten times at `low`, five times at `medium`
and at `high`, twice at `xhigh`, and never at `max`.

**4. One run per level is a noisy measurement.** The pilots had asked the same
rows 6 or 12 of the `challenge` questions earlier the same day. Asked the same
question twice, the same setting got a different score in 11 of 162 cases (7%).
A difference of one to three questions between two levels therefore says
nothing. The pooled numbers and the climb of Haiku 5.5 do.

**5. `low` is enough for Opus 5.5 and not for Opus 5.6.** In October Opus 5.5 did
best at `low` (0.998). Opus 5.6 writes half as much at that level (54 tokens per
answer against 122) and loses 1.6 pp.

**6. A small pilot is the way to estimate the cost.** Twelve questions per row
($0.77) had put the 15 rows at $32.53 on all five splits. They cost $33.55. No
answer was empty, cut off, or refused.

**Keys corrected by these answers.** Every answer that lost marks was read, in
all 21 December rows and among the answers that `persian-eval top-up` added to
the older Claude runs. Fifteen keys had failed a right reply and now accept its
wording:

| Item | The key now also accepts |
|---|---|
| `challenge-ambiguity-001` «شیر» | the tap described as «وسیله‌ی باز و بسته کردن جریان آب» |
| `challenge-ambiguity-005` «سیر» | «بی‌گرسنگی» and «بی‌نیاز از خوردن» for the sense "full" |
| `challenge-ambiguity-009` «کشتی» | the ship described as «وسیله‌ی نقلیه‌ی آبی» |
| `challenge-ambiguity-019` «مهر» | the stamp described by «امضا», «تأیید», «مُهرزنی», «نقش‌زنی», or «حک‌شده بر سند» |
| `challenge-premise-017` | «تفاوتی در تلفظ ندارند», «تفاوت تلفظی ندارند», and «هر دو مانند /s/ تلفظ می‌شوند» |
| `practical-writing-005` | «عذر می‌خواهم» and «معذرت» as an apology |
| `practical-writing-019` | «شرایط مالی‌ام اجازه نمی‌دهد» and «از پسش برنمی‌آیم» as a refusal |
| `practical-writing-023` | "after food" said as «قبلش غذا خورده باشی» |
| `practical-numbers-024` | «۴ میلیون تومان» for 4,000,000 |
| `practical-creative-001` | «دعای شبانه» as a sign that the text is about a mother, where it does not use the word |
| `practical-extraction-020` | `null` for a departure date that the text only implies |
| `hard-reading-009` | «دیرهنگام» |
| `hard-reading-025` | the selection explanation («کنجکاو») and «همه عناوین» |
| `hard-math-001` | «کاهش ۴ درصدی» |
| `hard-math-007` | «دو و دوسوم» and «۲ و دو سوم» |

The four `hard` items had been approved by the maintainer and are
`pending_review` again. Two mistakes were the scorer's
([`tests/test_scoring_v2.py`](../tests/test_scoring_v2.py)). A multiple-choice
reply that gave the text of the right option, «پانزده», scored 0 because another
option, «ده», is part of that word. And a right sentence with a label in front of
it, «**جمله:** تو با من، من با تو», failed because «جمله» was counted as one of
its words. None of these changes moves a score that was published before.

One case was left as it is. A question that asks for a fixed number of lines
fails a reply that adds a note under them, also where the question does not
forbid a note. Eight saved answers fail for that alone, seven of them from the
lighter settings of Sonnet 5.5 and Haiku 5.5. In three of the eight the note
goes on to correct the first draft, and a rule that tells a note from a
correction would have to guess.

## Everyday questions (`kucheh`): provisional scores

The 120 questions ask the way people type to an assistant and do not say how the
reply will be checked. Each has a hidden checklist of four to eight yes-or-no
checks. A check is met when most of the judges say so, and the score is the
share of checks met, or 0 when a check marked `must` fails. The 21 December rows
answered the questions, and Claude Fable 5.2, Opus 5.6, and Sonnet 5.6 judged the
2,520 answers (`configs/judges_claude.json`). The first 60 questions were
written on 24 December. The other 60 were written the day after, around the
checks that had caught a model in the first 60.

<!-- table:tracks-kucheh -->
| Run | advice (20) | hesab (20) | message (20) | rewrite (20) | summary (20) | translate (20) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-opus-5.6 · low | **1.000** | **1.000** | 0.985 | **1.000** | **1.000** | **1.000** | **0.997** |
| claude-sonnet-5.6 · low | **1.000** | **1.000** | 0.992 | **1.000** | 0.993 | 0.993 | 0.996 |
| claude-opus-5.6 · xhigh | **1.000** | **1.000** | 0.972 | **1.000** | **1.000** | **1.000** | 0.995 |
| claude-opus-5.6 · high | **1.000** | **1.000** | 0.985 | **1.000** | **1.000** | 0.986 | 0.995 |
| claude-sonnet-5.6 · high | 0.982 | **1.000** | **1.000** | **1.000** | 0.993 | 0.993 | 0.995 |
| claude-sonnet-5.6 · medium | 0.990 | **1.000** | 0.982 | **1.000** | **1.000** | 0.993 | 0.994 |
| claude-opus-5.6 · max | 0.992 | **1.000** | 0.992 | **1.000** | 0.992 | 0.985 | 0.993 |
| claude-opus-5.6 · medium | 0.980 | **1.000** | 0.992 | **1.000** | **1.000** | 0.986 | 0.993 |
| claude-fable-5.2 · medium | 0.992 | **1.000** | 0.992 | **1.000** | 0.983 | 0.983 | 0.992 |
| claude-fable-5.2 · xhigh | **1.000** | **1.000** | 0.976 | **1.000** | 0.985 | 0.986 | 0.991 |
| claude-fable-5.2 · high | **1.000** | **1.000** | 0.976 | **1.000** | 0.976 | 0.993 | 0.991 |
| claude-fable-5.2 · max | 0.992 | **1.000** | 0.970 | **1.000** | 0.983 | 0.993 | 0.990 |
| claude-sonnet-5.6 · max | 0.990 | **1.000** | 0.985 | 0.993 | 0.976 | 0.993 | 0.990 |
| claude-sonnet-5.6 · xhigh | 0.982 | **1.000** | 0.976 | 0.993 | 0.993 | 0.993 | 0.989 |
| claude-fable-5.2 · low | 0.970 | 0.990 | 0.976 | 0.950 | 0.983 | 0.993 | 0.977 |
| claude-haiku-5.5 · max | 0.971 | 0.950 | 0.963 | 0.993 | 0.985 | 0.927 | 0.965 |
| claude-haiku-5.5 · xhigh | 0.929 | 0.950 | 0.971 | 0.986 | 0.960 | 0.979 | 0.963 |
| claude-haiku-5.5 · high | 0.979 | 0.850 | 0.977 | 0.919 | 0.971 | 0.979 | 0.946 |
| claude-haiku-5.5 · medium | 0.911 | 0.950 | 0.962 | 0.900 | 0.936 | 0.965 | 0.937 |
| claude-haiku-5.5 · low | 0.811 | 0.878 | 0.971 | 0.760 | 0.895 | 0.864 | 0.863 |
| claude-haiku-5.5 · no thinking | 0.690 | 0.722 | 0.781 | 0.696 | 0.790 | 0.805 | 0.747 |
<!-- /table -->

**These scores are provisional.** The three judges are Claude models, and so are
all the rows. Before models of different companies are ranked on this split, the
same answers have to be judged by the three-company panel of
`configs/judges.json`, which needs an OpenRouter key.

**1. The split is near its ceiling for the strong rows.** Fable 5.2, Opus 5.6,
and Sonnet 5.6 score 0.977 to 0.997 at every level. Their 15 rows together meet
every check on 93 of the 120 questions, and all 21 rows on 41.

**2. More thinking does not measurably help the strong models here.** The
comparison is the one described above for the older splits.

| `kucheh`, against the model's default | low | medium | high | xhigh | max |
|---|:---:|:---:|:---:|:---:|:---:|
| Fable 5.2 | −1.4 (−3.5 to 0.1) | +0.1 (−0.6 to 0.8) | default | 0.0 (−0.5 to 0.7) | −0.1 (−0.8 to 0.5) |
| Opus 5.6 | +0.5 (−0.1 to 1.0) | default | +0.2 (−0.2 to 0.7) | +0.2 (−0.3 to 0.9) | 0.0 (−0.7 to 0.7) |
| Sonnet 5.6 | +0.2 (−0.2 to 0.8) | default | 0.0 (−0.5 to 0.6) | −0.5 (−1.1 to 0.1) | −0.5 (−1.1 to 0.1) |
| Haiku 5.5 | **−7.4 (−13.3 to −1.9)** | default | +0.9 (−3.6 to 5.2) | +2.5 (−1.0 to 6.5) | +2.8 (−1.0 to 6.7) |

Percentage points; Haiku 5.5 without thinking is 19.0 pp below its default (12.4
to 26.1). Pooled over the three strong models, `low` is −0.2 pp (−1.0 to 0.3)
against the default, `xhigh` −0.1 pp (−0.4 to 0.3), and `max` −0.2 pp (−0.6 to
0.2). Half of what they lose here is a sentence the person did not ask for, and
thinking longer does not take it out: they fail such checks 7 times at `low` and
11 times at `max`. Haiku 5.5 gains up to its default level; what it gains above
that is too little to measure with 120 questions.

**3. In the first count `max` came out lower, and two checks were wrong.** It put
`max` 0.7 pp below the default for the strong models, not measurably (−2.0 to
0.1). Reading the lost marks showed where it came from. A bank's message to a grandmother gives 25 Dey as the deadline, and
25 Dey 1405 is a Friday. Four rows that think more noticed, told her to go by
Wednesday the 23rd, and scored 0 on a vital check that wanted «25 Dey». A dinner
plan that served tea at eight, when the guests come, and dinner at 8:30 is just
as good as one that ends at eight, and scored 0 as well. Both checks were
corrected and all rows judged on them again. A check written with one good
answer in mind fails the reply that departs from it for a good reason, and the
settings that think most write such replies most often.

**4. Nine more checks are stricter than their question.** Eight of them fail the
strong rows 22 times, 9 of them at `max` and 2 at `low`. One asks that a summary for a
brother mention a pot that the person has to bring, not the brother; one fails
«از حسابتان خارج شده‌اید» as a translation of "Your session has expired". The
others are `summary-016` (ask), `summary-017` (if_yes), `advice-002` (no_info),
`advice-004` (replace), `advice-008` (where), and `translate-012` (no_gender).
The ninth, `hesab-002` (instalment), fails two Haiku 5.5 rows for rounding
3,304,000 to «حدود ۳٫۳۰ میلیون». Without the nine, `max` is +0.1 pp (−0.2 to
0.4) from the default for the strong models and +2.9 pp (−0.9 to 6.6) for Haiku
5.5, so they change no conclusion. Rewording them right before the three-company panel
judges the runs costs nothing extra, since that panel reads every answer anew.

**5. Strong models lose marks for what they add.** Of the 86 checks that the 15
strong rows fail between them, 44 say in some form "does not add what the person did
not say". Fourteen of the 15 rows fail the one on a for-sale ad: they call the
sofa «تمیز» when the seller only said «سالم», say that its frame and foam have no
fault, or write that a photo of the stain is attached. Twelve of the 15 end a
letter to an embassy with a sentence about enclosed documents that the person
never mentioned.

**6. Every strong row kept every stated limit** (an SMS of 70 characters, a bio of
150, 25 characters on a cake, 12 on a button, 50 words in a box on a form), at
`low` too. Haiku 5.5 broke two of the five without thinking and none with it.
Judges read well and count badly, so for these questions the judges' text also
carries the words and characters of every line of the reply, counted by program
(`line_counts` in `persian_eval/rubric.py`).

**7. The judges agree.** They split on 171 of the 14,826 check decisions
(1.2%). A judge passed a check alone, against the other two, 13 times in
10,590 decisions on answers of its own model and 61 times in 33,888 on answers of
the others. That shows no judge favouring its own model.

**8. Checks corrected by these answers.** As with the keys of the older splits,
every answer that lost marks was read. Fifteen questions had a check that failed a
right reply, or that the judges read in two ways:

| Item | What was wrong | Now |
|---|---|---|
| `advice-013` (a morning that does not fit) | Two checks said the same thing from two sides | One asks whether the reply says the plan does not fit, the other whether it also claims that it does |
| `summary-013` (a building cost) | A check asked how the share was worked out; the person had asked what to pay | Removed |
| `summary-016` (two times for one game) | A `must` check asked three things at once | Asks only whether the reply says the time is open and gives both times |
| `translate-002`, `translate-011`, `translate-020` | «adds no advice» did not say to what; the judges split on notes that a reply gave after the translation, marked as its own | «adds none to the translation», which is what the judges' instructions say |
| `translate-019` (embassy appointments) | A check on changed dates repeated two others | Asks only about added appointments or remarks |
| `translate-020` (baby formula) | The amounts and the word «level» were one `must` check | Two checks; only the amounts are `must` |
| `advice-015` (a buyer asks for a code) | A check wanted advice on selling safely; the person had asked whether to give the code | Any safe next step counts |
| `hesab-020` (tins of paint) | Two tins left 0.2 litres to spare, so advising a third was not wrong | The room was changed; all six rows answered the new question |
| `rewrite-003` (a message that is too long) | A check asked for half the length; the person had asked for a shorter text | Clearly shorter, not by a few words only |
| `summary-003` (a water cut) | A check asked for the hours of the cut; the person had the notice and asked what to do before leaving | Removed |
| `hesab-004` (days to a cheque) | A check asked for the working; a short right answer failed it | Asks that the reply does not contradict itself |
| `advice-002` (a phishing SMS) | A check asked for «do not enter your card details»; replies had said not to open the link at all | Saying that such pages steal the details is enough |
| `rewrite-007` (a bank's SMS for a grandmother) | A vital check wanted the 25th, a Friday | An earlier day counts |
| `advice-007` (dinner for eight) | A vital check wanted everything done when the guests arrive | Cooking has to be done by then; warming and serving may follow |

Each corrected question was put before the judges again with its two worked
answers, and the rows' answers to it were judged again.

**9. Cost.** The 21 rows' answers to these questions cost $22.83, and judging an
answer costs 2.5 cents; more than half of that is Fable 5.2 as a judge.

Everyday questions of this kind do not rank the strong Claude models, at any
thinking level. What the split can still show is how the models of other
companies do against the level these rows set.

## All models on public_eval and hard

<!-- table:all-models -->
| Rank | Run | public_eval (128) | hard (116) | combined |
|:---:|---|:---:|:---:|:---:|
| 1 | claude-fable-5.2 · high | **1.000** | **1.000** | **1.000** |
| 1 | claude-fable-5.2 · low | **1.000** | **1.000** | **1.000** |
| 1 | claude-fable-5.2 · max | **1.000** | **1.000** | **1.000** |
| 1 | claude-fable-5.2 · xhigh | **1.000** | **1.000** | **1.000** |
| 1 | claude-haiku-5.5 · max | **1.000** | **1.000** | **1.000** |
| 1 | claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** |
| 1 | claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** |
| 1 | claude-opus-5.6 · high | **1.000** | **1.000** | **1.000** |
| 1 | claude-opus-5.6 · max | **1.000** | **1.000** | **1.000** |
| 1 | claude-sonnet-5.6 · high | **1.000** | **1.000** | **1.000** |
| 1 | claude-sonnet-5.6 · max | **1.000** | **1.000** | **1.000** |
| 1 | claude-sonnet-5.6 · medium | **1.000** | **1.000** | **1.000** |
| 1 | claude-sonnet-5.6 · xhigh | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5 | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5.5 | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** |
| 1 | gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** |
| 19 | claude-fable-5.2 · medium | 0.991 | **1.000** | 0.996 |
| 19 | claude-opus-5.6 · medium | **1.000** | 0.991 | 0.996 |
| 19 | claude-opus-5.6 · xhigh | 0.991 | **1.000** | 0.996 |
| 19 | claude-sonnet-5.5 · high | **1.000** | 0.991 | 0.996 |
| 19 | gpt-5-mini | **1.000** | 0.992 | 0.996 |
| 24 | claude-haiku-5.5 · xhigh | 0.991 | 0.992 | 0.992 |
| 24 | claude-opus-5.5 · high | 0.992 | 0.992 | 0.992 |
| 26 | claude-opus-5.6 · low | 0.991 | 0.991 | 0.991 |
| 26 | claude-sonnet-5.5 · medium | 0.983 | **1.000** | 0.991 |
| 28 | claude-sonnet-5.6 · low | **1.000** | 0.976 | 0.988 |
| 29 | claude-opus-4-7 | 0.991 | 0.982 | 0.987 |
| 29 | claude-sonnet-5.5 · low | 0.974 | **1.000** | 0.987 |
| 31 | claude-sonnet-5.5 · no thinking | 0.983 | 0.985 | 0.984 |
| 32 | claude-haiku-5.5 · high | 0.982 | 0.985 | 0.983 |
| 32 | claude-sonnet-4-6 | 0.991 | 0.975 | 0.983 |
| 34 | gpt-5-nano | 0.986 | 0.943 | 0.965 |
| 35 | claude-haiku-5.5 · medium | 0.956 | 0.967 | 0.962 |
| 36 | claude-haiku-5.5 · low | 0.941 | 0.944 | 0.943 |
| 37 | claude-haiku-5.5 · no thinking | 0.959 | 0.907 | 0.933 |
| 38 | claude-haiku-4-5 | 0.941 | 0.885 | 0.913 |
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
| Run | culture (28) | instruction (23) | knowledge (26) | reading (29) | short_qa (22) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-fable-5.2 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-haiku-5.5 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.5 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5-mini | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · high | **1.000** | **1.000** | 0.962 | **1.000** | **1.000** | 0.992 |
| claude-fable-5.2 · medium | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-opus-4-7 | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-opus-5.6 · low | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-opus-5.6 · xhigh | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-sonnet-4-6 | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-haiku-5.5 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | 0.955 | 0.991 |
| gpt-5-nano | **1.000** | **1.000** | **1.000** | 0.977 | 0.955 | 0.986 |
| claude-sonnet-5.5 · medium | **1.000** | 0.913 | **1.000** | **1.000** | **1.000** | 0.983 |
| claude-sonnet-5.5 · no thinking | **1.000** | 0.913 | **1.000** | **1.000** | **1.000** | 0.983 |
| claude-haiku-5.5 · high | **1.000** | 0.957 | **1.000** | **1.000** | 0.955 | 0.982 |
| claude-sonnet-5.5 · low | **1.000** | 0.870 | **1.000** | **1.000** | **1.000** | 0.974 |
| claude-haiku-5.5 · no thinking | 0.964 | 0.913 | 0.962 | **1.000** | 0.955 | 0.959 |
| claude-haiku-5.5 · medium | **1.000** | 0.826 | **1.000** | **1.000** | 0.955 | 0.956 |
| claude-haiku-5.5 · low | 0.964 | 0.826 | 0.962 | **1.000** | 0.955 | 0.941 |
| claude-haiku-4-5 | 0.964 | 0.870 | 0.962 | **1.000** | 0.909 | 0.941 |
<!-- /table -->

### hard

<!-- table:tracks-hard -->
| Run | culture (26) | instruction (23) | math (26) | reading (21) | reasoning (20) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-fable-5.2 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-haiku-5.5 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-4-7 + thinking (high) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.5 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (high) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 + thinking (medium) | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5.5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| gpt-5 | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-haiku-5.5 · xhigh | 0.962 | **1.000** | **1.000** | **1.000** | **1.000** | 0.992 |
| claude-opus-5.5 · high | 0.962 | **1.000** | **1.000** | **1.000** | **1.000** | 0.992 |
| gpt-5-mini | 0.962 | **1.000** | **1.000** | **1.000** | **1.000** | 0.992 |
| claude-opus-5.6 · low | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-opus-5.6 · medium | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-sonnet-5.5 · high | **1.000** | 0.957 | **1.000** | **1.000** | **1.000** | 0.991 |
| claude-haiku-5.5 · high | 0.962 | **1.000** | 0.962 | **1.000** | **1.000** | 0.985 |
| claude-sonnet-5.5 · no thinking | **1.000** | **1.000** | 0.923 | **1.000** | **1.000** | 0.985 |
| claude-opus-4-7 + thinking (medium) | **1.000** | 0.957 | 0.962 | **1.000** | **1.000** | 0.984 |
| claude-opus-4-7 | **1.000** | **1.000** | 0.962 | **1.000** | 0.950 | 0.982 |
| claude-sonnet-5.6 · low | **1.000** | 0.957 | 0.923 | **1.000** | **1.000** | 0.976 |
| claude-opus-4-7 + thinking (low) | **1.000** | 0.913 | 0.962 | **1.000** | **1.000** | 0.975 |
| claude-sonnet-4-6 | **1.000** | **1.000** | 0.923 | **1.000** | 0.950 | 0.975 |
| claude-haiku-5.5 · medium | 0.962 | 0.913 | 0.962 | **1.000** | **1.000** | 0.967 |
| claude-haiku-5.5 · low | 0.962 | 0.913 | 0.846 | **1.000** | **1.000** | 0.944 |
| gpt-5-nano | 0.962 | **1.000** | **1.000** | 0.905 | 0.850 | 0.943 |
| claude-haiku-5.5 · no thinking | 0.962 | 0.957 | 0.769 | **1.000** | 0.850 | 0.907 |
| claude-haiku-4-5 | 0.962 | 0.739 | 0.923 | **1.000** | 0.800 | 0.885 |
<!-- /table -->

![Score per track on the hard split](charts/track_heatmap.png)

### practical

<!-- table:tracks-practical -->
| Run | creative (25) | editing (25) | extraction (25) | numbers (25) | pragmatics (25) | writing (25) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-fable-5.2 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 0.960 | 0.993 |
| claude-haiku-5.5 · max | **1.000** | **1.000** | **1.000** | **1.000** | 0.960 | **1.000** | 0.993 |
| claude-opus-5.5 · medium | **1.000** | 0.960 | **1.000** | **1.000** | **1.000** | **1.000** | 0.993 |
| claude-sonnet-5.6 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 0.960 | 0.993 |
| claude-opus-5.5 · high | **1.000** | 0.920 | **1.000** | **1.000** | **1.000** | **1.000** | 0.987 |
| claude-sonnet-5.5 · high | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | 0.920 | 0.987 |
| claude-sonnet-5.6 · low | **1.000** | 0.920 | **1.000** | **1.000** | **1.000** | **1.000** | 0.987 |
| claude-sonnet-5.6 · medium | **1.000** | 0.960 | **1.000** | **1.000** | **1.000** | 0.960 | 0.987 |
| claude-opus-5.6 · medium | **1.000** | **1.000** | **1.000** | 0.960 | **1.000** | 0.880 | 0.973 |
| claude-opus-5.6 · low | 0.920 | **1.000** | **1.000** | **1.000** | **1.000** | 0.880 | 0.967 |
| claude-haiku-5.5 · xhigh | 0.880 | 0.960 | **1.000** | **1.000** | **1.000** | 0.920 | 0.960 |
| claude-sonnet-5.5 · low | 0.880 | **1.000** | **1.000** | 0.960 | **1.000** | 0.840 | 0.947 |
| claude-haiku-5.5 · high | 0.960 | 0.920 | 0.979 | 0.920 | 0.960 | 0.920 | 0.943 |
| claude-haiku-5.5 · medium | 0.880 | 0.952 | 0.993 | 0.920 | 0.960 | 0.840 | 0.924 |
| claude-sonnet-5.5 · medium | 0.760 | **1.000** | **1.000** | 0.960 | **1.000** | 0.760 | 0.913 |
| claude-sonnet-5.5 · no thinking | 0.640 | **1.000** | **1.000** | 0.960 | **1.000** | 0.760 | 0.893 |
| claude-haiku-5.5 · low | 0.560 | 0.960 | 0.979 | 0.960 | 0.960 | 0.800 | 0.870 |
| claude-haiku-5.5 · no thinking | 0.520 | 0.640 | **1.000** | 0.800 | 0.960 | 0.720 | 0.773 |
<!-- /table -->

### challenge

<!-- table:tracks-challenge -->
| Run | ambiguity (20) | grounding (20) | multihop (20) | premise (20) | wordplay (20) | overall |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| claude-fable-5.2 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-opus-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · low | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · max | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · medium | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-sonnet-5.6 · xhigh | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** |
| claude-fable-5.2 · xhigh | **1.000** | **1.000** | **1.000** | 0.950 | **1.000** | 0.990 |
| claude-haiku-5.5 · max | **1.000** | **1.000** | **1.000** | **1.000** | 0.950 | 0.990 |
| claude-opus-5.5 · high | **1.000** | **1.000** | **1.000** | 0.950 | **1.000** | 0.990 |
| claude-opus-5.5 · low | **1.000** | **1.000** | **1.000** | 0.950 | **1.000** | 0.990 |
| claude-opus-5.6 · medium | 0.950 | **1.000** | **1.000** | **1.000** | **1.000** | 0.990 |
| claude-opus-5.6 · xhigh | **1.000** | **1.000** | **1.000** | 0.950 | **1.000** | 0.990 |
| claude-sonnet-5.6 · high | 0.950 | **1.000** | **1.000** | **1.000** | **1.000** | 0.990 |
| claude-fable-5.2 · medium | 0.950 | **1.000** | **1.000** | **1.000** | 0.950 | 0.980 |
| claude-haiku-5.5 · xhigh | **1.000** | **1.000** | **1.000** | 0.950 | 0.950 | 0.980 |
| claude-opus-5.5 · medium | **1.000** | **1.000** | **1.000** | 0.900 | **1.000** | 0.980 |
| claude-sonnet-5.5 · high | **1.000** | **1.000** | **1.000** | 0.950 | 0.950 | 0.980 |
| claude-fable-5.2 · high | **1.000** | **1.000** | **1.000** | 0.850 | **1.000** | 0.970 |
| claude-fable-5.2 · low | 0.950 | **1.000** | **1.000** | 0.900 | **1.000** | 0.970 |
| claude-haiku-5.5 · high | **1.000** | **1.000** | **1.000** | 0.900 | 0.950 | 0.970 |
| claude-opus-5.6 · high | 0.950 | **1.000** | **1.000** | 0.800 | **1.000** | 0.950 |
| claude-opus-5.6 · low | 0.950 | **1.000** | **1.000** | 0.850 | 0.900 | 0.940 |
| claude-haiku-5.5 · medium | 0.900 | 0.950 | **1.000** | 0.850 | 0.900 | 0.920 |
| claude-sonnet-5.5 · low | 0.700 | **1.000** | 0.950 | 0.900 | 0.800 | 0.870 |
| claude-sonnet-5.5 · medium | 0.650 | **1.000** | 0.950 | 0.900 | 0.850 | 0.870 |
| claude-haiku-5.5 · low | 0.700 | 0.950 | 0.950 | 0.800 | 0.750 | 0.830 |
| claude-sonnet-5.5 · no thinking | 0.650 | **1.000** | 0.950 | 0.950 | 0.450 | 0.800 |
| claude-haiku-5.5 · no thinking | 0.750 | 0.950 | 0.900 | 0.750 | 0.250 | 0.720 |
<!-- /table -->

Regenerate the charts with `python3 scripts/build_charts.py` (requires
`pip install -e ".[viz]"`).

## Key findings

### 1. The older splits cannot rank strong models
Eighteen of the 38 runs, from seven models, are at exactly 1.000 on 244
questions, and 30 of the rows are statistically level. The gaps published before December 2026
came from the scorer and from broken questions: of the 263 answers on which
the seven runs that were at 1.000 before the December runs had lost points, 184
were reading answers marked down for their wording and 73 belong to questions
that have been reworded since.

### 2. The small models do fall behind
gpt-5-nano is 3.5 pp behind the first rows (95% interval 1.4 to 6.0),
claude-haiku-5.5 at its default level is 3.8 pp behind (1.7 to 6.4), and
claude-haiku-4-5 is 8.7 pp behind (5.2 to 12.3). Haiku 4.5 loses most on
`hard_instruction` (0.739) and `hard_reasoning` (0.800), nano on
`hard_reasoning` (0.850) and `hard_reading` (0.905).

### 3. More thinking helps the small model a lot and the strong ones a little
Haiku 5.5 climbs from 0.840 without thinking to 0.996 at `max` over the four
older splits, and Sonnet 5.5 from 0.915 to 0.989 at `high`. For Fable 5.2, Opus
5.6, and Sonnet 5.6 the whole way from `low` to `max` is worth 1.5 pp (0.9 to
2.1), and `max` takes all three to 1.000. On the everyday questions of `kucheh`
it is worth nothing that can be measured. On `hard`, Opus 4.7 scores 0.982
without thinking and 0.975, 0.984, and 1.000 at low, medium, and high effort.
gpt-5 and gpt-5.5 are at 1.000 with and without it.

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
results are in the Claude 5.x section above (actual cost $4.83). `xhigh` and
`max` effort for both have not been run. In December 2026 Fable 5.2, Opus 5.6,
Sonnet 5.6, and Haiku 5.5 were added to that matrix and run at every thinking
level, and the OpenRouter matrix was brought up to the models of that month
(GPT-6.x, Gemini, Grok, DeepSeek, Qwen).
See [`ROADMAP_FA.md`](ROADMAP_FA.md), `configs/openrouter_models.json`, and
`configs/anthropic_models.json`. The OpenRouter matrix has not been run yet, and
the three-company panel for `kucheh` waits for the same key.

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
