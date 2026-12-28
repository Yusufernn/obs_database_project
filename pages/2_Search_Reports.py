"""Madde 4c ve 4d: 5 rapor (hepsi stored procedure) + Excel olarak kaydetme."""
import streamlit as st

from db import run_query
from modules.ekler.common import can, excel_button, start_page

user = start_page("Search & Reports", "🔎")


def choose(label, sql):
    df = run_query(sql)
    options = {int(r.iloc[0]): str(r.iloc[1]) for _, r in df.iterrows()}
    return st.selectbox(label, list(options), format_func=lambda k: options[k])


reports = []
if can("COURSES", "read"):
    reports.append("Course search (code / name)")
if can("STUDENTS", "read"):
    reports += ["Student search (first name / last name)", "Students by department"]
    if user["role"] != "student":      # not iceren raporlar ogrenciye kapali
        reports += ["CGPA ranking", "Failed students by term"]
if not reports:
    st.info("You do not have permission to view any report.")
    st.stop()

report = st.selectbox("Report", reports)

if report.startswith("Student search"):
    c1, c2 = st.columns(2)
    first = c1.text_input("First name contains")
    last = c2.text_input("Last name contains")
    st.caption("Fill in one box, or both to search by first AND last name.")
    df, name = run_query("EXEC sp_search_students ?, ?", (first.strip(), last.strip())), "student_search"

elif report.startswith("Course search"):
    c1, c2 = st.columns(2)
    code = c1.text_input("Course code contains")
    title = c2.text_input("Course name contains")
    df, name = run_query("EXEC sp_search_courses ?, ?", (code.strip(), title.strip())), "course_search"

elif report == "Students by department":
    department = choose("Department", "SELECT department_id, department_name FROM DEPARTMENTS ORDER BY 2")
    df, name = run_query("EXEC sp_report_department_students ?", (department,)), "department_students"

elif report == "CGPA ranking":
    count = st.number_input("Number of students", 1, 100, 10)
    df, name = run_query("EXEC sp_report_top_students ?", (int(count),)), "cgpa_ranking"

else:
    term = choose("Term", "SELECT term_id, CONCAT(academic_year, ' ', semester) FROM TERMS ORDER BY 1")
    df, name = run_query("EXEC sp_report_failed_students ?", (term,)), "failed_students"

if df.empty:
    st.info("No records found.")
else:
    df = df.rename(columns=lambda c: c.replace("_", " ").title())
    st.caption(f"{len(df)} record(s)")
    st.dataframe(df, hide_index=True)
    excel_button(df, name)
