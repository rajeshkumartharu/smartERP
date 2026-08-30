from django.db import models
from django.conf import settings
from apps.academics.models import SchoolClass


class Announcement(models.Model):
    AUDIENCE_ALL = 'all'
    AUDIENCE_STUDENTS = 'students'
    AUDIENCE_TEACHERS = 'teachers'
    AUDIENCE_PARENTS = 'parents'

    AUDIENCE_CHOICES = (
        (AUDIENCE_ALL, 'All (Everyone)'),
        (AUDIENCE_STUDENTS, 'Students Only'),
        (AUDIENCE_TEACHERS, 'Teachers Only'),
        (AUDIENCE_PARENTS, 'Parents Only'),
    )

    title = models.CharField(max_length=255)
    content = models.TextField()
    target_audience = models.CharField(
        max_length=20,
        choices=AUDIENCE_CHOICES,
        default=AUDIENCE_ALL
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='announcements',
        help_text="Optional: restrict to a specific class"
    )
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='announcements'
    )
    is_pinned = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_pinned', '-created_at']
        verbose_name = 'Announcement'
        verbose_name_plural = 'Announcements'

    def __str__(self):
        return f"{self.title} ({self.get_target_audience_display()})"


class Notification(models.Model):
    """
    Model for user-specific activity & system notifications (leave approvals, alerts, announcements, etc.)
    """
    TYPE_SYSTEM = 'system'
    TYPE_LEAVE = 'leave'
    TYPE_ATTENDANCE = 'attendance'
    TYPE_MARKS = 'marks'
    TYPE_ANNOUNCEMENT = 'announcement'

    TYPE_CHOICES = (
        (TYPE_SYSTEM, 'System Alert'),
        (TYPE_LEAVE, 'Leave Request Alert'),
        (TYPE_ATTENDANCE, 'Attendance Alert'),
        (TYPE_MARKS, 'Academic Marks Alert'),
        (TYPE_ANNOUNCEMENT, 'Announcement Notice'),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='user_notifications',
        help_text="Recipient of the notification"
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=30,
        choices=TYPE_CHOICES,
        default=TYPE_SYSTEM
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'

    def __str__(self):
        return f"{self.user.username} - {self.title} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"

