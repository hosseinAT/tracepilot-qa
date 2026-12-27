"""Command line entry points for reproducible experiments and operator workflows."""

import argparse
import asyncio
import json
import os
from contextlib import closing
from pathlib import Path

from .domain import DEMO, Principal, Question
from .encoder import Encoder, download
from .store import Store, migrate


def dump(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(prog="python -m tracepilot")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in [
        "fetch",
        "migrate",
        "seed",
        "openapi",
        "evaluate",
        "load",
        "llm-test",
        "mcp",
        "offline",
        "prune",
    ]:
        sub.add_parser(name)
    ask = sub.add_parser("ask")
    ask.add_argument("question")
    ingest = sub.add_parser("index")
    ingest.add_argument("tenant")
    ingest.add_argument("directory", type=Path)
    sync = sub.add_parser("sync")
    sync.add_argument("kind", choices=["ticket", "page"])
    sync.add_argument("tenant")
    sync.add_argument("case")
    sync.add_argument("remote_id")
    web = sub.add_parser("serve")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", default=8062, type=int)
    args = parser.parse_args()
    cmd = args.cmd
    if cmd == "fetch":
        return download()
    if cmd == "migrate":
        return migrate()
    if cmd == "serve":
        import uvicorn

        uvicorn.run(
            "tracepilot.api:create_app", factory=True, host=args.host, port=args.port, access_log=False
        )
        return
    if cmd == "openapi":
        from .api import create_app

        return dump(create_app().openapi())
    if cmd == "prune":
        import psycopg

        with psycopg.connect(os.environ["TRACE_DB"]) as conn:
            print(
                conn.execute("DELETE FROM tp_audit WHERE created < now()-interval '30 days'").rowcount
            )
        return
    with closing(Store(Encoder())) as store:
        if cmd == "seed":
            from .ingest import load_sources

            if os.getenv("TRACE_AUTH") != "demo":
                raise RuntimeError("Seed requires explicit demo mode")
            print(
                store.index(
                    DEMO.model_copy(update={"role": "ops"}),
                    load_sources(Path("examples")),
                    replace_demo=True,
                )
            )
        elif cmd == "index":
            from .ingest import load_sources

            who = Principal(tenant=args.tenant, role="ops", actor="importer")
            if who.tenant == DEMO.tenant:
                raise ValueError("Reserved training workspace")
            print(store.index(who, load_sources(args.directory)))
        elif cmd == "sync":
            from .connectors import import_one

            who = Principal(tenant=args.tenant, role="ops", actor="importer")
            if who.tenant == DEMO.tenant:
                raise ValueError("Reserved training workspace")
            record = import_one(args.kind, args.remote_id, args.case)
            print(store.index(who, [record]))
        elif cmd == "ask":
            from .agents import investigate

            dump(asyncio.run(investigate(store, DEMO, Question(question=args.question))).model_dump())
        elif cmd == "mcp":
            from .mcp_server import create_server

            create_server(store).run(transport="stdio")
        elif cmd == "offline":
            from .offline import build

            asyncio.run(build(store))
        else:
            from .evaluation import benchmark, llm_trial, load_trial

            if cmd == "evaluate":
                dump(benchmark(store))
            elif cmd == "load":
                dump(asyncio.run(load_trial(store)))
            elif cmd == "llm-test":
                dump(asyncio.run(llm_trial(store)))


if __name__ == "__main__":
    main()
