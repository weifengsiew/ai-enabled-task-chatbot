# Application configuration

`app.toml` contains version-controlled, non-secret application settings.
Relative resource paths are resolved from the repository root. The relative
storage path is resolved from the process working directory so local and test
data remain isolated.

Secrets and deployment-specific LLM settings belong in environment variables,
not in this directory. `MEOW_DATA_DIR` optionally overrides the configured
storage directory.
