#!/usr/bin/env python3
"""Metaculus FutureEval / MiniBench forecasting bot skeleton.

Design constraints (see README.md):
- Standard library only, no pip installs needed.
- DRY-RUN by default: nothing is submitted unless --live is passed.
- No paid API is ever called unless BOTH --allow-llm is passed AND an
  OPENROUTER_API_KEY is present in the environment. The intended key is the
  donated-credits key from Metaculus (apply via the participation form),
  never a personal paid key unless the owner explicitly decides otherwise.
- One forecast per question, private reasoning comment on every forecast,
  no human in the loop: the bot forecasts autonomously via the API.
- Secrets come only from environment variables / GitHub Actions secrets.
  They are never logged.

Tournaments (project slugs):
  minibench             -> current MiniBench round (always this slug)
  fall-futureeval-2026  -> Fall 2026 main season (ends 2027-01-06)
  bot-testing-area      -> unscored practice questions (use this first!)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

API_BASE = "https://www.metaculus.com/api"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
HERE = Path(__file__).resolve().parent
STATE_PATH = HERE / "state.json"
LOG_PATH = HERE / "logs" / "forecasts.jsonl"

TOURNAMENTS = {
    "minibench": "minibench",
    "fall": "fall-futureeval-2026",
    "test": "bot-testing-area",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def log_event(event: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": now_iso(), **event}, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------
# Question model
# --------------------------------------------------------------------------
@dataclass
class Question:
    post_id: int
    question_id: int
    title: str
    qtype: str  # binary | multiple_choice | numeric | discrete | date
    description: str = ""
    resolution_criteria: str = ""
    fine_print: str = ""
    options: list = field(default_factory=list)
    scaling: dict = field(default_factory=dict)
    open_lower_bound: bool = False
    open_upper_bound: bool = False
    inbound_outcome_count: int | None = None
    unit: str | None = None
    close_time: str | None = None
    already_forecast: bool = False

    @classmethod
    def from_post(cls, post: dict) -> list["Question"]:
        """A post wraps one question, a group, or a conditional pair."""
        out: list[Question] = []
        candidates = []
        if isinstance(post.get("question"), dict):
            candidates.append(post["question"])
        group = post.get("group_of_questions") or {}
        candidates.extend(group.get("questions") or [])
        # Conditional questions are not used in FutureEval; skip them.
        for q in candidates:
            if not q or q.get("type") not in (
                "binary", "multiple_choice", "numeric", "discrete", "date",
            ):
                continue
            if q.get("status") not in (None, "open"):
                continue
            my = q.get("my_forecasts") or {}
            out.append(cls(
                post_id=post["id"],
                question_id=q["id"],
                title=q.get("title") or post.get("title") or "",
                qtype=q["type"],
                description=q.get("description") or post.get("description") or "",
                resolution_criteria=(
                    q.get("resolution_criteria")
                    or post.get("resolution_criteria") or ""
                ),
                fine_print=q.get("fine_print") or post.get("fine_print") or "",
                options=q.get("options") or [],
                scaling=q.get("scaling") or {},
                open_lower_bound=bool(q.get("open_lower_bound")),
                open_upper_bound=bool(q.get("open_upper_bound")),
                inbound_outcome_count=q.get("inbound_outcome_count"),
                unit=q.get("unit"),
                close_time=q.get("scheduled_close_time"),
                already_forecast=bool(my.get("latest")),
            ))
        return out


# --------------------------------------------------------------------------
# Forecast providers
# --------------------------------------------------------------------------
@dataclass
class Forecast:
    payload: dict          # ready to POST to /api/questions/forecast/
    reasoning: str         # private comment text
    summary: str           # one-line human summary


class HeuristicProvider:
    """No-LLM placeholder. Only for dry-run / pipeline testing.

    It has NO forecasting skill (binary = 50%, MC = uniform, numeric =
    middle of the range). Live submission with this provider is blocked
    unless --allow-heuristic-live is passed explicitly.
    """
    name = "heuristic-placeholder"

    def forecast(self, q: Question) -> Forecast:
        if q.qtype == "binary":
            p = 0.5
            return Forecast(
                {"question": q.question_id, "probability_yes": p},
                "Placeholder heuristic forecast (50%). No LLM was used; "
                "this run only verifies the submission pipeline.",
                f"binary p={p:.2f}",
            )
        if q.qtype == "multiple_choice":
            opts = q.options or ["Yes", "No"]
            probs = {o: 1.0 / len(opts) for o in opts}
            return Forecast(
                {"question": q.question_id,
                 "probability_yes_per_category": probs},
                "Placeholder heuristic forecast (uniform). No LLM was used.",
                f"mc uniform over {len(opts)} options",
            )
        lo = float(q.scaling.get("range_min", 0))
        hi = float(q.scaling.get("range_max", 100))
        mid, span = (lo + hi) / 2, (hi - lo)
        pct = {10: mid - 0.3 * span, 25: mid - 0.15 * span, 50: mid,
               75: mid + 0.15 * span, 90: mid + 0.3 * span}
        cdf = build_cdf(q, pct)
        return Forecast(
            {"question": q.question_id, "continuous_cdf": cdf},
            "Placeholder heuristic forecast (range midpoint). No LLM used.",
            f"numeric median={mid:g}",
        )


PROMPT_TEMPLATE = """You are an autonomous forecasting bot in the Metaculus \
FutureEval tournament. Forecast the question below. Nobody will review or \
adjust your answer; give your honest, calibrated probability.

Method (do this reasoning, then output JSON only):
1. Restate exactly what resolves this question Yes / to a value, and by when.
2. Start from a base rate: how often do similar events happen?
3. List the strongest evidence for and against, with dates. Prefer recent,
   concrete facts over vibes. If you are unsure of a fact, say so and widen
   your uncertainty instead of inventing specifics.
4. Consider the opposite view: what would make this resolve the other way?
5. Avoid extreme probabilities unless the outcome is near-certain; log-score
   punishes overconfidence heavily.

Question title: {title}
Question type: {qtype}
{options_block}Unit: {unit}
Range: {range_block}
Scheduled close: {close_time}

Description:
{description}

Resolution criteria:
{resolution_criteria}

Fine print:
{fine_print}

{research_block}
Respond with ONLY a JSON object, no markdown fences, in exactly this shape:
{output_shape}
The "reasoning" field must be a concise summary (150-300 words) covering
base rate, key evidence both ways, and why you chose this number. It will be
posted as your forecast comment."""


def output_shape(q: Question) -> str:
    if q.qtype == "binary":
        return '{"probability_yes": <float 0.01-0.99>, "reasoning": "<text>"}'
    if q.qtype == "multiple_choice":
        return ('{"probability_yes_per_category": {"<option>": <float>, ...} '
                '(must cover every option and sum to 1.0), '
                '"reasoning": "<text>"}')
    return ('{"percentiles": {"10": <number>, "25": <number>, "50": <number>, '
            '"75": <number>, "90": <number>}, "reasoning": "<text>"} '
            '(percentile values in the question\'s own units; '
            '10th < 25th < 50th < 75th < 90th)')


class OpenRouterProvider:
    """LLM forecaster via OpenRouter (donated Metaculus credits).

    Only constructed when --allow-llm is passed and OPENROUTER_API_KEY is
    set. Samples the model N times and takes the median (per past bot-maker
    advice, a 5-run median with free news research earned MiniBench prizes;
    default here is 3 to conserve credits).
    """
    name = "openrouter-llm"

    def __init__(self, api_key: str, model: str, samples: int,
                 shrink: float, max_calls: int):
        self.api_key = api_key
        self.model = model
        self.samples = max(1, samples)
        self.shrink = shrink
        self.calls_left = max_calls

    def _call(self, prompt: str) -> dict:
        if self.calls_left <= 0:
            raise RuntimeError("LLM call budget exhausted for this run")
        self.calls_left -= 1
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
        }).encode()
        req = urllib.request.Request(
            OPENROUTER_URL, data=body, method="POST",
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode())
        text = data["choices"][0]["message"]["content"].strip()
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):]
        return json.loads(text[text.find("{"):text.rfind("}") + 1])

    def forecast(self, q: Question, research: str = "") -> Forecast:
        prompt = PROMPT_TEMPLATE.format(
            title=q.title, qtype=q.qtype,
            options_block=(f"Options: {q.options}\n" if q.options else ""),
            unit=q.unit or "n/a",
            range_block=(f"{q.scaling.get('range_min')} to "
                         f"{q.scaling.get('range_max')}"
                         if q.scaling else "n/a"),
            close_time=q.close_time or "n/a",
            description=(q.description or "")[:6000],
            resolution_criteria=(q.resolution_criteria or "")[:4000],
            fine_print=(q.fine_print or "")[:2000],
            research_block=(f"Research notes:\n{research}\n" if research else ""),
            output_shape=output_shape(q),
        )
        runs, errors = [], []
        for _ in range(self.samples):
            try:
                runs.append(self._call(prompt))
            except Exception as exc:  # keep going; median of what we have
                errors.append(str(exc))
        if not runs:
            raise RuntimeError(f"all LLM samples failed: {errors}")
        reasoning = "\n\n---\n\n".join(
            f"Sample {i + 1}: {r.get('reasoning', '(no reasoning)')}"
            for i, r in enumerate(runs)
        )
        if errors:
            reasoning += f"\n\n({len(errors)} sample(s) failed and were skipped.)"

        if q.qtype == "binary":
            ps = [float(r["probability_yes"]) for r in runs]
            p = statistics.median(ps)
            p = 0.5 + (p - 0.5) * self.shrink  # calibration shrink
            p = min(0.99, max(0.01, p))
            return Forecast(
                {"question": q.question_id, "probability_yes": round(p, 4)},
                reasoning + f"\n\nFinal: median of {len(ps)} samples "
                            f"{[round(x, 3) for x in ps]}, shrunk x{self.shrink} "
                            f"toward 50% -> {p:.1%}.",
                f"binary p={p:.3f} (n={len(ps)})",
            )
        if q.qtype == "multiple_choice":
            opts = q.options
            med = {}
            for o in opts:
                vals = [float((r.get("probability_yes_per_category") or {})
                              .get(o, 0.0)) for r in runs]
                med[o] = statistics.median(vals)
            total = sum(med.values()) or 1.0
            probs = {o: round(v / total, 6) for o, v in med.items()}
            # fix rounding so the sum is exactly 1.0
            probs[opts[0]] = round(probs[opts[0]] + (1.0 - sum(probs.values())), 6)
            top = max(probs, key=probs.get)
            return Forecast(
                {"question": q.question_id,
                 "probability_yes_per_category": probs},
                reasoning + f"\n\nFinal: per-option median of {len(runs)} "
                            f"samples, renormalized -> {probs}.",
                f"mc top={top} {probs[top]:.1%} (n={len(runs)})",
            )
        # numeric / discrete / date
        pct = {}
        for k in (10, 25, 50, 75, 90):
            vals = [float((r.get("percentiles") or {})[str(k)]) for r in runs
                    if str(k) in (r.get("percentiles") or {})]
            if not vals:
                raise RuntimeError(f"LLM did not return percentile {k}")
            pct[k] = statistics.median(vals)
        cdf = build_cdf(q, pct)
        return Forecast(
            {"question": q.question_id, "continuous_cdf": cdf},
            reasoning + f"\n\nFinal percentiles (median of {len(runs)}): {pct}.",
            f"numeric median={pct[50]:g} (n={len(runs)})",
        )


# --------------------------------------------------------------------------
# CDF construction (201 points; discrete: inbound_outcome_count + 1)
# --------------------------------------------------------------------------
def _to_scaled(value: float, scaling: dict) -> float:
    lo = float(scaling.get("range_min", 0))
    hi = float(scaling.get("range_max", 100))
    zp = scaling.get("zero_point")
    if zp is not None:
        deriv = (hi - zp) / (lo - zp)
        return (math.log((value - lo) * (deriv - 1) + (hi - lo))
                - math.log(hi - lo)) / math.log(deriv)
    return (value - lo) / (hi - lo)


def build_cdf(q: Question, percentiles: dict[int, float]) -> list[float]:
    n = (q.inbound_outcome_count + 1) if (
        q.qtype == "discrete" and q.inbound_outcome_count) else 201
    pts = sorted((_to_scaled(float(v), q.scaling), k / 100.0)
                 for k, v in percentiles.items())
    # anchor tails so interpolation covers [0, 1]
    pts = [(min(pts[0][0], 0.0), 0.001)] + pts + [(max(pts[-1][0], 1.0), 0.999)]
    cdf = []
    for i in range(n):
        x = i / (n - 1)
        y = pts[-1][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= x <= x1:
                y = y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
                break
        cdf.append(min(0.999, max(0.001, y)))
    # enforce monotonicity and a max step (API rejects huge jumps)
    for i in range(1, n):
        cdf[i] = max(cdf[i], cdf[i - 1] + 1e-6)
        if cdf[i] - cdf[i - 1] > 0.2:
            cdf[i] = cdf[i - 1] + 0.2
    # bound rules: closed bound => no mass beyond it
    if not q.open_lower_bound:
        cdf[0] = 0.0
    if not q.open_upper_bound:
        cdf[-1] = 1.0
    for i in range(1, n):  # re-enforce after bound fix
        cdf[i] = max(cdf[i], cdf[i - 1])
    return [round(v, 6) for v in cdf]


# --------------------------------------------------------------------------
# Metaculus API client
# --------------------------------------------------------------------------
class MetaculusClient:
    def __init__(self, token: str):
        self.token = token

    def _request(self, method: str, path: str, params=None, body=None):
        url = API_BASE + path
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}")

    def open_questions(self, tournament_slug: str, limit: int = 100):
        posts, offset = [], 0
        while len(posts) < limit:
            page = self._request("GET", "/posts/", params={
                "tournaments": tournament_slug,
                "statuses": "open",
                "limit": min(100, limit - len(posts)),
                "offset": offset,
                "include_descriptions": "true",
            })
            results = page.get("results", page if isinstance(page, list) else [])
            if not results:
                break
            posts.extend(results)
            offset += len(results)
            if not page.get("next"):
                break
        questions: list[Question] = []
        for post in posts:
            questions.extend(Question.from_post(post))
        return questions

    def submit_forecast(self, payload: dict):
        return self._request("POST", "/questions/forecast/", body=[payload])

    def post_private_comment(self, post_id: int, text: str):
        return self._request("POST", "/comments/create/", body={
            "on_post": post_id,
            "text": text,
            "is_private": True,
            "included_forecast": True,
        })


# --------------------------------------------------------------------------
# State (dedupe: one forecast per question)
# --------------------------------------------------------------------------
def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"forecasted_question_ids": []}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------
# Main run
# --------------------------------------------------------------------------
def run(args) -> int:
    slug = TOURNAMENTS[args.tournament]
    provider_is_llm = False
    if args.allow_llm:
        key = os.environ.get("OPENROUTER_API_KEY", "")
        if not key:
            print("ERROR: --allow-llm set but OPENROUTER_API_KEY is empty. "
                  "Refusing to run (no paid API fallback).", file=sys.stderr)
            return 2
        provider = OpenRouterProvider(
            key, model=args.model, samples=args.samples,
            shrink=args.shrink, max_calls=args.max_llm_calls)
        provider_is_llm = True
    else:
        provider = HeuristicProvider()

    if args.live and not provider_is_llm and not args.allow_heuristic_live:
        print("ERROR: live submission with the placeholder heuristic is "
              "blocked. Use --allow-llm with donated credits, or pass "
              "--allow-heuristic-live only for the bot-testing-area.",
              file=sys.stderr)
        return 2
    if args.live and slug != "bot-testing-area" and not provider_is_llm:
        print("ERROR: heuristic forecasts must never go to a prize "
              "tournament.", file=sys.stderr)
        return 2

    # --- gather questions -------------------------------------------------
    if args.sample:
        raw = json.loads(Path(args.sample).read_text(encoding="utf-8"))
        questions = []
        for post in raw:
            questions.extend(Question.from_post(post))
        source = f"sample file {args.sample}"
    else:
        token = os.environ.get("METACULUS_TOKEN", "")
        if not token:
            print("ERROR: METACULUS_TOKEN is not set. Register a bot account "
                  "first (see README), then provide the token via the "
                  "environment / GitHub Actions secret — never in chat.",
                  file=sys.stderr)
            return 2
        client = MetaculusClient(token)
        questions = client.open_questions(slug, limit=args.max_questions * 2)
        source = f"tournament {slug}"

    state = load_state()
    done = set(state["forecasted_question_ids"])
    todo = [q for q in questions
            if not q.already_forecast and q.question_id not in done]
    todo = todo[:args.max_questions]
    mode = "LIVE" if args.live else "DRY-RUN"
    print(f"[{mode}] {source}: {len(questions)} open question(s), "
          f"{len(todo)} to forecast, provider={provider.name}")

    submitted = 0
    for q in todo:
        try:
            fc = provider.forecast(q)
        except Exception as exc:
            print(f"  ! q{q.question_id} forecast failed: {exc}")
            log_event({"event": "forecast_failed", "question_id": q.question_id,
                       "error": str(exc), "mode": mode})
            continue
        comment = (f"**Forecast: {fc.summary}**\n\n{fc.reasoning}\n\n"
                   f"---\nAutonomous bot forecast (no human in the loop). "
                   f"Provider: {provider.name}.")
        print(f"  - q{q.question_id} [{q.qtype}] {q.title[:70]} -> {fc.summary}")
        if args.live:
            client.submit_forecast(fc.payload)
            client.post_private_comment(q.post_id, comment)
            done.add(q.question_id)
            submitted += 1
            log_event({"event": "submitted", "question_id": q.question_id,
                       "post_id": q.post_id, "summary": fc.summary,
                       "tournament": slug})
            time.sleep(1)  # be gentle with the API
        else:
            log_event({"event": "dry_run", "question_id": q.question_id,
                       "post_id": q.post_id, "summary": fc.summary,
                       "payload_keys": sorted(fc.payload.keys())})
    if args.live:
        state["forecasted_question_ids"] = sorted(done)
        save_state(state)
    print(f"[{mode}] done. submitted={submitted} "
          f"(dry-run submits nothing)" if not args.live else
          f"[LIVE] done. submitted={submitted}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tournament", choices=sorted(TOURNAMENTS),
                    default="minibench",
                    help="minibench | fall | test (default: minibench)")
    ap.add_argument("--live", action="store_true",
                    help="actually submit (default is dry-run)")
    ap.add_argument("--allow-llm", action="store_true",
                    help="allow calling OpenRouter with OPENROUTER_API_KEY "
                         "(intended: donated Metaculus credits)")
    ap.add_argument("--allow-heuristic-live", action="store_true",
                    help="allow placeholder forecasts live (testing area only)")
    ap.add_argument("--model", default=os.environ.get(
        "FORECAST_MODEL", "openai/gpt-5.2"),
        help="OpenRouter model id (donated credits cover OpenAI/Anthropic/"
             "Google only)")
    ap.add_argument("--samples", type=int, default=3,
                    help="LLM samples per question, median taken")
    ap.add_argument("--shrink", type=float, default=0.9,
                    help="binary calibration shrink toward 50%%")
    ap.add_argument("--max-questions", type=int, default=20)
    ap.add_argument("--max-llm-calls", type=int, default=90,
                    help="hard cap on LLM calls per run (credit guard)")
    ap.add_argument("--sample", default=None,
                    help="path to a JSON file of mock posts (offline dry-run)")
    return run(ap.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
