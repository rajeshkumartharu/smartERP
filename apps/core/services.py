import time
from datetime import datetime, date
from django.db import transaction
from django.core.mail import send_mail
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
import openpyxl

from apps.accounts.models import User
from apps.students.models import Student
from apps.parents.models import Parent
from apps.academics.models import Level, SchoolClass, Section, AcademicYear
from apps.core.utils.password_generator import generate_password


import threading

def send_credentials_email(request, user, raw_password, role):
    """
    Send login credentials email to a newly created user asynchronously.
    """
    def _send():
        try:
            login_url = request.build_absolute_uri('/accounts/login/') if request else "http://localhost:8000/accounts/login/"
            send_mail(
                subject="SmartSchool - Your Login Credentials",
                message=(
                    f"Hello {user.get_full_name() or user.username},\n\n"
                    f"Your {role.capitalize()} account has been created successfully.\n\n"
                    f"Username : {user.username}\n"
                    f"Password : {raw_password}\n\n"
                    f"Please log in and change your password immediately.\n"
                    f"Login URL: {login_url}\n\n"
                    f"Regards,\n"
                    f"SmartSchool Team"
                ),
                from_email=getattr(settings, 'EMAIL_HOST_USER', 'noreply@smartschool.com'),
                recipient_list=[user.email],
                fail_silently=True,
            )
        except Exception:
            pass

    threading.Thread(target=_send, daemon=True).start()



def register_single_student(student_data, request=None):
    """
    Unified business logic for registering a single student.
    Used by both manual registration views and bulk student import.

    `student_data` dictionary expects:
        - username (str)
        - email (str)
        - first_name (str)
        - last_name (str)
        - academic_year (AcademicYear instance)
        - school_class (SchoolClass instance)
        - level (Level instance, optional; defaults to school_class.level)
        - section (Section instance, optional)
        - student_id (str, optional)
        - gender (str, optional: 'male', 'female', 'other')
        - date_of_birth (date or str, optional)
        - address (str, optional)
        - contact_no (str, optional)
        - roll_no (str, optional)
        - admission_date (date or str, optional)
        - faculty (str, optional)
        - shift (str, optional)
        - parent_email (str) or parent_instance (Parent, optional)
        - status (str, default 'active')

    Returns tuple: (user, student, parent)
    """
    username = str(student_data.get('username') or '').strip()
    email = str(student_data.get('email') or '').strip().lower()
    first_name = str(student_data.get('first_name') or '').strip()
    last_name = str(student_data.get('last_name') or '').strip()

    if not username:
        raise ValidationError({'username': 'Username is required.'})
    if not email:
        raise ValidationError({'email': 'Email address is required.'})
    if not first_name:
        raise ValidationError({'first_name': 'First name is required.'})
    if not last_name:
        raise ValidationError({'last_name': 'Last name is required.'})

    if User.objects.filter(username=username).exists():
        raise ValidationError({'username': f"Username '{username}' is already taken."})
    if User.objects.filter(email=email).exists():
        raise ValidationError({'email': f"An account with email '{email}' already exists."})

    academic_year = student_data.get('academic_year')
    if not academic_year:
        raise ValidationError({'academic_year': 'Academic Year is required.'})

    school_class = student_data.get('school_class')
    if not school_class:
        raise ValidationError({'school_class': 'Class is required.'})

    level = student_data.get('level') or school_class.level

    section = student_data.get('section')
    if section and section.school_class_id != school_class.id:
        raise ValidationError({'section': f"Section '{section.name}' does not belong to Class '{school_class.name}'."})

    # Optional fields
    student_id = str(student_data.get('student_id') or '').strip()
    if student_id and Student.objects.filter(student_id=student_id).exists():
        raise ValidationError({'student_id': f"Student ID '{student_id}' already exists."})

    gender = student_data.get('gender')
    if gender:
        gender = str(gender).strip().lower()
        if gender not in ['male', 'female', 'other']:
            gender = None

    dob = student_data.get('date_of_birth')
    if isinstance(dob, (datetime, date)):
        if isinstance(dob, datetime):
            dob = dob.date()
    elif isinstance(dob, str) and dob.strip():
        dob_raw = dob.strip().split(' ')[0]
        parsed_dob = None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y"):
            try:
                parsed_dob = datetime.strptime(dob_raw, fmt).date()
                break
            except ValueError:
                pass
        dob = parsed_dob
    else:
        dob = None

    admission_date = student_data.get('admission_date')
    if isinstance(admission_date, (datetime, date)):
        if isinstance(admission_date, datetime):
            admission_date = admission_date.date()
    elif isinstance(admission_date, str) and admission_date.strip():
        adm_raw = admission_date.strip().split(' ')[0]
        parsed_adm = None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y"):
            try:
                parsed_adm = datetime.strptime(adm_raw, fmt).date()
                break
            except ValueError:
                pass
        admission_date = parsed_adm or timezone.now().date()
    else:
        admission_date = timezone.now().date()

    faculty = student_data.get('faculty')
    shift = student_data.get('shift')

    if level.code == 'plus2':
        if not faculty:
            faculty = 'Science'  # sensible fallback if not specified
        if not shift:
            shift = 'day'

    with transaction.atomic():
        raw_password = generate_password()

        user = User(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role='student',
            must_change_password=True,
            raw_password=raw_password,
        )
        user.set_password(raw_password)
        user.save()

        student = Student(
            user=user,
            student_id=student_id,
            gender=gender,
            date_of_birth=dob,
            address=str(student_data.get('address') or '').strip() or None,
            contact_no=str(student_data.get('contact_no') or student_data.get('phone') or '').strip() or None,
            level=level,
            school_class=school_class,
            section=section,
            faculty=faculty,
            shift=shift,
            roll_no=str(student_data.get('roll_no') or '').strip() or None,
            admission_date=admission_date,
            academic_year=academic_year,
            status=student_data.get('status') or 'active',
        )
        student.save()

        # Link parent if provided or create parent account if info is present
        parent = student_data.get('parent_instance')
        parent_email = str(student_data.get('parent_email') or '').strip().lower()
        if not parent and parent_email:
            parent = Parent.objects.filter(user__email__iexact=parent_email).first()

        p_first = str(student_data.get('parent_first_name') or '').strip()
        p_last = str(student_data.get('parent_last_name') or '').strip()
        p_username = str(student_data.get('parent_username') or '').strip()

        if not parent and (parent_email or p_username) and p_first:
            p_user_email = parent_email or f"guardian.{p_first.lower()}.{p_last.lower()}@smartschool.edu.np"
            p_user_username = p_username or (p_user_email.split('@')[0] if p_user_email else f"guardian_{p_first.lower()}")

            # Make username unique if taken
            if User.objects.filter(username=p_user_username).exists():
                p_user_username = f"{p_user_username}_{int(time.time()) % 1000}"

            if not User.objects.filter(email=p_user_email).exists():
                p_raw_pass = generate_password()
                p_user = User(
                    username=p_user_username,
                    email=p_user_email,
                    first_name=p_first,
                    last_name=p_last,
                    role='parent',
                    must_change_password=True,
                    raw_password=p_raw_pass,
                )
                p_user.set_password(p_raw_pass)
                p_user.save()

                parent = Parent(
                    user=p_user,
                    gender=student_data.get('parent_gender') or 'male',
                    address=student_data.get('parent_address') or student_data.get('address'),
                    contact_no=student_data.get('parent_contact_no') or '9800000000',
                    relation=student_data.get('parent_relation') or 'father',
                    occupation=student_data.get('parent_occupation') or None,
                    status='active',
                )
                parent.save()

                send_credentials_email(request, p_user, p_raw_pass, 'parent')

        if parent:
            parent.students.add(student)

    # Email notification out of atomic transaction block
    send_credentials_email(request, user, raw_password, 'student')

    return user, student, parent


def process_student_excel_import(file_obj, request=None):
    """
    Process an uploaded Excel file for Bulk Student Import.
    Validates row by row, calls `register_single_student`, and tracks metrics.

    Returns dict report with:
        - total_rows (int)
        - imported (int)
        - failed (int)
        - skipped (int)
        - duplicate (int)
        - execution_time (float in seconds)
        - failed_rows (list of dicts containing row_num, row_data, reason)
        - success_students (list of created Student instances)
    """
    start_time = time.time()

    wb = openpyxl.load_workbook(file_obj, data_only=True)
    sheet = wb.active

    # Cache lookups for speed
    academic_years = {ay.name.strip().lower(): ay for ay in AcademicYear.objects.all()}
    classes = {sc.name.strip().lower(): sc for sc in SchoolClass.objects.select_related('level').all()}

    # Also map "Class 10" -> SchoolClass(name="10")
    for name_lower, sc in list(classes.items()):
        if not name_lower.startswith("class "):
            classes[f"class {name_lower}"] = sc

    sections_cache = {(sec.school_class_id, sec.name.strip().lower()): sec for sec in Section.objects.all()}
    parents_cache = {p.user.email.lower(): p for p in Parent.objects.select_related('user').all() if p.user and p.user.email}

    total_rows = 0
    imported = 0
    failed = 0
    skipped = 0
    duplicate = 0
    failed_rows = []
    success_students = []

    # Read rows (row 1 is header)
    rows_iter = list(sheet.iter_rows(values_only=True))
    if not rows_iter or len(rows_iter) <= 1:
        return {
            'total_rows': 0,
            'imported': 0,
            'failed': 0,
            'skipped': 0,
            'duplicate': 0,
            'execution_time': round(time.time() - start_time, 2),
            'failed_rows': [],
            'success_students': [],
            'error_message': 'Uploaded Excel file is empty or contains only headers.'
        }

    header = [str(col).strip() if col is not None else '' for col in rows_iter[0]]

    # Iterate data rows
    for row_idx, row_values in enumerate(rows_iter[1:], start=2):
        if not row_values or all(val is None or str(val).strip() == '' for val in row_values):
            skipped += 1
            continue

        total_rows += 1

        # Extract columns matching standard template or extended template
        c_student_id = str(row_values[0]).strip() if len(row_values) > 0 and row_values[0] is not None else ''
        c_adm_no = str(row_values[1]).strip() if len(row_values) > 1 and row_values[1] is not None else ''
        c_username = str(row_values[2]).strip() if len(row_values) > 2 and row_values[2] is not None else ''
        c_first_name = str(row_values[3]).strip() if len(row_values) > 3 and row_values[3] is not None else ''
        c_last_name = str(row_values[4]).strip() if len(row_values) > 4 and row_values[4] is not None else ''
        c_gender = str(row_values[5]).strip() if len(row_values) > 5 and row_values[5] is not None else ''
        c_dob = str(row_values[6]).strip() if len(row_values) > 6 and row_values[6] is not None else ''
        c_email = str(row_values[7]).strip() if len(row_values) > 7 and row_values[7] is not None else ''
        c_phone = str(row_values[8]).strip() if len(row_values) > 8 and row_values[8] is not None else ''
        c_address = str(row_values[9]).strip() if len(row_values) > 9 and row_values[9] is not None else ''
        c_ay = str(row_values[10]).strip() if len(row_values) > 10 and row_values[10] is not None else ''
        c_class = str(row_values[11]).strip() if len(row_values) > 11 and row_values[11] is not None else ''
        c_section = str(row_values[12]).strip() if len(row_values) > 12 and row_values[12] is not None else ''
        c_roll_no = str(row_values[13]).strip() if len(row_values) > 13 and row_values[13] is not None else ''

        c_faculty = ''
        c_shift = ''
        c_parent_email = ''
        c_parent_first_name = ''
        c_parent_last_name = ''
        c_parent_username = ''
        c_parent_gender = ''
        c_parent_relation = ''
        c_parent_contact_no = ''
        c_parent_occupation = ''
        c_parent_address = ''

        if len(row_values) >= 25:
            c_faculty = str(row_values[14]).strip() if row_values[14] is not None else ''
            c_shift = str(row_values[15]).strip() if row_values[15] is not None else ''
            c_parent_email = str(row_values[16]).strip() if row_values[16] is not None else ''
            c_parent_first_name = str(row_values[17]).strip() if row_values[17] is not None else ''
            c_parent_last_name = str(row_values[18]).strip() if row_values[18] is not None else ''
            c_parent_username = str(row_values[19]).strip() if row_values[19] is not None else ''
            c_parent_gender = str(row_values[20]).strip() if row_values[20] is not None else ''
            c_parent_relation = str(row_values[21]).strip() if row_values[21] is not None else ''
            c_parent_contact_no = str(row_values[22]).strip() if row_values[22] is not None else ''
            c_parent_occupation = str(row_values[23]).strip() if row_values[23] is not None else ''
            c_parent_address = str(row_values[24]).strip() if row_values[24] is not None else ''
        elif len(row_values) > 14:
            c_parent_email = str(row_values[14]).strip() if row_values[14] is not None else ''

        row_dict = {
            'row_num': row_idx,
            'student_id': c_student_id or c_adm_no,
            'username': c_username,
            'first_name': c_first_name,
            'last_name': c_last_name,
            'gender': c_gender,
            'date_of_birth': c_dob,
            'email': c_email,
            'phone': c_phone,
            'address': c_address,
            'academic_year': c_ay,
            'class': c_class,
            'section': c_section,
            'roll_no': c_roll_no,
            'faculty': c_faculty,
            'shift': c_shift,
            'parent_email': c_parent_email,
            'parent_first_name': c_parent_first_name,
            'parent_last_name': c_parent_last_name,
            'parent_username': c_parent_username,
            'parent_gender': c_parent_gender,
            'parent_relation': c_parent_relation,
            'parent_contact_no': c_parent_contact_no,
            'parent_occupation': c_parent_occupation,
            'parent_address': c_parent_address,
        }

        reasons = []

        # Validate mandatory fields
        if not c_username:
            reasons.append("Username is required")
        if not c_first_name:
            reasons.append("First Name is required")
        if not c_last_name:
            reasons.append("Last Name is required")
        if not c_email:
            reasons.append("Email is required")
        if not c_ay:
            reasons.append("Academic Year is required")
        if not c_class:
            reasons.append("Class is required")

        # Duplicate username/email pre-check
        is_dup = False
        if c_username and User.objects.filter(username=c_username).exists():
            reasons.append(f"Username '{c_username}' already exists")
            is_dup = True
        if c_email and User.objects.filter(email__iexact=c_email).exists():
            reasons.append(f"Email '{c_email}' already exists")
            is_dup = True

        target_student_id = c_student_id or c_adm_no
        if target_student_id and Student.objects.filter(student_id=target_student_id).exists():
            reasons.append(f"Student ID '{target_student_id}' already exists")
            is_dup = True

        # Lookup relations
        ay_obj = academic_years.get(c_ay.lower()) if c_ay else None
        if not ay_obj:
            ay_obj = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.first()

        c_class_clean = c_class.lower().replace("class", "").replace("grade", "").replace("th", "").strip() if c_class else ''
        class_obj = classes.get(c_class.lower()) or classes.get(c_class_clean)
        if c_class and not class_obj:
            reasons.append(f"Class '{c_class}' not found in database")

        section_obj = None
        if class_obj and c_section:
            sec_key = (class_obj.id, c_section.lower())
            section_obj = sections_cache.get(sec_key)
            if not section_obj:
                for (cid, sname), sec in sections_cache.items():
                    if cid == class_obj.id:
                        if sname.endswith(c_section.lower()) or c_section.lower().endswith(sname) or c_section.lower() in sname:
                            section_obj = sec
                            break
            if not section_obj:
                reasons.append(f"Section '{c_section}' not found for Class '{class_obj.name}'")

        parent_obj = None
        if c_parent_email:
            parent_obj = parents_cache.get(c_parent_email.lower())
            # Parent Email is optional. If provided but not in DB, record is created without failing student row.

        if reasons:
            failed += 1
            if is_dup:
                duplicate += 1
            failed_rows.append({
                'row_num': row_idx,
                'data': row_dict,
                'reason': ", ".join(reasons)
            })
            continue

        # Prepare payload for register_single_student
        student_payload = {
            'username': c_username,
            'email': c_email,
            'first_name': c_first_name,
            'last_name': c_last_name,
            'student_id': target_student_id,
            'gender': c_gender,
            'date_of_birth': c_dob,
            'contact_no': c_phone,
            'address': c_address,
            'academic_year': ay_obj,
            'school_class': class_obj,
            'level': class_obj.level,
            'section': section_obj,
            'roll_no': c_roll_no,
            'parent_instance': parent_obj,
            'parent_email': c_parent_email,
        }

        try:
            _, student, _ = register_single_student(student_payload, request=request)
            imported += 1
            success_students.append(student)
        except ValidationError as ve:
            failed += 1
            msg = str(ve.message_dict) if hasattr(ve, 'message_dict') else str(ve)
            failed_rows.append({
                'row_num': row_idx,
                'data': row_dict,
                'reason': msg
            })
        except Exception as exc:
            failed += 1
            failed_rows.append({
                'row_num': row_idx,
                'data': row_dict,
                'reason': f"Unexpected error: {str(exc)}"
            })

    exec_time = round(time.time() - start_time, 2)

    return {
        'total_rows': total_rows,
        'imported': imported,
        'failed': failed,
        'skipped': skipped,
        'duplicate': duplicate,
        'execution_time': exec_time,
        'failed_rows': failed_rows,
        'success_students': success_students,
    }
