from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.interface import ModuleRegistry
from database import ContractRepository, Database
from modules.contracts import ContractModule
from services.output import OutputService
from services.pdf_backend import PdfBackendError, load_fpdf2


class TestPdfHardening(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ah_pdf_hardening_"))
        self.db = Database(str(self.tmp / "app.db"))
        self.registry = ModuleRegistry()
        self.registry.register(ContractModule(
            ContractRepository(self.db), OutputService(str(self.tmp / "out"))))
        created = self.registry.dispatch("contracts.add", {
            "name": "Streaming", "category": "streaming", "provider": "Video GmbH",
            "start_date": "2025-01-01", "minimum_term_months": 1,
            "notice_period_months": 1, "auto_renew_months": 1,
            "monthly_cost": 12.99,
        })
        self.assertNotIn("error", created)
        self.contract_id = self.registry.dispatch("contracts.list", {})["contracts"][0]["id"]

    def tearDown(self) -> None:
        self.db.close()
        shutil.rmtree(self.tmp)

    def test_pdf_backend_rejects_legacy_api(self) -> None:
        class LegacyFpdf:
            def cell(self, txt=""):
                return None

            def multi_cell(self, txt=""):
                return None

        with mock.patch("fpdf.FPDF", LegacyFpdf):
            with self.assertRaises(PdfBackendError):
                load_fpdf2()

    def test_cancellation_keeps_letter_and_email_when_pdf_fails(self) -> None:
        with mock.patch("services.pdf_backend.load_fpdf2",
                        side_effect=PdfBackendError("fpdf2 fehlt")):
            result = self.registry.dispatch("contracts.generate_cancellation", {
                "contract_id": self.contract_id,
                "sender_name": "Max Mustermann",
                "sender_address": "Musterweg 1",
                "sender_city": "Berlin",
                "recipient_email": "kunde@example.com",
                "channel": "both",
            })

        self.assertNotIn("error", result)
        self.assertIn("letter_text", result)
        self.assertIn("affiliate_suggestions", result)
        self.assertIn("pdf_error", result)
        self.assertIn("email_draft_path", result)
        self.assertEqual(result["status"], "Kuendigungsschreiben erstellt (mit Einschränkungen)")
        self.assertTrue(Path(result["email_draft_path"]).exists())


if __name__ == "__main__":
    unittest.main()
