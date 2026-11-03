from __future__ import annotations

import argparse
import json
import os
import secrets
from uuid import uuid4
from pathlib import Path


def administration_settings(parser, *, local_allowed=False):
    from .config import Settings
    dsn = os.getenv("NEXUS_MIGRATION_DATABASE_URL")
    if dsn:
        if not dsn.startswith(("postgresql://", "postgres://")):
            parser.error("administration requires an explicit PostgreSQL migration DSN")
        return Settings.from_env(database_url_override=dsn)
    if not local_allowed or os.getenv("NEXUS_ENVIRONMENT", "dev") not in {"dev", "test"} or os.getenv("NEXUS_DATABASE_URL") or os.getenv("NEXUS_ALLOW_LOCAL_ADMIN") != "1" or not os.getenv("NEXUS_DATABASE_PATH"):
        parser.error("set NEXUS_MIGRATION_DATABASE_URL with privileged credentials; local dev administration requires explicit NEXUS_DATABASE_PATH and NEXUS_ALLOW_LOCAL_ADMIN=1")
    return Settings.from_env()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    server = sub.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    server.add_argument("--reload", action="store_true")
    sub.add_parser("seed")
    sub.add_parser("migrate")
    identity = sub.add_parser("bind-identity", help="Bind an explicitly provisioned OIDC subject using administration database credentials")
    identity.add_argument("--issuer", required=True)
    identity.add_argument("--subject", required=True)
    identity.add_argument("--user-id", required=True)
    provision = sub.add_parser("provision-institution", help="Privileged atomic institution and initial OIDC administrator provisioning; creates no funds")
    provision.add_argument("--name", required=True)
    provision.add_argument("--currency", required=True)
    provision.add_argument("--jurisdiction", required=True)
    provision.add_argument("--email", required=True)
    provision.add_argument("--issuer", required=True)
    provision.add_argument("--subject", required=True)
    sub.add_parser("print-openapi")
    args = parser.parse_args(argv)
    if args.cmd in {"serve", "seed", "migrate", "bind-identity", "provision-institution"} and os.getenv("NEXUS_ENVIRONMENT", "dev") not in {"dev", "test"}:
        parser.error("This build supports local simulation only; qualification and environment labels do not enable production runtime.")
    if args.cmd == "migrate":
        from .config import Settings
        from .db import Database
        if os.getenv("NEXUS_DATABASE_URL") or os.getenv("NEXUS_MIGRATION_DATABASE_URL"):
            settings = administration_settings(parser)
        else:
            settings = Settings.from_env()
        Database(settings, migrate=True)
        print("schema migration complete")
        return 0
    if args.cmd in {"bind-identity", "provision-institution"}:
        from .db import Database
        from .security import new_salt, password_hash
        from .utils import canonical_json, utc_now
        settings = administration_settings(parser, local_allowed=True)
        if args.issuer != settings.openid_issuer or not args.subject.strip() or len(args.subject) > 512:
            parser.error("issuer must match configured trusted issuer and subject must be nonempty and bounded")
        database = Database(settings)
        try:
            with database.transaction() as conn:
                if args.cmd == "provision-institution":
                    if not 1 <= len(args.name.strip()) <= 200 or len(args.currency) != 3 or not args.currency.isascii() or not args.currency.isalpha() or args.currency != args.currency.upper():
                        raise ValueError("name and uppercase ISO currency required")
                    if not args.jurisdiction.strip() or "@" not in args.email or any(ord(c) < 32 for c in args.email):
                        raise ValueError("jurisdiction and valid email required")
                    if conn.execute("SELECT institution_id FROM institutions WHERE name=?", (args.name.strip(),)).fetchone():
                        raise ValueError("institution name already exists")
                    institution_id, user_id = str(uuid4()), str(uuid4())
                    conn.execute("INSERT INTO institutions (institution_id,name,default_currency,jurisdiction,status,custody_mode,signing_mode,legal_entity_id) VALUES (?,?,?,?,?,?,?,?)", (institution_id, args.name.strip(), args.currency, args.jurisdiction, "ACTIVE", 0, "non-custodial", None))
                    salt = new_salt()
                    # Password is random, never exposed, and cannot be used by
                    # nondevelopment authentication. This identity uses OIDC.
                    conn.execute("INSERT INTO users (user_id,institution_id,tenant_id,email,role,password_salt,password_hash,status) VALUES (?,?,?,?,?,?,?,?)", (user_id, institution_id, None, args.email.lower(), "Admin", salt, password_hash(secrets.token_urlsafe(64), salt), "ACTIVE"))
                else:
                    user = conn.execute("SELECT user_id,institution_id FROM users WHERE user_id=? AND status='ACTIVE'", (args.user_id,)).fetchone()
                    if not user:
                        raise ValueError("active pre-provisioned user not found")
                    user_id, institution_id = user["user_id"], user["institution_id"]
                conn.execute("INSERT INTO oidc_identities (identity_id,issuer,subject,user_id) VALUES (?,?,?,?)", (str(uuid4()), args.issuer, args.subject, user_id))
                conn.execute("INSERT INTO audit_events (audit_event_id,institution_id,actor_user_id,entity_type,entity_id,event_type,correlation_id,causation_id,before_json,after_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (str(uuid4()), institution_id, None, "user", user_id, "CONTROL_PLANE_IDENTITY_PROVISIONED", str(uuid4()), None, None, canonical_json({"issuer": args.issuer, "subject": args.subject, "user_id": user_id, "method": "privileged CLI"}), utc_now()))
        except Exception:
            parser.error("provisioning failed; transaction rolled back. Check conflicts and administrative database permissions without exposing credentials.")
        print(json.dumps({"institution_id": institution_id, "user_id": user_id, "identity_bound": True, "funded_accounts": 0}))
        return 0
    if args.cmd == "print-openapi":
        print(Path(__file__).with_name("openapi.json").read_text())
        return 0
    if args.cmd == "serve":
        import uvicorn
        from .config import Settings
        settings = Settings.from_env()
        if args.reload and settings.environment not in {"dev", "test"}:
            parser.error("reload is development-only")
        uvicorn.run("nexus.web:app", host=args.host, port=args.port, reload=args.reload, limit_concurrency=100, timeout_keep_alive=5)
        return 0
    from . import api
    api.initialize_runtime()
    svc, settings = api.svc, api.settings
    if settings.environment not in {"dev", "test"}:
        parser.error("demo seeding is development-only")
    print(json.dumps(svc.seed_demo(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
