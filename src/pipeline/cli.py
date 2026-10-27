"""Command line: python -m pipeline <command>

  check-sources   verify raw file checksums (rule V01)
  init-db         drop and rebuild the schema, load reference tables, verify
  build           init-db + load and validate every source (480-row panel)
  export          write the hand-off tables to data/exports/ as CSV
  measures        regenerate the Power BI measure files from powerbi/measures.yaml
"""
from __future__ import annotations

import argparse
import sys

from . import checksums, db, init_db


def cmd_check_sources(_args) -> int:
    results = checksums.check_sources()
    for r in results:
        status = "ok " if r["ok"] else ("MISSING" if r["observed_sha"] is None else "CHANGED")
        print(f"  {status:8} {r['source_id']:22} {r['file_path']}")
    bad = [r for r in results if not r["ok"]]
    print(f"{len(results) - len(bad)}/{len(results)} files verified")
    return 1 if bad else 0


def cmd_init_db(_args) -> int:
    eng = db.engine()
    init_db.run_ddl(eng)
    print("Schema built (stg, dw, audit, bi).")
    for table, n in init_db.load_reference(eng).items():
        print(f"  {table:28} {n:3} rows")
    failed = 0
    for label, ok, _sql in init_db.verify(eng):
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
        failed += not ok
    return 1 if failed else 0


def cmd_build(_args) -> int:
    from . import build
    return build.run(db.engine())


def cmd_export(_args) -> int:
    from . import export
    m = export.run(db.engine())
    for name, f in m["files"].items():
        print(f"  {name:28} {f['rows']:6} rows")
    print(f"Exported to data/exports/ from load run {m['load_run_id']}")
    return 0


def cmd_measures(_args) -> int:
    from . import measures
    measures.write_outputs()
    n = len(measures.load()["measures"])
    print(f"{n} measures written to powerbi/measures.dax, powerbi/create_measures.csx "
          "and docs/measure_dictionary.md")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pipeline")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("check-sources").set_defaults(func=cmd_check_sources)
    sub.add_parser("init-db").set_defaults(func=cmd_init_db)
    sub.add_parser("build").set_defaults(func=cmd_build)
    sub.add_parser("export").set_defaults(func=cmd_export)
    sub.add_parser("measures").set_defaults(func=cmd_measures)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
