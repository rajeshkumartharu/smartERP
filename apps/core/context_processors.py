from apps.core.models import Announcement


def announcements_processor(request):
    """
    Context processor to make recent announcements and notification counts
    available across all base templates for the notification bell dropdown.
    """
    if not hasattr(request, 'user') or not request.user.is_authenticated:
        return {
            'topbar_announcements': [],
            'topbar_announcements_count': 0,
        }

    try:
        user = request.user
        role = getattr(user, 'role', None)

        if user.is_staff or role == 'admin':
            qs = Announcement.objects.all()
        elif role == 'student':
            qs = Announcement.objects.filter(target_audience__in=['all', 'students'])
        elif role == 'teacher':
            qs = Announcement.objects.filter(target_audience__in=['all', 'teachers'])
        elif role == 'parent':
            qs = Announcement.objects.filter(target_audience__in=['all', 'parents'])
        else:
            qs = Announcement.objects.filter(target_audience='all')

        qs = qs.select_related('posted_by').order_by('-is_pinned', '-created_at')
        announcements_list = list(qs[:5])
        announcements_count = qs.count()

        return {
            'topbar_announcements': announcements_list,
            'topbar_announcements_count': announcements_count,
        }
    except Exception:
        return {
            'topbar_announcements': [],
            'topbar_announcements_count': 0,
        }
