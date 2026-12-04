import io
import unittest

from backend.uploads import COLUMNS, read_rows


def rows(*records):
    return read_rows(
        io.StringIO(",".join(COLUMNS) + "\n" + "\n".join(records)), {"rows": 0, "anonymous": 0}
    )


class UploadTests(unittest.TestCase):
    def test_bad_identified_row(self):
        with self.assertRaisesRegex(ValueError, "CSV line 2"):
            list(rows("A,S,Item,not-a-number,2011-01-18 10:17,1,12346,UK"))

    def test_anonymous_skipped(self):
        counts = {"rows": 0, "anonymous": 0}
        values = list(
            read_rows(
                io.StringIO(",".join(COLUMNS) + "\nA,S,Item,1,2011-01-18 10:17,1,,UK"), counts
            )
        )
        self.assertEqual((values, counts), ([], {"rows": 1, "anonymous": 1}))

    def test_ambiguous_date(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            list(rows("A,S,Item,1,01/02/2011 10:17,1,12346,UK"))
