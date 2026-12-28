-- ============================================================
-- EK OZELLIKLER (proje dokumanindaki eksik maddeler)
-- Mevcut nesneleri DEGISTIRMEZ, sadece yenilerini ekler.
-- EN SON calistirin: schema -> trigger -> ders_kayit -> transkript
--                    -> istatistik -> seed_data -> BU DOSYA
-- Tekrar calistirilabilir, var olan veriyi silmez.
-- ============================================================
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

-- ============================================================
-- 1. TABLOLAR
-- ============================================================

-- Kullanici yetkileri (madde 5). Her kullanici + tablo icin bir satir.
IF OBJECT_ID('dbo.USER_PERMISSIONS') IS NULL
CREATE TABLE dbo.USER_PERMISSIONS (
    permission_id INT IDENTITY(1,1) PRIMARY KEY,
    user_id_   INT NOT NULL,
    table_name VARCHAR(30) NOT NULL,
    can_read   BIT NOT NULL DEFAULT 0,
    can_insert BIT NOT NULL DEFAULT 0,
    can_update BIT NOT NULL DEFAULT 0,
    can_delete BIT NOT NULL DEFAULT 0,

    CONSTRAINT UQ_UserPermissions UNIQUE (user_id_, table_name),
    CONSTRAINT FK_UserPermissions_Users
        FOREIGN KEY (user_id_) REFERENCES dbo.USERS(user_id_) ON DELETE CASCADE,
    CONSTRAINT CK_UserPermissions_Table
        CHECK (table_name IN ('DEPARTMENTS', 'TERMS', 'COURSES', 'COURSE_OFFERINGS',
                              'STUDENTS', 'INSTRUCTORS', 'ENROLLMENTS', 'GRADES'))
);
GO

-- Silinen ogrenciler (madde 6)
IF OBJECT_ID('dbo.DELETED_STUDENTS') IS NULL
CREATE TABLE dbo.DELETED_STUDENTS (
    deleted_id      INT IDENTITY(1,1) PRIMARY KEY,
    student_id      INT NOT NULL,
    student_number  INT NOT NULL,
    first_name      VARCHAR(50) NOT NULL,
    last_name       VARCHAR(50) NOT NULL,
    email           VARCHAR(100) NULL,
    department_name VARCHAR(100) NULL,
    enrollment_year INT NOT NULL,
    deleted_by      INT NULL,                              -- silen kullanici (user_id_)
    deleted_at      DATETIME2 NOT NULL DEFAULT GETDATE()
);
GO

-- Silinen ders kayitlari, varsa notlariyla birlikte (madde 6)
IF OBJECT_ID('dbo.DELETED_ENROLLMENTS') IS NULL
CREATE TABLE dbo.DELETED_ENROLLMENTS (
    deleted_id    INT IDENTITY(1,1) PRIMARY KEY,
    enrollment_id INT NOT NULL,
    student_id    INT NOT NULL,
    offering_id   INT NOT NULL,
    status_       VARCHAR(20) NOT NULL,
    midterm_score DECIMAL(5,2) NULL,
    final_score   DECIMAL(5,2) NULL,
    letter_grade  VARCHAR(2) NULL,
    deleted_by    INT NULL,
    deleted_at    DATETIME2 NOT NULL DEFAULT GETDATE()
);
GO

-- Diger tablolardan silinen kayitlar: satirin tamami JSON olarak saklanir (madde 6)
IF OBJECT_ID('dbo.DELETED_RECORDS') IS NULL
CREATE TABLE dbo.DELETED_RECORDS (
    deleted_id  INT IDENTITY(1,1) PRIMARY KEY,
    table_name  VARCHAR(30) NOT NULL,
    record_id   INT NOT NULL,
    record_data NVARCHAR(MAX) NULL,
    deleted_by  INT NULL,
    deleted_at  DATETIME2 NOT NULL DEFAULT GETDATE()
);
GO

-- Not degisiklik gecmisi (TR_Grades_Log yazar)
IF OBJECT_ID('dbo.GRADE_LOG') IS NULL
CREATE TABLE dbo.GRADE_LOG (
    log_id        INT IDENTITY(1,1) PRIMARY KEY,
    enrollment_id INT NOT NULL,
    old_midterm   DECIMAL(5,2) NULL,
    new_midterm   DECIMAL(5,2) NULL,
    old_final     DECIMAL(5,2) NULL,
    new_final     DECIMAL(5,2) NULL,
    changed_at    DATETIME2 NOT NULL DEFAULT GETDATE()
);
GO

-- ============================================================
-- 2. INDEKSLER (madde 4a) - sik aranan / JOIN yapilan sutunlar
-- ============================================================
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Students_Name')
    CREATE INDEX IX_Students_Name ON dbo.STUDENTS (last_name, first_name);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Enrollments_Offering')
    CREATE INDEX IX_Enrollments_Offering ON dbo.ENROLLMENTS (offering_id, status_);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_CourseOfferings_Term')
    CREATE INDEX IX_CourseOfferings_Term ON dbo.COURSE_OFFERINGS (term_id, course_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Courses_Name')
    CREATE INDEX IX_Courses_Name ON dbo.COURSES (course_name);
GO

-- ============================================================
-- 3. YETKI FONKSIYONU (madde 5)
--    1) admin ise her zaman 1
--    2) admin bu kullaniciya ozel yetki tanimladiysa o gecerli
--    3) tanimlamadiysa rolun varsayilan yetkisi
-- ============================================================
CREATE OR ALTER FUNCTION dbo.fn_has_permission
(
    @user_id    INT,
    @table_name VARCHAR(30),
    @action     VARCHAR(10)      -- 'read', 'insert', 'update', 'delete'
)
RETURNS BIT
AS
BEGIN
    DECLARE @role VARCHAR(50) = (SELECT role_ FROM dbo.USERS WHERE user_id_ = @user_id);
    DECLARE @result BIT;

    IF @role = 'admin' RETURN 1;

    SELECT @result = CASE @action
                         WHEN 'read'   THEN can_read
                         WHEN 'insert' THEN can_insert
                         WHEN 'update' THEN can_update
                         WHEN 'delete' THEN can_delete
                     END
    FROM dbo.USER_PERMISSIONS
    WHERE user_id_ = @user_id AND table_name = @table_name;

    IF @result IS NOT NULL RETURN @result;

    -- Rol varsayilanlari
    IF @action = 'read' AND @role IN ('student', 'instructor')
       AND @table_name IN ('DEPARTMENTS', 'TERMS', 'COURSES', 'COURSE_OFFERINGS', 'ENROLLMENTS', 'GRADES')
        RETURN 1;
    IF @role = 'student' AND @table_name = 'ENROLLMENTS' AND @action IN ('insert', 'delete')
        RETURN 1;      -- ders ekleme / birakma
    IF @role = 'instructor' AND @table_name = 'GRADES' AND @action IN ('insert', 'update')
        RETURN 1;      -- not girisi

    RETURN 0;
END;
GO

-- Yetki kaydet: satir varsa guncelle, yoksa ekle
CREATE OR ALTER PROCEDURE dbo.sp_set_permission
    @user_id INT, @table_name VARCHAR(30),
    @can_read BIT, @can_insert BIT, @can_update BIT, @can_delete BIT
AS
BEGIN
    SET NOCOUNT ON;

    UPDATE dbo.USER_PERMISSIONS
    SET can_read = @can_read, can_insert = @can_insert,
        can_update = @can_update, can_delete = @can_delete
    WHERE user_id_ = @user_id AND table_name = @table_name;

    IF @@ROWCOUNT = 0
        INSERT INTO dbo.USER_PERMISSIONS
            (user_id_, table_name, can_read, can_insert, can_update, can_delete)
        VALUES (@user_id, @table_name, @can_read, @can_insert, @can_update, @can_delete);
END;
GO

-- ============================================================
-- 4. TRIGGER'LAR (madde 4b)
--    SESSION_CONTEXT('user_id'): yeni sayfalar islemi yapan kullaniciyi
--    buraya yazar. Bos ise islem kendi sayfasindan geliyordur.
-- ============================================================

-- INSTEAD OF DELETE: ogrenciyi silmeden once arsivle, sonra FK sirasiyla sil
CREATE OR ALTER TRIGGER dbo.TR_Students_InsteadOfDelete
ON dbo.STUDENTS
INSTEAD OF DELETE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @actor INT = TRY_CAST(SESSION_CONTEXT(N'user_id') AS INT);

    INSERT INTO dbo.DELETED_STUDENTS
        (student_id, student_number, first_name, last_name, email,
         department_name, enrollment_year, deleted_by)
    SELECT d.student_id, d.student_number, d.first_name, d.last_name, u.email,
           dep.department_name, d.enrollment_year, @actor
    FROM deleted d
    JOIN dbo.USERS u         ON u.user_id_ = d.user_id_
    JOIN dbo.DEPARTMENTS dep ON dep.department_id = d.department_id;

    INSERT INTO dbo.DELETED_ENROLLMENTS
        (enrollment_id, student_id, offering_id, status_,
         midterm_score, final_score, letter_grade, deleted_by)
    SELECT e.enrollment_id, e.student_id, e.offering_id, e.status_,
           g.midterm_score, g.final_score, g.letter_grade, @actor
    FROM dbo.ENROLLMENTS e
    JOIN deleted d          ON d.student_id = e.student_id
    LEFT JOIN dbo.GRADES g  ON g.enrollment_id = e.enrollment_id;

    -- Once bagli (cocuk) tablolar, en son ogrenci ve hesabi
    DELETE g FROM dbo.GRADES g
        JOIN dbo.ENROLLMENTS e ON e.enrollment_id = g.enrollment_id
        JOIN deleted d         ON d.student_id = e.student_id;
    DELETE e FROM dbo.ENROLLMENTS e JOIN deleted d ON d.student_id = e.student_id;
    DELETE s FROM dbo.STUDENTS s    JOIN deleted d ON d.student_id = s.student_id;
    DELETE u FROM dbo.USERS u       JOIN deleted d ON d.user_id_ = u.user_id_;
END;
GO

-- FOR UPDATE: vize/final degisince eski ve yeni notu kaydet
CREATE OR ALTER TRIGGER dbo.TR_Grades_Log
ON dbo.GRADES
FOR UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.GRADE_LOG (enrollment_id, old_midterm, new_midterm, old_final, new_final)
    SELECT i.enrollment_id, d.midterm_score, i.midterm_score, d.final_score, i.final_score
    FROM inserted i
    JOIN deleted d ON d.grade_id = i.grade_id
    WHERE ISNULL(i.midterm_score, -1) <> ISNULL(d.midterm_score, -1)
       OR ISNULL(i.final_score, -1)   <> ISNULL(d.final_score, -1);
END;
GO

-- FOR INSERT, UPDATE: not girme / guncelleme yetkisi kontrolu
CREATE OR ALTER TRIGGER dbo.TR_Grades_Permission
ON dbo.GRADES
FOR INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @actor INT = TRY_CAST(SESSION_CONTEXT(N'user_id') AS INT);

    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN dbo.ENROLLMENTS e       ON e.enrollment_id = i.enrollment_id
        JOIN dbo.COURSE_OFFERINGS co ON co.offering_id = e.offering_id
        JOIN dbo.INSTRUCTORS ins     ON ins.instructor_id = co.instructor_id
        LEFT JOIN deleted d          ON d.grade_id = i.grade_id
        -- Yeni kayit ya da vize/finali degisen kayit (ortalama hesabini atla)
        WHERE (d.grade_id IS NULL
               OR ISNULL(i.midterm_score, -1) <> ISNULL(d.midterm_score, -1)
               OR ISNULL(i.final_score, -1)   <> ISNULL(d.final_score, -1))
          AND dbo.fn_has_permission(ISNULL(@actor, ins.user_id_), 'GRADES',
                  CASE WHEN d.grade_id IS NULL THEN 'insert' ELSE 'update' END) = 0
    )
        THROW 50010, 'You do not have permission to save grades.', 1;
END;
GO

-- FOR INSERT, UPDATE: ders ekleme / birakma yetkisi kontrolu
CREATE OR ALTER TRIGGER dbo.TR_Enrollments_Permission
ON dbo.ENROLLMENTS
FOR INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @actor INT = TRY_CAST(SESSION_CONTEXT(N'user_id') AS INT);

    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN dbo.STUDENTS s ON s.student_id = i.student_id
        LEFT JOIN deleted d ON d.enrollment_id = i.enrollment_id
        WHERE (d.enrollment_id IS NULL OR d.status_ <> i.status_)
          -- 'dropped' = birakma (delete yetkisi), 'enrolled' = ekleme (insert yetkisi)
          AND dbo.fn_has_permission(ISNULL(@actor, s.user_id_), 'ENROLLMENTS',
                  CASE WHEN i.status_ = 'dropped' THEN 'delete' ELSE 'insert' END) = 0
          -- Var olan satirda 'update' yetkisi de yeterlidir
          AND (d.enrollment_id IS NULL
               OR dbo.fn_has_permission(ISNULL(@actor, s.user_id_), 'ENROLLMENTS', 'update') = 0)
    )
        THROW 50011, 'You do not have permission to change course registrations.', 1;
END;
GO

-- ============================================================
-- 5. SILME PROSEDURLERI (madde 6)
-- ============================================================

-- Ogrenci sil: arsivleme ve bagli kayitlari TR_Students_InsteadOfDelete yapar
CREATE OR ALTER PROCEDURE dbo.sp_delete_student
    @student_id INT
AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.STUDENTS WHERE student_id = @student_id)
        THROW 50020, 'Student not found.', 1;

    DELETE FROM dbo.STUDENTS WHERE student_id = @student_id;
END;
GO

-- Ders kaydi sil (varsa notuyla birlikte arsivle)
CREATE OR ALTER PROCEDURE dbo.sp_delete_enrollment
    @enrollment_id INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @actor INT = TRY_CAST(SESSION_CONTEXT(N'user_id') AS INT);

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Notu olan kaydi sadece admin silebilir
        IF EXISTS (SELECT 1 FROM dbo.GRADES WHERE enrollment_id = @enrollment_id)
           AND EXISTS (SELECT 1 FROM dbo.USERS WHERE user_id_ = @actor AND role_ <> 'admin')
            THROW 50021, 'This registration has grades. Only an admin can delete it.', 1;

        INSERT INTO dbo.DELETED_ENROLLMENTS
            (enrollment_id, student_id, offering_id, status_,
             midterm_score, final_score, letter_grade, deleted_by)
        SELECT e.enrollment_id, e.student_id, e.offering_id, e.status_,
               g.midterm_score, g.final_score, g.letter_grade, @actor
        FROM dbo.ENROLLMENTS e
        LEFT JOIN dbo.GRADES g ON g.enrollment_id = e.enrollment_id
        WHERE e.enrollment_id = @enrollment_id;

        DELETE FROM dbo.GRADES      WHERE enrollment_id = @enrollment_id;
        DELETE FROM dbo.ENROLLMENTS WHERE enrollment_id = @enrollment_id;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- Diger tablolar icin ortak silme: satiri JSON olarak arsivle, sonra sil.
-- Kayit baska tabloda kullaniliyorsa FK hatasi verir ve hicbir sey silinmez.
CREATE OR ALTER PROCEDURE dbo.sp_delete_record
    @table_name VARCHAR(30),
    @id         INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @actor INT = TRY_CAST(SESSION_CONTEXT(N'user_id') AS INT);

    -- Sadece listedeki tablolar kabul edilir (SQL injection onlemi)
    DECLARE @pk SYSNAME = CASE @table_name
        WHEN 'DEPARTMENTS'      THEN 'department_id'
        WHEN 'TERMS'            THEN 'term_id'
        WHEN 'COURSES'          THEN 'course_id'
        WHEN 'COURSE_OFFERINGS' THEN 'offering_id'
        WHEN 'INSTRUCTORS'      THEN 'instructor_id'
        WHEN 'GRADES'           THEN 'grade_id'
        WHEN 'USERS'            THEN 'user_id_'
    END;
    IF @pk IS NULL
        THROW 50022, 'Records of this table cannot be deleted with this procedure.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Hoca silinirse giris hesabi da silinecek
        DECLARE @user_id INT;
        IF @table_name = 'INSTRUCTORS'
            SELECT @user_id = user_id_ FROM dbo.INSTRUCTORS WHERE instructor_id = @id;

        -- JSON_MODIFY(..., NULL): sifre arsive yazilmaz
        DECLARE @sql NVARCHAR(MAX) = N'
            INSERT INTO dbo.DELETED_RECORDS (table_name, record_id, record_data, deleted_by)
            SELECT @t, @id,
                   JSON_MODIFY((SELECT * FROM dbo.' + QUOTENAME(@table_name) + N'
                                WHERE ' + QUOTENAME(@pk) + N' = @id
                                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER), ''$.password_hash'', NULL),
                   @actor
            WHERE EXISTS (SELECT 1 FROM dbo.' + QUOTENAME(@table_name) + N'
                          WHERE ' + QUOTENAME(@pk) + N' = @id);
            DELETE FROM dbo.' + QUOTENAME(@table_name) + N' WHERE ' + QUOTENAME(@pk) + N' = @id;';
        EXEC sp_executesql @sql, N'@t VARCHAR(30), @id INT, @actor INT', @table_name, @id, @actor;

        IF @user_id IS NOT NULL
            DELETE FROM dbo.USERS WHERE user_id_ = @user_id;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- ============================================================
-- 6. RAPOR PROSEDURLERI (madde 4c)
-- ============================================================

-- Rapor 1: Ada, soyada ya da ada VE soyada gore ogrenci arama
CREATE OR ALTER PROCEDURE dbo.sp_search_students
    @first_name NVARCHAR(50) = N'',
    @last_name  NVARCHAR(50) = N''
AS
BEGIN
    SET NOCOUNT ON;
    SELECT s.student_number, s.first_name, s.last_name,
           d.department_name, s.enrollment_year, u.email
    FROM dbo.STUDENTS s
    JOIN dbo.DEPARTMENTS d ON d.department_id = s.department_id
    JOIN dbo.USERS u       ON u.user_id_ = s.user_id_
    WHERE s.first_name LIKE N'%' + @first_name + N'%'     -- bos kutu = hepsi
      AND s.last_name  LIKE N'%' + @last_name  + N'%'
    ORDER BY s.last_name, s.first_name;
END;
GO

-- Rapor 2: Ders koduna ve/veya ders adina gore arama
CREATE OR ALTER PROCEDURE dbo.sp_search_courses
    @course_code NVARCHAR(20)  = N'',
    @course_name NVARCHAR(100) = N''
AS
BEGIN
    SET NOCOUNT ON;
    SELECT c.course_code, c.course_name, d.department_name, c.credits, c.ects,
           COUNT(co.offering_id) AS times_offered
    FROM dbo.COURSES c
    JOIN dbo.DEPARTMENTS d            ON d.department_id = c.department_id
    LEFT JOIN dbo.COURSE_OFFERINGS co ON co.course_id = c.course_id
    WHERE c.course_code LIKE N'%' + @course_code + N'%'
      AND c.course_name LIKE N'%' + @course_name + N'%'
    GROUP BY c.course_code, c.course_name, d.department_name, c.credits, c.ects
    ORDER BY c.course_code;
END;
GO

-- Rapor 3: Bolume gore ogrenciler ve aktif donemdeki ders yukleri
CREATE OR ALTER PROCEDURE dbo.sp_report_department_students
    @department_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SELECT s.student_number, s.first_name, s.last_name, s.enrollment_year,
           COUNT(o.offering_id)   AS active_courses,
           ISNULL(SUM(o.ects), 0) AS active_ects
    FROM dbo.STUDENTS s
    LEFT JOIN dbo.ENROLLMENTS e          ON e.student_id = s.student_id AND e.status_ = 'enrolled'
    LEFT JOIN dbo.vw_active_offerings o  ON o.offering_id = e.offering_id
    WHERE s.department_id = @department_id
    GROUP BY s.student_number, s.first_name, s.last_name, s.enrollment_year
    ORDER BY s.student_number;
END;
GO

-- Rapor 4: AGNO siralamasi (en basarili N ogrenci)
CREATE OR ALTER PROCEDURE dbo.sp_report_top_students
    @count INT = 10
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TOP (@count) WITH TIES
           RANK() OVER (ORDER BY x.cgpa DESC) AS rank_no,
           x.student_number, x.first_name, x.last_name, x.department_name, x.cgpa
    FROM (SELECT s.student_number, s.first_name, s.last_name, d.department_name,
                 dbo.fn_calculate_agno(s.student_id) AS cgpa
          FROM dbo.STUDENTS s
          JOIN dbo.DEPARTMENTS d ON d.department_id = s.department_id) x
    WHERE x.cgpa IS NOT NULL
    ORDER BY x.cgpa DESC;
END;
GO

-- Rapor 5: Bir donemde dersten kalan ogrenciler
CREATE OR ALTER PROCEDURE dbo.sp_report_failed_students
    @term_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SELECT student_number, student_name, course_code, course_name,
           midterm_score, final_score, average_score, letter_grade
    FROM dbo.vw_student_transcript
    WHERE term_id = @term_id AND is_passed = 0
    ORDER BY course_code, student_number;
END;
GO

-- ============================================================
-- 7. "Admin" KULLANICISI (madde 5)
--    Giris: Admin / hash_test  (seed_data.sql calistiktan sonra eklenir)
-- ============================================================
IF EXISTS (SELECT 1 FROM dbo.USERS)
   AND NOT EXISTS (SELECT 1 FROM dbo.USERS WHERE email = 'Admin')
    INSERT INTO dbo.USERS (email, password_hash, role_) VALUES ('Admin', 'hash_test', 'admin');
GO
