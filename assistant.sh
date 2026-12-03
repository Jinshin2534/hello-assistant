#!/bin/sh
# どこからでも ./assistant.sh で起動できるように
cd "$(dirname "$0")" && exec uv run --quiet python -W ignore -m assistant.main "$@"
