from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Document, AuditLog

# listen for post_save signals on the Document model
@receiver(post_save, sender=Document)
# This function will be called after a Document instance is saved (both on create and update).
def document_post_save(sender, instance, created, **kwargs):
    """
    Writes an AuditLog with:
      actor      = instance.created_by  (the user who owns the document)
      action     = 'created' or 'updated'
      model_name = 'Document'
      object_id  = str(instance.id)

    Note: we use `created` (passed by Django) rather than _state.adding because _state.adding is False by the time post_save fires.
    """
    action = "created" if created else "updated"

    AuditLog.objects.create(
        actor=instance.created_by,
        action=action,
        model_name="Document",
        object_id=str(instance.id),
    )
