"""Read-only, ordered table fingerprints; row contents are never printed."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9_]+", value):
        raise ValueError("Database identifiers must contain letters, digits or underscores.")
    return chr(96) + value + chr(96)


def snapshot(mysql, client_file, database):
    identifier(database)
    command = [
        str(mysql), "--defaults-file=" + str(client_file), "--batch",
        "--skip-column-names", "--binary-as-hex", "--default-character-set=utf8mb4",
    ]

    def query(sql):
        result = subprocess.run(
            command + ["--execute=SET SESSION time_zone='+00:00'; " + sql],
            capture_output=True, check=False,
        )
        if result.returncode:
            raise RuntimeError("Read-only MySQL query failed; output withheld.")
        return result.stdout

    version, port, data_dir = query(
        "SELECT VERSION(), @@port, @@datadir"
    ).decode("utf-8").strip().split("\t")
    names = query(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        f"WHERE TABLE_SCHEMA='{database}' AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME"
    ).decode("utf-8").splitlines()
    tables = {}
    for name in names:
        identifier(name)
        primary = query(
            "SELECT COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
            f"WHERE TABLE_SCHEMA='{database}' AND TABLE_NAME='{name}' "
            "AND CONSTRAINT_NAME='PRIMARY' ORDER BY ORDINAL_POSITION"
        ).decode("utf-8").splitlines()
        if not primary:
            raise RuntimeError("Every snapshotted table must have a primary key.")
        ordering = ", ".join(identifier(column) for column in primary)
        qualified = identifier(database) + "." + identifier(name)
        rows = query(f"SELECT * FROM {qualified} ORDER BY {ordering}")
        count = int(query(f"SELECT COUNT(*) FROM {qualified}").strip())
        columns = query(
            "SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA "
            "FROM information_schema.COLUMNS "
            f"WHERE TABLE_SCHEMA='{database}' AND TABLE_NAME='{name}' ORDER BY ORDINAL_POSITION"
        )
        tables[name] = {
            "rows": count,
            "content_sha256": hashlib.sha256(rows).hexdigest(),
            "columns_sha256": hashlib.sha256(columns).hexdigest(),
        }
    return {
        "version": version, "port": int(port), "data_dir": data_dir,
        "database": database, "table_count": len(tables), "tables": tables,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql", type=Path, required=True)
    parser.add_argument("--client-file", type=Path, required=True)
    parser.add_argument("--database", default="stock_p6_intraday")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite an existing fingerprint file.")
    result = snapshot(args.mysql, args.client_file, args.database)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"DB_SNAPSHOT=PASS tables={result['table_count']} output={args.output}")
    for name, table in result["tables"].items():
        print(f"{name} rows={table['rows']} sha256={table['content_sha256']}")


# 主程式
if __name__ == "__main__":
    main()
