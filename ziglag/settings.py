import os
from pathlib import Path

import stk

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Config(stk.Config):
    APP_NAME = os.environ.get("APP_NAME", "ZigLag")
    APP_TAGLINE = os.environ.get("APP_TAGLINE", "Self-hosted invoicing")
    APP_DESCRIPTION = os.environ.get("APP_DESCRIPTION", "Self-hosted invoicing")

    SQLALCHEMY_DATABASE_URI = os.environ.get("SQLALCHEMY_DATABASE_URI")
    if not SQLALCHEMY_DATABASE_URI:
        # stk creates instance/ only for its own default database name.
        (PROJECT_ROOT / "instance").mkdir(exist_ok=True)
        SQLALCHEMY_DATABASE_URI = (
            f"sqlite+aiosqlite:///{PROJECT_ROOT / 'instance' / 'ziglag.db'}"
        )

    STK_CLI_SECTIONS = [("Backup", ["backup"]), ("Upgrade", ["adopt-stk16"])]

    # Accounts are created by /setup and by admins, never by public sign-up.
    SECURITY_REGISTERABLE = False
    SECURITY_PASSWORD_LENGTH_MIN = int(
        os.environ.get(
            "SECURITY_PASSWORD_LENGTH_MIN", stk.Config.SECURITY_PASSWORD_LENGTH_MIN
        )
    )
    SECURITY_TOTP_ISSUER = "ZigLag"
    SECURITY_EMAIL_SENDER = os.environ.get(
        "SECURITY_EMAIL_SENDER", "noreply@ziglag.com"
    )
