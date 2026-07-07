"""Nightly pg_dump → Supabase Storage bucket `backups/` (docs/OPS.md).
Keeps 14 days. Restore drill is a manual quarterly runbook item."""

import asyncio
import logging
import os
import tempfile
from datetime import timedelta

import httpx

from munshi_shared import get_settings
from munshi_shared.timeutil import utcnow

log = logging.getLogger(__name__)

KEEP_DAYS = 14


async def backup_database(ctx: dict) -> str:
    s = get_settings()
    stamp = f"{utcnow():%Y%m%d-%H%M%S}"
    filename = f"munshi-{stamp}.dump"
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, filename)
        proc = await asyncio.create_subprocess_exec(
            "pg_dump", "-Fc", "--no-owner", "-f", path, s.database_url,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            log.error("pg_dump failed: %s", stderr.decode()[:500])
            raise RuntimeError("pg_dump failed")
        size = os.path.getsize(path)

        if not s.supabase_url or not s.supabase_service_role_key:
            log.warning("no Supabase storage configured — dump made (%d bytes) but not uploaded", size)
            return filename

        async with httpx.AsyncClient(timeout=300) as client:
            with open(path, "rb") as fh:
                resp = await client.post(
                    f"{s.supabase_url}/storage/v1/object/backups/{filename}",
                    content=fh.read(),
                    headers={
                        "Authorization": f"Bearer {s.supabase_service_role_key}",
                        "Content-Type": "application/octet-stream",
                    },
                )
            if resp.status_code >= 300:
                log.error("backup upload failed: %s %s", resp.status_code, resp.text[:300])
                raise RuntimeError("backup upload failed")

            # prune old backups
            cutoff = utcnow() - timedelta(days=KEEP_DAYS)
            listing = await client.post(
                f"{s.supabase_url}/storage/v1/object/list/backups",
                json={"prefix": "", "limit": 1000},
                headers={"Authorization": f"Bearer {s.supabase_service_role_key}"},
            )
            for obj in listing.json() if listing.status_code == 200 else []:
                created = obj.get("created_at", "")
                if created and created < cutoff.isoformat():
                    await client.delete(
                        f"{s.supabase_url}/storage/v1/object/backups/{obj['name']}",
                        headers={"Authorization": f"Bearer {s.supabase_service_role_key}"},
                    )
    log.info("backup %s uploaded (%d bytes)", filename, size)
    return filename
