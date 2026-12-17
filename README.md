# envaudit-cli

Audit a .env file against a required-key schema. Missing keys and empty values are reported; unexpected keys are listed without failing the run.

```sh
python -m src.envaudit .env .env.example
```

Use `--json` for machine-readable output and `--db audit.sqlite3` to append each audit to a SQLite history table.

Tests: `python -m unittest discover -s tests`
