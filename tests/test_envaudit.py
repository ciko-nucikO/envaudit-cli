import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from src.envaudit import (
    EnvParseError,
    audit,
    format_text,
    main,
    open_history,
    parse_env_text,
    record_run,
    result_payload,
)


class ParseEnvTextTest(unittest.TestCase):
    def test_comments_exports_and_quotes(self):
        text = '''# comment

export TOKEN='abc'
PLAIN=value
'''
        self.assertEqual(parse_env_text(text), {'TOKEN': 'abc', 'PLAIN': 'value'})

    def test_rejects_line_without_equals(self):
        with self.assertRaises(EnvParseError):
            parse_env_text('NOT_AN_ASSIGNMENT', 'sample.env')

    def test_rejects_empty_key(self):
        with self.assertRaises(EnvParseError):
            parse_env_text('=value', 'sample.env')


class AuditTest(unittest.TestCase):
    def test_reports_missing_and_empty(self):
        result = audit({'A': '', 'C': 'set'}, {'A': '', 'B': '', 'C': ''})
        self.assertEqual(result.missing, ('B',))
        self.assertEqual(result.empty, ('A',))
        self.assertEqual(result.unexpected, ())
        self.assertFalse(result.ok)

    def test_unexpected_keys_do_not_fail(self):
        result = audit({'A': 'x', 'EXTRA': 'y'}, {'A': ''})
        self.assertTrue(result.ok)
        self.assertEqual(result.unexpected, ('EXTRA',))

    def test_format_text(self):
        result = audit({'A': ''}, {'A': '', 'B': ''})
        self.assertEqual(format_text(result).splitlines(), ['missing: B', 'empty: A'])

    def test_payload(self):
        result = audit({'A': ''}, {'A': ''})
        self.assertEqual(result_payload(result)['empty'], ['A'])


class HistoryTest(unittest.TestCase):
    def test_records_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / 'audit.sqlite3'
            connection = open_history(db_path)
            try:
                record_run(connection, Path('a.env'), Path('schema.env'), audit({}, {'A': ''}))
                row = connection.execute(
                    'SELECT actual_path, missing_count, empty_count FROM audit_runs'
                ).fetchone()
            finally:
                connection.close()
        self.assertEqual(row[0], 'a.env')
        self.assertEqual(row[1], 1)
        self.assertEqual(row[2], 0)


class CliTest(unittest.TestCase):
    def _write_pair(self, tmp: str, actual_text: str, schema_text: str) -> tuple[Path, Path]:
        root = Path(tmp)
        actual = root / '.env'
        schema = root / '.env.example'
        actual.write_text(actual_text, encoding='utf-8')
        schema.write_text(schema_text, encoding='utf-8')
        return actual, schema

    def test_exit_code_zero_when_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            actual, schema = self._write_pair(tmp, 'A=1' + chr(10), 'A=' + chr(10))
            out = io.StringIO()
            with redirect_stdout(out):
                code = main([str(actual), str(schema)])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), 'ok' + chr(10))

    def test_json_output_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            actual, schema = self._write_pair(tmp, 'A=' + chr(10), 'A=' + chr(10) + 'B=' + chr(10))
            out = io.StringIO()
            with redirect_stdout(out):
                code = main([str(actual), str(schema), '--json'])
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 1)
        self.assertFalse(payload['ok'])
        self.assertEqual(payload['missing'], ['B'])

    def test_missing_file_exits_two(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(['missing.env', 'missing.schema'])
        self.assertEqual(code, 2)
        self.assertIn('envaudit:', err.getvalue())
