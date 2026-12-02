The verified ChromaDB V2 snapshot for TaxYar.

`manifest.json` and `SHA256SUMS` describe the archive. Startup reconstructs split parts when `parts` is not empty, checks the archive checksum, and restores the database into the persistent volume only after validation.

This directory is the deployment seed. The live database in `storage/` is not committed.
