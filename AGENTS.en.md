# Working on ListenPDF

[简体中文](AGENTS.md) · **English**

- Use [SPEC](docs/SPEC.en.md) for requirements, [DESIGN](docs/DESIGN.en.md) for architectural decisions, and [TASKS](docs/TASKS.en.md) for verification status.
- Work in small steps in dependency order. Start with repeatable tests for scheduling, recovery, caching, and parsing edge cases.
- Keep the Tauri, React, and Python architecture. Separate PDF parsing, speech synthesis, and the playback interface.
- Use test doubles to reproduce failures and state transitions. Verify real speech synthesis, the player, and installation through their actual workflows.
- Before packaging for Windows, check TypeScript, build the frontend, run the full Python test suite, and verify the Rust build.
- Protect local documents and credentials. Send only narration text for online synthesis. Store commercial speech service credentials in the operating system’s credential store.
- Record the evidence, reproduction commands, and remaining prerequisites for anything that still needs verification.
- For each release, build and verify the app and engine in a temporary directory before replacing the working version. Test again before removing the previous version, build directories, temporary tools, and test files. Keep the source, user data, runtime dependencies, latest plugin, and the executable path configured in Zotero. Retain the last working version if verification fails.
