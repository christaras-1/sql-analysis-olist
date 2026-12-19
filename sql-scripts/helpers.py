# Helper functions: show() prints formatted tables in the console, and export_to_excel() writes each query result to a sheet
import pandas as pd

NO_FORMAT = {"year", "rnk"}


def _fmt(col, value):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int) and col not in NO_FORMAT:
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def show(con, query):
    result = con.execute(query)
    cols = [d[0] for d in result.description]
    rows = result.fetchall()
    cells = [[_fmt(c, v) for c, v in zip(cols, row)] for row in rows]
    # Column width = longest of the header and every value (works even if the query returns no rows)
    widths = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(cols)]
    is_num = [
        all(isinstance(row[i], (int, float)) and not isinstance(row[i], bool)
            for row in rows if row[i] is not None)
        for i in range(len(cols))
    ]

    def line(values):
        return " | ".join(v.rjust(w) if n else v.ljust(w)
                          for v, w, n in zip(values, widths, is_num))

    print(line(cols))
    print("-+-".join("-" * w for w in widths))
    for r in cells:
        print(line(r))
    print()


def export_to_excel(con, queries, out_path):
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        for sheet, sql in queries.items():
            name = sheet[:31]
            df = con.execute(sql).fetchdf()
            df.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            for i, col in enumerate(df.columns, start=1):
                letter = ws.cell(row=1, column=i).column_letter
                fmt = None
                if col not in NO_FORMAT:
                    if pd.api.types.is_integer_dtype(df[col]):
                        fmt = "#,##0"
                    elif pd.api.types.is_float_dtype(df[col]):
                        fmt = "#,##0.00"
                if fmt:
                    for cell in ws[letter][1:]:
                        cell.number_format = fmt
                widest = max([len(str(col))] + [len(str(v)) for v in df[col]])
                ws.column_dimensions[letter].width = widest + 4