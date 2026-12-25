"""The study from the command line. docs/STUDY_MODE.md says when each is used.

    python -m app.study assign
    python -m app.study export --out <new folder>
    python -m app.study analyse --data <folder of the export> --out <folder>
    python -m app.study delete --participant 7
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from app.study.place import CASES, StudyRefused, assignment_file, use_own_database


def _assign(args) -> None:
    import json

    from app.study.assign import as_csv, assignment, read_rows

    scored = json.loads(CASES.read_text(encoding="utf-8"))["scored"]
    stable, unstable = ([c["id"] for c in scored if c["handoff"]["illness_severity"] == severity]
                        for severity in ("STABLE", "UNSTABLE"))
    for conditions in (2, 3):
        path = assignment_file(conditions, args.out)
        rows = assignment(conditions, stable, unstable)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(as_csv(rows), encoding="utf-8", newline="")
            print(f"Wrote {path}")
        elif read_rows(path) == rows:
            print(f"{path} is the list of this seed already.")
        else:
            raise StudyRefused(f"{path} holds another list. It was not changed: the list is made "
                               "once, before the first participant.")


def _database():
    """A session on the study's database, which has to be there already."""
    use_own_database()
    from sqlalchemy import inspect
    from sqlalchemy.orm import Session

    from app.db.database import engine

    file = engine.url.database
    if engine.dialect.name != "sqlite" or not file or not Path(file).is_file():
        raise StudyRefused("There is no study database yet. python main.py --study makes one.")
    if not inspect(engine).has_table("study_info"):
        raise StudyRefused("This database was not made by study mode. It was not changed.")
    return Session(engine, autoflush=False)


def _export(args) -> None:
    with _database() as db:
        from app.study.cases import load_cases
        from app.study.models import StudyInfo
        from app.study.place import database_name, require_same_content
        from app.study.records import SHEETS, export

        require_same_content(db.get(StudyInfo, 1))
        written = export(db, {c.id: c for c in load_cases()[1]}, args.out,
                         database_name(db.get_bind().url.database))
    print(f"Wrote {', '.join(written)} to {args.out}")
    print(f"Give each scorer one sheet and nothing else: {' or '.join(SHEETS)}.")


def _delete(args) -> None:
    with _database() as db:
        from app.study.records import delete

        delete(db, args.participant)
    print(f"Deleted the data of participant {args.participant}. The number stays used. Folders "
          "that were exported before still hold it: delete them and export again.")


def _analyse(args) -> None:
    from app.study.analysis import analyse

    for path in analyse(args.data, args.out):
        print(f"Wrote {path}")


def _parse(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.study", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, run, help_: str) -> argparse.ArgumentParser:
        made = commands.add_parser(name, help=help_, allow_abbrev=False)
        made.set_defaults(run=run)
        return made

    command("assign", _assign, "make the lists of cases and conditions").add_argument(
        "--out", type=Path, default=CASES.parent, help="folder (default: study)")
    command("export", _export, "write the data as CSV files").add_argument(
        "--out", type=Path, required=True, help="a new folder")
    analysis = command("analyse", _analyse, "analyse an export that two people have scored")
    analysis.add_argument("--data", type=Path, required=True, help="folder of the export")
    analysis.add_argument("--out", type=Path, required=True, help="folder for the report")
    command("delete", _delete, "delete the data of one participant").add_argument(
        "--participant", type=int, required=True)
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse(argv)
    try:
        args.run(args)
    except StudyRefused as refusal:
        print(refusal, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
