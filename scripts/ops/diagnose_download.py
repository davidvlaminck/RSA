"""Diagnose the SharePoint download using the REAL sync path.

The old version called validate_local_mirror() directly; that gate was removed
from the sync path, so it no longer reflects what upload/download actually do.
This version exercises scripts.ops.sharepoint_sync.sync_sharepoint_to_local,
which is exactly what the overnight service calls.

Safe by default: it downloads into a throwaway folder so the live mirror is
never touched.

Usage (on the server):
    uv run scripts/ops/diagnose_download.py
    uv run scripts/ops/diagnose_download.py --folder /opt/data-platform/RSA/RSA_OneDrive
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from API.clients.sharepoint import SharepointClient
from scripts.ops.sharepoint_sync import sync_sharepoint_to_local

ENV_KEYS = [
    "SHAREPOINT_CLIENT_ID",
    "SHAREPOINT_TENANT_ID",
    "SHAREPOINT_SITE_URL",
    "SHAREPOINT_CLIENT_SECRET",
]


def check_auth() -> bool:
    print("== 1. Auth + 'AIMData' library lookup ==")
    print("  (credentials are auto-loaded from config/settings_sharepoint.json,")
    print("   not from the SHAREPOINT_* env vars, so those may be MISSING.)")
    try:
        client = SharepointClient(
            client_id=os.getenv("SHAREPOINT_CLIENT_ID"),
            tenant_id=os.getenv("SHAREPOINT_TENANT_ID"),
            site_url=os.getenv("SHAREPOINT_SITE_URL"),
            client_secret=os.getenv("SHAREPOINT_CLIENT_SECRET"),
        )
        lib = client.get_document_library_by_name("AIMData")
        print(f"  AIMData library id: {lib and lib.get('id')}")
        if not lib:
            print("  -> library not found / not accessible with these credentials.")
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  auth/library lookup raised: {type(exc).__name__}: {exc}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--folder",
        help="folder to download into (default: a throwaway temp folder)",
    )
    args = parser.parse_args()

    if not check_auth():
        print("\nAuth failed; fix credentials before testing the download.")
        return 2

    target = args.folder or tempfile.mkdtemp(prefix="rsa_dl_test_")
    print(f"\n== 2. Real download via sync_sharepoint_to_local -> {target} ==")
    print("  (this is the exact call the overnight service makes; may take a while)")
    ok = sync_sharepoint_to_local(target)
    print(f"\n  sync_sharepoint_to_local -> {ok}")
    if ok:
        count = sum(1 for _ in Path(target).rglob("*") if _.is_file())
        print(f"  files downloaded: {count}")
        print("\nSUCCESS: the download path works. The earlier 'Download failed' was")
        print("the removed validate_local_mirror gate, not auth or network.")
    else:
        print("\nFAILED: see the 'sync_library_to_local failed: ...' line above for the reason.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())