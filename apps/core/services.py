import logging
import re
import time
from datetime import date, datetime
from decimal import Decimal

import openpyxl

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.students.models import Student
from apps.parents.models import Parent

from apps.academics.models import (
    Level,
    SchoolClass,
    Section,
    AcademicYear,
)

# IMPORTANT:
# Use your existing configured password generator.
from apps.core.utils.password_generator import generate_password


logger = logging.getLogger(__name__)


# ============================================================
# REQUIRED EXCEL COLUMNS
# ============================================================

REQUIRED_COLUMNS = {
    # --------------------------------------------------------
    # STUDENT PERSONAL INFORMATION
    # --------------------------------------------------------

    "first_name",
    "last_name",
    "email",
    "gender",
    "date_of_birth",
    "contact_no",
    "address",
    "admission_date",

    # --------------------------------------------------------
    # ACADEMIC INFORMATION
    # --------------------------------------------------------

    "academic_year",
    "level",
    "school_class",
    "section",
    "faculty",
    "shift",
    "roll_no",
    "status",

    # --------------------------------------------------------
    # PARENT INFORMATION
    # --------------------------------------------------------

    "parent_first_name",
    "parent_last_name",
    "parent_email",
    "parent_contact_no",
    "parent_address",
    "parent_gender",
    "parent_occupation",
    "parent_relation",
    "parent_status",
}


# ============================================================
# VALID CHOICES
# ============================================================

VALID_GENDERS = {
    "male",
    "female",
    "other",
}

VALID_STUDENT_STATUS = {
    "active",
    "inactive",
    "passed_out",
    "transferred",
}

VALID_PARENT_STATUS = {
    "active",
    "inactive",
}

VALID_RELATIONS = {
    "father",
    "mother",
    "guardian",
    "grandfather",
    "grandmother",
    "uncle",
    "aunt",
    "brother",
    "sister",
    "other",
}

VALID_SHIFTS = {
    "morning",
    "day",
    "evening",
}


# ============================================================
# BASIC HELPERS
# ============================================================

def clean_value(value):
    """
    Convert Excel value to a clean string.

    Examples:

        None -> ""

        11.0 -> "11"

        "  Aarav  " -> "Aarav"
    """

    if value is None:
        return ""

    if isinstance(value, Decimal):

        if value == value.to_integral_value():
            return str(int(value))

        return str(value)

    if isinstance(value, float):

        if value.is_integer():
            return str(int(value))

        return str(value)

    return str(value).strip()


def normalize_email(value):
    """
    Normalize email.
    """

    return clean_value(value).lower()


def normalize_lookup(value):
    """
    Normalize database lookup values.

    Example:

        "+2"       -> "+2"
        " 11 "     -> "11"
        "S11A"     -> "s11a"
    """

    return clean_value(value).strip().lower()


def normalize_choice(value):
    """
    Normalize choice values.

    Examples:

        "Male"       -> "male"
        "Female"     -> "female"
        "Passed Out" -> "passed_out"
        "Day Shift"  -> "day_shift"
    """

    return (
        clean_value(value)
        .lower()
        .strip()
        .replace("-", "_")
        .replace(" ", "_")
    )


# ============================================================
# VALIDATION ERROR FORMATTER
# ============================================================

def validation_error_message(exc):
    """
    Convert Django ValidationError into readable text.
    """

    if hasattr(exc, "message_dict"):

        messages = []

        for field, errors in exc.message_dict.items():

            if isinstance(errors, (list, tuple)):

                for error in errors:

                    messages.append(
                        f"{field}: {error}"
                    )

            else:

                messages.append(
                    f"{field}: {errors}"
                )

        return " | ".join(messages)

    if hasattr(exc, "messages"):

        return " | ".join(
            str(message)
            for message in exc.messages
        )

    return str(exc)


# ============================================================
# EMAIL VALIDATION
# ============================================================

def validate_email(
    value,
    field_name="email",
):
    """
    Validate email address.
    """

    email = normalize_email(value)

    if not email:

        raise ValidationError({
            field_name:
                "Email is required."
        })

    pattern = (
        r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )

    if not re.match(
        pattern,
        email,
    ):

        raise ValidationError({
            field_name:
                f"Invalid email address '{email}'."
        })

    return email


# ============================================================
# PHONE VALIDATION
# ============================================================

def validate_phone(
    value,
    field_name,
):
    """
    Validate contact number.

    Supports:

        9801234567
        +9779801234567
        9812345678
    """

    phone = clean_value(value)

    if not phone:

        raise ValidationError({
            field_name:
                "Contact number is required."
        })

    normalized = re.sub(
        r"[\s\-()]+",
        "",
        phone,
    )

    if normalized.startswith("+977"):

        normalized = normalized[4:]

    if not normalized.isdigit():

        raise ValidationError({
            field_name:
                "Contact number must contain only digits."
        })

    if len(normalized) != 10:

        raise ValidationError({
            field_name:
                "Contact number must contain 10 digits."
        })

    if not normalized.startswith(
        ("97", "98")
    ):

        raise ValidationError({
            field_name:
                "Enter a valid Nepal mobile number."
        })

    return normalized


# ============================================================
# DATE PARSER
# ============================================================

def parse_excel_date(
    value,
    field_name,
):
    """
    Convert Excel date to Python date.
    """

    if value in (
        None,
        "",
    ):

        raise ValidationError({
            field_name:
                "Date is required."
        })

    if isinstance(
        value,
        datetime,
    ):

        return value.date()

    if isinstance(
        value,
        date,
    ):

        return value

    value = clean_value(value)

    formats = [
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
    ]

    for fmt in formats:

        try:

            return datetime.strptime(
                value,
                fmt,
            ).date()

        except ValueError:

            continue

    raise ValidationError({
        field_name:
            f"Invalid date '{value}'. "
            "Use YYYY-MM-DD."
    })


# ============================================================
# USERNAME GENERATOR
# ============================================================

def generate_unique_username(
    email,
    prefix="student",
    reserved_usernames=None,
):
    """
    Generate a unique username from email.

    Excel does NOT need a username column.

    Example:

        student_aarav.sharma11a
        student_aarav.sharma11a_1
    """

    if reserved_usernames is None:

        reserved_usernames = set()

    email = normalize_email(email)

    if not email:

        raise ValidationError({
            "email":
                "Email is required to generate username."
        })

    base = email.split("@")[0]

    base = re.sub(
        r"[^a-zA-Z0-9_.-]",
        "",
        base,
    )

    if not base:

        base = "user"

    username_base = (
        f"{prefix}_{base}"
    )

    username = username_base

    counter = 1

    while (
        User.objects
        .filter(
            username__iexact=username
        )
        .exists()

        or
        username.lower()
        in reserved_usernames
    ):

        username = (
            f"{username_base}_{counter}"
        )

        counter += 1

    reserved_usernames.add(
        username.lower()
    )

    return username


# ============================================================
# EMAIL CREDENTIALS
# ============================================================

def send_account_credentials(
    request,
    user,
    raw_password,
    role,
):
    """
    Send first-time login credentials.

    This sends credentials only after the account
    has been created successfully.
    """

    if not user:

        return False

    if not user.email:

        return False

    try:

        if request:

            login_url = (
                request.build_absolute_uri(
                    "/accounts/login/"
                )
            )

        else:

            login_url = getattr(
                settings,
                "SITE_LOGIN_URL",
                "http://localhost:8000/accounts/login/",
            )

        full_name = (
            user.get_full_name()
            or user.username
        )

        if role == "student":

            subject = (
                "SmartSchool - Student Account Created"
            )

            message = f"""
Hello {full_name},

Your SmartSchool student account has been created successfully.

Login Details
--------------------------------
Username: {user.username}
Email: {user.email}
Temporary Password: {raw_password}

Login URL:
{login_url}

Please log in and change your password immediately.

Regards,
SmartSchool Team
"""

        else:

            subject = (
                "SmartSchool - Parent Account Created"
            )

            message = f"""
Hello {full_name},

Your SmartSchool parent account has been created successfully.

Login Details
--------------------------------
Username: {user.username}
Email: {user.email}
Temporary Password: {raw_password}

Login URL:
{login_url}

Please log in and change your password immediately.

Regards,
SmartSchool Team
"""

        sent = send_mail(
            subject=subject,
            message=message,
            from_email=getattr(
                settings,
                "EMAIL_HOST_USER",
                settings.DEFAULT_FROM_EMAIL,
            ),
            recipient_list=[
                user.email
            ],
            fail_silently=False,
        )

        return sent > 0

    except Exception as exc:

        logger.exception(
            "Failed to send %s credentials to %s",
            role,
            user.email,
        )

        return False


# ============================================================
# BUILD IMPORT CACHE
# ============================================================

def build_import_cache():
    """
    Build database caches.

    This avoids querying the database repeatedly
    for every Excel row.
    """

    cache = {
        "academic_years": {},
        "levels": {},
        "classes": {},
        "sections": {},
        "parents": {},
    }

    # --------------------------------------------------------
    # Academic Years
    # --------------------------------------------------------

    for academic_year in (
        AcademicYear.objects.all()
    ):

        if getattr(
            academic_year,
            "name",
            None,
        ):

            cache[
                "academic_years"
            ][
                normalize_lookup(
                    academic_year.name
                )
            ] = academic_year

        if getattr(
            academic_year,
            "code",
            None,
        ):

            cache[
                "academic_years"
            ][
                normalize_lookup(
                    academic_year.code
                )
            ] = academic_year

    # --------------------------------------------------------
    # Levels
    # --------------------------------------------------------

    for level in (
        Level.objects.all()
    ):

        if getattr(
            level,
            "name",
            None,
        ):

            cache[
                "levels"
            ][
                normalize_lookup(
                    level.name
                )
            ] = level

        if getattr(
            level,
            "code",
            None,
        ):

            cache[
                "levels"
            ][
                normalize_lookup(
                    level.code
                )
            ] = level

    # --------------------------------------------------------
    # Classes
    # --------------------------------------------------------

    for school_class in (
        SchoolClass.objects
        .select_related("level")
        .all()
    ):

        key = normalize_lookup(
            school_class.name
        )

        cache[
            "classes"
        ][key] = school_class

    # --------------------------------------------------------
    # Sections
    # --------------------------------------------------------

    for section in (
        Section.objects
        .select_related("school_class")
        .all()
    ):

        school_class = (
            getattr(
                section,
                "school_class",
                None,
            )
        )

        if school_class:

            key = (
                school_class.pk,
                normalize_lookup(
                    section.name
                ),
            )

            cache[
                "sections"
            ][key] = section

    # --------------------------------------------------------
    # Parents
    # --------------------------------------------------------

    for parent in (
        Parent.objects
        .select_related("user")
        .all()
    ):

        if parent.user:

            email = normalize_email(
                parent.user.email
            )

            if email:

                cache[
                    "parents"
                ][email] = parent

    return cache


# ============================================================
# RESOLVE ACADEMIC YEAR
# ============================================================

def resolve_academic_year(
    value,
    cache,
):
    """
    Resolve Excel academic_year into AcademicYear instance.
    """

    value = clean_value(value)

    if not value:

        raise ValidationError({
            "academic_year":
                "Academic year is required."
        })

    key = normalize_lookup(value)

    academic_year = (
        cache[
            "academic_years"
        ].get(key)
    )

    if academic_year:

        return academic_year

    academic_year = (
        AcademicYear.objects
        .filter(
            name__iexact=value
        )
        .first()
    )

    if not academic_year:

        academic_year = (
            AcademicYear.objects
            .filter(
                code__iexact=value
            )
            .first()
        )

    if not academic_year:

        raise ValidationError({
            "academic_year":
                f"Academic Year '{value}' "
                "was not found in database."
        })

    cache[
        "academic_years"
    ][key] = academic_year

    return academic_year


# ============================================================
# RESOLVE LEVEL
# ============================================================

def resolve_level(
    value,
    cache,
):
    """
    Resolve Excel level into Level instance.

    Handles:

        +2
        plus2
        Plus 2
        plus_2
    """

    value = clean_value(value)

    if not value:

        raise ValidationError({
            "level":
                "Level is required."
        })

    key = normalize_lookup(value)

    level = (
        cache[
            "levels"
        ].get(key)
    )

    if level:

        return level

    # --------------------------------------------------------
    # Direct name lookup
    # --------------------------------------------------------

    level = (
        Level.objects
        .filter(
            name__iexact=value
        )
        .first()
    )

    if level:

        cache[
            "levels"
        ][key] = level

        return level

    # --------------------------------------------------------
    # Code lookup
    # --------------------------------------------------------

    level = (
        Level.objects
        .filter(
            code__iexact=value
        )
        .first()
    )

    if level:

        cache[
            "levels"
        ][key] = level

        return level

    # --------------------------------------------------------
    # +2 aliases
    # --------------------------------------------------------

    normalized = (
        value
        .lower()
        .replace(
            " ",
            "",
        )
        .replace(
            "-",
            "",
        )
        .replace(
            "_",
            "",
        )
    )

    if normalized in {
        "+2",
        "plus2",
    }:

        for db_level in (
            Level.objects.all()
        ):

            db_name = (
                clean_value(
                    getattr(
                        db_level,
                        "name",
                        "",
                    )
                )
                .lower()
                .replace(
                    " ",
                    "",
                )
                .replace(
                    "-",
                    "",
                )
                .replace(
                    "_",
                    "",
                )
            )

            db_code = (
                clean_value(
                    getattr(
                        db_level,
                        "code",
                        "",
                    )
                )
                .lower()
                .replace(
                    " ",
                    "",
                )
                .replace(
                    "-",
                    "",
                )
                .replace(
                    "_",
                    "",
                )
            )

            if db_name in {
                "+2",
                "plus2",
            } or db_code in {
                "+2",
                "plus2",
            }:

                cache[
                    "levels"
                ][key] = db_level

                return db_level

    raise ValidationError({
        "level":
            f"Level '{value}' "
            "was not found in database."
    })


# ============================================================
# RESOLVE SCHOOL CLASS
# ============================================================

def resolve_school_class(
    value,
    level,
    cache,
):
    """
    Resolve Excel class into SchoolClass instance.

    Example:

        11 -> SchoolClass object
    """

    value = clean_value(value)

    if not value:

        raise ValidationError({
            "school_class":
                "Class is required."
        })

    key = normalize_lookup(value)

    school_class = (
        cache[
            "classes"
        ].get(key)
    )

    if not school_class:

        school_class = (
            SchoolClass.objects
            .select_related("level")
            .filter(
                name__iexact=value
            )
            .first()
        )

    if not school_class:

        raise ValidationError({
            "school_class":
                f"Class '{value}' "
                "was not found in database."
        })

    # --------------------------------------------------------
    # Verify class belongs to level
    # --------------------------------------------------------

    class_level = getattr(
        school_class,
        "level",
        None,
    )

    if class_level:

        if class_level.pk != level.pk:

            raise ValidationError({
                "school_class":
                    f"Class '{value}' "
                    f"belongs to level "
                    f"'{class_level}', "
                    f"not '{level}'."
            })

    cache[
        "classes"
    ][key] = school_class

    return school_class


# ============================================================
# RESOLVE SECTION
# ============================================================

def resolve_section(
    value,
    school_class,
    cache,
):
    """
    Resolve Excel section into Section instance.
    """

    value = clean_value(value)

    if not value:

        raise ValidationError({
            "section":
                "Section is required."
        })

    key = (
        school_class.pk,
        normalize_lookup(value),
    )

    section = (
        cache[
            "sections"
        ].get(key)
    )

    if not section:

        section = (
            Section.objects
            .filter(
                name__iexact=value,
                school_class=school_class,
            )
            .first()
        )

    if not section:

        raise ValidationError({
            "section":
                f"Section '{value}' "
                f"was not found for "
                f"class '{school_class}'."
        })

    cache[
        "sections"
    ][key] = section

    return section


# ============================================================
# VALIDATE EXCEL HEADERS
# ============================================================

def validate_excel_headers(headers):
    """
    Validate required Excel columns.

    Username is intentionally NOT required.
    Student ID is intentionally NOT required.
    Parent ID is intentionally NOT required.
    """

    normalized = {
        normalize_lookup(header)
        for header in headers
        if header
    }

    missing = (
        REQUIRED_COLUMNS
        - normalized
    )

    if missing:

        raise ValidationError(
            "Missing required Excel columns: "
            + ", ".join(
                sorted(missing)
            )
        )


# ============================================================
# VALIDATE STUDENT ROW
# ============================================================

def validate_student_row(
    row,
    cache,
    seen_usernames,
    seen_emails,
    seen_roll_numbers,
):
    """
    Validate a complete student Excel row.

    IMPORTANT:
        username is NOT read from Excel.

    It is generated automatically from email.
    """

    # ========================================================
    # STUDENT BASIC INFORMATION
    # ========================================================

    email = validate_email(
        row.get("email"),
        "email",
    )

    first_name = clean_value(
        row.get("first_name")
    )

    last_name = clean_value(
        row.get("last_name")
    )

    if not first_name:

        raise ValidationError({
            "first_name":
                "First name is required."
        })

    if not last_name:

        raise ValidationError({
            "last_name":
                "Last name is required."
        })

    # ========================================================
    # GENERATE USERNAME
    # ========================================================

    username = generate_unique_username(
        email=email,
        prefix="student",
        reserved_usernames=seen_usernames,
    )

    # ========================================================
    # EMAIL DUPLICATE CHECK
    # ========================================================

    if email in seen_emails:

        raise ValidationError({
            "email":
                f"Email '{email}' "
                "is duplicated in this Excel file."
        })

    if (
        User.objects
        .filter(
            email__iexact=email
        )
        .exists()
    ):

        raise ValidationError({
            "email":
                f"Email '{email}' "
                "already exists."
        })

    seen_emails.add(email)

    # ========================================================
    # GENDER
    # ========================================================

    gender = normalize_choice(
        row.get("gender")
    )

    if gender not in VALID_GENDERS:

        raise ValidationError({
            "gender":
                "Gender must be male, "
                "female, or other."
        })

    # ========================================================
    # DATE OF BIRTH
    # ========================================================

    date_of_birth = parse_excel_date(
        row.get("date_of_birth"),
        "date_of_birth",
    )

    if date_of_birth > timezone.localdate():

        raise ValidationError({
            "date_of_birth":
                "Date of birth cannot be "
                "in the future."
        })

    # ========================================================
    # CONTACT
    # ========================================================

    contact_no = validate_phone(
        row.get("contact_no"),
        "contact_no",
    )

    # ========================================================
    # ADDRESS
    # ========================================================

    address = clean_value(
        row.get("address")
    )

    if not address:

        raise ValidationError({
            "address":
                "Address is required."
        })

    # ========================================================
    # ADMISSION DATE
    # ========================================================

    admission_date = parse_excel_date(
        row.get("admission_date"),
        "admission_date",
    )

    # ========================================================
    # ACADEMIC YEAR
    # ========================================================

    academic_year = resolve_academic_year(
        row.get("academic_year"),
        cache,
    )

    # ========================================================
    # LEVEL
    # ========================================================

    level = resolve_level(
        row.get("level"),
        cache,
    )

    # ========================================================
    # SCHOOL CLASS
    # ========================================================

    school_class = resolve_school_class(
        row.get("school_class"),
        level,
        cache,
    )

    # ========================================================
    # SECTION
    # ========================================================

    section = resolve_section(
        row.get("section"),
        school_class,
        cache,
    )

    # ========================================================
    # FACULTY
    # ========================================================

    faculty = clean_value(
        row.get("faculty")
    )

    if not faculty:

        raise ValidationError({
            "faculty":
                "Faculty is required."
        })

    # ========================================================
    # SHIFT
    # ========================================================

    shift = normalize_choice(
        row.get("shift")
    )

    # Accept common Excel values.
    if shift == "day_shift":

        shift = "day"

    if shift == "morning_shift":

        shift = "morning"

    if shift not in VALID_SHIFTS:

        raise ValidationError({
            "shift":
                "Shift must be morning, "
                "day, or evening."
        })

    # ========================================================
    # ROLL NUMBER
    # ========================================================

    roll_no = clean_value(
        row.get("roll_no")
    )

    if not roll_no:

        raise ValidationError({
            "roll_no":
                "Roll number is required."
        })

    roll_key = (
        f"{academic_year.pk}:"
        f"{school_class.pk}:"
        f"{section.pk}:"
        f"{roll_no.lower()}"
    )

    if roll_key in seen_roll_numbers:

        raise ValidationError({
            "roll_no":
                f"Roll number '{roll_no}' "
                "is duplicated for this "
                "class and section."
        })

    seen_roll_numbers.add(
        roll_key
    )

    # ========================================================
    # STUDENT STATUS
    # ========================================================

    status = normalize_choice(
        row.get("status")
    )

    if status not in VALID_STUDENT_STATUS:

        raise ValidationError({
            "status":
                "Invalid student status."
        })

    # ========================================================
    # PARENT INFORMATION
    # ========================================================

    parent_first_name = clean_value(
        row.get(
            "parent_first_name"
        )
    )

    parent_last_name = clean_value(
        row.get(
            "parent_last_name"
        )
    )

    parent_email = validate_email(
        row.get(
            "parent_email"
        ),
        "parent_email",
    )

    parent_contact_no = validate_phone(
        row.get(
            "parent_contact_no"
        ),
        "parent_contact_no",
    )

    parent_address = clean_value(
        row.get(
            "parent_address"
        )
    )

    parent_gender = normalize_choice(
        row.get(
            "parent_gender"
        )
    )

    parent_occupation = clean_value(
        row.get(
            "parent_occupation"
        )
    )

    parent_relation = normalize_choice(
        row.get(
            "parent_relation"
        )
    )

    parent_status = normalize_choice(
        row.get(
            "parent_status"
        )
    )

    if not parent_first_name:

        raise ValidationError({
            "parent_first_name":
                "Parent first name is required."
        })

    if not parent_last_name:

        raise ValidationError({
            "parent_last_name":
                "Parent last name is required."
        })

    if parent_gender not in VALID_GENDERS:

        raise ValidationError({
            "parent_gender":
                "Parent gender must be male, "
                "female, or other."
        })

    if parent_relation not in VALID_RELATIONS:

        raise ValidationError({
            "parent_relation":
                "Invalid parent relationship."
        })

    if parent_status not in VALID_PARENT_STATUS:

        raise ValidationError({
            "parent_status":
                "Parent status must be "
                "active or inactive."
        })

    if not parent_address:

        raise ValidationError({
            "parent_address":
                "Parent address is required."
        })

    # ========================================================
    # RETURN CLEAN DATA
    # ========================================================

    return {
        # Student
        "username": username,
        "email": email,
        "first_name": first_name,
        "last_name": last_name,
        "gender": gender,
        "date_of_birth": date_of_birth,
        "contact_no": contact_no,
        "address": address,
        "admission_date": admission_date,

        # Academic
        "academic_year": academic_year,
        "level": level,
        "school_class": school_class,
        "section": section,
        "faculty": faculty,
        "shift": shift,
        "roll_no": roll_no,
        "status": status,

        # Parent
        "parent_first_name":
            parent_first_name,

        "parent_last_name":
            parent_last_name,

        "parent_email":
            parent_email,

        "parent_contact_no":
            parent_contact_no,

        "parent_address":
            parent_address,

        "parent_gender":
            parent_gender,

        "parent_occupation":
            parent_occupation,

        "parent_relation":
            parent_relation,

        "parent_status":
            parent_status,
    }


# ============================================================
# GET OR CREATE PARENT
# ============================================================

def get_or_create_parent(
    data,
    cache,
    request=None,
):
    """
    Find existing parent by email.

    If parent does not exist:
        - create User
        - generate username
        - generate password
        - create Parent
        - automatically generate parent_id
        - send credentials email
    """

    parent_email = normalize_email(
        data["parent_email"]
    )

    # ========================================================
    # CHECK CACHE
    # ========================================================

    parent = (
        cache[
            "parents"
        ].get(parent_email)
    )

    if parent:

        return {
            "parent": parent,
            "created": False,
            "email_sent": False,
        }

    # ========================================================
    # CHECK DATABASE
    # ========================================================

    parent = (
        Parent.objects
        .select_related("user")
        .filter(
            user__email__iexact=parent_email
        )
        .first()
    )

    if parent:

        cache[
            "parents"
        ][parent_email] = parent

        return {
            "parent": parent,
            "created": False,
            "email_sent": False,
        }

    # ========================================================
    # CREATE PARENT
    # ========================================================

    raw_password = generate_password()

    reserved_usernames = set()

    parent_username = generate_unique_username(
        email=parent_email,
        prefix="parent",
        reserved_usernames=reserved_usernames,
    )

    with transaction.atomic():

        parent_user = User(
            username=parent_username,

            email=parent_email,

            first_name=data[
                "parent_first_name"
            ],

            last_name=data[
                "parent_last_name"
            ],

            role="parent",

            must_change_password=True,

            raw_password=raw_password,
        )

        parent_user.set_password(
            raw_password
        )

        parent_user.save()

        # ----------------------------------------------------
        # Parent profile
        # ----------------------------------------------------

        parent = Parent(
            user=parent_user,

            gender=data[
                "parent_gender"
            ],

            relation=data[
                "parent_relation"
            ],

            contact_no=data[
                "parent_contact_no"
            ],

            occupation=(
                data[
                    "parent_occupation"
                ]
                or None
            ),

            address=(
                data[
                    "parent_address"
                ]
                or None
            ),

            status=data[
                "parent_status"
            ],
        )

        # IMPORTANT:
        # parent_id is NOT supplied.
        #
        # Parent model automatically
        # generates parent_id.

        parent.save()

    # ========================================================
    # CACHE PARENT
    # ========================================================

    cache[
        "parents"
    ][parent_email] = parent

    # ========================================================
    # SEND PARENT CREDENTIALS
    # ========================================================

    email_sent = send_account_credentials(
        request=request,
        user=parent_user,
        raw_password=raw_password,
        role="parent",
    )

    return {
        "parent": parent,
        "created": True,
        "email_sent": email_sent,
    }


# ============================================================
# CREATE STUDENT
# ============================================================

def create_student(
    data,
    parent,
    request=None,
):
    """
    Create student User + Student profile.

    IMPORTANT:

    - Username is automatically generated.
    - Password uses your existing password_generator.py.
    - student_id is NOT supplied.
    - Student model generates student_id.
    - level receives Level instance.
    - school_class receives SchoolClass instance.
    - section receives Section instance.
    - academic_year receives AcademicYear instance.
    """

    # ========================================================
    # SAFETY: RESOLVE LEVEL AGAIN
    # ========================================================

    level = data.get("level")

    if not isinstance(
        level,
        Level,
    ):

        raise ValidationError({
            "level":
                "Invalid Level object."
        })

    # ========================================================
    # SAFETY: RESOLVE CLASS AGAIN
    # ========================================================

    school_class = data.get(
        "school_class"
    )

    if not isinstance(
        school_class,
        SchoolClass,
    ):

        raise ValidationError({
            "school_class":
                "Invalid SchoolClass object."
        })

    # ========================================================
    # SAFETY: RESOLVE SECTION AGAIN
    # ========================================================

    section = data.get(
        "section"
    )

    if not isinstance(
        section,
        Section,
    ):

        raise ValidationError({
            "section":
                "Invalid Section object."
        })

    # ========================================================
    # SAFETY: RESOLVE ACADEMIC YEAR
    # ========================================================

    academic_year = data.get(
        "academic_year"
    )

    if not isinstance(
        academic_year,
        AcademicYear,
    ):

        raise ValidationError({
            "academic_year":
                "Invalid AcademicYear object."
        })

    # ========================================================
    # VERIFY CLASS → LEVEL
    # ========================================================

    class_level = getattr(
        school_class,
        "level",
        None,
    )

    if class_level:

        if class_level.pk != level.pk:

            raise ValidationError({
                "level":
                    f"Class '{school_class}' "
                    f"belongs to level "
                    f"'{class_level}', "
                    f"not '{level}'."
            })

    # ========================================================
    # VERIFY SECTION → CLASS
    # ========================================================

    section_class = getattr(
        section,
        "school_class",
        None,
    )

    if section_class:

        if section_class.pk != school_class.pk:

            raise ValidationError({
                "section":
                    f"Section '{section}' "
                    f"does not belong to "
                    f"class '{school_class}'."
            })

    # ========================================================
    # GENERATE PASSWORD
    # ========================================================

    # IMPORTANT:
    # This comes from:
    #
    # apps/core/utils/password_generator.py
    #
    raw_password = generate_password()

    # ========================================================
    # CREATE USER + STUDENT ATOMICALLY
    # ========================================================

    with transaction.atomic():

        # ----------------------------------------------------
        # Student User
        # ----------------------------------------------------

        student_user = User(
            username=data[
                "username"
            ],

            email=data[
                "email"
            ],

            first_name=data[
                "first_name"
            ],

            last_name=data[
                "last_name"
            ],

            role="student",

            must_change_password=True,

            raw_password=raw_password,
        )

        # Hash password.
        student_user.set_password(
            raw_password
        )

        student_user.save()

        # ----------------------------------------------------
        # Student profile
        # ----------------------------------------------------

        student = Student(
            user=student_user,

            gender=data[
                "gender"
            ],

            date_of_birth=data[
                "date_of_birth"
            ],

            contact_no=data[
                "contact_no"
            ],

            address=data[
                "address"
            ],

            # IMPORTANT:
            # Actual Level model instance.
            level=level,

            # IMPORTANT:
            # Actual SchoolClass model instance.
            school_class=school_class,

            # IMPORTANT:
            # Actual Section model instance.
            section=section,

            faculty=data[
                "faculty"
            ],

            shift=data[
                "shift"
            ],

            roll_no=data[
                "roll_no"
            ],

            admission_date=data[
                "admission_date"
            ],

            # IMPORTANT:
            # Actual AcademicYear model instance.
            academic_year=academic_year,

            status=data[
                "status"
            ],
        )

        # IMPORTANT:
        #
        # DO NOT provide:
        #
        # student_id=...
        #
        # Student model generates it automatically.

        student.save()

        # ====================================================
        # PARENT ↔ STUDENT
        # ====================================================

        if parent:

            parent.students.add(
                student
            )

    # ========================================================
    # SEND STUDENT CREDENTIALS
    # ========================================================

    email_sent = send_account_credentials(
        request=request,
        user=student_user,
        raw_password=raw_password,
        role="student",
    )

    # ========================================================
    # RETURN
    # ========================================================

    return {
        "user": student_user,
        "student": student,
        "email_sent": email_sent,
    }


# ============================================================
# MAIN EXCEL IMPORT
# ============================================================

def process_student_excel_import(
    file_obj,
    request=None,
):
    """
    Main bulk student import service.

    Each Excel row is processed independently.

    One failed row does not stop other valid rows.
    """

    start_time = time.time()

    report = {
        "total_rows": 0,
        "imported": 0,
        "failed": 0,
        "skipped": 0,
        "duplicate": 0,

        "email_sent_students": 0,
        "email_failed_students": 0,

        "email_sent_parents": 0,
        "email_failed_parents": 0,

        "success_students": [],
        "failed_rows": [],

        "error_message": "",

        "execution_time": 0,
    }

    # ========================================================
    # LOAD EXCEL
    # ========================================================

    try:

        workbook = openpyxl.load_workbook(
            file_obj,
            data_only=True,
            read_only=True,
        )

    except Exception as exc:

        report[
            "error_message"
        ] = (
            "Unable to read Excel file: "
            f"{exc}"
        )

        return report

    worksheet = workbook.active

    rows = worksheet.iter_rows(
        values_only=True
    )

    # ========================================================
    # READ HEADER
    # ========================================================

    try:

        header_row = next(rows)

    except StopIteration:

        workbook.close()

        report[
            "error_message"
        ] = (
            "Excel file is empty."
        )

        return report

    headers = [
        normalize_lookup(
            header
        )
        for header in header_row
    ]

    # ========================================================
    # VALIDATE HEADERS
    # ========================================================

    try:

        validate_excel_headers(
            headers
        )

    except ValidationError as exc:

        workbook.close()

        report[
            "error_message"
        ] = validation_error_message(
            exc
        )

        return report

    # ========================================================
    # BUILD CACHE
    # ========================================================

    cache = build_import_cache()

    # ========================================================
    # DUPLICATE TRACKING
    # ========================================================

    seen_usernames = set()

    seen_emails = set()

    seen_roll_numbers = set()

    # ========================================================
    # PROCESS EVERY ROW
    # ========================================================

    for row_number, values in enumerate(
        rows,
        start=2,
    ):

        # ----------------------------------------------------
        # Convert Excel row into dictionary
        # ----------------------------------------------------

        row = {}

        for index, header in enumerate(
            headers
        ):

            row[header] = (
                values[index]
                if index < len(values)
                else None
            )

        # ----------------------------------------------------
        # Skip empty rows
        # ----------------------------------------------------

        if not any(
            clean_value(value)
            for value in values
        ):

            report[
                "skipped"
            ] += 1

            continue

        report[
            "total_rows"
        ] += 1

        # ====================================================
        # PROCESS ROW
        # ====================================================

        try:

            # ------------------------------------------------
            # Validate student
            # ------------------------------------------------

            student_data = (
                validate_student_row(
                    row=row,

                    cache=cache,

                    seen_usernames=(
                        seen_usernames
                    ),

                    seen_emails=(
                        seen_emails
                    ),

                    seen_roll_numbers=(
                        seen_roll_numbers
                    ),
                )
            )

            # ------------------------------------------------
            # Parent
            # ------------------------------------------------

            parent_result = (
                get_or_create_parent(
                    data=student_data,

                    cache=cache,

                    request=request,
                )
            )

            parent = (
                parent_result[
                    "parent"
                ]
            )

            # ------------------------------------------------
            # Parent email result
            # ------------------------------------------------

            if parent_result[
                "created"
            ]:

                if parent_result[
                    "email_sent"
                ]:

                    report[
                        "email_sent_parents"
                    ] += 1

                else:

                    report[
                        "email_failed_parents"
                    ] += 1

            # ------------------------------------------------
            # Student
            # ------------------------------------------------

            student_result = (
                create_student(
                    data=student_data,

                    parent=parent,

                    request=request,
                )
            )

            student = (
                student_result[
                    "student"
                ]
            )

            # ------------------------------------------------
            # Student email result
            # ------------------------------------------------

            if student_result[
                "email_sent"
            ]:

                report[
                    "email_sent_students"
                ] += 1

            else:

                report[
                    "email_failed_students"
                ] += 1

            # ------------------------------------------------
            # Success
            # ------------------------------------------------

            report[
                "imported"
            ] += 1

            report[
                "success_students"
            ].append(
                {
                    "student_id":
                        getattr(
                            student,
                            "student_id",
                            "",
                        ),

                    "name":
                        student.user
                        .get_full_name(),

                    "username":
                        student.user.username,

                    "email":
                        student.user.email,

                    "parent_email":
                        (
                            parent.user.email
                            if parent
                            and parent.user
                            else ""
                        ),

                    "parent_id":
                        getattr(
                            parent,
                            "parent_id",
                            "",
                        ),
                }
            )

        # ====================================================
        # VALIDATION ERROR
        # ====================================================

        except ValidationError as exc:

            report[
                "failed"
            ] += 1

            reason = (
                validation_error_message(
                    exc
                )
            )

            reason_lower = (
                reason.lower()
            )

            if any(
                word in reason_lower
                for word in [
                    "already exists",
                    "duplicated",
                    "duplicate",
                    "username",
                    "email",
                    "roll_no",
                ]
            ):

                report[
                    "duplicate"
                ] += 1

            report[
                "failed_rows"
            ].append(
                {
                    "row_num":
                        row_number,

                    "data":
                        row,

                    "reason":
                        reason,
                }
            )

        # ====================================================
        # UNEXPECTED ERROR
        # ====================================================

        except Exception as exc:

            report[
                "failed"
            ] += 1

            logger.exception(
                "Student import failed "
                "at Excel row %s",
                row_number,
            )

            report[
                "failed_rows"
            ].append(
                {
                    "row_num":
                        row_number,

                    "data":
                        row,

                    "reason":
                        (
                            "Unexpected error: "
                            f"{exc}"
                        ),
                }
            )

    # ========================================================
    # CLOSE WORKBOOK
    # ========================================================

    workbook.close()

    # ========================================================
    # EXECUTION TIME
    # ========================================================

    report[
        "execution_time"
    ] = round(
        time.time()
        - start_time,
        2,
    )

    return report


# ============================================================
# ANNOUNCEMENT NOTIFICATION & EMAIL DISPATCHER (ASYNC THREADED)
# ============================================================

import threading

def _send_emails_async(subject, message, from_email, email_list):
    """
    Background worker thread function that dispatches mass emails asynchronously via SMTP,
    preventing any lag or delay in the web browser page reload!
    """
    from django.core.mail import EmailMultiAlternatives, get_connection
    from django.conf import settings

    sender = getattr(settings, 'DEFAULT_FROM_EMAIL', getattr(settings, 'EMAIL_HOST_USER', 'rajeshkumartharu959@gmail.com'))

    try:
        connection = get_connection(fail_silently=False)
        connection.open()

        messages_to_send = []
        for recipient in email_list:
            msg = EmailMultiAlternatives(
                subject=subject,
                body=message,
                from_email=sender,
                to=[recipient],
                connection=connection
            )
            messages_to_send.append(msg)

        if messages_to_send:
            sent_count = connection.send_messages(messages_to_send)
            logger.info("Successfully sent %d announcement emails asynchronously via SMTP.", sent_count)

        connection.close()
    except Exception as exc:
        logger.exception("Failed to send announcement emails asynchronously: %s", exc)


def send_announcement_emails_and_notifications(announcement, request=None):
    """
    Creates in-app Notification entries synchronously (<10ms) and launches an 
    asynchronous background thread to send emails, ensuring INSTANT page reload (<0.2s).
    """
    from apps.core.models import Announcement, Notification

    target = announcement.target_audience
    school_class = announcement.school_class

    recipient_users = set()

    # 1. Teachers
    if target in [Announcement.AUDIENCE_ALL, Announcement.AUDIENCE_TEACHERS]:
        teachers = User.objects.filter(role='teacher', is_active=True)
        recipient_users.update(teachers)

    # 2. Students
    if target in [Announcement.AUDIENCE_ALL, Announcement.AUDIENCE_STUDENTS]:
        students_qs = Student.objects.filter(status='active', user__is_active=True)
        if school_class:
            students_qs = students_qs.filter(school_class=school_class)
        student_users = User.objects.filter(id__in=students_qs.values_list('user_id', flat=True), is_active=True)
        recipient_users.update(student_users)

    # 3. Parents
    if target in [Announcement.AUDIENCE_ALL, Announcement.AUDIENCE_PARENTS]:
        if school_class:
            students_in_class = Student.objects.filter(school_class=school_class, status='active')
            parents_qs = Parent.objects.filter(students__in=students_in_class, user__is_active=True).distinct()
            parent_users = User.objects.filter(id__in=parents_qs.values_list('user_id', flat=True), is_active=True)
        else:
            parent_users = User.objects.filter(role='parent', is_active=True)
        recipient_users.update(parent_users)

    # Exclude sender from notifications
    if announcement.posted_by:
        recipient_users.discard(announcement.posted_by)

    if not recipient_users:
        return 0

    # Bulk create in-app Notification entries (takes <10ms)
    notifications_to_create = [
        Notification(
            user=u,
            title=f"📢 Announcement: {announcement.title}",
            message=announcement.content,
            notification_type=Notification.TYPE_ANNOUNCEMENT
        )
        for u in recipient_users
    ]
    Notification.objects.bulk_create(notifications_to_create)

    # Gather user emails and dispatch in background thread
    email_list = [u.email for u in recipient_users if u.email and '@' in u.email]
    if email_list:
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', getattr(settings, 'EMAIL_HOST_USER', 'noreply@smartschool.edu'))
        subject = f"📢 [SmartSchool Announcement] {announcement.title}"
        posted_by_name = announcement.posted_by.get_full_name() if announcement.posted_by else "School Administration"
        target_display = announcement.get_target_audience_display()
        if school_class:
            target_display += f" (Class {school_class.name})"

        message = f"""Hello,

A new official announcement has been published on SmartSchool ERP.

Title: {announcement.title}
Posted By: {posted_by_name}
Target Audience: {target_display}

--------------------------------------------------
{announcement.content}
--------------------------------------------------

Please log in to your SmartSchool portal to view all announcements and updates.

Regards,
SmartSchool Administration
"""
        # Launch background email thread for instant HTTP view response!
        email_thread = threading.Thread(
            target=_send_emails_async,
            args=(subject, message, from_email, email_list),
            daemon=True
        )
        email_thread.start()

    return len(recipient_users)