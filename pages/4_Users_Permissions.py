"""Madde 5: admin'in kullanici tanimlamasi ve yetkilendirmesi."""
import pandas as pd
import streamlit as st

from db import run_query
from modules.ekler.common import finish, run_as_user, show_error, start_page
from modules.ekler.records import TABLES, insert_fields, insert_sql, record_form

user = start_page("Users & Permissions", "🔐", admin_only=True)

users = run_query("""
    SELECT u.user_id_, u.email, u.role_,
           COALESCE(s.first_name + ' ' + s.last_name, i.first_name + ' ' + i.last_name) AS full_name,
           s.student_id, i.instructor_id
    FROM USERS u
    LEFT JOIN STUDENTS s    ON s.user_id_ = u.user_id_
    LEFT JOIN INSTRUCTORS i ON i.user_id_ = u.user_id_
    ORDER BY u.user_id_""")
st.dataframe(users[["user_id_", "email", "role_", "full_name"]], hide_index=True)
emails = {int(r["user_id_"]): f"{r['email']} ({r['role_']})" for _, r in users.iterrows()}

add_tab, permission_tab, edit_tab = st.tabs(["Add User", "Permissions", "Edit / Delete User"])

with add_tab:
    role = st.selectbox("Role", ["student", "instructor", "admin"])
    if role == "admin":
        fields = {"email": "text", "password_hash": "password"}
    else:
        table = {"student": "STUDENTS", "instructor": "INSTRUCTORS"}[role]
        fields = insert_fields(table)
    values = record_form(f"new_{role}", fields, "Create user")
    if values:
        try:
            if role == "admin":
                run_as_user("INSERT INTO USERS (email, password_hash, role_) VALUES (?, ?, 'admin')",
                            tuple(values.values()))
            else:
                run_as_user(*insert_sql(table, values))
        except Exception as e:
            show_error(e)
        else:
            finish(f"User {values['email']} created.")

with permission_tab:
    others = [int(r["user_id_"]) for _, r in users.iterrows() if r["role_"] != "admin"]
    st.caption("Administrators always have full access, so they are not listed here.")
    if others:
        target = st.selectbox("User", others, format_func=lambda i: emails[i], key="permission_user")
        actions = ["read", "insert", "update", "delete"]
        columns = ", ".join(f"dbo.fn_has_permission(?, t.name, '{a}') AS can_{a}" for a in actions)
        names = ", ".join(f"('{t}')" for t in TABLES)
        current = run_query(f"SELECT t.name AS table_name, {columns} FROM (VALUES {names}) AS t(name)",
                            (target,) * 4)
        edited = st.data_editor(current, hide_index=True, disabled=["table_name"], key=f"grid_{target}")
        if st.button("Save permissions", type="primary"):
            try:
                # Sadece degisen satirlar kaydedilir
                for (_, new), (_, old) in zip(edited.iterrows(), current.iterrows()):
                    if not new.equals(old):
                        run_as_user("EXEC sp_set_permission ?, ?, ?, ?, ?, ?",
                                    (target, new["table_name"], *(bool(new[f"can_{a}"]) for a in actions)))
            except Exception as e:
                show_error(e)
            else:
                finish(f"Permissions of {emails[target]} saved.")

with edit_tab:
    target = st.selectbox("User", list(emails), format_func=lambda i: emails[i], key="edit_user")
    row = users[users["user_id_"] == target].iloc[0]
    values = record_form(f"account_{target}", {"email": "text", "password_hash": "password"},
                         "Save account", {"email": row["email"]})
    if values:
        try:
            run_as_user("UPDATE USERS SET email = ?, password_hash = ? WHERE user_id_ = ?",
                        (*values.values(), target))
        except Exception as e:
            show_error(e)
        else:
            finish("Account updated.")

    if target == user["user_id"]:
        st.info("You cannot delete your own account.")
    else:
        sure = st.checkbox("Yes, delete this user and the linked profile", key=f"sure_user_{target}")
        if st.button("Delete user", disabled=not sure):
            try:
                if pd.notna(row["student_id"]):
                    run_as_user("EXEC sp_delete_student ?", (int(row["student_id"]),))
                elif pd.notna(row["instructor_id"]):
                    run_as_user("EXEC sp_delete_record 'INSTRUCTORS', ?", (int(row["instructor_id"]),))
                else:
                    run_as_user("EXEC sp_delete_record 'USERS', ?", (target,))
            except Exception as e:
                show_error(e)
            else:
                finish("User deleted and archived.")
