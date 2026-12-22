<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/dark.svg">
    <img src="docs/logo/light.svg" alt="ZigLag" height="96">
  </picture>
</p>

<p align="center">
  Self-hosted invoicing for freelancers and small businesses.<br>
  Built on <a href="https://github.com/level09/stk">stk 17</a>. Open source. <a href="https://ziglag.com">ziglag.com</a>
</p>

ZigLag covers the everyday invoicing cycle: clients, invoices, VAT, PDF delivery, private share links, payment tracking, and reports. It keeps German and EU B2B details in their own fields: Steuernummer, USt-IdNr., customer VAT ID, service period, and tax treatment.

Issued PDFs can carry ZUGFeRD / Factur-X data, so the customer's accounting software can read the invoice. This is optional and off by default. [Invoicing and compliance](docs/invoicing-compliance.mdx) describes the scope and its limits.

Estimates, expenses, recurring invoices, card payments, credit notes, XRechnung, and inbound invoices are not included.

## Quick Start

### With a coding agent

Paste this into Claude Code, Codex, Cursor, or another coding agent:

```text
Install ZigLag, a self-hosted invoicing app, on this computer and start it for me.
Repository: https://github.com/level09/ziglag

1. Check that git, uv and Python 3.11 or newer are here. Ask me before you install anything that is missing.
2. Clone the repository into a new folder, work inside it and read README.md.
3. Run: printf n | ./setup.sh
   It asks about Docker, and this answers no.
4. Run: uv run stk db upgrade
5. Start it in the background: uv run stk run --port 5001
6. Check that http://localhost:5001/setup answers. If it does not, run uv run stk doctor and fix what it reports.
7. Ask me to open http://localhost:5001/setup and create my administrator account there. Do not ask for my password.
8. Tell me where my data is stored, how to stop and start ZigLag, and how to back it up with uv run stk backup create.
```

### By hand

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). `setup.sh` asks about Docker: press Enter to skip it.

```bash
git clone https://github.com/level09/ziglag.git
cd ziglag
./setup.sh
uv run stk db upgrade
uv run stk run --port 5001
```

Open `http://localhost:5001`. The first visit creates the administrator account through `/setup`.

## Invoicing

- Draft, issued, sent, viewed, paid, overdue, and cancelled states
- Immutable issued invoices with archived original PDFs
- Standard VAT, Article 196 reverse charge for qualifying EU B2B services, and tax-exempt treatments
- Supplier Steuernummer and USt-IdNr., customer VAT ID, and service period
- Optional ZUGFeRD / Factur-X e-invoice data (EN 16931 profile), embedded in the PDF at issue
- Precision, Branded, and Editorial invoice templates
- Per-business default template with per-invoice override
- Client autocomplete, line items with units, discounts, payments, and balance tracking
- PDF download, email delivery, and private share links
- Monthly and yearly paid-revenue reports

Drafts remain editable and deletable. Issuing or sending an invoice freezes its legal fields, customer snapshot, tax treatment, template, payment instructions, and PDF. Cancelled invoices retain their original record and PDF. ZigLag does not determine whether a transaction qualifies for Article 196 treatment; the issuer and tax adviser must make that determination.

## Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.11+, async Quart, SQLAlchemy 2 |
| Framework | stk 17 (`stkit` package) |
| Frontend | Vue 3 and Vuetify 4, no build step |
| Database | SQLite by default, PostgreSQL optional |
| Auth | Sessions, TOTP, WebAuthn, OAuth, recovery codes |
| PDF | fpdf2 with Unicode font support |
| Operations | Alembic, uvicorn, Caddy, systemd, PostgreSQL, Redis |

## Commands

```bash
uv sync
uv run stk db upgrade
uv run stk run --port 5001
uv run ruff check .
uv run ruff format --check .
uv run python -m unittest discover -s tests -v
uv run stk verify --json
uv run stk smoke --json
uv run stk inspect context --json
uv run stk doctor
```

Create a restorable local bundle with `uv run stk backup create`, verify it, then copy it to independent storage.

## Configuration

`setup.sh` creates `.env`. Required secrets include:

```bash
SECRET_KEY=replace-me
SECURITY_PASSWORD_SALT=replace-me
```

Production installations should use PostgreSQL and Redis:

```bash
SQLALCHEMY_DATABASE_URI=postgresql+asyncpg://user:password@localhost/ziglag
REDIS_URL=redis://localhost:6379/1
```

Back up the database, `instance/invoices/` and `ziglag/static/uploads/`. The invoices directory contains the immutable PDFs issued by the application; the uploads directory contains business logos.

## Database

```bash
uv run stk db current
uv run stk db upgrade
uv run stk db revision -m "description"
uv run stk db downgrade -1
```

There are two migration lineages in one version table: stk's, shipped in the installed package, and ZigLag's in `ziglag/migrations/`. `uv run stk db upgrade` applies both. A database created by ZigLag on stk 16 needs the adoption step in [SECURITY.md](SECURITY.md) first.

## Deploy

stk includes the production deploy script. On a fresh Ubuntu server:

```bash
wget -qO /tmp/deploy.sh https://raw.githubusercontent.com/level09/stk/master/deploy.sh
sudo DOMAIN=invoices.example.com REPO=level09/ziglag DB=postgres bash /tmp/deploy.sh
```

The script installs PostgreSQL, Redis, Caddy, systemd services, application dependencies, migrations, and TLS. It does not install a Unicode font: run `apt-get install fonts-dejavu-core` on the server so PDF generation works. Review [deployment documentation](docs/deployment.mdx) before using it on a server.

Docker remains available:

```bash
docker compose up --build
```

## Production Checklist

- Run all tests and `stk verify` against the release commit.
- Use PostgreSQL, Redis, HTTPS, and secure cookie settings.
- Back up the database and issued-PDF archive together.
- Test restore procedures before relying on the installation.
- Confirm invoice wording and tax treatment with the business's Steuerberater.
- Decide whether customers need e-invoices, and have the Steuerberater check one test invoice.

## License

MIT
