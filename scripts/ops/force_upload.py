"""Force-trigger the SharePoint upload for same-day testing.

Uses the same settings as ``main.py`` (``RSA_SETTINGS`` env or
``config/settings_RSA.json``) so the force path mirrors the production
upload flow: reports first, then the ArangoDB backup.

Bypasses the async SQLite file queue by writing pipeline_state directly,
so you can test the upload flow without waiting for RSA queries to complete
and the orchestrator to set sharepoint_upload/running.

Usage (from repo root):
    python -m scripts.ops.force_upload [--folder /path/to/local/mirror] [--backup /path/to/arango_backup_folder] [--settings /path/to/settings_RSA.json] [--create-test-mirror]
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

from lib.connectors.pipeline_state import PipelineState
from main import _default_settings_path, _load_runtime_config
from scripts.ops.drive_sync_gate import (
    force_pipeline_state_for_testing,
    upload_after_run,
)

OVERZICHT_SOURCE = Path(__file__).parent.parent.parent / 'RSA_OneDrive' / 'Overzicht' / '[RSA] Overzicht rapporten.xlsx'


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--folder",
        help="local folder to upload (default: settings local_folder / RSA_OneDrive)",
    )
    parser.add_argument(
        "--backup",
        help="ArangoDB backup folder to upload after the reports "
             "(default: settings arango_backup_path)",
    )
    parser.add_argument(
        "--settings",
        help="path to settings_RSA.json (default: RSA_SETTINGS env or config/settings_RSA.json)",
    )
    parser.add_argument(
        "--create-test-mirror",
        action="store_true",
        help="build a synthetic test mirror in /tmp/rsa_force_download instead of "
             "uploading the settings local_folder",
    )
    args = parser.parse_args()

    settings_path = args.settings or _default_settings_path()
    cfg = _load_runtime_config(settings_path)

    if args.create_test_mirror:
        # Synthetic test mirror: build the layout validate_local_mirror expects.
        local_path = Path(args.folder or '/tmp/rsa_force_download')
        local_path.mkdir(parents=True, exist_ok=True)
        overview_dir = local_path / 'Overzicht'
        overview_dir.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(OVERZICHT_SOURCE, overview_dir / '[RSA] Overzicht rapporten.xlsx')
        except shutil.SameFileError:
            pass

        reports_dir = local_path / 'Reports'
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / 'Report0042').touch()

        bucket_dir = local_path / '0000-0099'
        bucket_dir.mkdir(parents=True, exist_ok=True)
    else:
        # Use the settings local_folder (same as main.py) as the upload target.
        local_path = Path(args.folder or cfg['local_folder'])
        if not local_path.exists():
            logger.error('Folder not found: %s', local_path)
            return 1

    drive_folder = cfg['sharepoint_folder']
    backup_path = Path(args.backup or cfg.get('arango_backup_path') or '')

    pipeline_cfg = cfg.get('pipeline_state', {})
    db_path = pipeline_cfg.get('db_path', '') if isinstance(pipeline_cfg, dict) else ''
    ps = PipelineState(db_path) if db_path else None

    logger.info('Using settings: %s', settings_path)
    logger.info('Current pipeline state: %s', ps.get() if ps else 'N/A (pipeline_state disabled)')

    if ps is not None:
        force_pipeline_state_for_testing(
            ps,
            phase='sharepoint_upload',
            status='running',
            message='Manual test trigger — force upload now',
        )
        logger.info('Forced pipeline state to sharepoint_upload/running')

    logger.info(
        'Calling upload_after_run() at %s',
        datetime.now(UTC).isoformat(),
    )

    upload_after_run(
        local_folder=str(local_path),
        drive_folder=drive_folder,
        token_path='',
        pipeline_state=ps,
    )

    # Separate ArangoDB backup upload (isolated from the report upload).
    if backup_path and backup_path.exists():
        try:
            from API.clients.sharepoint import SharepointClient
            from lib.ops.arango_backup_upload import upload_arango_backup

            client = SharepointClient()
            upload_arango_backup(
                client=client,
                backup_folder=str(backup_path),
                remote_folder_path='ArangoDB',
            )
        except Exception as exc:  # noqa: BLE001
            logger.error('ArangoDB backup upload failed: %s', exc)
            return 1
    elif backup_path:
        logger.warning('ArangoDB backup folder not found, skipping: %s', backup_path)

    logger.info('Pipeline state after: %s', ps.get() if ps else 'N/A')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
