"""ZUGFeRD / Factur-X (EN 16931 profile): the XML embedded in an issued PDF.

An e-invoice must never disagree with its PDF, so anything this module cannot map
exactly is refused by `einvoice_errors` instead of being approximated.
"""

import re
from decimal import Decimal
from xml.etree import ElementTree as ET

from ziglag.invoicing.presentation import UNITS, tax_statement

FILENAME = "factur-x.xml"
GUIDELINE = "urn:cen.eu:en16931:2017"
CATEGORIES = {"standard": "S", "reverse_charge": "AE", "exempt": "E"}
NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
for _prefix, _uri in NS.items():
    ET.register_namespace(_prefix, _uri)


def _vat_id(value):
    return re.sub(r"[\s.-]", "", value or "").upper()


def einvoice_errors(invoice, settings):
    """What stops this draft from being a valid e-invoice, in words for the user."""
    errors = []
    for label, party in (
        ("Business settings need", settings),
        ("Customer needs", invoice.client),
    ):
        if not party:
            continue  # validate_for_issue already asks for a customer
        if not (
            party.address_line1
            and party.postcode
            and party.city
            and re.fullmatch(r"[A-Z]{2}", party.country or "")
        ):
            errors.append(
                f"{label} a street, postcode, city and country for an e-invoice"
            )
    for label, value in (
        ("Your", invoice.from_vat_id),
        ("The customer", invoice.client_vat_id),
    ):
        if value and not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,}", _vat_id(value)):
            errors.append(f"{label} VAT ID must start with a country code, such as DE")
    if not re.fullmatch(r"[A-Z]{3}", invoice.currency_code or ""):
        errors.append("An e-invoice needs a three-letter currency code")
    if Decimal(str(invoice.discount_amount or 0)):
        errors.append("E-invoices do not support discounts yet")
    if invoice.tax_treatment == "standard":
        if invoice.tax_inclusive:
            errors.append("E-invoices do not support tax-inclusive prices yet")
        if invoice.tax_type == "per_line" and not all(i.taxable for i in invoice.items):
            errors.append("E-invoices do not support mixing taxable and untaxed items")
        if not Decimal(str(invoice.tax_rate or 0)):
            errors.append(
                "An e-invoice without VAT must use reverse charge or tax exempt"
            )
    if any(
        Decimal(str(value or 0)) < 0
        for item in invoice.items
        for value in (item.quantity, item.unit_price)
    ):
        errors.append("E-invoices do not support negative items")
    if any(item.unit not in UNITS for item in invoice.items):
        errors.append("Every item needs a valid unit")
    return errors


def _add(parent, name, value=None, **attrs):
    prefix, local = name.split(":") if ":" in name else ("ram", name)
    element = ET.SubElement(parent, f"{{{NS[prefix]}}}{local}", attrs)
    if value is not None:
        # Pasted text can hold control characters that XML 1.0 forbids.
        element.text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))
    return element


def _date(parent, name, value):
    _add(
        _add(parent, name), "udt:DateTimeString", value.strftime("%Y%m%d"), format="102"
    )


def _money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _party(parent, tag, name, source, email, tax_ids, contact=None, identifier=None):
    party = _add(parent, tag)
    if identifier:
        _add(party, "ID", identifier)
    _add(party, "Name", name)
    if contact and any(contact):
        person, phone = contact
        element = _add(party, "DefinedTradeContact")
        if person:
            _add(element, "PersonName", person)
        if phone:
            _add(
                _add(element, "TelephoneUniversalCommunication"),
                "CompleteNumber",
                phone,
            )
        if email:
            _add(_add(element, "EmailURIUniversalCommunication"), "URIID", email)
    address = _add(party, "PostalTradeAddress")
    for tag, value in (
        ("PostcodeCode", source.postcode),
        ("LineOne", source.address_line1),
        ("LineTwo", source.address_line2),
        ("LineThree", source.address_line3),
        ("CityName", source.city),
        ("CountryID", source.country),
    ):
        if value:
            _add(address, tag, value)
    if email:
        _add(_add(party, "URIUniversalCommunication"), "URIID", email, schemeID="EM")
    for scheme, value in tax_ids:
        if value:
            _add(_add(party, "SpecifiedTaxRegistration"), "ID", value, schemeID=scheme)


def build_xml(invoice, settings):
    """Serialize an invoice that passed `einvoice_errors`, at the moment of issue."""
    category = CATEGORIES[invoice.tax_treatment]
    rate = invoice.tax_rate if category == "S" else Decimal("0")

    root = ET.Element(f"{{{NS['rsm']}}}CrossIndustryInvoice")
    context = _add(root, "rsm:ExchangedDocumentContext")
    _add(_add(context, "GuidelineSpecifiedDocumentContextParameter"), "ID", GUIDELINE)
    header = _add(root, "rsm:ExchangedDocument")
    _add(header, "ID", invoice.invoice_number)
    _add(header, "TypeCode", "380")
    _date(header, "IssueDateTime", invoice.date)
    if invoice.notes:
        _add(_add(header, "IncludedNote"), "Content", invoice.notes)

    trade = _add(root, "rsm:SupplyChainTradeTransaction")
    for number, item in enumerate(invoice.items, 1):
        line = _add(trade, "IncludedSupplyChainTradeLineItem")
        _add(_add(line, "AssociatedDocumentLineDocument"), "LineID", number)
        product = _add(line, "SpecifiedTradeProduct")
        _add(product, "Name", item.description)
        if item.detail:
            _add(product, "Description", item.detail)
        agreement = _add(line, "SpecifiedLineTradeAgreement")
        _add(
            _add(agreement, "NetPriceProductTradePrice"),
            "ChargeAmount",
            item.unit_price,
        )
        delivery = _add(line, "SpecifiedLineTradeDelivery")
        _add(delivery, "BilledQuantity", item.quantity, unitCode=item.unit)
        settlement = _add(line, "SpecifiedLineTradeSettlement")
        tax = _add(settlement, "ApplicableTradeTax")
        _add(tax, "TypeCode", "VAT")
        _add(tax, "CategoryCode", category)
        _add(tax, "RateApplicablePercent", rate)
        _add(
            _add(settlement, "SpecifiedTradeSettlementLineMonetarySummation"),
            "LineTotalAmount",
            _money(item.amount),
        )

    agreement = _add(trade, "ApplicableHeaderTradeAgreement")
    _party(
        agreement,
        "SellerTradeParty",
        invoice.from_name,
        settings,
        invoice.from_email,
        [("VA", _vat_id(invoice.from_vat_id)), ("FC", invoice.from_tax_number)],
        (settings.owner_name, invoice.from_phone),
        # BR-CO-26: without a VAT ID the seller needs another identifier.
        None if invoice.from_vat_id else invoice.from_tax_number,
    )
    _party(
        agreement,
        "BuyerTradeParty",
        invoice.client_name_snapshot,
        invoice.client,
        invoice.client_email_snapshot,
        [("VA", _vat_id(invoice.client_vat_id))],
    )

    start, end = invoice.service_date_from, invoice.service_date_to
    period = bool(end and end != start)
    delivery = _add(trade, "ApplicableHeaderTradeDelivery")
    if not period:
        event = _add(delivery, "ActualDeliverySupplyChainEvent")
        _date(event, "OccurrenceDateTime", start)

    settlement = _add(trade, "ApplicableHeaderTradeSettlement")
    _add(settlement, "InvoiceCurrencyCode", invoice.currency_code)
    if settings.iban:
        means = _add(settlement, "SpecifiedTradeSettlementPaymentMeans")
        _add(means, "TypeCode", "58")  # SEPA credit transfer
        _add(_add(means, "PayeePartyCreditorFinancialAccount"), "IBANID", settings.iban)
    tax = _add(settlement, "ApplicableTradeTax")
    _add(tax, "CalculatedAmount", _money(invoice.tax_amount))
    _add(tax, "TypeCode", "VAT")
    if category != "S":
        _add(tax, "ExemptionReason", tax_statement(invoice))
    _add(tax, "BasisAmount", _money(invoice.subtotal))
    _add(tax, "CategoryCode", category)
    if category == "AE":
        _add(tax, "ExemptionReasonCode", "VATEX-EU-AE")
    _add(tax, "RateApplicablePercent", rate)
    if period:
        billing = _add(settlement, "BillingSpecifiedPeriod")
        _date(billing, "StartDateTime", start)
        _date(billing, "EndDateTime", end)
    terms = _add(settlement, "SpecifiedTradePaymentTerms")
    _add(terms, "Description", (invoice.terms or "on_receipt").replace("_", " "))
    if invoice.due_date:
        _date(terms, "DueDateDateTime", invoice.due_date)
    totals = _add(settlement, "SpecifiedTradeSettlementHeaderMonetarySummation")
    _add(totals, "LineTotalAmount", _money(invoice.subtotal))
    _add(totals, "TaxBasisTotalAmount", _money(invoice.subtotal))
    _add(
        totals,
        "TaxTotalAmount",
        _money(invoice.tax_amount),
        currencyID=invoice.currency_code,
    )
    _add(totals, "GrandTotalAmount", _money(invoice.total))
    _add(totals, "TotalPrepaidAmount", _money(invoice.amount_paid))
    _add(totals, "DuePayableAmount", _money(invoice.balance_due))
    return ET.tostring(root, encoding="UTF-8", xml_declaration=True)


def xmp_metadata(pdf):
    """PDF/A-3B metadata with the Factur-X extension schema.

    Replaces fpdf2's own packet, so the date must repeat the document's.
    """
    created = pdf.creation_date.isoformat(timespec="seconds")
    properties = "".join(
        f"""<rdf:li rdf:parseType="Resource">
<pdfaProperty:name>{name}</pdfaProperty:name>
<pdfaProperty:valueType>Text</pdfaProperty:valueType>
<pdfaProperty:category>external</pdfaProperty:category>
<pdfaProperty:description>Factur-X {name}</pdfaProperty:description>
</rdf:li>"""
        for name in ("DocumentType", "DocumentFileName", "Version", "ConformanceLevel")
    )
    return f"""<x:xmpmeta xmlns:x="adobe:ns:meta/">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about=""
 xmlns:xmp="http://ns.adobe.com/xap/1.0/"
 xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/"
 xmlns:fx="urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#"
 xmlns:pdfaExtension="http://www.aiim.org/pdfa/ns/extension/"
 xmlns:pdfaSchema="http://www.aiim.org/pdfa/ns/schema#"
 xmlns:pdfaProperty="http://www.aiim.org/pdfa/ns/property#">
<xmp:CreateDate>{created}</xmp:CreateDate>
<pdfaid:part>3</pdfaid:part>
<pdfaid:conformance>B</pdfaid:conformance>
<fx:DocumentType>INVOICE</fx:DocumentType>
<fx:DocumentFileName>{FILENAME}</fx:DocumentFileName>
<fx:Version>1.0</fx:Version>
<fx:ConformanceLevel>EN 16931</fx:ConformanceLevel>
<pdfaExtension:schemas><rdf:Bag><rdf:li rdf:parseType="Resource">
<pdfaSchema:schema>Factur-X PDFA Extension Schema</pdfaSchema:schema>
<pdfaSchema:namespaceURI>urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#</pdfaSchema:namespaceURI>
<pdfaSchema:prefix>fx</pdfaSchema:prefix>
<pdfaSchema:property><rdf:Seq>{properties}</rdf:Seq></pdfaSchema:property>
</rdf:li></rdf:Bag></pdfaExtension:schemas>
</rdf:Description>
</rdf:RDF>
</x:xmpmeta>"""
