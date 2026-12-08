"""
SOVEREIGN AI - Configuration Validation & System Diagnostics Module

Validates runtime configuration, local-only endpoint compliance,
dependencies (including SQLCipher, cryptography, FastAPI, OCR),
Ollama availability, local models, and hardware capabilities.
Never crashes; never leaks secrets.
"""

from __future__ import annotations

import os
import platform
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import requests

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})


def is_local_endpoint(url: str) -> bool:
    """Return True if url points to localhost/loopback or an explicitly permitted private/local host."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host in _LOCAL_HOSTS or host.endswith(".local"):
            return True
        # Private RFC1918 on-premise LAN ranges (explicitly on-prem)
        if host.startswith(("10.", "192.168.")) or (
            host.startswith("172.") and 16 <= int(host.split(".")[1]) <= 31
        ):
            return True
        return False
    except Exception:
        return False


def get_hardware_summary() -> Dict:
    """Detect available CPU, RAM, and GPU info without failing on restricted systems."""
    info: Dict = {
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_cores_logical": os.cpu_count() or 0,
        "cpu_cores_physical": None,
        "ram_total_gb": None,
        "ram_available_gb": None,
        "ram_percent": None,
        "gpu": "Not detected (CPU inference mode)",
    }

    try:
        import psutil
        info["cpu_cores_physical"] = psutil.cpu_count(logical=False)
        vm = psutil.virtual_memory()
        info["ram_total_gb"] = round(vm.total / (1024 ** 3), 2)
        info["ram_available_gb"] = round(vm.available / (1024 ** 3), 2)
        info["ram_percent"] = round(vm.percent, 1)
    except Exception:
        pass

    # Check NVIDIA GPU via nvidia-smi if present (no network)
    try:
        import subprocess
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            info["gpu"] = proc.stdout.strip().splitlines()[0]
    except Exception:
        pass

    # Fallback on Windows: detect GPU adapter name via PowerShell CIM/WMIC if nvidia-smi absent
    if info["gpu"].startswith("Not detected") and platform.system() == "Windows":
        try:
            import subprocess
            proc = subprocess.run(
                ["wmic", "path", "win32_VideoController", "get", "name"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                names = [
                    ln.strip() for ln in proc.stdout.splitlines()
                    if ln.strip() and ln.strip().lower() != "name"
                ]
                if names:
                    info["gpu"] = " / ".join(names[:2])
        except Exception:
            pass

    return info


class ConfigValidator:
    """Validate SOVEREIGN AI configuration."""

    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.info: List[str] = []

    def add_error(self, message: str) -> None:
        self.errors.append(message)
        _log.error("CONFIG ERROR: %s", message)

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)
        _log.warning("CONFIG WARNING: %s", message)

    def add_info(self, message: str) -> None:
        self.info.append(message)
        _log.info("CONFIG INFO: %s", message)

    def validate_paths(self) -> bool:
        paths_to_check = {
            "logs": config.paths.logs,
            "uploads": config.paths.uploads,
            "outputs": config.paths.outputs,
            "knowledge_base": config.paths.knowledge_base,
        }

        all_valid = True
        for name, path in paths_to_check.items():
            if not isinstance(path, Path):
                self.add_error(f"{name} path is not a Path object: {path}")
                all_valid = False
                continue

            try:
                if not path.exists():
                    path.mkdir(parents=True, exist_ok=True)
                    self.add_info(f"Created {name} directory: {path}")

                if not os.access(path, os.W_OK):
                    self.add_error(f"{name} directory is not writable: {path}")
                    all_valid = False
                else:
                    self.add_info(f"✓ {name}: {path}")
            except Exception as exc:
                self.add_error(f"Cannot create {name} directory: {exc}")
                all_valid = False

        return all_valid

    def validate_database_paths(self) -> bool:
        from backend.db_encryption import get_application_db_specs, get_encryption_status

        specs = get_application_db_specs()
        enc_status = get_encryption_status([s["path"] for s in specs])
        all_valid = True

        for spec in specs:
            path = spec["path"]
            name = spec["name"]
            if not isinstance(path, Path):
                self.add_error(f"{name} is not a Path: {path}")
                all_valid = False
                continue

            st = enc_status.get(str(path), {})
            if st.get("exists"):
                if not os.access(path, os.R_OK):
                    self.add_error(f"{name} is not readable: {path}")
                    all_valid = False
                else:
                    size_mb = path.stat().st_size / (1024 * 1024)
                    mode = st.get("mode", "unknown")
                    self.add_info(f"✓ {name}: {path} ({size_mb:.2f} MB, mode={mode})")
                    if spec["sqlcipher_compatible"] and mode == "plaintext_sqlite":
                        self.add_warning(
                            f"{name} is currently plaintext SQLite; migrate to SQLCipher when ready."
                        )
            else:
                self.add_info(f"{name} does not exist yet (created on first use): {path}")

        return all_valid

    def validate_ollama(self) -> bool:
        url = config.ollama.base_url
        if not is_local_endpoint(url):
            self.add_error(
                f"Ollama URL '{url}' is NOT a local/on-premise endpoint! "
                "Cloud endpoints are prohibited by SOVEREIGN security policy."
            )
            return False

        self.add_info(f"Checking local Ollama at {url}...")
        try:
            response = requests.get(f"{url}/api/tags", timeout=config.ollama.health_timeout)
            if response.status_code == 200:
                models = response.json().get("models", [])
                if models:
                    self.add_info(f"✓ Ollama online with {len(models)} model(s)")
                else:
                    self.add_warning("Ollama online but no models installed")
                return True
            self.add_error(f"Ollama returned status {response.status_code}")
            return False
        except requests.ConnectionError:
            self.add_error(f"Cannot connect to Ollama at {url}. Is Ollama running?")
            return False
        except Exception as exc:
            self.add_error(f"Error checking Ollama: {exc}")
            return False

    def validate_models(self) -> bool:
        try:
            response = requests.get(
                f"{config.ollama.base_url}/api/tags",
                timeout=config.ollama.health_timeout,
            )
            if response.status_code != 200:
                self.add_warning("Cannot verify models (Ollama not responding)")
                return False

            available_models = {m["name"] for m in response.json().get("models", [])}
            required = {
                "reasoning": config.models.reasoning,
                "coding": config.models.coding,
                "general": config.models.general,
                "embeddings": config.models.embeddings,
                "vision": config.models.vision,
            }

            all_valid = True
            for task, model_name in required.items():
                if model_name in available_models:
                    self.add_info(f"✓ {task}: {model_name}")
                else:
                    self.add_warning(f"Model not found: {model_name} (configured for {task})")
                    all_valid = False
            return all_valid
        except Exception as exc:
            self.add_warning(f"Cannot verify models: {exc}")
            return False

    def validate_authentication(self) -> bool:
        auth_db = config.paths.logs / "auth.db"
        if auth_db.exists():
            if os.access(auth_db, os.R_OK):
                size_kb = auth_db.stat().st_size / 1024
                self.add_info(f"✓ auth.db exists ({size_kb:.1f} KB)")
                return True
            self.add_error(f"auth.db exists but is not readable: {auth_db}")
            return False
        self.add_warning("auth.db does not exist yet — run setup_admin.py to create initial administrator")
        return True

    def validate_encryption(self) -> bool:
        from backend.db_encryption import SQLCIPHER_AVAILABLE, get_encryption_key, get_sqlcipher_version

        if SQLCIPHER_AVAILABLE:
            ver = get_sqlcipher_version()
            self.add_info(f"✓ SQLCipher driver available (version {ver})")
        else:
            self.add_warning("SQLCipher driver (sqlcipher3) not installed")

        key = get_encryption_key()
        if key is not None:
            source = "SOVEREIGN_DB_KEY" if os.environ.get("SOVEREIGN_DB_KEY") else str(Path.home() / ".sovereign" / "db.key")
            self.add_info(f"✓ Encryption key configured ({source})")
        else:
            self.add_warning("No encryption key configured (set SOVEREIGN_DB_KEY or run configure.ps1 -Action generate-key)")
        return True

    def validate_backup_dir(self) -> bool:
        backup_dir = config.paths.logs / "backups"
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
            if os.access(backup_dir, os.W_OK):
                self.add_info(f"✓ Backup directory: {backup_dir}")
                return True
            self.add_error(f"Backup directory not writable: {backup_dir}")
            return False
        except Exception as exc:
            self.add_error(f"Cannot create backup directory: {exc}")
            return False

    def validate_dependencies(self) -> bool:
        required = {
            "streamlit": "Frontend UI",
            "sqlite3": "Database (stdlib)",
            "sqlcipher3": "SQLCipher live DB encryption",
            "cryptography": "Backup encryption & KDF",
            "requests": "Local HTTP client",
            "pymupdf": "PDF extraction",
            "docx": "DOCX extraction & reporting",
            "openpyxl": "XLSX processing & reporting",
            "reportlab": "PDF reporting",
            "chromadb": "Local vector database",
            "pandas": "Spreadsheet analysis",
            "PIL": "Image handling",
            "fastapi": "Optional HTTP API router",
        }

        all_valid = True
        for module, purpose in required.items():
            try:
                __import__(module)
                self.add_info(f"✓ {module} ({purpose})")
            except ImportError:
                self.add_error(f"Missing dependency: {module} ({purpose})")
                all_valid = False

        # OCR binary check
        try:
            from backend.ocr_manager import check_ocr_status
            ocr = check_ocr_status()
            if ocr.available:
                self.add_info(f"✓ Tesseract OCR: {ocr.version}")
            else:
                self.add_warning(f"Tesseract OCR unavailable: {ocr.message}")
        except Exception as exc:
            self.add_warning(f"OCR check failed: {exc}")

        return all_valid

    def validate_all(self) -> Tuple[bool, Dict]:
        self.errors = []
        self.warnings = []
        self.info = []

        self.add_info("=" * 60)
        self.add_info("SOVEREIGN AI Configuration Validation")
        self.add_info("=" * 60)

        self.validate_dependencies()
        self.validate_paths()
        self.validate_encryption()
        self.validate_database_paths()
        self.validate_authentication()
        self.validate_backup_dir()
        self.validate_ollama()
        self.validate_models()

        self.add_info("=" * 60)
        self.add_info("Validation Summary:")
        self.add_info(f"  Errors: {len(self.errors)}")
        self.add_info(f"  Warnings: {len(self.warnings)}")
        self.add_info(f"  Info: {len(self.info)}")

        all_ok = len(self.errors) == 0
        self.add_info(f"  Status: {'✓ PASS' if all_ok else '✗ FAIL'}")
        self.add_info("=" * 60)

        return all_ok, {
            "errors": self.errors,
            "warnings": self.warnings,
            "info": self.info,
        }

    def print_report(self) -> None:
        if self.errors:
            print("\n❌ ERRORS:")
            for error in self.errors:
                print(f"  - {error}")

        if self.warnings:
            print("\n⚠️  WARNINGS:")
            for warning in self.warnings:
                print(f"  - {warning}")

        if self.info:
            print("\nℹ️  INFO:")
            for info in self.info:
                print(f"  {info}")


def validate_startup() -> Tuple[bool, str]:
    validator = ConfigValidator()
    all_ok, results = validator.validate_all()
    if not all_ok:
        errors_str = "\n".join(results["errors"])
        return False, f"Configuration validation failed:\n{errors_str}"
    return True, "Configuration OK"
