"""ArangoDB backup upload helper (kept separate from vendored SharePoint client)."""

from pathlib import Path


def upload_arango_backup(client, backup_path, remote_folder_path="ArangoDB", document_library_id=None):
    import logging

    backup_path = Path(backup_path)
    if not backup_path.exists():
        logging.warning("ArangoDB backup file not found, skipping upload: %s", backup_path)
        return False

    if document_library_id is None:
        library = client.get_document_library_by_name("AIMData")
        if not library:
            logging.error("AIMData document library not found; cannot upload ArangoDB backup.")
            return False
        document_library_id = library.get("id")

    try:
        if remote_folder_path and remote_folder_path.strip("/"):
            remote_folder = client._get_or_create_folder_path(remote_folder_path, document_library_id)
            parent_id = remote_folder["id"]
        else:
            parent_id = "root"

        client._upload_or_update_file(backup_path, parent_id, document_library_id)
        logging.info("ArangoDB backup uploaded successfully: %s", backup_path.name)
        return True
    except Exception as exc:
        logging.error("ArangoDB backup upload failed: %s", exc)
        return False
