# Court Sand Yard

Inspect weighed sand beds and issue site-bound packing receipts for court repairs.
## Local verification

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m grass_yard demo
PYTHONPATH=src python3 -m grass_yard bench --size 1000
PYTHONPATH=src python3 -m grass_yard fuzz --seed 31
```

## Working with state

Python 3.11 standard library. The demo uses a temporary state file.
Use `--db` before `run` or `serve` to point both processes at the same state.
`run` accepts an operation name followed by a JSON file or `-` to read stdin.

```bash
PYTHONPATH=src python3 -m grass_yard --db var/desk.sqlite3 run register examples/grass-yard.json
PYTHONPATH=src python3 -m grass_yard --db var/desk.sqlite3 serve
```

`GET /healthz` checks transport readiness. `GET /routes` lists the operations.
Send the same operation JSON via `POST /api/<operation>`.
See [contract](docs/SPEC.md) for input fields and [design](docs/DESIGN.md) for storage and responsibilities.

## Container

Run `docker compose up --build` if you need a container. The bind on loopback
uses host port 18840 and persists service state in a named volume.
