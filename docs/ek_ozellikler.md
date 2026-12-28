# Ek Özellikler, ER Diyagramı ve Veritabanı Şeması

## Kurulum
1. README'deki 6 SQL dosyasını sırayla çalıştırın (veritabanı zaten kuruluysa atlayın).
2. SSMS'te proje veritabanı seçiliyken `database/ek_ozellikler.sql` dosyasını çalıştırın.
3. `python -m pip install -r requirements_ek.txt`
4. `python -m streamlit run app.py` — yeni sayfalar sol menüde kendiliğinden görünür.

Admin girişi: `Admin` / `hash_test`

## Proje maddesi → nerede?
| Madde | Karşılığı |
|---|---|
| 1-2 | Bu dosyadaki ER diyagramı ve şema |
| 4a | `schema.sql` tabloları + `ek_ozellikler.sql` bölüm 1 ve 2 (4 indeks) |
| 4b | `TR_Grades_Calculate`, `TR_Grades_Log`, `TR_Grades_Permission`, `TR_Enrollments_Permission` (FOR/AFTER), `TR_Students_InsteadOfDelete` (INSTEAD OF) |
| 4c | `sp_search_students`, `sp_search_courses`, `sp_report_department_students`, `sp_report_top_students`, `sp_report_failed_students` → Search Reports sayfası |
| 4d | Search Reports sayfasında "Save as Excel (.xlsx)" |
| 5 | `USER_PERMISSIONS`, `fn_has_permission`, `sp_set_permission` → Users Permissions ve Data Management sayfaları |
| 6 | `sp_delete_student`, `sp_delete_enrollment`, `sp_delete_record` → `DELETED_STUDENTS`, `DELETED_ENROLLMENTS`, `DELETED_RECORDS` |
| 7 | Import Export sayfası (örnek dosya: `docs/ornek_ogrenciler.csv`) |
| 8 | Backup Restore sayfası |

## ER Diyagramı
```mermaid
erDiagram
    DEPARTMENTS ||--o{ COURSES : offers
    DEPARTMENTS ||--o{ INSTRUCTORS : employs
    DEPARTMENTS ||--o{ STUDENTS : has
    USERS ||--o| INSTRUCTORS : account_of
    USERS ||--o| STUDENTS : account_of
    USERS ||--o{ USER_PERMISSIONS : has
    COURSES ||--o{ COURSE_OFFERINGS : opened_as
    TERMS ||--o{ COURSE_OFFERINGS : includes
    INSTRUCTORS ||--o{ COURSE_OFFERINGS : teaches
    STUDENTS ||--o{ ENROLLMENTS : registers
    COURSE_OFFERINGS ||--o{ ENROLLMENTS : contains
    ENROLLMENTS ||--o| GRADES : receives

    USERS {
        int user_id_ PK
        varchar email UK
        varchar password_hash
        varchar role_
    }
    USER_PERMISSIONS {
        int permission_id PK
        int user_id_ FK
        varchar table_name
        bit can_read
        bit can_insert
        bit can_update
        bit can_delete
    }
    DEPARTMENTS {
        int department_id PK
        varchar department_name UK
    }
    COURSES {
        int course_id PK
        int department_id FK
        varchar course_code UK
        varchar course_name
        decimal credits
        int ects
    }
    TERMS {
        int term_id PK
        date academic_year
        varchar semester
        bit is_active
    }
    INSTRUCTORS {
        int instructor_id PK
        int user_id_ FK
        int department_id FK
        varchar title
        varchar first_name
        varchar last_name
    }
    STUDENTS {
        int student_id PK
        int user_id_ FK
        int department_id FK
        int student_number UK
        varchar first_name
        varchar last_name
        int enrollment_year
    }
    COURSE_OFFERINGS {
        int offering_id PK
        int course_id FK
        int term_id FK
        int instructor_id FK
        int capacity
    }
    ENROLLMENTS {
        int enrollment_id PK
        int student_id FK
        int offering_id FK
        datetime2 enrolled_at
        varchar status_
    }
    GRADES {
        int grade_id PK
        int enrollment_id FK
        decimal midterm_score
        decimal final_score
        decimal average_score
        varchar letter_grade
        varchar pass_status
    }
```

Arşiv ve geçmiş tablolarında (`DELETED_STUDENTS`, `DELETED_ENROLLMENTS`, `DELETED_RECORDS`, `GRADE_LOG`)
bilerek yabancı anahtar yoktur: gösterdikleri asıl kayıt silinmiş olabilir.

## Veritabanı Şeması
**Kalın** = birincil anahtar, *italik* = yabancı anahtar

- USERS (**user_id_**, email, password_hash, role_)
- USER_PERMISSIONS (**permission_id**, *user_id_* → USERS, table_name, can_read, can_insert, can_update, can_delete)
- DEPARTMENTS (**department_id**, department_name)
- COURSES (**course_id**, *department_id* → DEPARTMENTS, course_code, course_name, credits, ects)
- TERMS (**term_id**, academic_year, semester, is_active)
- INSTRUCTORS (**instructor_id**, *user_id_* → USERS, *department_id* → DEPARTMENTS, title, first_name, last_name)
- STUDENTS (**student_id**, *user_id_* → USERS, *department_id* → DEPARTMENTS, student_number, first_name, last_name, enrollment_year)
- COURSE_OFFERINGS (**offering_id**, *course_id* → COURSES, *term_id* → TERMS, *instructor_id* → INSTRUCTORS, capacity)
- ENROLLMENTS (**enrollment_id**, *student_id* → STUDENTS, *offering_id* → COURSE_OFFERINGS, enrolled_at, status_)
- GRADES (**grade_id**, *enrollment_id* → ENROLLMENTS, midterm_score, final_score, average_score, letter_grade, pass_status)
- DELETED_STUDENTS (**deleted_id**, student_id, student_number, first_name, last_name, email, department_name, enrollment_year, deleted_by, deleted_at)
- DELETED_ENROLLMENTS (**deleted_id**, enrollment_id, student_id, offering_id, status_, midterm_score, final_score, letter_grade, deleted_by, deleted_at)
- DELETED_RECORDS (**deleted_id**, table_name, record_id, record_data, deleted_by, deleted_at)
- GRADE_LOG (**log_id**, enrollment_id, old_midterm, new_midterm, old_final, new_final, changed_at)
