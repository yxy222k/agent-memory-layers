# Work inbox

Create a complete record with `aml capture --kind inbox --title "Observation" --body-stdin`. Include a product and tenant for scoped observations. Use the same host and agent for sync. A title without a body creates a draft unless the instance requires complete notes.

After local commit, correct an entry with `--kind inbox --corrects ID`, supplement an incomplete note with `--kind inbox --supplements FILENAME` or withdraw a record with `--kind revoke --target ID`. Include a complete replacement or withdrawal reason in the same scope. Review hand-authored files and uncommitted drafts manually before referencing them.

Corrections and withdrawals are append-only. They change visibility without erasing the original text from Git. Review records in an isolated worktree before promoting them into curated layers.
