"""Verify CMAH source_uid dedup does not suppress reused WordPress IDs a year apart."""

from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import icalendar
import ingest_cmah


SAMPLE_ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//CMAH//Test//PT
BEGIN:VEVENT
UID:1546@angradoheroismo.pt
DTSTART:20271113T213000
DTEND:20271113T223000
SUMMARY:Concerto: Angra Convida – Alcoolémia – 35 anos – Não Há Tretas
LOCATION:Centro Cultural e de Congressos de Angra do Heroísmo, Canada Nova, Angra do Heroísmo
URL:https://angradoheroismo.pt/evento/concerto-angra-convida-alcoolemia/
CATEGORIES:Música
END:VEVENT
END:VCALENDAR
"""


class CmahUidReuseTests(unittest.TestCase):
    def test_reused_uid_far_from_stored_date_is_not_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            yaml_path = Path(tmp) / "special_events.yml"
            yaml_path.write_text(
                "- date: 2026-10-17\n"
                '  name: "Concerto: Angra Convida Alcoolémia — 30 anos"\n'
                '  venue: "Centro Cultural e de Congressos de Angra do Heroísmo"\n'
                '  source_uid: "1546@angradoheroismo.pt"\n'
                "  tags:\n"
                "  - live-music\n",
                encoding="utf-8",
            )
            cal = icalendar.Calendar.from_ical(SAMPLE_ICS)
            with (
                mock.patch.object(ingest_cmah, "fetch_ical", return_value=cal),
                mock.patch.object(ingest_cmah, "dt") as mock_dt,
                mock.patch.object(
                    sys,
                    "argv",
                    ["ingest_cmah.py", "--dry-run", "--yaml-path", str(yaml_path)],
                ),
            ):
                mock_dt.date.today.return_value = dt.date(2026, 12, 26)
                mock_dt.date = dt.date
                mock_dt.datetime = dt.datetime
                mock_dt.timedelta = dt.timedelta
                mock_dt.time = dt.time
                with mock.patch("sys.stdout") as fake_out:
                    rc = ingest_cmah.main()
            self.assertEqual(rc, 0)
            written = "".join(call.args[0] for call in fake_out.write.call_args_list)
            self.assertIn("2027-11-13", written)
            self.assertIn("Alcoolémia", written)

    def test_same_uid_within_30_days_still_dedups(self):
        with tempfile.TemporaryDirectory() as tmp:
            yaml_path = Path(tmp) / "special_events.yml"
            yaml_path.write_text(
                "- date: 2027-11-10\n"
                '  name: "Other title for same rescheduled event"\n'
                '  venue: "Centro Cultural e de Congressos de Angra do Heroísmo"\n'
                '  source_uid: "1546@angradoheroismo.pt"\n'
                "  tags:\n"
                "  - live-music\n",
                encoding="utf-8",
            )
            cal = icalendar.Calendar.from_ical(SAMPLE_ICS)
            with (
                mock.patch.object(ingest_cmah, "fetch_ical", return_value=cal),
                mock.patch.object(
                    sys,
                    "argv",
                    ["ingest_cmah.py", "--dry-run", "--yaml-path", str(yaml_path)],
                ),
            ):
                with mock.patch("sys.stdout") as fake_out:
                    rc = ingest_cmah.main()
            self.assertEqual(rc, 0)
            written = "".join(call.args[0] for call in fake_out.write.call_args_list)
            self.assertEqual(written, "")


if __name__ == "__main__":
    unittest.main()
