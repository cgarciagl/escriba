"""Tests unitarios para tools/stats/collect_stats.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "stats" / "collect_stats.py"
_SPEC = importlib.util.spec_from_file_location("collect_stats", _SCRIPT)
collect_stats = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(collect_stats)


def test_classify_asset_escriba_and_common_formats():
    assert collect_stats.classify_asset("Escriba.exe") == {
        "kind": "binary",
        "platform": "windows",
        "format": "Windows (.exe)",
    }
    assert collect_stats.classify_asset("Escriba-macos.zip") == {
        "kind": "binary",
        "platform": "macos",
        "format": "macOS (.zip)",
    }
    assert collect_stats.classify_asset("Escriba-macos-intel.zip") == {
        "kind": "binary",
        "platform": "macos",
        "format": "macOS (.zip)",
    }
    assert collect_stats.classify_asset("Escriba-linux.tar.gz") == {
        "kind": "binary",
        "platform": "linux",
        "format": "Linux (.tar.gz)",
    }
    assert collect_stats.classify_asset("Escriba_portable.exe")["format"] == "Windows Portable (.exe)"
    assert collect_stats.classify_asset("Escriba-setup.exe")["format"] == "Windows Setup (.exe)"
    assert collect_stats.classify_asset("Escriba.msi")["platform"] == "windows"
    assert collect_stats.classify_asset("Escriba.dmg")["platform"] == "macos"
    assert collect_stats.classify_asset("Escriba.AppImage")["platform"] == "linux"
    assert collect_stats.classify_asset("Escriba.deb")["platform"] == "linux"
    assert collect_stats.classify_asset("Escriba.rpm")["platform"] == "linux"
    assert collect_stats.classify_asset("latest.json")["kind"] == "updater"
    assert collect_stats.classify_asset("Escriba.exe.sha256")["kind"] == "checksum"
    assert collect_stats.classify_asset("Escriba.exe.sig")["kind"] == "checksum"
    assert collect_stats.classify_asset("notes.txt")["platform"] == "other"


def test_aggregate_releases_excludes_drafts_and_separates_aux():
    agg = collect_stats.aggregate_releases(
        [
            {
                "tag_name": "v1.5.5",
                "name": "Escriba v1.5.5",
                "published_at": "2026-12-01T00:00:00Z",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/cgarciagl/escriba/releases/tag/v1.5.5",
                "assets": [
                    {"name": "Escriba.exe", "download_count": 5, "size": 20_000_000},
                    {"name": "Escriba.exe.sha256", "download_count": 4, "size": 100},
                    {"name": "Escriba-macos.zip", "download_count": 3, "size": 25_000_000},
                    {"name": "Escriba-linux.tar.gz", "download_count": 2, "size": 18_000_000},
                    {"name": "latest.json", "download_count": 7, "size": 400},
                ],
            },
            {
                "tag_name": "v1.5.5",
                "draft": True,
                "assets": [{"name": "Escriba.exe", "download_count": 99}],
            },
        ]
    )

    assert agg["total"] == 10
    assert agg["platforms"] == {"windows": 5, "macos": 3, "linux": 2, "other": 0}
    assert agg["updaterChecks"] == 7
    assert agg["checksumDownloads"] == 4
    assert len(agg["releases"]) == 1
    assert agg["formats"][0] == {"format": "Windows (.exe)", "downloads": 5}


def test_upsert_history_summary_csv_and_markdown():
    initial = [
        {
            "date": "2026-11-30",
            "total": 30,
            "platforms": {"windows": 15, "macos": 10, "linux": 5, "other": 0},
            "updaterChecks": 0,
            "stars": 5,
            "forks": 1,
        }
    ]
    updated = collect_stats.upsert_history(
        initial,
        {
            "date": "2026-12-01",
            "total": 42,
            "platforms": {"windows": 20, "macos": 14, "linux": 8, "other": 0},
            "updaterChecks": 0,
            "stars": 7,
            "forks": 2,
        },
    )
    idempotent = collect_stats.upsert_history(
        updated,
        {
            "date": "2026-12-01",
            "total": 45,
            "platforms": {"windows": 22, "macos": 15, "linux": 8, "other": 0},
            "updaterChecks": 0,
            "stars": 8,
            "forks": 2,
        },
    )

    assert len(idempotent) == 2
    assert idempotent[1]["total"] == 45

    summary = collect_stats.build_summary(
        repo="cgarciagl/escriba",
        updated_at="2026-12-01T06:00:00Z",
        repo_info={"stargazers_count": 8, "forks_count": 2, "open_issues_count": 1, "subscribers_count": 3},
        aggregated={
            "total": 45,
            "platforms": {"windows": 22, "macos": 15, "linux": 8, "other": 0},
            "updaterChecks": 0,
            "checksumDownloads": 0,
            "formats": [],
            "releases": [
                {
                    "tag": "v1.5.5",
                    "publishedAt": "2026-12-01T00:00:00Z",
                    "total": 3,
                    "platforms": {"windows": 1, "macos": 1, "linux": 1, "other": 0},
                    "updaterChecks": 0,
                }
            ],
        },
        history=idempotent,
        traffic=None,
    )

    assert summary["deltas"]["lastDay"]["total"] == 15
    assert summary["deltas"]["lastDay"]["windows"] == 7

    csv_text = collect_stats.build_csv(idempotent)
    assert len(csv_text.strip().splitlines()) == 3
    assert "2026-12-01,45,15,22,15,8,0,0,0,8,2" in csv_text

    md = collect_stats.build_markdown_summary(summary)
    assert "Escriba Download Stats" in md
    assert "`v1.5.5`" in md
    assert "latest.json" not in md


def test_merge_traffic_history():
    existing = [
        {"date": "2026-11-01", "views": 40, "uniqueVisitors": 18, "clones": 3, "uniqueCloners": 2},
        {"date": "2026-11-25", "views": 10, "uniqueVisitors": 5, "clones": 1, "uniqueCloners": 1},
    ]
    merged = collect_stats.merge_traffic_history(
        existing,
        [
            {"timestamp": "2026-11-25T00:00:00Z", "count": 15, "uniques": 7},
            {"timestamp": "2026-11-26T00:00:00Z", "count": 22, "uniques": 11},
        ],
        [{"timestamp": "2026-11-26T00:00:00Z", "count": 4, "uniques": 3}],
    )

    assert len(merged) == 3
    assert merged[0] == {"date": "2026-11-01", "views": 40, "uniqueVisitors": 18, "clones": 3, "uniqueCloners": 2}
    assert merged[1] == {"date": "2026-11-25", "views": 15, "uniqueVisitors": 7, "clones": 1, "uniqueCloners": 1}
    assert merged[2] == {"date": "2026-11-26", "views": 22, "uniqueVisitors": 11, "clones": 4, "uniqueCloners": 3}


def test_main_end_to_end(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(
        collect_stats,
        "fetch_all_releases",
        lambda repo, token: [
            {
                "tag_name": "v1.5.5",
                "name": "Escriba v1.5.5",
                "published_at": "2026-12-01T00:00:00Z",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/cgarciagl/escriba/releases/tag/v1.5.5",
                "assets": [
                    {"name": "Escriba.exe", "download_count": 3, "size": 20_000_000},
                    {"name": "Escriba-macos.zip", "download_count": 2, "size": 25_000_000},
                    {"name": "Escriba-linux.tar.gz", "download_count": 1, "size": 18_000_000},
                ],
            }
        ],
    )
    monkeypatch.setattr(
        collect_stats,
        "_fetch_json",
        lambda url, token: ({"stargazers_count": 12, "forks_count": 3, "open_issues_count": 1, "subscribers_count": 2}, ""),
    )
    monkeypatch.setattr(collect_stats, "fetch_optional_traffic", lambda repo, token: None)

    out_dir = tmp_path / "site"
    md_path = tmp_path / "summary.md"
    rc = collect_stats.main(["--repo", "cgarciagl/escriba", "--out", str(out_dir), "--summary-md", str(md_path)])

    assert rc == 0
    assert (out_dir / ".nojekyll").exists()
    assert (out_dir / "index.html").exists()
    assert (out_dir / "data" / "history.csv").exists()
    summary = json.loads((out_dir / "data" / "summary.json").read_text(encoding="utf-8"))
    assert summary["totals"]["downloads"] == 6
    assert summary["totals"]["platforms"] == {"windows": 3, "macos": 2, "linux": 1, "other": 0}
    assert "Escriba Download Stats" in md_path.read_text(encoding="utf-8")

