TEMPLATES = {
    "precision": {
        "name": "Precision",
        "primary": (37, 33, 30),
        "paper": (255, 255, 255),
    },
    "branded": {"name": "Branded", "primary": (168, 50, 0), "paper": (255, 255, 255)},
    "editorial": {
        "name": "Editorial",
        "primary": (168, 50, 0),
        "paper": (255, 248, 243),
    },
}


# UN/ECE Recommendation 20 codes, as EN 16931 requires, and how invoices print them.
# C62 ("one") is the default and prints nothing.
UNITS = {"C62": "", "HUR": "h", "DAY": "days", "MON": "months"}


def postal_address(party):
    """The address block of a business or customer, as printed on invoices."""
    place = " ".join(filter(None, [party.postcode, party.city]))
    return "\n".join(
        filter(
            None,
            [
                party.address_line1,
                party.address_line2,
                party.address_line3,
                ", ".join(filter(None, [place, party.country])),
            ],
        )
    )


def payment_details(settings):
    """Payment instructions plus the IBAN, unless the text already contains it."""
    text = settings.payment_instructions or ""
    if settings.iban and settings.iban not in "".join(text.split()).upper():
        text = "\n".join(filter(None, [text, f"IBAN: {settings.iban}"]))
    return text


def tax_statement(invoice):
    if invoice.tax_treatment == "reverse_charge":
        return "Reverse charge: VAT to be accounted for by the recipient (Art. 196 EU VAT Directive 2006/112/EC)."
    if invoice.tax_treatment == "exempt":
        return invoice.tax_exemption_reason or ""
    return ""


def service_period(invoice):
    if not invoice.service_date_from:
        return ""
    if invoice.service_date_to and invoice.service_date_to != invoice.service_date_from:
        return f"{invoice.service_date_from} to {invoice.service_date_to}"
    return str(invoice.service_date_from)
