"""Unit tests for Ticketline multi-query discovery and Terceira filtering."""

from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import ingest_ticketline


class TicketlineDiscoveryTests(unittest.TestCase):
    def test_fetch_all_listing_urls_dedupes_and_preserves_district_flag(self):
        pages = {
            ingest_ticketline.LISTING_URL: [
                "https://www.ticketline.pt/evento/mega-reveillon-2027-110256",
            ],
            "https://www.ticketline.pt/pesquisa?query=Angra+do+Heroismo": [
                "https://www.ticketline.pt/evento/mega-reveillon-2027-110256",
                "https://www.ticketline.pt/evento/angracomvida-rita-guerra-110181",
            ],
            "https://www.ticketline.pt/pesquisa?query=Praia+da+Vitoria": RuntimeError("timeout"),
        }

        def fake_fetch(url):
            value = pages[url]
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(ingest_ticketline, "fetch_listing_urls", side_effect=fake_fetch):
            entries, failed = ingest_ticketline.fetch_all_listing_urls(list(pages))

        self.assertEqual(failed, 1)
        self.assertEqual(
            entries,
            [
                ("https://www.ticketline.pt/evento/mega-reveillon-2027-110256", True),
                ("https://www.ticketline.pt/evento/angracomvida-rita-guerra-110181", False),
            ],
        )

    def test_is_terceira_event_accepts_terceira_venues_and_rejects_mainland(self):
        self.assertTrue(
            ingest_ticketline.is_terceira_event(
                {
                    "name": "ANGRACOMVIDA: RITA GUERRA",
                    "venue": "C.C.C. Angra Do Heroísmo - Grande Auditório",
                    "address": "",
                    "description": "",
                }
            )
        )
        self.assertTrue(
            ingest_ticketline.is_terceira_event(
                {
                    "name": "Concertos Únicos: Luís Trigacheiro",
                    "venue": "Auditório do Ramo Grande",
                    "address": "",
                    "description": "",
                }
            )
        )
        self.assertFalse(
            ingest_ticketline.is_terceira_event(
                {
                    "name": "IGREJA DO CARMO | CASA ESCONDIDA",
                    "venue": "Igreja do Carmo",
                    "address": "Tavira",
                    "description": "Visita guiada em Tavira.",
                }
            )
        )

    def test_parse_event_page_handles_cccah_listing(self):
        html = """
        <html><head>
        <meta property="og:title" content="ANGRACOMVIDA: RITA GUERRA" />
        <meta property="og:description" content="Venda de bilhetes de concertos, espectáculos, teatro, musicais, exposições e experiências. Concerto no CCCAH." />
        <meta property="og:url" content="https://www.ticketline.pt/evento/angracomvida-rita-guerra-110181" />
        </head><body>
        <div itemtype="http://schema.org/Event">
          <meta itemprop="startDate" content="2027-01-30T21:30" />
          <div itemtype="http://schema.org/Place">
            <span itemprop="name">C.C.C. Angra Do Heroísmo - Grande Auditório</span>
          </div>
        </div>
        </body></html>
        """
        event = ingest_ticketline.parse_event_page(
            "https://www.ticketline.pt/evento/angracomvida-rita-guerra-110181", html
        )
        self.assertIsNotNone(event)
        self.assertEqual(event["source_uid"], "110181@ticketline.pt")
        self.assertEqual(event["time"], "21:30")
        self.assertTrue(ingest_ticketline.is_terceira_event(event))


if __name__ == "__main__":
    unittest.main()
