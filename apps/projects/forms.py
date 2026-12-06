from typing import Any

from django import forms

from apps.accounts.forms import BootstrapFormMixin

from .models import Project


class ProjectForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Project
        fields = ("name", "repository_url", "description")
        widgets = {
            "repository_url": forms.URLInput(attrs={"placeholder": "https://github.com/org/repo"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args: Any, owner: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.owner = owner

    def clean_name(self) -> str:
        name = self.cleaned_data["name"].strip()
        duplicates = Project.objects.filter(owner=self.owner, name=name).exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("You already have a project with this name.")
        return name
