import io
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import stk.extensions as ext
from drafthorse.utils import validate_xml
from pypdf import PdfReader

from tests import test_product_workspace as workspace
from tests.einvoice_samples import render, sample, samples
from ziglag.app import app
from ziglag.invoicing.einvoice import build_xml, einvoice_errors
from ziglag.invoicing.models import BusinessSettings, Client, Invoice
from ziglag.invoicing.pdf import generate_invoice_pdf


class EInvoiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_samples_match_the_schema_and_are_embedded_unchanged(self):
        for name, (invoice, settings) in samples().items():
            with self.subTest(name):
                xml, pdf = await render(invoice, settings)
                validate_xml(xml, "FACTUR-X_EN16931")
                attached = PdfReader(io.BytesIO(pdf)).attachments
                self.assertEqual(attached["factur-x.xml"], [xml])

    async def test_normal_invoices_carry_no_attachment(self):
        invoice, settings = sample(e_invoice=False)
        async with app.app_context():
            pdf = bytes(await generate_invoice_pdf(invoice, settings))
        self.assertFalse(PdfReader(io.BytesIO(pdf)).attachments)

    def test_line_amounts_add_up_to_the_subtotal(self):
        invoice, _ = samples()["rounding"]
        self.assertEqual(sum(i.amount for i in invoice.items), invoice.subtotal)
        self.assertEqual(invoice.items[1].amount, Decimal("0.03"))

    def test_what_cannot_be_mapped_is_refused(self):
        for expected, changes in {
            "discounts": {"discount_type": "fixed", "discount_value": Decimal("5")},
            "tax-inclusive": {"tax_inclusive": True},
            "without VAT": {"tax_rate": Decimal("0")},
            "currency": {"currency_code": "€"},
            "The customer VAT ID": {"client_vat_id": "123456"},
        }.items():
            with self.subTest(expected):
                errors = einvoice_errors(*sample(**changes))
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(expected, errors[0])

        invoice, settings = sample(tax_type="per_line")
        invoice.items[0].taxable = False
        self.assertIn("mixing", einvoice_errors(invoice, settings)[0])
        invoice, settings = sample(items=[("Refund", "-1", "HUR", "10")])
        self.assertIn("negative", einvoice_errors(invoice, settings)[0])
        invoice, settings = sample(items=[("Work", "1", "XXX", "10")])
        self.assertIn("valid unit", einvoice_errors(invoice, settings)[0])
        invoice, settings = sample()
        settings.city, invoice.client.country = "", "Germany"
        self.assertEqual(len(einvoice_errors(invoice, settings)), 2)

    def test_seller_without_vat_id_is_identified_by_tax_number(self):
        xml = build_xml(*sample("exempt", from_vat_id="")).decode()
        self.assertIn("<ram:ID>12/345/67890</ram:ID>", xml)

    def test_iban_is_normalized_and_checked(self):
        settings = BusinessSettings()
        settings.from_dict({"iban": "de89 3704 0044 0532 0130 00"})
        self.assertEqual(settings.iban, "DE89370400440532013000")
        settings.from_dict({"iban": " "})
        self.assertIsNone(settings.iban)
        with self.assertRaises(ValueError):
            settings.from_dict({"iban": "DE89370400440532013001"})


class EInvoiceIssueTests(unittest.IsolatedAsyncioTestCase):
    # Referenced through the module so the loader does not rerun that class here.
    asyncSetUp = workspace.ProductWorkspaceTests.asyncSetUp
    asyncTearDown = workspace.ProductWorkspaceTests.asyncTearDown

    async def test_issue_refuses_missing_data_then_archives_the_e_invoice(self):
        settings = {
            "business_name": "Studio",
            "address_line1": "Street 1",
            "tax_number": "12/345/67890",
            "tax_rate": 19,
            "e_invoice": True,
        }
        await self.client.post("/api/settings", json=settings)
        created = await self.client.post(
            "/api/client/", json={"item": {"name": "Kunde", "address_line1": "Weg 2"}}
        )
        client_id = (await created.get_json())["id"]
        response = await self.client.post(
            "/api/invoice/",
            json={
                "client_id": client_id,
                "service_date_from": date.today().isoformat(),
                "items": [
                    {
                        "description": "Work",
                        "quantity": 2,
                        "unit": "HUR",
                        "unit_price": 50,
                    }
                ],
            },
        )
        draft = await response.get_json()
        self.assertTrue(draft["invoice"]["e_invoice"])
        self.assertEqual(len(draft["issue_errors"]), 2)
        issue = f"/api/invoice/{draft['id']}/issue"
        self.assertEqual((await self.client.post(issue, json={})).status_code, 400)

        place = {"postcode": "10115", "city": "Berlin", "country": "DE"}
        await self.client.post("/api/settings", json=place)
        customer = {"name": "Kunde", "address_line1": "Weg 2", **place}
        response = await self.client.post(
            f"/api/client/{client_id}", json={"item": customer}
        )
        self.assertEqual(response.status_code, 200)
        response = await self.client.post(issue, json={})
        self.assertEqual(response.status_code, 200, await response.get_data())

        async with ext.async_session_factory() as session:
            invoice = await session.get(Invoice, draft["id"])
            client = await session.get(Client, client_id)
        self.assertEqual(client.city, "Berlin")
        self.assertEqual(invoice.client_address_snapshot, "Weg 2\n10115 Berlin, DE")
        pdf = (Path(self.directory.name) / invoice.archived_pdf_path).read_bytes()
        (xml,) = PdfReader(io.BytesIO(pdf)).attachments["factur-x.xml"]
        validate_xml(xml, "FACTUR-X_EN16931")
        self.assertIn(b">119.00</ram:GrandTotalAmount>", xml)


if __name__ == "__main__":
    unittest.main()
