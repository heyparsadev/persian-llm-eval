import json
import tempfile
import unittest
from pathlib import Path

from persian_eval.leaderboard import build_leaderboard, compute_bootstrap_ci
from persian_eval.results import summarize_scores, write_result


class LeaderboardTests(unittest.TestCase):
    def test_build_splits_api_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_result(
                root / "open.json",
                {
                    "model_id": "open/model",
                    "model_type": "open-weight",
                    "revision": None,
                    "backend": "hf",
                    "task_scores": {"knowledge": {"score": 0.5, "n": 2}},
                    "overall_score": 0.5,
                    "run_config": {},
                    "timestamp": "2026-05-01T00:00:00+00:00",
                },
            )
            write_result(
                root / "api.json",
                {
                    "model_id": "api-model",
                    "model_type": "api",
                    "revision": None,
                    "backend": "openai-compatible",
                    "task_scores": {"knowledge": {"score": 0.9, "n": 2}},
                    "overall_score": 0.9,
                    "run_config": {},
                    "timestamp": "2026-05-01T00:00:00+00:00",
                },
            )
            leaderboard = build_leaderboard([root / "open.json", root / "api.json"])
            self.assertEqual(len(leaderboard["main"]), 1)
            self.assertEqual(len(leaderboard["reference"]), 1)
            self.assertEqual(leaderboard["reference"][0]["model_id"], "api-model")
            self.assertEqual(leaderboard["reference"][0]["run"], "api")
            self.assertIsNone(leaderboard["reference"][0]["split"])
            for row in leaderboard["main"] + leaderboard["reference"]:
                self.assertIn("overall_score_ci_low", row)
                self.assertIn("overall_score_ci_high", row)
                self.assertLessEqual(row["overall_score_ci_low"], row["overall_score"])
                self.assertGreaterEqual(row["overall_score_ci_high"], row["overall_score"])

    def test_mock_results_need_an_explicit_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "smoke.json"
            write_result(
                path,
                {
                    "model_id": "smoke",
                    "model_type": "mock",
                    "revision": None,
                    "backend": "mock",
                    "task_scores": {"knowledge": {"score": 0.2, "n": 5}},
                    "overall_score": 0.2,
                    "run_config": {},
                    "timestamp": "2026-05-01T00:00:00+00:00",
                },
            )
            board = build_leaderboard([path])
            self.assertEqual(board["main"] + board["reference"], [])
            board = build_leaderboard([path], include_mock=True)
            self.assertEqual([row["run"] for row in board["main"]], ["smoke"])

    def test_runs_of_a_split_are_scored_on_the_same_questions(self):
        def write(folder, run, scores, outdated=(), dataset="data/persian_eval_v1.hard.jsonl"):
            samples = [
                {"id": key, "track": "hard_math", "prediction": "", "score": score}
                for key, score in scores.items()
            ]
            task_scores, overall = summarize_scores(samples)
            result = {
                "model_id": run,
                "model_type": "api",
                "revision": None,
                "backend": "anthropic",
                "task_scores": task_scores,
                "overall_score": overall,
                "run_config": {"data": [dataset]},
                "timestamp": "2026-05-01T00:00:00+00:00",
                "samples": samples,
                "outdated_samples": [{"id": key, "track": "hard_math"} for key in outdated],
            }
            write_result(folder / f"{run}.json", result)
            return folder / f"{run}.json"

        with tempfile.TemporaryDirectory() as tmp:
            # Question c was reworded after the older run, so only a and b can be compared.
            older = write(
                Path(tmp),
                "older",
                {"a": 1.0, "b": 0.0},
                outdated=["c"],
                dataset=r"data\persian_eval_v1.hard.jsonl",
            )
            newer = write(Path(tmp), "newer", {"a": 1.0, "b": 0.0, "c": 1.0})
            rows = build_leaderboard([older, newer], bootstrap_iterations=10)["reference"]
            self.assertEqual([(r["overall_score"], r["items"]) for r in rows], [(0.5, 2)] * 2)
            self.assertEqual([r["hard_math_n"] for r in rows], [2, 2])
            self.assertEqual([r["split"] for r in rows], ["hard", "hard"])
            # On its own, the newer run keeps every question it answered.
            [row] = build_leaderboard([newer], bootstrap_iterations=10)["reference"]
            self.assertEqual((row["overall_score"], row["items"]), (0.666667, 3))

    def test_scores_of_different_versions_are_not_ranked_together(self):
        versions = {"scoring_version": 2, "dataset_version": "1.10"}
        for old in ({}, {"scoring_version": 2}, {"scoring_version": 2, "dataset_version": "1.2"}):
            with self.subTest(old):
                self._check_versions_are_kept_apart(old, versions)

    def _check_versions_are_kept_apart(self, old, new):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, version in (("old", old), ("new", new)):
                paths.append(Path(tmp) / f"{name}.json")
                write_result(
                    paths[-1],
                    {
                        "model_id": name,
                        "model_type": "api",
                        "revision": None,
                        "backend": "anthropic",
                        "task_scores": {"knowledge": {"score": 0.5, "n": 2}},
                        "overall_score": 0.5,
                        "run_config": {},
                        "timestamp": "2026-05-01T00:00:00+00:00",
                        **version,
                    },
                )
            with self.assertRaisesRegex(ValueError, r"dataset version 1\.10.*old\.json.*rescore"):
                build_leaderboard(paths)
            row = build_leaderboard(paths[1:])["reference"][0]
            self.assertEqual((row["scoring_version"], row["dataset_version"]), (2, "1.10"))

    def test_split_comes_from_the_single_dataset_path(self):
        from persian_eval.leaderboard import result_split  # noqa: PLC0415

        for path in (
            "data/persian_eval_v1.challenge.jsonl",
            r"C:\data\persian_eval_v1.challenge.jsonl",
            r"\\server\share\persian_eval_v1.challenge.jsonl",
            "//data/persian_eval_v1.challenge.jsonl",
        ):
            with self.subTest(path=path):
                self.assertEqual(result_split({"run_config": {"data": [path]}}), "challenge")
        two = {"data": ["data/persian_eval_v1.hard.jsonl", "data/persian_eval_v1.dev.jsonl"]}
        self.assertIsNone(result_split({"run_config": two}))

    def test_bootstrap_ci_uses_samples_when_present(self):
        result = {
            "model_id": "x",
            "model_type": "open-weight",
            "revision": None,
            "backend": "mock",
            "task_scores": {
                "knowledge": {"score": 0.5, "n": 4},
                "culture": {"score": 0.75, "n": 4},
            },
            "overall_score": 0.625,
            "run_config": {},
            "timestamp": "2026-05-01T00:00:00+00:00",
            "samples": [
                {"track": "knowledge", "score": 1.0},
                {"track": "knowledge", "score": 0.0},
                {"track": "knowledge", "score": 1.0},
                {"track": "knowledge", "score": 0.0},
                {"track": "culture", "score": 1.0},
                {"track": "culture", "score": 1.0},
                {"track": "culture", "score": 1.0},
                {"track": "culture", "score": 0.0},
            ],
        }
        ci = compute_bootstrap_ci(result, iterations=400, confidence=0.95, seed=42)
        self.assertIsNotNone(ci)
        assert ci is not None  # for mypy
        self.assertEqual(ci["method"], "bootstrap_sample")
        self.assertGreaterEqual(ci["high"], ci["low"])
        self.assertGreaterEqual(ci["high"], 0.625)
        self.assertLessEqual(ci["low"], 0.625)

    def test_bootstrap_ci_falls_back_to_normal_approx(self):
        result = {
            "model_id": "x",
            "model_type": "open-weight",
            "revision": None,
            "backend": "mock",
            "task_scores": {
                "knowledge": {"score": 0.5, "n": 30},
                "culture": {"score": 0.7, "n": 30},
            },
            "overall_score": 0.6,
            "run_config": {},
            "timestamp": "2026-05-01T00:00:00+00:00",
        }
        ci = compute_bootstrap_ci(result, iterations=200, confidence=0.95, seed=0)
        self.assertIsNotNone(ci)
        assert ci is not None  # for mypy
        self.assertEqual(ci["method"], "normal_approx")
        self.assertLess(ci["low"], 0.6)
        self.assertGreater(ci["high"], 0.6)

    def test_bootstrap_ci_serialises_through_leaderboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_result(
                root / "r.json",
                {
                    "model_id": "m",
                    "model_type": "open-weight",
                    "revision": None,
                    "backend": "hf",
                    "task_scores": {"knowledge": {"score": 0.5, "n": 20}},
                    "overall_score": 0.5,
                    "run_config": {},
                    "timestamp": "2026-05-01T00:00:00+00:00",
                },
            )
            board = build_leaderboard([root / "r.json"], bootstrap_iterations=100)
            payload = json.dumps(board)
            self.assertIn("overall_score_ci_low", payload)


if __name__ == "__main__":
    unittest.main()
