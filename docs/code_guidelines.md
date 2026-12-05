# Code Style

Tool defaults in `pyproject.toml` follow uc-intg-demo: 120 columns, Ruff's E4/E7/E9/F/I
rules, Python 3.11 analysis, strict annotated definitions in mypy, and pytest
looking in `tests` with `intg-yamaha-avr` on its import path. Existing application
code may have lint and typing debt; avoid reformatting unrelated code.

Install and run tools from the lockfile:

```shell
uv sync --locked
uv run --locked ruff check intg-yamaha-avr
uv run --locked ruff format --check intg-yamaha-avr
uv run --locked mypy
uv run --locked pytest
```

Regression tests live under `tests`. Add focused coverage there when appropriate.
The `test`, `lint`, and `typing` groups are included in `dev`; `build` is selected
explicitly for packaging. The original development tools remain available:

```shell
uv run --locked pylint intg-yamaha-avr
uv run --locked flake8 intg-yamaha-avr --count --show-source --statistics
uv run --locked isort intg-yamaha-avr --check --verbose
uv run --locked black intg-yamaha-avr --check --line-length 120
```

Use `uv add --dev TOOL` for new development tools, then commit both the manifest
and lockfile. Format only code you intend to change.
