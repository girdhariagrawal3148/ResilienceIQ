import unittest
from backend.domain import simulate
from backend.imports import read_rows, validate
from backend.store import DATA

class LineSchedule(unittest.TestCase):
    def setUp(self):
        self.rows=read_rows((DATA/"synthetic/shared.json").read_bytes(),"json")

    def test_separate_shifts(self):
        first, second = validate(self.rows, [])
        a,b = (simulate(r,dict(delay=7,failed=[])) for r in (first,second))
        self.assertEqual(a["options"][1]["day"],6)  # Thursday arrival waits until Friday, delivered Sunday
        self.assertEqual(a["options"][1]["inbound"],3)
        self.assertEqual(a["best"]["name"],"Expedite + reschedule")
        self.assertEqual(b["options"][1]["day"],5)
        self.assertEqual(b["best"]["name"],"Expedite shipment")
        self.assertEqual(b["base"]["day"],12)

    def test_overlap_in_one_or_multiple_imports(self):
        self.rows[1]["productionDays"]="Wed Sat"
        with self.assertRaisesRegex(ValueError, "overlapping"):
            validate(self.rows, [])
        with self.assertRaisesRegex(ValueError, "overlapping"):
            validate(self.rows[1:],validate(self.rows[:1],[]))
        del self.rows[0]["productionDays"]
        with self.assertRaisesRegex(ValueError, "overlapping"):
            validate(self.rows[1:],self.rows[:1])

    def test_invalid_calendar(self):
        for invalid in ("","Mon Mon","Monday","Sun mon"):
            with self.assertRaises(ValueError):
                validate([dict(self.rows[0],productionDays=invalid)],[])
