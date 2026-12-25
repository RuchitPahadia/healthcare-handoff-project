"""Start the whole application: ``python main.py``.

One process on one port: the API under ``/api`` and the built web app at ``/``.

Importing this module does nothing: ``app.main`` is only imported when the
server is built (``create_server`` or the lazy ``main:server`` attribute).
"""

import argparse
import contextlib
import importlib.util
import mimetypes
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"

# Files whose change makes web/dist out of date.
BUILD_INPUTS = (
    "src",
    "public",
    "index.html",
    "package.json",
    "package-lock.json",
    "vite.config.ts",
    "postcss.config.js",
)


# --- web build ---------------------------------------------------------------

def _newest_mtime(path: Path) -> float:
    """Latest modification time of a file or of anything inside a folder."""
    if not path.exists():
        return 0.0
    newest = path.stat().st_mtime
    if path.is_dir():
        for child in path.rglob("*"):
            newest = max(newest, child.stat().st_mtime)
    return newest


def needs_build(web_dir: Path) -> bool:
    """True if web/dist is missing or older than the web sources."""
    index = web_dir / "dist" / "index.html"
    if not index.is_file():
        return True
    built_at = index.stat().st_mtime
    return any(_newest_mtime(web_dir / name) > built_at for name in BUILD_INPUTS)


def needs_install(web_dir: Path) -> bool:
    """True if web/node_modules is missing, unfinished or out of date."""
    # npm writes this file when an install finishes.
    marker = web_dir / "node_modules" / ".package-lock.json"
    if not marker.is_file():
        return True
    return _newest_mtime(web_dir / "package-lock.json") > marker.stat().st_mtime


def build_web(web_dir: Path, rebuild: bool = False) -> bool:
    """Build the web app if needed. Return False if it could not be built.

    A failure never stops the API from starting.
    """
    if not rebuild and not needs_build(web_dir):
        return True

    # The full path matters on Windows, where npm is npm.cmd.
    npm = shutil.which("npm")
    if npm is None:
        print(
            "npm was not found, so the web app was not built. "
            "Install Node.js 22 or newer and run 'python main.py --rebuild'. "
            "The API is still served under /api."
        )
        return False

    commands = [[npm, "run", "build"]]
    if needs_install(web_dir):
        commands.insert(0, [npm, "ci"])

    for command in commands:
        step = " ".join(["npm", *command[1:]])
        print(f"Running '{step}' in {web_dir} ...", flush=True)
        if subprocess.run(command, cwd=web_dir).returncode != 0:
            print(f"'{step}' failed (see above). The API is still served under /api.")
            return False
    return True


# --- database ----------------------------------------------------------------

def refuse_unversioned_database(url: str) -> None:
    """Stop, without changing anything, if the tables are there but Alembic's record is not.

    Databases made before this project used Alembic look like that. The upgrade would
    fail on the first table, and which revision they match depends on their age.
    """
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.exc import SQLAlchemyError

    try:
        engine = create_engine(url)
        try:
            found = inspect(engine)
            tables = set(found.get_table_names())
            if not tables & {"users", "patients", "handoffs"}:
                return
            if "alembic_version" in tables:
                with engine.connect() as connection:
                    if connection.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar():
                        return
            versioned = all(
                name in tables and "version" in {c["name"] for c in found.get_columns(name)}
                for name in ("handoffs", "handoff_items"))
        finally:
            engine.dispose()
    except SQLAlchemyError:
        return  # the migration reports a database it cannot open

    message = [
        "This database has the application's tables but no Alembic revision, so it was made "
        "before the project used Alembic. It was not changed, and the server is not starting.",
        "Start with a new database: set DATABASE_URL to a new one, or move the old SQLite "
        "file away.",
    ]
    if versioned:
        message.append(
            "To keep the data instead, back the database up, run 'python -m alembic stamp 0001' "
            "in this folder and start again. This fits only if its tables match the first "
            "revision, which is not checked here.")
    else:
        message.append(
            "Its tables are older than the first Alembic revision, so they cannot be upgraded "
            "in place.")
    raise SystemExit("\n".join(message))


def run_migrations() -> None:
    """Upgrade the database to the newest Alembic revision.

    Runs in a child process so Alembic's logging setup does not replace ours.
    """
    from app.config import settings

    refuse_unversioned_database(settings.database_url)
    env = os.environ.copy()
    # migrations/env.py falls back to the URL in alembic.ini, which is not
    # necessarily the database the app itself uses.
    env.setdefault("DATABASE_URL", settings.database_url)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"),
         "upgrade", "head"],
        cwd=ROOT,
        env=env,
    )
    if result.returncode != 0:
        raise SystemExit("Database migration failed (see above); not starting.")


def seed_demo() -> None:
    """Do what ``python -m app.seed demo`` does."""
    if importlib.util.find_spec("app.seed") is None:
        raise SystemExit("--demo needs app/seed.py, which is not in this checkout.")

    from app import seed

    if seed.demo_accounts_exist():
        print(
            "Demo accounts already exist, so no demo data was added. Their passwords were "
            "shown only when they were created; for new ones, start with a new database.",
            flush=True,
        )
        return

    # not runpy: the module is imported above, and running it again warns
    code = seed.main(["demo"])
    if code:
        raise SystemExit(code)


# --- server ------------------------------------------------------------------

def resolve_static(dist: Path, url_path: str) -> Optional[Path]:
    """Return the file inside ``dist`` named by ``url_path``, or None.

    Anything that could leave ``dist`` is rejected before the file system is
    touched (on Windows even resolving a UNC path contacts the remote host).
    """
    if url_path.startswith(("/", "\\")) or ":" in url_path or "\0" in url_path:
        return None
    if ".." in url_path.replace("\\", "/").split("/"):
        return None
    try:
        root = dist.resolve()
        candidate = (root / url_path).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            return candidate
    except (OSError, ValueError):
        return None
    return None


# the demo sign-in needs no password, so it exists only where this computer alone can ask
LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")


def demo_api():
    """An API of its own with the demo sign-in, so that ``app.main:app`` never has it."""
    from app.auth import demo
    from app.main import create_app

    api_app = create_app()
    demo.add_to(api_app)
    return api_app


def study_api(conditions: int):
    """An API that holds the study and nothing else, on a database that study mode made."""
    from sqlalchemy.orm import Session

    from app.db.database import engine
    from app.study import api, cases, place

    try:
        place.claim_database(engine, conditions)
    except place.StudyRefused as refusal:
        raise SystemExit(str(refusal))
    run_migrations()
    api_app = api.study_api(conditions)
    with Session(engine, autoflush=False) as db:
        cases.prepare(db, api_app.state.study_plan)
        db.commit()
    return api_app


def create_server(api_app=None, dist_dir: Optional[Path] = None, serve_web: bool = True,
                  only_page: Optional[str] = None):
    """Wrap the API app: mount it at /api and serve the built web app at /.

    With ``only_page`` every other page leads there.
    """
    from fastapi import FastAPI
    from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

    from app.middleware import NoStore

    if api_app is None:
        from app.main import app as api_app

    dist = Path(dist_dir) if dist_dir is not None else WEB_DIR / "dist"

    # The Windows registry can map .js to text/plain, which browsers refuse to
    # run as a module script.
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    mimetypes.add_type("image/svg+xml", ".svg")

    @contextlib.asynccontextmanager
    async def lifespan(_server):
        # A mounted app gets no startup/shutdown events of its own.
        async with api_app.router.lifespan_context(api_app):
            yield

    wrapper = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def not_found(message: str) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "message": message})

    all_methods = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]

    # Mount("/api") does not match "/api" itself, which must not reach the
    # web fallback.
    @wrapper.api_route("/api", methods=all_methods)
    def api_root():
        return not_found("No such API path")

    wrapper.mount("/api", api_app)

    # the wrapper's own answers under /api; the web files keep their caching
    wrapper.add_middleware(NoStore, prefix="/api")

    if serve_web:
        @wrapper.api_route("/{url_path:path}", methods=["GET", "HEAD"])
        def web_app(url_path: str):
            asset = resolve_static(dist, url_path)
            if asset is not None and asset.name != "index.html":
                return FileResponse(asset)
            # A page left open across a rebuild asks for files that are gone;
            # HTML sent as a script would only fail in a confusing way.
            if url_path == "assets" or url_path.startswith("assets/"):
                return not_found("No such file")
            if only_page and not f"/{url_path}/".startswith(f"{only_page}/"):
                return RedirectResponse(only_page)
            index = dist / "index.html"
            if not index.is_file():
                return not_found("The web app is not built. Run 'python main.py --rebuild'.")
            # Client-side routes such as /handoffs/<id> all load the same page.
            return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return wrapper


def __getattr__(name: str):
    """Build ``main:server`` the first time it is asked for."""
    if name == "server":
        server = create_server()
        globals()["server"] = server
        return server
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# --- command line ------------------------------------------------------------

def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Healthcare Handoff application.")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (default: %(default)s)")
    parser.add_argument("--port", type=int, default=8000, help="port to listen on (default: %(default)s)")
    web = parser.add_mutually_exclusive_group()
    web.add_argument("--rebuild", action="store_true", help="rebuild the web app even if it looks current")
    web.add_argument("--no-web", action="store_true", help="serve only the API")
    parser.add_argument("--demo", action="store_true", help="load synthetic demo data before starting")
    parser.add_argument("--study", action="store_true",
                        help="run the study of docs/STUDY_MODE.md, on a database of its own")
    parser.add_argument("--conditions", type=int, choices=(2, 3),
                        help="with --study: how many ways to accept are compared (default: 2)")
    args = parser.parse_args(argv)
    if args.conditions and not args.study:
        parser.error("--conditions needs --study")
    if args.study and args.demo:
        parser.error("--study does not run together with --demo")
    if args.study and args.host not in LOOPBACK_HOSTS:
        parser.error("--study runs on this computer only, without another --host")
    return args


def main(argv=None) -> None:
    args = parse_args(argv)

    import uvicorn

    # A relative SQLite URL must mean the same file wherever this is run from.
    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    api_app = None
    if args.study:
        from app.study.place import use_own_database

        use_own_database()  # before anything reads the settings
        api_app = study_api(args.conditions or 2)
    else:
        run_migrations()
    if args.demo:
        seed_demo()
    if not args.no_web:
        build_web(WEB_DIR, rebuild=args.rebuild)

    if args.demo and args.host in LOOPBACK_HOSTS:
        api_app = demo_api()
        print("Demo sign-in is on: the login page has a button for each demo account.", flush=True)

    if args.study:
        print(f"Study mode is on. Open http://{args.host}:{args.port}/study", flush=True)

    server = create_server(api_app=api_app, serve_web=not args.no_web,
                           only_page="/study" if args.study else None)
    # Uvicorn would believe the address that a program on this computer names in
    # X-Forwarded-For, and every guess at a password could come from a new one.
    uvicorn.run(server, host=args.host, port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
