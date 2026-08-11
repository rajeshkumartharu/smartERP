from django.shortcuts import render, redirect, get_object_or_404
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
from django.contrib import messages
from django.db import transaction
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.core.decorators import role_required
from apps.accounts.forms import (
    UserRegistrationForm,
    ChangePasswordForm,
    PasswordChangeRequestForm,
)
from apps.accounts.models import User, PasswordChangeRequest
from apps.core.utils.password_generator import generate_password

from apps.students.studentforms import StudentForm
from apps.teachers.teacherforms import TeacherForm
from apps.parents.parentforms import ParentForm

from apps.students.models import Student
from apps.teachers.models import Teacher
from apps.parents.models import Parent


# =============================================================================
# HELPERS
# =============================================================================

def _get_dashboard_url(role: str) -> str:
    """
    Return the URL name for the given role's dashboard.
    """
    return {
        "student": "student_dashboard",
        "teacher": "teacher_dashboard",
        "parent": "parent_dashboard",
        "admin": "admin_dashboard",
    }.get(role, "login")


def _registration_context(
    user_form,
    profile_form,
    students=None,
    errors=None
):
    """
    Build shared registration template context.
    """

    context = {
        "user_form": user_form,
        "profile_form": profile_form,
    }

    if students is not None:
        context["students"] = students

    if errors:
        context["errors"] = errors

    return context


def _create_user_and_profile(
    request,
    role,
    user_form,
    profile_form,
    notify=True
):
    """
    Create User + role-specific profile and send credentials email.

    Returns:
        (user, profile)
    """

    with transaction.atomic():

        raw_password = generate_password()

        user = user_form.save(commit=False)

        user.role = role
        user.email = user_form.cleaned_data["email"].lower()

        user.set_password(raw_password)

        # Temporary password
        user.raw_password = raw_password

        # Force password change on first login
        user.must_change_password = True

        user.save()

        profile = profile_form.save(commit=False)
        profile.user = user
        profile.save()

        # Parent many-to-many relationships
        if role == "parent":
            profile_form.save_m2m()

    # Send credentials only after successful DB transaction
    try:

        _send_credentials_email(
            request,
            user,
            raw_password,
            role
        )

        if notify:
            messages.success(
                request,
                f"{role.capitalize()} account for "
                f"'{user.get_full_name() or user.username}' "
                f"created successfully. "
                f"Credentials emailed to {user.email}."
            )

    except Exception as exc:

        messages.warning(
            request,
            f"{role.capitalize()} account created successfully, "
            f"but email could not be sent: {exc}"
        )

    return user, profile


def _send_credentials_email(
    request,
    user,
    raw_password,
    role
):
    """
    Send initial login credentials.
    """

    send_mail(
        subject="SmartSchool - Your Login Credentials",

        message=(
            f"Hello {user.get_full_name() or user.username},\n\n"
            f"Your {role.capitalize()} account has been created successfully.\n\n"
            f"Username : {user.username}\n"
            f"Password : {raw_password}\n\n"
            f"Please log in and change your password immediately.\n\n"
            f"Login URL: {request.build_absolute_uri('/accounts/')}\n\n"
            f"Regards,\n"
            f"SmartSchool Team"
        ),

        from_email=settings.EMAIL_HOST_USER,

        recipient_list=[user.email],

        fail_silently=False,
    )


# =============================================================================
# LOGIN / LOGOUT
# =============================================================================

def login_view(request):
    """
    Authenticate a user using username or email.

    If must_change_password=True, the user is redirected to the
    forced password-change page.
    """

    if request.user.is_authenticated:

        if request.user.is_superuser:
            return redirect("admin_dashboard")

        if request.user.must_change_password:
            return redirect("change_password")

        return redirect(
            _get_dashboard_url(request.user.role)
        )

    if request.method == "POST":

        identifier = request.POST.get(
            "username",
            ""
        ).strip()

        password = request.POST.get(
            "password",
            ""
        )

        remember_me = request.POST.get("remember_me")

        if not identifier or not password:

            messages.error(
                request,
                "Username/email and password are required."
            )

            return render(
                request,
                "auth/login.html",
                {
                    "identifier": identifier
                }
            )

        # -------------------------------------------------------------
        # Allow login using email
        # -------------------------------------------------------------

        username = identifier

        if "@" in identifier:

            try:

                username = User.objects.get(
                    email__iexact=identifier
                ).username

            except User.DoesNotExist:
                pass

        # -------------------------------------------------------------
        # Authenticate
        # -------------------------------------------------------------

        user = authenticate(
            request=request,
            username=username,
            password=password
        )

        if user is None:

            messages.error(
                request,
                "Invalid username/email or password."
            )

            return render(
                request,
                "auth/login.html",
                {
                    "identifier": identifier
                }
            )

        # -------------------------------------------------------------
        # Account status
        # -------------------------------------------------------------

        if not user.is_active:

            messages.error(
                request,
                "Your account has been deactivated. "
                "Contact the administrator."
            )

            return render(
                request,
                "auth/login.html",
                {
                    "identifier": identifier
                }
            )

        # -------------------------------------------------------------
        # Login
        # -------------------------------------------------------------

        login(request, user)

        # Remember me
        request.session.set_expiry(
            60 * 60 * 24 * 30
            if remember_me
            else 0
        )

        # -------------------------------------------------------------
        # FORCE PASSWORD CHANGE
        # -------------------------------------------------------------

        if user.must_change_password:

            messages.info(
                request,
                "Please change your password before continuing."
            )

            return redirect("change_password")

        # -------------------------------------------------------------
        # Normal dashboard
        # -------------------------------------------------------------

        return redirect(
            _get_dashboard_url(user.role)
        )

    return render(
        request,
        "auth/login.html"
    )


@login_required
def logout_view(request):
    """
    Log out the current user.
    """

    logout(request)

    messages.success(
        request,
        "You have been logged out successfully."
    )

    return redirect("login")


# =============================================================================
# PASSWORD CHANGE - FORCED PASSWORD CHANGE
# =============================================================================

@login_required
def change_password_view(request):
    """
    Change the user's password.

    This page is used ONLY when must_change_password=True.

    Example:
        Admin approves password request
                    ↓
        Temporary password generated
                    ↓
        must_change_password=True
                    ↓
        User logs in
                    ↓
        User reaches this page
                    ↓
        User creates permanent password
    """

    user = request.user

    # -------------------------------------------------------------
    # If password change is not required, don't allow direct access
    # -------------------------------------------------------------

    if not user.must_change_password:

        return redirect(
            _get_dashboard_url(user.role)
        )

    # -------------------------------------------------------------
    # IMPORTANT:
    # Pass the logged-in user to the form
    # -------------------------------------------------------------

    form = ChangePasswordForm(
        user=user,
        data=request.POST or None
    )

    if request.method == "POST" and form.is_valid():

        new_password = form.cleaned_data["new_password"]

        # ---------------------------------------------------------
        # Save new password
        # ---------------------------------------------------------

        user.set_password(new_password)

        # Password requirement completed
        user.must_change_password = False

        # Remove temporary plain-text password
        user.raw_password = ""

        user.save(
            update_fields=[
                "password",
                "must_change_password",
                "raw_password",
            ]
        )

        messages.success(
            request,
            "Password changed successfully. "
            "Please log in with your new password."
        )

        # ---------------------------------------------------------
        # Logout because set_password() invalidates the session
        # ---------------------------------------------------------

        logout(request)

        return redirect("login")

    return render(
        request,
        "auth/change_password.html",
        {
            "form": form
        }
    )


# =============================================================================
# PASSWORD CHANGE REQUEST - STUDENT / TEACHER / PARENT
# =============================================================================

@login_required
def request_password_change(request):
    """
    Allow Student, Teacher and Parent to request a password change.

    Admin does not need to submit a request.
    """

    user = request.user

    # -------------------------------------------------------------
    # Admin restriction
    # -------------------------------------------------------------

    if user.role == "admin" or user.is_superuser:

        messages.info(
            request,
            "Administrators can manage passwords directly."
        )

        return redirect("dashboard")

    # -------------------------------------------------------------
    # Check for existing pending request
    # -------------------------------------------------------------

    pending_request = (
        PasswordChangeRequest.objects
        .filter(
            user=user,
            status=PasswordChangeRequest.STATUS_PENDING
        )
        .first()
    )

    if pending_request:

        messages.info(
            request,
            "You already have a pending password change request."
        )

        return redirect(
            "password_request_status"
        )

    # -------------------------------------------------------------
    # POST
    # -------------------------------------------------------------

    if request.method == "POST":

        form = PasswordChangeRequestForm(
            request.POST
        )

        if form.is_valid():

            PasswordChangeRequest.objects.create(
                user=user,
                reason=form.cleaned_data.get("reason", ""),
                status=PasswordChangeRequest.STATUS_PENDING,
            )

            messages.success(
                request,
                "Your password change request has been "
                "sent to the administrator."
            )

            return redirect(
                "password_request_status"
            )

    else:

        form = PasswordChangeRequestForm()

    return render(
        request,
        "auth/request_password_change.html",
        {
            "form": form
        }
    )


# =============================================================================
# PASSWORD REQUEST STATUS - STUDENT / TEACHER / PARENT
# =============================================================================

@login_required
def password_request_status(request):
    """
    Display the user's latest password change request.
    """

    password_request = (
        PasswordChangeRequest.objects
        .select_related(
            "user",
            "reviewed_by"
        )
        .filter(
            user=request.user
        )
        .order_by(
            "-requested_at"
        )
        .first()
    )

    return render(
        request,
        "auth/password_request_status.html",
        {
            "password_request": password_request
        }
    )


# =============================================================================
# ADMIN - PASSWORD CHANGE REQUEST LIST
# =============================================================================

@role_required("admin")
def password_change_requests(request):
    """
    Admin page showing password change requests.
    """

    requests = (
        PasswordChangeRequest.objects
        .select_related(
            "user",
            "reviewed_by"
        )
        .order_by(
            "-requested_at"
        )
    )

    status = request.GET.get(
        "status"
    )

    valid_statuses = [
        PasswordChangeRequest.STATUS_PENDING,
        PasswordChangeRequest.STATUS_APPROVED,
        PasswordChangeRequest.STATUS_REJECTED,
    ]

    if status in valid_statuses:

        requests = requests.filter(
            status=status
        )

    return render(
        request,
        "auth/password_change_request.html",
        {
            "requests": requests,
            "status": status,
        }
    )


# =============================================================================
# ADMIN - APPROVE PASSWORD REQUEST
# =============================================================================

@role_required("admin")
def approve_password_change(request, request_id):
    """
    Approve a password-change request.

    A new temporary password is generated.
    The user must change it after logging in.
    """

    if request.method != "POST":

        return redirect(
            "password_change_requests"
        )

    # -------------------------------------------------------------
    # Retrieve request
    # -------------------------------------------------------------

    password_request = get_object_or_404(
        PasswordChangeRequest.objects.select_related("user"),
        id=request_id
    )

    # -------------------------------------------------------------
    # Prevent double approval
    # -------------------------------------------------------------

    if (
        password_request.status
        != PasswordChangeRequest.STATUS_PENDING
    ):

        messages.warning(
            request,
            "This request has already been processed."
        )

        return redirect(
            "password_change_requests"
        )

    user = password_request.user

    # -------------------------------------------------------------
    # Generate temporary password
    # -------------------------------------------------------------

    temporary_password = generate_password()

    # -------------------------------------------------------------
    # Update user + request atomically
    # -------------------------------------------------------------

    with transaction.atomic():

        user.set_password(
            temporary_password
        )

        user.must_change_password = True

        # Kept for compatibility with your current User model.
        # The value should be cleared after the user sets
        # their permanent password.
        user.raw_password = temporary_password

        user.save(
            update_fields=[
                "password",
                "must_change_password",
                "raw_password",
            ]
        )

        password_request.status = (
            PasswordChangeRequest.STATUS_APPROVED
        )

        password_request.reviewed_by = request.user

        password_request.reviewed_at = timezone.now()

        password_request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
            ]
        )

    # -------------------------------------------------------------
    # Send temporary password
    # -------------------------------------------------------------

    try:

        send_mail(
            subject="SmartSchool - Password Change Approved",

            message=(
                f"Hello {user.get_full_name() or user.username},\n\n"

                f"Your password change request has been "
                f"approved by the administrator.\n\n"

                f"Username : {user.username}\n"
                f"Temporary Password : {temporary_password}\n\n"

                f"Please log in using this temporary password.\n"
                f"You will be required to create a new password "
                f"after logging in.\n\n"

                f"Login URL: "
                f"{request.build_absolute_uri('/accounts/')}\n\n"

                f"Regards,\n"
                f"SmartSchool Team"
            ),

            from_email=settings.EMAIL_HOST_USER,

            recipient_list=[
                user.email
            ],

            fail_silently=False,
        )

        messages.success(
            request,
            f"Password request for '{user.username}' "
            f"approved successfully. "
            f"Temporary credentials were emailed."
        )

    except Exception as exc:

        messages.warning(
            request,
            f"Password approved, but email could not be sent: {exc}"
        )

    return redirect(
        "password_change_requests"
    )


# =============================================================================
# ADMIN - REJECT PASSWORD REQUEST
# =============================================================================

@role_required("admin")
def reject_password_change(request, request_id):
    """
    Reject a password-change request.
    """

    if request.method != "POST":

        return redirect(
            "password_change_requests"
        )

    password_request = get_object_or_404(
        PasswordChangeRequest,
        id=request_id
    )

    # -------------------------------------------------------------
    # Prevent double processing
    # -------------------------------------------------------------

    if (
        password_request.status
        != PasswordChangeRequest.STATUS_PENDING
    ):

        messages.warning(
            request,
            "This request has already been processed."
        )

        return redirect(
            "password_change_requests"
        )

    admin_note = request.POST.get(
        "admin_note",
        ""
    ).strip()

    # -------------------------------------------------------------
    # Update request
    # -------------------------------------------------------------

    password_request.status = (
        PasswordChangeRequest.STATUS_REJECTED
    )

    password_request.reviewed_by = request.user

    password_request.reviewed_at = timezone.now()

    password_request.admin_note = admin_note

    password_request.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "admin_note",
        ]
    )

    messages.success(
        request,
        f"Password change request for "
        f"'{password_request.user.username}' "
        f"has been rejected."
    )

    return redirect(
        "password_change_requests"
    )


# =============================================================================
# REGISTRATION - COMBINED STUDENT + GUARDIAN
# =============================================================================

@role_required("admin")
def register_student(request):
    """
    Admin-only: create a student account together with a guardian.

    The guardian can either:
        1. Be newly created
        2. Be selected from an existing guardian
    """

    from apps.academics.models import (
        Level,
        SchoolClass,
        Section,
        AcademicYear,
    )

    existing_parents = (
        Parent.objects
        .select_related("user")
        .order_by(
            "user__first_name",
            "user__last_name"
        )
    )

    levels = Level.objects.all()

    classes = (
        SchoolClass.objects
        .select_related("level")
        .all()
    )

    sections = (
        Section.objects
        .select_related("school_class")
        .all()
    )

    academic_years = AcademicYear.objects.all()

    def _blank_context(
        guardian_mode="new",
        **overrides
    ):

        context = {

            "user_form": UserRegistrationForm(
                prefix="student"
            ),

            "profile_form": StudentForm(
                prefix="student"
            ),

            "parent_user_form": UserRegistrationForm(
                prefix="parent"
            ),

            "parent_profile_form": ParentForm(
                prefix="parent"
            ),

            "parents": existing_parents,

            "guardian_mode": guardian_mode,

            "levels": levels,

            "classes": classes,

            "sections": sections,

            "academic_years": academic_years,
        }

        context.update(overrides)

        return context

    if request.method != "POST":

        return render(
            request,
            "auth/register_student.html",
            _blank_context()
        )

    guardian_mode = request.POST.get(
        "guardian_mode",
        "new"
    )

    student_user_form = UserRegistrationForm(
        request.POST,
        prefix="student"
    )

    student_profile_form = StudentForm(
        request.POST,
        request.FILES,
        prefix="student"
    )

    parent = None
    parent_user_form = None
    parent_profile_form = None

    if guardian_mode == "existing":

        parent_id = request.POST.get(
            "existing_parent"
        )

        if not parent_id:

            messages.error(
                request,
                "Please select a guardian to link, "
                "or switch to 'Create new guardian'."
            )

            return render(
                request,
                "auth/register_student.html",
                _blank_context(
                    guardian_mode=guardian_mode,
                    user_form=student_user_form,
                    profile_form=student_profile_form,
                )
            )

        parent = get_object_or_404(
            Parent,
            pk=parent_id
        )

    else:

        parent_user_form = UserRegistrationForm(
            request.POST,
            prefix="parent"
        )

        parent_profile_form = ParentForm(
            request.POST,
            request.FILES,
            prefix="parent"
        )

    forms_valid = (
        student_user_form.is_valid()
        and student_profile_form.is_valid()
        and (
            parent is not None
            or (
                parent_user_form.is_valid()
                and parent_profile_form.is_valid()
            )
        )
    )

    if not forms_valid:

        combined_errors = {}

        for prefix_label, form in (
            ("Student", student_user_form),
            ("Student profile", student_profile_form),
            ("Guardian", parent_user_form),
            ("Guardian profile", parent_profile_form),
        ):

            if form is None:
                continue

            for field, errs in form.errors.items():

                label = (
                    field
                    if field != "__all__"
                    else "General"
                )

                combined_errors[
                    f"{prefix_label} — {label}"
                ] = errs

        messages.error(
            request,
            "Please fix the errors highlighted below "
            "before submitting."
        )

        return render(
            request,
            "auth/register_student.html",
            _blank_context(
                guardian_mode=guardian_mode,
                user_form=student_user_form,
                profile_form=student_profile_form,
                parent_user_form=(
                    parent_user_form
                    or UserRegistrationForm(
                        prefix="parent"
                    )
                ),
                parent_profile_form=(
                    parent_profile_form
                    or ParentForm(
                        prefix="parent"
                    )
                ),
                error=combined_errors,
            )
        )

    try:

        with transaction.atomic():

            # -----------------------------------------------------
            # Student
            # -----------------------------------------------------

            student_user, student = (
                _create_user_and_profile(
                    request,
                    "student",
                    student_user_form,
                    student_profile_form,
                    notify=False,
                )
            )

            # -----------------------------------------------------
            # Guardian
            # -----------------------------------------------------

            if guardian_mode == "new":

                parent_user, parent = (
                    _create_user_and_profile(
                        request,
                        "parent",
                        parent_user_form,
                        parent_profile_form,
                        notify=False,
                    )
                )

            # -----------------------------------------------------
            # Link student and guardian
            # -----------------------------------------------------

            parent.students.add(
                student
            )

        messages.success(
            request,
            f"Student '{student.student_id}' created "
            f"successfully and linked to guardian "
            f"'{parent.parent_id}'. "
            f"Login credentials have been emailed."
        )

        return redirect(
            "register_student"
        )

    except Exception as exc:

        messages.error(
            request,
            f"Error creating accounts: {exc}"
        )

        return render(
            request,
            "auth/register_student.html",
            _blank_context(
                guardian_mode=guardian_mode,
                user_form=student_user_form,
                profile_form=student_profile_form,
                parent_user_form=(
                    parent_user_form
                    or UserRegistrationForm(
                        prefix="parent"
                    )
                ),
                parent_profile_form=(
                    parent_profile_form
                    or ParentForm(
                        prefix="parent"
                    )
                ),
            )
        )


# =============================================================================
# REGISTER PARENT
# =============================================================================

@role_required("admin")
def register_parent(request):
    """
    Admin-only: register an additional guardian.
    """

    students = (
        Student.objects
        .select_related("user")
        .all()
    )

    if request.method == "POST":

        user_form = UserRegistrationForm(
            request.POST
        )

        profile_form = ParentForm(
            request.POST,
            request.FILES
        )

        if (
            user_form.is_valid()
            and profile_form.is_valid()
        ):

            try:

                _create_user_and_profile(
                    request,
                    role="parent",
                    user_form=user_form,
                    profile_form=profile_form,
                )

                messages.success(
                    request,
                    "Parent registered successfully!"
                )

                return redirect(
                    "register_parent"
                )

            except Exception as exc:

                messages.error(
                    request,
                    f"Error: {exc}"
                )

    else:

        user_form = UserRegistrationForm()
        profile_form = ParentForm()

    return render(
        request,
        "auth/register_parent.html",
        _registration_context(
            user_form,
            profile_form,
            students
        )
    )


# =============================================================================
# REGISTER TEACHER
# =============================================================================

@role_required("admin")
def register_teacher(request):
    """
    Admin-only: create teacher account.
    """

    if request.method == "POST":

        user_form = UserRegistrationForm(
            request.POST
        )

        profile_form = TeacherForm(
            request.POST,
            request.FILES
        )

        if (
            user_form.is_valid()
            and profile_form.is_valid()
        ):

            try:

                _create_user_and_profile(
                    request,
                    "teacher",
                    user_form,
                    profile_form,
                )

                return redirect(
                    "register_teacher"
                )

            except Exception as exc:

                messages.error(
                    request,
                    f"Error creating teacher account: {exc}"
                )

        else:

            combined_errors = {}

            for prefix_label, form in (
                ("User", user_form),
                ("Teacher profile", profile_form),
            ):

                for field, errs in form.errors.items():

                    label = (
                        field
                        if field != "__all__"
                        else "General"
                    )

                    combined_errors[
                        f"{prefix_label} — {label}"
                    ] = errs

            messages.error(
                request,
                "Please fix the errors highlighted below "
                "before submitting."
            )

            return render(
                request,
                "auth/register_teacher.html",
                {
                    "user_form": user_form,
                    "profile_form": profile_form,
                    "error": combined_errors,
                }
            )

    return render(
        request,
        "auth/register_teacher.html",
        _registration_context(
            UserRegistrationForm(),
            TeacherForm()
        )
    )


# =============================================================================
# DASHBOARD DISPATCHER
# =============================================================================

@login_required
def dashboard(request):
    """
    Redirect authenticated users to their role dashboard.

    Users with must_change_password=True cannot access the dashboard.
    """

    if request.user.must_change_password:

        return redirect(
            "change_password"
        )

    if request.user.is_superuser:

        return redirect(
            "admin_dashboard"
        )

    return redirect(
        request.user.get_dashboard_url_name()
    )


# =============================================================================
# ADMIN - USER MANAGEMENT
# =============================================================================

@role_required("admin")
def user_list_view(request):
    """
    List all users with optional role filter.
    """

    role_filter = request.GET.get(
        "role",
        ""
    )

    users = (
        User.objects
        .all()
        .order_by("-date_joined")
    )

    if role_filter in dict(
        User.role_choices
    ):

        users = users.filter(
            role=role_filter
        )

    context = {
        "page_title": "User Management",
        "users": users,
        "role_filter": role_filter,
        "role_choices": User.role_choices,
    }

    return render(
        request,
        "accounts/user_list.html",
        context
    )


@role_required("admin")
def toggle_user_status(request, user_id):
    """
    Toggle user's active status.
    """

    if request.method == "POST":

        target_user = get_object_or_404(
            User,
            pk=user_id
        )

        if target_user == request.user:

            messages.error(
                request,
                "You cannot deactivate your own account."
            )

        else:

            target_user.is_active = (
                not target_user.is_active
            )

            target_user.save(
                update_fields=[
                    "is_active"
                ]
            )

            status_label = (
                "activated"
                if target_user.is_active
                else "deactivated"
            )

            messages.success(
                request,
                f"User '{target_user.username}' "
                f"has been {status_label}."
            )

    return redirect(
        "user_list"
    )


# =============================================================================
# ADMIN - DIRECT PASSWORD RESET
# =============================================================================

@role_required("admin")
def reset_user_password(request, user_id):
    """
    Admin directly resets a user's password.

    The user will be forced to create a new password after login.
    """

    if request.method == "POST":

        target_user = get_object_or_404(
            User,
            pk=user_id
        )

        new_password = generate_password()

        target_user.set_password(
            new_password
        )

        target_user.raw_password = new_password

        target_user.must_change_password = True

        target_user.save(
            update_fields=[
                "password",
                "raw_password",
                "must_change_password",
            ]
        )

        try:

            send_mail(
                subject="SmartSchool - Password Reset",

                message=(
                    f"Hello "
                    f"{target_user.get_full_name() or target_user.username},\n\n"

                    f"Your password has been reset "
                    f"by the administrator.\n\n"

                    f"Username : {target_user.username}\n"
                    f"Temporary Password : {new_password}\n\n"

                    f"Please log in and change your password "
                    f"immediately.\n\n"

                    f"Login URL: "
                    f"{request.build_absolute_uri('/accounts/')}\n\n"

                    f"Regards,\n"
                    f"SmartSchool Team"
                ),

                from_email=settings.EMAIL_HOST_USER,

                recipient_list=[
                    target_user.email
                ],

                fail_silently=False,
            )

            messages.success(
                request,
                f"Password reset for "
                f"'{target_user.username}'. "
                f"Temporary credentials emailed."
            )

        except Exception as exc:

            messages.warning(
                request,
                f"Password reset successfully, "
                f"but email failed: {exc}"
            )

    return redirect(
        "user_list"
    )
