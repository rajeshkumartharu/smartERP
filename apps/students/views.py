from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist

from apps.core.decorators import role_required
from apps.students.forms import StudentBulkImportForm
from apps.core.services import process_student_excel_import
from apps.core.utils.import_helpers import (
    generate_student_import_template,
    generate_failed_rows_excel
)


@role_required('student')
def student_dashboard(request):
    try:
        profile = request.user.student_profile
    except ObjectDoesNotExist:
        profile = None

    context = {
        'page_title': 'Student Dashboard',
        'profile': profile,
    }
    return render(request, 'dashboard/student_dashboard.html', context)


@role_required('admin')
def import_students(request):
    """
    Bulk Student Import View.
    Allows admin users to upload an Excel (.xlsx) file, validate and register
    students in bulk using the core student registration service.
    """
    report = None
    form = StudentBulkImportForm()

    if request.method == 'POST':
        form = StudentBulkImportForm(request.POST, request.FILES)
        if form.is_valid():
            excel_file = request.FILES['excel_file']
            try:
                report = process_student_excel_import(excel_file, request=request)

                if 'error_message' in report:
                    messages.error(request, report['error_message'])
                else:
                    # Save failed rows into session for Excel download
                    request.session['import_failed_rows'] = report.get('failed_rows', [])

                    imp = report['imported']
                    fail = report['failed']
                    tot = report['total_rows']

                    if imp > 0 and fail == 0:
                        messages.success(
                            request,
                            f"Successfully imported all {imp} student(s) in {report['execution_time']}s."
                        )
                    elif imp > 0 and fail > 0:
                        messages.warning(
                            request,
                            f"Import completed with warnings: {imp} imported, {fail} failed out of {tot} total row(s) in {report['execution_time']}s."
                        )
                    else:
                        messages.error(
                            request,
                            f"Import failed for all {fail} row(s). Please inspect the failure report below."
                        )
            except Exception as exc:
                messages.error(request, f"An error occurred while processing the file: {exc}")
        else:
            for error_list in form.errors.values():
                for error in error_list:
                    messages.error(request, error)

    context = {
        'page_title': 'Bulk Student Import',
        'form': form,
        'report': report,
    }
    return render(request, 'students/import_students.html', context)


@role_required('admin')
def download_student_import_template(request):
    """
    Generate and serve the dynamic Excel import template.
    """
    buffer = generate_student_import_template()
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="student_import_template.xlsx"'
    return response


@role_required('admin')
def download_failed_rows(request):
    """
    Generate and serve the failed rows Excel report from the latest import session.
    """
    failed_rows = request.session.get('import_failed_rows', [])
    if not failed_rows:
        messages.info(request, "No failed rows found from your recent import session.")
        return redirect('import_students')

    buffer = generate_failed_rows_excel(failed_rows)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="failed_students_import_report.xlsx"'
    return response
