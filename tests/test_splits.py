from pathlib import Path

import numpy as np

SPLITS = Path(__file__).resolve().parents[1] / "data" / "splits"


def load():
    s = np.load(SPLITS / "split_indices.npz")
    return s["train"], s["val"], s["test"], int(s["n_rows"])


def test_no_overlap():
    tr, va, te, _ = load()
    assert not set(tr) & set(va)
    assert not set(tr) & set(te)
    assert not set(va) & set(te)


def test_full_coverage():
    tr, va, te, n = load()
    assert len(tr) + len(va) + len(te) == n
    assert len(np.unique(np.concatenate([tr, va, te]))) == n


def test_stratification():
    tr, va, te, n = load()
    y = np.load(SPLITS / "y_detailed.npy")
    assert len(y) == n
    for c in np.unique(y):
        total = (y == c).sum()
        assert abs((y[tr] == c).sum() / total - 0.8) < 0.02
        assert abs((y[va] == c).sum() / total - 0.1) < 0.02
        assert abs((y[te] == c).sum() / total - 0.1) < 0.02