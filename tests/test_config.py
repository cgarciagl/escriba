import json
import os
import stat

import pytest

from escriba.core.config import ConfigManager


class TestConfigManagerLoad:
    def test_load_creates_default_when_no_file(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        data = ConfigManager.load()

        assert data == {
            "api_key": "",
            "model": "gemini-3.5-flash-lite",
            "autostart": True,
            "language": "es",
        }
        assert config_file.exists()
        assert json.loads(config_file.read_text(encoding="utf-8")) == data

    def test_load_reads_existing_config(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(
            json.dumps({"api_key": "abc123", "model": "gemini-2.5-flash", "autostart": False}), encoding="utf-8"
        )
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        data = ConfigManager.load()

        assert data == {"api_key": "abc123", "model": "gemini-2.5-flash", "autostart": False}

    @pytest.mark.skipif(os.name == "nt", reason="Los permisos POSIX no aplican en Windows")
    def test_existing_config_permissions_are_restricted_on_load(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"api_key": "secreta"}), encoding="utf-8")
        config_file.chmod(0o644)
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.load()

        assert stat.S_IMODE(config_file.stat().st_mode) == 0o600

    def test_load_handles_corrupted_file(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text("not valid json", encoding="utf-8")
        if os.name != "nt":
            config_file.chmod(0o644)
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        data = ConfigManager.load()

        if os.name != "nt":
            backups = list(tmp_path.glob("config.json.corrupt-*"))
            assert len(backups) == 1
            assert stat.S_IMODE(backups[0].stat().st_mode) == 0o600

        assert data == {
            "api_key": "",
            "model": "gemini-3.5-flash-lite",
            "autostart": True,
            "language": "es",
        }

    def test_cache_avoids_reload(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.load()
        config_file.write_text(
            json.dumps({"api_key": "changed", "autostart": False}), encoding="utf-8"
        )

        data = ConfigManager.load()
        assert data["api_key"] == ""

    def test_cache_reset_reloads(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.load()
        config_file.write_text(
            json.dumps({"api_key": "changed", "autostart": False}), encoding="utf-8"
        )
        ConfigManager._cache = None

        data = ConfigManager.load()
        assert data["api_key"] == "changed"


class TestConfigManagerSave:
    def test_save_persists_to_disk(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.save({"api_key": "saved", "autostart": True})

        assert json.loads(config_file.read_text(encoding="utf-8")) == {
            "api_key": "saved",
            "autostart": True,
        }

    def test_failed_save_does_not_update_cache(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.save({"api_key": "persistida"})
        monkeypatch.setattr(
            "escriba.core.config.os.replace",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("disco lleno")),
        )

        with pytest.raises(OSError, match="disco lleno"):
            ConfigManager.save({"api_key": "no persistida"})

        assert ConfigManager.get("api_key") == "persistida"
        assert json.loads(config_file.read_text(encoding="utf-8"))["api_key"] == "persistida"

    def test_save_updates_cache(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.save({"api_key": "cached", "autostart": False})
        assert ConfigManager._cache["api_key"] == "cached"


class TestConfigManagerGetSet:
    def test_get_returns_value(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(
            json.dumps({"api_key": "mykey", "autostart": False}), encoding="utf-8"
        )
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        assert ConfigManager.get("api_key") == "mykey"

    def test_get_returns_default_for_missing_key(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        result = ConfigManager.get("nonexistent", "default_val")
        assert result == "default_val"

    def test_set_updates_and_persists(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.set("api_key", "new_key")

        data = ConfigManager.load()
        assert data["api_key"] == "new_key"
        assert (
            json.loads(config_file.read_text(encoding="utf-8"))["api_key"] == "new_key"
        )

    def test_set_adds_new_key(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.set("custom_key", "custom_value")

        assert ConfigManager.get("custom_key") == "custom_value"

    def test_save_with_unicode(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.save({"api_key": "ñóü", "autostart": True})

        saved = json.loads(config_file.read_text(encoding="utf-8"))
        assert saved["api_key"] == "ñóü"


class TestConfigManagerApiKey:
    def test_get_api_key_returns_empty_by_default(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        assert ConfigManager.get_api_key() == ""

    def test_get_api_key_after_set(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.set("api_key", "my-key-123")
        assert ConfigManager.get_api_key() == "my-key-123"

    def test_is_configured_false_when_no_key(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        assert ConfigManager.is_configured() is False

    def test_is_configured_false_when_blank_key(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(
            json.dumps({"api_key": "   ", "autostart": True}), encoding="utf-8"
        )
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        assert ConfigManager.is_configured() is False

    def test_is_configured_true_with_key(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(
            json.dumps({"api_key": "abc", "autostart": True}), encoding="utf-8"
        )
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        assert ConfigManager.is_configured() is True


class TestConfigManagerModel:
    def test_get_model_default(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        assert ConfigManager.get_model() == "gemini-3.5-flash-lite"

    def test_set_and_get_model(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        ConfigManager.set_model("gemini-2.5-pro")
        assert ConfigManager.get_model() == "gemini-2.5-pro"


class TestApiKeyStorage:
    def test_plain_storage_when_dpapi_unavailable(self, tmp_path, monkeypatch):
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(tmp_path / "config.json"))
        monkeypatch.setattr("escriba.core.config._dpapi_available", lambda: False)

        ConfigManager.set_api_key("  secreta  ")

        assert ConfigManager.get_api_key() == "secreta"
        assert "api_key_enc" not in ConfigManager.load()

    def test_encrypted_storage_when_dpapi_available(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))
        monkeypatch.setattr("escriba.core.config._dpapi_available", lambda: True)
        monkeypatch.setattr("escriba.core.config.encrypt_secret", lambda v: "ENC:" + v[::-1])
        monkeypatch.setattr("escriba.core.config.decrypt_secret", lambda v: v[4:][::-1])

        ConfigManager.set_api_key("secreta")

        on_disk = json.loads(config_file.read_text(encoding="utf-8"))
        assert on_disk["api_key"] == ""
        assert on_disk["api_key_enc"] == "ENC:aterces"
        assert ConfigManager.get_api_key() == "secreta"

    def test_plain_key_is_migrated_to_encrypted(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"api_key": "vieja"}), encoding="utf-8")
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))
        monkeypatch.setattr("escriba.core.config._dpapi_available", lambda: True)
        monkeypatch.setattr("escriba.core.config.encrypt_secret", lambda v: "ENC:" + v)
        monkeypatch.setattr("escriba.core.config.decrypt_secret", lambda v: v[4:])

        assert ConfigManager.get_api_key() == "vieja"

        on_disk = json.loads(config_file.read_text(encoding="utf-8"))
        assert on_disk["api_key"] == ""
        assert on_disk["api_key_enc"] == "ENC:vieja"

    def test_undecryptable_key_returns_empty(self, tmp_path, monkeypatch):
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"api_key": "", "api_key_enc": "basura"}), encoding="utf-8")
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(config_file))

        def boom(_):
            raise OSError("no")

        monkeypatch.setattr("escriba.core.config.decrypt_secret", boom)
        assert ConfigManager.get_api_key() == ""


class TestLegacyMigration:
    @pytest.mark.skipif(os.name == "nt", reason="Los permisos POSIX no aplican en Windows")
    def test_copied_legacy_config_is_restricted_to_current_user(self, tmp_path, monkeypatch):
        legacy = tmp_path / "old" / "config.json"
        legacy.parent.mkdir()
        legacy.write_text(json.dumps({"api_key": "secreta"}), encoding="utf-8")
        legacy.chmod(0o644)
        target = tmp_path / "new" / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(target))
        monkeypatch.setattr("escriba.core.config.LEGACY_CONFIG_FILE", str(legacy))

        ConfigManager.load()

        assert stat.S_IMODE(target.stat().st_mode) == 0o600

    def test_copies_legacy_config(self, tmp_path, monkeypatch):
        legacy = tmp_path / "old" / "config.json"
        legacy.parent.mkdir()
        legacy.write_text(json.dumps({"api_key": "x", "model": "m", "autostart": True}), encoding="utf-8")
        new = tmp_path / "appdata" / "Escriba" / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(new))
        monkeypatch.setattr("escriba.core.config.LEGACY_CONFIG_FILE", str(legacy))

        data = ConfigManager.load()

        assert new.exists()
        assert data["model"] == "m"


class TestKeychainSecrets:
    @pytest.fixture
    def keychain(self, tmp_path, monkeypatch):
        store = {}
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(tmp_path / "config.json"))
        monkeypatch.setattr("escriba.core.config._keychain_available", lambda: True)
        monkeypatch.setattr("escriba.core.config._dpapi_available", lambda: False)
        monkeypatch.setattr("escriba.core.config.keychain_get", lambda n: store.get(n, ""))
        monkeypatch.setattr("escriba.core.config.keychain_set", lambda n, v: store.__setitem__(n, v))
        return store

    def test_secret_goes_to_keychain_not_file(self, keychain, tmp_path):
        ConfigManager.set_api_key("secreta")

        on_disk = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert keychain["api_key"] == "secreta"
        assert on_disk["api_key"] == "" and on_disk["api_key_keychain"] is True
        assert "secreta" not in json.dumps(on_disk)
        assert ConfigManager.get_api_key() == "secreta"

    def test_plain_key_migrates_to_keychain(self, keychain, tmp_path):
        (tmp_path / "config.json").write_text(json.dumps({"api_key": "vieja"}), encoding="utf-8")

        assert ConfigManager.get_api_key() == "vieja"
        assert keychain["api_key"] == "vieja"
        assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["api_key"] == ""

    def test_clearing_removes_marker(self, keychain, tmp_path):
        ConfigManager.set_api_key("x")
        ConfigManager.set_api_key("")
        on_disk = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert "api_key_keychain" not in on_disk
        assert ConfigManager.get_api_key() == ""


class TestLanguageConfig:
    def test_get_and_set_language(self):
        assert ConfigManager.get_language() == "es"
        ConfigManager.set_language("en")
        assert ConfigManager.get_language() == "en"
        # Idioma no soportado vuelve a DEFAULT_LANGUAGE ("es")
        ConfigManager.set_language("fr")
        assert ConfigManager.get_language() == "es"

    def test_tr_switches_between_es_and_en(self):
        from escriba.core.config import tr

        ConfigManager.set_language("es")
        assert tr("tray.config") == "⚙️  Configuración"
        ConfigManager.set_language("en")
        assert tr("tray.config") == "⚙️  Settings"

    def test_detect_system_language_from_locale(self, monkeypatch):
        from escriba.core import config as cfg

        monkeypatch.setattr("escriba.core.config.sys.platform", "linux")
        monkeypatch.setattr("escriba.core.config.locale.getlocale", lambda: ("en_US", "UTF-8"))
        assert cfg.detect_system_language() == "en"

        monkeypatch.setattr("escriba.core.config.locale.getlocale", lambda: ("es_MX", "UTF-8"))
        assert cfg.detect_system_language() == "es"

        monkeypatch.setattr("escriba.core.config.locale.getlocale", lambda: ("fr_FR", "UTF-8"))
        monkeypatch.delenv("LC_ALL", raising=False)
        monkeypatch.delenv("LC_MESSAGES", raising=False)
        monkeypatch.delenv("LANG", raising=False)
        assert cfg.detect_system_language() == "es"



class TestSecretServiceSecrets:
    """Fase 8: secretos de Linux en Secret Service (`secret-tool`), con respaldo en config.json."""

    @pytest.fixture
    def secret_service(self, tmp_path, monkeypatch):
        store = {"lookups": 0}

        def fake_get(name):
            store["lookups"] += 1
            return store.get(name, "")

        def fake_set(name, value):
            if store.get("fail"):
                raise OSError("llavero bloqueado")
            if value:
                store[name] = value
            else:
                store.pop(name, None)

        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(tmp_path / "config.json"))
        monkeypatch.setattr("escriba.core.config._secret_service_available", lambda: True)
        monkeypatch.setattr("escriba.core.config.secret_service_get", fake_get)
        monkeypatch.setattr("escriba.core.config.secret_service_set", fake_set)
        return store

    def _disk(self, tmp_path):
        return json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))

    def test_secret_goes_to_secret_service_not_file(self, secret_service, tmp_path):
        ConfigManager.set_api_key("secreta")

        on_disk = self._disk(tmp_path)
        assert secret_service["api_key"] == "secreta"
        assert on_disk["api_key"] == "" and on_disk["api_key_secret_service"] is True
        assert "secreta" not in json.dumps(on_disk)
        assert ConfigManager.get_api_key() == "secreta"

    def test_reads_are_cached(self, secret_service, tmp_path):
        ConfigManager.set_api_key("secreta")
        for _ in range(5):
            assert ConfigManager.get_api_key() == "secreta"
        assert secret_service["lookups"] == 1

    def test_falls_back_to_file_when_store_fails(self, secret_service, tmp_path):
        secret_service["fail"] = True
        ConfigManager.set_api_key("secreta")

        on_disk = self._disk(tmp_path)
        assert on_disk["api_key"] == "secreta"
        assert "api_key_secret_service" not in on_disk
        assert ConfigManager.get_api_key() == "secreta"

    def test_plain_key_migrates_to_secret_service(self, secret_service, tmp_path):
        (tmp_path / "config.json").write_text(json.dumps({"api_key": "vieja"}), encoding="utf-8")

        assert ConfigManager.get_api_key() == "vieja"
        assert secret_service["api_key"] == "vieja"
        assert self._disk(tmp_path)["api_key"] == ""

    def test_clearing_removes_secret_and_marker(self, secret_service, tmp_path):
        ConfigManager.set_api_key("x")
        ConfigManager.set_api_key("")

        assert "api_key" not in secret_service
        assert "api_key_secret_service" not in self._disk(tmp_path)
        assert ConfigManager.get_api_key() == ""

    def test_marked_secret_without_secret_service_reads_empty(self, secret_service, tmp_path, monkeypatch):
        ConfigManager.set_api_key("secreta")
        ConfigManager._secret_service_cache = {}
        monkeypatch.setattr("escriba.core.config._secret_service_available", lambda: False)
        assert ConfigManager.get_api_key() == ""


class TestUnreadableConfig:
    def test_corrupt_config_is_backed_up_not_overwritten(self, tmp_path, monkeypatch):
        cfg = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(cfg))
        cfg.write_text('{"api_key_enc": "AAA", "model": "x"', encoding="utf-8")  # JSON truncado

        data = ConfigManager.load()

        backups = list(tmp_path.glob("config.json.corrupt-*"))
        assert len(backups) == 1
        assert '"api_key_enc": "AAA"' in backups[0].read_text(encoding="utf-8")
        assert "language" in data  # se recrea la configuración por defecto

    def test_non_object_json_is_treated_as_unreadable(self, tmp_path, monkeypatch):
        cfg = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(cfg))
        cfg.write_text("[1, 2, 3]", encoding="utf-8")

        assert isinstance(ConfigManager.load(), dict)
        assert ConfigManager.get("model")  # no lanza AttributeError
        assert list(tmp_path.glob("config.json.corrupt-*"))


class TestFailedSecretMigration:
    def test_failed_secret_service_migration_is_not_retried_on_every_read(self, tmp_path, monkeypatch):
        calls = []

        def failing_set(name, value):
            calls.append(name)
            raise OSError("llavero bloqueado")

        cfg = tmp_path / "config.json"
        monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(cfg))
        monkeypatch.setattr("escriba.core.config._secret_service_available", lambda: True)
        monkeypatch.setattr("escriba.core.config.secret_service_set", failing_set)
        cfg.write_text(json.dumps({"api_key": "plana"}), encoding="utf-8")

        for _ in range(5):
            assert ConfigManager.get_api_key() == "plana"
        assert calls == ["api_key"]
