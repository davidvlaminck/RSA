#!/usr/bin/env python3
"""
Thin wrapper: launch aql_to_excel_worker.

All shared logic lives in aql_to_excel_worker.py (the single worker). This file
only supplies the query-specific parameters (AQL file, output path, bind vars).
"""
import sys
from pathlib import Path
from datetime import datetime

# Make the repository root importable so the worker module resolves.
repo_root = Path(__file__).resolve().parents[1]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))
PROJECT_ROOT = repo_root.resolve().parents[0]
AQL_FILE = PROJECT_ROOT / r"AQL\Bestekkoppelingen\3_assets_assettypes_bestekken_filter_bestek.aql"
AQL_FILE_NAME = AQL_FILE.stem
from aql_to_excel_worker import main as worker_main

TODAY = datetime.today().strftime('%Y%m%d_%H%M')


if __name__ == "__main__":
    dossiernummers = [
        'VWT/NET/2020/017',
        'II/2024/2',
        'VWT/NET/2020/006',
        'VWT/NET/2021/1',
        'II/2025/1',
        'TTN.156',
        'TTN.133.001',
        'TTN.153',
        'VWT/NET/2023/3',
        'II/2024/1',
        'TTN.161',
        'TTN.136',
        'TTN.155',
        'TPT.007',
        'VWT/NET/2023/2_P4',
    ]

    for dossiernummer in dossiernummers:
        BIND_VARS = (
            '{'
            # '"short_uri": "installatie#Gebouw"'
            # ','
            f'"eDeltaDossiernummer": "{dossiernummer}"'
            '}')

        dossiernummer_cleaned = dossiernummer.replace('/', '')

        sys.argv = [
            "aql_to_excel_wrapper.py",
            "--aql-file", str(AQL_FILE),
            "--out", fr".\out\{TODAY}_{AQL_FILE_NAME}_{dossiernummer_cleaned}.xlsx",
            "--bind", BIND_VARS
        ]
        worker_main()

    sys.exit(0)