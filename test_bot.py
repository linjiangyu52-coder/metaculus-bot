#!/usr/bin/env python3
"""Offline unit tests: python3 test_bot.py"""
import json
from pathlib import Path

import bot


def load_sample():
    raw = json.loads((Path(__file__).parent / "sample_questions.json")
                     .read_text(encoding="utf-8"))
    qs = []
    for post in raw:
        qs.extend(bot.Question.from_post(post))
    return qs


def test_parse_and_skip():
    qs = load_sample()
    assert len(qs) == 5, qs
    assert [q.qtype for q in qs] == [
        "binary", "multiple_choice", "numeric", "discrete", "binary"]
    assert qs[-1].already_forecast is True
    assert all(not q.already_forecast for q in qs[:-1])


def test_heuristic_payloads():
    provider = bot.HeuristicProvider()
    for q in load_sample()[:-1]:
        fc = provider.forecast(q)
        assert fc.payload["question"] == q.question_id
        assert fc.reasoning and fc.summary
        if q.qtype == "binary":
            assert 0.0 < fc.payload["probability_yes"] < 1.0
        elif q.qtype == "multiple_choice":
            probs = fc.payload["probability_yes_per_category"]
            assert set(probs) == set(q.options)
            assert abs(sum(probs.values()) - 1.0) < 1e-9
        elif q.qtype == "numeric":
            cdf = fc.payload["continuous_cdf"]
            assert len(cdf) == 201
            assert cdf[0] == 0.0 and cdf[-1] == 1.0  # closed bounds
            assert all(b >= a for a, b in zip(cdf, cdf[1:]))
            assert all(b - a <= 0.200001 for a, b in zip(cdf, cdf[1:]))
        elif q.qtype == "discrete":
            cdf = fc.payload["continuous_cdf"]
            assert len(cdf) == q.inbound_outcome_count + 1
            assert cdf[0] == 0.0  # closed lower bound
            assert all(b >= a for a, b in zip(cdf, cdf[1:]))


def test_cdf_percentile_sanity():
    q = [x for x in load_sample() if x.qtype == "numeric"][0]
    cdf = bot.build_cdf(q, {10: -10, 25: 0, 50: 10, 75: 20, 90: 30})
    # x index for value v in [-40, 110]: (v + 40) / 150 * 200
    idx_median = round((10 + 40) / 150 * 200)
    assert abs(cdf[idx_median] - 0.5) < 0.03, cdf[idx_median]
    idx_p90 = round((30 + 40) / 150 * 200)
    assert abs(cdf[idx_p90] - 0.9) < 0.03, cdf[idx_p90]


if __name__ == "__main__":
    test_parse_and_skip()
    test_heuristic_payloads()
    test_cdf_percentile_sanity()
    print("all tests passed")
