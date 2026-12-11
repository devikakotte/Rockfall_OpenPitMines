"""Run the backend test-suite against a REAL PostgreSQL server.
  python scripts/run_tests_postgres.py                  -> starts a throw-away embedded PostgreSQL (pip install pgserver)
  python scripts/run_tests_postgres.py <sqlalchemy-url> -> uses your own server (database is DROPPED/RECREATED: use an empty test DB!)"""
import os, subprocess, sys, tempfile
env, srv = dict(os.environ), None
if len(sys.argv) > 1: env["TEST_DATABASE_URL"] = sys.argv[1]
else:
    import pgserver; srv = pgserver.get_server(tempfile.mkdtemp(prefix="pgtest_")); env["TEST_DATABASE_URL"] = srv.get_uri().replace("postgresql://", "postgresql+psycopg2://")
try: sys.exit(subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"], env=env, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).returncode)
finally:
    if srv: srv.cleanup()
