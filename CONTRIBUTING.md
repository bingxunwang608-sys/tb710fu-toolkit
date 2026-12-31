# Contributing

Thanks for helping! A few notes:

- Keep it stdlib-only (Python ≥ 3.9). No new runtime dependencies.
- Offline logic (GPT patching, super verification, rawprogram parsing) must stay testable
  without a device: add tests under `tests/` and run `pytest -q`.
- Never commit firmware images, firehose loaders (`.melf`), OTA payloads or signing keys.
- If you successfully flash another system on a TB710FU (or a close sibling), please add a row to
  [`docs/compatibility.md`](docs/compatibility.md) with version, a short note and the steps/gotchas.
- Be honest about what was tested on real hardware and what was not.

## Development

```bash
pip install -e . pytest
pytest -q
# try the offline commands on a rawprogram package you already have:
tb710fu gpt-patch --pkg <pkg>
tb710fu verify-super --pkg <pkg>
tb710fu plan --pkg <pkg>
```
