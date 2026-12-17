# Repository Guidelines

## Project Layout

- `app/auth/`, `app/library/`, and `app/streaming/` contain the main app features.
- `app/integrations/` contains Telegram and TMDB integrations.
- `app/templates/` and `app/static/` contain the Flask UI assets.
- `tests/` contains the `unittest` suite.
- `app/__init__.py` creates the Flask app; `app/app.py` starts it.

## Common Commands

- `uv sync` installs dependencies from `uv.lock`.
- `uv run tg-ui` starts the app.
- `uv run python -m unittest discover -s tests` runs tests.

## Project Conventions

- Use four spaces for Python indentation and `snake_case` for Python names.
- Put feature logic in its matching `app/` package.
- Name tests `test_*.py` and test methods `test_*`.
- Tests use `unittest` and should not need live Telegram or TMDB credentials.
