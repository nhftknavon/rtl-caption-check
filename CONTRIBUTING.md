# Contributing

Small, reproducible subtitle bugs are welcome. Open an issue with the command,
Python version, expected result, actual result and a **synthetic** SRT sample.
Replace people's names, customer details and unpublished dialogue before sharing.

For a code change:

1. Use Python 3.9 or later and make a branch.
2. Add a regression test that demonstrates the behavior being changed.
3. Run `PYTHONPATH=src python3 -m unittest discover -s tests -v`.
4. Keep normalization conservative. Never reorder words, guess encoding, shift
   timing or remove visible dialogue without an explicit, reviewed feature.
5. Describe the user-visible change and include a minimal example in the PR.

The project uses the Python standard library at runtime. Contributions are
distributed under the project's MIT license. AI-assisted code should receive
human review and the same behavioral tests as other code.
