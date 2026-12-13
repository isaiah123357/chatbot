# ASRS Bot Pro

Grant development and communications assistant for Advance Student Resource Systems, Inc.
(ASRS): AI drafting grounded in ASRS's real programs, budgets and outcomes, live web
research for open grants, a grant tracker, document templates and a programs overview.

## Run it

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Secrets go in `.streamlit/secrets.toml` (never committed, see `.gitignore`), or in
Streamlit Cloud under Manage app → Settings → Secrets:

```
ANTHROPIC_API_KEY = "..."
APP_PASSWORD = "..."
```

There is no built-in access code. Until `APP_PASSWORD` is set the app stays locked,
because this repository is public and any default written in the code would be public too.

## Where to change things

Everything the assistant knows lives in `knowledge.py`:

- **Organization facts, programs, budgets, grant history**: `SYSTEM_PROMPT`.
- **Dashboard headline number**: `STUDENTS_IMPACTED`.
- **One-click templates**: `TEMPLATES`.
- **Programs page cards**: `PROGRAMS`.

The assistant also reads the public website (asrssuccess.org) every 12 hours; the page list
is `SITE_PAGES` at the top of `streamlit_app.py`. Add new pages there, such as a new awards year.

Grant status is not typed into `knowledge.py`. The assistant reads the Grant Tracker page
and today's date on every request, so keep the tracker current.

## Data

The grant tracker is saved as a JSON file next to the app. Streamlit Cloud wipes it when
the app restarts, so export a CSV backup until the data moves to a real store.
