# Recommend uv for fresh plugin projects

Owner request: recommend uv first for new projects, add a first-class public uv
project guide, and preserve the pip/venv guide. Test actual uv init, uv add --dev
pytest pytest-jira-xray-plus, and uv run pytest against public 1.0.0 in a clean
project, with independent offline case plans and stable IDs. Explain .venv,
uv.lock, supported Python and existing projects. Use official Astral references.

Documentation and validation only: no runtime, version, dependency, workflow,
permissions, tag or PyPI publication changes. No migration guide or live Jira.
Preserve PR42/47 and previous evidence. All five profiles, actual uv commands,
independent review and exact-head CI precede protected PR merge. Publish reviewed
site only through the existing Pages flow, verify staged and live bytes, then stop.
