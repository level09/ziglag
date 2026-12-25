import io
import re
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import stk
from pypdf import PdfReader

from ziglag.app import extensions
from ziglag.invoicing.models import BusinessSettings, Client, Invoice, InvoiceItem
from ziglag.invoicing.pdf import _build_pdf
from ziglag.invoicing.presentation import TEMPLATES, tax_statement
from ziglag.invoicing.views import (
    business_profile_missing,
    invoice_archive_path,
    invoice_archive_relative_path,
    resolve_invoice_archive,
)
from ziglag.settings import Config

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestConfig(stk.TestingConfig, Config):
    pass


def valid_invoice(treatment="standard"):
    invoice = Invoice(
        user_id=1,
        invoice_number="TEST0001",
        from_name="Example Studio",
        from_address="Example Street 1\n10115 Berlin",
        from_tax_number="12/345/67890",
        from_vat_id="DE123456789",
        client_vat_id="PL1234567890",
        service_date_from=date(2026, 7, 1),
        service_date_to=date(2026, 7, 31),
        tax_treatment=treatment,
        template_key="precision",
        tax_rate=Decimal("19"),
    )
    invoice.client = Client(
        user_id=1, name="Example Client", address_line1="Client Street 2"
    )
    invoice.items = [
        InvoiceItem(description="Software development", quantity=1, unit_price=100)
    ]
    return invoice


class InvoiceValidationTests(unittest.TestCase):
    def test_complete_business_profile_has_no_missing_fields(self):
        settings = BusinessSettings(
            business_name="Example GmbH",
            address_line1="Musterstraße 1",
            tax_number="12/345/67890",
        )
        self.assertEqual(business_profile_missing(settings), [])

    def test_supplier_snapshot_refreshes_legacy_draft(self):
        settings = BusinessSettings(
            business_name="Example GmbH",
            address_line1="Musterstraße 1",
            tax_number="12/345/67890",
        )
        invoice = Invoice(from_name="", from_address="", from_tax_number="")
        invoice.snapshot_supplier(settings)
        self.assertEqual(invoice.from_name, "Example GmbH")
        self.assertEqual(invoice.from_address, "Musterstraße 1")
        self.assertEqual(invoice.from_tax_number, "12/345/67890")

    def test_next_invoice_number_is_editable_and_positive(self):
        settings = BusinessSettings(invoice_next_number=1)
        settings.from_dict({"invoice_next_number": "68"})
        self.assertEqual(settings.invoice_next_number, 68)
        with self.assertRaises(ValueError):
            settings.from_dict({"invoice_next_number": 0})

    def test_share_links_rotate_expire_and_revoke(self):
        invoice = Invoice()
        now = datetime.now()
        first = invoice.rotate_share_token(now)
        second = invoice.rotate_share_token(now)
        self.assertNotEqual(first, second)
        self.assertTrue(invoice.share_is_active(now + timedelta(days=29)))
        self.assertFalse(invoice.share_is_active(now + timedelta(days=30)))
        invoice.revoke_share_token()
        self.assertFalse(invoice.share_is_active(now))

    def test_ensure_share_token_reuses_active_link(self):
        invoice = Invoice()
        now = datetime.now()
        first = invoice.ensure_share_token(now)
        self.assertEqual(invoice.ensure_share_token(now + timedelta(days=1)), first)
        self.assertNotEqual(invoice.ensure_share_token(now + timedelta(days=31)), first)

    def test_manual_invoice_number_via_from_dict(self):
        invoice = Invoice()
        invoice.from_dict({"invoice_number": " INV0042 "})
        self.assertEqual(invoice.invoice_number, "INV0042")
        invoice.from_dict({"invoice_number": ""})
        self.assertEqual(invoice.invoice_number, "INV0042")

    def test_service_period_end_without_start_is_validation_error(self):
        invoice = valid_invoice()
        invoice.service_date_from = None
        self.assertIn("Service date is required", invoice.validate_for_issue())

    def test_draft_dates_can_be_cleared(self):
        invoice = valid_invoice()
        invoice.due_date = date(2026, 8, 15)
        invoice.from_dict({"service_date_from": "", "due_date": None})
        self.assertIsNone(invoice.service_date_from)
        self.assertIsNone(invoice.due_date)
        self.assertIn("Service date is required", invoice.validate_for_issue())

    def test_archive_paths_are_relative_and_contained(self):
        self.assertEqual(
            invoice_archive_relative_path(1, 2),
            Path("invoices/1/2/invoice-2.pdf"),
        )
        with self.assertRaises(ValueError):
            resolve_invoice_archive("/tmp/instance", "../../etc/passwd")

    def test_archive_path_never_uses_invoice_number(self):
        archive_dir, archive_path = invoice_archive_path("/srv/app", 7, 42)
        self.assertEqual(archive_dir, "/srv/app/invoices/7/42")
        self.assertEqual(archive_path, "/srv/app/invoices/7/42/invoice-42.pdf")

    def test_standard_invoice_is_valid(self):
        self.assertEqual(valid_invoice().validate_for_issue(), [])

    def test_reverse_charge_requires_both_vat_ids(self):
        invoice = valid_invoice("reverse_charge")
        invoice.client_vat_id = ""
        self.assertIn(
            "Reverse charge requires your business and customer VAT IDs",
            invoice.validate_for_issue(),
        )

    def test_exempt_invoice_requires_reason(self):
        invoice = valid_invoice("exempt")
        self.assertIn("Tax exemption reason is required", invoice.validate_for_issue())

    def test_reverse_charge_has_standard_wording(self):
        invoice = valid_invoice("reverse_charge")
        self.assertIn("Art. 196", tax_statement(invoice))

    def test_templates_are_stable(self):
        self.assertEqual(set(TEMPLATES), {"precision", "branded", "editorial"})


class PdfTests(unittest.TestCase):
    def test_representative_invoice_stays_on_one_page(self):
        inv = {
            "from_name": "Example Studio",
            "from_email": "billing@example.test",
            "from_address": "Example Street 1\n10115 Berlin",
            "from_phone": "",
            "from_business_number": "",
            "from_tax_number": "12/345/67890",
            "from_vat_id": "DE123456789",
            "client_vat_id": "DE987654321",
            "invoice_number": "TEST0001",
            "date": "2026-07-31",
            "due_date": "2026-07-31",
            "terms": "on_receipt",
            "currency_symbol": "€",
            "subtotal": 8000,
            "tax_amount": 1520,
            "tax_label": "VAT",
            "tax_rate": 19,
            "discount_amount": 0,
            "total": 9520,
            "amount_paid": 0,
            "balance_due": 9520,
            "notes": "",
            "tax_treatment": "standard",
            "tax_statement": "",
            "service_period": "2026-07-01 to 2026-07-31",
            "template_key": "editorial",
            "client": {
                "name": "Łódź Example Sp. z o.o.",
                "email": "client@example.test",
                "address_line1": "Client Street 2",
                "address_line2": "10117 Berlin",
                "address_line3": "",
                "phone": "",
            },
            "items": [
                {
                    "description": "Software development",
                    "detail": "Service period: July 2026",
                    "unit_price": 100,
                    "quantity": 80,
                    "amount": 8000,
                }
            ],
        }
        settings = {
            "invoice_title": "Invoice",
            "unit_cost_label": "Rate",
            "quantity_label": "Qty",
            "payment_instructions": "IBAN: DE00 0000 0000 0000 0000 00",
        }
        rendered = []
        for template_key in TEMPLATES:
            with self.subTest(template_key=template_key):
                inv["template_key"] = template_key
                pdf = bytes(_build_pdf(inv, settings, None))
                rendered.append(pdf)
                self.assertEqual(len(re.findall(rb"/Type /Page\b", pdf)), 1)
        self.assertEqual(len(set(rendered)), 3)

        def text(items):
            pdf = PdfReader(
                io.BytesIO(_build_pdf(inv | {"items": items}, settings, None))
            )
            return [page.extract_text() for page in pdf.pages]

        item = inv["items"][0] | {
            "description": "Website Relaunch and Migration / Customer Portal Support / "
            "Reporting Service / Login",
            "detail": "Work Period: December 2026\nPO Number: PO-12345\n"
            + "Long detail that needs more than one line. " * 4
            + "End of detail",
        }
        (page,) = text([item])
        self.assertIn("Reporting Service / Login", " ".join(page.split()))
        self.assertIn("Work Period: December 2026\nPO Number: PO-12345", page)
        self.assertIn("End of detail", " ".join(page.split()))

        pages = text([item] * 12)
        self.assertGreater(len(pages), 1)
        for page in pages:
            self.assertEqual(page.count("Relaunch"), page.count("End of"))
        self.assertEqual("".join(pages).count("End of"), 12)


class ProductionConfigTests(unittest.TestCase):
    def test_invoice_editor_preserves_inline_client_and_item_detail(self):
        editor = (
            PROJECT_ROOT / "ziglag/templates/invoicing/invoice_edit.html"
        ).read_text()
        self.assertIn("async persistClient(snapshot)", editor)
        self.assertIn('v-model="item.detail"', editor)
        self.assertIn("await this.persistClient(snapshot)", editor)
        self.assertIn("applyBusinessSettings(inv, settingsData)", editor)

    def test_invoice_editor_has_guided_issue_state(self):
        editor = (
            PROJECT_ROOT / "ziglag/templates/invoicing/invoice_edit.html"
        ).read_text()
        self.assertIn("issueErrors", editor)
        self.assertIn("confirmDialog", editor)
        self.assertNotIn("confirm('", editor)
        self.assertIn("invoice.issued_at && invoice.status !== 'paid'", editor)

    def test_invoicing_entries_are_in_the_sidebar(self):
        app = stk.Stk("ziglag.app", config=TestConfig, extensions=extensions)
        self.assertEqual(
            [(e["title"], e["to"]) for e in app.navigation if "to" in e],
            [
                ("Dashboard", "/dashboard"),
                ("Invoices", "/invoices"),
                ("Customers", "/clients"),
                ("Reports", "/reports"),
                ("Business settings", "/settings/business"),
                ("Activity log", "/activities"),
            ],
        )

    def test_list_currency_and_editor_error_cleanup_are_wired(self):
        views = (PROJECT_ROOT / "ziglag/invoicing/views.py").read_text()
        editor = (
            PROJECT_ROOT / "ziglag/templates/invoicing/invoice_edit.html"
        ).read_text()
        self.assertIn('"currency_code": inv.currency_code', views)
        self.assertIn("this.issueErrors = [];", editor)
        self.assertIn("Could not create customer", editor)

    def test_installers_generate_mfa_root_key(self):
        content = (PROJECT_ROOT / "setup.sh").read_text()
        self.assertIn("SECRET_KEY=$(", content)

    def test_image_installs_invoice_font(self):
        content = (PROJECT_ROOT / "Dockerfile").read_text()
        self.assertIn("fonts-dejavu-core", content)

    def test_compose_persists_invoice_archive(self):
        content = (PROJECT_ROOT / "docker-compose.yml").read_text()
        self.assertIn("invoice-data:/app/instance", content)
        self.assertIn("invoice-data:", content)


if __name__ == "__main__":
    unittest.main()
