"""Memento persistence for TalentPulse AI historical skill-demand intelligence.

Memento stores dated historical skill observations in a bitemporal knowledge graph.
The regular analytics tables remain the structured source for exact numeric charts;
Memento provides persistent semantic memory and temporal recall for AI analysis.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

import pandas as pd


def create_store(db_path: str | Path, llm_api_key: str, model: str) -> Any:
    """Create Memento's persistent MemoryStore using the project's Groq account."""
    if not llm_api_key:
        raise RuntimeError("GROQ_API_KEY is required for Memento's entity extraction.")
    db = Path(db_path).resolve()
    db.parent.mkdir(parents=True, exist_ok=True)
    # Memento reads these settings when its provider/store objects are initialized.
    os.environ["MEMENTO_DB_PATH"] = str(db)
    os.environ["MEMENTO_LLM_PROVIDER"] = "openai-compatible"
    os.environ["MEMENTO_LLM_API_KEY"] = str(llm_api_key)
    os.environ["MEMENTO_LLM_BASE_URL"] = "https://api.groq.com/openai/v1"
    os.environ["MEMENTO_EXTRACTION_MODEL"] = str(model)
    os.environ["MEMENTO_CHAT_MODEL"] = str(model)
    os.environ["MEMENTO_EMBEDDING_PROVIDER"] = "sentence-transformers"

    try:
        from memento import MemoryStore
    except ImportError as exc:
        raise RuntimeError(
            'Memento is not installed. Run: pip install "memento-memory[openai,local-embeddings]"'
        ) from exc
    return MemoryStore()


def _read_state(state_path: str | Path) -> dict[str, Any]:
    path = Path(state_path)
    if not path.exists():
        return {"ingested": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"ingested": {}}
        ingested = data.get("ingested", {})
        return {"ingested": ingested if isinstance(ingested, dict) else {}}
    except (OSError, json.JSONDecodeError):
        return {"ingested": {}}


def _write_state(state_path: str | Path, state: dict[str, Any]) -> None:
    path = Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def ingest_once(store: Any, state_path: str | Path, key: str, content: str) -> dict[str, Any]:
    """Ingest only when the exact evidence text has not already been stored."""
    clean = str(content or "").strip()
    if not clean:
        return {"status": "skipped", "reason": "empty evidence"}
    digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()
    state = _read_state(state_path)
    previous = state["ingested"].get(key)
    if previous == digest:
        return {"status": "already stored", "key": key, "digest": digest}
    result = store.ingest(clean)
    state["ingested"][key] = digest
    _write_state(state_path, state)
    return {"status": "stored", "key": key, "digest": digest, "result": result}


def ingest_historical_trends_once(
    store: Any, historical: pd.DataFrame, state_path: str | Path, chunk_size: int = 12
) -> list[dict[str, Any]]:
    """Store every supplied historical skill trend as dated Memento evidence."""
    if historical is None or historical.empty:
        return [{"status": "skipped", "reason": "no historical trend rows"}]
    required = {"skill", "early_demand", "late_demand", "change_pp", "trend"}
    if not required.issubset(set(historical.columns)):
        missing = ", ".join(sorted(required - set(historical.columns)))
        raise ValueError(f"Historical trend file is missing required fields: {missing}")

    period = "2023 Jan–Mar versus Oct–Dec" 
    if "dataset_period" in historical.columns:
        values = historical["dataset_period"].dropna().astype(str).unique().tolist()
        if values:
            period = "; ".join(values[:3])
    analysis_dates = historical.get("analysis_date", pd.Series(dtype=object)).dropna().astype(str)
    analysis_date = analysis_dates.max() if not analysis_dates.empty else "not supplied"

    clean = historical.copy()
    clean["skill"] = clean["skill"].fillna("").astype(str).str.strip()
    clean = clean[clean["skill"].ne("")].drop_duplicates(subset=["skill"], keep="last")
    numeric_cols = ["early_demand", "late_demand", "change_pp"]
    for col in numeric_cols:
        clean[col] = pd.to_numeric(clean[col], errors="coerce")

    results: list[dict[str, Any]] = []
    rows = clean.to_dict("records")
    for start in range(0, len(rows), max(1, int(chunk_size))):
        part = rows[start:start + max(1, int(chunk_size))]
        lines = []
        for row in part:
            if pd.isna(row.get("change_pp")):
                continue
            direction = str(row.get("trend", "Stable")).strip().title()
            lines.append(
                f"- Skill {row['skill']}: early-period demand {float(row['early_demand']):.2f}%, "
                f"late-period demand {float(row['late_demand']):.2f}%, "
                f"change {float(row['change_pp']):+.2f} percentage points; theme {direction}."
            )
        if not lines:
            continue
        batch_no = start // max(1, int(chunk_size)) + 1
        evidence = (
            "TalentPulse AI historical job-market skill-demand evidence for HR and Talent teams. "
            f"The source dataset period is {period}. The source analysis date is {analysis_date}. "
            "These are historical 2023 observations, not current job-market measurements. "
            "Demand values are the percentage of job postings mentioning each skill in the corresponding period. "
            "Changes are percentage-point differences. Preserve the exact skill names, values, period, and trend labels. "
            "The original trend classification band is Rising above +1.50 pp, Declining below -1.50 pp, and Stable within that band.\n"
            + "\n".join(lines)
        )
        results.append(ingest_once(store, state_path, f"historical_2023_batch_{batch_no}", evidence))
    return results


def build_snapshot_evidence(
    frame: pd.DataFrame, source_type: str, query_text: str = "", captured_at: str | None = None
) -> str:
    """Create source-attributed, date-stamped market evidence for Memento."""
    if frame is None or frame.empty:
        return ""
    date_label = str(captured_at or "capture time recorded by TalentPulse")
    total = len(frame)
    skill_counts: dict[str, int] = {}
    postings: list[str] = []
    for row in frame.to_dict("records"):
        skills = row.get("job_skills", row.get("skills", []))
        if skills is None or (isinstance(skills, float) and pd.isna(skills)):
            skills = []
        elif isinstance(skills, str):
            try:
                parsed = json.loads(skills)
                skills = parsed if isinstance(parsed, list) else [skills]
            except json.JSONDecodeError:
                skills = [x.strip() for x in skills.replace(";", ",").split(",") if x.strip()]
        elif not isinstance(skills, (list, tuple, set)):
            skills = [skills]
        skills = sorted({str(s).strip() for s in skills if str(s).strip() and str(s).strip().lower() not in {"nan", "none", "null"}})
        for skill in skills:
            skill_counts[skill] = skill_counts.get(skill, 0) + 1
        title = str(row.get("job_title") or row.get("job_title_short") or "Job title not supplied")
        company = str(row.get("company_name") or row.get("company") or "Employer not supplied")
        location = str(row.get("job_location") or row.get("location") or "Location not supplied")
        country = str(row.get("job_country") or row.get("country") or "").strip()
        location_label = location
        if country and country.casefold() not in location.casefold():
            location_label = f"{location}, {country}" if location else country
        url = str(row.get("source_url") or "Source URL not supplied")
        if skills:
            postings.append(f"- Role: {title}; employer: {company}; location: {location_label}; skills: {', '.join(skills)}; source: {url}")
    ranked = sorted(skill_counts.items(), key=lambda item: (-item[1], item[0].casefold()))
    lines = [
        "TalentPulse AI current job-market observation for HR and Talent teams.",
        f"Source: Firecrawl public job descriptions and company/industry career pages ({source_type}).",
        f"Snapshot captured at: {date_label}.",
        f"Search query: {query_text or 'not supplied'}.",
        f"Sample size: {total} job postings. This is the collected sample, not a census of the entire labor market.",
        "Skill demand is the count and share of distinct postings in this snapshot that mention the skill.",
        "Skills mentioned in the postings:",
    ]
    for skill, count in ranked:
        share = count / total * 100 if total else 0.0
        lines.append(f"- {skill}: {count} of {total} postings ({share:.2f}%).")
    lines.append("Job-level source evidence:")
    lines.extend(postings[:20])
    return "\n".join(lines)


def ingest_market_snapshot_once(
    store: Any, state_path: str | Path, frame: pd.DataFrame,
    source_type: str, query_text: str = "", captured_at: str | None = None
) -> dict[str, Any]:
    evidence = build_snapshot_evidence(frame, source_type, query_text, captured_at)
    if not evidence:
        return {"status": "skipped", "reason": "no job postings"}
    stamp = str(captured_at or "undated").replace(":", "-")
    key = "firecrawl_snapshot_" + hashlib.sha256((source_type + "|" + query_text + "|" + stamp).encode()).hexdigest()[:20]
    return ingest_once(store, state_path, key, evidence)


def recall_text(store: Any, query: str) -> str:
    result = store.recall(str(query))
    if isinstance(result, str):
        return result
    return str(getattr(result, "text", result) or "").strip()


def health_dict(store: Any) -> dict[str, Any]:
    result = store.health()
    if is_dataclass(result):
        return asdict(result)
    if isinstance(result, dict):
        return result
    if hasattr(result, "__dict__"):
        return dict(result.__dict__)
    return {name: getattr(result, name) for name in dir(result)
            if not name.startswith("_") and isinstance(getattr(result, name, None), (str, int, float, bool, type(None)))}
