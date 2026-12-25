# TalentPulse AI — HR & Talent alignment update

This update aligns the app with the supplied brief: **TalentPulse AI: Skill Demand Monitor** for **HR & Talent** teams.

## What this version implements
- Firecrawl search for public job descriptions and company/industry career pages, with optional domain targeting.
- Groq LLM extraction of job title, employer, location and required skills from retrieved pages.
- Dated Firecrawl job snapshots saved as evidence; historical trend memory is stored through Memento.
- Memento ingestion of the supplied historical skill-trend dataset and each saved Firecrawl snapshot, plus semantic recall for HR insights.
- Rising, Stable and Declining themes displayed from the supplied historical skill-trend file.
- Dynamic historical classification uses the source-aligned ±1.50 percentage-point threshold: Rising > +1.50 pp; Declining < −1.50 pp; otherwise Stable.
- The HR page is employer/workforce focused; student skill-gap/readiness and learning-roadmap content is removed from that page.

## Install / update (Windows PowerShell)
From the project's root folder:

```powershell
pip install -r requirements_talentpulse.txt
python -m streamlit run app.py
```

Keep `GROQ_API_KEY` and `FIRECRAWL_API_KEY` in `.streamlit/secrets.toml`. Do not paste keys into source files or chat. The app configures Memento to use the Groq OpenAI-compatible endpoint and stores the graph in `data/talentpulse_memento.db`.

## Files in this update
- `app.py` — Streamlit application
- `talentpulse_backend.py` — data, Firecrawl, trend analysis and database services
- `talentpulse_memento.py` — Memento persistent memory adapter
- `requirements_talentpulse.txt` — Python dependencies

Keep the existing `data/` folder and secrets file.

## Validation
Python syntax compilation passed for all three Python modules. Trend classification was checked against the labels in the supplied historical trend data. Live Firecrawl, Groq and Memento API calls require the project's credentials and internet access; they cannot be represented as live-tested in this build environment. On the first app start, Memento may initialize its local embedding model, which can require a network download.
