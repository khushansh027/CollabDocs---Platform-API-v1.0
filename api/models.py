"""
CollabDocs Models
    All PKs are UUIDField(default=uuid.uuid4, editable=False).
    All enums use TextChoices (no raw string values).
"""

import uuid
from django.db import models

class User(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    # email uses CharField(254) NOT EmailField because we don't need validation and it causes issues with unique=True.
    email = models.CharField(max_length=254, unique=True) 
    phone = models.CharField(max_length=15, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name} <{self.email}>"


class Workspace(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    name = models.CharField(max_length=255)
    # owner is a FK to User because we need to know who created the workspace and who has admin rights.
    # with CASCADE delete (deleting user deletes their workspaces).
    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="owned_workspaces",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

# 3. WorkspaceMember
#    Junction table: one row per (workspace, user) pair.
#    UniqueConstraint prevents the same user being added twice.
class WorkspaceMember(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        EDITOR = "editor", "Editor"
        VIEWER = "viewer", "Viewer"

    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name="members",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="workspace_memberships",
    )
    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.VIEWER,
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Prevents adding the same user to the same workspace twice.
        # IntegrityError on duplicate -> caught in views -> 409 response.
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "user"],
                name="unique_workspace_member",
            )
        ]

    def __str__(self):
        return f"{self.user} in {self.workspace} as {self.role}"


class Document(models.Model):
   
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    content = models.TextField()
    
    # FK to Workspace because each document belongs to one workspace.
    # CASCADE delete so deleting a workspace deletes its documents.
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    
    # FK to User for the creator of the document.
    # SET_NULL on delete so we keep the document even if the user is deleted.
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_documents",
    )
    
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


# 5. DocumentVersion
#    Immutable snapshot created every time a Document is saved.
#    version_number = Document.versions.count() + 1 (per-document counter).
class DocumentVersion(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    # snapshot of content at save time
    content = models.TextField()                     
    # computed in view, not auto
    version_number = models.PositiveIntegerField()   
    # who saved this version (null if created by system or deleted user)
    saved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="saved_versions",
    )
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["version_number"]

    def __str__(self):
        return f"{self.document.title} v{self.version_number}"


class Comment(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    # FK to Document because each comment belongs to one document.
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    # FK to User for the author of the comment.
    author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="comments",
    )
    content = models.TextField()
    # Self-referential FK: replies point to their parent comment.
    # on_delete=SET_NULL so deleting a parent doesn't delete its replies.
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="replies",
    )
    # created_at is auto_now_add because it's set once at creation and never changes.
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Comment by {self.author} on {self.document}"


class Tag(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    name = models.CharField(max_length=100, unique=True)
    # ManyToManyField declared here on Tag, not on Document.
    # Access from document: doc.tags.all()
    # Access from tag: tag.documents.all()
    documents = models.ManyToManyField(
        Document,
        related_name="tags",
        blank=True,
    )

    def __str__(self):
        return self.name


# 8. AuditLog
#    Written automatically by a post_save signal on Document (signals.py).
#    Also written manually inside atomic blocks for other actions.
class AuditLog(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    # actor can be null for system actions or if the user was deleted, but we keep the log for historical record.
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=50)      # e.g. 'created', 'updated'
    model_name = models.CharField(max_length=100) # e.g. 'Document'
    object_id = models.CharField(max_length=100)  # UUID stored as string
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.actor} {self.action} {self.model_name}:{self.object_id}"
