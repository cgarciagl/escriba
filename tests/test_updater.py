import hashlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from unittest.mock import MagicMock, patch

import pytest

from escriba.core import updater
from escriba.core.updater import (
    ReleaseInfo,
    UpdateCancelled,
    apply_update_and_restart,
    can_auto_install,
    check_for_update,
    download_and_prepare,
    is_newer_version,
    parse_version,
    platform_asset_name,
    should_auto_check,
)


class TestVersionComparison:
    def test_parse_version_strips_v_and_suffix(self):
        assert parse_version("v0.0.6") == (0, 0, 6)
        assert parse_version("V1.2.3-beta") == (1, 2, 3)
        assert parse_version("2.0") == (2, 0)

    def test_is_newer_version(self):
        assert is_newer_version("v0.0.7", "0.0.6") is True
        assert is_newer_version("v0.1.0", "0.0.6") is True
        assert is_newer_version("v0.0.6", "0.0.6") is False
        assert is_newer_version("v0.0.5", "0.0.6") is False
        assert is_newer_version("v1.0", "0.9.9") is True


class TestPlatformAssetName:
    def test_assets_by_platform(self):
        assert platform_asset_name("win32") == "Escriba.exe"
        assert platform_asset_name("darwin") == "Escriba-macos.zip"
        assert platform_asset_name("darwin", "arm64") == "Escriba-macos.zip"
        assert platform_asset_name("darwin", "x86_64") == "Escriba-macos-intel.zip"
        assert platform_asset_name("linux") == "Escriba-linux.tar.gz"

    def test_darwin_autodetects_machine(self, monkeypatch):
        monkeypatch.setattr(updater.sys, "platform", "darwin")
        monkeypatch.setattr(updater._platform, "machine", lambda: "x86_64")
        assert platform_asset_name() == "Escriba-macos-intel.zip"
        monkeypatch.setattr(updater._platform, "machine", lambda: "arm64")
        assert platform_asset_name() == "Escriba-macos.zip"


class TestShouldAutoCheck:
    def test_disabled_in_config(self):
        with patch.object(updater.ConfigManager, "get", side_effect=lambda k, d=None: False if k == "auto_update_check" else 0):
            assert should_auto_check(now=1000000) is False

    def test_skips_when_checked_recently(self):
        now = 1_000_000
        def fake_get(k, d=None):
            if k == "auto_update_check":
                return True
            if k == "last_update_check":
                return now - 3600  # hace 1 hora
            return d

        with patch.object(updater.ConfigManager, "get", side_effect=fake_get):
            assert should_auto_check(now=now) is False

    def test_runs_when_interval_elapsed(self):
        now = 1_000_000
        def fake_get(k, d=None):
            if k == "auto_update_check":
                return True
            if k == "last_update_check":
                return now - 90000  # > 24 h
            return d

        with patch.object(updater.ConfigManager, "get", side_effect=fake_get):
            assert should_auto_check(now=now) is True


class TestCheckForUpdate:
    def test_returns_release_info_when_newer_version_available(self):
        payload = {
            "tag_name": "v9.9.9",
            "html_url": "https://github.com/cgarciagl/escriba/releases/tag/v9.9.9",
            "body": "## Novedades\n- Mejora importante",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": platform_asset_name(),
                    "browser_download_url": "https://example.com/asset",
                    "size": 1234,
                    "digest": "sha256:" + "ab" * 32,
                }
            ],
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None

        with (
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch.object(updater.ConfigManager, "set") as mock_set,
        ):
            info, err = check_for_update()

        assert err is None
        assert info is not None
        assert info.version == "9.9.9"
        assert info.asset_url == "https://example.com/asset"
        assert info.asset_sha256 == "ab" * 32
        assert "Mejora importante" in info.release_notes
        mock_set.assert_called_once()

    def test_returns_none_when_up_to_date(self):
        payload = {
            "tag_name": f"v{updater.APP_VERSION}",
            "draft": False,
            "prerelease": False,
            "assets": [],
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None

        with (
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch.object(updater.ConfigManager, "set"),
        ):
            info, err = check_for_update()

        assert info is None
        assert err is None

    def test_ignores_draft_and_prerelease(self):
        payload = {"tag_name": "v9.9.9", "draft": False, "prerelease": True, "assets": []}
        mock_resp = MagicMock()
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None

        with (
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch.object(updater.ConfigManager, "set"),
        ):
            info, err = check_for_update()

        assert info is None
        assert err is None

    def test_returns_error_on_network_failure(self):
        with patch("escriba.core.updater.requests.get", side_effect=OSError("sin red")):
            info, err = check_for_update()

        assert info is None
        assert "sin red" in err


class TestDownloadAndPrepare:
    @staticmethod
    def _build_linux_tar_gz(binary_bytes: bytes) -> bytes:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            ti = tarfile.TarInfo("Escriba")
            ti.size = len(binary_bytes)
            tf.addfile(ti, io.BytesIO(binary_bytes))
        return buf.getvalue()

    def test_downloads_verifies_sha256_and_extracts_linux(self, tmp_path):
        archive = self._build_linux_tar_gz(b"#!/bin/sh\necho ok\n")
        sha = hashlib.sha256(archive).hexdigest()
        info = ReleaseInfo(
            version="9.9.9",
            tag="v9.9.9",
            html_url="https://example.com",
            asset_name="Escriba-linux.tar.gz",
            asset_url="https://example.com/Escriba-linux.tar.gz",
            asset_size=len(archive),
            asset_sha256=sha,
        )

        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False
        mock_resp.headers = {"Content-Length": str(len(archive))}
        mock_resp.iter_content.return_value = [archive[:16], archive[16:]]
        mock_resp.raise_for_status.return_value = None

        progress = []
        with (
            patch("escriba.core.updater.sys.platform", "linux"),
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch("escriba.core.updater.tempfile.mkdtemp", return_value=str(tmp_path)),
        ):
            target = download_and_prepare(info, on_progress=progress.append)

        assert os.path.isfile(target)
        assert os.path.basename(target) == "Escriba"
        assert progress[-1] == 100

    def test_rejects_tar_path_traversal(self, tmp_path):
        archive_path = tmp_path / "malicious.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tf:
            member = tarfile.TarInfo("../outside.txt")
            payload = b"must not escape"
            member.size = len(payload)
            tf.addfile(member, io.BytesIO(payload))

        stage = tmp_path / "stage"
        stage.mkdir()
        with patch("escriba.core.updater.sys.platform", "linux"):
            with pytest.raises(RuntimeError):
                updater._extract_prepared_target(str(archive_path), str(stage))

        assert not (tmp_path / "outside.txt").exists()

    def test_rejects_tar_links(self, tmp_path):
        archive_path = tmp_path / "linked.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tf:
            member = tarfile.TarInfo("Escriba")
            member.type = tarfile.SYMTYPE
            member.linkname = "../outside"
            tf.addfile(member)

        stage = tmp_path / "stage"
        stage.mkdir()
        with patch("escriba.core.updater.sys.platform", "linux"):
            with pytest.raises(RuntimeError):
                updater._extract_prepared_target(str(archive_path), str(stage))

    def test_extracts_valid_zip_bundle_without_ditto(self, tmp_path):
        archive_path = tmp_path / "valid.zip"
        info = zipfile.ZipInfo("Escriba.app/Contents/MacOS/Escriba")
        info.external_attr = (stat.S_IFREG | 0o755) << 16
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr(info, b"application-binary")

        stage = tmp_path / "stage"
        stage.mkdir()
        with (
            patch("escriba.core.updater.sys.platform", "darwin"),
            patch("escriba.core.updater.shutil.which", return_value=None),
        ):
            target = updater._extract_prepared_target(str(archive_path), str(stage))

        executable = tmp_path / "stage" / "extracted" / "Escriba.app" / "Contents" / "MacOS" / "Escriba"
        assert target == str(executable.parent.parent.parent)
        assert executable.read_bytes() == b"application-binary"
        if os.name != "nt":
            assert executable.stat().st_mode & 0o111

    def test_rejects_zip_symlink_entries(self, tmp_path):
        archive_path = tmp_path / "linked.zip"
        info = zipfile.ZipInfo("Escriba.app/Contents/MacOS/Escriba")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr(info, "../outside")

        stage = tmp_path / "stage"
        stage.mkdir()
        with (
            patch("escriba.core.updater.sys.platform", "darwin"),
            patch("escriba.core.updater.shutil.which", return_value=None),
        ):
            with pytest.raises(RuntimeError):
                updater._extract_prepared_target(str(archive_path), str(stage))

    def test_rejects_zip_path_traversal(self, tmp_path):
        archive_path = tmp_path / "malicious.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("..\\outside.txt", b"must not escape")

        stage = tmp_path / "stage"
        stage.mkdir()
        with (
            patch("escriba.core.updater.sys.platform", "darwin"),
            patch("escriba.core.updater.shutil.which", return_value=None),
        ):
            with pytest.raises(RuntimeError):
                updater._extract_prepared_target(str(archive_path), str(stage))

        assert not (tmp_path / "outside.txt").exists()

    def test_raises_on_sha256_mismatch(self, tmp_path):
        data = b"corrupted payload"
        info = ReleaseInfo(
            version="9.9.9",
            tag="v9.9.9",
            html_url="https://example.com",
            asset_name="Escriba-linux.tar.gz",
            asset_url="https://example.com/Escriba-linux.tar.gz",
            asset_size=len(data),
            asset_sha256="0" * 64,
        )

        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False
        mock_resp.headers = {"Content-Length": str(len(data))}
        mock_resp.iter_content.return_value = [data]
        mock_resp.raise_for_status.return_value = None

        with (
            patch("escriba.core.updater.sys.platform", "linux"),
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch("escriba.core.updater.tempfile.mkdtemp", return_value=str(tmp_path / "stage")),
        ):
            os.makedirs(tmp_path / "stage", exist_ok=True)
            with pytest.raises(RuntimeError, match="SHA-256"):
                download_and_prepare(info)

    def test_cancel_event_aborts_download(self, tmp_path):
        info = ReleaseInfo(
            version="9.9.9",
            tag="v9.9.9",
            html_url="https://example.com",
            asset_name="Escriba-linux.tar.gz",
            asset_url="https://example.com/Escriba-linux.tar.gz",
            asset_sha256="ab" * 32,
        )
        cancel = threading.Event()
        cancel.set()

        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False
        mock_resp.headers = {}
        mock_resp.iter_content.return_value = [b"chunk"]
        mock_resp.raise_for_status.return_value = None

        with (
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch("escriba.core.updater.tempfile.mkdtemp", return_value=str(tmp_path / "stage")),
        ):
            os.makedirs(tmp_path / "stage", exist_ok=True)
            with pytest.raises(UpdateCancelled):
                download_and_prepare(info, cancel_event=cancel)


class TestApplyUpdateAndRestart:
    def test_spawns_linux_replacer_and_quits(self, tmp_path):
        new_bin = tmp_path / "extracted" / "Escriba"
        new_bin.parent.mkdir(parents=True)
        new_bin.write_bytes(b"new")
        on_quit = MagicMock()

        with (
            patch("escriba.core.updater.sys.platform", "linux"),
            patch("escriba.core.updater.sys.executable", "/opt/escriba/Escriba"),
            patch("escriba.core.updater.subprocess.Popen") as mock_popen,
        ):
            apply_update_and_restart(str(new_bin), on_quit)

        mock_popen.assert_called_once()
        on_quit.assert_called_once()

    def test_clean_pyinstaller_env_strips_pyi_and_meipass_vars(self, tmp_path, monkeypatch):
        meipass = str(tmp_path / "_MEI12345")
        monkeypatch.setattr(updater.sys, "_MEIPASS", meipass, raising=False)
        monkeypatch.setenv("_MEIPASS2", meipass)
        monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", meipass)
        monkeypatch.setenv("_PYI_PARENT_PROCESS_LEVEL", "1")
        monkeypatch.setenv("_PYI_ARCHIVE_FILE", "C:\\app\\Escriba.exe")
        monkeypatch.setenv("TCL_LIBRARY", os.path.join(meipass, "_tcl_data"))
        monkeypatch.setenv("TK_LIBRARY", "/usr/share/tk")
        monkeypatch.setenv("NORMAL_VAR", "keep_me")

        cleaned = updater._clean_pyinstaller_env()

        assert "_MEIPASS2" not in cleaned
        assert "_PYI_APPLICATION_HOME_DIR" not in cleaned
        assert "_PYI_PARENT_PROCESS_LEVEL" not in cleaned
        assert "_PYI_ARCHIVE_FILE" not in cleaned
        assert "TCL_LIBRARY" not in cleaned
        assert cleaned["TK_LIBRARY"] == "/usr/share/tk"
        assert cleaned["NORMAL_VAR"] == "keep_me"

    def test_spawns_windows_replacer_with_clean_env(self, tmp_path, monkeypatch):
        new_exe = tmp_path / "Escriba.exe"
        new_exe.write_bytes(b"new")
        monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", str(tmp_path / "_MEI999"))
        monkeypatch.setenv("_MEIPASS2", str(tmp_path / "_MEI999"))
        on_quit = MagicMock()

        with (
            patch("escriba.core.updater.sys.platform", "win32"),
            patch("escriba.core.updater.sys.executable", r"C:\Apps\Escriba.exe"),
            patch("escriba.core.updater.subprocess.Popen") as mock_popen,
        ):
            apply_update_and_restart(str(new_exe), on_quit)

        mock_popen.assert_called_once()
        kwargs = mock_popen.call_args.kwargs
        assert "_PYI_APPLICATION_HOME_DIR" not in kwargs["env"]
        assert "_MEIPASS2" not in kwargs["env"]
        bat_content = (tmp_path / "update_escriba.bat").read_text(encoding="utf-8")
        assert "chcp 65001 >nul" in bat_content
        assert "ping -n 3 127.0.0.1 >nul" in bat_content
        assert 'set "_PYI_APPLICATION_HOME_DIR="' in bat_content
        assert 'set "_MEIPASS2="' in bat_content
        on_quit.assert_called_once()

    def test_spawns_macos_replacer_with_clean_env(self, tmp_path, monkeypatch):
        new_app = tmp_path / "extracted" / "Escriba.app"
        new_app.mkdir(parents=True)
        cur_exe = tmp_path / "Applications" / "Escriba.app" / "Contents" / "MacOS" / "Escriba"
        cur_exe.parent.mkdir(parents=True)
        cur_exe.write_bytes(b"old")
        monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", str(tmp_path / "_MEI999"))
        monkeypatch.setenv("_MEIPASS2", str(tmp_path / "_MEI999"))
        on_quit = MagicMock()

        with (
            patch("escriba.core.updater.sys.platform", "darwin"),
            patch("escriba.core.updater.sys.executable", str(cur_exe)),
            patch("escriba.core.updater.subprocess.Popen") as mock_popen,
        ):
            apply_update_and_restart(str(new_app), on_quit)

        mock_popen.assert_called_once()
        cmd = mock_popen.call_args.args[0]
        kwargs = mock_popen.call_args.kwargs
        assert cmd[:2] == ["/bin/sh", "-c"]
        assert "open -n " in cmd[2]
        assert "_PYI_APPLICATION_HOME_DIR" not in kwargs["env"]
        assert "_MEIPASS2" not in kwargs["env"]
        on_quit.assert_called_once()


class TestSha256Required:
    """Sin SHA-256 verificable no se instala sola, pero tampoco se bloquea: queda la descarga manual."""

    @staticmethod
    def _info(sha: str = "") -> ReleaseInfo:
        return ReleaseInfo(
            version="9.9.9",
            tag="v9.9.9",
            html_url="https://example.com/release",
            asset_name="Escriba-linux.tar.gz",
            asset_url="https://example.com/Escriba-linux.tar.gz",
            asset_size=10,
            asset_sha256=sha,
        )

    @pytest.mark.parametrize(
        "digest, expected",
        [
            ("sha256:" + "AB" * 32, "ab" * 32),
            ("sha256:abcdef", ""),
            ("md5:" + "ab" * 32, ""),
            ("", ""),
            (None, ""),
            (123, ""),
        ],
    )
    def test_parse_digest(self, digest, expected):
        assert updater._parse_sha256_digest(digest) == expected

    def test_release_without_digest_is_still_offered(self):
        payload = {
            "tag_name": "v9.9.9",
            "draft": False,
            "prerelease": False,
            "assets": [{"name": platform_asset_name(), "browser_download_url": "https://example.com/a", "size": 1}],
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None
        with (
            patch("escriba.core.updater.requests.get", return_value=mock_resp),
            patch.object(updater.ConfigManager, "set"),
        ):
            info, err = check_for_update()

        assert err is None
        assert info is not None and info.version == "9.9.9"
        assert info.asset_sha256 == ""
        assert info.html_url

    def test_can_auto_install_requires_sha256(self):
        with patch("escriba.core.updater.can_self_update", return_value=True):
            assert can_auto_install(self._info("ab" * 32)) is True
            assert can_auto_install(self._info("")) is False
            assert can_auto_install(None) is False
        with patch("escriba.core.updater.can_self_update", return_value=False):
            assert can_auto_install(self._info("ab" * 32)) is False

    def test_download_refuses_without_sha256(self):
        with patch("escriba.core.updater.requests.get") as mock_get:
            with pytest.raises(RuntimeError):
                download_and_prepare(self._info(""))
        mock_get.assert_not_called()


# Los scripts son para Linux/macOS. En Windows (Git Bash) los procesos lanzados con `&`
# pueden morir al terminar `sh`, así que el relanzamiento no se puede comprobar allí.
@pytest.mark.skipif(sys.platform == "win32" or shutil.which("sh") is None, reason="requiere un shell POSIX real")
class TestReplacerScripts:
    """Ejecuta de verdad los scripts de sustitución (con sleep/nohup/open/xattr simulados)."""

    @pytest.fixture
    def fake_bin(self, tmp_path):
        bindir = tmp_path / "fakebin"
        bindir.mkdir()
        log = tmp_path / "launched.log"
        for name, body in {
            "sleep": "exit 0",
            "xattr": "exit 0",
            "nohup": f'echo "nohup $1" >> "{log.as_posix()}"',
            "open": f'echo "open $2" >> "{log.as_posix()}"',
        }.items():
            script = bindir / name
            script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8", newline="\n")
            script.chmod(0o755)
        return bindir, log

    @staticmethod
    def _run(script: str, bindir):
        env = dict(os.environ)
        env["PATH"] = f"{bindir.as_posix()}{os.pathsep}{env.get('PATH', '')}"
        subprocess.run(["sh", "-c", script], env=env, check=True, timeout=30)

    @staticmethod
    def _launched(log) -> str:
        """El relanzamiento va en segundo plano (`nohup … &`): se espera a que deje rastro."""
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if log.exists() and log.read_text(encoding="utf-8").strip():
                return log.read_text(encoding="utf-8")
            time.sleep(0.05)
        return ""

    def test_linux_replaces_binary_sequentially_and_relaunches(self, tmp_path, fake_bin):
        bindir, log = fake_bin
        stage = tmp_path / "stage"
        (stage / "extracted").mkdir(parents=True)
        new_bin = stage / "extracted" / "Escriba"
        new_bin.write_text("nuevo", encoding="utf-8")
        cur = tmp_path / "app" / "Escriba"
        cur.parent.mkdir()
        cur.write_text("viejo", encoding="utf-8")

        self._run(updater._linux_replacer_script(new_bin.as_posix(), cur.as_posix(), stage.as_posix()), bindir)

        assert cur.read_text(encoding="utf-8") == "nuevo"
        assert not stage.exists()
        assert not (tmp_path / "app" / "Escriba.escriba-new").exists()
        assert f"nohup {cur.as_posix()}" in self._launched(log)

    def test_linux_keeps_old_binary_if_copy_fails(self, tmp_path, fake_bin):
        bindir, log = fake_bin
        cur = tmp_path / "app" / "Escriba"
        cur.parent.mkdir()
        cur.write_text("viejo", encoding="utf-8")
        missing = tmp_path / "stage" / "extracted" / "Escriba"

        self._run(updater._linux_replacer_script(missing.as_posix(), cur.as_posix(), (tmp_path / "stage").as_posix()),
                  bindir)

        assert cur.read_text(encoding="utf-8") == "viejo"
        assert not (tmp_path / "app" / "Escriba.escriba-new").exists()
        assert f"nohup {cur.as_posix()}" in self._launched(log)

    def test_macos_replaces_bundle_and_reopens(self, tmp_path, fake_bin):
        bindir, log = fake_bin
        stage = tmp_path / "stage"
        new_app = stage / "extracted" / "Escriba.app"
        new_app.mkdir(parents=True)
        (new_app / "version").write_text("nueva", encoding="utf-8")
        cur = tmp_path / "Applications" / "Escriba.app"
        cur.mkdir(parents=True)
        (cur / "version").write_text("vieja", encoding="utf-8")

        self._run(updater._macos_replacer_script(new_app.as_posix(), cur.as_posix(), stage.as_posix()), bindir)

        assert (cur / "version").read_text(encoding="utf-8") == "nueva"
        assert not (tmp_path / "Applications" / "Escriba.app.escriba-old").exists()
        assert not stage.exists()
        assert f"open {cur.as_posix()}" in self._launched(log)

    def test_macos_restores_old_bundle_if_move_fails(self, tmp_path, fake_bin):
        bindir, log = fake_bin
        cur = tmp_path / "Applications" / "Escriba.app"
        cur.mkdir(parents=True)
        (cur / "version").write_text("vieja", encoding="utf-8")
        missing = tmp_path / "stage" / "extracted" / "Escriba.app"

        self._run(updater._macos_replacer_script(missing.as_posix(), cur.as_posix(), (tmp_path / "stage").as_posix()),
                  bindir)

        assert (cur / "version").read_text(encoding="utf-8") == "vieja"
        assert f"open {cur.as_posix()}" in self._launched(log)
