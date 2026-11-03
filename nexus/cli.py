from __future__ import annotations

import argparse
import json

from .api import settings, db, svc, serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    sub.add_parser("seed")
    sub.add_parser("print-openapi")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        serve()
        return 0
    if args.cmd == "seed":
        print(json.dumps(svc.seed_demo(), indent=2))
        return 0
    if args.cmd == "print-openapi":
        print(json.dumps({"openapi": "3.1.0", "info": {"title": "NEXUS", "version": "0.1.0"}, "paths": {"/healthz": {}, "/auth/login": {}, "/transfer-intents": {}}}, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
