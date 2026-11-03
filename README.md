# CHRONOS-8

![CI](https://github.com/FVFtech/CHRONOS-8/actions/workflows/ci.yml/badge.svg)
![Release](https://github.com/FVFtech/CHRONOS-8/actions/workflows/release.yml/badge.svg)

CHRONOS-8 is a production-oriented dual-rail financial settlement platform.

It provides:
- a canonical ledger
- policy and compliance checks
- settlement orchestration across bank, Canton, Stellar, and token rails
- SQLite-backed persistence for local, sandbox, and CI deployments
- an HTTP API and CLI entrypoint
- tests and deployment scaffolding

## Run
```bash
python -m nexus.cli demo
python -m nexus.cli serve --host 127.0.0.1 --port 8080
```

## Test
```bash
python -m unittest discover -s tests
```

## Production posture
- state, policy, and execution are separated
- every transfer is state-machine driven
- ledger writes are persisted transactionally
- the API is intentionally thin and can sit behind a reverse proxy, auth gateway, and WAF


## GitHub and release automation
- Feature branch: `feature/canton-stellar-contracts`
- CI: `.github/workflows/ci.yml`
- Release workflow: `.github/workflows/release.yml`
