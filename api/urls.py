from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    UserViewSet, WorkspaceViewSet, DocumentViewSet, CommentViewSet, TagViewSet, AuditLogViewSet
)

router = DefaultRouter()
"""
  - Register viewsets with the router to automatically generate URL patterns for CRUD operations.
  - The basename argument is used to specify the base name for the URL patterns, which is especially important
    if the queryset is not defined in the viewset or if you want to customize the URL names.
  - For example, registering UserViewSet with basename="user" will create URL patterns like /api/users/ for
    listing and creating users, and /api/users/{id}/ for retrieving, updating, or deleting a specific user.
"""
router.register(r"users",       UserViewSet,      basename="user")
router.register(r"workspaces",  WorkspaceViewSet, basename="workspace")
router.register(r"documents",   DocumentViewSet,  basename="document")
router.register(r"comments",    CommentViewSet,   basename="comment")
router.register(r"tags",        TagViewSet,       basename="tag")
router.register(r"audit-logs",  AuditLogViewSet,  basename="auditlog")

# The router will generate URL patterns for all registered viewsets, and we include those patterns in our urlpatterns.
urlpatterns = [
    path("", include(router.urls)),
]
