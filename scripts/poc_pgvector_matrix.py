#!/usr/bin/env python3
"""PoC-2 & PoC-3 verification script:
Verifies embedded/portable PostgreSQL + pgvector + pg_trgm + jieba hybrid search
and ungraceful crash recovery (SIGKILL / taskkill) across Linux/macOS/Windows.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import asyncpg
import jieba


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def resolve_pg_bin_dir() -> Path:
    env_dir = os.environ.get("PG_BIN_DIR")
    if env_dir and Path(env_dir).is_dir():
        return Path(env_dir)

    initdb_path = shutil.which("initdb")
    if initdb_path:
        return Path(initdb_path).parent

    candidates = [
        Path("/opt/homebrew/opt/postgresql@16/bin"),
        Path("/usr/local/opt/postgresql@16/bin"),
        Path("/usr/lib/postgresql/16/bin"),
        Path("C:/Program Files/PostgreSQL/16/bin"),
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand

    raise RuntimeError("Could not locate PostgreSQL bin directory. Set PG_BIN_DIR.")


def exe_name(bin_dir: Path, name: str) -> str:
    suffix = ".exe" if os.name == "nt" else ""
    return str(bin_dir / f"{name}{suffix}")


def configure_postgres(data_dir: Path, port: int) -> None:
    conf_lines = [
        "",
        "# SuperWiki PoC-2 portable overrides",
        "listen_addresses = '127.0.0.1'",
        f"port = {port}",
        "shared_buffers = '64MB'",
    ]
    if os.name != "nt":
        # Avoid macOS /var/folders Unix socket path > 103 bytes limit
        conf_lines.append("unix_socket_directories = ''")
    with (data_dir / "postgresql.conf").open("a", encoding="utf-8") as fh:
        fh.write("\n".join(conf_lines) + "\n")


def start_postgres(bin_dir: Path, data_dir: Path, log_file: Path) -> int:
    cmd = [
        exe_name(bin_dir, "pg_ctl"),
        "-D",
        str(data_dir),
        "-l",
        str(log_file),
        "-w",
        "start",
    ]
    # Do NOT use capture_output=True here: on Windows, background postgres.exe
    # inherits the stdout/stderr pipe handles and causes subprocess.run() to hang.
    proc = subprocess.run(
        cmd,
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=60,
    )
    if proc.returncode != 0:
        if log_file.exists():
            print(f"[ERROR] postgres.log:\n{log_file.read_text(encoding='utf-8', errors='replace')}")
        raise RuntimeError(f"pg_ctl start exited with code {proc.returncode}")

    pid_file = data_dir / "postmaster.pid"
    pid = int(pid_file.read_text(encoding="utf-8").splitlines()[0].strip())
    return pid


def kill_pid_hard(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=True)
    else:
        os.kill(pid, signal.SIGKILL)


async def wait_until_ready(port: int, user: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            conn = await asyncpg.connect(
                host="127.0.0.1",
                port=port,
                user=user,
                database="postgres",
                timeout=2.0,
            )
            await conn.close()
            return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            await asyncio.sleep(0.5)
    raise RuntimeError(f"PostgreSQL failed to become ready on port {port}: {last_err}")


async def verify_extensions_and_hybrid_search(port: int, user: str) -> None:
    conn = await asyncpg.connect(host="127.0.0.1", port=port, user=user, database="postgres")
    try:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS poc_products (
                id SERIAL PRIMARY KEY,
                sku TEXT NOT NULL,
                title TEXT NOT NULL,
                search_tsv TSVECTOR NOT NULL,
                embedding VECTOR(4) NOT NULL
            );
            """
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_poc_sku_trgm ON poc_products USING gin (sku gin_trgm_ops);"
        )
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_poc_tsv ON poc_products USING gin (search_tsv);")
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_poc_emb_hnsw ON poc_products USING hnsw (embedding vector_cosine_ops);"
        )

        title = "304不锈钢工业离心水泵 耐腐蚀高扬程"
        tokens = " ".join(jieba.cut_for_search(title))
        await conn.execute(
            """
            INSERT INTO poc_products (sku, title, search_tsv, embedding)
            VALUES ($1, $2, to_tsvector('simple', $3), $4::vector);
            """,
            "SW-3000X",
            title,
            tokens,
            "[0.1, 0.2, 0.3, 0.4]",
        )

        # 1. Verify Chinese jieba full-text search
        q_tokens = " & ".join(tok.strip() for tok in jieba.cut("离心水泵") if tok.strip())
        ft_row = await conn.fetchrow(
            "SELECT sku FROM poc_products WHERE search_tsv @@ to_tsquery('simple', $1);",
            q_tokens,
        )
        assert ft_row and ft_row["sku"] == "SW-3000X", f"Full-text search failed: {ft_row}"

        # 2. Verify pg_trgm SKU substring match
        trgm_row = await conn.fetchrow(
            "SELECT sku FROM poc_products WHERE sku ILIKE $1;",
            "%3000X%",
        )
        assert trgm_row and trgm_row["sku"] == "SW-3000X", f"pg_trgm substring search failed: {trgm_row}"

        # 3. Verify pgvector cosine similarity
        vec_row = await conn.fetchrow(
            """
            SELECT sku, 1 - (embedding <=> '[0.1, 0.2, 0.3, 0.4]'::vector) AS sim
            FROM poc_products
            ORDER BY embedding <=> '[0.1, 0.2, 0.3, 0.4]'::vector
            LIMIT 1;
            """
        )
        assert vec_row and vec_row["sku"] == "SW-3000X" and vec_row["sim"] > 0.99, (
            f"pgvector query failed: {vec_row}"
        )
        print("[OK] Initial extensions (vector, pg_trgm), jieba FTS, and vector search verified.")
    finally:
        await conn.close()


async def verify_after_crash_recovery(port: int, user: str) -> None:
    conn = await asyncpg.connect(host="127.0.0.1", port=port, user=user, database="postgres")
    try:
        row = await conn.fetchrow(
            """
            SELECT sku, 1 - (embedding <=> '[0.1, 0.2, 0.3, 0.4]'::vector) AS sim
            FROM poc_products
            WHERE sku = 'SW-3000X';
            """
        )
        assert row and row["sku"] == "SW-3000X" and row["sim"] > 0.99, f"Recovery check failed: {row}"
        print("[OK] Crash recovery verified: WAL replayed and pgvector data intact.")
    finally:
        await conn.close()


def main() -> int:
    bin_dir = resolve_pg_bin_dir()
    print(f"[INFO] Using PostgreSQL binaries from: {bin_dir}")

    pg_user = "superwiki_local"
    port = find_free_port()
    # Avoid tempfile.TemporaryDirectory() on Windows because its restricted ACL
    # blocks PostgreSQL's privilege-dropped initdb/postgres processes.
    work_dir = Path.cwd().resolve() / ".poc-pg-tmp" / f"run-{os.getpid()}-{int(time.time())}"
    work_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        # Grant built-in Users group (SID S-1-5-32-545) full control for dropped-token PG process
        subprocess.run(
            ["icacls", str(work_dir), "/grant", "*S-1-5-32-545:(OI)(CI)F", "/Q"],
            check=False,
        )

    data_dir = (work_dir / "pgdata").resolve()
    log_file = (work_dir / "postgres.log").resolve()

    try:
        # 1. Initialize database via pg_ctl init (handles Windows admin token restriction automatically)
        init_proc = subprocess.run(
            [
                exe_name(bin_dir, "pg_ctl"),
                "init",
                "-D",
                str(data_dir),
                "-o",
                f"-U {pg_user} --auth=trust --encoding=UTF8 --no-locale",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if init_proc.returncode != 0:
            print(f"[ERROR] pg_ctl init failed:\nSTDOUT:\n{init_proc.stdout}\nSTDERR:\n{init_proc.stderr}")
            raise RuntimeError(f"pg_ctl init exited with code {init_proc.returncode}")
        configure_postgres(data_dir, port)
        print(f"[OK] pg_ctl init & config succeeded in {data_dir} on port {port}")

        # 2. Start postgres via pg_ctl
        pid = start_postgres(bin_dir, data_dir, log_file)
        try:
            asyncio.run(wait_until_ready(port, pg_user))
            asyncio.run(verify_extensions_and_hybrid_search(port, pg_user))

            # 3. Simulate sudden power loss
            print(f"[INFO] Simulating crash by killing PID {pid}...")
            kill_pid_hard(pid)
            time.sleep(2.0)

            # 4. Restart and verify WAL crash recovery
            start_postgres(bin_dir, data_dir, log_file)
            asyncio.run(wait_until_ready(port, pg_user))
            asyncio.run(verify_after_crash_recovery(port, pg_user))
        except Exception:
            if log_file.exists():
                print(f"[DEBUG] postgres.log:\n{log_file.read_text(encoding='utf-8', errors='replace')}")
            raise
        finally:
            subprocess.run(
                [exe_name(bin_dir, "pg_ctl"), "-D", str(data_dir), "-m", "fast", "stop"],
                check=False,
            )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    print("[PASS] PoC-2 & PoC-3 desktop PostgreSQL/pgvector matrix test passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
