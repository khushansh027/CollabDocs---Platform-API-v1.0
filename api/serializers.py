"""
CollabDocs Serializers
    - ModelSerializers for all 8 models.
    - Custom validation in UserSerializer and WorkspaceMemberSerializer.
    - Two SerializerMethodField uses: member_count on WorkspaceSerializer, and replies on CommentSerializer.
"""

from rest_framework import serializers
from .models import (User, Workspace, WorkspaceMember, Document, DocumentVersion, Comment, Tag, AuditLog)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "first_name", "last_name", "email", "phone", "created_at"]
        read_only_fields = ["id", "created_at"]

    # Custom validation: basic email format check
    def validate_email(self, value):
        if "@" not in value or "." not in value.split("@")[-1]:
            raise serializers.ValidationError("Enter a valid email address.")
        return value.lower()

    # Custom validation: phone must be numeric
    def validate_phone(self, value):
        if not value.replace("+", "").replace("-", "").isdigit():
            raise serializers.ValidationError(
                "Phone must contain only digits, +, or -."
            )
        return value


# SerializerMethodField #1: member_count — shows how many members are in the workspace.
class WorkspaceSerializer(serializers.ModelSerializer):
    # Populated by annotate() in WorkspaceViewSet.retrieve()
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = [
            "id", "name", "owner", "is_active", "created_at", "member_count"
        ]
        read_only_fields = ["id", "created_at"]

    def get_member_count(self, obj):
        # If the view annotated the queryset, use it; otherwise count directly.
        if hasattr(obj, "member_count"):
            return obj.member_count
        return obj.members.count()


# Used for both adding a member and listing members.
# Nests user details via select_related in the view.
class WorkspaceMemberSerializer(serializers.ModelSerializer):
    # Nested read-only user info for list responses
    user_detail = UserSerializer(source="user", read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = ["id", "workspace", "user", "user_detail", "role", "joined_at"]
        read_only_fields = ["id", "joined_at", "user_detail"]

    def validate_role(self, value):
        valid_roles = [r.value for r in WorkspaceMember.Role]
        if value not in valid_roles:
            raise serializers.ValidationError(
                f"Role must be one of: {', '.join(valid_roles)}."
            )
        return value


# used for the /versions/ list endpoint
class DocumentVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersion
        fields = [
            "id", "document", "content", "version_number", "saved_by", "saved_at"
        ]
        read_only_fields = ["id", "saved_at"]


# Includes tags as a nested list of tag names (read-only).
class DocumentSerializer(serializers.ModelSerializer):
    # Show tag names on read; tags are added via the /tags/ @action endpoint
    tag_names = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "title", "content", "workspace",
            "created_by", "status", "updated_at", "tag_names",
        ]
        read_only_fields = ["id", "updated_at", "tag_names"]

    def get_tag_names(self, obj):
        # Efficiently retrieve just tag names using values_list()
        return list(obj.tags.values_list("name", flat=True))


# SerializerMethodField #2: replies — shows nested replies for each comment.
class CommentSerializer(serializers.ModelSerializer):
    # Lazily nested replies — only one level deep to keep responses manageable
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id", "document", "author", "content", "parent",
            "created_at", "replies",
        ]
        read_only_fields = ["id", "created_at", "replies"]

    def get_replies(self, obj):
        # select_related on author avoids N+1 on nested replies
        children = obj.replies.select_related("author").all()
        # Recurse by serializing each child (replies within replies)
        return CommentSerializer(children, many=True).data

    def validate(self, data):
        # If a parent is provided, it must belong to the same document
        parent = data.get("parent")
        document = data.get("document")
        if parent and document and parent.document_id != document.id:
            raise serializers.ValidationError(
                "A reply's parent comment must belong to the same document."
            )
        return data


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "name"]
        read_only_fields = ["id"]

class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "actor", "action", "model_name", "object_id", "timestamp"]
        read_only_fields = ["id", "timestamp"]
