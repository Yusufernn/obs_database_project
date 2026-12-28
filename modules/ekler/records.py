"""Tablolarin tanimi ve hepsi icin ortak form.
Yeni bir tablo eklemek icin TABLES sozlugune bir satir eklemek yeterlidir."""
import datetime

import pandas as pd
import streamlit as st

from db import run_query

# Yabanci anahtar kutularinin secenekleri: (id, gorunen ad)
FK_OPTIONS = {
    "department_id": "SELECT department_id, department_name FROM DEPARTMENTS ORDER BY department_name",
    "course_id": "SELECT course_id, course_code + ' - ' + course_name FROM COURSES ORDER BY course_code",
    "term_id": "SELECT term_id, CONCAT(academic_year, ' ', semester) FROM TERMS ORDER BY term_id DESC",
    "instructor_id": "SELECT instructor_id, CONCAT(title, ' ', first_name, ' ', last_name) FROM INSTRUCTORS ORDER BY first_name",
    "student_id": "SELECT student_id, CONCAT(student_number, ' - ', first_name, ' ', last_name) FROM STUDENTS ORDER BY student_number",
    "offering_id": "SELECT offering_id, course_code + ' - ' + course_name FROM vw_active_offerings ORDER BY course_code",
}

# Satir filtresi: admin hepsini, ogrenci kendi, hoca kendi derslerinin kayitlarini gorur
OWN_ROWS = "(? = 'admin' OR s.user_id_ = ? OR i.user_id_ = ?)"
ENROLLMENT_JOINS = """
    FROM ENROLLMENTS e
    JOIN STUDENTS s          ON s.student_id = e.student_id
    JOIN COURSE_OFFERINGS co ON co.offering_id = e.offering_id
    JOIN COURSES c           ON c.course_id = co.course_id
    JOIN TERMS t             ON t.term_id = co.term_id
    JOIN INSTRUCTORS i       ON i.instructor_id = co.instructor_id
"""

# pk     : birincil anahtar (listede ilk sutun)
# list   : ekranda gorunen liste (ikinci sutun = "label", secim kutusunda gorunur)
# fields : formdaki alanlar -> tur ("text", "text?" = bos olabilir, "int", "float",
#          "float?", "date", "fk" ya da secenek listesi)
# insert : varsa ekleme icin kullanilacak prosedur ve alanlari
TABLES = {
    "DEPARTMENTS": {
        "pk": "department_id",
        "list": "SELECT department_id, department_name AS label FROM DEPARTMENTS ORDER BY 1",
        "fields": {"department_name": "text"},
    },
    "TERMS": {
        "pk": "term_id",
        "list": "SELECT term_id, CONCAT(academic_year, ' ', semester) AS label, is_active FROM TERMS ORDER BY 1",
        "fields": {"academic_year": "date", "semester": ["Fall", "Spring", "Summer"]},
    },
    "COURSES": {
        "pk": "course_id",
        "list": """SELECT c.course_id, c.course_code + ' - ' + c.course_name AS label,
                          d.department_name, c.credits, c.ects
                   FROM COURSES c JOIN DEPARTMENTS d ON d.department_id = c.department_id
                   ORDER BY c.course_code""",
        "fields": {"department_id": "fk", "course_code": "text", "course_name": "text",
                   "credits": "float", "ects": "int"},
    },
    "COURSE_OFFERINGS": {
        "pk": "offering_id",
        "list": """SELECT co.offering_id,
                          CONCAT(c.course_code, ' (', t.academic_year, ' ', t.semester, ')') AS label,
                          CONCAT(i.title, ' ', i.first_name, ' ', i.last_name) AS instructor, co.capacity
                   FROM COURSE_OFFERINGS co
                   JOIN COURSES c     ON c.course_id = co.course_id
                   JOIN TERMS t       ON t.term_id = co.term_id
                   JOIN INSTRUCTORS i ON i.instructor_id = co.instructor_id
                   ORDER BY co.offering_id""",
        "fields": {"course_id": "fk", "term_id": "fk", "instructor_id": "fk", "capacity": "int"},
    },
    "STUDENTS": {
        "pk": "student_id",
        "list": """SELECT s.student_id, CONCAT(s.student_number, ' - ', s.first_name, ' ', s.last_name) AS label,
                          d.department_name, s.enrollment_year, u.email
                   FROM STUDENTS s
                   JOIN DEPARTMENTS d ON d.department_id = s.department_id
                   JOIN USERS u       ON u.user_id_ = s.user_id_
                   ORDER BY s.student_number""",
        "fields": {"department_id": "fk", "student_number": "int", "first_name": "text",
                   "last_name": "text", "enrollment_year": "int"},
        "insert": ("sp_add_student", {"email": "text", "password_hash": "password", "department_id": "fk",
                                      "student_number": "int", "first_name": "text", "last_name": "text",
                                      "enrollment_year": "int"}),
    },
    "INSTRUCTORS": {
        "pk": "instructor_id",
        "list": """SELECT i.instructor_id, CONCAT(i.title, ' ', i.first_name, ' ', i.last_name) AS label,
                          d.department_name, u.email
                   FROM INSTRUCTORS i
                   JOIN DEPARTMENTS d ON d.department_id = i.department_id
                   JOIN USERS u       ON u.user_id_ = i.user_id_
                   ORDER BY i.instructor_id""",
        "fields": {"department_id": "fk", "title": "text?", "first_name": "text", "last_name": "text"},
        "insert": ("sp_add_instructor", {"email": "text", "password_hash": "password", "department_id": "fk",
                                         "title": "text?", "first_name": "text", "last_name": "text"}),
    },
    "ENROLLMENTS": {
        "pk": "enrollment_id",
        "list": f"""SELECT e.enrollment_id,
                           CONCAT(s.student_number, ' ', s.first_name, ' ', s.last_name, ' - ', c.course_code) AS label,
                           t.academic_year, t.semester, e.status_
                    {ENROLLMENT_JOINS} WHERE {OWN_ROWS} ORDER BY e.enrollment_id""",
        "own_rows": True,
        "fields": {"status_": ["enrolled", "dropped"]},
        # Kontenjan ve AKTS kontrolu atlanmasin diye mevcut prosedur kullanilir
        "insert": ("sp_enroll_course", {"student_id": "fk", "offering_id": "fk"}),
    },
    "GRADES": {
        "pk": "grade_id",
        "list": f"""SELECT g.grade_id,
                           CONCAT(s.student_number, ' ', s.first_name, ' ', s.last_name, ' - ', c.course_code) AS label,
                           g.midterm_score, g.final_score, g.average_score, g.letter_grade, g.pass_status
                    {ENROLLMENT_JOINS} JOIN GRADES g ON g.enrollment_id = e.enrollment_id
                    WHERE {OWN_ROWS} ORDER BY g.grade_id""",
        "own_rows": True,
        "fields": {"midterm_score": "float?", "final_score": "float?"},
        "insert_fields": {"enrollment_id": "fk", "midterm_score": "float?", "final_score": "float?"},
    },
}


def _user_params():
    user = st.session_state["user"]
    return (user["role"], user["user_id"], user["user_id"])


def list_rows(table):
    info = TABLES[table]
    return run_query(info["list"], _user_params() if info.get("own_rows") else None)


def _options(column):
    if column == "enrollment_id":        # notu olmayan, kullanicinin gorebilecegi kayitlar
        df = run_query(f"""SELECT e.enrollment_id,
                                  CONCAT(s.student_number, ' ', s.first_name, ' ', s.last_name, ' - ', c.course_code)
                           {ENROLLMENT_JOINS}
                           LEFT JOIN GRADES g ON g.enrollment_id = e.enrollment_id
                           WHERE g.grade_id IS NULL AND e.status_ = 'enrolled' AND {OWN_ROWS}
                           ORDER BY s.student_number""", _user_params())
    elif column == "student_id" and st.session_state["user"]["role"] == "student":
        df = run_query("SELECT student_id, CONCAT(first_name, ' ', last_name) FROM STUDENTS WHERE user_id_ = ?",
                       (st.session_state["user"]["user_id"],))
    else:
        df = run_query(FK_OPTIONS[column])
    return {int(row.iloc[0]): str(row.iloc[1]) for _, row in df.iterrows()}


def _input(column, kind, value, key):
    """Alan turune gore uygun giris kutusunu cizer."""
    label = column.strip("_").replace("_hash", "").replace("_id", "").replace("_", " ").title()
    if value is not None and not isinstance(value, (list, dict)) and pd.isna(value):
        value = None
    if kind == "fk" or isinstance(kind, list):
        options = _options(column) if kind == "fk" else {v: v for v in kind}
        keys = list(options)
        return st.selectbox(label, keys, index=keys.index(value) if value in keys else 0,
                            format_func=lambda k: options[k], key=key)
    if kind == "date":
        return st.date_input(label, value or datetime.date.today(), key=key)
    if kind == "int":
        return st.number_input(label, min_value=1, step=1, key=key,
                               value=None if value is None else int(value))
    if kind.startswith("float"):
        return st.number_input(label, min_value=0.0, max_value=100.0, step=0.5, key=key,
                               value=None if value is None else float(value))
    return st.text_input(label, value or "", key=key, type="password" if kind == "password" else "default")


def record_form(form_key, fields, button, current=None):
    """Formu gosterir. Kaydedilince {alan: deger}, aksi halde None dondurur."""
    current = current or {}
    values = {}
    with st.form(form_key):
        for column, kind in fields.items():
            values[column] = _input(column, kind, current.get(column), f"{form_key}_{column}")
        submitted = st.form_submit_button(button, type="primary")
    if not submitted:
        return None

    for column, kind in fields.items():
        if isinstance(values[column], str):
            values[column] = values[column].strip() or None
        if values[column] is None and not (isinstance(kind, str) and kind.endswith("?")):
            st.warning("Please fill in all required fields.")
            return None
    return values


def insert_sql(table, values):
    """Ekleme komutunu hazirlar. Tablo/sutun adlari TABLES'tan gelir, degerler parametredir."""
    marks = ", ".join("?" * len(values))
    if "insert" in TABLES[table]:
        return f"EXEC {TABLES[table]['insert'][0]} {marks}", tuple(values.values())
    return f"INSERT INTO {table} ({', '.join(values)}) VALUES ({marks})", tuple(values.values())


def insert_fields(table):
    info = TABLES[table]
    if "insert" in info:
        return info["insert"][1]
    return info.get("insert_fields", info["fields"])


def delete_sql(table, record_id):
    if table == "STUDENTS":
        return "EXEC sp_delete_student ?", (record_id,)
    if table == "ENROLLMENTS":
        return "EXEC sp_delete_enrollment ?", (record_id,)
    return "EXEC sp_delete_record ?, ?", (table, record_id)
