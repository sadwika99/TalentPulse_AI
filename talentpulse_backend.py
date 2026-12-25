"""TalentPulse AI backend services.

This module separates dataset processing, market analytics, AI calls, live search,
and persistent evidence storage from the Streamlit presentation layer.
It deliberately keeps historical (2023) and Firecrawl-collected current evidence
separate so that their numbers are never presented as directly comparable.
"""
from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
import re
import sqlite3
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

import pandas as pd
import requests

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
FIRECRAWL_SEARCH_URL = "https://api.firecrawl.dev/v2/search"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


@dataclass
class DatasetBundle:
    historical_trends: pd.DataFrame
    current_skill_snapshot: pd.DataFrame
    current_postings: pd.DataFrame
    historical_jobs: pd.DataFrame
    saved_live_jobs: pd.DataFrame


def _read_csv(path: Path, required: Optional[Iterable[str]] = None) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=list(required or []))
    frame = pd.read_csv(path)
    for col in required or []:
        if col not in frame.columns:
            frame[col] = pd.NA
    return frame


def _split_skill_text(raw: str) -> list[str]:
    """Split delimited skills without breaking commas inside parentheses.

    Example: ``Visualization Tools (Looker, PLX, etc.)`` remains one skill,
    while ``SQL; Excel`` and ``SQL, Excel`` become two skills.
    """
    items: list[str] = []
    buffer: list[str] = []
    paren_depth = 0
    for char in raw:
        if char in "([{":
            paren_depth += 1
            buffer.append(char)
        elif char in ")]}":
            paren_depth = max(0, paren_depth - 1)
            buffer.append(char)
        elif char in ";|\n\r" or (char == "," and paren_depth == 0):
            item = "".join(buffer).strip()
            if item:
                items.append(item)
            buffer = []
        else:
            buffer.append(char)
    tail = "".join(buffer).strip()
    if tail:
        items.append(tail)
    return items


def parse_skills(value: Any) -> list[str]:
    """Parse list-like skills safely and preserve punctuation inside skill names."""
    if isinstance(value, (list, tuple, set)):
        items = list(value)
    elif value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    else:
        raw = str(value).strip()
        if not raw:
            return []
        try:
            parsed = ast.literal_eval(raw)
            items = list(parsed) if isinstance(parsed, (list, tuple, set)) else [parsed]
        except (ValueError, SyntaxError):
            items = _split_skill_text(raw)
    normalized = {}
    for item in items:
        skill = re.sub(r"\s+", " ", str(item)).strip().strip("'\"[]")
        skill = unicodedata.normalize("NFKC", skill).replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-")
        if skill and skill.lower() not in {"nan", "none", "null", "n/a", "not specified"}:
            normalized.setdefault(skill.casefold(), skill)
    return sorted(normalized.values(), key=str.casefold)


def _stable_job_id(row: pd.Series) -> str:
    candidates = [
        row.get("source_url"), row.get("job_title"), row.get("company_name"),
        row.get("company"), row.get("job_location"), row.get("job_posted_date"),
    ]
    payload = "|".join("" if pd.isna(v) else str(v).strip() for v in candidates)
    return hashlib.sha1(payload.encode("utf-8", errors="ignore")).hexdigest()


def load_datasets(project_dir: str | Path) -> DatasetBundle:
    """Load the user's exported project datasets without requiring every file."""
    root = Path(project_dir)
    data = root / "data"
    candidates = [data, root]

    def find(name: str) -> Path:
        for folder in candidates:
            path = folder / name
            if path.exists():
                return path
        return data / name

    historical = _read_csv(find("historical_skill_trends.csv"))
    current = _read_csv(find("current_skill_demand.csv"))
    postings = _read_csv(find("current_job_postings.csv"))
    jobs = _read_csv(find("jobs_cleaned.csv"))
    saved = _read_csv(find("live_scraped_jobs.csv"))

    for frame, cols in [
        (historical, ["early_demand", "late_demand", "change_pp"]),
        (current, ["job_count", "demand_percent"]),
        (jobs, ["salary_year_avg", "salary_hour_avg"]),
    ]:
        for col in cols:
            if col in frame.columns:
                frame[col] = pd.to_numeric(frame[col], errors="coerce")

    if "skill" in historical.columns:
        historical["skill"] = historical.skill.fillna("").astype(str).str.strip()
        if "trend" in historical.columns:
            historical["trend"] = historical.trend.fillna("Unknown").astype(str).str.strip().str.title()
    if "skill" in current.columns:
        current["skill"] = current.skill.fillna("").astype(str).str.strip()
    return DatasetBundle(historical, current, postings, jobs, saved)


def normalize_job_frame(frame: pd.DataFrame, source_type: str) -> pd.DataFrame:
    """Map each source's schema into one internal schema while preserving provenance."""
    cols = [
        "job_id", "job_title_short", "job_title", "job_location", "job_country",
        "company_name", "job_posted_date", "observed_at", "job_schedule_type",
        "job_work_from_home", "job_skills", "source_url", "source_type",
    ]
    if frame is None or frame.empty:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(index=frame.index)
    mapping = {
        "job_title_short": ["job_title_short", "role", "job_title"],
        "job_title": ["job_title", "title", "job_title_short"],
        "job_location": ["job_location", "location"],
        "job_country": ["job_country", "country"],
        "company_name": ["company_name", "company"],
        "job_posted_date": ["job_posted_date", "posted_date"],
        "observed_at": ["scraped_at", "snapshot_date", "collected_at"],
        "job_schedule_type": ["job_schedule_type", "job_type"],
        "job_work_from_home": ["job_work_from_home", "remote"],
        "job_skills": ["job_skills", "skills"],
        "source_url": ["source_url", "url", "job_url"],
    }
    for target, options in mapping.items():
        source = next((name for name in options if name in frame.columns), None)
        out[target] = frame[source] if source else ""
    out["job_skills"] = out.job_skills.apply(parse_skills)
    out["source_type"] = source_type
    out["job_id"] = out.apply(_stable_job_id, axis=1)
    for col in cols:
        if col not in out:
            out[col] = ""
    return out[cols].reset_index(drop=True)


def build_evidence_frames(bundle: DatasetBundle) -> dict[str, pd.DataFrame]:
    """Return source-separated normalized frames."""
    historical = normalize_job_frame(bundle.historical_jobs, "historical_2023")
    current = normalize_job_frame(bundle.current_postings, "firecrawl_current_snapshot")
    # current_job_postings.csv does not carry per-posting dates; use the
    # associated current_skill_demand snapshot date as observed_at metadata only.
    # This is not represented as the posting's original publication date.
    if not current.empty and "snapshot_date" in bundle.current_skill_snapshot.columns:
        captured = bundle.current_skill_snapshot["snapshot_date"].dropna().astype(str)
        if not captured.empty:
            current["observed_at"] = current["observed_at"].replace("", captured.max())
    saved = normalize_job_frame(bundle.saved_live_jobs, "saved_live_scrapes")
    live = pd.concat([current, saved], ignore_index=True)
    if not live.empty:
        live = live.drop_duplicates(subset=["job_id"], keep="last").reset_index(drop=True)
    return {"historical": historical, "live": live}


def filter_jobs(
    frame: pd.DataFrame,
    role: str = "All roles",
    country: str = "All countries",
    location_query: str = "",
    keyword: str = "",
    start_date: Any = None,
    end_date: Any = None,
    remote_only: bool = False,
) -> pd.DataFrame:
    """Apply interactive filters to a normalized job frame."""
    if frame is None:
        return pd.DataFrame()
    view = frame.copy()
    if view.empty:
        return view
    if role and role != "All roles":
        col = view.get("job_title_short", pd.Series("", index=view.index)).fillna("").astype(str)
        view = view[col.str.casefold() == str(role).casefold()]
    if country and country != "All countries":
        col = view.get("job_country", pd.Series("", index=view.index)).fillna("").astype(str)
        view = view[col.str.casefold() == str(country).casefold()]
    if location_query:
        query = re.escape(str(location_query).strip())
        loc = view.get("job_location", pd.Series("", index=view.index)).fillna("").astype(str)
        country_col = view.get("job_country", pd.Series("", index=view.index)).fillna("").astype(str)
        view = view[loc.str.contains(query, case=False, na=False) | country_col.str.contains(query, case=False, na=False)]
    if keyword:
        query = re.escape(str(keyword).strip())
        search_cols = [c for c in ["job_title", "job_title_short", "company_name", "job_location", "job_country", "job_skills"] if c in view]
        mask = pd.Series(False, index=view.index)
        for col in search_cols:
            mask |= view[col].astype(str).str.contains(query, case=False, na=False)
        view = view[mask]
    if remote_only and "job_work_from_home" in view:
        remote = view.job_work_from_home.astype(str).str.strip().str.lower().isin({"true", "1", "yes", "remote"})
        view = view[remote]
    if start_date is not None or end_date is not None:
        dates = pd.to_datetime(view.get("job_posted_date", pd.Series(index=view.index, dtype="object")), errors="coerce")
        # Date filtering applies only where a true posting date is known. Unknown dates are excluded
        # only when a date range is explicitly chosen, and this behavior is documented to the UI.
        mask = dates.notna()
        if start_date is not None:
            mask &= dates.dt.date >= pd.Timestamp(start_date).date()
        if end_date is not None:
            mask &= dates.dt.date <= pd.Timestamp(end_date).date()
        view = view[mask]
    return view.reset_index(drop=True)


def skill_demand(frame: pd.DataFrame) -> pd.DataFrame:
    """Count distinct postings mentioning each skill in this exact filtered sample."""
    counts: Counter[str] = Counter()
    display_names: dict[str, str] = {}
    total = 0
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["skill", "job_count", "demand_percent"])
    for skills in frame.get("job_skills", pd.Series(dtype=object)):
        parsed = {unicodedata.normalize("NFKC", x).replace("\u2011", "-").casefold(): x for x in parse_skills(skills)}
        if parsed:
            total += 1
            for key, label in parsed.items():
                display_names.setdefault(key, label)
                counts[key] += 1
    rows = [{"skill": display_names[key], "job_count": int(n), "demand_percent": round(n / total * 100, 2) if total else 0.0}
            for key, n in counts.most_common()]
    return pd.DataFrame(rows, columns=["skill", "job_count", "demand_percent"])


def skill_pairs(frame: pd.DataFrame, top_n: Optional[int] = None) -> pd.DataFrame:
    """Calculate co-occurrence counts and support within the filtered set of postings."""
    from itertools import combinations
    pairs: Counter[tuple[str, str]] = Counter()
    denominator = 0
    for raw in (frame.get("job_skills", pd.Series(dtype=object)) if frame is not None else []):
        normalized = {unicodedata.normalize("NFKC", x).replace("\u2011", "-").casefold(): x for x in parse_skills(raw)}
        skills = sorted(normalized.keys())
        if len(skills) >= 2:
            denominator += 1
            pairs.update(combinations(skills, 2))
    rows = [{"skill_1": a, "skill_2": b, "jobs_together": int(n),
             "support_percent": round(n / denominator * 100, 2) if denominator else 0.0}
            for (a, b), n in pairs.most_common(top_n)]
    return pd.DataFrame(rows, columns=["skill_1", "skill_2", "jobs_together", "support_percent"])


def monthly_skill_trends(frame: pd.DataFrame, selected_skills: Optional[list[str]] = None) -> pd.DataFrame:
    """Calculate month-by-month prevalence without mixing January across different years."""
    records: list[dict[str, Any]] = []
    if frame is None or frame.empty or "job_posted_date" not in frame:
        return pd.DataFrame(columns=["month", "skill", "job_postings", "total_jobs", "demand_percent"])
    work = frame.copy()
    work["_posted"] = pd.to_datetime(work.job_posted_date, errors="coerce")
    work = work[work._posted.notna()].copy()
    if work.empty:
        return pd.DataFrame(columns=["month", "skill", "job_postings", "total_jobs", "demand_percent"])
    wanted = {s.casefold() for s in selected_skills} if selected_skills else None
    work["_month"] = work._posted.dt.to_period("M").astype(str)
    for month, group in work.groupby("_month", sort=True):
        counts = skill_demand(group)
        if wanted is not None:
            counts = counts[counts.skill.str.casefold().isin(wanted)]
        total = len(group)
        for row in counts.to_dict("records"):
            records.append({"month": month, "skill": row["skill"], "job_postings": row["job_count"],
                            "total_jobs": total, "demand_percent": row["demand_percent"]})
    return pd.DataFrame(records, columns=["month", "skill", "job_postings", "total_jobs", "demand_percent"])


def skill_momentum(frame: pd.DataFrame, window_months: int = 3, min_baseline: int = 1,
                   stable_band_pp: float = 1.5) -> pd.DataFrame:
    """Compare first and last N observed months and classify themes using the supplied ±1.5 pp band.

    The threshold matches the provided historical_skill_trends.csv labels:
    Rising > +1.5 percentage points; Declining < -1.5; otherwise Stable.
    """
    empty_cols = ["skill", "early_jobs", "late_jobs", "change_jobs", "early_demand_percent", "late_demand_percent", "change_pp", "trend"]
    if frame is None or frame.empty or "job_posted_date" not in frame:
        return pd.DataFrame(columns=empty_cols)
    work = frame.copy()
    work["_posted"] = pd.to_datetime(work.job_posted_date, errors="coerce")
    work = work[work._posted.notna()].copy()
    if work.empty:
        return pd.DataFrame(columns=empty_cols)
    months = sorted(work._posted.dt.to_period("M").unique())
    if len(months) < 2:
        return pd.DataFrame(columns=empty_cols)
    n = max(1, min(int(window_months), len(months) // 2 or 1))
    early = work[work._posted.dt.to_period("M").isin(months[:n])]
    late = work[work._posted.dt.to_period("M").isin(months[-n:])]
    a, b = skill_demand(early), skill_demand(late)
    a = a.rename(columns={"job_count": "early_jobs", "demand_percent": "early_demand_percent"})
    b = b.rename(columns={"job_count": "late_jobs", "demand_percent": "late_demand_percent"})
    merged = a.merge(b, on="skill", how="outer").fillna(0)
    merged["early_jobs"] = merged.early_jobs.astype(int)
    merged["late_jobs"] = merged.late_jobs.astype(int)
    merged = merged[merged.early_jobs >= int(min_baseline)].copy()
    merged["change_jobs"] = merged.late_jobs - merged.early_jobs
    merged["change_pp"] = (merged.late_demand_percent - merged.early_demand_percent).round(2)
    merged["trend"] = merged.change_pp.map(lambda x: "Rising" if x > float(stable_band_pp) else ("Declining" if x < -float(stable_band_pp) else "Stable"))
    return merged[empty_cols].sort_values("change_pp", ascending=False).reset_index(drop=True)


def career_gap(frame: pd.DataFrame, existing_skills: Iterable[str], top_n: int = 15) -> dict[str, Any]:
    profile = skill_demand(frame).head(max(1, int(top_n))).copy()
    known = {str(x).strip().casefold() for x in existing_skills if str(x).strip()}
    required = {str(x).casefold() for x in profile.skill}
    matched = profile[profile.skill.str.casefold().isin(known)]
    missing = profile[~profile.skill.str.casefold().isin(known)]
    demand_total = float(profile.job_count.sum())
    matched_demand = float(matched.job_count.sum())
    return {
        "sample_size": int(len(frame)) if frame is not None else 0,
        "profile": profile,
        "matched_skills": matched.to_dict("records"),
        "missing_skills": missing.to_dict("records"),
        "unrecognized_skills": sorted(known - required),
        "coverage_percent": round(len(matched) / len(profile) * 100, 1) if len(profile) else 0.0,
        "demand_weighted_readiness_percent": round(matched_demand / demand_total * 100, 1) if demand_total else 0.0,
    }


def source_summary(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for name, frame in frames.items():
        rows.append({"evidence_source": name, "job_postings": len(frame),
                     "postings_with_skills": int(frame.job_skills.apply(lambda x: bool(parse_skills(x))).sum()) if not frame.empty else 0,
                     "date_min": pd.to_datetime(frame.job_posted_date, errors="coerce").min() if not frame.empty else pd.NaT,
                     "date_max": pd.to_datetime(frame.job_posted_date, errors="coerce").max() if not frame.empty else pd.NaT})
    return pd.DataFrame(rows)


def _db_connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database(db_path: str | Path) -> None:
    with _db_connect(db_path) as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS job_evidence (
            job_id TEXT PRIMARY KEY, source_type TEXT NOT NULL, source_url TEXT,
            job_title TEXT, company_name TEXT, job_location TEXT, job_country TEXT,
            job_posted_date TEXT, observed_at TEXT, skills_json TEXT NOT NULL,
            raw_text TEXT, extracted_json TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS market_snapshots (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            captured_at TEXT NOT NULL, source_type TEXT NOT NULL,
            query_text TEXT, filter_json TEXT NOT NULL, sample_size INTEGER NOT NULL,
            skill_counts_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_job_source ON job_evidence(source_type);
        CREATE INDEX IF NOT EXISTS idx_job_observed ON job_evidence(observed_at);
        CREATE INDEX IF NOT EXISTS idx_snapshot_date ON market_snapshots(captured_at);
        """)


def save_job_evidence(db_path: str | Path, rows: Iterable[dict[str, Any]]) -> int:
    initialize_database(db_path)
    saved = 0
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _db_connect(db_path) as conn:
        for row in rows:
            skills = parse_skills(row.get("job_skills", row.get("skills", [])))
            job_id = str(row.get("job_id") or hashlib.sha1(
                (str(row.get("source_url", "")) + "|" + str(row.get("job_title", "")) + "|" + str(row.get("company", ""))).encode()
            ).hexdigest())
            conn.execute("""INSERT INTO job_evidence
                (job_id,source_type,source_url,job_title,company_name,job_location,job_country,
                 job_posted_date,observed_at,skills_json,raw_text,extracted_json,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(job_id) DO UPDATE SET
                  source_type=excluded.source_type, source_url=excluded.source_url,
                  job_title=excluded.job_title, company_name=excluded.company_name,
                  job_location=excluded.job_location, job_country=excluded.job_country,
                  job_posted_date=excluded.job_posted_date, observed_at=excluded.observed_at,
                  skills_json=excluded.skills_json, raw_text=excluded.raw_text,
                  extracted_json=excluded.extracted_json""",
                (job_id, str(row.get("source_type", "firecrawl_live")), row.get("source_url", row.get("url", "")),
                 row.get("job_title", row.get("title", "")), row.get("company", row.get("company_name", "")),
                 row.get("location", row.get("job_location", "")), row.get("country", row.get("job_country", "")),
                 row.get("job_posted_date", ""), row.get("observed_at", now), json.dumps(skills),
                 row.get("raw_text", ""), json.dumps(row.get("extracted", {}), ensure_ascii=False), now))
            saved += 1
    return saved


def save_market_snapshot(db_path: str | Path, frame: pd.DataFrame, source_type: str,
                         query_text: str = "", filters: Optional[dict[str, Any]] = None,
                         captured_at: Optional[str] = None) -> int:
    initialize_database(db_path)
    skills = skill_demand(frame).to_dict("records")
    with _db_connect(db_path) as conn:
        cur = conn.execute("""INSERT INTO market_snapshots
            (captured_at,source_type,query_text,filter_json,sample_size,skill_counts_json)
            VALUES (?,?,?,?,?,?)""",
            (captured_at or datetime.now(timezone.utc).isoformat(timespec="seconds"), source_type, query_text,
             json.dumps(filters or {}, default=str), len(frame), json.dumps(skills, ensure_ascii=False)))
        return int(cur.lastrowid)


def read_saved_job_evidence(db_path: str | Path, source_type: Optional[str] = None) -> pd.DataFrame:
    initialize_database(db_path)
    query = "SELECT * FROM job_evidence"
    params: tuple[Any, ...] = ()
    if source_type:
        query += " WHERE source_type=?"
        params = (source_type,)
    query += " ORDER BY observed_at DESC"
    with _db_connect(db_path) as conn:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    for row in rows:
        row["job_skills"] = json.loads(row.pop("skills_json") or "[]")
        row["job_title"] = row.pop("job_title", "")
    return pd.DataFrame(rows)


def groq_chat(
    messages: list[dict[str, str]],
    api_key: str,
    model: str = DEFAULT_GROQ_MODEL,
    temperature: float = 0.25,
    max_tokens: int = 1800,
    timeout: int = 90,
    response_format: Optional[dict[str, Any]] = None,
    reasoning_effort: Optional[str] = None,
    max_retries: int = 3,
) -> str:
    """Call Groq with bounded retries for transient campus-network/TLS failures.

    `max_completion_tokens` is the current Groq API field. Optional JSON mode and
    low reasoning effort are used by the job extractor to keep extraction replies
    structured and avoid spending most of a small output budget on reasoning.
    """
    if not api_key:
        raise RuntimeError("Groq API key is missing. Keep it in .streamlit/secrets.toml; do not paste it into chat.")

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max(256, int(max_tokens)),
    }
    if response_format:
        payload["response_format"] = response_format
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    if model.startswith("openai/gpt-oss"):
        # Keep reasoning in the model's internal channel, not in the extraction text.
        payload["include_reasoning"] = False

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    last_error: Optional[BaseException] = None
    attempts = max(1, min(int(max_retries), 4))
    for attempt in range(attempts):
        try:
            response = requests.post(
                GROQ_CHAT_URL,
                headers=headers,
                json=payload,
                timeout=timeout,
            )
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            last_error = exc
            if attempt + 1 >= attempts:
                raise RuntimeError(
                    f"Could not connect to Groq after {attempts} attempts. Check the network/VPN and retry. ({exc})"
                ) from exc
            time.sleep(1.25 * (attempt + 1))
            continue

        if response.status_code in {408, 409, 429, 500, 502, 503, 504} and attempt + 1 < attempts:
            retry_after = response.headers.get("Retry-After", "")
            try:
                delay = min(8.0, max(1.0, float(retry_after))) if retry_after else 1.25 * (attempt + 1)
            except ValueError:
                delay = 1.25 * (attempt + 1)
            time.sleep(delay)
            continue
        if not response.ok:
            detail = response.text[:500]
            raise RuntimeError(f"Groq API returned HTTP {response.status_code}: {detail}")

        body = response.json()
        try:
            choice = body["choices"][0]
            message = choice["message"]
            content = message.get("content")
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text", "")) for part in content if isinstance(part, dict)
                )
            content = str(content or "").strip()
            if not content:
                finish_reason = choice.get("finish_reason", "unknown")
                raise RuntimeError(
                    f"Groq returned an empty answer (finish_reason={finish_reason}). "
                    "The response may have used its token budget on reasoning; retry the extraction."
                )
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Groq returned an unexpected response format.") from exc

    if last_error:
        raise RuntimeError(f"Groq request failed: {last_error}") from last_error
    raise RuntimeError("Groq request failed after retries. Please try again.")


def build_ai_context(frame: pd.DataFrame, evidence_label: str, limit: int = 30) -> str:
    demand = skill_demand(frame).head(limit)
    pairs = skill_pairs(frame, top_n=20)
    columns = [c for c in ["job_title_short", "job_title", "company_name", "job_location", "job_country", "source_url"] if c in frame.columns]
    sample = frame[columns].head(20).fillna("").to_dict("records") if not frame.empty else []
    posted_dates = pd.to_datetime(frame.get("job_posted_date", pd.Series(dtype=object)), errors="coerce")
    date_min = posted_dates.min() if posted_dates.notna().any() else None
    date_max = posted_dates.max() if posted_dates.notna().any() else None
    return json.dumps({
        "evidence_label": evidence_label,
        "sample_size": len(frame),
        "postings_with_skills": int(frame.job_skills.apply(lambda x: bool(parse_skills(x))).sum()) if not frame.empty else 0,
        "posting_date_range": [str(date_min.date()) if date_min is not None else None,
                               str(date_max.date()) if date_max is not None else None],
        "top_skill_demand": demand.to_dict("records"),
        "frequent_skill_pairs": pairs.head(20).to_dict("records"),
        "sample_job_records": sample,
    }, ensure_ascii=False, default=str)


def generate_market_insights(frame: pd.DataFrame, api_key: str, model: str = DEFAULT_GROQ_MODEL,
                             evidence_label: str = "Filtered job dataset", memory_context: str = "") -> str:
    context = build_ai_context(frame, evidence_label)
    system = (
        "You are TalentPulse AI, an HR and Talent skill-demand intelligence analyst. Analyze only the supplied evidence and Memento memory. "
        "Help HR teams understand skills employers increasingly request and how skill themes change over time. "
        "Do not invent counts, employers, posting dates, or trends. State sample sizes and evidence sources. "
        "Separate observed calculations from interpretations. Skill co-occurrence is correlation within postings, not causation. "
        "Classify historical themes as Rising, Stable, or Declining using the measured evidence; do not infer a trend from one snapshot. "
        "If evidence is small or old, clearly explain that limitation. Give concise sections: Rising skill themes, Stable skill themes, "
        "Declining skill themes, HR and workforce-planning implications, Limitations, Suggested next checks.\n\n"
        f"CURRENT EVIDENCE JSON:\n{context}\n\nMEMENTO HISTORICAL MEMORY (reference evidence, not new counts):\n{memory_context or 'No Memento context was supplied.'}"
    )
    return groq_chat([{"role": "system", "content": system},
                      {"role": "user", "content": "Analyze the selected job-market evidence and explain the strongest skill-demand signals."}],
                     api_key=api_key, model=model, temperature=0.2, max_tokens=1800)


def generate_career_recommendations(gap: dict[str, Any], role: str, country: str, api_key: str,
                                    model: str = DEFAULT_GROQ_MODEL) -> str:
    data = {
        "target_role": role, "target_country": country,
        "sample_size": gap.get("sample_size", 0),
        "coverage_percent": gap.get("coverage_percent", 0),
        "demand_weighted_readiness_percent": gap.get("demand_weighted_readiness_percent", 0),
        "matched_skills": gap.get("matched_skills", []),
        "missing_skills": gap.get("missing_skills", []),
        "unrecognized_skills": gap.get("unrecognized_skills", []),
    }
    system = (
        "You are a career intelligence assistant. Use only this evidence. Do not describe readiness as hiring probability. "
        "Prioritize missing skills by observed job-posting count and explain why. Provide a practical staged learning plan, "
        "projects to demonstrate the skills, and a short list of caveats. Do not invent salary or hiring statistics.\n\n"
        + json.dumps(data, ensure_ascii=False)
    )
    return groq_chat([{"role": "system", "content": system},
                      {"role": "user", "content": "Create a tailored skill-gap interpretation and learning roadmap."}],
                     api_key=api_key, model=model, temperature=0.25, max_tokens=1800)


def _extract_json(text: str) -> dict[str, Any]:
    raw = str(text).strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
    try:
        result = json.loads(raw)
        return result if isinstance(result, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.S)
        if match:
            try:
                result = json.loads(match.group(0))
                return result if isinstance(result, dict) else {}
            except json.JSONDecodeError:
                return {}
    return {}


def extract_job_with_genai(title: str, url: str, markdown: str, api_key: str,
                           model: str = DEFAULT_GROQ_MODEL, timeout: int = 45) -> dict[str, Any]:
    """Extract a normalized posting object from Firecrawl page content using Groq."""
    # Keep prompt tokens bounded: the current Groq plan has a relatively small
    # tokens-per-minute allowance. Firecrawl search markdown often contains long
    # navigation/footer text, so only send the opening job-content section.
    content = str(markdown or "")[:5000]
    system = (
        "Extract ONE specific job posting from the supplied page. Return JSON only with these fields: "
        "is_job_posting, job_title, company, location, country, location_evidence, experience, job_type, "
        "posted_date, skills (array), responsibilities (array), source_url. "
        "CRITICAL WORK-LOCATION RULES: location and country must describe where THIS job can actually "
        "be performed. Do NOT use the employer's headquarters, registered office, recruiter address, "
        "searcher's requested location, another job's location, or locations merely mentioned in a footer. "
        "Read the location displayed next to this exact job title. location_evidence MUST be a short, "
        "verbatim quote copied from the page that directly supports the work location (for example, "
        "'Location: Bengaluru, Karnataka, India'). Do not paraphrase this quote. If no job-specific "
        "work-location statement is visible, set location, country, and location_evidence to empty strings. "
        "If multiple work locations are explicitly listed for THIS role, include them and quote the exact "
        "location line(s). Never infer a country from the employer name or headquarters. Exclude navigation, "
        "cookie notices, footer text, unrelated roles, and generic soft skills. Keep skill names intact, "
        "including commas inside parentheses."
    )
    user = f"Title: {title}\nURL: {url}\nJob-page text (possibly truncated):\n{content}"
    raw = groq_chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        api_key=api_key,
        model=model,
        temperature=0.0,
        max_tokens=1200,
        timeout=max(timeout, 60),
        response_format={"type": "json_object"},
        reasoning_effort="low" if model.startswith("openai/gpt-oss") else None,
        max_retries=3,
    )
    obj = _extract_json(raw)
    obj["skills"] = parse_skills(obj.get("skills", []))
    obj["responsibilities"] = [str(x).strip() for x in obj.get("responsibilities", []) if str(x).strip()]
    obj["location_evidence"] = str(obj.get("location_evidence") or "").strip()
    obj["source_url"] = obj.get("source_url") or url
    return obj


def firecrawl_search_jobs(query: str, api_key: str, limit: int = 5,
                          location: Optional[str] = None, country: Optional[str] = None,
                          include_domains: Optional[list[str]] = None,
                          include_markdown: bool = True) -> list[dict[str, Any]]:
    """Search the web for job posting pages using Firecrawl Search API v2."""
    if not api_key:
        raise RuntimeError("Firecrawl API key is missing. Keep it in .streamlit/secrets.toml; do not paste it into chat.")
    body: dict[str, Any] = {"query": query, "limit": max(1, min(int(limit), 20)), "sources": ["web"]}
    if location:
        body["location"] = location
    # Firecrawl Search v2 defaults `country` to US. Pass an ISO code whenever
    # the requested location identifies a country, to avoid US-biased results.
    country_code = country_iso_code(country or location)
    if country_code:
        body["country"] = country_code
    if include_domains:
        body["includeDomains"] = include_domains
    if include_markdown:
        # Keep the extracted page focused on the job content; headers, menus and
        # footers add latency and noise without helping skill/location extraction.
        body["scrapeOptions"] = {
            "formats": [{"type": "markdown"}],
            "onlyMainContent": True,
        }
    try:
        response = requests.post(
            FIRECRAWL_SEARCH_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=body,
            timeout=(10, 60),  # 10s to connect; up to 60s for Firecrawl to return results.
        )
    except requests.exceptions.ConnectTimeout as exc:
        raise RuntimeError("Could not connect to Firecrawl within 10 seconds. Check your internet/VPN and try again.") from exc
    except requests.exceptions.ReadTimeout as exc:
        raise RuntimeError("Firecrawl search took longer than 60 seconds. Try again with fewer results or without a career-page domain.") from exc
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"Firecrawl request failed: {exc}") from exc
    if not response.ok:
        raise RuntimeError(f"Firecrawl Search returned HTTP {response.status_code}: {response.text[:500]}")
    payload = response.json()
    data = payload.get("data", payload)
    if isinstance(data, dict):
        rows = data.get("web", [])
    elif isinstance(data, list):
        rows = data
    else:
        rows = []
    cleaned = []
    seen = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("sourceURL") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        cleaned.append({"url": url, "title": item.get("title", ""),
                        "description": item.get("description", ""),
                        "markdown": item.get("markdown", "") or item.get("content", ""),
                        "source_type": "firecrawl_search", "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return cleaned



# Location validation for live search results. Firecrawl's location parameter narrows
# a search but is not a strict guarantee, so every extracted posting is checked again.
_COUNTRY_ALIASES = {
    "India": ("india", "bharat", "republic of india"),
    "United States": ("united states of america", "united states", "u.s.a.", "usa", "us", "america"),
    "United Kingdom": ("united kingdom", "great britain", "britain", "england", "scotland", "wales", "u.k.", "uk"),
    "Canada": ("canada",),
    "Australia": ("australia",),
    "Singapore": ("singapore",),
    "Germany": ("germany",),
    "France": ("france",),
    "Ireland": ("ireland",),
    "Netherlands": ("netherlands", "the netherlands", "holland"),
    "United Arab Emirates": ("united arab emirates", "uae"),
    "Japan": ("japan",),
    "Malaysia": ("malaysia",),
    "New Zealand": ("new zealand",),
    "Philippines": ("philippines",),
    "South Africa": ("south africa",),
    "Switzerland": ("switzerland",),
    "Spain": ("spain",),
    "Italy": ("italy",),
    "Brazil": ("brazil",),
    "Mexico": ("mexico",),
    "Poland": ("poland",),
    "Sweden": ("sweden",),
}

# Firecrawl Search v2 expects an ISO country code in its `country` parameter.
# It defaults to US when omitted, so infer the code from the requested location
# whenever the user enters a country name or a city followed by its country.
_COUNTRY_ISO_CODES = {
    "India": "IN",
    "United States": "US",
    "United Kingdom": "UK",
    "Canada": "CA",
    "Australia": "AU",
    "Singapore": "SG",
    "Germany": "DE",
    "France": "FR",
    "Ireland": "IE",
    "Netherlands": "NL",
    "United Arab Emirates": "AE",
    "Japan": "JP",
    "Malaysia": "MY",
    "New Zealand": "NZ",
    "Philippines": "PH",
    "South Africa": "ZA",
    "Switzerland": "CH",
    "Spain": "ES",
    "Italy": "IT",
    "Brazil": "BR",
    "Mexico": "MX",
    "Poland": "PL",
    "Sweden": "SE",
}
_INDIA_LOCATION_HINTS = (
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh", "goa",
    "gujarat", "haryana", "himachal pradesh", "jharkhand", "karnataka", "kerala",
    "madhya pradesh", "maharashtra", "manipur", "meghalaya", "mizoram", "nagaland",
    "odisha", "orissa", "punjab", "rajasthan", "sikkim", "tamil nadu", "telangana",
    "tripura", "uttar pradesh", "uttarakhand", "west bengal", "delhi", "jammu and kashmir",
    "ladakh", "bengaluru", "bangalore", "hyderabad", "chennai", "mumbai", "pune",
    "new delhi", "noida", "gurugram", "gurgaon", "kolkata", "ahmedabad", "jaipur",
    "kochi", "cochin", "coimbatore", "visakhapatnam", "vizag", "vijayawada", "mysuru",
    "mysore", "mangaluru", "mangalore", "thiruvananthapuram", "trivandrum", "lucknow",
    "indore", "bhopal", "surat", "vadodara", "chandigarh", "bhubaneswar", "patna",
    "guwahati", "tiruchirappalli", "trichy", "kanpur", "faridabad", "ghaziabad",
)


def _normalize_place_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def _contains_place_phrase(text: str, phrase: str) -> bool:
    text_norm = f" {_normalize_place_text(text)} "
    phrase_norm = _normalize_place_text(phrase)
    return bool(phrase_norm and f" {phrase_norm} " in text_norm)


def _canonical_country(value: str) -> Optional[str]:
    value_norm = _normalize_place_text(value)
    if not value_norm:
        return None
    for country_name, aliases in _COUNTRY_ALIASES.items():
        if value_norm == _normalize_place_text(country_name) or any(
            value_norm == _normalize_place_text(alias) for alias in aliases
        ):
            return country_name
    # Also accept a bare ISO code when an extractor returns one instead of a country name.
    for country_name, iso_code in _COUNTRY_ISO_CODES.items():
        if value_norm == iso_code.casefold():
            return country_name
    return None


def country_iso_code(value: Any) -> Optional[str]:
    """Infer a Firecrawl ISO country code from a country or `city, country` input.

    Examples: `India` -> `IN`; `Bengaluru, India` -> `IN`.
    Returns None when the country cannot be identified safely.
    """
    raw = str(value or "").strip()
    if not raw:
        return None
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    candidates = list(reversed(parts)) + [raw]
    valid_codes = set(_COUNTRY_ISO_CODES.values())
    for candidate in candidates:
        upper = candidate.upper()
        if upper in valid_codes:
            return upper
        canonical = _canonical_country(candidate)
        if canonical:
            return _COUNTRY_ISO_CODES.get(canonical)
    return None


def _countries_mentioned(value: str) -> set[str]:
    text_norm = f" {_normalize_place_text(value)} "
    found: set[str] = set()
    for country_name, aliases in _COUNTRY_ALIASES.items():
        for alias in aliases:
            alias_norm = _normalize_place_text(alias)
            if alias_norm and f" {alias_norm} " in text_norm:
                found.add(country_name)
                break
    # Accept two-letter US abbreviations only when the entire country field is that code.
    if _normalize_place_text(value) in {"us", "usa"}:
        found.add("United States")
    return found


def _location_context_matches(raw_text: str, requested: str) -> bool:
    """Fallback helper: match a requested place only near an explicit location label."""
    lines = str(raw_text or "").splitlines()
    context: list[str] = []
    location_terms = (
        "location", "locations", "based in", "work from", "work location",
        "office location", "this role may also be located", "job location",
    )
    for index, line in enumerate(lines):
        low = line.casefold()
        if any(term in low for term in location_terms):
            context.append(line)
            if index + 1 < len(lines):
                context.append(lines[index + 1])
    return _contains_place_phrase(" ".join(context), requested)


_US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS",
    "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "DC",
}


def _looks_like_us_work_location(value: str) -> bool:
    """Recognize common US city/state/ZIP formats even if the country is omitted."""
    text = str(value or "").strip()
    if not text:
        return False
    state_pattern = r"(?:,|\s)\s*([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?\s*$"
    match = re.search(state_pattern, text)
    return bool(match and match.group(1).upper() in _US_STATE_CODES)


def _quote_is_grounded(quote: str, source_text: str) -> bool:
    """Ensure the model's location quote actually occurs in the scraped job page."""
    quote_norm = _normalize_place_text(quote)
    source_norm = _normalize_place_text(source_text)
    return bool(len(quote_norm) >= 4 and quote_norm in source_norm)


def _matches_requested_location(
    requested: Optional[str],
    extracted_location: str,
    extracted_country: str,
    raw_text: str,
    location_evidence: str = "",
) -> tuple[bool, str]:
    """Match only when the job's own location quote is grounded in its scraped page.

    This deliberately fails closed for targeted searches: a country mentioned elsewhere
    on a careers page, in company-HQ text, or in a footer cannot make the job pass.
    """
    requested_text = str(requested or "").strip()
    if not requested_text:
        return True, str(extracted_country or "").strip()

    location_text = str(extracted_location or "").strip()
    country_text = str(extracted_country or "").strip()
    evidence = str(location_evidence or "").strip()
    source_text = str(raw_text or "")

    # Require an exact quote from the same scraped page before trusting extracted location.
    if not evidence or not _quote_is_grounded(evidence, source_text):
        return False, ""
    if not location_text:
        return False, ""
    if not _contains_place_phrase(evidence, location_text):
        # Some pages list a fuller location quote than the normalized location field.
        evidence_norm = _normalize_place_text(evidence)
        location_norm = _normalize_place_text(location_text)
        if not location_norm or location_norm not in evidence_norm:
            return False, ""

    requested_parts = [part.strip() for part in requested_text.split(",") if part.strip()]
    target_country = _canonical_country(requested_text)
    requested_place = ""
    if not target_country and len(requested_parts) >= 2:
        target_country = _canonical_country(requested_parts[-1])
        if target_country:
            requested_place = requested_parts[0]

    structured_countries = _countries_mentioned(country_text)
    evidence_countries = _countries_mentioned(evidence)
    combined_countries = structured_countries | evidence_countries

    # A US state + ZIP is strong contradictory evidence even when the LLM omitted country.
    us_location = _looks_like_us_work_location(evidence) or _looks_like_us_work_location(location_text)
    if target_country and target_country != "United States" and us_location:
        return False, ""

    if target_country:
        if combined_countries and target_country not in combined_countries:
            return False, ""

        if requested_place:
            place_matches = (
                _contains_place_phrase(evidence, requested_place)
                or _contains_place_phrase(location_text, requested_place)
            )
            if not place_matches:
                return False, ""
            # Confirm the country using the job quote, the extracted country, or a
            # recognized city/state hint when Indian pages omit the country suffix.
            country_matches = target_country in combined_countries
            if target_country == "India" and any(
                _contains_place_phrase(evidence, place) or _contains_place_phrase(location_text, place)
                for place in _INDIA_LOCATION_HINTS
            ):
                country_matches = True
            if not country_matches:
                return False, ""
            return True, target_country

        # Country-only query: require a job-location quote that supports the requested country.
        country_matches = target_country in combined_countries
        if target_country == "India" and any(
            _contains_place_phrase(evidence, place) or _contains_place_phrase(location_text, place)
            for place in _INDIA_LOCATION_HINTS
        ):
            country_matches = True
        if target_country == "United States" and us_location:
            country_matches = True
        if country_matches:
            return True, target_country
        return False, ""

    # City-only query: the place must occur in the grounded work-location quote.
    if _contains_place_phrase(evidence, requested_text) or _contains_place_phrase(location_text, requested_text):
        return True, country_text
    return False, ""

def search_and_extract_jobs(query: str, firecrawl_key: str, groq_key: str,
                            limit: int = 5, location: Optional[str] = None,
                            country: Optional[str] = None,
                            model: str = DEFAULT_GROQ_MODEL,
                            include_domains: Optional[list[str]] = None) -> pd.DataFrame:
    """Search, extract and location-check job postings reliably.

    Firecrawl search runs once. The small candidate set is extracted sequentially
    to avoid simultaneous TLS connections to Groq on restrictive campus networks.
    Each extraction call has bounded retries. Location checks still run on every
    extracted result before it is returned or can be saved.
    """
    results = firecrawl_search_jobs(query, firecrawl_key, limit, location, country, include_domains, True)
    if not results:
        output = pd.DataFrame()
        output.attrs.update({
            "location_filter_rejected_count": 0,
            "location_filter_requested": location or country or "",
            "extraction_error_count": 0,
        })
        return output

    # Keep the user's full human-readable place (e.g. "Bengaluru, India") for
    # strict posting validation; `country` is only the ISO code sent to Firecrawl.
    requested_location = location or country

    def extract_one(result: dict[str, Any]) -> Optional[dict[str, Any]]:
        markdown = str(result.get("markdown") or result.get("description") or "")
        if not markdown.strip():
            return None
        extracted = extract_job_with_genai(
            str(result.get("title") or ""),
            str(result.get("url") or ""),
            markdown,
            groq_key,
            model,
            timeout=45,
        )
        if extracted.get("is_job_posting") is False:
            return None
        if not extracted.get("job_title") and not extracted.get("skills"):
            return None

        extracted_location = str(extracted.get("location") or "").strip()
        extracted_country = str(extracted.get("country") or "").strip()
        # Validate the quoted work-location evidence against this job page only.
        # Do not let a search snippet, search query, employer HQ, or another job on
        # the same careers site satisfy the location check.
        raw_location_text = markdown or str(result.get("description") or "")
        location_matches, confirmed_country = _matches_requested_location(
            requested_location,
            extracted_location,
            extracted_country,
            raw_location_text,
            str(extracted.get("location_evidence") or ""),
        )
        if not location_matches:
            return {"_rejected_location": True}

        return {
            "job_title": extracted.get("job_title") or result.get("title", ""),
            "job_title_short": extracted.get("job_title") or result.get("title", ""),
            "company": extracted.get("company", ""),
            "company_name": extracted.get("company", ""),
            "location": extracted_location,
            "job_location": extracted_location,
            "job_country": confirmed_country or extracted_country,
            "location_evidence": extracted.get("location_evidence", ""),
            "experience": extracted.get("experience", ""),
            "job_type": extracted.get("job_type", ""),
            "job_posted_date": extracted.get("posted_date", ""),
            "observed_at": result.get("observed_at") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "skills": extracted.get("skills", []),
            "job_skills": extracted.get("skills", []),
            "responsibilities": extracted.get("responsibilities", []),
            "source_url": result.get("url", ""),
            "source_type": "firecrawl_live",
            "raw_text": markdown[:18000],
            "extracted": extracted,
        }

    ordered_rows: list[dict[str, Any]] = []
    rejected_location_count = 0
    extraction_errors: list[str] = []

    # Use one Groq request at a time. A previous three-worker implementation
    # could trigger intermittent SSL EOF errors when the network interrupted
    # several simultaneous TLS sessions. The list is capped at three candidates.
    for result in results:
        try:
            row = extract_one(result)
            if row and row.get("_rejected_location"):
                rejected_location_count += 1
            elif row:
                ordered_rows.append(row)
        except Exception as exc:
            extraction_errors.append(str(exc))

    if not ordered_rows and extraction_errors:
        # Surface a meaningful error if every result failed extraction instead of
        # misreporting that no jobs matched the selected country.
        details = extraction_errors[0][:300]
        raise RuntimeError(
            f"Could not extract details from the Firecrawl results ({len(extraction_errors)} failed). {details}"
        )

    output = pd.DataFrame(ordered_rows)
    output.attrs["location_filter_rejected_count"] = rejected_location_count
    output.attrs["location_filter_requested"] = requested_location or ""
    output.attrs["extraction_error_count"] = len(extraction_errors)
    return output


def build_backend_health(bundle: DatasetBundle, frames: dict[str, pd.DataFrame]) -> dict[str, Any]:
    return {
        "historical_job_rows": len(bundle.historical_jobs),
        "current_scraped_posting_rows": len(bundle.current_postings),
        "saved_csv_live_job_rows": len(bundle.saved_live_jobs),
        "historical_posting_date_min": str(pd.to_datetime(bundle.historical_jobs.get("job_posted_date"), errors="coerce").min()) if "job_posted_date" in bundle.historical_jobs else None,
        "historical_posting_date_max": str(pd.to_datetime(bundle.historical_jobs.get("job_posted_date"), errors="coerce").max()) if "job_posted_date" in bundle.historical_jobs else None,
        "normalized_historical_rows": len(frames.get("historical", pd.DataFrame())),
        "normalized_live_rows": len(frames.get("live", pd.DataFrame())),
        "checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def list_market_snapshots(db_path: str | Path, source_type: Optional[str] = None) -> pd.DataFrame:
    """Return previously captured market snapshots for real longitudinal comparisons."""
    initialize_database(db_path)
    query = "SELECT * FROM market_snapshots"
    params: tuple[Any, ...] = ()
    if source_type:
        query += " WHERE source_type=?"
        params = (source_type,)
    query += " ORDER BY captured_at ASC"
    with _db_connect(db_path) as conn:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    for row in rows:
        row["filters"] = json.loads(row.pop("filter_json") or "{}")
        row["skill_counts"] = json.loads(row.pop("skill_counts_json") or "[]")
    return pd.DataFrame(rows)


def snapshot_skill_history(snapshots: pd.DataFrame, selected_skills: Optional[list[str]] = None) -> pd.DataFrame:
    """Expand saved snapshots into a time series; requires at least two real snapshots to compare."""
    columns = ["captured_at", "source_type", "sample_size", "skill", "job_count", "demand_percent"]
    if snapshots is None or snapshots.empty:
        return pd.DataFrame(columns=columns)
    wanted = {s.casefold() for s in selected_skills} if selected_skills else None
    rows: list[dict[str, Any]] = []
    for snap in snapshots.to_dict("records"):
        captured_at = snap.get("captured_at")
        for skill in snap.get("skill_counts", []) or []:
            name = str(skill.get("skill", ""))
            if wanted is not None and name.casefold() not in wanted:
                continue
            rows.append({"captured_at": captured_at, "source_type": snap.get("source_type", ""),
                         "sample_size": snap.get("sample_size", 0), "skill": name,
                         "job_count": skill.get("job_count", 0), "demand_percent": skill.get("demand_percent", 0)})
    return pd.DataFrame(rows, columns=columns)
