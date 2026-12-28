"""Madde 5 ve 6: yetkiye gore okuma / ekleme / guncelleme / silme."""
import streamlit as st

from db import run_query
from modules.ekler.common import can, finish, run_as_user, show_error, start_page
from modules.ekler.records import (TABLES, delete_sql, insert_fields, insert_sql,
                                   list_rows, record_form)

user = start_page("Data Management", "🗂️")

allowed = [t for t in TABLES if can(t, "read")]
if not allowed:
    st.info("You do not have permission to read any table.")
    st.stop()

table = st.selectbox("Table", allowed)
info = TABLES[table]
rows = list_rows(table)
st.dataframe(rows, hide_index=True)

labels = {int(r[info["pk"]]): r["label"] for _, r in rows.iterrows()}

# Sadece yetkisi olan islemlerin sekmeleri gorunur
actions = [a for a in ("insert", "update", "delete") if can(table, a)]
names = {"insert": "Add", "update": "Update", "delete": "Delete"}
if not actions:
    st.info("You have read-only access to this table.")
else:
    for action, tab in zip(actions, st.tabs([names[a] for a in actions])):
        with tab:
            if action == "insert":
                values = record_form(f"add_{table}", insert_fields(table), "Add")
                if values:
                    try:
                        run_as_user(*insert_sql(table, values))
                    except Exception as e:
                        show_error(e)
                    else:
                        finish("Record added.")
                continue

            if not labels:
                st.info("There are no records.")
                continue
            record_id = st.selectbox("Record", list(labels), format_func=lambda i: f"{labels[i]}  (#{i})",
                                     key=f"{action}_{table}_select")

            if action == "update":
                current = run_query(f"SELECT * FROM {table} WHERE {info['pk']} = ?", (record_id,)).iloc[0]
                values = record_form(f"edit_{table}_{record_id}", info["fields"], "Save changes",
                                     current.to_dict())
                if values:
                    columns = ", ".join(f"{c} = ?" for c in values)
                    try:
                        run_as_user(f"UPDATE {table} SET {columns} WHERE {info['pk']} = ?",
                                    (*values.values(), record_id))
                    except Exception as e:
                        show_error(e)
                    else:
                        finish("Record updated.")

            if action == "delete":
                if table == "STUDENTS":
                    st.warning("The student's registrations, grades and login account are deleted too. "
                               "A copy is kept in the deleted records tables.")
                sure = st.checkbox("Yes, delete this record", key=f"sure_{table}_{record_id}")
                if st.button("Delete", disabled=not sure, key=f"delete_{table}"):
                    try:
                        run_as_user(*delete_sql(table, record_id))
                    except Exception as e:
                        show_error(e)
                    else:
                        finish("Record deleted and archived.")

if user["role"] == "admin":
    st.divider()
    st.subheader("Deleted Records and Grade History")
    archives = ["DELETED_STUDENTS", "DELETED_ENROLLMENTS", "DELETED_RECORDS", "GRADE_LOG"]
    for archive, tab in zip(archives, st.tabs(archives)):
        with tab:
            st.dataframe(run_query(f"SELECT * FROM {archive} ORDER BY 1 DESC"), hide_index=True)
