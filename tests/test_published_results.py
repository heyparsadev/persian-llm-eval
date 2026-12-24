"""The published numbers must be what the current scorer and dataset produce.

A scoring or dataset change that moves any published score fails here until the
results are rescored and the leaderboard is rebuilt:

    persian-eval rescore results/*.json --in-place
    bash scripts/build_leaderboard.sh
"""

import json
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

from persian_eval.dataset import load_records
from persian_eval.scoring import score_record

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
            for sample in result["samples"]:
                score, _ = score_record(self.records[sample["id"]], sample["prediction"])
                if abs(score - sample["score"]) > 1e-9:
                    drift.append(f"{run} {sample['id']}: stored {sample['score']}, now {score}")
        self.assertEqual(drift[:20], [], f"{len(drift)} stored score(s) are out of date")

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

    def test_leaderboards_list_every_published_result(self):
        for folder in LEADERBOARDS:
            rows = _board_rows(folder)
            with self.subTest(folder):
                self.assertEqual(set(rows), set(self.results))
                for run, result in self.results.items():
                    self.assertAlmostEqual(
                        rows[run]["overall_score"], result["overall_score"], places=5
                    )


if __name__ == "__main__":
    unittest.main()
