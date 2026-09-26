# VaxLife public demo

This repository runs the interactive public demonstration of the VaxLife
CS50x final project. It uses the real Flask application, Decision Engine and
Evidence Engine with a disposable visitor workflow.

## Data-safety model

- Visitors do not register and no email address or password is collected.
- The interface explicitly asks visitors to use fictional information only.
- Each visitor receives a random temporary account stored in the runtime
  SQLite database.
- Selecting **End demo** deletes that account, its profiles, vaccination
  records and reminders.
- Abandoned demo accounts are purged within 12 hours.
- The active-account and per-account profile limits keep the public sandbox
  bounded under repeated use.
- `vaxlife_seed.db` contains the clinical catalogue, rules and curated
  evidence, while its four user-data tables are verified empty before every
  deployment.
- The submitted private database is not included in this repository.

VaxLife is an educational project. It is not intended for clinical use or as
a substitute for advice from a qualified healthcare professional.

## Local verification

```bash
python -m venv .venv
python -m pip install -r requirements.txt
python scripts/prepare_runtime_database.py
python -m unittest discover -s tests -v
flask --app app run
```

The automated smoke test covers the complete disposable journey: starting a
demo, creating a fictional profile, running a vaccination check, opening its
Evidence Fingerprint, recording a valid dose, saving a reminder and deleting
all visitor-created data on exit.

## Render deployment

`render.yaml` defines a single Python web service. Its build step installs the
locked direct dependencies and creates a fresh runtime database from the
sanitized seed. Gunicorn serves the Flask application with one process and
four threads, which keeps SQLite access inside one service process.

The free Render plan is suitable for this temporary portfolio demonstration,
but it has no persistent disk and may spin down after inactivity. A paid
instance can remove the cold start later; the application is deliberately not
designed to retain public visitor data.
