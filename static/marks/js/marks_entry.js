document.addEventListener("DOMContentLoaded", function () {

    /* =====================================================
       CONFIG & ENDPOINTS
    ====================================================== */

    const config = window.MARKS_ENTRY_CONFIG || {};
    const LOAD_STUDENTS_URL = config.loadStudentsUrl || "";
    const SAVE_MARKS_URL = config.saveMarksUrl || "";

    if (!LOAD_STUDENTS_URL || !SAVE_MARKS_URL) {
        console.error(
            "marks_entry.js: MARKS_ENTRY_CONFIG is missing loadStudentsUrl " +
            "or saveMarksUrl. Check that window.MARKS_ENTRY_CONFIG is set " +
            "BEFORE this script tag runs, and that the {% url %} tags in " +
            "the template resolve without error."
        );
    }


    /* =====================================================
       ELEMENTS
    ====================================================== */

    const academicYear = document.getElementById("academic_year");
    const level = document.getElementById("level");
    const schoolClass = document.getElementById("school_class");
    const section = document.getElementById("section");
    const subject = document.getElementById("subject");
    const examTerminal = document.getElementById("exam_terminal");

    const loadStudentsBtn = document.getElementById("loadStudentsBtn");
    const loadStudentsText = document.getElementById("loadStudentsText");
    const loadStudentsIcon = document.getElementById("loadStudentsIcon");
    const loadingIcon = document.getElementById("loadingIcon");

    const resetBtn = document.getElementById("resetBtn");
    const messageContainer = document.getElementById("messageContainer");
    const studentsContainer = document.getElementById("studentsContainer");

    // Hidden teacher name from template
    const teacherNameEl = document.getElementById("teacherName");


    /* =====================================================
       SUBJECT META
    ====================================================== */

    let subjectMeta = {
        full_marks: 100,
        theory_full_marks: 75,
        practical_full_marks: 25,
        has_practical: true,
    };


    /* =====================================================
       MESSAGE
    ====================================================== */

    function showMessage(message, type = "error") {
        if (!messageContainer) return;
        messageContainer.classList.remove("hidden");
        messageContainer.className = "mb-5 rounded-xl border px-5 py-4 text-sm";
        if (type === "success") {
            messageContainer.classList.add("border-green-200", "bg-green-50", "text-green-700");
        } else if (type === "warning") {
            messageContainer.classList.add("border-yellow-200", "bg-yellow-50", "text-yellow-700");
        } else {
            messageContainer.classList.add("border-red-200", "bg-red-50", "text-red-700");
        }
        messageContainer.textContent = message;
    }

    function hideMessage() {
        if (!messageContainer) return;
        messageContainer.classList.add("hidden");
        messageContainer.textContent = "";
    }


    /* =====================================================
       HIDE SELECT OPTIONS (unchanged)
    ====================================================== */

    function hideOptions(select) {
        if (!select) return;
        Array.from(select.options).forEach(function (option, index) {
            if (index !== 0) {
                option.hidden = true;
            }
        });
    }


    /* =====================================================
       LEVEL CHANGE
    ====================================================== */

    if (level) {
        level.addEventListener("change", function () {
            const selectedLevel = String(this.value || "");
            if (schoolClass) {
                schoolClass.value = "";
                schoolClass.disabled = !selectedLevel;
            }
            if (section) {
                section.value = "";
                section.disabled = true;
                if (section.options[0]) {
                    section.options[0].text = "Select Class First";
                }
                hideOptions(section);
            }
            if (subject) {
                subject.value = "";
                subject.disabled = !selectedLevel;
            }
            if (schoolClass) {
                Array.from(schoolClass.options).forEach(function (option, index) {
                    if (index === 0) return;
                    const optionLevel = String(option.dataset.levelId || "");
                    option.hidden = optionLevel !== selectedLevel;
                });
                if (schoolClass.options[0]) {
                    schoolClass.options[0].text = selectedLevel ? "Select Class" : "Select Level First";
                }
            }
            if (subject) {
                Array.from(subject.options).forEach(function (option, index) {
                    if (index === 0) return;
                    const optionLevel = String(option.dataset.levelId || "");
                    option.hidden = optionLevel !== selectedLevel;
                });
                if (subject.options[0]) {
                    subject.options[0].text = selectedLevel ? "Select Subject" : "Select Level First";
                }
            }
            if (studentsContainer) {
                studentsContainer.classList.add("hidden");
                studentsContainer.innerHTML = "";
            }
            hideMessage();
        });
    }


    /* =====================================================
       CLASS CHANGE
    ====================================================== */

    if (schoolClass) {
        schoolClass.addEventListener("change", function () {
            const selectedClass = String(this.value || "");
            if (section) {
                section.value = "";
                section.disabled = !selectedClass;
                hideOptions(section);
                Array.from(section.options).forEach(function (option, index) {
                    if (index === 0) return;
                    const optionClass = String(option.dataset.classId || "");
                    option.hidden = optionClass !== selectedClass;
                });
                if (section.options[0]) {
                    section.options[0].text = selectedClass ? "Select Section" : "Select Class First";
                }
            }
            if (studentsContainer) {
                studentsContainer.classList.add("hidden");
                studentsContainer.innerHTML = "";
            }
            hideMessage();
        });
    }


    /* =====================================================
       SUBJECT CHANGE
    ====================================================== */

    if (subject) {
        subject.addEventListener("change", function () {
            if (studentsContainer) {
                studentsContainer.classList.add("hidden");
                studentsContainer.innerHTML = "";
            }
            hideMessage();
        });
    }


    /* =====================================================
       RESET
    ====================================================== */

    if (resetBtn) {
        resetBtn.addEventListener("click", function () {
            if (academicYear) academicYear.value = "";
            if (level) level.value = "";
            if (schoolClass) {
                schoolClass.value = "";
                schoolClass.disabled = true;
                if (schoolClass.options[0]) {
                    schoolClass.options[0].text = "Select Level First";
                }
                hideOptions(schoolClass);
            }
            if (section) {
                section.value = "";
                section.disabled = true;
                if (section.options[0]) {
                    section.options[0].text = "Select Class First";
                }
                hideOptions(section);
            }
            if (subject) {
                subject.value = "";
                subject.disabled = true;
                if (subject.options[0]) {
                    subject.options[0].text = "Select Level First";
                }
                hideOptions(subject);
            }
            if (examTerminal) examTerminal.value = "";
            if (studentsContainer) {
                studentsContainer.innerHTML = "";
                studentsContainer.classList.add("hidden");
            }
            hideMessage();
        });
    }


    /* =====================================================
       CSRF TOKEN
    ====================================================== */

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== "") {
            const cookies = document.cookie.split(";");
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === name + "=") {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }


    /* =====================================================
       VALIDATION
    ====================================================== */

    function validateFilters() {
        if (!academicYear || !academicYear.value) {
            return { valid: false, element: academicYear, message: "Academic Year is required." };
        }
        if (!level || !level.value) {
            return { valid: false, element: level, message: "Please select a level." };
        }
        if (!schoolClass || !schoolClass.value) {
            return { valid: false, element: schoolClass, message: "Class is required." };
        }
        if (!section || !section.value) {
            return { valid: false, element: section, message: "Section is required." };
        }
        if (!subject || !subject.value) {
            return { valid: false, element: subject, message: "Subject is required." };
        }
        if (!examTerminal || !examTerminal.value) {
            return { valid: false, element: examTerminal, message: "Exam Terminal is required." };
        }
        return { valid: true };
    }


    /* =====================================================
       LOADING STATE
    ====================================================== */

    function setLoadingState(isLoading) {
        if (loadStudentsBtn) loadStudentsBtn.disabled = isLoading;
        if (resetBtn) resetBtn.disabled = isLoading;
        if (isLoading) {
            if (loadStudentsIcon) loadStudentsIcon.classList.add("hidden");
            if (loadingIcon) loadingIcon.classList.remove("hidden");
            if (loadStudentsText) loadStudentsText.textContent = "Loading Students...";
        } else {
            if (loadStudentsIcon) loadStudentsIcon.classList.remove("hidden");
            if (loadingIcon) loadingIcon.classList.add("hidden");
            if (loadStudentsText) loadStudentsText.textContent = "Load Students";
        }
    }


    /* =====================================================
       LOAD STUDENTS
    ====================================================== */

    if (loadStudentsBtn) {
        loadStudentsBtn.addEventListener("click", async function () {
            hideMessage();
            const validation = validateFilters();
            if (!validation.valid) {
                showMessage(validation.message);
                if (validation.element) validation.element.focus();
                return;
            }
            if (!LOAD_STUDENTS_URL) {
                showMessage("Load Students URL is not configured.");
                return;
            }

            setLoadingState(true);

            const params = new URLSearchParams();
            params.set("academic_year", academicYear.value);
            params.set("level", level.value);
            params.set("school_class", schoolClass.value);
            params.set("section", section.value);
            params.set("subject", subject.value);
            params.set("exam_terminal", examTerminal.value);

            const requestUrl = LOAD_STUDENTS_URL + "?" + params.toString();
            console.log("Loading students:", requestUrl);

            try {
                const response = await fetch(requestUrl, {
                    method: "GET",
                    credentials: "same-origin",
                    headers: {
                        "Accept": "application/json",
                        "X-Requested-With": "XMLHttpRequest",
                    },
                });

                const contentType = response.headers.get("content-type") || "";
                const responseText = await response.text();

                if (!contentType.toLowerCase().includes("application/json")) {
                    console.error("Server returned non-JSON:", responseText);
                    if (response.status === 403) throw new Error("You are not authorized to load students.");
                    if (response.status === 404) throw new Error("The student loading URL was not found.");
                    if (response.status >= 500) throw new Error("Django returned HTTP 500 while loading students. Check the terminal.");
                    throw new Error("The server returned HTML instead of JSON.");
                }

                let data;
                try {
                    data = JSON.parse(responseText);
                } catch (jsonError) {
                    console.error("Invalid JSON response:", responseText);
                    throw new Error("The server returned invalid JSON.");
                }

                if (!response.ok) {
                    throw new Error(data.message || `Server returned HTTP ${response.status}.`);
                }
                if (!data.success) {
                    throw new Error(data.message || "Unable to load students.");
                }

                // Store subject meta
                if (data.subject_meta) {
                    subjectMeta = {
                        full_marks: Number(data.subject_meta.full_marks) || 100,
                        theory_full_marks: Number(data.subject_meta.theory_full_marks) || 75,
                        practical_full_marks: Number(data.subject_meta.practical_full_marks) || 25,
                        has_practical: Boolean(data.subject_meta.has_practical),
                    };
                }

                // Build summary object
                const summary = {
                    teacher_name: data.teacher_name || teacherNameEl?.textContent || '',
                    terminal_label: data.terminal_label || examTerminal.options[examTerminal.selectedIndex]?.text || '',
                    academic_year: data.academic_year_name || academicYear.options[academicYear.selectedIndex]?.text || '',
                    class_name: data.class_name || schoolClass.options[schoolClass.selectedIndex]?.text || '',
                    section_name: data.section_name || section.options[section.selectedIndex]?.text || '',
                    subject_name: data.subject_name || subject.options[subject.selectedIndex]?.text || '',
                };

                renderStudents(data.students || [], summary);

                if (studentsContainer) {
                    studentsContainer.classList.remove("hidden");
                }

                if ((data.count || 0) === 0) {
                    showMessage("No active students were found for the selected criteria.", "warning");
                } else {
                    showMessage(`${data.count} student(s) loaded successfully.`, "success");
                }

            } catch (error) {
                console.error("Teacher marks load error:", error);
                if (studentsContainer) {
                    studentsContainer.innerHTML = "";
                    studentsContainer.classList.add("hidden");
                }
                showMessage(error.message || "Something went wrong while loading students.");
            } finally {
                setLoadingState(false);
            }
        });
    }


    /* =====================================================
       HTML ESCAPE
    ====================================================== */

    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }


    /* =====================================================
       NUMBER
    ====================================================== */

    function numberValue(value) {
        const number = parseFloat(value);
        if (Number.isNaN(number) || number < 0) return 0;
        return number;
    }


    /* =====================================================
       GRADE & GPA (used for calculation)
    ====================================================== */

    function calculateGrade(percentage) {
        if (percentage >= 90) return "A+";
        if (percentage >= 80) return "A";
        if (percentage >= 70) return "B+";
        if (percentage >= 60) return "B";
        if (percentage >= 50) return "C+";
        if (percentage >= 40) return "C";
        if (percentage >= 30) return "D";
        return "F";
    }

    function calculateGPA(percentage) {
        let gpa = 0;
        if (percentage >= 90) gpa = 4.00;
        else if (percentage >= 80) gpa = 3.60;
        else if (percentage >= 70) gpa = 3.20;
        else if (percentage >= 60) gpa = 2.80;
        else if (percentage >= 50) gpa = 2.40;
        else if (percentage >= 40) gpa = 2.00;
        else if (percentage >= 30) gpa = 1.60;
        else if (percentage >= 20) gpa = 0.80;
        else gpa = 0.00;
        return Math.min(4.00, Math.max(0, gpa));
    }


    /* =====================================================
       RENDER STUDENTS – UPDATED
    ====================================================== */

    function renderStudents(students, summary) {
        if (!studentsContainer) return;
        if (!Array.isArray(students)) students = [];

        // Build summary header
        const summaryHtml = `
            <div class="mb-4 rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm">
                <div class="grid grid-cols-2 gap-2 md:grid-cols-4">
                    <div><span class="font-semibold text-gray-600">Teacher:</span> ${escapeHtml(summary.teacher_name || '-')}</div>
                    <div><span class="font-semibold text-gray-600">Terminal Exam:</span> ${escapeHtml(summary.terminal_label || '-')}</div>
                    <div><span class="font-semibold text-gray-600">Academic Year:</span> ${escapeHtml(summary.academic_year || '-')}</div>
                    <div><span class="font-semibold text-gray-600">Class:</span> ${escapeHtml(summary.class_name || '-')} (${escapeHtml(summary.section_name || '-')})</div>
                    <div><span class="font-semibold text-gray-600">Subject:</span> ${escapeHtml(summary.subject_name || '-')}</div>
                </div>
            </div>
        `;

        if (!students.length) {
            studentsContainer.innerHTML = `
                ${summaryHtml}
                <div class="rounded-2xl border border-yellow-200 bg-yellow-50 p-8 text-center">
                    <div class="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-yellow-100">
                        <svg class="h-6 w-6 text-yellow-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                                d="M12 9v4m0 4h.01 M10.29 3.86L1.82 18 a2 2 0 001.71 3h16.94 a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
                        </svg>
                    </div>
                    <h3 class="mt-4 text-lg font-semibold text-yellow-800">No Students Found</h3>
                    <p class="mt-2 text-sm text-yellow-700">
                        No active students were found for the selected academic year, class and section.
                    </p>
                </div>
            `;
            return;
        }

        let rows = "";

        students.forEach(function (student, index) {
            const studentId = student.student_code || student.student_id || "";
            const theory = numberValue(student.theory_marks);
            const practical = numberValue(student.practical_marks);
            const total = theory + practical;
            const percentage = subjectMeta.full_marks > 0 ? (total / subjectMeta.full_marks) * 100 : 0;
            const gpa = numberValue(student.gpa) || calculateGPA(percentage);

            rows += `
                <tr class="student-row border-b border-gray-200 hover:bg-gray-50 transition"
                    data-student-id="${escapeHtml(student.student_id)}"
                    data-mark-id="${student.mark_id || ''}">
                    <td class="whitespace-nowrap px-4 py-4 text-sm text-gray-500">${index + 1}</td>
                    <td class="whitespace-nowrap px-4 py-4 text-sm font-medium text-gray-800 student-code-cell">${escapeHtml(studentId)}</td>
                    <td class="min-w-[180px] px-4 py-4 student-name-cell">
                        <div class="font-semibold text-gray-800">${escapeHtml(student.full_name || student.name || "-")}</div>
                    </td>
                    <td class="px-4 py-4">
                        <input type="number" min="0" step="0.01" value="${theory}"
                            class="theory-input w-24 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm
                                   focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100">
                    </td>
                    <td class="px-4 py-4">
                        <input type="number" min="0" step="0.01" value="${practical}"
                            class="practical-input w-24 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm
                                   focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100">
                    </td>
                    <td class="total-cell px-4 py-4 text-sm font-semibold text-gray-800">${total.toFixed(2)}</td>
                    <td class="gpa-cell px-4 py-4 text-sm font-bold text-blue-700">${gpa.toFixed(2)}</td>
                    <td class="px-4 py-4">
                        <input type="text" value="${escapeHtml(student.remarks || '')}" placeholder="Remark"
                            class="remark-input w-40 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm
                                   focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100">
                    </td>
                    <td class="px-4 py-4 text-center whitespace-nowrap">
                        <button type="button" class="delete-mark-btn text-red-600 hover:text-red-800 p-1.5 rounded-lg hover:bg-red-50 transition"
                            title="Clear/Delete Marks"
                            data-mark-id="${student.mark_id || ''}"
                            data-student-name="${escapeHtml(student.full_name || student.name || '')}">
                            <svg class="w-5 h-5 inline-block" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                            </svg>
                        </button>
                    </td>
                </tr>
            `;
        });

        studentsContainer.innerHTML = `
            ${summaryHtml}
            <div class="overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
                <div class="flex flex-col gap-4 border-b border-gray-200 p-5 md:flex-row md:items-center md:justify-between">
                    <div>
                        <h2 class="text-lg font-semibold text-gray-800">Student Marks</h2>
                        <p class="mt-1 text-sm text-gray-500">
                            Enter theory and practical marks. Total and GPA are calculated automatically.
                        </p>
                    </div>
                    <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
                        <div class="relative">
                            <input type="text" id="studentSearchInput" placeholder="Search student..."
                                class="w-full sm:w-64 rounded-lg border border-gray-300 bg-white pl-9 pr-4 py-2 text-sm
                                       focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100">
                            <svg class="absolute left-3 top-2.5 h-4 w-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                            </svg>
                        </div>
                        <div class="rounded-lg bg-blue-50 px-4 py-2 text-sm font-semibold text-blue-700 whitespace-nowrap text-center">
                            ${students.length} Students
                        </div>
                    </div>
                </div>
                <div class="overflow-x-auto">
                    <table class="min-w-full">
                        <thead class="bg-gray-50">
                            <tr>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">#</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">Student ID</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">Student Name</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">Theory Marks</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">Practical Marks</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">Total</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">GPA</th>
                                <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-semibold uppercase text-gray-500">Remarks</th>
                                <th class="whitespace-nowrap px-4 py-3 text-center text-xs font-semibold uppercase text-gray-500">Actions</th>
                            </tr>
                        </thead>
                        <tbody id="studentTableBody">${rows}</tbody>
                    </table>
                </div>
                <div class="flex flex-col gap-3 border-t border-gray-200 bg-gray-50 p-5 sm:flex-row sm:items-center sm:justify-between">
                    <div class="text-sm text-gray-500">
                        <span class="font-semibold text-gray-700">${students.length}</span> student(s) loaded
                    </div>
                    <button type="button" id="saveMarksBtn"
                        class="inline-flex items-center justify-center gap-2 rounded-lg bg-green-600 px-5 py-2.5 text-sm font-semibold text-white
                                transition hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-300
                                disabled:cursor-not-allowed disabled:opacity-50">
                        <svg class="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
                        </svg>
                        Save Marks
                    </button>
                </div>
            </div>
        `;

        attachMarkEvents();
        attachSaveEvent();
        attachSearchEvent();
        attachDeleteEvents();
    }


    /* =====================================================
       SEARCH FILTER EVENT
    ====================================================== */

    function attachSearchEvent() {
        const searchInput = document.getElementById("studentSearchInput");
        if (!searchInput) return;
        searchInput.addEventListener("input", function () {
            const query = this.value.toLowerCase().trim();
            const rows = studentsContainer.querySelectorAll("#studentTableBody .student-row");
            rows.forEach(function (row) {
                const codeCell = row.querySelector(".student-code-cell");
                const nameCell = row.querySelector(".student-name-cell");
                const codeText = codeCell ? codeCell.textContent.toLowerCase() : "";
                const nameText = nameCell ? nameCell.textContent.toLowerCase() : "";

                if (codeText.includes(query) || nameText.includes(query)) {
                    row.style.display = "";
                } else {
                    row.style.display = "none";
                }
            });
        });
    }


    /* =====================================================
       DELETE MARKS EVENT
    ====================================================== */

    function attachDeleteEvents() {
        if (!studentsContainer) return;
        const deleteBtns = studentsContainer.querySelectorAll(".delete-mark-btn");
        deleteBtns.forEach(function (btn) {
            btn.addEventListener("click", async function () {
                const row = this.closest(".student-row");
                const markId = this.dataset.markId || row.dataset.markId;
                const studentName = this.dataset.studentName || "this student";

                if (!confirm(`Are you sure you want to clear/delete marks for ${studentName}?`)) {
                    return;
                }

                if (markId) {
                    const deleteUrlTemplate = config.deleteMarkUrlTemplate || "";
                    const deleteUrl = deleteUrlTemplate.replace("0", markId);

                    try {
                        const response = await fetch(deleteUrl, {
                            method: "POST",
                            headers: {
                                "X-CSRFToken": getCookie("csrftoken"),
                                "X-Requested-With": "XMLHttpRequest",
                            },
                        });
                        const data = await response.json();
                        if (!response.ok || !data.success) {
                            throw new Error(data.message || "Failed to delete marks.");
                        }
                        showMessage(data.message || "Mark entry deleted successfully.", "success");
                    } catch (err) {
                        showMessage(err.message || "Error deleting marks.");
                        return;
                    }
                }

                // Reset row inputs
                const theoryInput = row.querySelector(".theory-input");
                const practicalInput = row.querySelector(".practical-input");
                const remarkInput = row.querySelector(".remark-input");
                if (theoryInput) theoryInput.value = 0;
                if (practicalInput) practicalInput.value = 0;
                if (remarkInput) remarkInput.value = "";
                calculateRow(row);
                btn.dataset.markId = "";
                row.dataset.markId = "";
            });
        });
    }


    /* =====================================================
       CALCULATE ROW
    ====================================================== */

    function calculateRow(row) {
        if (!row) return;
        const theoryInput = row.querySelector(".theory-input");
        const practicalInput = row.querySelector(".practical-input");
        const totalCell = row.querySelector(".total-cell");
        const gpaCell = row.querySelector(".gpa-cell");

        const theory = numberValue(theoryInput ? theoryInput.value : 0);
        const practical = numberValue(practicalInput ? practicalInput.value : 0);
        const total = theory + practical;
        const percentage = subjectMeta.full_marks > 0 ? (total / subjectMeta.full_marks) * 100 : 0;
        const gpa = calculateGPA(percentage);

        if (totalCell) totalCell.textContent = total.toFixed(2);
        if (gpaCell) gpaCell.textContent = gpa.toFixed(2);
    }


    /* =====================================================
       ATTACH MARK EVENTS
    ====================================================== */

    function attachMarkEvents() {
        if (!studentsContainer) return;
        const inputs = studentsContainer.querySelectorAll(".theory-input, .practical-input");
        inputs.forEach(function (input) {
            input.addEventListener("input", function () {
                calculateRow(this.closest(".student-row"));
            });
            input.addEventListener("change", function () {
                calculateRow(this.closest(".student-row"));
            });
        });
    }


    /* =====================================================
       SAVE MARKS
    ====================================================== */

    function attachSaveEvent() {
        const saveButton = document.getElementById("saveMarksBtn");
        if (!saveButton) return;
        saveButton.addEventListener("click", async function () {
            if (!studentsContainer) return;
            const rows = studentsContainer.querySelectorAll("#studentTableBody .student-row");
            if (!rows.length) {
                showMessage("There are no students to save.");
                return;
            }

            const students = [];
            let hasInvalidMarks = false;

            rows.forEach(function (row) {
                const theoryInput = row.querySelector(".theory-input");
                const practicalInput = row.querySelector(".practical-input");
                const remarkInput = row.querySelector(".remark-input");

                const theory = numberValue(theoryInput ? theoryInput.value : 0);
                const practical = numberValue(practicalInput ? practicalInput.value : 0);

                if (theoryInput && theoryInput.value !== "" && theory < 0) hasInvalidMarks = true;
                if (practicalInput && practicalInput.value !== "" && practical < 0) hasInvalidMarks = true;
                if (subjectMeta.theory_full_marks > 0 && theory > subjectMeta.theory_full_marks) hasInvalidMarks = true;
                if (subjectMeta.practical_full_marks > 0 && practical > subjectMeta.practical_full_marks) hasInvalidMarks = true;

                students.push({
                    student_id: row.dataset.studentId,
                    theory_marks: theory,
                    practical_marks: practical,
                    remarks: remarkInput ? remarkInput.value.trim() : "",
                });
            });

            if (hasInvalidMarks) {
                showMessage("Marks cannot be negative or exceed the subject's full marks.");
                return;
            }

            saveButton.disabled = true;
            saveButton.textContent = "Saving...";

            try {
                const response = await fetch(SAVE_MARKS_URL, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "X-CSRFToken": getCookie("csrftoken"),
                        "X-Requested-With": "XMLHttpRequest",
                    },
                    body: JSON.stringify({
                        academic_year: academicYear ? academicYear.value : "",
                        level: level ? level.value : "",
                        school_class: schoolClass ? schoolClass.value : "",
                        section: section ? section.value : "",
                        subject: subject ? subject.value : "",
                        exam_terminal: examTerminal ? examTerminal.value : "",
                        students: students,
                    }),
                });

                const contentType = response.headers.get("content-type") || "";
                const responseText = await response.text();

                if (!contentType.toLowerCase().includes("application/json")) {
                    console.error("Save response:", responseText);
                    if (response.status >= 500) throw new Error("Django returned HTTP 500 while saving marks.");
                    throw new Error("The server returned HTML instead of JSON while saving marks.");
                }

                let data;
                try {
                    data = JSON.parse(responseText);
                } catch (error) {
                    throw new Error("The server returned invalid JSON while saving marks.");
                }

                if (!response.ok) {
                    throw new Error(data.message || `Server returned HTTP ${response.status}.`);
                }
                if (!data.success) {
                    throw new Error(data.message || "Unable to save marks.");
                }

                const isUpdate = data.action === "updated" || data.is_update;
                const successMsg = data.message || (isUpdate ? "Student marks updated successfully." : "Student marks saved successfully.");
                showMessage(successMsg, "success");

                // Clean fields after save/update
                rows.forEach(function (row) {
                    const theoryInput = row.querySelector(".theory-input");
                    const practicalInput = row.querySelector(".practical-input");
                    const remarkInput = row.querySelector(".remark-input");
                    if (theoryInput) theoryInput.value = 0;
                    if (practicalInput) practicalInput.value = 0;
                    if (remarkInput) remarkInput.value = "";
                    calculateRow(row);
                });

            } catch (error) {
                console.error("Save marks error:", error);
                showMessage(error.message || "Unable to save marks.");
            } finally {
                saveButton.disabled = false;
                saveButton.textContent = "Save Marks";
            }
        });
    }

});