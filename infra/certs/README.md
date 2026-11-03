# RDS CA trust bundle

`rds-global-bundle.pem` was fetched over HTTPS from the AWS RDS truststore:
https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem

SHA-256 is recorded in `SHA256SUMS` and verified in the Dockerfile. The bundle parses as 114 CA certificates. Set the runtime PostgreSQL DSN to `sslmode=verify-full&sslrootcert=/app/infra/certs/rds-global-bundle.pem` (encode query parameters normally). Verify the RDS hostname, not its numeric address.

Certificate trust is a reviewed build input. Check AWS RDS CA rotation/expiration notices before release; refresh through the official source, review the certificate set and update its checksum together. This bundled trust material is public, not a secret.
