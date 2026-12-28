"""Yeni sayfalarin ortak yardimcilari: giris, yetki, calistirma, Excel."""
import io

import pandas as pd
import streamlit as st

from db import get_connection, run_query
from modules.ders_kayit.page import clean_error


def start_page(title, icon, admin_only=False):
    """Sayfa basligi + giris kontrolu. Giris yapan kullaniciyi dondurur."""
    st.set_page_config(page_title=f"SIS - {title}", page_icon=icon, layout="wide")
    st.header(title)
    user = st.session_state.get("user")
    if not user:
        st.warning("Please sign in first.")
        st.page_link("app.py", label="Go to the sign-in page")
        st.stop()
    if admin_only and user["role"] != "admin":
        st.error("Only administrators can use this page.")
        st.stop()
    st.sidebar.caption(f"Signed in as **{user['full_name']}** ({user['role']})")
    if "ek_message" in st.session_state:
        st.success(st.session_state.pop("ek_message"))
    return user


def finish(message):
    """Basari mesajini sakla ve sayfayi yenile."""
    st.session_state["ek_message"] = message
    st.rerun()


def can(table, action):
    """Giris yapan kullanicinin yetkisi var mi? (karar veritabaninda verilir)"""
    user_id = st.session_state["user"]["user_id"]
    df = run_query("SELECT dbo.fn_has_permission(?, ?, ?) AS ok", (user_id, table, action))
    return bool(df.iloc[0]["ok"])


def run_as_user(sql, params=()):
    """INSERT/UPDATE/EXEC. Trigger'lar islemi kimin yaptigini bilsin diye
    kullanici id'si ayni baglantida SESSION_CONTEXT'e yazilir."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("EXEC sp_set_session_context @key = N'user_id', @value = ?",
                       (st.session_state["user"]["user_id"],))
        cursor.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def show_error(e):
    text = str(e)
    if "REFERENCE constraint" in text:
        st.error("This record is used by other records. Delete those first.")
    elif "UNIQUE" in text or "duplicate key" in text:
        st.error("A record with the same unique value already exists.")
    else:
        st.error(clean_error(e))


def to_excel(df):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Report")
        for column in writer.sheets["Report"].columns:      # sutun genislikleri
            width = max(len(str(c.value if c.value is not None else "")) for c in column)
            writer.sheets["Report"].column_dimensions[column[0].column_letter].width = width + 3
    return buffer.getvalue()


def excel_button(df, name):
    st.download_button("Save as Excel (.xlsx)", to_excel(df), f"{name}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key=f"xlsx_{name}")
