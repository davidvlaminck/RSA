"""Force-trigger the SharePoint upload for same-day testing.

Bypasses the async SQLite file queue by writing pipeline_state directly,
so you can test the upload flow without waiting for RSA queries to complete
and the orchestrator to set sharepoint_upload/running.

Usage (from repo root):
    python -m scripts.ops.force_upload
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

from lib.connectors.pipeline_state import PipelineState
from scripts.ops.drive_sync_gate import (
    force_pipeline_state_for_testing,
    upload_after_run,
)

DB_PATH = Path(__file__).parent.parent.parent.parent / 'RSA_Health' / 'health.db'
LOCAL_FOLDER = '/tmp/rsa_force_download'
OVERZICHT_SOURCE = Path(__file__).parent.parent.parent / 'RSA_OneDrive'/ 'Overzicht' / '[RSA] Overzicht rapporten.xlsx'


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--folder",
        help="local folder to upload (default: the /tmp test mirror)",
    )
    args = parser.parse_args()

    local_path = Path(args.folder or LOCAL_FOLDER)

    if args.folder:
        # Real folder (e.g. the live mirror): upload as-is, no synthetic layout.
        if not local_path.exists():
            print(f"Folder not found: {local_path}")
            return 1
    else:
        local_path.mkdir(parents=True, exist_ok=True)

        # Copy the Overzicht workbook so validate_local_mirror passes
        overview_dir = local_path / 'Overzicht'
        overview_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(OVERZICHT_SOURCE, overview_dir / '[RSA] Overzicht rapporten.xlsx')

        # Create Reports/ with a dummy Report#### file (no extension, since
        # _discover_expected_buckets checks item.name[6:].isdigit()).
        reports_dir = local_path / 'Reports'
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / 'Report0042').touch()

        # Create the bucket folder that _discover_expected_buckets will derive.
        bucket_dir = local_path / '0000-0099'
        bucket_dir.mkdir(parents=True, exist_ok=True)

    ps = PipelineState(DB_PATH)

    print(f'Current pipeline state: {ps.get()}')

    force_pipeline_state_for_testing(
        ps,
        phase='sharepoint_upload',
        status='running',
        message='Manual test trigger — force upload now',
    )

    print('Forced pipeline state to sharepoint_upload/running')
    print(f'Calling upload_after_run() at {datetime.now(timezone.utc).isoformat()}...')

    upload_after_run(
        local_folder=str(local_path),
        drive_folder='RSA',
        token_path='',
        pipeline_state=ps,
    )

    print(f'Pipeline state after: {ps.get()}')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
