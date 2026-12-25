import json
import os
import random
import tempfile
import threading
import time
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest import mock

from persian_eval.backends import APIError, BaseBackend, prompt_hash
from persian_eval.cli import load_env_file, main
from persian_eval.dataset import DATASET_VERSION, DatasetRecord
from persian_eval.results import load_result
from persian_eval.runner import (
    missing_records,
    rescore_result,
    run_records,
    run_records_of,
    top_up_result,
)
from persian_eval.scoring import SCORING_VERSION

ROOT = Path(__file__).resolve().parents[1]


def _records(count):
    return [
        DatasetRecord.from_dict(
            {
                "id": f"r{index:02d}",
                "track": "short_qa" if index % 2 else "math",
                "prompt": f"سوال {index}",
                "choices": None,
                "answer": [str(index)],
                "metadata": {"scoring": "exact"},
                "source": "test",
                "split": "dev",
            }
        )
        for index in range(count)
    ]


def _write_dataset(path, records):
    lines = [json.dumps(asdict(record), ensure_ascii=False) for record in records]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


class EchoBackend(BaseBackend):
    """Answers the item number, sleeps a little, and reports fake usage."""

    name = "echo"

    def __init__(self, fail_on=None, error=None):
        self.calls = []
        self.fail_on = fail_on if isinstance(fail_on, (set, list)) else {fail_on}
        self.error = error or RuntimeError("simulated outage")
        self.lock = threading.Lock()

    def generate_with_meta(self, record):
        with self.lock:
            self.calls.append(record.id)
        if record.id in self.fail_on:
            raise self.error
        time.sleep(random.uniform(0, 0.01))
        number = str(int(record.id[1:]))
        return number, {"cost_usd": 0.001, "prompt_tokens": 10, "provider": "Fake"}


def _run(records, backend, **kwargs):
    return run_records(
        records,
        backend=backend,
        model_id="echo",
        model_type="api",
        revision=None,
        run_config={},
        **kwargs,
    )


class RunnerTests(unittest.TestCase):
    def test_concurrent_run_keeps_dataset_order_and_sums_usage(self):
        records = _records(12)
        result = _run(records, EchoBackend(), concurrency=4)
        self.assertEqual([sample["id"] for sample in result["samples"]], [r.id for r in records])
        self.assertEqual(result["overall_score"], 1.0)
        self.assertEqual(result["usage"]["calls"], 12)
        self.assertAlmostEqual(result["usage"]["cost_usd"], 0.012)
        self.assertEqual(result["usage"]["prompt_tokens"], 120)
        self.assertEqual(result["usage"]["providers"], {"Fake": 12})
        self.assertEqual(result["samples"][0]["meta"]["provider"], "Fake")

    def test_backends_without_meta_produce_no_usage_block(self):
        class Plain(BaseBackend):
            name = "plain"

            def generate(self, record):
                return "0"

        result = _run(_records(2), Plain())
        self.assertNotIn("usage", result)
        self.assertNotIn("meta", result["samples"][0])

    def test_resume_skips_checkpointed_predictions(self):
        records = _records(6)
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint = Path(tmp) / "out.json.partial.jsonl"
            with self.assertRaises(RuntimeError):
                _run(records, EchoBackend(fail_on="r03"), checkpoint_path=checkpoint)
            lines = [json.loads(line) for line in checkpoint.read_text().splitlines()]
            self.assertEqual(lines[0]["checkpoint"]["model_id"], "echo")
            self.assertEqual([line["id"] for line in lines[1:]], ["r00", "r01", "r02"])

            backend = EchoBackend()
            result = _run(records, backend, checkpoint_path=checkpoint, resume=True)
            self.assertEqual(backend.calls, ["r03", "r04", "r05"])
            self.assertEqual(result["overall_score"], 1.0)
            self.assertEqual(len(result["samples"]), 6)

    def test_resume_asks_a_reworded_question_again(self):
        records = _records(3)
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint = Path(tmp) / "out.json.partial.jsonl"
            with self.assertRaises(RuntimeError):
                _run(records, EchoBackend(fail_on="r02"), checkpoint_path=checkpoint)
            records[0] = replace(records[0], prompt="همان سوال با متنی تازه")
            backend = EchoBackend()
            result = _run(records, backend, checkpoint_path=checkpoint, resume=True)
            self.assertEqual(backend.calls, ["r00", "r02"])
            hashes = [sample["prompt_hash"] for sample in result["samples"]]
            self.assertEqual(hashes, [prompt_hash(record) for record in records])

    def test_resume_refuses_a_checkpoint_from_another_configuration(self):
        records = _records(4)
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint = Path(tmp) / "out.json.partial.jsonl"
            with self.assertRaises(RuntimeError):
                _run(records, EchoBackend(fail_on="r02"), checkpoint_path=checkpoint)
            with self.assertRaises(ValueError):
                run_records(
                    records,
                    backend=EchoBackend(),
                    model_id="another-model",
                    model_type="api",
                    revision=None,
                    run_config={},
                    checkpoint_path=checkpoint,
                    resume=True,
                )

    def test_fresh_run_ignores_stale_checkpoint(self):
        records = _records(3)
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint = Path(tmp) / "out.json.partial.jsonl"
            checkpoint.write_text(json.dumps({"id": "r00", "prediction": "wrong"}) + "\n")
            backend = EchoBackend()
            result = _run(records, backend, checkpoint_path=checkpoint)
            self.assertEqual(backend.calls, ["r00", "r01", "r02"])
            self.assertEqual(result["overall_score"], 1.0)

    def test_concurrent_failure_propagates(self):
        with self.assertRaises(RuntimeError):
            _run(_records(8), EchoBackend(fail_on="r05"), concurrency=3)

    def test_item_error_budget_scores_failed_items_zero(self):
        records = _records(6)
        flagged = APIError("OpenRouter API error 403: flagged", status=403)
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint = Path(tmp) / "out.json.partial.jsonl"
            result = _run(
                records,
                EchoBackend(fail_on="r02", error=flagged),
                checkpoint_path=checkpoint,
                max_item_errors=1,
                concurrency=2,
            )
            sample = result["samples"][2]
            self.assertEqual(sample["prediction"], "")
            self.assertEqual(sample["score"], 0.0)
            self.assertIn("403", sample["meta"]["error"])
            self.assertEqual(result["usage"]["item_errors"], 1)

            # A resumed run retries the failed item and keeps the rest.
            backend = EchoBackend()
            resumed = _run(records, backend, checkpoint_path=checkpoint, resume=True)
            self.assertEqual(backend.calls, ["r02"])
            self.assertEqual(resumed["overall_score"], 1.0)

    def test_item_error_budget_is_bounded(self):
        error = APIError("OpenRouter API error 400: bad", status=400)
        with self.assertRaises(APIError):
            _run(_records(6), EchoBackend(fail_on={"r01", "r03"}, error=error), max_item_errors=1)
        with self.assertRaises(APIError):
            _run(_records(3), EchoBackend(fail_on="r00", error=error))

    def test_credit_and_auth_errors_always_abort(self):
        for status in (401, 402):
            error = APIError(f"OpenRouter API error {status}", status=status)
            with self.assertRaises(APIError):
                _run(_records(3), EchoBackend(fail_on="r01", error=error), max_item_errors=5)

    def test_rescore_preserves_sample_meta(self):
        result = _run(_records(2), EchoBackend())
        with tempfile.TemporaryDirectory() as tmp:
            data = _write_dataset(Path(tmp) / "data.jsonl", _records(2))
            rescored = rescore_result(result, data_paths=[data])
        self.assertEqual(rescored["samples"][0]["meta"]["provider"], "Fake")
        self.assertEqual(rescored["usage"], result["usage"])
        # The run date is evidence of what was run when; rescoring must not replace it.
        self.assertEqual(rescored["timestamp"], result["timestamp"])
        self.assertIn("rescored_at", rescored)
        self.assertEqual(rescored["scoring_version"], SCORING_VERSION)
        self.assertEqual(rescored["dataset_version"], DATASET_VERSION)

    def test_an_answer_counts_only_while_its_question_reads_the_same(self):
        records = _records(4)
        result = _run(records, EchoBackend())
        with tempfile.TemporaryDirectory() as tmp:
            same = _write_dataset(Path(tmp) / "same.jsonl", records)
            reworded = [records[0], replace(records[1], prompt="سوالی دیگر", answer=["۷"])]
            changed = _write_dataset(Path(tmp) / "changed.jsonl", reworded + records[2:])
            rescored = rescore_result(result, data_paths=[changed])
            self.assertEqual([s["id"] for s in rescored["samples"]], ["r00", "r02", "r03"])
            # Kept, but not scored against a key that was written for another text.
            [outdated] = rescored["outdated_samples"]
            self.assertEqual((outdated["id"], outdated["prediction"]), ("r01", "1"))
            self.assertNotIn("score", outdated)
            self.assertEqual(rescored["overall_score"], 1.0)
            self.assertEqual(rescored["task_scores"]["short_qa"]["n"], 1)

            restored = rescore_result(rescored, data_paths=[same])
            self.assertEqual(restored["samples"], result["samples"])
            self.assertNotIn("outdated_samples", restored)

            alone = _write_dataset(Path(tmp) / "alone.jsonl", reworded[1:])
            with self.assertRaisesRegex(ValueError, "older wording"):
                rescore_result(result, data_paths=[alone])

    def test_results_without_prompt_hashes_are_rescored_as_before(self):
        result = _run(_records(2), EchoBackend())
        for sample in result["samples"]:
            del sample["prompt_hash"]
        with tempfile.TemporaryDirectory() as tmp:
            data = _write_dataset(Path(tmp) / "data.jsonl", _records(2))
            rescored = rescore_result(result, data_paths=[data])
        self.assertEqual(rescored["samples"], result["samples"])


class TopUpTests(unittest.TestCase):
    def _later(self, records):
        """The same questions later on: one reworded, one added."""

        reworded = replace(records[1], prompt="همان سوال با متنی تازه")
        added = replace(records[0], id="r09", prompt="سوال ۹", answer=["9"])
        return [records[0], reworded, *records[2:], added]

    def test_only_the_missing_questions_are_asked(self):
        records = _records(4)
        result = _run(records, EchoBackend())
        later = self._later(records)
        self.assertEqual([record.id for record in missing_records(result, later)], ["r01", "r09"])

        backend = EchoBackend()
        merged = top_up_result(result, later, backend=backend)
        self.assertEqual(sorted(backend.calls), ["r01", "r09"])
        self.assertEqual([s["id"] for s in merged["samples"]], [r.id for r in later])
        self.assertEqual(
            [s["prompt_hash"] for s in merged["samples"]], [prompt_hash(r) for r in later]
        )
        self.assertEqual(merged["overall_score"], 1.0)
        self.assertEqual(merged["task_scores"]["math"]["n"], 3)
        # The run is still the same run; the file says what was added to it and when.
        for key in ("model_id", "backend", "run_config", "timestamp"):
            self.assertEqual(merged[key], result[key])
        [added] = merged["top_ups"]
        self.assertEqual((added["items"], added["cost_usd"]), (2, 0.002))
        self.assertEqual(merged["usage"]["calls"], 5)
        self.assertAlmostEqual(merged["usage"]["cost_usd"], 0.005)
        self.assertEqual(missing_records(merged, later), [])
        self.assertIs(top_up_result(merged, later, backend=EchoBackend(fail_on="r00")), merged)

    def test_an_answer_to_the_new_wording_replaces_the_outdated_one(self):
        records = _records(3)
        result = _run(records, EchoBackend())
        later = self._later(records)
        with tempfile.TemporaryDirectory() as tmp:
            data = _write_dataset(Path(tmp) / "data.jsonl", later)
            rescored = rescore_result(result, data_paths=[data])
        self.assertEqual([s["id"] for s in rescored["outdated_samples"]], ["r01"])
        merged = top_up_result(rescored, later, backend=EchoBackend())
        self.assertNotIn("outdated_samples", merged)
        self.assertEqual(len(merged["samples"]), 4)

    def test_failed_calls_are_asked_again_and_unknown_hashes_stay_unknown(self):
        records = _records(3)
        flagged = APIError("OpenRouter API error 403: flagged", status=403)
        result = _run(records, EchoBackend(fail_on="r02", error=flagged), max_item_errors=1)
        del result["samples"][0]["prompt_hash"]  # A run from before answers carried one.
        backend = EchoBackend()
        merged = top_up_result(result, records, backend=backend)
        self.assertEqual(backend.calls, ["r02"])
        self.assertEqual(merged["overall_score"], 1.0)
        self.assertNotIn("prompt_hash", merged["samples"][0])
        self.assertEqual(merged["usage"]["item_errors"], 0)

    def test_a_question_that_left_the_dataset_is_recorded_as_dropped(self):
        records = _records(3)
        result = _run(records, EchoBackend())
        later = [
            records[0],
            records[2],
            replace(records[0], id="r09", prompt="سوال ۹", answer=["9"]),
        ]
        merged = top_up_result(result, later, backend=EchoBackend())
        self.assertEqual([sample["id"] for sample in merged["samples"]], ["r00", "r02", "r09"])
        self.assertEqual(merged["dropped_samples"], ["r01"])

    def test_totals_are_not_made_up_for_a_run_that_recorded_none(self):
        class Plain(BaseBackend):
            name = "plain"

            def generate(self, record):
                return str(int(record.id[1:]))

        records = _records(2)
        result = _run(records, Plain())
        merged = top_up_result(result, self._later(records), backend=EchoBackend())
        self.assertNotIn("usage", merged)
        self.assertEqual(merged["top_ups"][0]["cost_usd"], 0.002)

    def test_cli_top_up_reads_the_settings_from_the_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = _records(4)
            data = _write_dataset(Path(tmp) / "data.jsonl", records)
            output = Path(tmp) / "smoke.json"
            run = ["run", "--model", "smoke", "--backend", "mock", "--data", str(data)]
            self.assertEqual(main([*run, "--output", str(output), "--max-new-tokens", "64"]), 0)
            self.assertEqual(main(["top-up", str(output)]), 0)
            self.assertNotIn("top_ups", load_result(output))

            _write_dataset(data, self._later(records))
            before = output.read_text(encoding="utf-8")
            self.assertEqual(main(["top-up", str(output), "--dry-run"]), 0)
            self.assertEqual(output.read_text(encoding="utf-8"), before)
            self.assertEqual(main(["top-up", str(output)]), 0)
            result = load_result(output)
            self.assertEqual(len(result["samples"]), 5)
            self.assertEqual(result["top_ups"][0]["items"], 2)
            self.assertEqual(result["run_config"]["max_new_tokens"], 64)
            self.assertFalse(Path(f"{output}.partial.jsonl").exists())

            pilot = Path(tmp) / "pilot.json"
            self.assertEqual(main([*run, "--output", str(pilot), "--max-items", "2"]), 0)
            with self.assertRaisesRegex(ValueError, "pilot"):
                run_records_of(load_result(pilot))
            self.assertEqual(main(["top-up", str(pilot)]), 0)
            self.assertEqual(len(load_result(pilot)["samples"]), 2)

            # Without its answers nothing says what a run was asked, so it is left alone.
            bare = Path(tmp) / "bare.json"
            self.assertEqual(main([*run, "--output", str(bare), "--no-samples"]), 0)
            with self.assertRaisesRegex(ValueError, "without its answers"):
                run_records_of(load_result(bare))

    def test_a_run_that_cannot_be_reached_does_not_stop_the_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = _records(3)
            data = _write_dataset(Path(tmp) / "data.jsonl", records)
            run = ["run", "--model", "smoke", "--backend", "mock", "--data", str(data)]
            first, second = Path(tmp) / "a.json", Path(tmp) / "b.json"
            for output in (first, second):
                self.assertEqual(main([*run, "--output", str(output)]), 0)
            # As if the first run had come from an API this machine has no key for.
            unreachable = json.loads(first.read_text(encoding="utf-8"))
            unreachable["backend"] = "openai-compatible"
            first.write_text(json.dumps(unreachable), encoding="utf-8")
            _write_dataset(data, self._later(records))
            with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
                self.assertEqual(main(["top-up", str(first), str(second)]), 1)
            self.assertNotIn("top_ups", load_result(first))
            self.assertEqual(load_result(second)["top_ups"][0]["items"], 2)


class EnvFileTests(unittest.TestCase):
    def test_keys_are_read_from_a_local_env_file(self):
        lines = [
            "# keys for the benchmark",
            "PEVAL_TEST_PLAIN=abc123",
            'export PEVAL_TEST_QUOTED="with space"',
            "PEVAL_TEST_ALREADY_SET=from-file",
            "PEVAL_TEST_EMPTY_IN_SHELL=from-file",
            "not a variable line",
            "9BAD=1",
        ]
        shell = {"PEVAL_TEST_ALREADY_SET": "from-shell", "PEVAL_TEST_EMPTY_IN_SHELL": ""}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, shell):
            path = Path(tmp) / ".env"
            path.write_text("\n".join(lines), encoding="utf-8")
            loaded = load_env_file(path)
            self.assertEqual(
                loaded, ["PEVAL_TEST_PLAIN", "PEVAL_TEST_QUOTED", "PEVAL_TEST_EMPTY_IN_SHELL"]
            )
            self.assertEqual(os.environ["PEVAL_TEST_PLAIN"], "abc123")
            self.assertEqual(os.environ["PEVAL_TEST_QUOTED"], "with space")
            self.assertEqual(os.environ["PEVAL_TEST_ALREADY_SET"], "from-shell")
            self.assertEqual(os.environ["PEVAL_TEST_EMPTY_IN_SHELL"], "from-file")
            self.assertEqual(load_env_file(Path(tmp) / "missing.env"), [])

    def test_only_a_command_run_reads_the_file(self):
        # Code and tests that call main() with arguments keep the environment they were given.
        with mock.patch("persian_eval.cli.load_env_file") as load:
            main(["validate", "--dataset", str(ROOT / "data" / "persian_eval_v1.dev.jsonl")])
            load.assert_not_called()
            with mock.patch(
                "sys.argv",
                ["persian-eval", "leakage", str(ROOT / "data" / "persian_eval_v1.dev.jsonl")],
            ):
                main()
            load.assert_called_once_with()


class CliRunTests(unittest.TestCase):
    def test_mock_run_with_concurrency_writes_result_and_cleans_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "smoke.json"
            code = main(
                [
                    "run",
                    "--model",
                    "smoke",
                    "--backend",
                    "mock",
                    "--data",
                    str(ROOT / "data" / "persian_eval_v1.dev.jsonl"),
                    "--output",
                    str(output),
                    "--concurrency",
                    "3",
                ]
            )
            self.assertEqual(code, 0)
            result = load_result(output)
            self.assertEqual(len(result["samples"]), 10)
            self.assertFalse(Path(f"{output}.partial.jsonl").exists())

    def test_rescore_in_place_updates_only_outdated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / "a.json", Path(tmp) / "b.json"]
            data = str(ROOT / "data" / "persian_eval_v1.dev.jsonl")
            for path in paths:
                main(["run", "--model", "smoke", "--data", data, "--output", str(path)])
            outdated = json.loads(paths[0].read_text(encoding="utf-8"))
            del outdated["scoring_version"]
            outdated["samples"][0]["score"] = 0.5
            paths[0].write_text(json.dumps(outdated), encoding="utf-8")
            current = paths[1].read_text(encoding="utf-8")

            inputs = [str(path) for path in paths]
            self.assertEqual(main(["rescore", *inputs, "--in-place"]), 0)
            updated = load_result(paths[0])
            self.assertEqual(updated["scoring_version"], SCORING_VERSION)
            self.assertNotEqual(updated["samples"][0]["score"], 0.5)
            self.assertEqual(paths[1].read_text(encoding="utf-8"), current)
            # One output cannot hold two results.
            self.assertEqual(main(["rescore", *inputs, "--output", str(Path(tmp) / "c.json")]), 1)

    def test_hf_backend_rejects_concurrency(self):
        code = main(
            [
                "run",
                "--model",
                "x",
                "--backend",
                "hf",
                "--data",
                str(ROOT / "data" / "persian_eval_v1.dev.jsonl"),
                "--output",
                "/nonexistent/out.json",
                "--concurrency",
                "2",
            ]
        )
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
