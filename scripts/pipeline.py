"""
End-to-end driver: fetch → clean → statements → crosswalk → audit → reconcile.

    uv run python -m scripts.pipeline                     # fetch what is missing, rebuild everything
    uv run python -m scripts.pipeline --skip-fetch        # rebuild from data/original/ (no network)
    uv run python -m scripts.pipeline --refresh --year 2026   # re-download 2026, then rebuild
    uv run python -m scripts.pipeline publish             # build the SQLite + metadata (CI)

The published tables always cover every year in ``config.YEARS``; ``--year``
and ``--since`` only narrow what is fetched.
"""

from __future__ import annotations

import argparse
import sys

from . import audit, clean, config, crosswalk, fetch, publish, reconcile, statements


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["publish"]:
        return publish.main(argv[1:])
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    fetch.add_year_args(p)
    p.add_argument("--skip-fetch", action="store_true", help="no network; use data/original/ as is")
    p.add_argument("--refresh", action="store_true", help="re-download the selected years first")
    args = p.parse_args(argv)
    if not args.skip_fetch:
        fargs = ["--refresh"] if args.refresh else []
        if args.year:
            fargs += ["--year", str(args.year)]
        elif args.since:
            fargs += ["--since", str(args.since)]
        if code := fetch.main(fargs):
            return code  # city site down: keep the processed data as it was
    clean.write(clean.build(config.YEARS))
    statements.main([])
    crosswalk.main([])
    audit.main([])
    return reconcile.main(["--check"])


if __name__ == "__main__":
    sys.exit(main())
