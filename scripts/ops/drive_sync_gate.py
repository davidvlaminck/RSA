from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from lib.connectors.pipeline_state import enqueue_sqlite_job

logger = logging.getLogger(__name__)


class DailySharePointSyncGate:
    """Polls SQLite for the orchestrator's sharepoint-download signal and performs
    the actual SharePoint download when the orchestrator has set the phase to
    ``sharepoint_download``/``running``. The orchestrator drives the state machine;
    RSA only executes the delegated sync work and reports completion back.
    """

    def __init__(
        self,
        local_folder: str,
        drive_folder: str,
        token_path: str,
        poll_start_hms: str = '00:00:00',
        hard_deadline_hms: str = '06:00:00',
        pipeline_state=None,
    ):
        self.local_folder = local_folder
        self.drive_folder = drive_folder
        self.token_path = token_path
        self.poll_start_seconds = self._parse_hms(poll_start_hms)
        self.hard_deadline_seconds = self._parse_hms(hard_deadline_hms)
        self._synced_date = None
        self.pipeline_state = pipeline_state

        logger.info(
            '[SHAREPOINT_SYNC_GATE] Initialized: poll_start=%s, hard_deadline=%s, local_folder=%s, drive_folder=%s',
            poll_start_hms,
            hard_deadline_hms,
            local_folder,
            drive_folder,
        )

    @staticmethod
    def _parse_hms(hms: str) -> int:
        hh, mm, ss = (int(part) for part in hms.split(':'))
        return hh * 3600 + mm * 60 + ss

    @staticmethod
    def _format_hms(total_seconds: int) -> str:
        hh = total_seconds // 3600
        mm = (total_seconds % 3600) // 60
        ss = total_seconds % 60
        return f'{hh:02d}:{mm:02d}:{ss:02d}'

    def _enqueue_pipeline_update(self, phase: str, status: str, message: str) -> None:
        if self.pipeline_state is not None and getattr(self.pipeline_state, 'db_path', ''):
            enqueue_sqlite_job('update_pipeline_state', {
                'updated_at': datetime.now(timezone.utc).isoformat(),
                'phase': phase,
                'status': status,
                'message': message,
            })

    def _pipeline_state(self):
        if self.pipeline_state is None or not getattr(self.pipeline_state, 'db_path', ''):
            return None
        return self.pipeline_state.get()

    def _perform_download(self, now: datetime) -> bool:
        """Execute the delegated SharePoint download and mark completion."""
        from scripts.ops.sharepoint_sync import sync_sharepoint_to_local

        try:
            ok = sync_sharepoint_to_local(self.local_folder)
        except Exception as exc:
            logger.error('[SHAREPOINT_SYNC_GATE] Download failed: %s', exc)
            ok = False

        if ok:
            self._enqueue_pipeline_update(
                'sharepoint_download', 'completed', 'SharePoint download voltooid'
            )
            self._synced_date = now.date()
            logger.info('[SHAREPOINT_SYNC_GATE] Download completed and reported.')
            return True

        self._enqueue_pipeline_update(
            'sharepoint_download', 'failed', 'SharePoint download mislukt'
        )
        logger.error('[SHAREPOINT_SYNC_GATE] Download failed.')
        return False

    def _check_pipeline_state(self, now: datetime) -> tuple[bool, bool]:
        """Check SQLite pipeline_state.

        Returns:
            (should_proceed, should_retry_upload)
        """
        current = self._pipeline_state()
        if not current:
            return False, False

        phase = current.get('phase', '')
        status = current.get('status', '')

        # Delegated download: orchestrator set sharepoint_download/running; RSA performs it.
        if phase == 'sharepoint_download' and status == 'running':
            self._perform_download(now)
            return False, False

        if phase == 'sharepoint_download' and status == 'completed':
            self._synced_date = now.date()
            return True, False

        if phase == 'sharepoint_download' and status == 'failed':
            return False, False

        # Upload delegation: orchestrator set sharepoint_upload/running; RSA performs it.
        if phase == 'sharepoint_upload' and status == 'running':
            return False, True

        if phase == 'sharepoint_upload' and status == 'failed':
            return False, True

        if phase == 'sharepoint_upload' and status == 'completed':
            return True, False

        if phase == 'rsa_queries' and status in ('completed', 'time-out'):
            return True, False

        if phase in (
            'arango_sync',
            'postgis_sync_pausing',
            'postgis_sync_paused',
            'postgis_sync_running',
            'postgis_sync_resuming',
            'rsa_queries',
        ):
            self._synced_date = now.date()
            return True, False

        if phase == 'sharepoint_download' and status == 'starting':
            self._enqueue_pipeline_update(
                'sharepoint_download', 'running',
                'Orchestrator initiated download; waiting for RSA to execute it',
            )
            return False, False

        return False, False

    def ensure_synced(self, now: datetime) -> bool:
        if self._synced_date == now.date():
            logger.debug('[SHAREPOINT_SYNC_GATE] Already synced today (%s).', now.date())
            return True

        now_seconds = now.hour * 3600 + now.minute * 60 + now.second
        logger.debug(
            '[SHAREPOINT_SYNC_GATE] Checking sync for %s at %02d:%02d:%02d (poll_start=%s, hard_deadline=%s)',
            now.date(), now.hour, now.minute, now.second,
            self._format_hms(self.poll_start_seconds),
            self._format_hms(self.hard_deadline_seconds),
        )

        if now_seconds < self.poll_start_seconds:
            wait_seconds = self.poll_start_seconds - now_seconds
            logger.info(
                '[SHAREPOINT_SYNC_GATE] Too early (%02d:%02d:%02d). Waiting %d seconds until poll window opens at %s.',
                now.hour, now.minute, now.second,
                wait_seconds,
                self._format_hms(self.poll_start_seconds),
            )
            return False

        should_proceed, should_retry_upload = self._check_pipeline_state(now)
        if should_retry_upload:
            current = self._pipeline_state()
            logger.info(
                '[SHAREPOINT_SYNC_GATE] Detected pending %s/%s; will retry upload before reports.',
                current.get('phase') if current else 'unknown',
                current.get('status') if current else 'unknown',
            )
            return False
        if should_proceed:
            return True

        if now_seconds >= self.hard_deadline_seconds:
            logger.warning(
                '[SHAREPOINT_SYNC_GATE] Hard deadline (%s) reached without completion. '
                'Proceeding with reports.',
                self._format_hms(self.hard_deadline_seconds),
            )
            self._synced_date = now.date()
            return True

        current = self._pipeline_state()
        logger.info(
            '[SHAREPOINT_SYNC_GATE] Pipeline state is %s; waiting for sharepoint_download to complete.',
            current.get('phase') if current else 'no state yet',
        )

        return False


def upload_after_run(local_folder: str, drive_folder: str, token_path: str, pipeline_state=None) -> None:
    """Delegated SharePoint upload. Always performs the upload regardless of pipeline
    state; reports completion/failure back to the pipeline state.
    """
    if pipeline_state is not None and getattr(pipeline_state, 'db_path', ''):
        current = pipeline_state.get()
        if current:
            logger.info(
                '[UPLOAD] Pipeline state is %s/%s; performing SharePoint upload.',
                current.get('phase'), current.get('status'),
            )

    from scripts.ops.sharepoint_sync import sync_local_to_sharepoint, write_daily_run_log

    write_daily_run_log(local_folder, 'POST_RUN_UPLOAD_START', f'sharepoint_folder=RSA')
    logger.info('[UPLOAD] Starting SharePoint upload from %s', local_folder)
    try:
        ok = sync_local_to_sharepoint(local_folder=local_folder)
    except Exception as exc:
        logger.error('[UPLOAD] SharePoint upload threw exception: %s', exc)
        ok = False

    if ok:
        write_daily_run_log(local_folder, 'POST_RUN_UPLOAD_DONE', f'sharepoint_folder=RSA')
        logger.info('[UPLOAD] SharePoint upload completed successfully')
        if pipeline_state is not None:
            enqueue_sqlite_job('update_pipeline_state', {
                'updated_at': datetime.now(timezone.utc).isoformat(),
                'phase': 'sharepoint_upload',
                'status': 'completed',
                'message': f'drive_folder={drive_folder}',
            })
    else:
        write_daily_run_log(local_folder, 'POST_RUN_UPLOAD_FAILED', f'sharepoint_folder=RSA')
        logger.error('[UPLOAD] SharePoint upload failed')
        if pipeline_state is not None:
            enqueue_sqlite_job('update_pipeline_state', {
                'updated_at': datetime.now(timezone.utc).isoformat(),
                'phase': 'sharepoint_upload',
                'status': 'failed',
                'message': f'drive_folder={drive_folder}',
            })
