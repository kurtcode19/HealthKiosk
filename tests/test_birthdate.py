"""Typed DD / MM / YYYY registration fields -> YYYY-MM-DD."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import parse_birthdate

assert parse_birthdate("05", "02", "1995") == "1995-02-05"
assert parse_birthdate("5", "2", "1995") == "1995-02-05"
assert parse_birthdate(" 31 ", " 12 ", "2000") == "2000-12-31"
assert parse_birthdate("31", "12", "999") is None          # too early
assert parse_birthdate("29", "02", "2023") is None          # not a leap year
assert parse_birthdate("32", "01", "2000") is None          # bad day
assert parse_birthdate("1", "13", "2000") is None           # bad month
assert parse_birthdate("abc", "1", "2000") is None          # not a number
assert parse_birthdate("", "", "") is None                  # empty fields

print("test_birthdate: ok")
