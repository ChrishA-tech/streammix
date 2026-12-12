"""Weekly gross paid starts, conditional on observed spend."""
import csv
from datetime import date, timedelta
from pathlib import Path
import numpy as np

FIELDS = "week,search,social,audio,starts,opening,cancels".split(",")


def carry(spend, decay):
    stock = np.zeros_like(spend, dtype=float)
    for i, row in enumerate(spend):
        stock[i] = row + (stock[i-1] * decay if i else 0)
    return stock


def demo():
    rng = np.random.default_rng(42)
    spend = rng.integers(100, 5000, (156, 3))
    effect = np.log1p(carry(spend, .35) / 2000) @ [110, 65, 40]
    opening = 8000
    for i, media in enumerate(effect):
        starts = round(140 + i*.4 + 30*np.sin(i*np.pi/26) + media + rng.normal(0, 15))
        cancels = rng.binomial(opening, .012)
        yield [date(2023, 1, 2) + timedelta(weeks=i), *spend[i], starts, opening, cancels]
        opening += starts - cancels


def read(path):
    with open(path, newline="") as file:
        rows = csv.reader(file)
        if next(rows, None) != FIELDS:
            raise ValueError("Expected " + ",".join(FIELDS))
        return [[date.fromisoformat(d), *map(float, values)] for d, *values in rows]


def fit(rows):
    if len(rows) < 104:
        raise ValueError("Need 104+ weeks")
    for i, (day, *values) in enumerate(rows):
        if day.weekday() or (i and day - rows[i-1][0] != timedelta(days=7)):
            raise ValueError(f"Missing or unordered Monday at {day}")
        if len(values) != 6 or not all(np.isfinite(v) and 0 <= v <= 1e12 for v in values):
            raise ValueError(f"Invalid amount at {day}")
        starts, opening, cancels = values[-3:]
        if any(v != int(v) for v in values[-3:]) or cancels > opening:
            raise ValueError(f"Invalid subscriber count at {day}")
        if i and opening != rows[i-1][5] + rows[i-1][4] - rows[i-1][6]:
            raise ValueError(f"Balance mismatch at {day}")
    data = np.array([r[1:] for r in rows], float)
    y = data[:, 3]
    t = np.arange(len(y)) / 52
    base = np.column_stack([np.ones(len(t)), t, np.sin(2*np.pi*t), np.cos(2*np.pi*t)])
    train = len(y) - 13
    candidates = []
    for decay in (0, .3, .6, .8):
        stock = carry(data[:, :3], decay)
        scale = stock[:train-39].mean(axis=0)
        if min(scale) <= 0:
            raise ValueError("No historical spend for a channel")
        x = np.column_stack([base, np.log1p(stock / scale)])
        for ridge in (.01, .1, 1):
            def solve(n):
                penalty = np.diag([0]*4 + [ridge]*3)
                return np.linalg.solve(x[:n].T @ x[:n] + penalty, x[:n].T @ y[:n])
            loss = np.mean([np.abs(x[n:n+13] @ solve(n) - y[n:n+13]).mean()
                            for n in range(train-39, train, 13)])
            candidates.append((loss, decay, ridge, x, solve(train)))
    _, decay, ridge, x, coef = min(candidates, key=lambda item: item[0])
    if np.linalg.matrix_rank(x[:train]) < 7:
        raise ValueError("Unidentifiable channel effects")
    pred = x[train:] @ coef
    err = pred - y[train:]
    baseline = base[train:] @ np.linalg.lstsq(base[:train], y[:train], rcond=None)[0]
    metrics = dict(decay=decay, ridge=ridge, mae=abs(err).mean(),
                   baseline_mae=abs(baseline-y[train:]).mean(),
                   rmse=np.sqrt(np.mean(err**2)), bias=err.mean(),
                   worst_week=str(rows[train+abs(err).argmax()][0]),
                   worst_error=err[abs(err).argmax()],
                   condition_number=np.linalg.cond(x[:train]))
    output = []
    for r, p, e, features in zip(rows[train:], pred, err, x[train:]):
        output.append([*r, r[5]+r[4]-r[6], p, e, *(features[-3:]*coef[-3:])])
    return metrics, output


HEADER = FIELDS + "closing predicted residual search_effect social_effect audio_effect".split()

if __name__ == "__main__":
    import json
    import sys
    source = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    if len(sys.argv) > 2:
        raise SystemExit("Usage: python model.py [weekly.csv]")
    metrics, output = fit(read(source) if source else list(demo()))
    folder = Path("private" if source else "reports")
    folder.mkdir(exist_ok=True)
    summary = json.dumps(metrics, indent=2, allow_nan=False)
    with (folder / "holdout.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(output)
    (folder / "metrics.json").write_text(summary + "\n")
    print(summary)
