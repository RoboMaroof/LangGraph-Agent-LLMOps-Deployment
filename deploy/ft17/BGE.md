# Prepare FT17 embeddings

From the repository root on Linux, use Python 3.10, Bash and Docker Compose v2.
The first command selects a dedicated cache. Keep the export in effect for each
check or build, including in a new terminal.

```bash
export HF_HUB_CACHE="$HOME/.cache/ft17/bge-5c38ec7/hub"
python3.10 deploy/ft17/bge_setup.py --fetch "$HF_HUB_CACHE"
python3.10 deploy/ft17/bge_setup.py --verify "$HF_HUB_CACHE"
bash deploy/ft17/run.sh check
```

The initial fetch needs HTTPS access to Hugging Face. It downloads the ten files
listed in bge-lock.json at the pinned revision. Subsequent runs verify the
existing snapshot locally. If verification fails, inspect the cache and choose
a fresh directory. The setup command leaves existing model directories alone.
For offline staging, copy a verified hub and use the last two commands.
The wrapper verifies the staged copies before Docker can use them.

A passing check covers model staging, source compilation and Compose configuration.
Building images can still require network access for dependencies. On a fresh
installation continue with the build and startup instructions in README.md.
On a running installation avoid rebuilding the active image tags during this test.

## Maintainers

The lock records matching SHA-256 digests from the deployed image and a separate
download in clean42. The one-time import also checks the local snapshot. Commit
the generated lock alongside the setup script. Users need only the committed lock.
A revision change requires a reviewed lock update and a fresh index because the
collection identifier does not include the embedding weights.
