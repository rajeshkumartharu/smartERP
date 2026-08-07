document.addEventListener('alpine:init', () => {
    Alpine.data('marksEntry', (config) => ({
        urls: config.urls || {},
        filters: {
            academic_year: config.initialAcademicYear || '',
            school_class: '',
            section: '',
            subject: '',
            exam: ''
        },
        students: [],
        subjectMeta: null,
        searchTerm: '',
        sortAsc: true,
        loading: false,
        saving: false,
        loaded: false,
        rowErrors: {},
        toast: {
            show: false,
            type: 'success',
            message: ''
        },

        get canLoad() {
            return this.filters.academic_year &&
                   this.filters.school_class &&
                   this.filters.subject &&
                   this.filters.exam;
        },

        get filteredStudents() {
            let list = [...this.students];

            if (this.searchTerm.trim() !== '') {
                const term = this.searchTerm.toLowerCase().trim();
                list = list.filter(s =>
                    (s.full_name && s.full_name.toLowerCase().includes(term)) ||
                    (s.roll_no && String(s.roll_no).toLowerCase().includes(term)) ||
                    (s.student_code && s.student_code.toLowerCase().includes(term))
                );
            }

            list.sort((a, b) => {
                const rA = parseInt(a.roll_no) || a.roll_no || 0;
                const rB = parseInt(b.roll_no) || b.roll_no || 0;
                if (rA < rB) return this.sortAsc ? -1 : 1;
                if (rA > rB) return this.sortAsc ? 1 : -1;
                return 0;
            });

            return list;
        },

        recalculate(student) {
            const t = parseFloat(student.theory_marks) || 0.0;
            const p = parseFloat(student.practical_marks) || 0.0;
            const fullMarks = this.subjectMeta ? (parseFloat(this.subjectMeta.full_marks) || 100.0) : 100.0;

            const total = t + p;
            student.total_marks = Math.round(total * 100) / 100;

            const perc = (student.total_marks / fullMarks) * 100;
            student.percentage = Math.round(perc * 100) / 100;

            // Grade calculation
            student.grade = this.calculateGrade(student.percentage);

            // Validation check
            this.validateRow(student);
        },

        calculateGrade(perc) {
            if (perc >= 90.0) return 'A+';
            if (perc >= 80.0) return 'A';
            if (perc >= 70.0) return 'B+';
            if (perc >= 60.0) return 'B';
            if (perc >= 50.0) return 'C+';
            if (perc >= 40.0) return 'C';
            return 'F';
        },

        gradeClass(grade) {
            switch(grade) {
                case 'A+': return 'bg-emerald-100 text-emerald-800 border border-emerald-300';
                case 'A':  return 'bg-green-100 text-green-800 border border-green-300';
                case 'B+': return 'bg-blue-100 text-blue-800 border border-blue-300';
                case 'B':  return 'bg-cyan-100 text-cyan-800 border border-cyan-300';
                case 'C+': return 'bg-yellow-100 text-yellow-800 border border-yellow-300';
                case 'C':  return 'bg-amber-100 text-amber-800 border border-amber-300';
                case 'F':  return 'bg-red-100 text-red-800 border border-red-300';
                default:   return 'bg-slate-100 text-slate-600 border border-slate-300';
            }
        },

        validateRow(student) {
            const errors = [];
            const t = parseFloat(student.theory_marks) || 0;
            const p = parseFloat(student.practical_marks) || 0;
            const fullMarks = this.subjectMeta ? (parseFloat(this.subjectMeta.full_marks) || 100) : 100;

            if (t < 0) errors.push('Theory marks cannot be negative');
            if (p < 0) errors.push('Practical marks cannot be negative');
            if ((t + p) > fullMarks) errors.push(`Total exceeds max marks (${fullMarks})`);

            if (errors.length > 0) {
                this.rowErrors[student.student_id] = errors;
            } else {
                delete this.rowErrors[student.student_id];
            }
        },

        async loadStudents() {
            if (!this.canLoad) return;

            this.loading = true;
            this.rowErrors = {};

            const params = new URLSearchParams(this.filters);
            const loadUrl = this.urls.load || '/teachers/teacher/marks-entry/load/';

            try {
                const response = await fetch(`${loadUrl}?${params.toString()}`, {
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                const data = await response.json();

                if (data.status === 'success') {
                    this.students = data.students.map(s => {
                        const t = parseFloat(s.theory_marks) || 0;
                        const p = parseFloat(s.practical_marks) || 0;
                        const full = data.subject_meta ? parseFloat(data.subject_meta.full_marks) : 100;
                        const total = t + p;
                        const perc = (total / full) * 100;
                        const grade = s.grade || this.calculateGrade(perc);

                        return {
                            ...s,
                            total_marks: total,
                            percentage: Math.round(perc * 100) / 100,
                            grade: grade
                        };
                    });
                    this.subjectMeta = data.subject_meta;
                    this.loaded = true;
                    this.showToast('success', `Loaded ${this.students.length} students roster.`);
                } else {
                    this.showToast('error', data.message || 'Failed to load students.');
                }
            } catch (err) {
                this.showToast('error', 'Error connecting to server.');
                console.error(err);
            } finally {
                this.loading = false;
            }
        },

        async saveMarks(targetStatus = 'draft') {
            if (!this.loaded || this.students.length === 0) return;

            this.saving = true;

            const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
            const saveUrl = this.urls.save || '/teachers/teacher/marks-entry/save/';

            const payload = {
                ...this.filters,
                status: targetStatus.toLowerCase(),
                marks: this.students.map(s => ({
                    student_id: s.student_id,
                    theory_marks: s.theory_marks !== '' ? parseFloat(s.theory_marks) : 0,
                    practical_marks: s.practical_marks !== '' ? parseFloat(s.practical_marks) : 0,
                    remarks: s.remarks || ''
                }))
            };

            try {
                const response = await fetch(saveUrl, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify(payload)
                });
                const data = await response.json();

                if (data.status === 'success' || data.status === 'partial_success') {
                    this.showToast('success', data.message);
                } else {
                    this.showToast('error', data.message || 'Failed to save marks.');
                }
            } catch (err) {
                this.showToast('error', 'Network error while saving marks.');
                console.error(err);
            } finally {
                this.saving = false;
            }
        },

        resetTable() {
            this.students = [];
            this.loaded = false;
            this.searchTerm = '';
            this.rowErrors = {};
        },

        showToast(type, message) {
            this.toast.type = type;
            this.toast.message = message;
            this.toast.show = true;

            setTimeout(() => {
                this.toast.show = false;
            }, 4000);
        }
    }));
});
