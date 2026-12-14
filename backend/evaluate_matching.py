"""Evaluation study for report Section 5.6: Hungarian vs greedy, weight sensitivity, runtime.
Run from the backend folder: python evaluate_matching.py"""

import argparse
import json
import math
import random
import statistics
import time
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from app.core.enums import BloodType, Urgency
from app.matching.cost import CostWeights, build_cost_matrix, pair_cost
from app.matching.distance import haversine_km
from app.matching.hungarian import solve_assignment
from app.matching.types import DonorSpec, PatientSpec

TODAY = date(2026, 12, 1)
SEEDS = range(1, 21)
BEIRUT = (33.8938, 35.5018)

# Approximate blood-type mix used for donors and patients (assumption, not data).
TYPE_MIX = {
    BloodType.O_POS: 0.38, BloodType.A_POS: 0.32, BloodType.B_POS: 0.11,
    BloodType.AB_POS: 0.04, BloodType.O_NEG: 0.06, BloodType.A_NEG: 0.05,
    BloodType.B_NEG: 0.03, BloodType.AB_NEG: 0.01,
}
URGENCY_MIX = {Urgency.CRITICAL: 0.2, Urgency.URGENT: 0.4, Urgency.ROUTINE: 0.4}
URGENCY_ORDER = {Urgency.CRITICAL: 0, Urgency.URGENT: 1, Urgency.ROUTINE: 2}


@dataclass(frozen=True)
class Scenario:
    name: str
    donors: int
    requests: int
    o_neg_donors: int | None = None  # fixed number of O- donors, else drawn from TYPE_MIX
    o_neg_requests: int = 0  # extra O- patients added on top of the random requests


SCENARIOS = [
    Scenario("Balanced", donors=300, requests=25),
    Scenario("Scarce", donors=60, requests=40),
    Scenario("Rare-type scarcity", donors=150, requests=25, o_neg_donors=4, o_neg_requests=3),
]

WEIGHT_SETTINGS = [
    ("0.5, 0.4, 0.1 (default)", CostWeights()),
    ("1.0, 0.0, 0.0 (distance only)", CostWeights(w_distance=1.0, w_type=0.0, w_recency=0.0)),
    ("0.3, 0.6, 0.1 (type first)", CostWeights(w_distance=0.3, w_type=0.6, w_recency=0.1)),
    ("0.4, 0.2, 0.4 (recency heavy)", CostWeights(w_distance=0.4, w_type=0.2, w_recency=0.4)),
    ("0.34, 0.33, 0.33 (equal)", CostWeights(w_distance=0.34, w_type=0.33, w_recency=0.33)),
]


def _pick(rng: random.Random, mix: dict) -> object:
    return rng.choices(list(mix), weights=list(mix.values()))[0]


def _point_near(rng: random.Random, centre: tuple[float, float], radius_km: float) -> tuple[float, float]:
    """Uniform random point in a disc of radius_km around centre."""
    r = radius_km * math.sqrt(rng.random())
    theta = rng.uniform(0, 2 * math.pi)
    lat = centre[0] + (r * math.cos(theta)) / 111.0
    lon = centre[1] + (r * math.sin(theta)) / (111.0 * math.cos(math.radians(centre[0])))
    return lat, lon


def _donor(rng: random.Random, blood_type: BloodType) -> DonorSpec:
    lat, lon = _point_near(rng, BEIRUT, 30)
    last = None if rng.random() < 0.4 else TODAY - timedelta(days=rng.randint(10, 720))
    return DonorSpec(uuid.uuid4(), blood_type, lat, lon, last)


def generate(scenario: Scenario, seed: int) -> tuple[list[PatientSpec], list[DonorSpec]]:
    rng = random.Random(seed)
    hospitals = [_point_near(rng, BEIRUT, 8) for _ in range(5)]
    other_types = {t: w for t, w in TYPE_MIX.items() if t != BloodType.O_NEG}

    donors = []
    if scenario.o_neg_donors is None:
        donors = [_donor(rng, _pick(rng, TYPE_MIX)) for _ in range(scenario.donors)]
    else:
        donors = [_donor(rng, BloodType.O_NEG) for _ in range(scenario.o_neg_donors)]
        donors += [_donor(rng, _pick(rng, other_types)) for _ in range(scenario.donors - scenario.o_neg_donors)]

    def patient(blood_type: BloodType) -> PatientSpec:
        lat, lon = rng.choice(hospitals)
        return PatientSpec(uuid.uuid4(), blood_type, _pick(rng, URGENCY_MIX), rng.randint(1, 3), lat, lon)

    mix = TYPE_MIX if scenario.o_neg_donors is None else other_types
    patients = [patient(_pick(rng, mix)) for _ in range(scenario.requests)]
    patients += [patient(BloodType.O_NEG) for _ in range(scenario.o_neg_requests)]
    rng.shuffle(patients)
    return patients, donors


def hungarian(patients, donors, weights=CostWeights()) -> list[tuple[PatientSpec, DonorSpec]]:
    matrix = build_cost_matrix(patients, donors, weights=weights, today=TODAY)
    pairs = solve_assignment(matrix.matrix)
    return [(matrix.row_patients[r], donors[c]) for r, c in pairs if c < matrix.dummy_start]


def greedy(patients, donors, weights=CostWeights()) -> list[tuple[PatientSpec, DonorSpec]]:
    """Urgency order; each unit takes the nearest feasible donor not yet used."""
    used, result = set(), []
    for p in sorted(patients, key=lambda p: URGENCY_ORDER[p.urgency]):
        for _ in range(p.units_needed):
            feasible = [
                d for d in donors
                if d.donor_id not in used and math.isfinite(pair_cost(p, d, weights, TODAY))
            ]
            if not feasible:
                break
            best = min(feasible, key=lambda d: haversine_km(p.hospital_lat, p.hospital_lon, d.lat, d.lon))
            used.add(best.donor_id)
            result.append((p, best))
    return result


def metrics(patients, matched, weights=CostWeights()) -> dict:
    o_neg_units = sum(p.units_needed for p in patients if p.blood_type == BloodType.O_NEG)
    o_neg_matched = sum(1 for p, _ in matched if p.blood_type == BloodType.O_NEG)
    costs = [pair_cost(p, d, weights, TODAY) for p, d in matched]
    default_costs = [pair_cost(p, d, CostWeights(), TODAY) for p, d in matched]
    days = [(TODAY - d.last_donation).days for _, d in matched if d.last_donation is not None]
    return {
        "units_total": sum(p.units_needed for p in patients),
        "units_matched": len(matched),
        "critical_total": sum(p.units_needed for p in patients if p.urgency == Urgency.CRITICAL),
        "critical_matched": sum(1 for p, _ in matched if p.urgency == Urgency.CRITICAL),
        "mean_cost": statistics.mean(costs) if costs else 0.0,
        "mean_default_cost": statistics.mean(default_costs) if default_costs else 0.0,
        "o_neg_on_others": sum(
            1 for p, d in matched if d.blood_type == BloodType.O_NEG and p.blood_type != BloodType.O_NEG
        ),
        "o_neg_unmatched": o_neg_units - o_neg_matched,
        "mean_distance_km": statistics.mean(
            haversine_km(p.hospital_lat, p.hospital_lon, d.lat, d.lon) for p, d in matched
        ) if matched else 0.0,
        "mean_days_since_donation": statistics.mean(days) if days else 0.0,
    }


def average(rows: list[dict]) -> dict:
    return {k: statistics.mean(r[k] for r in rows) for k in rows[0]}


def compare() -> dict:
    out = {}
    for sc in SCENARIOS:
        runs = {"Greedy": [], "Hungarian": []}
        for seed in SEEDS:
            patients, donors = generate(sc, seed)
            runs["Greedy"].append(metrics(patients, greedy(patients, donors)))
            runs["Hungarian"].append(metrics(patients, hungarian(patients, donors)))
        out[sc.name] = {m: average(r) for m, r in runs.items()}
    return out


def sensitivity() -> dict:
    sc = next(s for s in SCENARIOS if s.name == "Rare-type scarcity")
    out = {}
    for label, w in WEIGHT_SETTINGS:
        rows = []
        for seed in SEEDS:
            patients, donors = generate(sc, seed)
            rows.append(metrics(patients, hungarian(patients, donors, w), w))
        out[label] = average(rows)
    return out


def benchmark(sizes=range(50, 451, 50), repeats=3) -> dict:
    rng = random.Random(0)
    times = {}
    for n in sizes:
        samples = []
        for _ in range(repeats):
            m = [[rng.random() for _ in range(n)] for _ in range(n)]
            start = time.perf_counter()
            solve_assignment(m)
            samples.append(time.perf_counter() - start)
        times[n] = statistics.median(samples)
    # Least-squares fit of t = a * n^3.
    a = sum(t * n**3 for n, t in times.items()) / sum(n**6 for n in times)
    mean_t = statistics.mean(times.values())
    ss_res = sum((t - a * n**3) ** 2 for n, t in times.items())
    ss_tot = sum((t - mean_t) ** 2 for t in times.values())
    return {"times": times, "a": a, "r2": 1 - ss_res / ss_tot, "t300_predicted": a * 300**3}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="evaluation_results.json")
    args = parser.parse_args()
    results = {"comparison": compare(), "sensitivity": sensitivity(), "benchmark": benchmark()}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    main()
