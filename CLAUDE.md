# Working in this repo

## Python environment

The default virtual environment for this repo is **AIstudies**, at `~/AIstudies`.

- Run Python from it: `python ...` once it's active (`source ~/AIstudies/bin/activate`),
  or `~/AIstudies/bin/python ...` without activating.
- Install packages into it with uv: `uv pip install ...` while it's active, or
  `uv pip install --python ~/AIstudies ...` from anywhere. Don't create other venvs
  (`.venv`, `venv`) for this repo, and don't install into the system Python.
- In cloud sessions the environment's setup script builds it (from
  `requirements.txt` plus `tools/html2md`) and activates it in every shell.
  Check with `echo $VIRTUAL_ENV`; if it's empty, activate it as above.
- If `~/AIstudies` doesn't exist (for example on a new computer):
  `uv venv ~/AIstudies && uv pip install --python ~/AIstudies -r requirements.txt -e "tools/html2md[test]"`.

## Ground rules

See `README.md`: no client or work data, no copies of MIT problem sets or
solutions, and converted web pages go to Google Drive, never into git (this repo
is public).

## Compliance docs project

Converting Microsoft Learn docs to markdown for a compliance knowledge base. The plan,
priorities (US healthcare first, then US financial services) and the tiered list of doc
sets are in `notes/compliance-docs-roadmap.md`. Read it before picking the next batch, and
update its "Done" table after each run.
