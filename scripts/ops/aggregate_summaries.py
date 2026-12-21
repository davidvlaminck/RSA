"""Aggregator for staged summary JSON files.

Scans a staging directory, claims files (moves to processing/), applies operations using ExcelOutput,
and moves processed files to processed/ or failed/.

Usage (dry-run):
  python scripts/ops/aggregate_summaries.py --staged-dir RSA_OneDrive/staged_summaries --dry-run

Usage (real run):
  python scripts/ops/aggregate_summaries.py --staged-dir RSA_OneDrive/staged_summaries --output-dir RSA_OneDrive --limit 100
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Dict
from datetime import datetime
from zoneinfo import ZoneInfo
import re
import sys

repo_root = Path(__file__).resolve().parents[2]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from outputs.excel import ExcelOutput, OVERVIEW_WORKBOOK_NAMES
from outputs.summary_stager import _ensure_dirs
from openpyxl import Workbook

logging.basicConfig(level=logging.INFO, format='[AGG] %(asctime)s %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
BRUSSELS = ZoneInfo('Europe/Brussels')


def _normalize_to_brussels_string(val) -> str:
    if val is None:
        return ''
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val).strip()
    if s == '':
        return ''
    try:
        iso = s.replace('Z', '+00:00') if s.endswith('Z') else s
        dt = None
        try:
            dt = datetime.fromisoformat(iso)
        except Exception:
            dt = None
        if dt is None:
            fmts = [
                '%Y-%m-%d %H:%M:%S',
                '%Y-%m-%dT%H:%M:%S.%f%z',
                '%Y-%m-%dT%H:%M:%S%z',
                '%Y-%m-%d %H:%M:%S%z',
                '%Y-%m-%dT%H:%M:%S.%f',
                '%Y-%m-%dT%H:%M:%S',
            ]
            for f in fmts:
                try:
                    dt = datetime.strptime(s, f)
                    break
                except Exception:
                    dt = None
        if dt is None:
            m = re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}:?\d{2}|Z)?", s)
            if m:
                piece = m.group(0).replace('Z', '+00:00')
                try:
                    dt = datetime.fromisoformat(piece)
                except Exception:
                    dt = None
        if dt is None:
            return s
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BRUSSELS)
        dt_utc = dt.astimezone(BRUSSELS)
        return dt_utc.strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        return str(val)


def apply_payload(excel: ExcelOutput, payload: Dict[str, Any], output_dir: Path, wb=None) -> Path | None:
    op = payload['operation']
    fname = payload.get('excel_filename') or payload.get('spreadsheet_id')
    sheet = payload['sheet']

    # If payload contains a report name, prefer locating the workbook by scanning
    # all workbooks for the report entry in Overzicht column F (report number).
    report_name = payload.get('meta', {}).get('report')
    wb_path = None
    # Prefer the canonical summary workbook if present when updating the Overzicht sheet
    try:
        # Use the ExcelOutput's configured output_dir (absolute) so resolution
        # matches ExcelOutput._resolve_workbook_path and any mappings discovered
        # earlier when grouping writes. This avoids inconsistencies when a
        # relative Path(output_dir) differs from the ExcelOutput instance's
        # resolved output directory and prevents selecting the wrong workbook.
        overview_root = Path(getattr(excel, 'output_dir', Path(output_dir))) / 'Overzicht'
        preferred_summary = overview_root / '[RSA] Overzicht rapporten.xlsx'
        legacy_summary = Path(getattr(excel, 'output_dir', Path(output_dir))) / '[RSA] Overzicht rapporten.xlsx'
        if payload.get('sheet') == 'Overzicht':
            if preferred_summary.exists():
                wb_path = preferred_summary.resolve()
                logger.debug('Using explicit summary workbook %s for Overzicht writes', wb_path)
            elif legacy_summary.exists():
                wb_path = legacy_summary.resolve()
                logger.debug('Using legacy summary workbook %s for Overzicht writes', wb_path)
    except Exception:
        logger.debug('Failed to check preferred summary workbook', exc_info=True)

    # Fallback: resolve workbook path using the ExcelOutput resolver (mapping / filename rules)
    if wb_path is None:
        try:
            wb_path = excel._resolve_workbook_path(fname)
            logger.debug('Resolved workbook path for "%s" -> %s (exists=%s)', fname, wb_path, wb_path.exists())
        except Exception:
            logger.debug('Failed to resolve workbook path for %s', fname, exc_info=True)

    if op == 'append_row':
        if wb is not None:
            row = payload['row']
            if sheet not in wb.sheetnames:
                wb.create_sheet(sheet)
            ws = wb[sheet]
            existing = []
            for r in ws.iter_rows(values_only=True):
                existing.append(list(r))
            if len(existing) > 0:
                combined = [existing[0]] + [row] + existing[1:]
            else:
                combined = [row]
            max_row = ws.max_row or 0
            if max_row > 0:
                ws.delete_rows(1, max_row)
            for r_idx, row_data in enumerate(combined, 1):
                for c_idx, val in enumerate(row_data, 1):
                    ws.cell(row=r_idx, column=c_idx).value = val
            return wb_path

        row = payload['row']
        # append by reading existing rows and writing back with new appended row via write_data_to_sheet
        existing = excel.read_data_from_sheet(str(wb_path), sheet) or []
        # Preserve header: if sheet has header, insert new row after header (index 0 -> header)
        # Determine if first row looks like header (simple heuristic: values are strings and not UUIDs)
        if len(existing) > 0:
            # insert after header: keep existing[0] as header, new row becomes position 1
            combined = [existing[0]] + [row] + existing[1:]
        else:
            combined = [row]
        excel.write_data_to_sheet(wb_path, sheet, combined, overwrite=True)
        # If this is the Historiek sheet (DQReport writes), apply automatic column
        # resizing so the newly appended data is visible without manual adjustment.
        try:
            # determine number of columns from header if present else from the new row
            num_cols = 0
            if combined and isinstance(combined, list) and len(combined) > 0 and isinstance(combined[0], (list, tuple)):
                num_cols = len(combined[0])
            elif isinstance(row, (list, tuple)):
                num_cols = len(row)
            if num_cols > 0:
                try:
                    excel.automatic_resize_columns(wb_path, sheet, number_of_columns=num_cols)
                except Exception:
                    logger.exception('Failed automatic resize for %s sheet %s', wb_path, sheet)
        except Exception:
            logger.exception('Failed to schedule automatic resize for %s sheet %s', wb_path, sheet)
        return wb_path.resolve()

    elif op == 'write_cell':
        cell = payload['cell']
        value = payload['value']
        report_name = (payload.get('meta', {}).get('report') or '').strip().lower()

        wb_path = Path(wb_path).resolve()
        logger.debug('Applying write_cell to workbook %s sheet %s cell %s (report=%s)', wb_path, sheet, cell, payload.get('meta', {}).get('report'))

        # Ensure we have an in-memory workbook to write into. If the caller
        # passed one, reuse it; otherwise load it ourselves and persist once.
        own_wb = wb is None
        if own_wb:
            try:
                wb = excel._load_workbook_resilient(wb_path)
            except Exception as exc:
                if wb_path.name not in OVERVIEW_WORKBOOK_NAMES:
                    raise
                logger.warning('Summary workbook %s could not be opened (%s); replacing it with a fresh template', wb_path, exc)
                wb = Workbook()
                wb.active.title = 'Overzicht'
                wb.create_sheet('Historiek')

        def _resolve_overzicht_row(target_row: int) -> int:
            if sheet != 'Overzicht' or not report_name:
                return target_row
            try:
                if sheet not in wb.sheetnames:
                    return target_row
                ws = wb[sheet]
                max_search = min(5000, ws.max_row or 1000)
                for r in range(4, max_search + 1):
                    fv = ws.cell(row=r, column=6).value
                    if fv and str(fv).strip().lower() == report_name:
                        return r
                append_row = max(4, (ws.max_row or 0) + 1)
                for r in range(4, max(4, (ws.max_row or 0)) + 1):
                    fv = ws.cell(row=r, column=6).value
                    if fv is None or str(fv).strip() == '':
                        append_row = r
                        break
                ws.cell(row=append_row, column=6).value = payload.get('meta', {}).get('report')
                return append_row
            except Exception:
                return target_row

        # Normalize timestamp for Overzicht column C
        col_letters = ''.join([c for c in cell if c.isalpha()])
        if sheet == 'Overzicht' and col_letters.upper() == 'C':
            if isinstance(value, list) and len(value) >= 1:
                try:
                    normalized = _normalize_to_brussels_string(value[0])
                    value[0] = normalized
                    logger.info('Overzicht C write: report=%s workbook=%s cell=%s payload_normalized=%s',
                                payload.get('meta', {}).get('report'), str(wb_path), cell, normalized)
                except Exception:
                    pass
            else:
                try:
                    normalized = _normalize_to_brussels_string(value)
                    value = normalized
                    logger.info('Overzicht C write normalize (scalar): report=%s workbook=%s cell=%s after=%s',
                                payload.get('meta', {}).get('report'), str(wb_path), cell, normalized)
                except Exception:
                    pass

        row_digits = ''.join([c for c in cell if c.isdigit()])
        base_row_index = int(row_digits) if row_digits else 1
        target_row_index = _resolve_overzicht_row(base_row_index)

        if sheet not in wb.sheetnames:
            wb.create_sheet(sheet)
        ws = wb[sheet]

        if isinstance(value, list):
            from outputs.sheets_cell import SheetsCell
            sc = SheetsCell(cell)
            col_index = sc._column_int
            row_index = target_row_index
            for i, v in enumerate(value):
                ws.cell(row=row_index, column=col_index + i).value = v
        else:
            from outputs.sheets_cell import SheetsCell
            sc = SheetsCell(cell)
            if isinstance(value, dict) and isinstance(value.get('hyperlink'), str):
                ws_cell = ws.cell(row=target_row_index, column=sc._column_int)
                ws_cell.value = value.get('display', 'Link')
                ws_cell.hyperlink = value['hyperlink']
            else:
                ws.cell(row=target_row_index, column=sc._column_int).value = value

        # Persist if we loaded the workbook ourselves; otherwise the caller
        # (process_once) owns the final _atomic_save_workbook.
        if own_wb:
            excel._atomic_save_workbook(wb, Path(wb_path))

        return wb_path.resolve()

    elif op == 'increment_cell':
        if wb is not None:
            cell = payload['cell']
            delta = int(payload.get('delta', 1))
            if sheet not in wb.sheetnames:
                wb.create_sheet(sheet)
            ws = wb[sheet]
            col_letters = ''.join([c for c in cell if c.isalpha()])
            row_digits = ''.join([c for c in cell if c.isdigit()])
            col_idx = 0
            for c in col_letters:
                col_idx = col_idx * 26 + (ord(c.upper()) - ord('A') + 1)
            row_idx = int(row_digits) if row_digits else 1
            current = ws.cell(row=row_idx, column=col_idx).value or 0
            ws.cell(row=row_idx, column=col_idx).value = current + delta
            return wb_path

        cell = payload['cell']
        delta = int(payload.get('delta', 1))
        excel.update_row_by_adding_number(wb_path, sheet, cell, delta)
        return wb_path

    else:
        raise ValueError(f'Unknown operation: {op}')

    return None


def process_once(staged_dir: Path, output_dir: Path, limit: int = 100, dry_run: bool = True) -> int:
    _ensure_dirs(staged_dir)
    files = sorted([p for p in staged_dir.iterdir() if p.is_file() and p.suffix == '.json'])
    if not files:
        logger.info('No staged files found in %s', staged_dir)
        return 0

    excel = ExcelOutput(output_dir=str(output_dir))

    # First, read all payloads (up to limit) and group write_cell operations that target
    # Overzicht column C by their target workbook/sheet/cell. For those groups, we will
    # consolidate timestamps and perform a single write to avoid races where an older
    # staged file overwrites a newer timestamp.
    to_process = []
    for f in files[:limit]:
        try:
            with open(f, 'r', encoding='utf-8') as fh:
                payload = json.load(fh)
            to_process.append((f, payload))
        except Exception:
            logger.exception('Failed to read staged file %s', f)

    # Group write_cell Overzicht C payloads
    grouped = {}
    others = []

    def _parse_dt_local(val):
        # lightweight parser: reuse logic similar to _parse_dt in apply_payload
        if val is None:
            return None
        if isinstance(val, datetime):
            dt = val
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=BRUSSELS)
            return dt.astimezone(BRUSSELS)
        s = str(val).strip()
        if s == '':
            return None
        iso = s.replace('Z', '+00:00') if s.endswith('Z') else s
        try:
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=BRUSSELS)
            return dt.astimezone(BRUSSELS)
        except Exception:
            pass
        fmts = [
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%dT%H:%M:%S.%f%z',
            '%Y-%m-%dT%H:%M:%S%z',
            '%Y-%m-%d %H:%M:%S%z',
            '%Y-%m-%dT%H:%M:%S.%f',
            '%Y-%m-%dT%H:%M:%S',
        ]
        for ffmt in fmts:
            try:
                dt = datetime.strptime(s, ffmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=BRUSSELS)
                return dt.astimezone(BRUSSELS)
            except Exception:
                continue
        m = re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}:?\d{2}|Z)?", s)
        if m:
            piece = m.group(0).replace('Z', '+00:00')
            try:
                dt = datetime.fromisoformat(piece)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=BRUSSELS)
                return dt.astimezone(BRUSSELS)
            except Exception:
                return None
        return None

    for f, payload in to_process:
        try:
            if payload.get('operation') == 'write_cell' and payload.get('sheet') == 'Overzicht':
                cell = payload.get('cell', '')
                if cell and cell.upper().startswith('C'):
                    fname = payload.get('excel_filename') or payload.get('spreadsheet_id')
                    wb_path = excel._resolve_workbook_path(fname)
                    report_key = (payload.get('meta', {}).get('report') or '').strip().lower()
                    key = (str(wb_path), payload.get('sheet'), report_key or cell.upper())
                    grouped.setdefault(key, []).append((f, payload))
                    continue
            others.append((f, payload))
        except Exception:
            others.append((f, payload))

    processed = 0
    modified_workbooks = set()

    # Prepare consolidated writes
    consolidated = []
    for key, items in grouped.items():
        wb_path_str, sheet_name, cell = key
        latest_dt = None
        latest_payload = None
        for f, payload in items:
            val = payload.get('value')
            candidate = None
            if isinstance(val, list) and len(val) > 0:
                candidate = _parse_dt_local(val[0])
            else:
                candidate = _parse_dt_local(val)
            if candidate and (latest_dt is None or candidate > latest_dt):
                latest_dt = candidate
                latest_payload = payload
            elif latest_payload is None:
                latest_payload = payload

        if latest_payload is not None:
            consolidated.append((Path(wb_path_str), latest_payload, items))

    # Group all payloads by workbook and batch apply
    all_writes = []
    unresolved = []
    for wb_path, payload, items in consolidated:
        all_writes.append((wb_path, payload, items))
    for f, payload in others:
        try:
            fname = payload.get('excel_filename') or payload.get('spreadsheet_id')
            wb_path = excel._resolve_workbook_path(fname)
            all_writes.append((wb_path, payload, [(f, payload)]))
        except Exception:
            unresolved.append((f, payload))

    by_wb = {}
    for wb_path, payload, items in all_writes:
        by_wb.setdefault(wb_path, []).append((payload, items))

    for wb_path, writes in by_wb.items():
        wb = None
        if not dry_run:
            try:
                wb = excel._load_workbook_resilient(wb_path)
            except Exception as exc:
                if wb_path.name not in OVERVIEW_WORKBOOK_NAMES:
                    raise
                logger.warning('Summary workbook %s could not be opened (%s); replacing it with a fresh template', wb_path, exc)
                wb = Workbook()
                wb.active.title = 'Overzicht'
                wb.create_sheet('Historiek')

        for payload, items in writes:
            for f, p in items:
                try:
                    processing = staged_dir / 'processing' / f.name
                    f.replace(processing)

                    if dry_run:
                        logger.debug('Dry-run apply %s', p)
                    else:
                        apply_payload(excel, p, output_dir, wb)

                    processed_path = staged_dir / 'processed' / processing.name
                    processing.replace(processed_path)
                    processed += 1
                except Exception as e:
                    logger.exception('Failed to process %s: %s', f, e)
                    try:
                        failed_path = staged_dir / 'failed' / f.name
                        if processing.exists():
                            processing.replace(failed_path)
                    except Exception:
                        pass

        if writes and not dry_run and wb is not None:
            excel._atomic_save_workbook(wb, Path(wb_path))
            modified_workbooks.add(wb_path.resolve())
            try:
                wb.close()
            except Exception:
                pass

    # Process unresolved payloads individually
    for f, payload in unresolved:
        try:
            processing = staged_dir / 'processing' / f.name
            f.replace(processing)
            if dry_run:
                logger.debug('Dry-run apply %s', payload)
            else:
                wb_path = apply_payload(excel, payload, output_dir)
                if wb_path:
                    modified_workbooks.add(wb_path)
            processed_path = staged_dir / 'processed' / processing.name
            processing.replace(processed_path)
            processed += 1
        except Exception as e:
            logger.exception('Failed to process %s: %s', f, e)
            try:
                failed_path = staged_dir / 'failed' / f.name
                if processing.exists():
                    processing.replace(failed_path)
            except Exception:
                pass

    # Log modified workbooks
    if modified_workbooks:
        logger.info('Modified workbooks:')
        for wb in modified_workbooks:
            logger.info(' - %s', wb)

    return processed


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--staged-dir', default='RSA_OneDrive/staged_summaries')
    p.add_argument('--output-dir', default='RSA_OneDrive')
    p.add_argument('--limit', type=int, default=100)
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    staged_dir = Path(args.staged_dir)
    output_dir = Path(args.output_dir)

    logger.info('Scanning staged dir %s', staged_dir)
    n = process_once(staged_dir, output_dir, limit=args.limit, dry_run=args.dry_run)
    logger.info('Processed %d staged files', n)


if __name__ == '__main__':
    main()


