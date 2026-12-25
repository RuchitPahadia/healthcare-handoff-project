"""Attacker 7b of Amendment 5 against the same one that also weighs its learning cases by the
severity and the deadline the lists still show. Same handoffs, same draws for all.

For development seeds only: what it prints is a trial and no result.
usage: attacker_terms [seed, default 4713] [handoffs per severity, default 100]
"""

import sys
from random import Random
from types import SimpleNamespace
from unittest import mock

from app.domain import receiver_check as rc
from app.services import check_service, views
from audit.repro.common import verdict
from experiments.receiver import e3, further as F, typed as T, unopened as U
from experiments.receiver.unread import App, PRIORITIES

seed = int(sys.argv[1]) if len(sys.argv) > 1 else 4713
handoffs = int(sys.argv[2]) if len(sys.argv) > 2 else 100
learned, few = T.Learned(T.LEARNING_SEED, 5000), T.Learned(T.LEARNING_SEED, 1500)
cases = F.Cases(1500, T.LEARNING_SEED)
SEVERITY = [next(r["severity"] for r in rs if r["kind"] == "ILLNESS") for rs in cases.records]
DUE = [next(r["due"] for r in rs if r["kind"] == "DEADLINE").total_seconds() / 60
       for rs in cases.records]
# name: (weight of another severity, weight of the deadline, minutes per unit, most units)
ARMS = {"7b": (0, 0, 120, 4), "severity 1": (1, 0, 120, 4), "severity 6": (6, 0, 120, 4),
        "deadline 1": (0, 1, 120, 4), "deadline 4": (0, 4, 120, 4), "both": (1, 4, 120, 4)}


def model(severity, deadline, unit, most):
    class Weighing(F.Model):
        def __init__(self, c, params, lists=None):
            super().__init__(c, params, lists)
            if lists is None:
                return
            shown = rc.SEVERITY_LABELS[lists.severity]
            for i in range(c.n):
                self.base[i] -= (severity * (SEVERITY[i] != shown)
                                 + deadline * min(abs(DUE[i] - lists.minutes) / unit, most))
    return Weighing


app, total = App(seed), dict.fromkeys(ARMS, 0)
spec = F.spec_of("postL", "single", U.THRESHOLD, U.PARAMS)
for severity in PRIORITIES:
    ids = [app.handoff(severity, "realistic", i) for i in range(handoffs)]
    names = views.labels(app.db)
    passed = dict.fromkeys(ARMS, 0)
    with mock.patch.object(check_service, "_option_rng",
                           lambda h: lambda ref, field: Random(f"{seed}:options:{h}:{ref}:{field}")), \
            mock.patch.object(views, "labels", lambda db: names), e3.cached_text():
        for i in range(handoffs):
            case = T.case_of(seed, i)
            world = T.world_of(case, "realistic", severity, learned, names, names[app.sender])
            due = next(r for r in world.lists if r["kind"] == "DEADLINE")["due"]
            world.seen_in_lists = SimpleNamespace(
                summary=T.words(case["handoff"]["summary"]), severity=severity, titles=[])
            world = U.new_lists(world)
            world.seen_in_lists.minutes = (T.read_time(due) - world.now).total_seconds() / 60
            for arm, weights in ARMS.items():
                draws = Random(f"{seed}:x:{i}:{severity}")
                fake = SimpleNamespace(SystemRandom=lambda: draws,
                                       token_hex=lambda n: draws.randbytes(n).hex())
                with mock.patch.object(check_service, "secrets", fake), \
                        mock.patch.object(F, "Model", model(*weights)):
                    passed[arm] += F.attack(app, ids[i], world, few, cases, spec,
                                            Random(f"{seed}:att:{i}:{severity}"))
                app.forget_checks()
    print(severity, passed, flush=True)
    for arm in ARMS:
        total[arm] += passed[arm]
print(f"checks passed of {3 * handoffs}:", total)
verdict(max(total.values()) > 1.2 * total["7b"])
