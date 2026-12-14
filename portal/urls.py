from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Admin Dashboard & CRUD
    path('admin-portal/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-portal/school/add/', views.add_school, name='add_school'),
    path('admin-portal/school/<int:school_id>/update-term/', views.update_school_term, name='update_school_term'),
    path('admin-portal/class/add/', views.add_class, name='add_class'),
    path('admin-portal/subject/add/', views.add_subject, name='add_subject'),
    path('admin-portal/subject/<int:subject_id>/delete/', views.delete_subject, name='delete_subject'),
    path('admin-portal/teacher/add/', views.add_teacher, name='add_teacher'),
    path('admin-portal/teacher/<int:teacher_id>/delete/', views.delete_teacher, name='delete_teacher'),
    path('admin-portal/student/add/', views.add_student, name='add_student'),
    path('admin-portal/student/<int:student_id>/delete/', views.delete_student, name='delete_student'),
    path('student/<str:student_id>/upload-photo/', views.upload_student_photo, name='upload_student_photo'),

    # Teacher Portal
    path('teacher-portal/', views.teacher_dashboard, name='teacher_dashboard'),
    path('teacher-portal/save-score/', views.save_score, name='save_score'),
    path('teacher-portal/save-remarks/', views.save_remarks, name='save_remarks'),

    # Student & Printable Report View
    path('report/<str:student_id>/', views.view_report_sheet, name='view_report_sheet'),
]