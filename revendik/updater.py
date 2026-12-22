"""Vérification et installation des mises à jour depuis les releases GitHub."""

import json
import os
import platform
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import webbrowser
import zipfile
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

from revendik import __version__

GITHUB_REPO = "Quantum-Caffeine/revendik-sptsss"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
WINDOWS_EXE_NAME = "Revendik-SPTSSS.exe"
LINUX_EXE_NAME = "Revendik-SPTSSS"
USER_AGENT = f"Revendik-SPTSSS/{__version__}"

_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True)
class ReleaseAsset:
    """Fichier téléchargeable attaché à une release GitHub."""

    name: str
    url: str
    size: int = 0


@dataclass(frozen=True)
class ReleaseInfo:
    """Informations d'une release GitHub."""

    tag: str
    version: str
    html_url: str
    assets: Tuple[ReleaseAsset, ...] = ()
    published_at: str = ""


@dataclass(frozen=True)
class UpdateInfo:
    """Mise à jour disponible pour l'application."""

    current_version: str
    latest_version: str
    release: ReleaseInfo
    asset: Optional[ReleaseAsset] = None


@dataclass(frozen=True)
class UpdateCheckResult:
    """Résultat d'une vérification de mise à jour."""

    status: str  # "update_available", "up_to_date" ou "error"
    current_version: str
    update: Optional[UpdateInfo] = None
    error: str = ""


def parse_version(version: str) -> Tuple[int, int, int]:
    """Convertit une version 'X.Y.Z' (ou 'vX.Y.Z') en tuple d'entiers."""
    match = _VERSION_RE.match((version or "").strip())
    if not match:
        raise ValueError(f"Version invalide : {version!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def is_newer_version(latest: str, current: str) -> bool:
    """Retourne True si latest est strictement plus récente que current."""
    try:
        return parse_version(latest) > parse_version(current)
    except ValueError:
        return False


def parse_latest_release(payload: object) -> Optional[ReleaseInfo]:
    """Convertit la réponse JSON de l'API GitHub en ReleaseInfo."""
    if not isinstance(payload, dict):
        return None
    tag = str(payload.get("tag_name", "")).strip()
    if not tag:
        return None
    try:
        version = ".".join(str(part) for part in parse_version(tag))
    except ValueError:
        version = tag.lstrip("vV")

    assets: List[ReleaseAsset] = []
    raw_assets = payload.get("assets")
    if isinstance(raw_assets, list):
        for raw_asset in raw_assets:
            if not isinstance(raw_asset, dict):
                continue
            name = str(raw_asset.get("name", "")).strip()
            url = str(raw_asset.get("browser_download_url", "")).strip()
            if not name or not url:
                continue
            try:
                size = int(raw_asset.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            assets.append(ReleaseAsset(name=name, url=url, size=size))

    html_url = str(payload.get("html_url") or RELEASES_PAGE_URL).strip()
    return ReleaseInfo(
        tag=tag,
        version=version,
        html_url=html_url or RELEASES_PAGE_URL,
        assets=tuple(assets),
        published_at=str(payload.get("published_at") or ""),
    )


def fetch_latest_release(timeout: float = 4.0) -> Optional[ReleaseInfo]:
    """Interroge l'API GitHub pour la dernière release. Retourne None en cas d'échec."""
    request = urllib.request.Request(
        LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
        payload = json.loads(raw)
    except Exception:
        return None
    return parse_latest_release(payload)


def select_windows_asset(release: ReleaseInfo) -> Optional[ReleaseAsset]:
    """Sélectionne l'archive Windows de la release."""
    expected = f"revendik-sptsss-v{release.version}-windows.zip".lower()
    for asset in release.assets:
        if asset.name.lower() == expected:
            return asset
    for asset in release.assets:
        name = asset.name.lower()
        if name.endswith(".zip") and "windows" in name:
            return asset
    return None


def select_linux_asset(release: ReleaseInfo) -> Optional[ReleaseAsset]:
    """Sélectionne l'archive Linux (.tar.gz) de la release."""
    expected = f"revendik-sptsss-v{release.version}-linux.tar.gz".lower()
    for asset in release.assets:
        if asset.name.lower() == expected:
            return asset
    for asset in release.assets:
        name = asset.name.lower()
        if name.endswith((".tar.gz", ".tgz")) and "linux" in name:
            return asset
    return None


def select_asset_for_platform(
    release: ReleaseInfo, system: Optional[str] = None
) -> Optional[ReleaseAsset]:
    """Sélectionne l'asset correspondant à la plateforme courante."""
    system = system or platform.system()
    if system == "Windows":
        return select_windows_asset(release)
    if system == "Linux":
        return select_linux_asset(release)
    return None


def check_for_update(
    current_version: Optional[str] = None,
    timeout: float = 4.0,
    system: Optional[str] = None,
) -> UpdateCheckResult:
    """Vérifie si une version plus récente est disponible sur GitHub."""
    current = current_version or __version__
    release = fetch_latest_release(timeout=timeout)
    if release is None:
        return UpdateCheckResult(
            status="error",
            current_version=current,
            error="Impossible de contacter GitHub.",
        )
    if not is_newer_version(release.version, current):
        return UpdateCheckResult(status="up_to_date", current_version=current)
    update = UpdateInfo(
        current_version=current,
        latest_version=release.version,
        release=release,
        asset=select_asset_for_platform(release, system),
    )
    return UpdateCheckResult(status="update_available", current_version=current, update=update)


def download_asset(
    asset: ReleaseAsset,
    dest_dir: str,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    timeout: float = 30.0,
) -> str:
    """Télécharge un asset dans dest_dir et retourne le chemin du fichier."""
    os.makedirs(dest_dir, exist_ok=True)
    filename = os.path.basename(asset.name) or "mise_a_jour.zip"
    dest_path = os.path.join(dest_dir, filename)
    request = urllib.request.Request(
        asset.url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response, open(dest_path, "wb") as out:
        header_total = response.headers.get("Content-Length") if response.headers else None
        try:
            total = int(header_total) if header_total else int(asset.size or 0)
        except (TypeError, ValueError):
            total = 0
        downloaded = 0
        while True:
            chunk = response.read(65536)
            if not chunk:
                break
            out.write(chunk)
            downloaded += len(chunk)
            if progress_callback is not None:
                progress_callback(downloaded, total)
    return dest_path


def safe_extract_zip(zip_path: str, dest_dir: str) -> str:
    """Extrait une archive en refusant les chemins hors du dossier cible."""
    dest_root = os.path.abspath(dest_dir)
    os.makedirs(dest_root, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = os.path.abspath(os.path.join(dest_root, member.filename))
            if os.path.commonpath([dest_root, target]) != dest_root:
                raise ValueError("Archive de mise à jour invalide (chemin hors du dossier cible).")
        archive.extractall(dest_root)
    return dest_root


def safe_extract_tar(tar_path: str, dest_dir: str) -> str:
    """Extrait une archive tar(.gz) en refusant chemins hors cible et liens dangereux."""
    dest_root = os.path.abspath(dest_dir)
    os.makedirs(dest_root, exist_ok=True)
    with tarfile.open(tar_path, "r:*") as archive:
        members = archive.getmembers()
        for member in members:
            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                raise ValueError("Archive de mise à jour invalide (lien ou fichier spécial interdit).")
            if os.path.isabs(member.name):
                raise ValueError("Archive de mise à jour invalide (chemin absolu).")
            target = os.path.abspath(os.path.join(dest_root, member.name))
            if os.path.commonpath([dest_root, target]) != dest_root:
                raise ValueError("Archive de mise à jour invalide (chemin hors du dossier cible).")
        try:
            archive.extractall(dest_root, members=members, filter="data")
        except TypeError:  # Python < 3.12 sans filtre d'extraction
            archive.extractall(dest_root, members=members)
    return dest_root


def find_extracted_app_dir(
    extracted_dir: str, exe_name: str = WINDOWS_EXE_NAME
) -> Optional[str]:
    """Retourne le dossier extrait contenant l'exécutable de l'application."""
    for root, _dirs, files in os.walk(extracted_dir):
        if exe_name in files:
            return root
    return None


def extract_update_archive(
    archive_path: str, extract_dir: str, exe_name: str = WINDOWS_EXE_NAME
) -> str:
    """Extrait l'archive de mise à jour (zip ou tar.gz) et retourne le dossier de l'app."""
    if archive_path.lower().endswith((".tar.gz", ".tgz", ".tar")):
        safe_extract_tar(archive_path, extract_dir)
    else:
        safe_extract_zip(archive_path, extract_dir)
    app_dir = find_extracted_app_dir(extract_dir, exe_name)
    if app_dir is None:
        raise FileNotFoundError(
            f"L'archive de mise à jour ne contient pas l'exécutable {exe_name}."
        )
    return app_dir


def build_windows_update_script(
    pid: int,
    source_dir: str,
    install_dir: str,
    exe_name: str = WINDOWS_EXE_NAME,
    script_path: Optional[str] = None,
    cleanup_files: Optional[Sequence[str]] = None,
) -> str:
    """Construit un script .bat qui remplace l'application après sa fermeture."""
    src = os.path.abspath(source_dir)
    dst = os.path.abspath(install_dir)
    cleanup_lines = []
    for path in cleanup_files or ():
        cleanup_lines.append(f'if exist "{os.path.abspath(path)}" del /F /Q "{os.path.abspath(path)}" >nul 2>nul')
    cleanup_block = "\n".join(cleanup_lines)
    if cleanup_block:
        cleanup_block += "\n"

    script = (
        "@echo off\n"
        "setlocal\n"
        f'set "APP_PID={int(pid)}"\n'
        f'set "SRC={src}"\n'
        f'set "DST={dst}"\n'
        f'set "EXE_NAME={exe_name}"\n'
        "\n"
        ":wait_loop\n"
        'tasklist /NH /FI "PID eq %APP_PID%" 2>nul | find "%APP_PID%" >nul\n'
        "if not errorlevel 1 (\n"
        "    ping -n 2 127.0.0.1 >nul\n"
        "    goto wait_loop\n"
        ")\n"
        "\n"
        'copy /Y "%SRC%\\%EXE_NAME%" "%DST%\\%EXE_NAME%" >nul\n'
        "if errorlevel 1 (\n"
        "    ping -n 3 127.0.0.1 >nul\n"
        '    copy /Y "%SRC%\\%EXE_NAME%" "%DST%\\%EXE_NAME%" >nul\n'
        ")\n"
        'if exist "%SRC%\\README.md" copy /Y "%SRC%\\README.md" "%DST%\\README.md" >nul\n'
        'if not exist "%DST%\\config\\config.json" (\n'
        '    if exist "%SRC%\\config\\config.json" (\n'
        '        if not exist "%DST%\\config" mkdir "%DST%\\config"\n'
        '        copy /Y "%SRC%\\config\\config.json" "%DST%\\config\\config.json" >nul\n'
        "    )\n"
        ")\n"
        f"{cleanup_block}"
        'if exist "%SRC%" rd /S /Q "%SRC%" >nul 2>nul\n'
        'cd /D "%DST%"\n'
        'start "" "%DST%\\%EXE_NAME%"\n'
        '(goto) 2>nul & del "%~f0"\n'
    )
    if script_path:
        os.makedirs(os.path.dirname(os.path.abspath(script_path)), exist_ok=True)
        with open(script_path, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(script)
    return script


def build_linux_update_script(
    pid: int,
    source_dir: str,
    install_dir: str,
    exe_name: str = LINUX_EXE_NAME,
    script_path: Optional[str] = None,
    cleanup_files: Optional[Sequence[str]] = None,
) -> str:
    """Construit un script shell qui remplace l'application après sa fermeture."""
    src = os.path.abspath(source_dir)
    dst = os.path.abspath(install_dir)
    cleanup_lines = [
        f"rm -f -- {shlex.quote(os.path.abspath(path))}" for path in cleanup_files or ()
    ]
    cleanup_block = "\n".join(cleanup_lines)
    if cleanup_block:
        cleanup_block += "\n"

    script = (
        "#!/bin/sh\n"
        "set -u\n"
        f"APP_PID={int(pid)}\n"
        f"SRC={shlex.quote(src)}\n"
        f"DST={shlex.quote(dst)}\n"
        f"EXE_NAME={shlex.quote(exe_name)}\n"
        "\n"
        'while kill -0 "$APP_PID" 2>/dev/null; do\n'
        "    sleep 1\n"
        "done\n"
        "\n"
        'mkdir -p "$DST" || exit 1\n'
        'CONFIG_BACKUP=""\n'
        'if [ -f "$DST/config/config.json" ]; then\n'
        '    CONFIG_BACKUP="$(mktemp)" || CONFIG_BACKUP=""\n'
        '    if [ -n "$CONFIG_BACKUP" ]; then\n'
        '        cp -p "$DST/config/config.json" "$CONFIG_BACKUP"\n'
        "    fi\n"
        "fi\n"
        'cp -a "$SRC"/. "$DST"/\n'
        "COPY_STATUS=$?\n"
        'if [ "$COPY_STATUS" -ne 0 ]; then\n'
        "    sleep 2\n"
        '    cp -a "$SRC"/. "$DST"/\n'
        "fi\n"
        'if [ -n "$CONFIG_BACKUP" ] && [ -f "$CONFIG_BACKUP" ]; then\n'
        '    mkdir -p "$DST/config"\n'
        '    cp -p "$CONFIG_BACKUP" "$DST/config/config.json"\n'
        '    rm -f -- "$CONFIG_BACKUP"\n'
        "fi\n"
        'chmod +x "$DST/$EXE_NAME" 2>/dev/null || true\n'
        f"{cleanup_block}"
        'rm -rf -- "$SRC"\n'
        'rmdir -- "$(dirname "$SRC")" 2>/dev/null || true\n'
        'cd "$DST" || exit 1\n'
        'nohup "./$EXE_NAME" >/dev/null 2>&1 &\n'
        'rm -f -- "$0"\n'
        'rmdir -- "$(dirname "$0")" 2>/dev/null || true\n'
        "exit 0\n"
    )
    if script_path:
        os.makedirs(os.path.dirname(os.path.abspath(script_path)), exist_ok=True)
        with open(script_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(script)
        try:
            os.chmod(script_path, 0o755)
        except OSError:
            pass
    return script


def launch_update_script(script_path: str) -> None:
    """Lance le script de remplacement détaché du processus courant."""
    if sys.platform == "win32":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(
            subprocess, "DETACHED_PROCESS", 0
        )
        subprocess.Popen(
            ["cmd.exe", "/c", script_path],
            creationflags=flags,
            close_fds=True,
            cwd=os.path.dirname(os.path.abspath(script_path)),
        )
        return
    if sys.platform.startswith("linux"):
        try:
            os.chmod(script_path, 0o755)
        except OSError:
            pass
        subprocess.Popen(
            ["sh", script_path],
            start_new_session=True,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=os.path.dirname(os.path.abspath(script_path)),
        )
        return
    raise RuntimeError(
        "L'installation automatique du binaire est prise en charge sous Windows et Linux uniquement."
    )


def is_frozen() -> bool:
    """Retourne True si l'application s'exécute depuis un exécutable PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def get_install_dir(base_dir: Optional[str] = None) -> str:
    """Retourne le dossier de l'installation à mettre à jour."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(base_dir or os.getcwd())


def is_git_checkout(base_dir: str) -> bool:
    """Retourne True si le dossier est un dépôt git (clone ou worktree)."""
    return os.path.exists(os.path.join(base_dir, ".git"))


def run_git_pull(repo_dir: str, timeout: float = 60.0) -> Tuple[bool, str]:
    """Exécute git pull --ff-only dans le dépôt. Retourne (succès, sortie)."""
    try:
        completed = subprocess.run(
            ["git", "-C", repo_dir, "pull", "--ff-only"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    output = (completed.stdout or "").strip()
    if completed.stderr and completed.stderr.strip():
        output = f"{output}\n{completed.stderr.strip()}".strip()
    return completed.returncode == 0, output


def open_url(url: str) -> None:
    """Ouvre une URL dans le navigateur par défaut."""
    webbrowser.open(url)


def prepare_windows_update(
    update: UpdateInfo,
    install_dir: str,
    work_dir: Optional[str] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> str:
    """Télécharge, extrait et prépare le script de remplacement Windows.

    Retourne le chemin du script .bat prêt à être lancé.
    """
    if update.asset is None:
        raise FileNotFoundError(
            "Aucun fichier de mise à jour Windows n'est disponible dans cette release."
        )
    work_dir = work_dir or tempfile.mkdtemp(prefix="revendik_update_")
    zip_path = download_asset(update.asset, work_dir, progress_callback=progress_callback)
    extract_dir = os.path.join(work_dir, "extrait")
    source_dir = extract_update_archive(zip_path, extract_dir)
    script_path = os.path.join(work_dir, "installer_mise_a_jour.bat")
    build_windows_update_script(
        os.getpid(),
        source_dir,
        install_dir,
        script_path=script_path,
        cleanup_files=[zip_path],
    )
    return script_path


def prepare_linux_update(
    update: UpdateInfo,
    install_dir: str,
    work_dir: Optional[str] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> str:
    """Télécharge, extrait et prépare le script de remplacement Linux.

    Retourne le chemin du script .sh prêt à être lancé.
    """
    if update.asset is None:
        raise FileNotFoundError(
            "Aucun fichier de mise à jour Linux n'est disponible dans cette release."
        )
    work_dir = work_dir or tempfile.mkdtemp(prefix="revendik_update_")
    archive_path = download_asset(update.asset, work_dir, progress_callback=progress_callback)
    extract_dir = os.path.join(work_dir, "extrait")
    source_dir = extract_update_archive(archive_path, extract_dir, exe_name=LINUX_EXE_NAME)
    script_path = os.path.join(work_dir, "installer_mise_a_jour.sh")
    build_linux_update_script(
        os.getpid(),
        source_dir,
        install_dir,
        script_path=script_path,
        cleanup_files=[archive_path],
    )
    return script_path


def prepare_update(
    update: UpdateInfo,
    install_dir: str,
    work_dir: Optional[str] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    system: Optional[str] = None,
) -> str:
    """Prépare la mise à jour automatique pour la plateforme courante."""
    system = system or platform.system()
    if system == "Windows":
        return prepare_windows_update(
            update, install_dir, work_dir=work_dir, progress_callback=progress_callback
        )
    if system == "Linux":
        return prepare_linux_update(
            update, install_dir, work_dir=work_dir, progress_callback=progress_callback
        )
    raise RuntimeError(f"Mise à jour automatique non prise en charge sur la plateforme {system}.")
