import tempfile
import unittest
from pathlib import Path

from fca.engine.actions import Action, Edit, EditConflict, Gap, Workspace, apply_edits, conflict, revert_edits
from fca.engine.search import Evaluation, search


def act(rule, provides=None, cost=1):
    return Action(rule, (provides or rule,), cost)


def world(table, candidates):
    def evaluate(actions):
        names = tuple(sorted(a.rule for a in actions))
        gaps, stage = table.get(names, table[()])
        return Evaluation(tuple(Gap("g", key) for key in gaps), {"u": stage}, "|".join(names))

    def propose(gap, actions):
        return candidates.get(gap.key, [])

    return evaluate, propose


class SearchTests(unittest.TestCase):
    def test_backtracks_when_the_cheap_solution_leads_to_a_dead_end(self):
        evaluate, propose = world(
            {(): (["a"], 0), ("cheap",): (["dead"], 1), ("dear",): ([], 2)},
            {"a": [act("cheap", "pa"), act("dear", "pa2", cost=5)]})
        result = search(evaluate, propose)
        self.assertTrue(result.solved)
        self.assertEqual([a.rule for a in result.actions], ["dear"])

    def test_revealed_errors_do_not_reject_a_fix(self):
        evaluate, propose = world(
            {(): (["a"], 0), ("fa",): (["b", "c", "d"], 1), ("fa", "fb"): (["c", "d"], 1),
             ("fa", "fb", "fc"): (["d"], 1), ("fa", "fb", "fc", "fd"): ([], 2)},
            {key: [act("f" + key)] for key in "abcd"})
        self.assertTrue(search(evaluate, propose).solved)

    def test_a_fix_that_regresses_a_unit_is_rolled_back(self):
        evaluate, propose = world(
            {(): (["a"], 1), ("bad",): ([], 0), ("good",): ([], 2)},
            {"a": [act("bad", "x"), act("good", "y", cost=2)]})
        result = search(evaluate, propose)
        self.assertEqual([a.rule for a in result.actions], ["good"])
        self.assertIn("regressed", " ".join(e.get("detail", "") for e in result.log))

    def test_cycles_are_detected(self):
        def evaluate(actions):
            side = len(actions) % 2
            return Evaluation((Gap("g", "ab"[side]),), {"u": 1}, str(side))

        result = search(evaluate, lambda gap, actions: [act(f"{gap.key}{len(actions)}")])
        self.assertFalse(result.solved)
        self.assertTrue(any(e["event"] == "cycle" for e in result.log))

    def test_stops_at_the_attempt_limit(self):
        def evaluate(actions):
            return Evaluation((Gap("g", str(len(actions))),), {"u": 1}, str(len(actions)))

        result = search(evaluate, lambda gap, actions: [act(gap.key)], max_attempts=5)
        self.assertEqual((result.reason, result.attempts), ("attempt limit", 5))

    def test_unsolvable_gap_reports_the_best_state(self):
        evaluate, propose = world({(): (["a", "no"], 0), ("fa",): (["no"], 2)}, {"a": [act("fa")]})
        result = search(evaluate, propose)
        self.assertFalse(result.solved)
        self.assertEqual([a.rule for a in result.actions], ["fa"])


class ActionTests(unittest.TestCase):
    def test_two_providers_of_the_same_thing_conflict(self):
        self.assertIn("both provide", conflict((act("shim", "header:windows.h"),), act("wine", "header:windows.h")))
        self.assertIsNone(conflict((act("shim", "a"),), act("wine", "b")))

    def test_edits_keep_non_utf8_bytes_and_revert(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.c"
            original = b"// caf\xe9\nint x = 1; int y = 1;\n"
            path.write_bytes(original)
            edits = (Edit("a.c", original.index(b"1"), "1", "100"), Edit("a.c", original.rindex(b"1"), "1", "2"))
            apply_edits(Path(temp), edits)
            self.assertEqual(path.read_bytes(), b"// caf\xe9\nint x = 100; int y = 2;\n")
            revert_edits(Path(temp), edits)
            self.assertEqual(path.read_bytes(), original)

    def test_stale_edit_and_escape_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "a.c").write_text("abc")
            with self.assertRaises(EditConflict):
                apply_edits(Path(temp), (Edit("a.c", 0, "zzz", "y"),))
            with self.assertRaises(EditConflict):
                apply_edits(Path(temp), (Edit("../a.c", 0, "a", "y"),))

    def test_materialize_returns_to_a_checkpoint_and_keeps_the_source(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "src"
            source.mkdir()
            (source / "a.c").write_text("one")
            space = Workspace(source, Path(temp) / "work")
            change = Action("r", ("x",), 1, (Edit("a.c", 0, "one", "two"),))
            start = space.materialize(())
            self.assertNotEqual(space.materialize((change,)), start)
            self.assertEqual(space.materialize(()), start)
            self.assertEqual((source / "a.c").read_text(), "one")

    def test_action_survives_json(self):
        action = Action("r", ("x",), 2, (Edit("a", 0, "b", "c"),), (("defines", "A=1"),), "n", "aproximada")
        self.assertEqual(Action.from_json(action.to_json()), action)

    def test_closed_gaps_are_kept_beside_one_that_cannot_be_closed(self):
        names = [f"g{number}" for number in range(30)]

        def evaluate(actions):
            done = {action.rule for action in actions}
            gaps = tuple(Gap("literal", name) for name in [*names, "stuck"] if name not in done)
            return Evaluation(gaps, {"a.c": 2}, ",".join(sorted(done)))

        def propose(gap, actions):
            return [] if gap.key == "stuck" else [Action(gap.key, (gap.key,), 1)]

        result = search(evaluate, propose, max_attempts=100)
        self.assertEqual([gap.key for gap in result.evaluation.gaps], ["stuck"])


if __name__ == "__main__":
    unittest.main()
