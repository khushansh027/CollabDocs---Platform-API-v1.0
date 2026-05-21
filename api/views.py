"""
CollabDocs Views
----------------
All endpoints implemented via ModelViewSet + @action decorators.

Key patterns used:
  - transaction.atomic()    : workspace create, document create/update
  - select_related()        : every endpoint with nested user/workspace data
  - annotate() / Count      : workspace detail, workspace summary, document stats
  - Q objects               : document list OR-filter (title search)
  - filter() with lookups   : __icontains, __gte, __lte, in=
  - values_list()           : tag names on document serializer
  - IntegrityError handling : 409 on duplicate WorkspaceMember
  - DoesNotExist handling   : 404 on missing related objects
"""

from django.db import transaction, IntegrityError
from django.db.models import Count, Q
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import (
    User, Workspace, WorkspaceMember, Document,
    DocumentVersion, Comment, Tag, AuditLog,
)
from .serializers import (
    UserSerializer, WorkspaceSerializer, WorkspaceMemberSerializer,
    DocumentSerializer, DocumentVersionSerializer, CommentSerializer,
    TagSerializer, AuditLogSerializer,
)

# ---------------------------------------------------------------------------
# UserViewSet  — POST /api/users/  |  GET /api/users/{id}/
# ---------------------------------------------------------------------------
class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    http_method_names = ["get", "post"]

    def get_object(self):
        """Standard object retrieval with 404 on missing user."""
        try:
            # return the user object based on the URL pk;
            return super().get_object()
        except User.DoesNotExist:
            return Response(
                {"error": "User not found."}, status=status.HTTP_404_NOT_FOUND
            )


# ---------------------------------------------------------------------------
# WorkspaceViewSet
    # POST /api/workspaces/              — create workspace + auto-add owner as admin
    # GET  /api/workspaces/{id}/         — retrieve with member count
    # POST /api/workspaces/{id}/members/ — add a member
    # GET  /api/workspaces/{id}/members/ — list members
    # GET  /api/workspaces/{id}/summary/ — aggregate stats
# ---------------------------------------------------------------------------
class WorkspaceViewSet(viewsets.ModelViewSet):
    queryset = Workspace.objects.all()
    serializer_class = WorkspaceSerializer
    http_method_names = ["get", "post"]

    # class method to retrieve a workspace with member_count annotation for the detail endpoint
    def retrieve(self, request, *args, **kwargs):
        try:
            workspace = (
                Workspace.objects
                # use annotate(Count) to add member_count to the queryset so the serializer's SerializerMethodField can read it efficiently.
                .annotate(member_count=Count("members"))
                # get the workspace by pk; if not found, DoesNotExist is raised and we return 404
                .get(pk=kwargs["pk"])
            )
        except Workspace.DoesNotExist:
            return Response(
                {"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND
            )
        serializer = self.get_serializer(workspace)
        return Response(serializer.data)

    # class method to create a workspace and add the owner as an admin
    def create(self, request, *args, **kwargs):

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            # Wraps workspace creation + owner member record in a single atomic block.
            with transaction.atomic():
                # Step 1: save the workspace (always save because we need the workspace.id for the member record)
                workspace = serializer.save()

                # Step 2: add the owner as an admin member in the SAME transaction
                WorkspaceMember.objects.create(
                    workspace=workspace,
                    user=workspace.owner,
                    role=WorkspaceMember.Role.ADMIN,
                )
        # If either step fails, the whole transaction rolls back.
        except IntegrityError as e:
            return Response(
                {"error": f"Could not create workspace: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(serializer.data, status=status.HTTP_201_CREATED)

    # action method for member management
    @action(detail=True, methods=["post", "get"], url_path="members")
    # pk is None by default for @action methods; we get it from the URL when the method is called.
    def members(self, request, pk=None):
        
        try:
            # here pk=pk beca
            workspace = Workspace.objects.get(pk=pk)
        except Workspace.DoesNotExist:
            return Response(
                {"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND
            )

        # if POST, add a member else if GET, list members. Both use the same workspace lookup above.
        if request.method == "POST":
            # Inject the workspace id into the incoming data
            data = request.data.copy()
            data["workspace"] = str(workspace.id)

            serializer = WorkspaceMemberSerializer(data=data)
            serializer.is_valid(raise_exception=True)

            try:
                serializer.save()
            except IntegrityError:
                # UniqueConstraint on (workspace, user) fires here → 409
                return Response(
                    {"error": "This user is already a member of the workspace."},
                    status=status.HTTP_409_CONFLICT,
                )

            return Response(serializer.data, status=status.HTTP_201_CREATED)

        # GET — list with select_related to avoid N+1 on user lookups
        members = (
            WorkspaceMember.objects
            .filter(workspace=workspace)
            .select_related("user")
        )
        serializer = WorkspaceMemberSerializer(members, many=True)
        return Response(serializer.data)

    # action method for workspace summary
    @action(detail=True, methods=["get"], url_path="summary")
    def summary(self, request, pk=None):
        """
        GET /api/workspaces/{id}/summary/
        Returns: doc count, member count, total comments
        Uses aggregate() with Count for each stat.
        """
        try:
            workspace = Workspace.objects.get(pk=pk)
        except Workspace.DoesNotExist:
            return Response(
                {"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND
            )

        # aggregate() returns a dict — Count across related tables
        doc_count = Document.objects.filter(workspace=workspace).count()
        member_count = WorkspaceMember.objects.filter(workspace=workspace).count()
        # Total comments across all documents in this workspace
        total_comments = Comment.objects.filter(
            document__workspace=workspace
        ).count()

        return Response({
            "workspace_id": str(workspace.id),
            "workspace_name": workspace.name,
            "document_count": doc_count,
            "member_count": member_count,
            "total_comments": total_comments,
        })


# ---------------------------------------------------------------------------
# DocumentViewSet
    # POST /api/documents/             — create + first version (atomic)
    # PUT  /api/documents/{id}/        — update + new version (atomic)
    # GET  /api/documents/             — list with filters
    # GET  /api/documents/{id}/versions/ — all versions ordered
    # GET  /api/documents/{id}/stats/    — version/comment/contributor counts
    # POST /api/documents/{id}/tags/     — add tags
# ---------------------------------------------------------------------------
class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer
    http_method_names = ["get", "post", "put"]

    def get_queryset(self):
        # create a queryset for documents with select_related on workspace and created_by to avoid N+1 in the list endpoint, and prefetch_related on tags for efficient tag name access in the serializer.
        qs = (
            Document.objects
            .select_related("workspace", "created_by")
            .prefetch_related("tags")   # avoids N+1 on tag_names in serializer
        )

        # Optional filters via query params: ?workspace=, ?status=, ?tag=, ?search=
        workspace_id = self.request.query_params.get("workspace")
        doc_status = self.request.query_params.get("status")
        tag_name = self.request.query_params.get("tag")
        search = self.request.query_params.get("search")

        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)

        if doc_status:
            qs = qs.filter(status=doc_status)

        if tag_name:
            qs = qs.filter(tags__name__icontains=tag_name)

        if search:
            # Q objects: OR filter across title and content
            qs = qs.filter(
                Q(title__icontains=search) | Q(content__icontains=search)
            )

        return qs.distinct()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Creates the Document AND its first DocumentVersion atomically.
        try:
            with transaction.atomic():
                # Step 1: save the document
                document = serializer.save()

                # Step 2: create version 1 in the same transaction
                DocumentVersion.objects.create(
                    document=document,
                    content=document.content,
                    version_number=1,           # first version is always 1
                    saved_by=document.created_by,
                )

                # Step 3: write AuditLog inside the same atomic block
                AuditLog.objects.create(
                    actor=document.created_by,
                    action="created",
                    model_name="Document",
                    object_id=str(document.id),
                )

        # If version creation fails, the document creation also rolls back.
        except IntegrityError as e:
            return Response(
                {"error": f"Document creation failed: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        """
        Updates Document content and creates a new DocumentVersion atomically.
        version_number = existing versions count + 1 (per-document counter).
        """
        try:
            # Get the document to update from pk in URL i.e. /api/documents/{id}/ to ensure we update the correct document and handle 404 if not found.
            document = Document.objects.get(pk=kwargs["pk"])
        except Document.DoesNotExist:
            return Response(
                {"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND
            )

        # Validate incoming data against the existing document instance to update it.
        serializer = self.get_serializer(document, data=request.data, partial=False)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                # Step 1: save updated document
                document = serializer.save()

                # Step 2: compute version_number inside the atomic block
                # Document.versions.count() gives current version count BEFORE new one
                next_version = document.versions.count() + 1

                # Step 3: create the new version snapshot
                saved_by_id = request.data.get("saved_by") or request.data.get("created_by")
                saved_by = None
                if saved_by_id:
                    try:
                        saved_by = User.objects.get(pk=saved_by_id)
                    except User.DoesNotExist:
                        pass
                
                # create a new DocumentVersion with the updated content and the user who saved it (if provided and valid)
                DocumentVersion.objects.create(
                    document=document,
                    content=document.content,
                    version_number=next_version,
                    saved_by=saved_by,
                )

                # Step 4: AuditLog in the same atomic block
                AuditLog.objects.create(
                    actor=saved_by,
                    action="updated",
                    model_name="Document",
                    object_id=str(document.id),
                )

        except IntegrityError as e:
            return Response(
                {"error": f"Document update failed: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(serializer.data)

    @action(detail=True, methods=["get"], url_path="versions")
    def versions(self, request, pk=None):
        """
        GET /api/documents/{id}/versions/
        Returns all versions ordered by version_number ascending.
        Uses select_related on saved_by to avoid N+1.
        """
        try:
            document = Document.objects.get(pk=pk)
        except Document.DoesNotExist:
            return Response(
                {"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND
            )

        versions = (
            DocumentVersion.objects
            .filter(document=document)
            .select_related("saved_by")
            .order_by("version_number")
        )
        serializer = DocumentVersionSerializer(versions, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["get"], url_path="stats")
    def stats(self, request, pk=None):
        """
        GET /api/documents/{id}/stats/
        Returns version count, comment count, contributor count.
        Uses aggregate() / annotate() with Count.
        """
        try:
            document = Document.objects.get(pk=pk)
        except Document.DoesNotExist:
            return Response(
                {"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND
            )

        version_count = document.versions.count()
        comment_count = document.comments.count()

        # Contributor count = distinct users who have saved a version
        contributor_count = (
            DocumentVersion.objects
            .filter(document=document)
            .values("saved_by")
            .distinct()
            .count()
        )

        return Response({
            "document_id": str(document.id),
            "title": document.title,
            "version_count": version_count,
            "comment_count": comment_count,
            "contributor_count": contributor_count,
        })

    #POST /api/documents/{id}/tags/
    @action(detail=True, methods=["post"], url_path="tags")
    def add_tags(self, request, pk=None):

        try:
            # Get the document to add tags to from pk in URL i.e. /api/documents/{id}/tags/ to ensure we modify the correct document and handle 404 if not found.
            document = Document.objects.get(pk=pk)
        except Document.DoesNotExist:
            return Response(
                {"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND
            )
        # Expecting a list of tag names in the request body under the "tags" key.
        tag_names = request.data.get("tags", [])
        # Validate that tag_names is a non-empty list; if not, return 400 with an error message.
        if not isinstance(tag_names, list) or not tag_names:
            return Response(
                {"error": "Provide a non-empty list under 'tags'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        added_tags = []
        for name in tag_names:
            # get_or_create avoids duplicates; tag.name is unique
            tag, _ = Tag.objects.get_or_create(name=name.strip().lower())
            tag.documents.add(document)   # ManyToManyField .add()
            added_tags.append(tag.name)

        return Response({
            "document_id": str(document.id),
            "tags_added": added_tags,
            "all_tags": list(document.tags.values_list("name", flat=True)),
        })


# ---------------------------------------------------------------------------
# CommentViewSet
# POST /api/comments/                    — add top-level or reply
# GET  /api/comments/?document={id}      — list threaded comments for a doc
# ---------------------------------------------------------------------------
class CommentViewSet(viewsets.ModelViewSet):
    serializer_class = CommentSerializer
    http_method_names = ["get", "post"]

    def get_queryset(self):
        """
        GET /api/comments/?document={id}
        Returns only top-level comments (parent=None); replies are nested via the serializer's SerializerMethodField.
        Uses select_related on author and document to avoid N+1.
        """
        qs = (
            Comment.objects
            .select_related("author", "document")
            .filter(parent__isnull=True)    # top-level only; replies are nested
        )

        document_id = self.request.query_params.get("document")
        if document_id:
            qs = qs.filter(document_id=document_id)

        return qs


# ---------------------------------------------------------------------------
# TagViewSet — POST /api/tags/  only
# ---------------------------------------------------------------------------
class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    http_method_names = ["post"]

    def create(self, request, *args, **kwargs):
        """
        POST /api/tags/
        Handles UniqueConstraint on tag name — returns 409 if duplicate.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            serializer.save()
        except IntegrityError:
            return Response(
                {"error": "A tag with this name already exists."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# AuditLogViewSet — GET /api/audit-logs/  only
# Supports ?actor_id=<uuid>&from=<datetime>&to=<datetime>
# ---------------------------------------------------------------------------
class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        
        # Start with all logs and select_related on actor for efficient user data access in the serializer.
        qs = AuditLog.objects.select_related("actor")

        # Optional filters via query params: ?actor_id=, ?from=, ?to=
        actor_id = self.request.query_params.get("actor_id")
        from_date = self.request.query_params.get("from")
        to_date = self.request.query_params.get("to")

        if actor_id:
            qs = qs.filter(actor_id=actor_id)

        if from_date:
            qs = qs.filter(timestamp__gte=from_date)

        if to_date:
            qs = qs.filter(timestamp__lte=to_date)

        return qs
