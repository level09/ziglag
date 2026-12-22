"""Sample e-invoices for the tests and for tests/validate_einvoice.sh.

Run with `uv run python -m tests.einvoice_samples DIRECTORY` to write each sample's
XML and PDF. All names and numbers are fictitious.
"""

import asyncio
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from ziglag.app import app
from ziglag.invoicing.einvoice import build_xml, einvoice_errors
from ziglag.invoicing.models import BusinessSettings, Client, Invoice, InvoiceItem
from ziglag.invoicing.pdf import generate_invoice_pdf
from ziglag.invoicing.presentation import payment_details, postal_address


def sample(treatment="standard", items=None, iban="DE89370400440532013000", **values):
    settings = BusinessSettings(
        business_name="Beispiel Müller & Söhne",
        owner_name="Erika Beispiel",
        tax_number="12/345/67890",
        vat_id="DE 123 456 789",
        address_line1="Musterstraße 1",
        postcode="10115",
        city="Berlin",
        country="DE",
        email="seller@example.test",
        phone="+49 30 123456",
        currency_code="EUR",
        currency_symbol="€",
        tax_type="on_total",
        tax_rate=Decimal("19"),
        tax_label="VAT",
        tax_inclusive=False,
        default_tax_treatment=treatment,
        default_invoice_template="precision",
        e_invoice=True,
        payment_instructions="Please quote the invoice number.",
        iban=iban,
    )
    french = treatment == "reverse_charge"
    client = Client(
        name="Exemple SARL" if french else "Kunde GmbH",
        email="buyer@example.test",
        address_line1="1 rue Exemple" if french else "Beispielweg 2",
        address_line2="Bâtiment B" if french else None,
        postcode="75001" if french else "20095",
        city="Paris" if french else "Hamburg",
        country="FR" if french else "DE",
        vat_id="FR12345678901" if french else "",
    )
    invoice = Invoice(
        invoice_number=f"SAMPLE-{treatment}",
        date=date(2026, 12, 22),
        due_date=date(2027, 1, 21),
        terms="net_30",
        service_date_from=date(2026, 12, 1),
        client=client,
        tax_exemption_reason="Steuerfrei nach § 19 Abs. 1 UStG"
        if treatment == "exempt"
        else None,
    )
    invoice.items = [
        InvoiceItem(
            description=description,
            quantity=Decimal(quantity),
            unit=unit,
            unit_price=Decimal(price),
            taxable=True,
        )
        for description, quantity, unit, price in items
        or [("Consulting <A & B>", "2", "HUR", "100")]
    ]
    invoice.snapshot_business(settings)
    for key, value in values.items():
        setattr(invoice, key, value)
    invoice.recalculate()
    invoice.client_name_snapshot = client.name
    invoice.client_email_snapshot = client.email
    invoice.client_address_snapshot = postal_address(client)
    invoice.payment_instructions_snapshot = payment_details(settings)
    return invoice, settings


def samples():
    fractions = [
        ("Third of an hour", "0.33", "HUR", "33.33"),
        ("Half cent", "0.05", "DAY", "0.50"),
        ("Many", "7.77", "C62", "12.35"),
    ]
    return {
        "standard": sample(),
        "reverse-charge": sample("reverse_charge"),
        "exempt": sample("exempt", from_vat_id=""),
        "rounding": sample(items=fractions),
        "tax-half-cent": sample(items=[("Small", "1", "MON", "1.50")]),
        "period-notes-branded": sample(
            service_date_to=date(2026, 12, 31),
            notes="Danke!\nBis bald.\x0b",
            template_key="branded",
        ),
        "no-iban-due-on-receipt": sample(iban=None, due_date=None, terms="on_receipt"),
        "many-lines-editorial": sample(
            items=[(f"Line {i}", "1.5", "HUR", "80") for i in range(40)],
            template_key="editorial",
        ),
    }


async def render(invoice, settings):
    assert not einvoice_errors(invoice, settings), einvoice_errors(invoice, settings)
    xml = build_xml(invoice, settings)
    async with app.app_context():
        return xml, bytes(await generate_invoice_pdf(invoice, settings, xml))


async def main(directory):
    from PIL import Image

    # A transparent logo is the PDF/A case most likely to break.
    static = directory / "static"
    static.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (120, 60), (200, 30, 90, 120)).save(static / "logo.png")
    app.root_path = str(directory)
    for name, (invoice, settings) in samples().items():
        settings.logo_path = "logo.png" if name.startswith("standard") else None
        xml, pdf = await render(invoice, settings)
        (directory / f"{name}.xml").write_bytes(xml)
        (directory / f"{name}.pdf").write_bytes(pdf)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve()))
