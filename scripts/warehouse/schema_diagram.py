#!/usr/bin/env python3
"""
Draw the warehouse's schema: every table and view with its columns, and a line from each key column to the table
it links to. Reads build/warehouse/core/warehouse.duckdb (run build.py first) and writes docs/warehouse-schema.svg.
Needs Graphviz (`dot`).

Usage:  python3 scripts/warehouse/schema_diagram.py [--out docs/warehouse-schema.svg]
"""
import argparse
import html
import subprocess
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent.parent
DB = ROOT / "build" / "warehouse" / "core" / "warehouse.duckdb"

# the column that names each row of a table
PK = {"dim_series": "series_key", "dim_date": "date_id", "dim_atoll": "atoll_id", "dim_island": "island_id",
      "dim_member": "member_id", "dim_dimension": "dimension_id", "dim_theme": "theme_id",
      "dim_category": "category_id", "dim_source": "source_id"}
# key column -> table it links to (the same name means the same thing in every table)
FK = {"series_key": "dim_series", "curated_key": "dim_series", "source_key": "dim_series",
      "date_id": "dim_date", "edition_id": "dim_date", "vintage_id": "dim_date", "first_date_id": "dim_date",
      "last_date_id": "dim_date", "year_id": "dim_date", "quarter_id": "dim_date", "month_id": "dim_date",
      "atoll_id": "dim_atoll", "island_id": "dim_island", "member_id": "dim_member", "member2_id": "dim_member",
      "dimension_id": "dim_dimension", "theme_id": "dim_theme", "category_id": "dim_category",
      "parent_id": "dim_category", "source_id": "dim_source"}
# views: what they are computed from
BUILT_FROM = {"agg_observation": "fact_observation", "check_aggregated": "agg_observation"}
STYLE = {  # header colour, header text colour
    "fact": ("#1f4e79", "white"), "dimension": ("#d9e2ec", "#102a43"), "bridge": ("#f6c177", "#3b2500"),
    "view": ("#c8e6c9", "#1b3d1f")}
TYPES = {"BIGINT": "int", "INTEGER": "int", "VARCHAR": "text", "DOUBLE": "number", "BOOLEAN": "yes/no",
         "DATE": "date"}


def role(table, kind):
    if kind == "VIEW":
        return "view"
    return "fact" if table.startswith("fact_") else "bridge" if table.startswith("bridge_") else "dimension"


def node(table, kind, rows, cols):
    bg, fg = STYLE[role(table, kind)]
    what = "view, computed on request" if kind == "VIEW" else f"{rows:,} rows"
    out = [f'<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" COLOR="#7b8794"'
           f'{" STYLE=\"dashed\"" if kind == "VIEW" else ""}>',
           f'<TR><TD COLSPAN="3" BGCOLOR="{bg}"><FONT COLOR="{fg}"><B>{html.escape(table)}</B></FONT></TD></TR>',
           f'<TR><TD COLSPAN="3" BGCOLOR="{bg}"><FONT COLOR="{fg}" POINT-SIZE="9">{what}</FONT></TD></TR>']
    for col, typ in cols:
        key = "PK" if PK.get(table) == col else "FK" if col in FK else ""
        name = f"<B>{html.escape(col)}</B>" if key == "PK" else html.escape(col)
        out.append(f'<TR><TD ALIGN="LEFT" PORT="in_{col}">{name}</TD>'
                   f'<TD ALIGN="LEFT"><FONT COLOR="#7b8794">{TYPES.get(typ, typ.lower())}</FONT></TD>'
                   + (f'<TD ALIGN="LEFT" PORT="out_{col}"><FONT COLOR="#b44d12" POINT-SIZE="9">{key}</FONT></TD></TR>'
                      if key else '<TD></TD></TR>'))
    out.append("</TABLE>")
    return f'  "{table}" [label=<{"".join(out)}>];'


def dot_source(db):
    tables = db.execute("""SELECT table_name, table_type FROM information_schema.tables
                           WHERE table_schema = 'main' ORDER BY 1""").fetchall()
    lines = ['digraph warehouse {', '  graph [rankdir=LR, splines=true, nodesep=0.35, ranksep=1.1, '
             'fontname="Helvetica", fontsize=11, labelloc=t, label=<<B>statistics.mv data warehouse</B><BR/>'
             '<FONT POINT-SIZE="10">Lines run from a key column (FK) to the table it links to. Dashed tables: views, '
             'computed on request; their key columns link like fact_observation\'s. dim_date year_id, quarter_id and month_id link to dim_date itself.</FONT>>];',
             '  node [shape=plaintext, fontname="Helvetica", fontsize=10];',
             '  edge [color="#7b8794", arrowsize=0.6];']
    for table, kind in tables:
        cols = db.execute("""SELECT column_name, data_type FROM information_schema.columns
                             WHERE table_name = ? ORDER BY ordinal_position""", [table]).fetchall()
        rows = 0 if kind == "VIEW" else db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        lines.append(node(table, "VIEW" if kind == "VIEW" else "TABLE", rows, cols))
        for col, _ in cols:
            target = FK.get(col)
            if target and target != table and PK.get(table) != col and kind != "VIEW":
                lines.append(f'  "{table}":"out_{col}":e -> "{target}":"in_{PK[target]}":w;')
    for view, source in BUILT_FROM.items():
        lines.append(f'  "{view}" -> "{source}" [style=dashed, color="#4c8c4a", label="computed from", '
                     f'fontsize=9, fontcolor="#4c8c4a"];')
    # the tables that hold or compute values on the left, what describes them to the right
    lines.append('  { rank=same; "fact_observation"; "agg_observation"; "check_aggregated"; '
                 '"bridge_lineage"; "bridge_series_member"; }')
    lines.append("}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "warehouse-schema.svg")
    a = ap.parse_args()
    db = duckdb.connect(str(DB), read_only=True)
    src = dot_source(db)
    svg = subprocess.run(["dot", "-Tsvg"], input=src, capture_output=True, text=True, check=True).stdout
    a.out.write_text(svg, encoding="utf-8")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
