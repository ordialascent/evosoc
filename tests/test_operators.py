"""The fast edge recombination must give exactly the outputs of the original one."""

import numpy as np

from evosoc.operators import edge_crossover


def edge_crossover_reference(rng, mother, father):
    """Edge recombination as first written for Round 0 (sets). Kept as the test oracle."""
    n = len(mother)
    links = [set() for _ in range(n)]
    for parent in (mother, father):
        nxt, prv = np.roll(parent, -1), np.roll(parent, 1)
        for c, a, b in zip(parent.tolist(), nxt.tolist(), prv.tolist()):
            links[c].update((a, b))
    child = np.empty(n, dtype=mother.dtype)
    visited = np.zeros(n, dtype=bool)
    current = int(mother[0])
    for k in range(n):
        child[k] = current
        visited[current] = True
        for c in links[current]:
            links[c].discard(current)
        if k == n - 1:
            break
        options = sorted(links[current])
        if options:
            fewest = min(len(links[c]) for c in options)
            options = [c for c in options if len(links[c]) == fewest]
        else:
            options = np.flatnonzero(~visited).tolist()
        current = options[int(rng.integers(len(options)))]
    return child


def test_edge_crossover_matches_reference():
    source = np.random.default_rng(78)
    for trial in range(600):
        n = int(source.choice([3, 4, 5, 8, 13, 50, 100, 200]))
        mother = source.permutation(n)
        kind = trial % 4
        if kind == 0:
            father = source.permutation(n)
        elif kind == 1:
            father = mother.copy()  # clone pairing
        elif kind == 2:
            father = mother.copy()  # near clone: one reversed stretch
            i, j = sorted(source.choice(n, 2, replace=False))
            father[i:j + 1] = father[i:j + 1][::-1]
        else:
            father = mother[::-1].copy()  # same links, other direction
        seed = int(source.integers(2**32))
        a, b = np.random.default_rng(seed), np.random.default_rng(seed)
        fast, slow = edge_crossover(a, mother, father), edge_crossover_reference(b, mother, father)
        assert fast.dtype == slow.dtype
        assert (fast == slow).all(), (trial, n)
        # The generator is left in the same state, so everything after matches too.
        assert a.integers(2**62) == b.integers(2**62)


# --- Batch tools (the nation toolbox) -------------------------------------------

from evosoc.operators import edge_crossover_many, inversion_mutation_many  # noqa: E402


def follows_edge_recombination(child, mother, father) -> bool:
    """Each step of `child` is a move edge recombination allows (any tie, any jump)."""
    n = len(mother)
    links = [set() for _ in range(n)]
    for parent in (mother, father):
        for c, a, b in zip(parent.tolist(), np.roll(parent, -1).tolist(), np.roll(parent, 1).tolist()):
            links[c].update((a, b))
    if child[0] != mother[0]:
        return False
    visited = set()
    for k in range(n - 1):
        current, nxt = int(child[k]), int(child[k + 1])
        visited.add(current)
        for c in links[current]:
            links[c].discard(current)
        options = sorted(links[current])
        if options:
            fewest = min(len(links[c]) for c in options)
            allowed = {c for c in options if len(links[c]) == fewest}
        else:
            allowed = set(range(n)) - visited
        if nxt not in allowed:
            return False
    return True


def test_batch_edge_recombination_follows_the_rule():
    rng = np.random.default_rng(4)
    for n in (5, 12, 60):
        mothers = np.array([rng.permutation(n) for _ in range(300)])
        fathers = np.array([rng.permutation(n) for _ in range(300)])
        fathers[:20] = mothers[:20]  # identical parents
        children = edge_crossover_many(np.random.default_rng(9), mothers, fathers)
        again = edge_crossover_many(np.random.default_rng(9), mothers, fathers)
        assert (children == again).all()
        assert (np.sort(children, axis=1) == np.arange(n)).all()
        assert all(follows_edge_recombination(c, m, f) for c, m, f in zip(children, mothers, fathers))
        for c, m in zip(children[:20], mothers[:20]):  # same links as both parents
            assert set(map(frozenset, zip(c.tolist(), np.roll(c, -1).tolist()))) == \
                set(map(frozenset, zip(m.tolist(), np.roll(m, -1).tolist())))


def test_batch_edge_recombination_breaks_ties_evenly():
    # Mother 0-1-2-3-4-5, father the same: from city 0 the child may go to 1 or 5.
    mother = np.arange(6)
    pairs = np.tile(mother, (4000, 1))
    second = edge_crossover_many(np.random.default_rng(1), pairs, pairs)[:, 1]
    assert set(second.tolist()) == {1, 5}
    assert abs((second == 1).mean() - 0.5) < 0.03


def test_batch_reversal_reverses_one_stretch():
    rng = np.random.default_rng(2)
    tours = np.array([rng.permutation(15) for _ in range(500)])
    out = inversion_mutation_many(np.random.default_rng(3), tours)
    for t, o in zip(tours, out):
        diff = np.flatnonzero(t != o)
        assert len(diff) >= 2
        i, j = diff[0], diff[-1]
        assert (o[i : j + 1] == t[i : j + 1][::-1]).all()
