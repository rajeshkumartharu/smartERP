from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect


def role_required(*roles):
    """
    Decorator that allows access only to authenticated users with one of the
    specified roles. Also forces a password change if must_change_password=True.

    Usage:
        @role_required('admin')
        @role_required('admin', 'teacher')   # multiple roles allowed
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            is_ajax = (
                request.headers.get("x-requested-with") == "XMLHttpRequest"
                or "application/json" in request.headers.get("accept", "")
                or request.content_type == "application/json"
            )

            # Force first-login password change
            if request.user.must_change_password:
                if is_ajax:
                    return JsonResponse({
                        "success": False,
                        "message": "Please change your temporary password before continuing."
                    }, status=403)
                messages.warning(
                    request,
                    "Please change your temporary password before continuing."
                )
                return redirect('change_password')

            # Role check (superusers and admin role have overarching access)
            allowed = request.user.role in roles or request.user.is_superuser or request.user.role == 'admin'

            if not allowed:
                if is_ajax:
                    return JsonResponse({
                        "success": False,
                        "message": "You are not authorized to perform this action."
                    }, status=403)
                messages.error(
                    request,
                    "You are not authorised to access this page."
                )
                return redirect('dashboard')

            return view_func(request, *args, **kwargs)

        return wrapper
    return decorator