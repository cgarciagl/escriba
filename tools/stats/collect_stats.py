"""
Escriba — Recolector de estadísticas de descargas y tráfico de GitHub.

Consulta las Releases (y opcionalmente el tráfico web si se dispone de un token
con permiso de administración/tráfico) de GitHub, mantiene el histórico diario en
JSON y CSV, genera ``summary.json`` y copia el dashboard HTML listo para
publicarse en GitHub Pages desde la rama huérfana ``stats``.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_REPO = "cgarciagl/escriba"
SCRIPT_DIR = Path(__file__).resolve().parent


def classify_asset(name: str) -> dict[str, str]:
    """Clasifica un artefacto de GitHub Release en tipo, plataforma y formato."""
    lower = str(name or "").lower()

    if lower == "latest.json":
        return {"kind": "updater", "platform": "updater", "format": "Updater manifest (latest.json)"}

    if lower.endswith((".sig", ".sha256", ".sha512", ".asc", ".minisig")):
        return {"kind": "checksum", "platform": "meta", "format": "Signature / Checksum"}

    if lower.endswith(".exe"):
        if "portable" in lower:
            return {"kind": "binary", "platform": "windows", "format": "Windows Portable (.exe)"}
        if "setup" in lower or "installer" in lower:
            return {"kind": "binary", "platform": "windows", "format": "Windows Setup (.exe)"}
        return {"kind": "binary", "platform": "windows", "format": "Windows (.exe)"}

    if lower.endswith(".msi"):
        return {"kind": "binary", "platform": "windows", "format": "Windows MSI (.msi)"}

    if lower.endswith(".dmg"):
        return {"kind": "binary", "platform": "macos", "format": "macOS DMG (.dmg)"}

    if lower.endswith(".app.tar.gz"):
        return {"kind": "binary", "platform": "macos", "format": "macOS Updater (.app.tar.gz)"}

    if lower.endswith(".pkg"):
        return {"kind": "binary", "platform": "macos", "format": "macOS PKG (.pkg)"}

    if lower.endswith(".appimage"):
        return {"kind": "binary", "platform": "linux", "format": "Linux AppImage"}

    if lower.endswith(".deb"):
        return {"kind": "binary", "platform": "linux", "format": "Linux DEB (.deb)"}

    if lower.endswith(".rpm"):
        return {"kind": "binary", "platform": "linux", "format": "Linux RPM (.rpm)"}

    if lower.endswith(".zip"):
        if any(tok in lower for tok in ("macos", "darwin", "osx", "mac")):
            return {"kind": "binary", "platform": "macos", "format": "macOS (.zip)"}
        if any(tok in lower for tok in ("win", "windows")):
            return {"kind": "binary", "platform": "windows", "format": "Windows (.zip)"}
        if "linux" in lower:
            return {"kind": "binary", "platform": "linux", "format": "Linux (.zip)"}

    if lower.endswith((".tar.gz", ".tgz")):
        if "linux" in lower:
            return {"kind": "binary", "platform": "linux", "format": "Linux (.tar.gz)"}
        if any(tok in lower for tok in ("macos", "darwin", "osx", "mac")):
            return {"kind": "binary", "platform": "macos", "format": "macOS (.tar.gz)"}

    return {"kind": "binary", "platform": "other", "format": "Other"}


def _parse_iso_ts(value: str | None) -> float:
    """Convierte una fecha ISO-8601 a timestamp POSIX (0.0 si falta o es inválida)."""
    if not value:
        return 0.0
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return 0.0


def aggregate_releases(raw_releases: list[dict[str, Any]], now_ts: float | None = None) -> dict[str, Any]:
    """Agrega la respuesta de GitHub Releases en totales por plataforma, formato y versión."""
    now_epoch = now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp()
    platforms = {"windows": 0, "macos": 0, "linux": 0, "other": 0}
    formats: dict[str, int] = {}
    total_binary_downloads = 0
    total_updater_checks = 0
    total_checksum_downloads = 0

    releases: list[dict[str, Any]] = []
    for release in raw_releases:
        if release.get("draft"):
            continue

        rel_platforms = {"windows": 0, "macos": 0, "linux": 0, "other": 0}
        rel_binary_total = 0
        rel_updater = 0
        rel_checksums = 0
        assets: list[dict[str, Any]] = []

        for asset in release.get("assets") or []:
            downloads = int(asset.get("download_count") or 0)
            cls = classify_asset(asset.get("name", ""))

            if cls["kind"] == "binary":
                rel_binary_total += downloads
                total_binary_downloads += downloads
                plat = cls["platform"]
                rel_platforms[plat] = rel_platforms.get(plat, 0) + downloads
                platforms[plat] = platforms.get(plat, 0) + downloads
                fmt = cls["format"]
                formats[fmt] = formats.get(fmt, 0) + downloads
            elif cls["kind"] == "updater":
                rel_updater += downloads
                total_updater_checks += downloads
            else:
                rel_checksums += downloads
                total_checksum_downloads += downloads

            assets.append(
                {
                    "name": asset.get("name", ""),
                    "downloads": downloads,
                    "size": int(asset.get("size") or 0),
                    "kind": cls["kind"],
                    "platform": cls["platform"],
                    "format": cls["format"],
                    "downloadUrl": asset.get("browser_download_url") or "",
                    "updatedAt": asset.get("updated_at") or None,
                }
            )

        published_at = release.get("published_at") or release.get("created_at") or None
        pub_ts = _parse_iso_ts(published_at)
        age_days = max(1, round((now_epoch - pub_ts) / 86_400)) if pub_ts > 0 else 1
        downloads_per_day = round(rel_binary_total / age_days, 2)

        releases.append(
            {
                "tag": release.get("tag_name", ""),
                "name": release.get("name") or release.get("tag_name", ""),
                "publishedAt": published_at,
                "ageDays": age_days,
                "downloadsPerDay": downloads_per_day,
                "prerelease": bool(release.get("prerelease")),
                "htmlUrl": release.get("html_url") or "",
                "total": rel_binary_total,
                "platforms": rel_platforms,
                "updaterChecks": rel_updater,
                "checksumDownloads": rel_checksums,
                "assets": assets,
            }
        )

    releases.sort(key=lambda r: _parse_iso_ts(r["publishedAt"]), reverse=True)
    format_list = sorted(
        [{"format": fmt, "downloads": count} for fmt, count in formats.items()],
        key=lambda item: (-item["downloads"], item["format"]),
    )

    return {
        "total": total_binary_downloads,
        "platforms": platforms,
        "updaterChecks": total_updater_checks,
        "checksumDownloads": total_checksum_downloads,
        "formats": format_list,
        "releases": releases,
    }


def merge_traffic_history(
    existing: list[dict[str, Any]] | None,
    daily_views: list[dict[str, Any]] | None = None,
    daily_clones: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Fusiona las ventanas móviles de 14 días de tráfico de GitHub en un histórico permanente."""
    by_date: dict[str, dict[str, Any]] = {}

    for entry in existing or []:
        if isinstance(entry, dict) and isinstance(entry.get("date"), str):
            by_date[entry["date"]] = {
                "date": entry["date"],
                "views": int(entry.get("views") or 0),
                "uniqueVisitors": int(entry.get("uniqueVisitors") or 0),
                "clones": int(entry.get("clones") or 0),
                "uniqueCloners": int(entry.get("uniqueCloners") or 0),
            }

    for v in daily_views or []:
        date = str(v.get("timestamp") or "")[:10]
        if not date:
            continue
        prev = by_date.get(date) or {
            "date": date,
            "views": 0,
            "uniqueVisitors": 0,
            "clones": 0,
            "uniqueCloners": 0,
        }
        by_date[date] = {
            **prev,
            "views": int(v.get("count") or 0),
            "uniqueVisitors": int(v.get("uniques") or 0),
        }

    for c in daily_clones or []:
        date = str(c.get("timestamp") or "")[:10]
        if not date:
            continue
        prev = by_date.get(date) or {
            "date": date,
            "views": 0,
            "uniqueVisitors": 0,
            "clones": 0,
            "uniqueCloners": 0,
        }
        by_date[date] = {
            **prev,
            "clones": int(c.get("count") or 0),
            "uniqueCloners": int(c.get("uniques") or 0),
        }

    return sorted(by_date.values(), key=lambda item: item["date"])


def upsert_history(
    existing_history: list[dict[str, Any]] | None,
    snapshot: dict[str, Any],
) -> list[dict[str, Any]]:
    """Inserta o actualiza un snapshot diario de forma idempotente (ordenado por fecha ASC)."""
    by_date: dict[str, dict[str, Any]] = {}
    for entry in existing_history or []:
        if isinstance(entry, dict) and isinstance(entry.get("date"), str):
            by_date[entry["date"]] = entry
    by_date[snapshot["date"]] = snapshot
    return sorted(by_date.values(), key=lambda item: item["date"])


def _find_reference_snapshot(history: list[dict[str, Any]], days_back: int) -> dict[str, Any] | None:
    if len(history) < 2:
        return None
    latest = history[-1]
    latest_ts = _parse_iso_ts(f"{latest['date']}T00:00:00Z")
    target_ts = latest_ts - days_back * 86_400

    candidate: dict[str, Any] | None = None
    for entry in history[:-1]:
        entry_ts = _parse_iso_ts(f"{entry['date']}T00:00:00Z")
        if entry_ts <= target_ts:
            candidate = entry
        elif candidate is None:
            candidate = entry
            break
    return candidate


def _compute_delta(latest: dict[str, Any] | None, ref: dict[str, Any] | None) -> dict[str, Any] | None:
    if not latest or not ref:
        return None
    lat_plat = latest.get("platforms") or {}
    ref_plat = ref.get("platforms") or {}
    return {
        "fromDate": ref["date"],
        "total": int(latest.get("total", 0)) - int(ref.get("total", 0)),
        "windows": int(lat_plat.get("windows", 0)) - int(ref_plat.get("windows", 0)),
        "macos": int(lat_plat.get("macos", 0)) - int(ref_plat.get("macos", 0)),
        "linux": int(lat_plat.get("linux", 0)) - int(ref_plat.get("linux", 0)),
        "updaterChecks": int(latest.get("updaterChecks", 0)) - int(ref.get("updaterChecks", 0)),
        "stars": int(latest.get("stars", 0)) - int(ref.get("stars", 0)),
    }


def build_summary(
    *,
    repo: str,
    updated_at: str,
    repo_info: dict[str, Any] | None,
    aggregated: dict[str, Any],
    history: list[dict[str, Any]],
    traffic: dict[str, Any] | None,
) -> dict[str, Any]:
    """Construye el objeto ``summary.json`` que consume el dashboard web."""
    latest = history[-1] if history else None
    prev = history[-2] if len(history) >= 2 else None
    ref_7d = _find_reference_snapshot(history, 7)
    ref_30d = _find_reference_snapshot(history, 30)
    info = repo_info or {}

    return {
        "repo": repo,
        "repoUrl": f"https://github.com/{repo}",
        "updatedAt": updated_at,
        "historyDays": len(history),
        "firstDate": history[0]["date"] if history else None,
        "lastDate": latest["date"] if latest else None,
        "totals": {
            "downloads": aggregated["total"],
            "platforms": aggregated["platforms"],
            "updaterChecks": aggregated["updaterChecks"],
            "checksumDownloads": aggregated["checksumDownloads"],
            "releasesCount": len(aggregated["releases"]),
        },
        "community": {
            "stars": int(info.get("stargazers_count") or 0),
            "forks": int(info.get("forks_count") or 0),
            "openIssues": int(info.get("open_issues_count") or 0),
            "watchers": int(info.get("subscribers_count") or 0),
        },
        "traffic": traffic or None,
        "deltas": {
            "lastDay": _compute_delta(latest, prev),
            "last7d": _compute_delta(latest, ref_7d),
            "last30d": _compute_delta(latest, ref_30d),
        },
        "latestRelease": aggregated["releases"][0] if aggregated["releases"] else None,
        "formats": aggregated["formats"],
        "releases": aggregated["releases"],
    }


def build_csv(history: list[dict[str, Any]]) -> str:
    """Convierte el histórico de snapshots en un CSV plano RFC-4180."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "date",
            "total_downloads",
            "delta_downloads",
            "windows",
            "macos",
            "linux",
            "other",
            "updater_checks",
            "delta_updater_checks",
            "stars",
            "forks",
        ]
    )
    for idx, row in enumerate(history):
        prev = history[idx - 1] if idx > 0 else None
        delta = int(row.get("total", 0)) - int(prev.get("total", 0)) if prev else 0
        delta_updater = (
            max(0, int(row.get("updaterChecks", 0)) - int(prev.get("updaterChecks", 0))) if prev else 0
        )
        plat = row.get("platforms") or {}
        writer.writerow(
            [
                row["date"],
                int(row.get("total", 0)),
                delta,
                int(plat.get("windows", 0)),
                int(plat.get("macos", 0)),
                int(plat.get("linux", 0)),
                int(plat.get("other", 0)),
                int(row.get("updaterChecks", 0)),
                delta_updater,
                int(row.get("stars", 0)),
                int(row.get("forks", 0)),
            ]
        )
    return buf.getvalue()


def build_markdown_summary(summary: dict[str, Any]) -> str:
    """Genera un informe conciso en Markdown para ``$GITHUB_STEP_SUMMARY``."""
    totals = summary["totals"]
    community = summary["community"]
    deltas = summary["deltas"]
    releases = summary["releases"]
    has_updater = totals["updaterChecks"] > 0

    d1 = ""
    if deltas.get("lastDay"):
        delta_val = deltas["lastDay"]["total"]
        sign = "+" if delta_val >= 0 else ""
        d1 = f" ({sign}{delta_val} vs {deltas['lastDay']['fromDate']})"

    lines = [
        f"## ✍️ Escriba Download Stats — `{summary['repo']}`",
        "",
        f"> Actualizado: `{summary['updatedAt']}` · Histórico acumulado: **{summary['historyDays']} día(s)**",
        "",
        "| Métrica | Total |",
        "| :--- | ---: |",
        f"| **Descargas de binarios** | **{totals['downloads']}**{d1} |",
        f"| Windows | {totals['platforms']['windows']} |",
        f"| macOS | {totals['platforms']['macos']} |",
        f"| Linux | {totals['platforms']['linux']} |",
    ]
    if has_updater:
        lines.append(f"| Chequeos del updater (`latest.json`) | {totals['updaterChecks']} |")
    lines.extend(
        [
            f"| Stars / Forks | {community['stars']} / {community['forks']} |",
            "",
            "### Por release",
            "",
        ]
    )

    if has_updater:
        lines.extend(
            [
                "| Release | Fecha | Windows | macOS | Linux | Total | `latest.json` |",
                "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
    else:
        lines.extend(
            [
                "| Release | Fecha | Windows | macOS | Linux | Total |",
                "| :--- | :--- | ---: | ---: | ---: | ---: |",
            ]
        )

    for rel in releases:
        pub = rel["publishedAt"][:10] if rel.get("publishedAt") else "—"
        if has_updater:
            lines.append(
                f"| `{rel['tag']}` | {pub} | {rel['platforms']['windows']} | {rel['platforms']['macos']} "
                f"| {rel['platforms']['linux']} | **{rel['total']}** | {rel['updaterChecks']} |"
            )
        else:
            lines.append(
                f"| `{rel['tag']}` | {pub} | {rel['platforms']['windows']} | {rel['platforms']['macos']} "
                f"| {rel['platforms']['linux']} | **{rel['total']}** |"
            )
    lines.append("")
    return "\n".join(lines)


def _github_headers(token: str) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Escriba-Stats-Collector/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _fetch_json(url: str, token: str) -> tuple[Any, str]:
    req = urllib.request.Request(url, headers=_github_headers(token))
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        link = resp.headers.get("Link") or ""
        return data, link


def fetch_all_releases(repo: str, token: str) -> list[dict[str, Any]]:
    """Obtiene todas las releases del repositorio paginando la API de GitHub."""
    all_releases: list[dict[str, Any]] = []
    url: str | None = f"https://api.github.com/repos/{repo}/releases?per_page=100"
    while url:
        data, link = _fetch_json(url, token)
        if isinstance(data, list):
            all_releases.extend(data)
        match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = match.group(1) if match else None
    return all_releases


def fetch_optional_traffic(repo: str, token: str) -> dict[str, Any] | None:
    """Obtiene métricas de tráfico de GitHub si el token tiene permisos (ignora 403/404)."""
    if not token:
        return None
    try:
        views, _ = _fetch_json(f"https://api.github.com/repos/{repo}/traffic/views", token)
        clones, _ = _fetch_json(f"https://api.github.com/repos/{repo}/traffic/clones", token)
        referrers, _ = _fetch_json(f"https://api.github.com/repos/{repo}/traffic/popular/referrers", token)
        paths, _ = _fetch_json(f"https://api.github.com/repos/{repo}/traffic/popular/paths", token)
        return {
            "views14d": int((views or {}).get("count") or 0),
            "uniqueVisitors14d": int((views or {}).get("uniques") or 0),
            "clones14d": int((clones or {}).get("count") or 0),
            "uniqueCloners14d": int((clones or {}).get("uniques") or 0),
            "dailyViews": views.get("views") if isinstance(views, dict) and isinstance(views.get("views"), list) else [],
            "dailyClones": (
                clones.get("clones") if isinstance(clones, dict) and isinstance(clones.get("clones"), list) else []
            ),
            "referrers": [
                {
                    "referrer": r.get("referrer", ""),
                    "count": int(r.get("count") or 0),
                    "uniques": int(r.get("uniques") or 0),
                }
                for r in (referrers if isinstance(referrers, list) else [])
            ],
            "paths": [
                {
                    "path": p.get("path", ""),
                    "title": p.get("title") or p.get("path", ""),
                    "count": int(p.get("count") or 0),
                    "uniques": int(p.get("uniques") or 0),
                }
                for p in (paths if isinstance(paths, list) else [])
            ],
        }
    except urllib.error.HTTPError as err:
        if err.code in (403, 404):
            return None
        raise


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Recolecta estadísticas de descargas de Escriba desde GitHub.")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO)
    parser.add_argument("--out", default=str(SCRIPT_DIR.parent.parent / ".stats-preview"))
    parser.add_argument("--summary-md", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    traffic_token = os.environ.get("STATS_TRAFFIC_TOKEN") or token
    now = datetime.now(timezone.utc)
    date_utc = now.strftime("%Y-%m-%d")
    updated_at = now.isoformat().replace("+00:00", "Z")

    print(f"[stats] Recolectando estadísticas de {args.repo} ({date_utc})...")

    raw_releases = fetch_all_releases(args.repo, token)
    repo_info, _ = _fetch_json(f"https://api.github.com/repos/{args.repo}", token)
    raw_traffic = fetch_optional_traffic(args.repo, traffic_token)

    aggregated = aggregate_releases(raw_releases, now_ts=now.timestamp())

    out_dir = Path(args.out).resolve()
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    history_path = data_dir / "history.json"
    try:
        existing_history = json.loads(history_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        existing_history = []

    traffic_history_path = data_dir / "traffic-history.json"
    try:
        existing_traffic_history = json.loads(traffic_history_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        existing_traffic_history = []

    traffic: dict[str, Any] | None = None
    traffic_history = existing_traffic_history
    if raw_traffic:
        traffic_history = merge_traffic_history(
            existing_traffic_history,
            raw_traffic["dailyViews"],
            raw_traffic["dailyClones"],
        )
        traffic = {
            "views14d": raw_traffic["views14d"],
            "uniqueVisitors14d": raw_traffic["uniqueVisitors14d"],
            "clones14d": raw_traffic["clones14d"],
            "uniqueCloners14d": raw_traffic["uniqueCloners14d"],
            "referrers": raw_traffic["referrers"],
            "paths": raw_traffic["paths"],
            "daily": traffic_history,
        }

    release_map = {
        rel["tag"]: {
            "total": rel["total"],
            "windows": rel["platforms"]["windows"],
            "macos": rel["platforms"]["macos"],
            "linux": rel["platforms"]["linux"],
            "updater": rel["updaterChecks"],
        }
        for rel in aggregated["releases"]
    }

    snapshot: dict[str, Any] = {
        "date": date_utc,
        "updatedAt": updated_at,
        "total": aggregated["total"],
        "platforms": aggregated["platforms"],
        "updaterChecks": aggregated["updaterChecks"],
        "stars": int((repo_info or {}).get("stargazers_count") or 0),
        "forks": int((repo_info or {}).get("forks_count") or 0),
        "openIssues": int((repo_info or {}).get("open_issues_count") or 0),
        "releases": release_map,
    }
    if traffic:
        snapshot["traffic"] = {
            "views14d": traffic["views14d"],
            "uniqueVisitors14d": traffic["uniqueVisitors14d"],
            "clones14d": traffic["clones14d"],
            "uniqueCloners14d": traffic["uniqueCloners14d"],
        }

    history = upsert_history(existing_history, snapshot)
    summary = build_summary(
        repo=args.repo,
        updated_at=updated_at,
        repo_info=repo_info,
        aggregated=aggregated,
        history=history,
        traffic=traffic,
    )
    csv_text = build_csv(history)

    history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (data_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (data_dir / "history.csv").write_text(csv_text, encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copyfile(SCRIPT_DIR / "dashboard" / "index.html", out_dir / "index.html")
    if traffic:
        traffic_history_path.write_text(
            json.dumps(traffic_history, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    if args.summary_md:
        with open(args.summary_md, "a", encoding="utf-8") as fh:
            fh.write(build_markdown_summary(summary))

    plat = summary["totals"]["platforms"]
    traffic_msg = (
        f" Tráfico 14d: {traffic['views14d']} vistas ({traffic['uniqueVisitors14d']} únicas)." if traffic else ""
    )
    print(
        f"[stats] Listo: {summary['totals']['downloads']} descargas binarias "
        f"({plat['windows']} Win / {plat['macos']} macOS / {plat['linux']} Linux). "
        f"Histórico: {len(history)} día(s).{traffic_msg}"
    )
    print(f"[stats] Dashboard generado en: {out_dir}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[stats] Error: {exc}", file=sys.stderr)
        sys.exit(1)
