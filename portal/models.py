from django.db import models
from django.db import models
from django.contrib.auth.models import User


class School(models.Model):
    name = models.CharField(max_length=200)
    motto = models.CharField(max_length=255, blank=True, default="Excellence & Integrity")
    address = models.CharField(max_length=255, blank=True)
    current_term = models.CharField(max_length=120, default="2026/2027 Session • First Term")
    next_term_begins = models.CharField(max_length=120, default="Monday, January 11, 2027")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class SchoolClass(models.Model):
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='classes')
    name = models.CharField(max_length=100)

    class Meta:
        unique_together = ('school', 'name')

    def __str__(self):
        return f"{self.name} ({self.school.name})"


class Subject(models.Model):
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='subjects')
    name = models.CharField(max_length=100)

    class Meta:
        unique_together = ('school', 'name')

    def __str__(self):
        return f"{self.name} - {self.school.name}"


class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='teachers')
    teacher_id = models.CharField(max_length=50, unique=True)
    primary_subject = models.ForeignKey(Subject, on_delete=models.SET_NULL, null=True, blank=True)
    raw_password_hint = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.teacher_id})"


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='students')
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name='students')
    student_id = models.CharField(max_length=50, unique=True)
    photo = models.ImageField(upload_to='student_photos/', blank=True, null=True)
    raw_password_hint = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"{self.student_id} - {self.user.get_full_name()}"


class ExamScore(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='scores')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    ca_score = models.PositiveIntegerField(default=0)
    exam_score = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('student', 'subject')

    @property
    def total(self):
        return self.ca_score + self.exam_score

    @property
    def grade_info(self):
        t = self.total
        if t >= 75:
            return ('A1', 'Distinction', True)
        elif t >= 70:
            return ('B2', 'Very Good', True)
        elif t >= 65:
            return ('B3', 'Good', True)
        elif t >= 50:
            return ('C6', 'Credit', True)
        elif t >= 40:
            return ('D7', 'Pass', True)
        return ('F9', 'Fail', False)


class StudentTermReport(models.Model):
    student = models.OneToOneField(StudentProfile, on_delete=models.CASCADE, related_name='term_report')
    teacher_comment = models.TextField(blank=True)
    principal_comment = models.TextField(blank=True)
    next_term_override = models.CharField(max_length=120, blank=True)

    @property
    def effective_next_term(self):
        return self.next_term_override or self.student.school.next_term_begins
