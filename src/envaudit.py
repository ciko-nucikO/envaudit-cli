'''Audit .env files against a required-key schema.'''

from __future__ import annotations

from dataclasses import dataclass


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


def read_env(path):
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
