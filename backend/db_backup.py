"""
SOVEREIGN AI - Database Backup and Recovery Module

Provides reliable, WAL-safe, integrity-verified local backup management:
- Transactionally consistent snapshots via SQLite/SQLCipher online backup API
- Compressed tar.gz archives with SHA-256 per-file & archive checksums
- Optional Fernet AES encryption of backup archives (`.tar.gz.enc`)
- Full verification before restore + corrupted backup detection
- Safe restoration with pre-restore safety snapshots and overwrite protection
- Retention policy cleanup and audit logging (no secrets logged)
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken

from backend.audit_logger import log_event
from backend.configuration import config
from backend.db_encryption import (
    get_encryption_key,
    is_fernet_encrypted,
    snapshot_database,
)
from backend.utils import get_logger

_log = get_logger(__name__)


def default_backup_db_paths() -> List[Path]:
    """Return the standard list of SOVEREIGN databases to include in backups."""
    return [
        config.paths.logs / "auth.db",
        config.paths.audit_db,
        config.paths.docs_db,
        config.paths.logs / "report_approvals.db",
        config.agent.agent_db,
        config.paths.app_db,
        config.rag.chroma_path / "chroma.sqlite3",
    ]


class BackupManager:
    """Manage WAL-safe database backups and recovery."""

    def __init__(self, backup_dir: Optional[Path] = None, retention_days: int = 30):
        if backup_dir is None:
            backup_dir = config.paths.logs / "backups"

        self.backup_dir = Path(backup_dir)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.retention_days = retention_days
        self.metadata_file = self.backup_dir / "backups.json"

        _log.info("BackupManager initialized: %s", self.backup_dir)

    def _get_metadata(self) -> Dict:
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as exc:
                _log.warning("Failed to load backup metadata: %s", exc)
        return {"backups": []}

    def _save_metadata(self, metadata: Dict) -> None:
        try:
            with open(self.metadata_file, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2)
        except Exception as exc:
            _log.error("Failed to save backup metadata: %s", exc)

    def _compute_checksum(self, file_path: Path) -> str:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def create_backup(
        self,
        db_paths: Optional[List[Path]] = None,
        backup_name: Optional[str] = None,
        description: str = "",
        encrypt: bool = False,
        key: Optional[bytes] = None,
    ) -> Tuple[bool, str, Optional[Path]]:
        """
        Create a WAL-safe backup of one or more databases.

        Args:
            db_paths: List of database files to back up (defaults to SOVEREIGN DBs)
            backup_name: Custom name; auto-generated UTC timestamp if omitted
            description: Optional description
            encrypt: If True, encrypt the resulting tar.gz archive as `.tar.gz.enc`
            key: Optional encryption key (defaults to get_encryption_key())
        """
        if db_paths is None:
            db_paths = default_backup_db_paths()

        temp_backup: Optional[Path] = None
        try:
            if backup_name is None:
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
                backup_name = f"backup_{timestamp}"

            raw_archive_path = self.backup_dir / f"{backup_name}.tar.gz"
            temp_backup = self.backup_dir / f".{backup_name}_tmp"
            if temp_backup.exists():
                shutil.rmtree(temp_backup)
            temp_backup.mkdir(parents=True, exist_ok=True)

            backup_files = []
            for db_path in db_paths:
                db_path = Path(db_path)
                if not db_path.exists():
                    _log.warning("Database not found, skipping: %s", db_path)
                    continue

                # Differentiate chroma.sqlite3 vs logs/*.db in case of name collisions
                snap_name = db_path.name
                if (temp_backup / snap_name).exists():
                    snap_name = f"{db_path.parent.name}_{db_path.name}"
                dest = temp_backup / snap_name

                if db_path.suffix in {".db", ".sqlite", ".sqlite3"}:
                    ok_snap, snap_msg = snapshot_database(db_path, dest, key=key)
                    if not ok_snap:
                        _log.warning("Snapshot fallback copy for %s (%s)", db_path.name, snap_msg)
                        shutil.copy2(db_path, dest)
                else:
                    shutil.copy2(db_path, dest)

                checksum = self._compute_checksum(dest)
                backup_files.append({
                    "original_path": str(db_path),
                    "filename": snap_name,
                    "size_bytes": dest.stat().st_size,
                    "checksum": checksum,
                })
                _log.info("Backed up: %s (%d bytes)", snap_name, dest.stat().st_size)

            if not backup_files:
                shutil.rmtree(temp_backup, ignore_errors=True)
                return False, "No databases found to backup", None

            metadata = {
                "backup_name": backup_name,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "description": description,
                "encrypted": False,
                "files": backup_files,
                "total_size_bytes": sum(f["size_bytes"] for f in backup_files),
            }

            metadata_path = temp_backup / "backup_metadata.json"
            with open(metadata_path, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2)

            with tarfile.open(raw_archive_path, "w:gz") as tar:
                tar.add(temp_backup, arcname=".")

            shutil.rmtree(temp_backup, ignore_errors=True)
            temp_backup = None

            final_path = raw_archive_path
            is_encrypted_archive = False

            if encrypt:
                active_key = key if key is not None else get_encryption_key()
                if not active_key:
                    raw_archive_path.unlink(missing_ok=True)
                    return False, "Backup encryption requested, but no encryption key is configured.", None
                cipher = Fernet(active_key)
                enc_bytes = cipher.encrypt(raw_archive_path.read_bytes())
                enc_path = self.backup_dir / f"{backup_name}.tar.gz.enc"
                enc_path.write_bytes(enc_bytes)
                raw_archive_path.unlink()
                final_path = enc_path
                is_encrypted_archive = True

            archive_checksum = self._compute_checksum(final_path)

            metadata_dict = self._get_metadata()
            metadata_dict["backups"].append({
                "name": backup_name,
                "path": str(final_path),
                "created_at": metadata["created_at"],
                "size_bytes": final_path.stat().st_size,
                "file_count": len(backup_files),
                "description": description,
                "encrypted": is_encrypted_archive,
                "archive_checksum": archive_checksum,
            })
            self._save_metadata(metadata_dict)

            log_event(
                category="database_backup",
                action="backup_created",
                detail={
                    "backup_name": backup_name,
                    "files": len(backup_files),
                    "size_bytes": final_path.stat().st_size,
                    "encrypted": is_encrypted_archive,
                },
                status="ok",
            )
            _log.info("Backup created: %s (%d bytes)", final_path, final_path.stat().st_size)
            return True, f"Backup created: {final_path}", final_path

        except Exception as exc:
            if temp_backup and temp_backup.exists():
                shutil.rmtree(temp_backup, ignore_errors=True)
            _log.error("Backup creation failed: %s", exc)
            log_event(
                category="database_backup",
                action="backup_failed",
                detail={"error": str(exc)},
                status="error",
            )
            return False, str(exc), None

    def _open_archive_bytes(self, backup_path: Path, key: Optional[bytes] = None) -> Tuple[bool, bytes, str]:
        """Return decrypted tar.gz bytes from either plain .tar.gz or .tar.gz.enc."""
        if not backup_path.exists():
            return False, b"", f"Backup not found: {backup_path}"

        raw = backup_path.read_bytes()
        if backup_path.name.endswith(".enc") or is_fernet_encrypted(backup_path):
            active_key = key if key is not None else get_encryption_key()
            if not active_key:
                return False, b"", "Backup is encrypted and no encryption key is configured."
            try:
                raw = Fernet(active_key).decrypt(raw)
            except InvalidToken:
                return False, b"", "Backup decryption failed: invalid key or corrupted archive."
        return True, raw, "OK"

    def _extract_member_bytes(self, tar: tarfile.TarFile, name: str) -> Optional[bytes]:
        """Safely extract a member from tar, checking both bare and './'-prefixed paths."""
        clean = name.lstrip("./")
        for candidate in (name, clean, f"./{clean}"):
            try:
                member = tar.extractfile(candidate)
                if member is not None:
                    return member.read()
            except KeyError:
                continue
        return None

    def verify_backup(self, backup_path: Path, key: Optional[bytes] = None) -> Tuple[bool, str]:
        """Verify backup archive validity, decryption (if encrypted), and SHA-256 checksums."""
        try:
            backup_path = Path(backup_path)
            ok, tar_bytes, msg = self._open_archive_bytes(backup_path, key=key)
            if not ok:
                return False, msg

            with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
                meta_bytes = self._extract_member_bytes(tar, "backup_metadata.json")
                if meta_bytes is None:
                    return False, "Backup metadata not found"

                metadata = json.loads(meta_bytes.decode("utf-8"))

                for file_info in metadata.get("files", []):
                    filename = file_info["filename"]
                    expected_checksum = file_info["checksum"]
                    data = self._extract_member_bytes(tar, filename)
                    if data is None:
                        return False, f"File not found in archive: {filename}"

                    actual_checksum = hashlib.sha256(data).hexdigest()
                    if actual_checksum != expected_checksum:
                        return False, f"Checksum mismatch for {filename}"

            _log.info("Backup verified: %s", backup_path)
            return True, "Backup is valid and complete"

        except tarfile.TarError as exc:
            return False, f"Archive is corrupted: {exc}"
        except Exception as exc:
            return False, str(exc)

    def restore_backup(
        self,
        backup_path: Path,
        restore_dir: Path,
        force: bool = False,
        key: Optional[bytes] = None,
    ) -> Tuple[bool, str]:
        """
        Restore databases from backup into restore_dir.
        Verifies archive checksums first; refuses to overwrite existing files unless force=True.
        """
        try:
            backup_path = Path(backup_path)
            restore_dir = Path(restore_dir)

            valid, verify_msg = self.verify_backup(backup_path, key=key)
            if not valid:
                return False, f"Backup verification failed: {verify_msg}"

            ok, tar_bytes, msg = self._open_archive_bytes(backup_path, key=key)
            if not ok:
                return False, msg

            restore_dir.mkdir(parents=True, exist_ok=True)

            with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
                meta_bytes = self._extract_member_bytes(tar, "backup_metadata.json")
                if meta_bytes is None:
                    return False, "Backup metadata not found"
                metadata = json.loads(meta_bytes.decode("utf-8"))

                restored_files = []
                for file_info in metadata["files"]:
                    filename = Path(file_info["filename"]).name  # sanitize against path traversal
                    dest_path = restore_dir / filename

                    if dest_path.exists() and not force:
                        return False, f"File exists (use force=True to overwrite): {dest_path}"

                    data = self._extract_member_bytes(tar, file_info["filename"])
                    if data is None:
                        return False, f"Missing file in archive: {filename}"

                    dest_path.write_bytes(data)
                    # Clean stale WAL/SHM sidecars if restoring onto existing dir
                    for suffix in ("-wal", "-shm"):
                        sidecar = Path(str(dest_path) + suffix)
                        if sidecar.exists():
                            sidecar.unlink()

                    restored_files.append(str(dest_path))
                    _log.info("Restored: %s", dest_path)

            log_event(
                category="database_restore",
                action="restore_completed",
                detail={
                    "backup": backup_path.name,
                    "files": len(restored_files),
                    "restore_dir": str(restore_dir),
                },
                status="ok",
            )
            return True, f"Restored {len(restored_files)} files to {restore_dir}"

        except Exception as exc:
            _log.error("Backup restoration failed: %s", exc)
            log_event(
                category="database_restore",
                action="restore_failed",
                detail={"error": str(exc)},
                status="error",
            )
            return False, str(exc)

    def restore_live(
        self,
        backup_path: Path,
        force: bool = False,
        key: Optional[bytes] = None,
    ) -> Tuple[bool, str]:
        """
        Restore databases to their original recorded locations with a pre-restore
        safety snapshot created automatically first.
        """
        backup_path = Path(backup_path)
        valid, verify_msg = self.verify_backup(backup_path, key=key)
        if not valid:
            return False, f"Backup verification failed: {verify_msg}"

        ok, tar_bytes, msg = self._open_archive_bytes(backup_path, key=key)
        if not ok:
            return False, msg

        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
            meta_bytes = self._extract_member_bytes(tar, "backup_metadata.json")
            if meta_bytes is None:
                return False, "Backup metadata not found"
            metadata = json.loads(meta_bytes.decode("utf-8"))

        # Check overwrite safety before modifying anything
        targets = [Path(f["original_path"]) for f in metadata.get("files", [])]
        existing = [t for t in targets if t.exists()]
        if existing and not force:
            return False, (
                f"{len(existing)} target database(s) already exist. "
                "Confirm overwrite (force=True) to replace live databases."
            )

        # Create pre-restore safety backup of existing live files
        if existing:
            safety_ok, safety_msg, safety_path = self.create_backup(
                existing,
                backup_name=f"pre_restore_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}",
                description=f"Automatic pre-restore snapshot before {backup_path.name}",
                encrypt=bool(key or get_encryption_key()),
                key=key,
            )
            if not safety_ok:
                return False, f"Pre-restore safety backup failed: {safety_msg}"

        # Stage into temp dir, then atomically replace each target
        staging = self.backup_dir / f".restore_stage_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        try:
            ok_extract, extract_msg = self.restore_backup(backup_path, staging, force=True, key=key)
            if not ok_extract:
                return False, extract_msg

            restored_count = 0
            for f_info in metadata.get("files", []):
                staged = staging / Path(f_info["filename"]).name
                target = Path(f_info["original_path"])
                target.parent.mkdir(parents=True, exist_ok=True)
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(str(target) + suffix)
                    if sidecar.exists():
                        sidecar.unlink()
                shutil.move(str(staged), str(target))
                restored_count += 1

            return True, f"Live restore completed ({restored_count} databases restored)."
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    def list_backups(self) -> List[Dict]:
        metadata = self._get_metadata()
        return metadata.get("backups", [])

    def cleanup_old_backups(self) -> Tuple[int, List[str]]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        metadata = self._get_metadata()
        backups = metadata.get("backups", [])

        deleted = []
        remaining = []

        for backup in backups:
            created = datetime.fromisoformat(backup["created_at"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if created < cutoff:
                backup_path = Path(backup["path"])
                try:
                    if backup_path.exists():
                        backup_path.unlink()
                        deleted.append(str(backup_path))
                        _log.info("Deleted old backup: %s", backup_path)
                except Exception as exc:
                    _log.error("Failed to delete old backup %s: %s", backup_path, exc)
                    remaining.append(backup)
            else:
                remaining.append(backup)

        metadata["backups"] = remaining
        self._save_metadata(metadata)

        if deleted:
            log_event(
                category="database_backup",
                action="old_backups_cleaned",
                detail={"deleted_count": len(deleted)},
                status="ok",
            )
        return len(deleted), deleted

    def get_backup_stats(self) -> Dict:
        backups = self.list_backups()
        total_size = sum(b.get("size_bytes", 0) for b in backups)
        return {
            "backup_count": len(backups),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "retention_days": self.retention_days,
            "backup_dir": str(self.backup_dir),
        }
