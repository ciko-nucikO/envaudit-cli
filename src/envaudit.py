'''Audit .env files against a required-key schema.'''

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class EnvParseError(ValueError):
    '''Raised when a line cannot be read as KEY=VALUE.'''


@dataclass(frozen=True)
class AuditResult:
    missing: tuple[str, ...]
    empty: tuple[str, ...]
    unexpected: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.missing and not self.empty


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in (chr(39), chr(34)):
        return value[1:-1]
    return value


def parse_env_text(text: str, source: str = '<text>') -> dict[str, str]:
    entries: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:].lstrip()
        if '=' not in line:
            raise EnvParseError(f'{source}:{number}: expected KEY=VALUE')
        key, value = line.split('=', 1)
        key = key.strip()
        if not key:
            raise EnvParseError(f'{source}:{number}: empty key')
        entries[key] = _unquote(value.strip())
    return entries


def read_env(path: Path) -> dict[str, str]:
    return parse_env_text(path.read_text(encoding='utf-8'), str(path))


def audit(actual: dict[str, str], required: dict[str, str]) -> AuditResult:
    missing = tuple(sorted(key for key in required if key not in actual))
    empty = tuple(
        sorted(key for key in required if key in actual and actual[key].strip() == '')
    )
    unexpected = tuple(sorted(key for key in actual if key not in required))
    return AuditResult(missing=missing, empty=empty, unexpected=unexpected)


def format_text(result: AuditResult) -> str:
    lines: list[str] = []
    for key in result.missing:
        lines.append(f'missing: {key}')
    for key in result.empty:
        lines.append(f'empty: {key}')
    for key in result.unexpected:
        lines.append(f'unexpected: {key}')
    if not lines:
        return 'ok' + chr(10)
    return chr(10).join(lines) + chr(10)


def result_payload(result: AuditResult) -> dict[str, object]:
    return {
        'ok': result.ok,
        'missing': list(result.missing),
        'empty': list(result.empty),
        'unexpected': list(result.unexpected),
    }


def open_history(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute(
        '''
        CREATE TABLE IF NOT EXISTS audit_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actual_path TEXT NOT NULL,
            schema_path TEXT NOT NULL,
            missing_count INTEGER NOT NULL,
            empty_count INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
        '''
    )
    connection.commit()
    return connection


def record_run(
    connection: sqlite3.Connection,
    actual_path: Path,
    schema_path: Path,
    result: AuditResult,
) -> None:
    connection.execute(
        'INSERT INTO audit_runs (actual_path, schema_path, missing_count, empty_count, created_at) VALUES (?, ?, ?, ?, ?)',
        (
            str(actual_path),
            str(schema_path),
            len(result.missing),
            len(result.empty),
            datetime.now(timezone.utc).isoformat(timespec='seconds'),
        ),
    )
    connection.commit()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='envaudit',
        description='Compare an env file with a required-key schema.',
    )
    parser.add_argument('actual', type=Path, help='env file to check')
    parser.add_argument('schema', type=Path, help='schema file, usually .env.example')
    parser.add_argument('--json', action='store_true', help='emit JSON instead of text')
    parser.add_argument('--db', type=Path, help='record the run in a SQLite database')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        actual = read_env(args.actual)
        required = read_env(args.schema)
    except (OSError, EnvParseError) as exc:
        print(f'envaudit: {exc}', file=sys.stderr)
        return 2

    result = audit(actual, required)
    if args.db is not None:
        try:
            connection = open_history(args.db)
        except sqlite3.Error as exc:
            print(f'envaudit: cannot open history: {exc}', file=sys.stderr)
            return 2
        try:
            record_run(connection, args.actual, args.schema, result)
        except sqlite3.Error as exc:
            print(f'envaudit: cannot record history: {exc}', file=sys.stderr)
            return 2
        finally:
            connection.close()

    if args.json:
        print(json.dumps(result_payload(result), indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_text(result))
    return 0 if result.ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
