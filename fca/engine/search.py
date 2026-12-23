from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Callable

from fca.engine.actions import Action, EditConflict, Gap, conflict


@dataclass(frozen=True)
class Evaluation:
    gaps: tuple[Gap, ...]
    stages: dict[str, int]
    state: str


@dataclass
class Result:
    actions: tuple[Action, ...]
    evaluation: Evaluation
    attempts: int
    reason: str
    log: list[dict] = field(default_factory=list)

    @property
    def solved(self) -> bool:
        return not self.evaluation.gaps


Propose = Callable[[Gap, tuple[Action, ...]], list[Action]]
Evaluate = Callable[[tuple[Action, ...]], Evaluation]


def _regressed(before: Evaluation, after: Evaluation) -> list[str]:
    return sorted(unit for unit, stage in before.stages.items() if after.stages.get(unit, stage) < stage)


def search(evaluate: Evaluate, propose: Propose, *, max_attempts: int = 120,
           max_depth: int = 60, patience: int = 25) -> Result:
    log: list[dict] = []
    root = evaluate(())
    attempts = 1
    seen = {root.state}

    def options(evaluation: Evaluation, actions: tuple[Action, ...]):
        expandable, dead = [], 0
        for gap in sorted(evaluation.gaps, key=lambda item: (item.kind != "missing_header", item.file, item.line, item.key)):
            candidates = []
            for candidate in propose(gap, actions):
                reason = conflict(actions, candidate)
                if reason:
                    log.append({"event": "conflict", "gap": list(gap.ident), "detail": reason})
                else:
                    candidates.append(candidate)
            if candidates:
                expandable.append((gap, sorted(candidates, key=lambda item: item.cost)))
            else:
                dead += 1
        return expandable, dead

    def rank(evaluation: Evaluation, actions: tuple[Action, ...], dead: int) -> tuple:
        return (dead, -sum(evaluation.stages.values()), sum(a.cost for a in actions), len(actions))

    expandable, dead = options(root, ())
    best = (rank(root, (), dead), (), root)
    queue = [(best[0], 0, (), root, expandable)]
    order = stale = 0
    reason = "exhausted"

    while queue:
        _, _, actions, evaluation, expandable = heapq.heappop(queue)
        if not evaluation.gaps:
            return Result(actions, evaluation, attempts, "solved", log)
        if not expandable or len(actions) >= max_depth:
            continue
        gap, candidates = expandable[0]
        for candidate in candidates:
            if attempts >= max_attempts:
                return Result(best[1], best[2], attempts, "attempt limit", log)
            trial = actions + (candidate,)
            try:
                child = evaluate(trial)
            except EditConflict as error:
                log.append({"event": "rollback", "rule": candidate.rule, "gap": list(gap.ident), "detail": str(error)})
                continue
            attempts += 1
            entry = {"rule": candidate.rule, "gap": list(gap.ident), "cost": candidate.cost}
            regressed = _regressed(evaluation, child)
            if child.state in seen:
                log.append({"event": "cycle", **entry})
                continue
            seen.add(child.state)
            if regressed:
                log.append({"event": "rollback", **entry, "detail": f"regressed: {', '.join(regressed)}"})
                continue
            if any(other.ident == gap.ident for other in child.gaps):
                log.append({"event": "rollback", **entry, "detail": "gap is still there"})
                continue
            log.append({"event": "accept", **entry})
            child_options, child_dead = options(child, trial)
            score = rank(child, trial, child_dead)
            order += 1
            heapq.heappush(queue, (score, order, trial, child, child_options))
            if not child.gaps or (score[1], score[0], len(child.gaps)) < (best[0][1], best[0][0], len(best[2].gaps)):
                best, stale = (score, trial, child), 0
            else:
                stale += 1
            if not child.gaps:
                return Result(trial, child, attempts, "solved", log)
        if stale >= patience and best[0][0] > 0:
            reason = "no further progress"
            break
    return Result(best[1], best[2], attempts, reason, log)
