from typing import Any

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from .forms import ProjectForm
from .models import Project
from .services import submit_project_analysis


class OwnedProjectsMixin(LoginRequiredMixin):
    """Restricts every view to the current user's projects; others get a 404."""

    def get_queryset(self):
        return Project.objects.filter(owner=self.request.user)


class OwnerFormMixin:
    def get_form_kwargs(self) -> dict[str, Any]:
        kwargs = super().get_form_kwargs()
        kwargs["owner"] = self.request.user
        return kwargs


class ProjectListView(OwnedProjectsMixin, ListView):
    template_name = "projects/project_list.html"
    context_object_name = "projects"
    paginate_by = 20


class ProjectDetailView(OwnedProjectsMixin, DetailView):
    template_name = "projects/project_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["analyses"] = self.object.analyses.all()[:20]
        return context


class ProjectCreateView(OwnerFormMixin, LoginRequiredMixin, CreateView):
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def form_valid(self, form: ProjectForm):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        # Creating a project with a repository URL immediately queues its first analysis.
        submit_project_analysis(self.object)
        messages.success(self.request, "Project created. Analysis queued.")
        return response


class ProjectUpdateView(OwnedProjectsMixin, OwnerFormMixin, UpdateView):
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def form_valid(self, form: ProjectForm):
        messages.success(self.request, "Project updated.")
        return super().form_valid(form)


class ProjectDeleteView(OwnedProjectsMixin, DeleteView):
    template_name = "projects/project_confirm_delete.html"
    success_url = reverse_lazy("project_list")

    def form_valid(self, form):
        messages.success(self.request, "Project deleted.")
        return super().form_valid(form)


@login_required
@require_POST
def analyze_project(request, pk: int):
    project = get_object_or_404(Project, pk=pk, owner=request.user)
    _, created = submit_project_analysis(project)
    if created:
        messages.success(request, "Analysis queued.")
    else:
        messages.info(request, "An analysis for this project is already in progress.")
    return redirect(project)
