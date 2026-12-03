"""Force-trigger the SharePoint download for same-day testing.

Bypasses the async SQLite file queue by writing pipeline_state directly,
so you can test the download flow without waiting for the orchestrator
to set sharepoint_download/running overnight.

Usage (from repo root):
    python -m scripts.ops.force_download
"""

from __future__ import annotations

import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

from lib.connectors.pipeline_state import PipelineState
from scripts.ops.drive_sync_gate import (
    DailySharePointSyncGate,
    force_pipeline_state_for_testing,
    reset_synced_date,
)

DB_PATH = Path(__file__).parent.parent.parent.parent / 'RSA_Health' / 'health.db'
LOCAL_FOLDER = '/tmp/rsa_force_download'
OVERZICHT_SOURCE = Path(__file__).parent.parent.parent / 'RSA_OneDrive'/ 'Overzicht' / '[RSA] Overzicht rapporten.xlsx'


def main() -> int:
    local_path = Path(LOCAL_FOLDER)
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

    gate = DailySharePointSyncGate(
        local_folder=LOCAL_FOLDER,
        drive_folder='RSA',
        token_path='',
        poll_start_hms='00:00:00',
        hard_deadline_hms='06:00:00',
        pipeline_state=ps,
    )

    print(f'Current pipeline state: {ps.get()}')

    reset_synced_date(gate)
    force_pipeline_state_for_testing(
        ps,
        phase='sharepoint_download',
        status='running',
        message='Manual test trigger — force download now',
    )

    print('Forced pipeline state to sharepoint_download/running')
    print(f'Calling gate.ensure_synced() at {datetime.now(timezone.utc).isoformat()}...')

    proceed = gate.ensure_synced(datetime.now())
    print(f'ensure_synced returned: {proceed}')
    print(f'Pipeline state after: {ps.get()}')

    return 0 if proceed else 1


if __name__ == '__main__':
    raise SystemExit(main())
