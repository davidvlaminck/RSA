"""Diagnose why the SharePoint download fails in the overnight service.

Safe by default: it only checks credentials + validates the local mirror layout
(it does NOT touch the network beyond a read-only library lookup, and it never
clears the live mirror).

Usage (on the server, as the same user that runs the overnight process):
    python scripts/ops/diagnose_download.py
    python scripts/ops/diagnose_download.py --folder /opt/data-platform/RSA/RSA_OneDrive

To also attempt a REAL download (WARNING: this clears the target folder first),
point it at a throwaway folder:
    python scripts/ops/diagnose_download.py --folder /tmp/rsa_dl_test --download
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from API.clients.sharepoint import SharepointClient

ENV_KEYS = [
    "SHAREPOINT_CLIENT_ID",
    "SHAREPOINT_TENANT_ID",
    "SHAREPOINT_SITE_URL",
    "SHAREPOINT_CLIENT_SECRET",
]


def check_env() -> bool:
    print("== 1. Credentials in THIS process's environment ==")
    all_set = True
    for key in ENV_KEYS:
        val = os.getenv(key)
        if val:
            shown = f"set (len={len(val)})"
        else:
            shown = "MISSING"
            all_set = False
        print(f"  {key}: {shown}")
    if all_set:
        print("  -> all four are present in this shell.")
    else:
        print("  -> at least one is MISSING. If the overnight service lacks these,")
        print("     the download fails immediately with no useful log line.")
    return all_set


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--folder",
        default="/opt/data-platform/RSA/RSA_OneDrive",
        help="local mirror folder (default: /opt/data-platform/RSA/RSA_OneDrive)",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="also run a REAL download (clears --folder first!). Use a throwaway folder.",
    )
    args = parser.parse_args()

    env_ok = check_env()

    print("\n== 2. Validate local mirror layout ==")
    print(f"  folder: {args.folder}")
    try:
        client = SharepointClient(
            client_id=os.getenv("SHAREPOINT_CLIENT_ID"),
            tenant_id=os.getenv("SHAREPOINT_TENANT_ID"),
            site_url=os.getenv("SHAREPOINT_SITE_URL"),
            client_secret=os.getenv("SHAREPOINT_CLIENT_SECRET"),
        )
        ok, reason = client.validate_local_mirror(Path(args.folder))
        print(f"  validate_local_mirror -> ok={ok} reason={reason!r}")
        if not ok:
            print("  -> THIS is why the gate reports 'Download failed' with no detail:")
            print("     validation fails before any download happens.")
    except Exception as exc:  # noqa: BLE001
        print(f"  validate raised: {type(exc).__name__}: {exc}")

    print("\n== 3. SharePoint auth + 'AIMData' library lookup ==")
    try:
        lib = client.get_document_library_by_name("AIMData")
        print(f"  AIMData library id: {lib and lib.get('id')}")
        if not lib:
            print("  -> library not found / not accessible with these credentials.")
    except Exception as exc:  # noqa: BLE001
        print(f"  library lookup raised: {type(exc).__name__}: {exc}")
        print("  -> token/credentials problem (check the 4 env vars above).")

    if args.download:
        print(f"\n== 4. REAL download into {args.folder} (will clear it first) ==")
        try:
            result = client.sync_library_to_local("RSA", args.folder, lib["id"])
            print(f"  sync_library_to_local -> {result}")
        except Exception as exc:  # noqa: BLE001
            print(f"  download raised: {type(exc).__name__}: {exc}")
    else:
        print("\n(4. skipped. Add --download with a throwaway --folder to test a real download.)")

    print("\nDone. The first failing step above is the root cause.")
    return 0 if env_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())