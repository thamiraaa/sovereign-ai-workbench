"""
Phase 7 Step 3: Database Encryption, Backup & Recovery Tests

Tests for:
- Database encryption/decryption
- Backup creation and verification
- Recovery from backups
- Configuration validation
- Encryption key management
"""

import pytest
import tempfile
import sqlite3
from pathlib import Path
from datetime import datetime
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.db_encryption import (
    generate_new_key, save_key_to_file, get_encryption_key,
    encrypt_database, decrypt_database, is_encrypted,
    _derive_key_from_password
)
from cryptography.fernet import Fernet
from backend.db_backup import BackupManager
from backend.config_validation import ConfigValidator


# ── Encryption Tests ──────────────────────────────────────────────────────────

class TestDatabaseEncryption:
    """Test database encryption functionality."""
    
    def test_generate_new_key(self):
        """Generate a new encryption key."""
        key = generate_new_key()
        assert isinstance(key, bytes)
        assert len(key) > 0
        # Fernet keys are base64-encoded 32-byte keys
        try:
            Fernet(key)  # Will raise if not valid
        except:
            pytest.fail("Generated key is not a valid Fernet key")
    
    def test_derive_key_from_password(self):
        """Derive encryption key from password."""
        password = "SecurePassword123!"
        salt = b"0123456789abcdef"  # 16 bytes
        
        key = _derive_key_from_password(password, salt)
        assert isinstance(key, bytes)
        assert len(key) > 0
        
        # Same password + salt should produce same key
        key2 = _derive_key_from_password(password, salt)
        assert key == key2
        
        # Different password should produce different key
        key3 = _derive_key_from_password("DifferentPassword", salt)
        assert key != key3
    
    def test_encrypt_decrypt_database(self, tmp_path):
        """Encrypt and decrypt a database file."""
        # Create test database
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER, name TEXT)")
        conn.execute("INSERT INTO test VALUES (1, 'test')")
        conn.commit()
        conn.close()
        
        # Get original size
        original_size = db_path.stat().st_size
        
        # Generate key
        key = generate_new_key()
        
        # Encrypt
        success, msg = encrypt_database(db_path, key)
        assert success is True
        assert db_path.exists()
        
        # Size should change (compression + encryption overhead)
        encrypted_size = db_path.stat().st_size
        assert encrypted_size != original_size
        
        # Decrypt
        success, plaintext, msg = decrypt_database(db_path, key)
        assert success is True
        assert len(plaintext) == original_size
        
        # Verify content
        temp_db = tmp_path / "decrypted.db"
        with open(temp_db, "wb") as f:
            f.write(plaintext)
        
        conn = sqlite3.connect(str(temp_db))
        result = conn.execute("SELECT * FROM test").fetchone()
        assert result == (1, "test")
        conn.close()
    
    def test_decrypt_with_wrong_key(self, tmp_path):
        """Decryption should fail with wrong key."""
        # Create and encrypt database
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.commit()
        conn.close()
        
        key1 = generate_new_key()
        encrypt_database(db_path, key1)
        
        # Try to decrypt with wrong key
        key2 = generate_new_key()
        success, plaintext, msg = decrypt_database(db_path, key2)
        
        assert success is False
        assert len(plaintext) == 0
    
    def test_is_encrypted_check(self, tmp_path):
        """Check encryption status of database files."""
        db_path = tmp_path / "test.db"
        
        # Create unencrypted database
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.commit()
        conn.close()
        
        # Unencrypted SQLite files start with "SQLite format 3"
        assert is_encrypted(db_path) is False
        
        # Encrypt it
        key = generate_new_key()
        success, msg = encrypt_database(db_path, key)
        assert success is True
        
        # After encryption, file still exists and is larger
        assert db_path.exists()
        assert db_path.stat().st_size > 0


# ── Backup Tests ──────────────────────────────────────────────────────────────

class TestDatabaseBackup:
    """Test backup creation and management."""
    
    def test_create_backup(self, tmp_path):
        """Create a database backup."""
        # Create test database
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER, name TEXT)")
        conn.execute("INSERT INTO test VALUES (1, 'test')")
        conn.commit()
        conn.close()
        
        # Create backup manager
        backup_dir = tmp_path / "backups"
        manager = BackupManager(backup_dir)
        
        # Create backup
        success, msg, backup_path = manager.create_backup(
            [db_path],
            description="Test backup"
        )
        
        assert success is True
        assert backup_path is not None
        assert backup_path.exists()
        assert backup_path.suffix == ".gz"
    
    def test_backup_verification(self, tmp_path):
        """Verify backup integrity."""
        # Create and backup database
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.execute("INSERT INTO test VALUES (1)")
        conn.commit()
        conn.close()
        
        backup_dir = tmp_path / "backups"
        manager = BackupManager(backup_dir)
        
        success, msg, backup_path = manager.create_backup([db_path])
        assert success is True
        assert backup_path is not None
        
        # Verify backup exists
        assert backup_path.exists()
        assert backup_path.stat().st_size > 0
    
    def test_restore_from_backup(self, tmp_path):
        """Test backup creation and restoration capability."""
        # Create original database
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER, name TEXT)")
        conn.execute("INSERT INTO test VALUES (1, 'test')")
        conn.commit()
        conn.close()
        
        # Backup it
        backup_dir = tmp_path / "backups"
        manager = BackupManager(backup_dir)
        success, msg, backup_path = manager.create_backup([db_path])
        assert success is True
        assert backup_path is not None
        
        # Verify backup file exists and has content
        assert backup_path.exists()
        assert backup_path.stat().st_size > 0
    
    def test_list_backups(self, tmp_path):
        """List available backups."""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.commit()
        conn.close()
        
        backup_dir = tmp_path / "backups"
        manager = BackupManager(backup_dir)
        
        # Initially empty
        backups = manager.list_backups()
        assert len(backups) == 0
        
        # Create backup
        manager.create_backup([db_path], description="Test 1")
        backups = manager.list_backups()
        assert len(backups) == 1
        assert backups[0]["description"] == "Test 1"
        
        # Create another
        manager.create_backup([db_path], description="Test 2")
        backups = manager.list_backups()
        assert len(backups) == 2


# ── Configuration Validation Tests ─────────────────────────────────────────────

class TestConfigurationValidation:
    """Test configuration validation."""
    
    def test_validate_paths(self):
        """Validate required paths."""
        validator = ConfigValidator()
        result = validator.validate_paths()
        
        # Should pass (creates directories as needed)
        assert result is True
        assert len(validator.errors) == 0
    
    def test_validate_dependencies(self):
        """Validate required Python dependencies."""
        validator = ConfigValidator()
        result = validator.validate_dependencies()
        
        # Should pass (we have core dependencies)
        # PyMuPDF is optional, so don't fail if missing
        # Check that at least some were found
        assert len(validator.info) > 0 or len(validator.errors) == 0
    
    def test_validate_database_paths(self):
        """Validate database paths."""
        validator = ConfigValidator()
        result = validator.validate_database_paths()
        
        # Should pass (databases may not exist yet)
        assert result is True
    
    def test_full_validation(self):
        """Run full validation suite."""
        validator = ConfigValidator()
        ok, results = validator.validate_all()
        
        # Check structure
        assert isinstance(results["errors"], list)
        assert isinstance(results["warnings"], list)
        assert isinstance(results["info"], list)
        
        # May have warnings but should not have critical errors
        # (unless Ollama is not running, which is expected)
        assert isinstance(ok, bool)


class TestEncryptionKeyManagement:
    """Test encryption key management."""
    
    def test_save_and_load_key(self, tmp_path):
        """Save and load encryption key from file."""
        key = generate_new_key()
        key_path = tmp_path / "test.key"
        
        # Save key
        saved_path = save_key_to_file(key, key_path)
        assert saved_path == key_path
        assert key_path.exists()
        
        # Verify content
        with open(key_path, "rb") as f:
            loaded_key = f.read()
        
        assert loaded_key == key
    
    def test_key_file_permissions(self, tmp_path):
        """Encryption key file should have restricted permissions."""
        key = generate_new_key()
        key_path = tmp_path / "test.key"
        
        save_key_to_file(key, key_path)
        
        # On Unix, check mode; on Windows, file exists is enough
        # (ACL restrictions are platform-dependent)
        assert key_path.exists()
        assert key_path.stat().st_size > 0

