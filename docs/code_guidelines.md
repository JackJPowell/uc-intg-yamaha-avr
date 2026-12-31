# Code Style

Tool defaults in `pyproject.toml` follow uc-intg-demo: 120 columns, Ruff's E4/E7/E9/F/I
rules, Python 3.11 analysis, ty type checking, and pytest
looking in `tests` with `intg-yamaha-avr` on its import path. Existing application
code may have lint and typing debt; avoid reformatting unrelated code.

All ty settings, including the source scope and import path, live in `pyproject.toml`.
The shared build v1.0.1 detects this configuration and runs `ty check`.

Install and run tools using the committed lockfile as the dependency baseline:

```shell
uv sync
uv run ruff check intg-yamaha-avr
uv run ruff format --check intg-yamaha-avr
uv run ty check
uv run pytest
```

Regression tests live under `tests`. Add focused coverage there when appropriate.
The `test`, `lint`, and `typing` groups are included in `dev`; `build` is selected
explicitly for packaging. The original development tools remain available:

```shell
uv run pylint intg-yamaha-avr
uv run flake8 intg-yamaha-avr --count --show-source --statistics
uv run isort intg-yamaha-avr --check --verbose
uv run black intg-yamaha-avr --check --line-length 120
```

Use `uv add --dev TOOL` for new development tools, then commit both the manifest
and lockfile. Format only code you intend to change.

With ucapi-framework 1.14.2, keep initial receiver state loading in
`verify_connection()` so the framework shares the full connection attempt and
cancels it on disconnect. This hook must raise on HTTP, Yamaha API, or initial
status/features request failures: the framework then reports failure instead of
emitting `CONNECTED`. Validate both responses before applying receiver state.
Missing optional feature metadata remains supported for MusicCast speakers;
numeric definitions are discovered when complete metadata becomes available.
Use `driver.run()` after initialization for shutdown
cleanup. Entity `sync_state()` overrides remain necessary: the framework default
does not publish Yamaha state. Request-scoped HTTP sessions close through their
context managers; a `cleanup_resources()` override is only needed if the integration
starts owning longer-lived resources.

The integration uses the default driver handlers for connect, disconnect, standby,
wake, and subscriptions. `StatelessHTTPDevice` maintains logical readiness rather
than a persistent transport or background health monitor. Each command opens its
own HTTP session; no listener, poller, or automatic transport recovery worker is
owned by the integration. Receiver standby is a valid connected power state.
