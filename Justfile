set positional-arguments

services := "hearing speech brain body camera"

default:
    @just --list

# run a command in protocol/ and in every service: just each uv run ruff check .
each +cmd:
    cd protocol && {{cmd}}
    for s in {{services}}; do (cd "services/$s" && {{cmd}}) || exit 1; done

# create / refresh every environment
sync: camera-venv
    just each uv sync --extra dev

# Pi only: the camera venv must see apt's Picamera2 (does nothing where that isn't installed)
camera-venv:
    #!/usr/bin/env bash
    set -euo pipefail
    /usr/bin/python3 -c "import picamera2" 2>/dev/null || exit 0
    cd services/camera
    grep -qs '^include-system-site-packages = true' .venv/pyvenv.cfg && exit 0
    rm -rf .venv
    uv venv --system-site-packages --python /usr/bin/python3

# run one service in the foreground (stop it in systemd first)
run svc:
    cd "services/{{svc}}" && uv run $([ -f .env ] && echo "--env-file .env") python -m "tyapa_{{svc}}"

# poke services: just cli ping | just cli frame | just cli say "hello" | just cli act sit | just cli fake-voice
cli *args:
    cd protocol && uv run python -m tyapa_protocol.cli "$@"

test:
    just each uv run --extra dev pytest -q

lint:
    just each uv run ruff check .

format:
    just each uv run ruff check --fix .
    just each uv run ruff format .

check: lint
    just each uv run ruff format --check .

ci: check test

status:
    systemctl --no-pager status 'tyapa*'

restart svc="":
    if [ -z "{{svc}}" ]; then sudo systemctl restart tyapa.target; else sudo systemctl restart "tyapa@{{svc}}"; fi

stop:
    sudo systemctl stop tyapa.target

logs svc="":
    journalctl -f -u "tyapa*{{svc}}*"
