import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from io import BytesIO


def generate_student_import_template():
    """
    Generate a styled openpyxl Workbook template for Bulk Student Import.
    Returns BytesIO buffer.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Student Import Template"

    headers = [
        "Student ID",
        "Admission Number",
        "Username",
        "First Name",
        "Last Name",
        "Gender",
        "Date of Birth",
        "Email",
        "Phone",
        "Address",
        "Academic Year",
        "Class",
        "Section",
        "Roll No",
        "Parent Email"
    ]

    # Write headers
    ws.append(headers)

    # Add sample guidance rows
    sample_rows = [
        [
            "STD0001",
            "ADM001",
            "aarav.sharma",
            "Aarav",
            "Sharma",
            "male",
            "2012-05-14",
            "aarav.sharma@example.com",
            "9841234567",
            "Kathmandu, Nepal",
            "2025/2026",
            "10",
            "A",
            "1",
            "parent.sharma@example.com"
        ],
        [
            "",
            "",
            "sita.adhikari",
            "Sita",
            "Adhikari",
            "female",
            "2013-08-20",
            "sita.adhikari@example.com",
            "9851234567",
            "Lalitpur, Nepal",
            "2025/2026",
            "9",
            "B",
            "2",
            ""
        ]
    ]

    for s_row in sample_rows:
        ws.append(s_row)

    # Formatting
    header_fill = PatternFill(start_color="1B2A4A", end_color="1B2A4A", fill_type="solid") # Navy dark
    header_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center")

    thin_border = Border(
        left=Side(style='thin', color='E4DCC7'),
        right=Side(style='thin', color='E4DCC7'),
        top=Side(style='thin', color='E4DCC7'),
        bottom=Side(style='thin', color='E4DCC7')
    )

    ws.row_dimensions[1].height = 28

    for col_num, col_name in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center

    # Column widths
    col_widths = {
        'A': 15, 'B': 18, 'C': 18, 'D': 16, 'E': 16,
        'F': 12, 'G': 15, 'H': 26, 'I': 16, 'J': 24,
        'K': 16, 'L': 12, 'M': 10, 'N': 10, 'O': 26
    }

    for col_letter, width in col_widths.items():
        ws.column_dimensions[col_letter].width = width

    # Border & alignment for sample data
    for row in ws.iter_rows(min_row=2, max_row=3, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border
            cell.alignment = align_left
            cell.font = Font(name="Arial", size=10)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def generate_failed_rows_excel(failed_rows):
    """
    Generate an openpyxl Workbook containing failed import rows with reasons.
    `failed_rows` is a list of dicts: {'row_num': int, 'data': dict, 'reason': str}
    Returns BytesIO buffer.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Failed Rows Report"

    headers = [
        "Original Row",
        "Student ID",
        "Admission Number",
        "Username",
        "First Name",
        "Last Name",
        "Gender",
        "Date of Birth",
        "Email",
        "Phone",
        "Address",
        "Academic Year",
        "Class",
        "Section",
        "Roll No",
        "Parent Email",
        "Reason for Failure"
    ]

    ws.append(headers)

    header_fill = PatternFill(start_color="C1502E", end_color="C1502E", fill_type="solid") # Danger Red
    header_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.row_dimensions[1].height = 28

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center

    reason_fill = PatternFill(start_color="F8E9E2", end_color="F8E9E2", fill_type="solid")
    reason_font = Font(name="Arial", size=10, bold=True, color="C1502E")

    for f_item in failed_rows:
        d = f_item.get('data', {})
        row = [
            f_item.get('row_num', ''),
            d.get('student_id', ''),
            d.get('student_id', ''), # Admission Number
            d.get('username', ''),
            d.get('first_name', ''),
            d.get('last_name', ''),
            d.get('gender', ''),
            d.get('date_of_birth', ''),
            d.get('email', ''),
            d.get('phone', ''),
            d.get('address', ''),
            d.get('academic_year', ''),
            d.get('class', ''),
            d.get('section', ''),
            d.get('roll_no', ''),
            d.get('parent_email', ''),
            f_item.get('reason', '')
        ]
        ws.append(row)

        curr_row = ws.max_row
        reason_cell = ws.cell(row=curr_row, column=17)
        reason_cell.fill = reason_fill
        reason_cell.font = reason_font

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
