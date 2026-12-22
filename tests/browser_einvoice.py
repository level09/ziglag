"""Run with uv run python -m tests.browser_einvoice."""

import io

from playwright.async_api import async_playwright, expect
from pypdf import PdfReader

from tests.browser_invoice_editor import main


async def choose(page, scope, label, option):
    field = scope.get_by_role("combobox", name=label)
    await field.click()
    await field.fill(option)
    await page.get_by_role("option", name=option, exact=True).click()


async def exercise(base_url, token):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        page = await browser.new_page(
            viewport={"width": 1440, "height": 1100}, locale="en-GB"
        )
        page.set_default_timeout(15000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{base_url}/_test/login?token={token}")

        await page.goto(f"{base_url}/settings/business/")
        for label, value in {
            "Business name": "North Studio",
            "Steuernummer": "12/345/67890",
            "Address line 1": "Example Street 12",
            "Postcode": "10115",
            "City": "Berlin",
            "Rate (%)": "19",
            "Currency Code": "EUR",
            "Currency Symbol": "€",
            "IBAN": "DE00 0000",
        }.items():
            await page.get_by_label(label, exact=True).fill(value)
        await choose(page, page, "Country", "Germany")
        await page.get_by_label("Attach e-invoice data").check()
        await page.get_by_role("button", name="Save changes").click()
        await expect(page.locator(".v-alert")).to_contain_text("Check the IBAN")
        await page.get_by_label("IBAN", exact=True).fill("DE89 3704 0044 0532 0130 00")
        await page.get_by_role("button", name="Save changes").click()
        await expect(page.locator(".settings-savebar")).to_contain_text(
            "All changes saved"
        )
        await page.screenshot(path="/tmp/ziglag-einvoice-settings.png", full_page=True)

        await page.goto(f"{base_url}/invoices/new")
        await page.get_by_role("combobox", name="Customer").fill("Kunde GmbH")
        await page.get_by_role("button", name='Create customer "Kunde GmbH"').press(
            "Enter"
        )
        await page.get_by_label("Address", exact=True).fill("Weg 2")
        await page.get_by_label("Description 1", exact=True).fill("Consulting")
        await page.get_by_label("Rate 1", exact=True).fill("100")
        await page.get_by_label("Qty 1", exact=True).fill("8")
        await page.locator(".v-select").filter(has_text="Unit 1").click()
        await page.get_by_role("option", name="Hour", exact=True).click()
        await page.get_by_role("button", name="Review and issue").click()
        await expect(
            page.get_by_text("Customer needs a street, postcode, city and country")
            .locator("visible=true")
            .first
        ).to_be_visible()
        await page.get_by_label("Postcode", exact=True).fill("20095")
        await page.get_by_label("City", exact=True).fill("Hamburg")
        await choose(page, page, "Country", "Germany")
        await expect(page.locator(".save-status")).to_have_text("Saved")
        await page.screenshot(path="/tmp/ziglag-einvoice-editor.png", full_page=True)
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.wait_for_function(
            "parseFloat(getComputedStyle(document.querySelector('.v-main')).paddingLeft) === 0"
        )
        assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        await page.screenshot(path="/tmp/ziglag-einvoice-mobile.png", full_page=True)
        await page.set_viewport_size({"width": 1440, "height": 1100})

        await page.get_by_role("button", name="Review and issue").click()
        await expect(page.get_by_role("dialog")).to_contain_text("ZUGFeRD")
        await page.get_by_role("button", name="Issue invoice", exact=True).click()
        await expect(
            page.get_by_text("The PDF contains e-invoice data")
        ).to_be_visible()
        await expect(page.locator(".preview-table")).to_contain_text("8.00 h")
        invoice_id = page.url.rsplit("/", 1)[1]
        pdf = await page.request.get(f"{base_url}/api/invoice/{invoice_id}/pdf")
        reader = PdfReader(io.BytesIO(await pdf.body()))
        (xml,) = reader.attachments["factur-x.xml"]
        for expected in (b'unitCode="HUR"', b"Hamburg", b">952.00<", b"DE8937040044"):
            assert expected in xml, expected
        text = reader.pages[0].extract_text()
        assert "20095 Hamburg, DE" in text and "IBAN: DE89" in text, text
        await page.screenshot(path="/tmp/ziglag-einvoice-issued.png", full_page=True)

        await page.goto(f"{base_url}/clients/")
        await page.get_by_role("button", name="Kunde GmbH", exact=True).click()
        await expect(page.get_by_label("City", exact=True)).to_have_value("Hamburg")
        await expect(page.get_by_role("dialog")).to_contain_text("Germany")
        await page.screenshot(path="/tmp/ziglag-einvoice-customer.png")
        assert not errors, errors
        await browser.close()
        print(
            "E-invoice: settings, IBAN check, guided errors, issue, XML and PDF passed."
        )


if __name__ == "__main__":
    main(exercise)
