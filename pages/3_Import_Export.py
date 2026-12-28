"""Madde 7: ogrencileri CSV / TXT / XLSX dosyasindan tabloya aktarma ve disa aktarma."""
import io

import pandas as pd
import streamlit as st

from db import run_query
from modules.ekler.common import can, clean_error, excel_button, run_as_user, start_page

COLUMNS = ["student_number", "first_name", "last_name", "email", "department_name", "enrollment_year"]


def read_file(file):
    if file.name.lower().endswith(".xlsx"):
        return pd.read_excel(file, dtype=str)
    data = file.getvalue()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1254")            # Turkce Excel'in kaydettigi CSV
    first_line = text.splitlines()[0] if text.strip() else ""
    separator = max(",;\t", key=first_line.count)
    return pd.read_csv(io.StringIO(text), sep=separator, dtype=str)


user = start_page("Import / Export Students", "🔄")
import_tab, export_tab = st.tabs(["Import", "Export"])

with import_tab:
    if not can("STUDENTS", "insert"):
        st.info("You do not have permission to add students.")
    else:
        st.write("Required columns: " + ", ".join(f"`{c}`" for c in COLUMNS))
        file = st.file_uploader("Choose a file", type=["csv", "txt", "xlsx"])
        password = st.text_input("Initial password for the new students", type="password")
        if file:
            try:
                data = read_file(file)
            except Exception as e:
                st.error(f"The file could not be read: {e}")
                st.stop()
            data.columns = [str(c).strip().lower() for c in data.columns]
            missing = [c for c in COLUMNS if c not in data.columns]
            if missing:
                st.error("Missing columns: " + ", ".join(missing))
                st.stop()
            st.dataframe(data[COLUMNS], hide_index=True)

            if st.button("Import into STUDENTS table", type="primary", disabled=not password):
                departments = run_query("SELECT department_id, department_name FROM DEPARTMENTS")
                department_ids = {r["department_name"].strip().lower(): int(r["department_id"])
                                  for _, r in departments.iterrows()}
                added, errors = 0, []
                for line, row in enumerate(data[COLUMNS].to_dict("records"), start=2):
                    try:
                        if any(pd.isna(v) or not str(v).strip() for v in row.values()):
                            raise ValueError("Empty value")
                        row = {k: str(v).strip() for k, v in row.items()}
                        department = department_ids.get(row["department_name"].lower())
                        if department is None:
                            raise ValueError(f"Unknown department: {row['department_name']}")
                        run_as_user("EXEC sp_add_student ?, ?, ?, ?, ?, ?, ?",
                                    (row["email"], password, department, int(row["student_number"]),
                                     row["first_name"], row["last_name"], int(row["enrollment_year"])))
                        added += 1
                    except Exception as e:
                        errors.append({"File line": line, "Error": clean_error(e)})
                st.success(f"{added} student(s) added to the database.")
                if errors:
                    st.warning(f"{len(errors)} line(s) were skipped:")
                    st.dataframe(pd.DataFrame(errors), hide_index=True)

with export_tab:
    if not can("STUDENTS", "read"):
        st.info("You do not have permission to read students.")
    else:
        students = run_query("""
            SELECT s.student_number, s.first_name, s.last_name, u.email, d.department_name, s.enrollment_year
            FROM STUDENTS s
            JOIN USERS u       ON u.user_id_ = s.user_id_
            JOIN DEPARTMENTS d ON d.department_id = s.department_id
            ORDER BY s.student_number""")
        st.dataframe(students, hide_index=True)
        c1, c2, c3 = st.columns(3)
        c1.download_button("Save as CSV", students.to_csv(index=False).encode("utf-8-sig"), "students.csv")
        c2.download_button("Save as TXT", students.to_csv(index=False, sep="\t").encode("utf-8-sig"), "students.txt")
        with c3:
            excel_button(students, "students")
