from __future__ import annotations

import argparse
import json

from .api_server import serve
from .config import Settings
from .serialization import to_jsonable
from .service import NexusService

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Project Nexus command line")
    sub = parser.add_subparsers(dest="command", required=True)

    demo_parser = sub.add_parser("demo", help="Run a seeded transfer demo")
    demo_parser.add_argument("--database-url", default=None)

    serve_parser = sub.add_parser("serve", help="Run the HTTP API")
    serve_parser.add_argument("--host", default=None)
    serve_parser.add_argument("--port", type=int, default=None)
    serve_parser.add_argument("--database-url", default=None)
    serve_parser.add_argument("--no-seed", action="store_true")

    snapshot_parser = sub.add_parser("snapshot", help="Print a seeded service snapshot")
    snapshot_parser.add_argument("--database-url", default=None)

    args = parser.parse_args(argv)
    base = Settings.from_env()

    if args.command == "demo":
        settings = Settings(
            host=base.host,
            port=base.port,
            database_url=args.database_url or base.database_url,
            demo_seed=True,
            log_level=base.log_level,
        )
        service = NexusService(settings)
        source = service.get_account("treasury-usd")
        destination = service.get_account("partner-usd")
        result = service.submit_transfer({
            "source_account_id": source.account_id,
            "destination_account_id": destination.account_id,
            "asset": "USD",
            "amount": "25000.00",
            "rail_preference": "bank",
            "memo": "Demo settlement",
            "jurisdiction": "US",
            "metadata": {"travel_rule_complete": True},
        })
        print(json.dumps(to_jsonable(result), indent=2))
        return 0

    if args.command == "snapshot":
        settings = Settings(
            host=base.host,
            port=base.port,
            database_url=args.database_url or base.database_url,
            demo_seed=True,
            log_level=base.log_level,
        )
        service = NexusService(settings)
        print(json.dumps(to_jsonable(service.snapshot()), indent=2))
        return 0

    if args.command == "serve":
        settings = Settings(
            host=args.host or base.host,
            port=args.port or base.port,
            database_url=args.database_url or base.database_url,
            demo_seed=not args.no_seed if args.no_seed else base.demo_seed,
            log_level=base.log_level,
        )
        serve(settings, background=False)
        return 0

    return 1
