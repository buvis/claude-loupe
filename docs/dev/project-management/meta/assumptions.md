# Assumptions

## 00002-gate-fix-and-format-on-project-config-v1 (task 5)

- For biome only, a relative path is passed to the tool as an absolute path, so its argv differs from the caller's string.
- For absolute caller paths, argv is unchanged.
- "cwd" is compared by resolved path, because macOS temp directories are symlinked.
- A file whose nearest biome config is in the project root runs biome from the root.
