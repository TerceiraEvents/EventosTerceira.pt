"""Fixtures for the public What’s On website query and displayed dates."""
from __future__ import annotations

import copy
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
import ingest_whatson_azores as portal
from ingest_health import SourceError, SourceHealth

RELATED = {"island": {"_title": {"all": "Terceira"}},
           "other": {"_title": {"all": "São Miguel"}},
           "category": {"_title": {"all": "Música"}}}


def event_record():
    return {"id": "event", "_title": {"all": "Concerto de teste"},
            "_slug": {"all": "concerto"}, "ref_local": "island", "ref_category": "category",
            "text_venue": {"all": "Teatro Angrense"},
            "text_display_date": {"all": "30 de outubro de 2026"},
            "text_description": {"all": "<p>30 de outubro</p><p>21h30. Entrada livre.</p>"},
            "datetime_start_date": "2026-09-23T08:50:37.575Z",
            "datetime_end_date": "2026-10-30T00:00:00.000Z"}


class WhatsonPortalTests(unittest.TestCase):
    def test_uses_published_date_and_portuguese_venue(self):
        event = portal.parse_record(event_record(), RELATED)[0]
        self.assertEqual(event["date"], dt.date(2026, 10, 30))
        self.assertEqual(event["time"], "21:30")
        self.assertEqual(event["venue"], "Teatro Angrense")
        self.assertEqual(event["tags"], ["live-music", "free"])

    def test_three_discrete_concerts_have_distinct_dates_and_uids(self):
        item = event_record()
        item["text_display_date"] = {"all": "16 de janeiro, 13 de março e 17 de abril de 2027 | 21:00"}
        events = portal.parse_record(item, RELATED)
        self.assertEqual([event["date"] for event in events], [dt.date(2027, 1, 16), dt.date(2027, 3, 13), dt.date(2027, 4, 17)])
        self.assertEqual(len({event["source_uid"] for event in events}), 3)
        self.assertTrue(all("end_date" not in event for event in events))

    def test_end_only_listing_requires_a_verified_start(self):
        item = event_record()
        item["text_display_date"] = {"all": "Até 23 de novembro de 2026"}
        with self.assertRaises(SourceError):
            portal.parse_record(item, RELATED)
        known = [{"name": "Concerto de teste", "date": dt.date(2026, 8, 31)}]
        event = portal.parse_record(item, RELATED, known)[0]
        self.assertEqual(event["date"], dt.date(2026, 8, 31))
        self.assertEqual(event["end_date"], dt.date(2026, 11, 23))

    def test_unknown_end_only_listing_is_rejected_with_warning_without_failing_batch(self):
        regular = event_record()
        end_only = event_record()
        end_only.update(
            id="end-only",
            _title={"all": "Vitrine de teste"},
            _slug={"all": "vitrine-de-teste"},
            text_display_date={"all": "Até 23 de novembro de 2026"},
        )
        health = SourceHealth("test")
        with patch.object(portal, "fetch_records", return_value=([regular, end_only], RELATED)):
            events = portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), health)
        self.assertEqual([event["name"] for event in events], ["Concerto de teste"])
        self.assertEqual((health.local, health.parsed, health.rejected), (2, 1, 1))
        self.assertEqual(health.errors, [])
        self.assertEqual(len(health.warnings), 1)
        self.assertIn("Vitrine de teste", health.warnings[0])

        with tempfile.TemporaryDirectory() as tmp:
            path, report = Path(tmp) / "events.yml", Path(tmp) / "health.json"
            path.write_text("[]\n", encoding="utf-8")

            def fake_fetch(run_health):
                run_health.listed += 2
                return [regular, end_only], RELATED

            with patch.object(portal, "fetch_records", side_effect=fake_fetch), patch.object(
                sys,
                "argv",
                [
                    "ingest_whatson_azores",
                    "--dry-run",
                    "--yaml-path",
                    str(path),
                    "--health-report",
                    str(report),
                    "--today",
                    "2026-10-10",
                ],
            ), contextlib.redirect_stdout(io.StringIO()):
                exit_code = portal.main()
            self.assertEqual(exit_code, 0)
            status = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "healthy")
        self.assertEqual((status["listed"], status["local"], status["parsed"], status["rejected"]), (2, 2, 1, 1))
        self.assertEqual(status["candidates"], 1)
        self.assertEqual(status["errors"], [])
        self.assertEqual(len(status["warnings"]), 1)
        self.assertIn("Vitrine de teste", status["warnings"][0])

    def test_other_per_record_errors_remain_fatal_with_end_only_warning(self):
        regular = event_record()
        end_only = event_record()
        end_only.update(
            id="end-only",
            _title={"all": "Vitrine de teste"},
            _slug={"all": "vitrine-de-teste"},
            text_display_date={"all": "Até 23 de novembro de 2026"},
        )
        bad_date = event_record()
        bad_date.update(
            id="bad-date",
            _title={"all": "Evento sem data"},
            _slug={"all": "evento-sem-data"},
            text_display_date={"all": "em breve"},
        )
        health = SourceHealth("test")
        with patch.object(portal, "fetch_records", return_value=([regular, end_only, bad_date], RELATED)), \
             self.assertRaises(SourceError) as caught:
            portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), health)
        self.assertIn("Evento sem data", str(caught.exception))
        self.assertNotIn("Vitrine de teste", str(caught.exception))
        self.assertEqual((health.local, health.parsed, health.rejected), (3, 1, 2))
        self.assertEqual(len(health.warnings), 1)
        self.assertIn("Vitrine de teste", health.warnings[0])

        with tempfile.TemporaryDirectory() as tmp:
            path, report = Path(tmp) / "events.yml", Path(tmp) / "health.json"
            path.write_text("[]\n", encoding="utf-8")
            with patch.object(portal, "fetch_records", return_value=([regular, bad_date], RELATED)), patch.object(
                sys,
                "argv",
                [
                    "ingest_whatson_azores",
                    "--dry-run",
                    "--yaml-path",
                    str(path),
                    "--health-report",
                    str(report),
                    "--today",
                    "2026-10-10",
                ],
            ), contextlib.redirect_stdout(io.StringIO()):
                exit_code = portal.main()
            self.assertEqual(exit_code, 1)
            status = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "degraded")
        self.assertEqual(len(status["errors"]), 1)
        self.assertIn("Evento sem data", status["errors"][0])

    def test_known_end_only_listing_discovers_without_warning(self):
        end_only = event_record()
        end_only.update(
            id="known-end-only",
            _title={"all": "Mostra conhecida"},
            _slug={"all": "mostra-conhecida"},
            text_display_date={"all": "Até 23 de novembro de 2026"},
        )
        health = SourceHealth("test", known_events=[{"name": "Mostra conhecida", "date": dt.date(2026, 8, 31)}])
        with patch.object(portal, "fetch_records", return_value=([end_only], RELATED)):
            events = portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), health)
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0]["date"], events[0]["end_date"]), (dt.date(2026, 8, 31), dt.date(2026, 11, 23)))
        self.assertEqual((health.local, health.parsed, health.rejected), (1, 1, 0))
        self.assertEqual(health.warnings, [])
        self.assertEqual(health.errors, [])

        with tempfile.TemporaryDirectory() as tmp:
            path, report = Path(tmp) / "events.yml", Path(tmp) / "health.json"
            path.write_text(
                "- date: 2026-08-31\n"
                "  name: \"Mostra conhecida\"\n"
                "  venue: \"Teatro Angrense\"\n"
                "  source_url: \"https://whatson.azores.gov.pt/evento/mostra-conhecida/\"\n",
                encoding="utf-8",
            )
            with patch.object(portal, "fetch_records", return_value=([end_only], RELATED)), patch.object(
                sys,
                "argv",
                [
                    "ingest_whatson_azores",
                    "--dry-run",
                    "--yaml-path",
                    str(path),
                    "--health-report",
                    str(report),
                    "--today",
                    "2026-10-10",
                ],
            ), contextlib.redirect_stdout(io.StringIO()):
                exit_code = portal.main()
            self.assertEqual(exit_code, 0)
            status = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "healthy")
        self.assertEqual((status["parsed"], status["rejected"], status["duplicates"]), (1, 0, 1))
        self.assertEqual(status["warnings"], [])
        self.assertEqual(status["errors"], [])

    def test_island_filter_uses_reference_not_title_mentions(self):
        local = event_record()
        other = copy.deepcopy(local)
        other.update(id="other-event", ref_local="other", _title={"all": "Artista da Terceira em São Miguel"})
        health = SourceHealth("test")
        with patch.object(portal, "fetch_records", return_value=([local, other], RELATED)):
            result = portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), health)
        self.assertEqual(len(result), 1)
        self.assertEqual(health.local, 1)

    def test_all_pages_are_fetched(self):
        health = SourceHealth("test")
        structure = {"hash": 123, "repeaters": {portal.REPEATER_ID: {"pagination": {"enabled": True}}}}
        a, b = event_record(), event_record()
        b["id"] = "second"
        responses = [b"window.BndLyrStruct = " + json.dumps(structure).encode() + b";",
                     json.dumps({"page": 1, "totalPages": 2, "items": [a], "related": RELATED}).encode(),
                     json.dumps({"page": 2, "totalPages": 2, "items": [b], "related": RELATED}).encode()]
        with patch.object(health, "fetch", side_effect=responses) as fetch:
            items, related = portal.fetch_records(health)
            self.assertEqual([item["id"] for item in items], ["event", "second"])
            self.assertEqual(fetch.call_args_list[2].args[1]["repeater"]["page"], 2)
        self.assertEqual(health.listed, 2)
        self.assertEqual(related, RELATED)

    def tied_end_date_server(self, honors_tie_break):
        """Fake query endpoint whose tied end dates reorder between page requests."""
        structure = {"hash": 123, "repeaters": {portal.REPEATER_ID: {
            "pagination": {"enabled": True},
            "sorts": [{"attr": "datetime_end_date", "direction": "asc"}]}}}
        records = {name: dict(event_record(), id=name) for name in "abcde"}
        stable = [["a", "b"], ["c", "d"], ["e"]]
        shifted = [["a", "b"], ["b", "c"], ["d", "e"]]
        sorts_seen = []

        def fetch(url, payload=None):
            if payload is None:
                return b"window.BndLyrStruct = " + json.dumps(structure).encode() + b";"
            sorts = payload["repeater"]["sorts"]
            sorts_seen.append(sorts)
            has_tie_break = any(sort["attr"] == "id" for sort in sorts)
            pages = stable if has_tie_break and honors_tie_break else shifted
            page = payload["repeater"]["page"]
            return json.dumps({"page": page, "totalPages": 3, "related": RELATED,
                               "items": [records[name] for name in pages[page - 1]]}).encode()

        return fetch, sorts_seen

    def test_record_id_breaks_ties_in_the_end_date_sort(self):
        fetch, sorts_seen = self.tied_end_date_server(honors_tie_break=True)
        health = SourceHealth("test")
        with patch.object(health, "fetch", side_effect=fetch):
            items, _ = portal.fetch_records(health)
        self.assertEqual([item["id"] for item in items], list("abcde"))
        self.assertEqual(len(sorts_seen), 3)
        for sorts in sorts_seen:
            self.assertEqual(sorts, [{"attr": "datetime_end_date", "direction": "asc"},
                                     {"attr": "id", "direction": "asc"}])

    def test_records_repeated_despite_the_tie_break_still_fail(self):
        fetch, _ = self.tied_end_date_server(honors_tie_break=False)
        health = SourceHealth("test")
        with patch.object(health, "fetch", side_effect=fetch), \
             self.assertRaisesRegex(SourceError, "repeated record"):
            portal.fetch_records(health)

    def test_invalid_empty_repeated_and_truncated_pages_fail(self):
        structure = {"hash": 123, "repeaters": {portal.REPEATER_ID: {"pagination": {"enabled": True}}}}
        cases = [
            {"page": 1, "totalPages": 1, "items": []},
            {"page": 2, "totalPages": 1, "items": [event_record()]},
            {"page": 1, "totalPages": 999, "items": [event_record()]},
            {"page": 1, "totalPages": 1, "items": [event_record(), event_record()]},
            {"error": "forbidden"},
        ]
        for response in cases:
            with self.subTest(response=response), patch.object(SourceHealth, "fetch", side_effect=[
                b"window.BndLyrStruct = " + json.dumps(structure).encode() + b";", json.dumps(response).encode()
            ]), self.assertRaises(SourceError):
                portal.fetch_records(SourceHealth("test"))

    def test_recognized_empty_source_succeeds(self):
        health = SourceHealth("test")
        with patch.object(portal, "fetch_records", return_value=([], {})):
            self.assertEqual(portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), health), [])

    def test_incomplete_local_record_fails_instead_of_disappearing(self):
        item = event_record()
        item["text_display_date"] = {"all": "em breve"}
        with patch.object(portal, "fetch_records", return_value=([item], RELATED)), self.assertRaises(SourceError):
            portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), SourceHealth("test"))

    def test_missing_or_unknown_island_reference_fails(self):
        for value in (None, "unknown"):
            item = event_record()
            item["ref_local"] = value
            with self.subTest(value=value), patch.object(portal, "fetch_records", return_value=([item], RELATED)), self.assertRaises(SourceError):
                portal.discover_events(dt.date(2026, 10, 1), dt.date(2027, 1, 1), SourceHealth("test"))

    def test_stale_cms_year_is_flagged(self):
        item = event_record()
        item["text_display_date"] = {"all": "30 de outubro"}
        item["datetime_end_date"] = "2026-07-15T00:00:00Z"
        with self.assertRaises(SourceError):
            portal.parse_record(item, RELATED)

    def test_semicolon_separated_sessions_become_distinct_events(self):
        item = event_record()
        item["_title"] = {"all": "Hora do Conto"}
        item["text_display_date"] = {"all": "31 de outubro; 7, 14, 21 e 28 de novembro; 5, 12, 19 e 26 de dezembro"}
        item["text_description"] = {"all": "<p>🕒 De acordo com a programação</p>"}
        item["datetime_end_date"] = "2026-12-26T23:45:20.000Z"
        events = portal.parse_record(item, RELATED)
        self.assertEqual([event["date"] for event in events], [
            dt.date(2026, 10, 31), dt.date(2026, 11, 7), dt.date(2026, 11, 14), dt.date(2026, 11, 21),
            dt.date(2026, 11, 28), dt.date(2026, 12, 5), dt.date(2026, 12, 12), dt.date(2026, 12, 19),
            dt.date(2026, 12, 26)])
        self.assertEqual(len({event["source_uid"] for event in events}), 9)
        self.assertTrue(all("end_date" not in event and event["time"] is None for event in events))


if __name__ == "__main__":
    unittest.main()
