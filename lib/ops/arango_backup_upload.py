"""ArangoDB backup upload helper (kept separate from vendored SharePoint client)."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def upload_arango_backup(client, backup_folder, remote_folder_path="ArangoDB", document_library_id=None):
    backup_folder = Path(backup_folder)
    if not backup_folder.exists() or not backup_folder.is_dir():
        logger.warning("ArangoDB backup folder not found, skipping upload: %s", backup_folder)
        return False

    # Each daily backup creates a dated subfolder. Pick the most recently
    # created one by filesystem creation time (st_ctime), not by folder name.
    subfolders = [p for p in backup_folder.iterdir() if p.is_dir()]
    if not subfolders:
        logger.warning("No backup subfolders found, skipping upload: %s", backup_folder)
        return False

    latest_folder = max(subfolders, key=lambda p: p.stat().st_ctime)

    files = [p for p in latest_folder.iterdir() if p.is_file()]
    if not files:
        logger.warning("No backup files found in latest folder, skipping upload: %s", latest_folder)
        return False

    if document_library_id is None:
        library = client.get_document_library_by_name("AIMData")
        if not library:
            logger.error("AIMData document library not found; cannot upload ArangoDB backup.")
            return False
        document_library_id = library.get("id")

    try:
        if remote_folder_path and remote_folder_path.strip("/"):
            remote_folder = client._get_or_create_folder_path(remote_folder_path, document_library_id)
            parent_id = remote_folder["id"]
        else:
            parent_id = "root"

        # Clear the remote folder before uploading new backup
        logger.info("Clearing remote folder contents: %s", remote_folder_path or "root")
        client.clear_folder_contents(parent_id, document_library_id)

        uploaded = 0
        for backup_path in files:
            client._upload_or_update_file(backup_path, parent_id, document_library_id)
            uploaded += 1
        logger.info(
            "ArangoDB backup uploaded %s files from %s (folder: %s)",
            uploaded,
            latest_folder.name,
            backup_folder,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("ArangoDB backup upload failed: %s", exc)
        return False
