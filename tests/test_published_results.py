"""The published numbers must be what the current scorer and dataset produce.

A change to the scorer, a question, or an answer key that moves any published score fails
here until the results are rescored and the leaderboard is rebuilt:

    persian-eval rescore results/*.json --in-place
    bash scripts/build_leaderboard.sh
"""

import json
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

from persian_eval.backends import prompt_hash
from persian_eval.dataset import DATASET_VERSION, load_records
from persian_eval.leaderboard import build_leaderboard
from persian_eval.runner import score_sample
from persian_eval.scoring import SCORING_VERSION

ROOT = Path(__file__).resolve().parents[1]
LEADERBOARDS = ("leaderboard", "spaces/leaderboard")


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _board_rows(folder):
    board = _load(ROOT / folder / "leaderboard.json")
    return {row["run"]: row for row in board["main"] + board["reference"]}


def _committed_runs():
    """Runs committed under results/, or None outside a git checkout (e.g. a zip download)."""

    command = ["git", "ls-files", ":(glob)results/*.json"]
    try:
        listing = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return {Path(line).stem for line in listing.stdout.splitlines()} or None


class PublishedResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = sorted((ROOT / "data").glob("persian_eval_v1.*.jsonl"))
        cls.records = {record.id: record for record in load_records(paths)}
        # A contributor's own uncommitted runs in results/ are not published.
        cls.runs = _committed_runs() or set(_board_rows(LEADERBOARDS[0]))
        cls.results = {run: _load(ROOT / "results" / f"{run}.json") for run in sorted(cls.runs)}

    def test_stored_scores_match_the_current_scorer(self):
        drift = []
        for run, result in self.results.items():
            # A published run has no answer that still waits for its judges.
            self.assertNotIn("unjudged", result, run)
            panel = list(result.get("judges") or {})
            for sample in result["samples"]:
                # Checklist answers are scored from the judges' verdicts saved with them.
                score = score_sample(self.records[sample["id"]], sample, panel)["score"]
                if score is None or abs(score - sample["score"]) > 1e-9:
                    drift.append(f"{run} {sample['id']}: stored {sample['score']}, now {score}")
        self.assertEqual(drift[:20], [], f"{len(drift)} stored score(s) are out of date")

    def test_only_answers_to_the_current_wording_count(self):
        wrong = []
        for run, result in self.results.items():
            versions = (result["scoring_version"], result["dataset_version"])
            self.assertEqual(versions, (SCORING_VERSION, DATASET_VERSION), run)
            for key, counted in (("samples", True), ("outdated_samples", False)):
                for sample in result.get(key, []):
                    record = self.records[sample["id"]]
                    if (sample["prompt_hash"] == prompt_hash(record)) != counted:
                        wrong.append(f"{run} {sample['id']} does not belong in {key}")
        self.assertEqual(wrong[:20], [], f"{len(wrong)} answer(s) are in the wrong place")

    def test_track_and_overall_scores_match_the_samples(self):
        for run, result in self.results.items():
            by_track = defaultdict(list)
            for sample in result["samples"]:
                by_track[sample["track"]].append(sample["score"])
            means = {track: sum(scores) / len(scores) for track, scores in by_track.items()}
            with self.subTest(run):
                self.assertEqual(set(means), set(result["task_scores"]))
                for track, mean in means.items():
                    self.assertAlmostEqual(mean, result["task_scores"][track]["score"])
                self.assertAlmostEqual(sum(means.values()) / len(means), result["overall_score"])

    def test_leaderboards_match_the_published_results(self):
        paths = [ROOT / "results" / f"{run}.json" for run in sorted(self.runs)]
        built = build_leaderboard(paths, bootstrap_iterations=1)
        expected = {row["run"]: row for row in built["main"] + built["reference"]}
        for folder in LEADERBOARDS:
            rows = _board_rows(folder)
            with self.subTest(folder):
                self.assertEqual(set(rows), set(expected))
                for run, row in expected.items():
                    for key, value in row.items():
                        if key != "artifact" and not key.startswith("overall_score_ci"):
                            self.assertEqual(rows[run][key], value, f"{run}: {key}")


if __name__ == "__main__":
    unittest.main()
