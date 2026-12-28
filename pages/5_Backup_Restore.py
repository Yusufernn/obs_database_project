"""Madde 8: veritabanini yedekleme ve geri yukleme."""
from datetime import datetime

import streamlit as st

from db import get_connection, run_query
from modules.ekler.common import clean_error, finish, start_page

user = start_page("Backup & Restore", "💾", admin_only=True)


def execute(cursor, sql, *params):
    """BACKUP/RESTORE birden cok mesaj dondurur; hepsi okunmazsa islem yarida kalir."""
    cursor.execute(sql, *params)
    while cursor.nextset():
        pass


def open_master():
    """BACKUP/RESTORE transaction icinde calismaz, bu yuzden autocommit acilir.
    Geri yuklenen veritabani kullanimda olmasin diye master'a gecilir."""
    connection = get_connection()
    connection.autocommit = True
    connection.execute("USE master")
    return connection


db_name = run_query("SELECT DB_NAME() AS name").iloc[0]["name"]
quoted = "[" + db_name.replace("]", "]]") + "]"
st.write(f"Database: **{db_name}**")

st.subheader("Backup")
if st.button("Backup", type="primary"):
    # Klasor verilmedigi icin SQL Server'in varsayilan yedek klasorune yazilir
    file_name = f"{db_name}_{datetime.now():%Y%m%d_%H%M%S}.bak"
    connection = open_master()
    try:
        with st.spinner("Backing up..."):
            execute(connection.cursor(), f"BACKUP DATABASE {quoted} TO DISK = ? WITH INIT", file_name)
    except Exception as e:
        st.error(clean_error(e))
    else:
        finish(f"Backup created: {file_name}")
    finally:
        connection.close()

st.subheader("Restore")
backups = run_query("""
    SELECT b.backup_finish_date, m.physical_device_name
    FROM msdb.dbo.backupset b
    JOIN msdb.dbo.backupmediafamily m ON m.media_set_id = b.media_set_id
    WHERE b.database_name = DB_NAME() AND b.type = 'D'
    ORDER BY b.backup_finish_date DESC""")
if backups.empty:
    st.info("There is no backup yet.")
    st.stop()

labels = {r["physical_device_name"]: f"{r['backup_finish_date']:%Y-%m-%d %H:%M:%S} - {r['physical_device_name']}"
          for _, r in backups.iterrows()}
path = st.selectbox("Backup file", list(labels), format_func=lambda p: labels[p])
st.warning("Restore replaces the whole database. Everything saved after this backup is lost.")
sure = st.checkbox("I understand, restore this backup")

if st.button("Restore", disabled=not sure):
    connection = open_master()
    cursor = connection.cursor()
    try:
        with st.spinner("Restoring..."):
            # Dosya bozuk ya da silinmisse veritabanina hic dokunmadan hata ver
            execute(cursor, "RESTORE VERIFYONLY FROM DISK = ?", path)
            # Diger baglantilari kapat, geri yukle, sonra herkese ac
            execute(cursor, f"ALTER DATABASE {quoted} SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            try:
                execute(cursor, f"RESTORE DATABASE {quoted} FROM DISK = ? WITH REPLACE", path)
            finally:
                execute(cursor, f"ALTER DATABASE {quoted} SET MULTI_USER")
    except Exception as e:
        st.error(clean_error(e))
    else:
        del st.session_state["user"]      # hesap yedekte farkli olabilir: yeniden giris
        st.success("Database restored. Please sign in again.")
        st.page_link("app.py", label="Go to the sign-in page")
    finally:
        connection.close()
