# database.py
import duckdb
import json
import pandas as pd
from pathlib import Path
from typing import Optional

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

class DBManager:
    def __init__(self):
        self.conns: dict[str, duckdb.DuckDBPyConnection] = {}

    def get_or_create(self, session_id: str, json_path: Optional[Path] = None) -> duckdb.DuckDBPyConnection:
        if session_id in self.conns:
            return self.conns[session_id]

        db_path = DATA_DIR / f"{session_id}.duckdb"
        con = duckdb.connect(str(db_path))

        # Phần import JSON chỉ chạy nếu có file và bảng chưa tồn tại
        if json_path and json_path.exists():
            has_balance = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='balance_sheet'"
            ).fetchone()

            if not has_balance:
                print(f"[DEBUG] Đang import JSON cho session {session_id}: {json_path}")
                try:
                    with open(json_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)

                    table_mapping = {
                        "financial_reports": "financial_reports",
                        "balance_sheet_items": "balance_sheet",
                        "income_statement_items": "income_statement",
                        "cash_flow_items": "cash_flow"
                    }

                    imported = []
                    for json_key, table_name in table_mapping.items():
                        if json_key in data and isinstance(data[json_key], list) and data[json_key]:
                            df = pd.DataFrame(data[json_key])
                            con.register("temp_df", df)
                            con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM temp_df")
                            con.execute("DROP VIEW IF EXISTS temp_df")
                            imported.append(table_name)
                            print(f"[DEBUG] Tạo bảng {table_name} thành công với {len(df)} dòng")

                    if not imported:
                        print(f"[DEBUG] Không import được dữ liệu. File JSON thiếu các key mong đợi: {list(table_mapping.keys())}")

                    # Index cho query nhanh
                    con.execute("CREATE INDEX IF NOT EXISTS idx_bs_code ON balance_sheet(item_code)")
                    con.execute("CREATE INDEX IF NOT EXISTS idx_is_code ON income_statement(item_code)")

                except Exception as e:
                    print(f"[ERROR IMPORT] Lỗi khi import file {json_path}: {str(e)}")

        self.conns[session_id] = con
        return con

    def get_schema_summary(self, con: duckdb.DuckDBPyConnection) -> str:
        tables = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchdf()["name"].tolist()

        if not tables:
            return "Chưa có dữ liệu báo cáo tài chính nào được tải lên."

        lines = []
        for tbl in tables:
            cols = con.execute(f"DESCRIBE {tbl}").fetchdf()
            col_str = ", ".join(f"{row['column_name']} ({row['column_type']})" for _, row in cols.iterrows())
            lines.append(f"Table '{tbl}': {col_str}")
        return "\n".join(lines)


db_manager = DBManager()