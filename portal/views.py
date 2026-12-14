from django.shortcuts import render

# Create your views here.from django.urls import path
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Q

from .models import (
    School, SchoolClass, Subject,
    TeacherProfile, StudentProfile, ExamScore, StudentTermReport
)


def format_ordinal(n):
    if 11 <= (n % 100) <= 13:
        suffix = 'th'
    else:
        suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f"{n}{suffix}"


def calculate_class_position(student):
    classmates = StudentProfile.objects.filter(school_class=student.school_class).prefetch_related('scores')
    totals = []
    for mate in classmates:
        mate_total = sum(s.ca_score + s.exam_score for s in mate.scores.all())
        totals.append((mate.id, mate_total))

    totals.sort(key=lambda item: item[1], reverse=True)
    class_size = len(totals)

    if all(t == 0 for _, t in totals):
        return ("Pending", class_size)

    rank = 1
    for idx, (sid, total) in enumerate(totals):
        if idx > 0 and total < totals[idx - 1][1]:
            rank = idx + 1
        if sid == student.id:
            return (f"{format_ordinal(rank)} out of {class_size}", class_size)

    return ("-", class_size)


def login_view(request):
    if request.user.is_authenticated:
        return redirect_user_by_role(request.user)

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect_user_by_role(user)
        messages.error(request, 'Invalid ID / Username or Password.')

    return render(request, 'portal/login.html')


def redirect_user_by_role(user):
    if user.is_superuser or user.is_staff:
        return redirect('admin_dashboard')
    elif hasattr(user, 'teacher_profile'):
        return redirect('teacher_dashboard')
    elif hasattr(user, 'student_profile'):
        return redirect('view_report_sheet', student_id=user.student_profile.student_id)
    return redirect('login')


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def admin_dashboard(request):
    if not (request.user.is_superuser or request.user.is_staff):
        return redirect_user_by_role(request.user)

    schools = School.objects.all().order_by('id')
    selected_school_id = request.GET.get('school_id')
    active_school = School.objects.filter(id=selected_school_id).first() if selected_school_id else None
    if not active_school and schools.exists():
        active_school = schools.first()

    student_query = request.GET.get('q', '').strip()
    students = StudentProfile.objects.filter(school=active_school) if active_school else StudentProfile.objects.none()
    if student_query:
        students = students.filter(
            Q(student_id__icontains=student_query) |
            Q(user__first_name__icontains=student_query) |
            Q(user__last_name__icontains=student_query)
        )

    context = {
        'schools': schools,
        'active_school': active_school,
        'classes': active_school.classes.all() if active_school else [],
        'subjects': active_school.subjects.all() if active_school else [],
        'teachers': active_school.teachers.select_related('user', 'primary_subject') if active_school else [],
        'students': students.select_related('user', 'school_class'),
        'student_query': student_query,
    }
    return render(request, 'portal/admin_dashboard.html', context)


@login_required
def add_school(request):
    if request.method == 'POST' and request.user.is_staff:
        name = request.POST.get('name', '').strip()
        motto = request.POST.get('motto', '').strip()
        address = request.POST.get('address', '').strip()
        next_term = request.POST.get('next_term_begins', '').strip()

        if name:
            school = School.objects.create(
                name=name,
                motto=motto or "Excellence & Integrity",
                address=address,
                next_term_begins=next_term or "Monday, January 11, 2027"
            )
            messages.success(request, f'School "{school.name}" created.')
            return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def update_school_term(request, school_id):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=school_id)
        school.current_term = request.POST.get('current_term', '').strip()
        school.next_term_begins = request.POST.get('next_term_begins', '').strip()
        school.save()
        messages.success(request, 'Term session and Next Term Begins date updated.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def add_class(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        name = request.POST.get('name', '').strip()
        if name:
            SchoolClass.objects.get_or_create(school=school, name=name)
            messages.success(request, f'Class "{name}" added to {school.name}.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def add_subject(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        name = request.POST.get('name', '').strip()
        if name:
            Subject.objects.get_or_create(school=school, name=name)
            messages.success(request, f'Subject "{name}" added.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def delete_subject(request, subject_id):
    if request.method == 'POST' and request.user.is_staff:
        subject = get_object_or_404(Subject, id=subject_id)
        school_id = subject.school.id
        subject.delete()
        messages.success(request, 'Subject deleted.')
        return redirect(f'/admin-portal/?school_id={school_id}')
    return redirect('admin_dashboard')


@login_required
def add_teacher(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        full_name = request.POST.get('full_name', '').strip()
        teacher_id = request.POST.get('teacher_id', '').strip().upper()
        password = request.POST.get('password', '').strip()
        subject_id = request.POST.get('subject_id')

        if User.objects.filter(username__iexact=teacher_id).exists():
            messages.error(request, f'Login ID "{teacher_id}" is already in use.')
            return redirect(f'/admin-portal/?school_id={school.id}')

        user = User.objects.create_user(username=teacher_id, password=password, first_name=full_name)
        subject = Subject.objects.filter(id=subject_id).first()
        TeacherProfile.objects.create(
            user=user,
            school=school,
            teacher_id=teacher_id,
            primary_subject=subject,
            raw_password_hint=password
        )
        messages.success(request, f'Teacher {full_name} ({teacher_id}) registered.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def delete_teacher(request, teacher_id):
    if request.method == 'POST' and request.user.is_staff:
        teacher = get_object_or_404(TeacherProfile, id=teacher_id)
        school_id = teacher.school.id
        teacher.user.delete()
        messages.success(request, 'Teacher removed.')
        return redirect(f'/admin-portal/?school_id={school_id}')
    return redirect('admin_dashboard')


@login_required
def add_student(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        school_class = get_object_or_404(SchoolClass, id=request.POST.get('class_id'))
        full_name = request.POST.get('full_name', '').strip()
        student_id = request.POST.get('student_id', '').strip().upper()
        password = request.POST.get('password', '').strip()
        photo = request.FILES.get('photo')

        if User.objects.filter(username__iexact=student_id).exists():
            messages.error(request, f'Student ID "{student_id}" already exists.')
            return redirect(f'/admin-portal/?school_id={school.id}')

        user = User.objects.create_user(username=student_id, password=password, first_name=full_name)
        student = StudentProfile.objects.create(
            user=user,
            school=school,
            school_class=school_class,
            student_id=student_id,
            photo=photo,
            raw_password_hint=password
        )
        StudentTermReport.objects.create(student=student)
        messages.success(request, f'Student {full_name} ({student_id}) enrolled.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def upload_student_photo(request, student_id):
    if request.method == 'POST' and (request.user.is_staff or hasattr(request.user, 'teacher_profile')):
        student = get_object_or_404(StudentProfile, student_id=student_id)
        if 'photo' in request.FILES:
            student.photo = request.FILES['photo']
            student.save()
            messages.success(request, f'Passport photo updated for {student.user.get_full_name()}.')
        next_url = request.POST.get('next') or f'/teacher-portal/?school_id={student.school.id}&student_id={student.student_id}'
        return redirect(next_url)
    return redirect('login')


@login_required
def delete_student(request, student_id):
    if request.method == 'POST' and request.user.is_staff:
        student = get_object_or_404(StudentProfile, id=student_id)
        school_id = student.school.id
        student.user.delete()
        messages.success(request, 'Student and associated records deleted.')
        return redirect(f'/admin-portal/?school_id={school_id}')
    return redirect('admin_dashboard')


def build_compiled_report(student):
    school = student.school
    subjects = school.subjects.all()
    scores_map = {s.subject_id: s for s in student.scores.all()}
    report_meta, _ = StudentTermReport.objects.get_or_create(student=student)

    rows = []
    grand_total = 0
    graded_count = 0

    for subj in subjects:
        score_obj = scores_map.get(subj.id)
        if score_obj:
            grade, remark, is_pass = score_obj.grade_info
            grand_total += score_obj.total
            graded_count += 1
            rows.append({
                'subject': subj.name,
                'ca': score_obj.ca_score,
                'exam': score_obj.exam_score,
                'total': score_obj.total,
                'grade': grade,
                'remark': remark,
                'is_pass': is_pass,
                'graded': True,
            })
        else:
            rows.append({'subject': subj.name, 'graded': False})

    average = round(grand_total / graded_count, 1) if graded_count > 0 else 0.0
    class_position, class_size = calculate_class_position(student)

    if graded_count == 0:
        overall_grade = '-'
        verdict = 'AWAITING SCORES'
    else:
        verdict = 'PROMOTED' if average >= 50 else 'ADVISED TO REPEAT'
        if average >= 75:
            overall_grade = 'A1'
        elif average >= 70:
            overall_grade = 'B2'
        elif average >= 65:
            overall_grade = 'B3'
        elif average >= 50:
            overall_grade = 'C6'
        elif average >= 40:
            overall_grade = 'D7'
        else:
            overall_grade = 'F9'

    return {
        'student': student,
        'school': school,
        'rows': rows,
        'grand_total': grand_total,
        'graded_count': graded_count,
        'total_subjects': subjects.count(),
        'average': average,
        'overall_grade': overall_grade,
        'class_position': class_position,
        'class_size': class_size,
        'verdict': verdict,
        'report_meta': report_meta,
    }


@login_required
def teacher_dashboard(request):
    if hasattr(request.user, 'teacher_profile'):
        school = request.user.teacher_profile.school
    elif request.user.is_staff:
        school_id = request.GET.get('school_id')
        school = get_object_or_404(School, id=school_id) if school_id else School.objects.first()
    else:
        return redirect_user_by_role(request.user)

    search_id = request.GET.get('search_id', '').strip()
    students = school.students.select_related('user', 'school_class')
    if search_id:
        students = students.filter(
            Q(student_id__icontains=search_id) | Q(user__first_name__icontains=search_id)
        )

    selected_student_id = request.GET.get('student_id')
    active_student = students.filter(student_id=selected_student_id).first() if selected_student_id else None
    if not active_student and students.exists():
        active_student = students.first()

    compiled_report = build_compiled_report(active_student) if active_student else None
    template_style = request.GET.get('template', 'template-classic')

    context = {
        'school': school,
        'students': students,
        'active_student': active_student,
        'subjects': school.subjects.all(),
        'search_id': search_id,
        'report': compiled_report,
        'template_style': template_style,
    }
    return render(request, 'portal/teacher_dashboard.html', context)


@login_required
def save_score(request):
    if request.method == 'POST':
        student = get_object_or_404(StudentProfile, student_id=request.POST.get('student_id'))
        subject = get_object_or_404(Subject, id=request.POST.get('subject_id'))
        ca = min(40, max(0, int(request.POST.get('ca_score', 0))))
        exam = min(60, max(0, int(request.POST.get('exam_score', 0))))

        ExamScore.objects.update_or_create(
            student=student,
            subject=subject,
            defaults={'ca_score': ca, 'exam_score': exam}
        )
        messages.success(request, f'Saved {subject.name} score for {student.user.get_full_name()}.')
        return redirect(f'/teacher-portal/?school_id={student.school.id}&student_id={student.student_id}')
    return redirect('teacher_dashboard')


@login_required
def save_remarks(request):
    if request.method == 'POST':
        student = get_object_or_404(StudentProfile, student_id=request.POST.get('student_id'))
        report_meta, _ = StudentTermReport.objects.get_or_create(student=student)
        report_meta.teacher_comment = request.POST.get('teacher_comment', '').strip()
        report_meta.principal_comment = request.POST.get('principal_comment', '').strip()
        report_meta.next_term_override = request.POST.get('next_term_override', '').strip()
        report_meta.save()
        messages.success(request, 'Report comments and resumption date updated.')
        return redirect(f'/teacher-portal/?school_id={student.school.id}&student_id={student.student_id}')
    return redirect('teacher_dashboard')


@login_required
def view_report_sheet(request, student_id):
    student = get_object_or_404(StudentProfile, student_id=student_id)

    if hasattr(request.user, 'student_profile') and request.user.student_profile.student_id != student.student_id:
        return redirect('view_report_sheet', student_id=request.user.student_profile.student_id)

    template_style = request.GET.get('template', 'template-classic')
    context = {
        'report': build_compiled_report(student),
        'template_style': template_style,
        'is_student_view': hasattr(request.user, 'student_profile'),
    }
    return render(request, 'portal/report_sheet.html', context);from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Q

from .models import (
    School, SchoolClass, Subject,
    TeacherProfile, StudentProfile, ExamScore, StudentTermReport
)


def format_ordinal(n):
    if 11 <= (n % 100) <= 13:
        suffix = 'th'
    else:
        suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f"{n}{suffix}"


def calculate_class_position(student):
    classmates = StudentProfile.objects.filter(school_class=student.school_class).prefetch_related('scores')
    totals = []
    for mate in classmates:
        mate_total = sum(s.ca_score + s.exam_score for s in mate.scores.all())
        totals.append((mate.id, mate_total))

    totals.sort(key=lambda item: item[1], reverse=True)
    class_size = len(totals)

    if all(t == 0 for _, t in totals):
        return ("Pending", class_size)

    rank = 1
    for idx, (sid, total) in enumerate(totals):
        if idx > 0 and total < totals[idx - 1][1]:
            rank = idx + 1
        if sid == student.id:
            return (f"{format_ordinal(rank)} out of {class_size}", class_size)

    return ("-", class_size)


def login_view(request):
    if request.user.is_authenticated:
        return redirect_user_by_role(request.user)

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect_user_by_role(user)
        messages.error(request, 'Invalid ID / Username or Password.')

    return render(request, 'portal/login.html')


def redirect_user_by_role(user):
    if user.is_superuser or user.is_staff:
        return redirect('admin_dashboard')
    elif hasattr(user, 'teacher_profile'):
        return redirect('teacher_dashboard')
    elif hasattr(user, 'student_profile'):
        return redirect('view_report_sheet', student_id=user.student_profile.student_id)
    return redirect('login')


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def admin_dashboard(request):
    if not (request.user.is_superuser or request.user.is_staff):
        return redirect_user_by_role(request.user)

    schools = School.objects.all().order_by('id')
    selected_school_id = request.GET.get('school_id')
    active_school = School.objects.filter(id=selected_school_id).first() if selected_school_id else None
    if not active_school and schools.exists():
        active_school = schools.first()

    student_query = request.GET.get('q', '').strip()
    students = StudentProfile.objects.filter(school=active_school) if active_school else StudentProfile.objects.none()
    if student_query:
        students = students.filter(
            Q(student_id__icontains=student_query) |
            Q(user__first_name__icontains=student_query) |
            Q(user__last_name__icontains=student_query)
        )

    context = {
        'schools': schools,
        'active_school': active_school,
        'classes': active_school.classes.all() if active_school else [],
        'subjects': active_school.subjects.all() if active_school else [],
        'teachers': active_school.teachers.select_related('user', 'primary_subject') if active_school else [],
        'students': students.select_related('user', 'school_class'),
        'student_query': student_query,
    }
    return render(request, 'portal/admin_dashboard.html', context)


@login_required
def add_school(request):
    if request.method == 'POST' and request.user.is_staff:
        name = request.POST.get('name', '').strip()
        motto = request.POST.get('motto', '').strip()
        address = request.POST.get('address', '').strip()
        next_term = request.POST.get('next_term_begins', '').strip()

        if name:
            school = School.objects.create(
                name=name,
                motto=motto or "Excellence & Integrity",
                address=address,
                next_term_begins=next_term or "Monday, January 11, 2027"
            )
            messages.success(request, f'School "{school.name}" created.')
            return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def update_school_term(request, school_id):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=school_id)
        school.current_term = request.POST.get('current_term', '').strip()
        school.next_term_begins = request.POST.get('next_term_begins', '').strip()
        school.save()
        messages.success(request, 'Term session and Next Term Begins date updated.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def add_class(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        name = request.POST.get('name', '').strip()
        if name:
            SchoolClass.objects.get_or_create(school=school, name=name)
            messages.success(request, f'Class "{name}" added to {school.name}.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def add_subject(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        name = request.POST.get('name', '').strip()
        if name:
            Subject.objects.get_or_create(school=school, name=name)
            messages.success(request, f'Subject "{name}" added.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def delete_subject(request, subject_id):
    if request.method == 'POST' and request.user.is_staff:
        subject = get_object_or_404(Subject, id=subject_id)
        school_id = subject.school.id
        subject.delete()
        messages.success(request, 'Subject deleted.')
        return redirect(f'/admin-portal/?school_id={school_id}')
    return redirect('admin_dashboard')


@login_required
def add_teacher(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        full_name = request.POST.get('full_name', '').strip()
        teacher_id = request.POST.get('teacher_id', '').strip().upper()
        password = request.POST.get('password', '').strip()
        subject_id = request.POST.get('subject_id')

        if User.objects.filter(username__iexact=teacher_id).exists():
            messages.error(request, f'Login ID "{teacher_id}" is already in use.')
            return redirect(f'/admin-portal/?school_id={school.id}')

        user = User.objects.create_user(username=teacher_id, password=password, first_name=full_name)
        subject = Subject.objects.filter(id=subject_id).first()
        TeacherProfile.objects.create(
            user=user,
            school=school,
            teacher_id=teacher_id,
            primary_subject=subject,
            raw_password_hint=password
        )
        messages.success(request, f'Teacher {full_name} ({teacher_id}) registered.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def delete_teacher(request, teacher_id):
    if request.method == 'POST' and request.user.is_staff:
        teacher = get_object_or_404(TeacherProfile, id=teacher_id)
        school_id = teacher.school.id
        teacher.user.delete()
        messages.success(request, 'Teacher removed.')
        return redirect(f'/admin-portal/?school_id={school_id}')
    return redirect('admin_dashboard')


@login_required
def add_student(request):
    if request.method == 'POST' and request.user.is_staff:
        school = get_object_or_404(School, id=request.POST.get('school_id'))
        school_class = get_object_or_404(SchoolClass, id=request.POST.get('class_id'))
        full_name = request.POST.get('full_name', '').strip()
        student_id = request.POST.get('student_id', '').strip().upper()
        password = request.POST.get('password', '').strip()
        photo = request.FILES.get('photo')

        if User.objects.filter(username__iexact=student_id).exists():
            messages.error(request, f'Student ID "{student_id}" already exists.')
            return redirect(f'/admin-portal/?school_id={school.id}')

        user = User.objects.create_user(username=student_id, password=password, first_name=full_name)
        student = StudentProfile.objects.create(
            user=user,
            school=school,
            school_class=school_class,
            student_id=student_id,
            photo=photo,
            raw_password_hint=password
        )
        StudentTermReport.objects.create(student=student)
        messages.success(request, f'Student {full_name} ({student_id}) enrolled.')
        return redirect(f'/admin-portal/?school_id={school.id}')
    return redirect('admin_dashboard')


@login_required
def upload_student_photo(request, student_id):
    if request.method == 'POST' and (request.user.is_staff or hasattr(request.user, 'teacher_profile')):
        student = get_object_or_404(StudentProfile, student_id=student_id)
        if 'photo' in request.FILES:
            student.photo = request.FILES['photo']
            student.save()
            messages.success(request, f'Passport photo updated for {student.user.get_full_name()}.')
        next_url = request.POST.get('next') or f'/teacher-portal/?school_id={student.school.id}&student_id={student.student_id}'
        return redirect(next_url)
    return redirect('login')


@login_required
def delete_student(request, student_id):
    if request.method == 'POST' and request.user.is_staff:
        student = get_object_or_404(StudentProfile, id=student_id)
        school_id = student.school.id
        student.user.delete()
        messages.success(request, 'Student and associated records deleted.')
        return redirect(f'/admin-portal/?school_id={school_id}')
    return redirect('admin_dashboard')


def build_compiled_report(student):
    school = student.school
    subjects = school.subjects.all()
    scores_map = {s.subject_id: s for s in student.scores.all()}
    report_meta, _ = StudentTermReport.objects.get_or_create(student=student)

    rows = []
    grand_total = 0
    graded_count = 0

    for subj in subjects:
        score_obj = scores_map.get(subj.id)
        if score_obj:
            grade, remark, is_pass = score_obj.grade_info
            grand_total += score_obj.total
            graded_count += 1
            rows.append({
                'subject': subj.name,
                'ca': score_obj.ca_score,
                'exam': score_obj.exam_score,
                'total': score_obj.total,
                'grade': grade,
                'remark': remark,
                'is_pass': is_pass,
                'graded': True,
            })
        else:
            rows.append({'subject': subj.name, 'graded': False})

    average = round(grand_total / graded_count, 1) if graded_count > 0 else 0.0
    class_position, class_size = calculate_class_position(student)

    if graded_count == 0:
        overall_grade = '-'
        verdict = 'AWAITING SCORES'
    else:
        verdict = 'PROMOTED' if average >= 50 else 'ADVISED TO REPEAT'
        if average >= 75:
            overall_grade = 'A1'
        elif average >= 70:
            overall_grade = 'B2'
        elif average >= 65:
            overall_grade = 'B3'
        elif average >= 50:
            overall_grade = 'C6'
        elif average >= 40:
            overall_grade = 'D7'
        else:
            overall_grade = 'F9'

    return {
        'student': student,
        'school': school,
        'rows': rows,
        'grand_total': grand_total,
        'graded_count': graded_count,
        'total_subjects': subjects.count(),
        'average': average,
        'overall_grade': overall_grade,
        'class_position': class_position,
        'class_size': class_size,
        'verdict': verdict,
        'report_meta': report_meta,
    }


@login_required
def teacher_dashboard(request):
    if hasattr(request.user, 'teacher_profile'):
        school = request.user.teacher_profile.school
    elif request.user.is_staff:
        school_id = request.GET.get('school_id')
        school = get_object_or_404(School, id=school_id) if school_id else School.objects.first()
    else:
        return redirect_user_by_role(request.user)

    search_id = request.GET.get('search_id', '').strip()
    students = school.students.select_related('user', 'school_class')
    if search_id:
        students = students.filter(
            Q(student_id__icontains=search_id) | Q(user__first_name__icontains=search_id)
        )

    selected_student_id = request.GET.get('student_id')
    active_student = students.filter(student_id=selected_student_id).first() if selected_student_id else None
    if not active_student and students.exists():
        active_student = students.first()

    compiled_report = build_compiled_report(active_student) if active_student else None
    template_style = request.GET.get('template', 'template-classic')

    context = {
        'school': school,
        'students': students,
        'active_student': active_student,
        'subjects': school.subjects.all(),
        'search_id': search_id,
        'report': compiled_report,
        'template_style': template_style,
    }
    return render(request, 'portal/teacher_dashboard.html', context)


@login_required
def save_score(request):
    if request.method == 'POST':
        student = get_object_or_404(StudentProfile, student_id=request.POST.get('student_id'))
        subject = get_object_or_404(Subject, id=request.POST.get('subject_id'))
        ca = min(40, max(0, int(request.POST.get('ca_score', 0))))
        exam = min(60, max(0, int(request.POST.get('exam_score', 0))))

        ExamScore.objects.update_or_create(
            student=student,
            subject=subject,
            defaults={'ca_score': ca, 'exam_score': exam}
        )
        messages.success(request, f'Saved {subject.name} score for {student.user.get_full_name()}.')
        return redirect(f'/teacher-portal/?school_id={student.school.id}&student_id={student.student_id}')
    return redirect('teacher_dashboard')


@login_required
def save_remarks(request):
    if request.method == 'POST':
        student = get_object_or_404(StudentProfile, student_id=request.POST.get('student_id'))
        report_meta, _ = StudentTermReport.objects.get_or_create(student=student)
        report_meta.teacher_comment = request.POST.get('teacher_comment', '').strip()
        report_meta.principal_comment = request.POST.get('principal_comment', '').strip()
        report_meta.next_term_override = request.POST.get('next_term_override', '').strip()
        report_meta.save()
        messages.success(request, 'Report comments and resumption date updated.')
        return redirect(f'/teacher-portal/?school_id={student.school.id}&student_id={student.student_id}')
    return redirect('teacher_dashboard')


@login_required
def view_report_sheet(request, student_id):
    student = get_object_or_404(StudentProfile, student_id=student_id)

    if hasattr(request.user, 'student_profile') and request.user.student_profile.student_id != student.student_id:
        return redirect('view_report_sheet', student_id=request.user.student_profile.student_id)

    template_style = request.GET.get('template', 'template-classic')
    context = {
        'report': build_compiled_report(student),
        'template_style': template_style,
        'is_student_view': hasattr(request.user, 'student_profile'),
    }
    return render(request, 'portal/report_sheet.html', context)
