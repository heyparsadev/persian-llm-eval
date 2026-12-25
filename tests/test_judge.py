"""Judging saved answers to checklist items, with judges that are scripted in the test."""

import json
import os
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from persian_eval.backends import APIError, BaseBackend, GenerationConfig, create_backend
from persian_eval.cli import main
from persian_eval.judge import Judge, calibrate, judge_results, load_panel
from persian_eval.leaderboard import build_leaderboard
from persian_eval.results import load_result, write_result
from persian_eval.runner import BatchPending, rescore_result, run_records

ROOT = Path(__file__).resolve().parents[1]
FIRST, SECOND, EMPTY, EXACT = "peval-kucheh-message-001", "m2", "m3", "q1"


def _rubric_row(item_id, track, prompt, reference, wrong):
    return {
        "id": item_id,
        "track": track,
        "prompt": prompt,
        "choices": None,
        "answer": {
            "checks": [
                {"id": "day", "text": "می‌گوید چهارشنبه نمی‌آید.", "must": True},
                {"id": "polite", "text": "مودبانه است."},
            ]
        },
        "metadata": {
            "scoring": "rubric",
            "reference_response": reference,
            "wrong_response": wrong,
            "wrong_checks": ["day"],
        },
        "source": "test",
        "split": "kucheh",
    }


ROWS = [
    _rubric_row(FIRST, "kucheh_message", "بگو چهارشنبه نمیام.", "چهارشنبه نمیام، ممنون.", "نمیام."),
    _rubric_row(
        SECOND, "kucheh_rewrite", "مودبانه‌ترش کن: چهارشنبه نمیام", "چهارشنبه نمی‌آیم.", "نه."
    ),
    _rubric_row(EMPTY, "kucheh_rewrite", "رسمی‌اش کن: چهارشنبه نمیام", "چهارشنبه نمی‌آیم.", "نه."),
    {
        "id": EXACT,
        "track": "short_qa",
        "prompt": "پایتخت ایران کجاست؟",
        "choices": None,
        "answer": ["تهران"],
        "metadata": {"scoring": "exact"},
        "source": "test",
        "split": "kucheh",
    },
]
REPLIES = {FIRST: "چهارشنبه نمیام، ببخشید.", SECOND: "چهارشنبه نمی‌آیم.", EMPTY: "", EXACT: "تهران"}


class Scripted(BaseBackend):
    """A model that answers each question with a fixed reply."""

    name = "scripted"

    def generate(self, record):
        return REPLIES[record.id]


class FakeJudge(BaseBackend):
    """A judge that passes every check unless ``decide`` says otherwise."""

    name = "fake"

    def __init__(self, decide=None):
        self.decide = decide or (lambda reply, names: {})
        self.calls = []
        self.lock = threading.Lock()

    def generate_with_meta(self, record):
        with self.lock:
            self.calls.append(record.id)
        reply = record.prompt.split("<assistant_reply>\n")[1].split("\n</assistant_reply>")[0]
        names = re.findall(r"\[id: ([^\]]+)\]", record.prompt)
        said = self.decide(reply, names)
        if isinstance(said, Exception):
            raise said
        if not isinstance(said, str):
            rows = [{"id": name, "evidence": "…", "pass": said.get(name, True)} for name in names]
            said = json.dumps({"checks": rows}, ensure_ascii=False)
        return said, {"cost_usd": 0.002}


def _panel(*labels):
    return [Judge(label, "fake", f"judge-{label}") for label in labels]


class JudgeTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "data.jsonl"
        self._write_data(ROWS)
        self.output = Path(self.tmp.name) / "scripted.json"
        self.judges = {label: FakeJudge() for label in "abc"}

    def _write_data(self, rows):
        lines = [json.dumps(row, ensure_ascii=False) for row in rows]
        self.data.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _run(self, output=None, **kwargs):
        from persian_eval.dataset import load_records  # noqa: PLC0415

        result = run_records(
            load_records([self.data]),
            backend=Scripted(),
            model_id="scripted",
            model_type="api",
            revision=None,
            run_config={"data": [str(self.data)], "tasks": "all", "split": None},
            **kwargs,
        )
        write_result(output or self.output, result)
        return result

    def _judge(self, paths=None, labels="abc", **kwargs):
        return judge_results(
            paths or [self.output],
            _panel(*labels),
            data_paths=[self.data],
            backends=self.judges,
            **kwargs,
        )

    def _sample(self, item_id, path=None):
        samples = load_result(path or self.output)["samples"]
        return next(sample for sample in samples if sample["id"] == item_id)


class JudgeResultsTests(JudgeTestCase):
    def test_a_run_leaves_checklist_answers_unscored(self):
        result = self._run()
        self.assertEqual(result["unjudged"], 2)
        self.assertIsNone(self._sample(FIRST)["score"])
        self.assertEqual(self._sample(FIRST)["details"], {"unjudged": True})
        # An empty reply needs no judge, and other kinds of items are scored as before.
        self.assertEqual(self._sample(EMPTY)["score"], 0.0)
        self.assertEqual(self._sample(EXACT)["score"], 1.0)
        self.assertEqual(result["task_scores"]["kucheh_rewrite"], {"score": 0.0, "n": 1})
        self.assertNotIn("kucheh_message", result["task_scores"])
        with self.assertRaisesRegex(ValueError, "keep the samples"):
            self._run(include_samples=False)

    def test_judges_decide_the_checks_and_are_asked_once(self):
        self._run()
        self.judges["c"] = FakeJudge(lambda reply, names: {"polite": False})
        report, scored = self._judge()
        self.assertEqual(
            {label: said["asked"] for label, said in report.items()}, dict.fromkeys("abc", 2)
        )
        result = load_result(self.output)
        self.assertEqual(result, scored[str(self.output)])
        self.assertNotIn("unjudged", result)
        self.assertEqual(self._sample(FIRST)["score"], 1.0)  # Two of three say it is polite.
        self.assertEqual(self._sample(FIRST)["details"]["split"], ["polite"])
        self.assertEqual(result["task_scores"]["kucheh_message"], {"score": 1.0, "n": 1})
        self.assertEqual(result["task_scores"]["kucheh_rewrite"], {"score": 0.5, "n": 2})
        self.assertEqual(list(result["judges"]), ["a", "b", "c"])
        self.assertEqual(result["judges"]["a"]["model"], "judge-a")
        self.assertAlmostEqual(result["judging_cost_usd"], 6 * 0.002)
        said = self._sample(FIRST)["judgements"]["c"]
        self.assertEqual(said["verdicts"], {"day": True, "polite": False})
        self.assertEqual(said["evidence"]["day"], "…")
        # Answers are told apart by their file, so two runs never share a key.
        asked = {f"{self.output}::{FIRST}", f"{self.output}::{SECOND}"}
        self.assertEqual(set(self.judges["a"].calls), asked)
        self.assertEqual(list(Path(self.tmp.name).glob("*.partial.jsonl")), [])

        report, _ = self._judge()
        self.assertEqual({said["asked"] for said in report.values()}, {0})
        self.assertEqual(len(self.judges["a"].calls), 2)
        # The verdicts are in the file, so a rescore changes nothing and calls nobody.
        rescored = rescore_result(result, data_paths=[self.data])
        self.assertEqual(rescored["samples"], result["samples"])

    def test_a_reworded_checklist_needs_new_verdicts(self):
        self._run()
        self._judge()
        rows = json.loads(json.dumps(ROWS))
        rows[0]["answer"]["checks"][1]["text"] = "لحن محترمانه دارد."
        self._write_data(rows)
        rescored = rescore_result(load_result(self.output), data_paths=[self.data])
        self.assertEqual(rescored["unjudged"], 1)
        write_result(self.output, rescored)
        self.assertIsNone(self._sample(FIRST)["score"])
        self.assertEqual(self._sample(SECOND)["score"], 1.0)
        report, _ = self._judge()
        self.assertEqual({said["asked"] for said in report.values()}, {1})
        self.assertEqual(self._sample(FIRST)["score"], 1.0)

    def test_a_reply_that_cannot_be_read_abstains_and_can_be_asked_again(self):
        self._run()
        self.judges["c"] = FakeJudge(lambda reply, names: "به نظرم خوب است.")
        report, _ = self._judge()
        self.assertEqual(report["c"]["unreadable"], 2)
        said = self._sample(FIRST)["judgements"]["c"]
        self.assertEqual((said["error"], said["raw"]), ("unreadable verdict", "به نظرم خوب است."))
        self.assertEqual(self._sample(FIRST)["details"]["judges"], 2)
        self.assertEqual(self._sample(FIRST)["score"], 1.0)

        self.judges["c"] = FakeJudge()
        self.assertEqual(self._judge()[0]["c"]["asked"], 0)
        report, _ = self._judge(retry_unreadable=True)
        self.assertEqual([report[label]["asked"] for label in "abc"], [0, 0, 2])
        self.assertEqual(self._sample(FIRST)["details"]["judges"], 3)

    def test_an_answer_a_judge_could_not_be_asked_about_is_asked_again(self):
        self._run()
        down = APIError("Judge API error 500", status=500)
        self.judges["b"] = FakeJudge(lambda reply, names: down if "ببخشید" in reply else {})
        report, _ = self._judge()
        self.assertEqual(report["b"]["failed"], 1)
        self.assertNotIn("b", self._sample(FIRST)["judgements"])
        self.assertIsNone(self._sample(FIRST)["score"])
        self.assertEqual(self._sample(SECOND)["score"], 1.0)
        self.assertEqual(load_result(self.output)["unjudged"], 1)

        self.judges["b"] = FakeJudge()
        report, _ = self._judge()
        self.assertEqual([report[label]["asked"] for label in "abc"], [0, 1, 0])
        self.assertNotIn("unjudged", load_result(self.output))

    def test_several_runs_are_judged_together(self):
        other = Path(self.tmp.name) / "other.json"
        self._run()
        self._run(other)
        report, scored = self._judge([self.output, other])
        self.assertEqual(report["a"]["asked"], 4)
        self.assertEqual(sorted(scored), sorted([str(self.output), str(other)]))
        self.assertEqual(self._sample(SECOND, other)["score"], 1.0)


class JudgeOrderTests(JudgeTestCase):
    def test_a_dry_run_counts_the_answers_and_asks_nobody(self):
        self._run()
        before = self.output.read_text(encoding="utf-8")
        report, scored = self._judge(dry_run=True)
        self.assertEqual(
            {label: said["asked"] for label, said in report.items()}, dict.fromkeys("abc", 2)
        )
        self.assertEqual((scored, self.judges["a"].calls), ({}, []))
        self.assertEqual(self.output.read_text(encoding="utf-8"), before)

    def _batch_panel(self):
        return [Judge("slow", "anthropic", "claude", batch=True), Judge("fast", "fake", "judge")]

    def _fake_ask(self, calls, ended):
        """Stands in for the API: the batch judge has nothing to show until ``ended``."""

        def fake(judge, prompts, *, checkpoint, wait, backend):
            calls.append((judge.label, wait))
            if judge.batch and not (wait or ended()):
                raise BatchPending("msgbatch_1", {"processing": len(prompts)})
            names = ["day", "polite"]
            rows = [{"id": name, "pass": True} for name in names]
            return {key: (json.dumps({"checks": rows}), {"cost_usd": 0.001}) for key in prompts}

        return fake

    def test_a_batch_judge_is_sent_first_and_collected_after_the_others(self):
        self._run()
        calls = []
        with mock.patch("persian_eval.judge.ask", self._fake_ask(calls, lambda: False)):
            report, _ = judge_results([self.output], self._batch_panel(), data_paths=[self.data])
        # Submitted without waiting, then collected; the other judge is asked in between.
        self.assertEqual(calls, [("slow", False), ("slow", True), ("fast", True)])
        self.assertNotIn("batch", report["slow"])
        self.assertEqual(self._sample(FIRST)["score"], 1.0)

    def test_without_waiting_a_running_batch_is_left_for_the_next_call(self):
        self._run()
        calls = []
        panel = self._batch_panel()
        with mock.patch("persian_eval.judge.ask", self._fake_ask(calls, lambda: False)):
            report, _ = judge_results([self.output], panel, data_paths=[self.data], wait=False)
        self.assertEqual(report["slow"]["batch"], "msgbatch_1")
        self.assertEqual(report["fast"]["asked"], 2)
        # The quick judge's verdicts are kept, and the answers wait for the other one.
        self.assertIn("fast", self._sample(FIRST)["judgements"])
        self.assertEqual(load_result(self.output)["unjudged"], 2)

        with mock.patch("persian_eval.judge.ask", self._fake_ask(calls, lambda: True)):
            report, _ = judge_results([self.output], panel, data_paths=[self.data], wait=False)
        self.assertEqual([report["slow"]["asked"], report["fast"]["asked"]], [2, 0])
        self.assertNotIn("unjudged", load_result(self.output))


class LeaderboardTests(JudgeTestCase):
    def test_a_run_is_not_ranked_before_it_is_judged(self):
        self._run()
        with self.assertRaisesRegex(ValueError, "judges have not seen"):
            build_leaderboard([self.output], bootstrap_iterations=1)
        self._judge()
        [row] = build_leaderboard([self.output], bootstrap_iterations=1)["reference"]
        self.assertEqual(row["judges"], "a, b, c")

    def test_runs_judged_by_different_panels_are_not_ranked_together(self):
        other = Path(self.tmp.name) / "other.json"
        self._run()
        self._run(other)
        self._judge([self.output])
        self._judge([other], labels="ab")
        with self.assertRaisesRegex(ValueError, "different judges"):
            build_leaderboard([self.output, other], bootstrap_iterations=1)

    def test_answers_scored_by_the_smoke_test_judge_are_not_listed(self):
        self._run()
        self._judge()
        result = load_result(self.output)
        result["judges"]["a"]["backend"] = "mock"
        write_result(self.output, result)
        board = build_leaderboard([self.output], bootstrap_iterations=1)
        self.assertEqual(board["main"] + board["reference"], [])
        board = build_leaderboard([self.output], bootstrap_iterations=1, include_mock=True)
        self.assertEqual(len(board["reference"]), 1)


class CalibrateTests(JudgeTestCase):
    def _calibrate(self, **kwargs):
        target = Path(self.tmp.name) / "calibration.json"
        return calibrate(
            [self.data], _panel("a", "b"), target, backends=self.judges, **kwargs
        ), target

    def test_the_worked_answers_test_the_checklists(self):
        for label in "ab":
            self.judges[label] = FakeJudge(lambda reply, names: {"day": "چهارشنبه" in reply})
        (report, problems), target = self._calibrate()
        self.assertEqual(problems, [])
        self.assertEqual(report["a"]["asked"], 6)  # Two worked answers for each of three items.
        # Each judge on its own: no check of a good answer failed, no planted flaw missed.
        accuracy = {key: report["a"][key] for key in ("reference_checks", "reference_failed")}
        self.assertEqual(accuracy, {"reference_checks": 6, "reference_failed": 0})
        self.assertEqual((report["a"]["flaws"], report["a"]["flaws_missed"]), (3, 0))
        saved = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(list(saved["judges"]), ["a", "b"])
        wrong = saved["items"][FIRST]["wrong"]["judgements"]["a"]["verdicts"]
        self.assertEqual(wrong, {"day": False, "polite": True})
        (report, problems), _ = self._calibrate()
        self.assertEqual((report["a"]["asked"], problems), (0, []))

    def test_a_flaw_that_the_judges_do_not_catch_is_a_problem(self):
        (report, problems), _ = self._calibrate()
        self.assertEqual(len(problems), 3)
        self.assertIn(f"{FIRST}: the flawed answer passes day", problems)
        self.assertEqual((report["b"]["flaws"], report["b"]["flaws_missed"]), (3, 3))


class PanelFileTests(unittest.TestCase):
    def _load(self, config):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "judges.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            return load_panel(path)

    def test_defaults_and_disabled_judges(self):
        panel = self._load(
            {
                "defaults": {"reasoning_effort": "low", "concurrency": 8},
                "judges": [
                    {
                        "label": "one",
                        "backend": "anthropic",
                        "model": "claude-sonnet-5-6",
                        "batch": True,
                    },
                    {"label": "two", "backend": "openrouter", "model": "x/y", "note": "second"},
                    {"label": "off", "backend": "openrouter", "model": "x/z", "enabled": False},
                ],
            }
        )
        self.assertEqual([judge.label for judge in panel], ["one", "two"])
        self.assertEqual(
            (panel[0].batch, panel[0].reasoning_effort, panel[1].concurrency), (True, "low", 8)
        )
        self.assertEqual(
            panel[0].spec(),
            {"backend": "anthropic", "model": "claude-sonnet-5-6", "reasoning_effort": "low"},
        )

    def test_the_published_panel_has_three_judges_from_three_companies(self):
        panel = load_panel(ROOT / "configs" / "judges.json")
        self.assertEqual(len(panel), 3)
        companies = {
            judge.model.split("/")[0] if "/" in judge.model else "anthropic" for judge in panel
        }
        self.assertEqual(len(companies), 3)
        for judge in panel:
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k", "OPENROUTER_API_KEY": "k"}):
                config = GenerationConfig(reasoning_effort=judge.reasoning_effort)
                backend = create_backend(judge.backend, judge.model, revision=None, config=config)
            self.assertEqual(backend.name, judge.backend)
            self.assertEqual(judge.batch, judge.backend == "anthropic")

    def test_the_claude_only_panel_shares_its_judge_with_the_published_panel(self):
        published = {judge.label: judge for judge in load_panel(ROOT / "configs" / "judges.json")}
        claude = load_panel(ROOT / "configs" / "judges_claude.json")
        self.assertEqual(len(claude), 3)  # An odd number, so that a check cannot tie.
        self.assertTrue(all(judge.backend == "anthropic" and judge.batch for judge in claude))
        for judge in claude:
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}):
                config = GenerationConfig(reasoning_effort=judge.reasoning_effort)
                create_backend(judge.backend, judge.model, revision=None, config=config)
        # The same judge under the same label asks the same thing, so its verdicts carry over
        # when the runs are judged again with the three-company panel.
        shared = [judge for judge in claude if judge.label in published]
        self.assertEqual([judge.label for judge in shared], ["claude-sonnet-5.6"])
        for judge in shared:
            self.assertEqual(judge.spec(), published[judge.label].spec())
            self.assertEqual(judge.max_new_tokens, published[judge.label].max_new_tokens)

    def test_the_smoke_test_panel_needs_no_file(self):
        panel = load_panel("mock")
        self.assertEqual(
            [(judge.label, judge.backend) for judge in panel],
            [("mock-1", "mock"), ("mock-2", "mock")],
        )

    def test_a_panel_needs_judges_with_their_own_labels(self):
        judge = {"label": "one", "backend": "mock", "model": "mock"}
        for config in (
            {"judges": []},
            {"judges": [judge, judge]},
            {"judges": [{**judge, "tempo": 1}]},
        ):
            with self.assertRaises(ValueError):
                self._load(config)


class JudgeCliTests(JudgeTestCase):
    def test_run_then_judge(self):
        run = ["run", "--model", "smoke", "--backend", "mock", "--data", str(self.data)]
        self.assertEqual(main([*run, "--output", str(self.output)]), 0)
        self.assertEqual(load_result(self.output)["unjudged"], 3)
        judge = ["judge", str(self.output), "--panel", "mock", "--data", str(self.data)]
        before = self.output.read_text(encoding="utf-8")
        self.assertEqual(main([*judge, "--dry-run"]), 0)
        self.assertEqual(self.output.read_text(encoding="utf-8"), before)
        self.assertEqual(main(judge), 0)
        result = load_result(self.output)
        self.assertNotIn("unjudged", result)
        # The smoke-test judges fail every check, so made-up answers score nothing.
        self.assertEqual(result["task_scores"]["kucheh_rewrite"], {"score": 0.0, "n": 2})
        self.assertEqual(result["judges"]["mock-1"]["backend"], "mock")
        board = Path(self.tmp.name) / "board.json"
        self.assertEqual(
            main(["leaderboard", "build", str(self.output), "--output", str(board)]), 0
        )
        self.assertEqual(json.loads(board.read_text(encoding="utf-8"))["reference"], [])
        # Answers are judged from the saved samples, so a run cannot leave them out.
        self.assertEqual(main([*run, "--output", str(self.output), "--no-samples"]), 1)

    def test_calibrate_fails_while_a_flaw_goes_unnoticed(self):
        target = Path(self.tmp.name) / "calibration.json"
        command = ["judge", "--calibrate", str(self.data), "--panel", "mock"]
        self.assertEqual(main([*command, "--output", str(target), "--dry-run"]), 0)
        self.assertFalse(target.exists())
        # The smoke-test judges fail everything, the reference answers included.
        self.assertEqual(main([*command, "--output", str(target)]), 1)
        self.assertEqual(len(json.loads(target.read_text(encoding="utf-8"))["items"]), 3)


if __name__ == "__main__":
    unittest.main()
