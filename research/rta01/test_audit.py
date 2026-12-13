import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from audit import expand, write


class AuditTest(unittest.TestCase):
    def test_delta_clock(self):
        run = dict(time0=4, dt=[0, 3], texts=["甲", "", "乙"])
        self.assertEqual(list(expand(run)), [[4,"甲"], [4,""], [7,"乙"]])

    def test_invalid(self):
        for dt in ([], [-1], [1,2]):
            with self.assertRaises(ValueError):
                list(expand(dict(time0=0, dt=dt, args=["a","b"])))

    def test_no_overwrite_or_credentials(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"out"
            with self.assertRaises(ValueError):
                write(path, {"Authorization":"example"})
            write(path, {})
            with self.assertRaises(FileExistsError):
                write(path, {})


if __name__ == "__main__":
    unittest.main()
