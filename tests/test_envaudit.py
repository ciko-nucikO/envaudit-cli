import unittest

from src.envaudit import EnvParseError, audit, format_text, parse_env_text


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
