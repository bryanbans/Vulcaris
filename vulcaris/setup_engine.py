"""One-command llama-server bootstrapper (`vulcaris setup`) using official llama.cpp releases."""

from __future__ import annotations

import json
import platform
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from vulcaris.downloader import download_file
from vulcaris.hardware import HardwareProfile, detect_hardware, native_subprocess_env, probe_rocm_device
from vulcaris.storage import bin_dir

LLAMA_CPP_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"
POSIX_ENGINE_TAG = "b13041"
WINDOWS_ROCM_TAG = "b13171"
WINDOWS_ROCM_ASSET = "llama-b13171-bin-win-rocm-10.0-x64.zip"
WINDOWS_ROCM_SHA256 = "75b04c93683dc9c6389e926721102867857aed4e330b74b218badda69c8c64a9"
# Official b13041 archive digests. Keep the engine, CUDA companion, and SHA-256 pinned together.
_POSIX_FILES = {
    "llama-b13041-bin-macos-arm64.tar.gz": (17195556, "83ffec2854024e57601771881029bc06d730ae6f2b3de6b990ada24823472c64"),
    "llama-b13041-bin-macos-x64.tar.gz": (12803107, "f9af8801395ae03c74682f5046142d4e82c08f5586c0478ac40d7a8e2276bbc4"),
    "llama-b13041-bin-ubuntu-x64.tar.gz": (23819012, "dd5996d2b31493e9de650e9751aaaed3d4fc019b7c92073f9c3024b7cf61ed9a"),
    "llama-b13041-bin-ubuntu-arm64.tar.gz": (19359041, "3ffe6acc7078816c6297aeb56a7469f3df6389a552d1572e634bfd4a28915a17"),
    "llama-b13041-bin-ubuntu-vulkan-x64.tar.gz": (36597448, "bc65518324c4d59b3fc00fd3ca398839f3ba4a3315d63de1a166820164cb6099"),
    "llama-b13041-bin-ubuntu-vulkan-arm64.tar.gz": (29386760, "3bbf393ef7c6dc5f549a049f66e5e2a96c471e6d962f44a876d999e94cac31c1"),
    "llama-b13041-bin-ubuntu-cuda-12.8-x64.tar.gz": (230300989, "59833dd1371f6c125420658287d23116eac05ea3ef35ae78e86f4b2b5f5a5b34"),
    "cudart-llama-b13041-bin-ubuntu-cuda-12.8-x64.tar.gz": (594379645, "afbcd285b362cb4bf58c2c8d7afb1b07c0191535f88304251cda4c5a7d59061b"),
    "llama-b13041-bin-ubuntu-cuda-13.5-arm64.tar.gz": (229079772, "84256d6e3cff8643854fd2837e4a212a4b8e8d14722da27994a084a7717a43e8"),
    "cudart-llama-b13041-bin-ubuntu-cuda-13.5-arm64.tar.gz": (559873942, "ca4d32cb558f53188ec86ef158aeb00dd5c40f27c5a447d788f52a354ade78b3"),
}
_ENGINE_INSTALL_LOCK = threading.Lock()
# Extra engines for the acceleration check, pinned to the same build as the verified HIP engine.
EXTRA_ENGINE_TAG = "b13171"
EXTRA_ENGINES = {
    "vulkan": ("llama-b13171-bin-win-vulkan-x64.zip", 39010051,
               "71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd"),
}


@dataclass
class EngineAssetChoice:
    tag: str
    asset_name: str
    download_url: str
    size_mb: float
    backend: str
    os_name: str
    arch: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_release_asset(
    release_json: dict[str, Any],
    os_system: str,
    machine: str,
    gpu_backend: str,
) -> EngineAssetChoice:
    """Pick the best official llama.cpp release archive for the target OS, CPU arch, and GPU backend."""
    tag = str(release_json.get("tag_name") or "latest")
    assets = release_json.get("assets") or []
    os_low = os_system.lower()
    arch_low = machine.lower()
    is_arm = "arm" in arch_low or "aarch64" in arch_low

    def _matches(name: str) -> int:
        n = name.lower()
        if not (n.endswith(".zip") or n.endswith(".tar.gz") or n.endswith(".tgz")):
            return -1
        if "cudart" in n or "xcframework" in n or "source" in n:
            return -1
        if not n.startswith("llama-"):
            return -1

        score = 0
        if os_low == "windows":
            if "win" not in n:
                return -1
            if is_arm and "arm64" not in n:
                return -1
            if not is_arm and "x64" not in n:
                return -1
            if gpu_backend == "cuda":
                if "cuda" in n:
                    score += 100
                    if "12." in n or "cu12" in n:
                        score += 20
                elif "vulkan" in n:
                    score += 50
                elif "cpu" in n:
                    score += 10
            elif gpu_backend == "rocm":
                # Explicit HIP selection must never silently install another backend.
                return 100 if not is_arm and ("-rocm-" in n or "-hip-" in n) else -1
            elif gpu_backend == "vulkan":
                if "vulkan" in n:
                    score += 100
                elif "cpu" in n:
                    score += 10
            else:
                if "cpu" in n:
                    score += 100
                elif "vulkan" in n:
                    score += 40

        elif os_low == "darwin":
            if "macos" not in n:
                return -1
            if is_arm and "arm64" in n:
                score += 100
            elif not is_arm and "x64" in n:
                score += 100
            else:
                return -1

        elif os_low == "linux":
            if "ubuntu" not in n and "linux" not in n:
                return -1
            if is_arm and "arm64" not in n and "aarch64" not in n:
                return -1
            if not is_arm and "x64" not in n and "x86_64" not in n:
                return -1
            if gpu_backend == "cuda" and "-cuda-" in n:
                score += 120 if "-cuda-12.8-" in n else 100
            elif gpu_backend == "vulkan" and "-vulkan-" in n:
                score += 100
            elif re.search(r"-bin-(?:ubuntu|linux)-(?:x64|x86_64|arm64|aarch64)\.(?:zip|tar\.gz|tgz)$", n):
                score += 60
        else:
            return -1

        return score

    ranked: list[tuple[int, dict[str, Any]]] = []
    for asset in assets:
        name = str(asset.get("name") or "")
        sc = _matches(name)
        if sc > 0:
            ranked.append((sc, asset))

    if not ranked:
        raise RuntimeError(
            f"No matching llama.cpp release asset found for {os_system}/{machine}/{gpu_backend} in {tag}."
        )

    ranked.sort(key=lambda x: x[0], reverse=True)
    best = ranked[0][1]
    selected_name = str(best["name"]).lower()
    backend = next((kind for kind in ("cuda", "vulkan", "rocm") if f"-{kind}-" in selected_name), "cpu")
    if "-hip-" in selected_name:
        backend = "rocm"
    if os_low == "darwin" and is_arm:
        backend = "metal"
    return EngineAssetChoice(
        tag=tag,
        asset_name=str(best["name"]),
        download_url=str(best["browser_download_url"]),
        size_mb=round(int(best.get("size", 0)) / (1024**2), 1),
        backend=backend,
        os_name=os_system,
        arch=machine,
    )


def fetch_latest_release() -> dict[str, Any]:
    req = urllib.request.Request(
        LLAMA_CPP_RELEASES_API,
        headers={"User-Agent": "Vulcaris/0.2.0", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if isinstance(data, list):
        for rel in data:
            assets = rel.get("assets") or []
            if any(str(a.get("name", "")).lower().startswith("llama-") for a in assets):
                return rel
        if data:
            return data[0]
    return data


def _extract_archive(archive: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    name_low = archive.name.lower()
    if name_low.endswith(".zip"):
        with zipfile.ZipFile(archive, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                target_name = Path(member.filename).name
                if not target_name:
                    continue
                out_path = dest_dir / target_name
                with zf.open(member) as src, out_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    else:
        with tarfile.open(archive, "r:*") as tf:
            names = {Path(member.name).name for member in tf.getmembers() if member.isfile() or member.issym()}
            for member in tf.getmembers():
                name = Path(member.name).name
                if not name or name in (".", ".."):
                    continue
                out_path = dest_dir / name
                if member.issym():
                    # Preserve library aliases without letting links escape the staging directory.
                    target = Path(member.linkname)
                    if len(target.parts) != 1 or target.name not in names or target.name == name:
                        raise RuntimeError(f"Unsupported library alias in {archive.name}: {name}")
                    out_path.symlink_to(target.name)
                elif member.isfile():
                    extracted = tf.extractfile(member)
                    if extracted is not None:
                        with extracted, out_path.open("xb") as dst:
                            shutil.copyfileobj(extracted, dst)

    for exe_name in ("llama-server.exe", "llama-server"):
        candidate = dest_dir / exe_name
        if candidate.is_file():
            if platform.system() != "Windows":
                candidate.chmod(candidate.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            return candidate
    raise RuntimeError(f"Extracted {archive.name}, but llama-server executable was not found in {dest_dir}.")


def _posix_release() -> dict[str, Any]:
    root = f"https://github.com/ggml-org/llama.cpp/releases/download/{POSIX_ENGINE_TAG}/"
    return {
        "tag_name": POSIX_ENGINE_TAG,
        "assets": [
            {"name": name, "size": size, "digest": f"sha256:{digest}", "browser_download_url": root + name}
            for name, (size, digest) in _POSIX_FILES.items()
        ],
    }


def _download_asset(asset: dict[str, Any], dest: Path, on_progress=None) -> None:
    digest = re.fullmatch(r"sha256:([a-f0-9]{64})", asset.get("digest") or "")
    if not digest:
        raise RuntimeError(f"No SHA-256 was published for {asset['name']}. Installation stopped. Try again later.")
    download_file(asset["browser_download_url"], dest, expected_sha256=digest[1], on_progress=on_progress)


def _verify_engine(executable: Path) -> str:
    try:
        result = subprocess.run(
            [str(executable), "--version"], capture_output=True, text=True, errors="replace",
            timeout=15, cwd=executable.parent, env=native_subprocess_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"The downloaded engine could not run: {exc}") from exc
    output = "\n".join((result.stdout, result.stderr)).strip()
    if result.returncode or not output:
        detail = output.splitlines()[-1] if output else f"exit code {result.returncode}"
        raise RuntimeError(f"The downloaded engine failed its startup check: {detail}")
    version = next((line.strip() for line in output.splitlines() if "version:" in line.lower()), output.splitlines()[0])
    return version.strip()


def bootstrap_llama_server(
    hw: HardwareProfile | None = None,
    backend_override: str | None = None,
    dry_run: bool = False,
    target_bin_dir: Path | None = None,
    report: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Resolve and optionally install the matching official llama-server binary into ~/.vulcaris/bin."""
    profile = hw or detect_hardware()
    backend = backend_override if (backend_override and backend_override != "auto") else profile.gpu_backend
    system = platform.system()
    if backend == "rocm" and (system != "Windows" or platform.machine().lower() not in ("amd64", "x86_64")):
        raise RuntimeError("The experimental managed HIP engine is available for Windows x64 only.")
    if backend == "rocm" and system == "Windows":
        release = {"tag_name": WINDOWS_ROCM_TAG, "assets": [{
            "name": WINDOWS_ROCM_ASSET, "size": 316299118, "digest": "sha256:" + WINDOWS_ROCM_SHA256,
            "browser_download_url": f"https://github.com/ggml-org/llama.cpp/releases/download/{WINDOWS_ROCM_TAG}/{WINDOWS_ROCM_ASSET}",
        }]}
    else:
        release = _posix_release() if system in ("Linux", "Darwin") else fetch_latest_release()
    choice = select_release_asset(release, system, platform.machine(), backend)
    install_dir = target_bin_dir or bin_dir()
    assets = {asset["name"]: asset for asset in release.get("assets", [])}
    companion = None
    if choice.backend == "cuda":
        if system == "Linux":
            companion = assets.get("cudart-" + choice.asset_name)
            if not companion:
                raise RuntimeError("The required CUDA runtime archive is missing from this release.")
        elif system == "Windows":
            suffix = choice.asset_name.split("-win-cuda-", 1)[-1]
            companion = next((asset for name, asset in assets.items()
                              if name.startswith("cudart-") and name.endswith("-win-cuda-" + suffix)), None)
    if dry_run:
        archives = [assets[choice.asset_name]] + ([companion] if companion else [])
        sizes = [int(asset.get("size") or 0) for asset in archives]
        return {"dry_run": True, "installed": False, "asset": choice.to_dict(), "dest_dir": str(install_dir),
                "archives": [asset["name"] for asset in archives],
                "download_mib": round(sum(sizes) / 2**20, 1) if all(sizes) else None}

    install_dir.parent.mkdir(parents=True, exist_ok=True)
    with _ENGINE_INSTALL_LOCK, tempfile.TemporaryDirectory(dir=install_dir.parent) as td:
        temp = Path(td)
        staging = temp / "engine"
        def unpack(asset, component):
            archive = temp / asset["name"]

            def progress(done, total, speed, eta):
                if report:
                    report({"phase": "download", "component": component, "done": done,
                            "total": total, "speed": speed})

            progress(0, asset.get("size") or 0, 0, None)
            _download_asset(asset, archive, on_progress=progress)
            if report:
                report({"phase": "extract", "component": component})
            return _extract_archive(archive, staging)

        server_exe = unpack(assets[choice.asset_name], "engine")
        if companion:
            unpack(companion, "CUDA runtime")
        if report:
            report({"phase": "check"})

        version = _verify_engine(server_exe)
        if choice.backend == "rocm" and not probe_rocm_device(server_exe):
            raise RuntimeError(
                "HIP could not find exactly one usable ROCm GPU. Install the compatible AMD driver and ROCm 10 runtime, "
                "then retry, or select Vulkan. Multiple visible ROCm GPUs require separate qualification. "
                "The existing engine has been kept."
            )
        (staging / "vulcaris-engine.json").write_text(
            json.dumps({"backend": choice.backend, "version": version}), encoding="utf-8",
        )
        # Keep the existing installation until the complete staged engine can run.
        previous = install_dir.with_name(install_dir.name + "-previous")
        if previous.exists() and install_dir.exists():
            shutil.rmtree(previous)
        if install_dir.exists():
            install_dir.rename(previous)
        try:
            staging.rename(install_dir)
        except OSError:
            if previous.exists() and not install_dir.exists():
                previous.rename(install_dir)
            raise

    return {
        "dry_run": False,
        "installed": True,
        "asset": choice.to_dict(),
        "llama_server_path": str(install_dir / server_exe.name),
        "version_output": version,
    }


def install_extra_engine(backend: str, *, dry_run: bool = False) -> dict[str, Any]:
    """Install a pinned engine beside the main one, for checking other devices. The main engine is unchanged."""
    from vulcaris.acceleration import engines_dir

    if platform.system() != "Windows" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("Extra engines are available for Windows x64 only.")
    if backend not in EXTRA_ENGINES:
        raise RuntimeError(f"Choose one of: {', '.join(EXTRA_ENGINES)}.")
    name, size, digest = EXTRA_ENGINES[backend]
    install_dir = engines_dir() / f"{backend}-{EXTRA_ENGINE_TAG}"
    asset = {"name": name, "size": size, "digest": "sha256:" + digest,
             "browser_download_url": f"https://github.com/ggml-org/llama.cpp/releases/download/{EXTRA_ENGINE_TAG}/{name}"}
    info = {"backend": backend, "tag": EXTRA_ENGINE_TAG, "asset_name": name, "size_mb": round(size / 1e6, 1),
            "sha256": digest, "download_url": asset["browser_download_url"]}
    if dry_run:
        return {"dry_run": True, "installed": False, "asset": info, "dest_dir": str(install_dir)}
    install_dir.parent.mkdir(parents=True, exist_ok=True)
    with _ENGINE_INSTALL_LOCK, tempfile.TemporaryDirectory(dir=install_dir.parent) as td:
        temp = Path(td)
        archive = temp / name
        _download_asset(asset, archive)
        server_exe = _extract_archive(archive, temp / "engine")
        version = _verify_engine(server_exe)
        (temp / "engine" / "vulcaris-engine.json").write_text(
            json.dumps({"backend": backend, "version": version}), encoding="utf-8")
        if install_dir.exists():
            shutil.rmtree(install_dir)
        (temp / "engine").rename(install_dir)
    return {"dry_run": False, "installed": True, "asset": info, "llama_server_path": str(install_dir / server_exe.name),
            "version_output": version}
