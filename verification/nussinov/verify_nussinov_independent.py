
"""
Verification of the Nussinov golden model using some examples worked out by hand and
a brute force checker.
"""

import itertools
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sw"))
from golden import nussinov

COMPLEMENTARY = {
    frozenset(("A", "U")),
    frozenset(("G", "C")),
    frozenset(("G", "U")),
}


def brute_force_score(sequence, min_loop):
    n = len(sequence)

    candidate_pairs = [
        (i, j)
        for i in range(n)
        for j in range(i + 1, n)
        if j - i > min_loop
        and frozenset((sequence[i], sequence[j])) in COMPLEMENTARY
    ]

    best = 0

    def search(index, selected, occupied):
        nonlocal best

        if index == len(candidate_pairs):
            best = max(best, len(selected))
            return

        i, j = candidate_pairs[index]

        search(index + 1, selected, occupied)

        if i in occupied or j in occupied:
            return

        for a, b in selected:
            if (a < i < b < j) or (i < a < j < b):
                return

        search(
            index + 1,
            selected + [(i, j)],
            occupied | {i, j},
        )

    search(0, [], set())
    return best


def check(sequence, min_loop, expected=None):
    table = nussinov(sequence, min_loop)
    actual = table[0][len(sequence) - 1] if sequence else 0

    independent = brute_force_score(sequence, min_loop)

    if expected is not None:
        assert independent == expected, (
            f"Incorrect hand example: {sequence}, L={min_loop}: "
            f"expected {expected}, brute force returned {independent}"
        )

    assert actual == independent, (
        f"Mismatch: {sequence}, L={min_loop}: "
        f"golden={actual}, brute_force={independent}"
    )

    for i in range(len(sequence)):
        for j in range(i, len(sequence)):
            sub = sequence[i:j + 1]
            expected_cell = brute_force_score(sub, min_loop)
            assert table[i][j] == expected_cell, (
                f"Table mismatch: {sequence}, L={min_loop}, "
                f"cell=({i},{j}), golden={table[i][j]}, "
                f"brute_force={expected_cell}"
            )


def main():
    examples = [
        ("AUGC", 0, 2),
        ("AGUC", 0, 1),
        ("AUGC", 1, 0),
        ("AAAA", 0, 0),
        ("AUAU", 0, 2),
        ("AUAU", 1, 1),
    ]

    for sequence, loop, answer in examples:
        check(sequence, loop, answer)

    print(f"Hand verified examples passed: {len(examples)}")

    exhaustive_count = 0
    for n in range(1, 6):
        for bases in itertools.product("ACGU", repeat=n):
            sequence = "".join(bases)
            for loop in (0, 1, 2):
                check(sequence, loop)
                exhaustive_count += 1

    print(f"Exhaustive short sequence cases passed: {exhaustive_count}")

    # Longer deterministic random cases.
    rng = random.Random(570)
    for _ in range(200):
        n = rng.randint(6, 8)
        sequence = "".join(rng.choices("ACGU", k=n))
        loop = rng.randint(0, 3)
        check(sequence, loop)

    print("Randomized longer cases passed: 200")
    print("ALL NUSSINOV CHECKS PASSED")


if __name__ == "__main__":
    main()
