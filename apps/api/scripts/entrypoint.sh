#!/bin/sh
# Bring the API up from nothing: wait, migrate, lock down, seed, serve.
#
# The steps live in scripts/serve.py so the image, Render's native Python
# runtime and a laptop all run the same ones. Idempotent throughout, so
# `docker compose up` a second time changes nothing and starts just as fast.
set -eu
cd /srv
exec python -m scripts.serve
