"""Hardware detection for multi-GPU VRAM, system RAM, CPU, SSD storage, and inference binaries."""

from __future__ import annotations

import ctypes
import functools
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from vulcaris.storage import vulcaris_home


@dataclass
class GPUDevice:
    index: int
    name: str
    vram_total_gb: float
    vram_free_gb: float
    backend: str  # "cuda", "metal", "rocm", "vulkan", "cpu"
    vram_used_gb: float = 0.0
    utilization_pct: int | None = None
    shared_memory: bool = False


@dataclass
class HardwareProfile:
    os_name: str
    cpu_name: str
    cpu_cores: int
    ram_total_gb: float
    ram_available_gb: float
    gpu_name: str
    gpu_vram_gb: float
    gpu_backend: str
    disk_free_gb: float
    disk_path: str
    llama_server_path: str | None
    gpus: list[GPUDevice] = field(default_factory=list)
    cpu_physical_cores: int | None = None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["gpus"] = [asdict(g) for g in self.gpus]
        vram_free = round(sum(g.vram_free_gb for g in self.gpus), 2) if self.gpus else 0.0
        vram_used = (
            round(sum(g.vram_used_gb if g.vram_used_gb > 0 else max(0.0, g.vram_total_gb - g.vram_free_gb) for g in self.gpus), 2)
            if self.gpus
            else 0.0
        )
        utils = [g.utilization_pct for g in self.gpus if g.utilization_pct is not None]
        data["gpu_vram_free_gb"] = vram_free
        data["gpu_vram_used_gb"] = vram_used
        data["gpu_utilization_pct"] = max(utils) if utils else None
        data["ram_used_gb"] = round(max(0.0, self.ram_total_gb - self.ram_available_gb), 1)
        return data


ENGINE_RECEIPT = "vulcaris-engine.json"
LEGACY_ENGINE_RECEIPT = "benchlm-engine.json"  # Written by engines installed before v0.46.0.


def engine_receipt(folder) -> Path:
    """The engine folder's version record, preferring the current name."""
    folder = Path(folder)
    legacy = folder / LEGACY_ENGINE_RECEIPT
    current = folder / ENGINE_RECEIPT
    return legacy if legacy.is_file() and not current.is_file() else current


def installed_engine_backend(hw: HardwareProfile) -> str | None:
    if hw.llama_server_path:
        try:
            receipt = engine_receipt(Path(hw.llama_server_path).parent)
            installed = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if isinstance(installed, dict):
            return installed.get("backend")
    return None


def engine_hardware(hw: HardwareProfile) -> HardwareProfile:
    """Plan for the installed runtime while preserving the detected GPU for setup."""
    backend = installed_engine_backend(hw)
    if backend == "rocm":
        gpu = probe_rocm_device(Path(hw.llama_server_path))
        if gpu:
            return replace(hw, gpu_backend="rocm", gpu_name=gpu.name, gpu_vram_gb=gpu.vram_total_gb, gpus=[gpu])
        return replace(hw, gpu_backend="cpu", gpu_vram_gb=0.0, gpu_name="ROCm device unavailable (CPU only)", gpus=[])
    if backend == "cpu" and hw.gpu_backend != "cpu":
        return replace(hw, gpu_backend="cpu", gpu_vram_gb=0.0, gpu_name="CPU engine", gpus=[])
    return hw


def native_subprocess_env() -> dict[str, str] | None:
    """Use system libraries for external programs launched by a frozen Linux app."""
    if not (sys.platform.startswith("linux") and getattr(sys, "frozen", False)):
        return None
    env = os.environ.copy()
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    env.pop("LD_LIBRARY_PATH", None)
    if original is not None:
        env["LD_LIBRARY_PATH"] = original
    return env


def _run_quiet(cmd: list[str], timeout: float = 3.0) -> str | None:
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=native_subprocess_env(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _parse_rocm_device(output: str) -> GPUDevice | None:
    """Use the runtime's actual device-memory report, never CIM's estimated free VRAM."""
    matches = re.findall(r"(?m)^\s*ROCm(\d+):\s*(.+?)\s*\((\d+) MiB,\s*(\d+) MiB free\)\s*$", output)
    if len(matches) != 1:
        return None
    index, name, total_mib, free_mib = matches[0]
    total, free = int(total_mib), int(free_mib)
    if not 0 < free <= total:
        return None
    # Generic Radeon Graphics and Radeon 8050S/8060S share system memory.
    # Treat unfamiliar device names conservatively until physically qualified.
    shared = not bool(re.search(r"\b(?:RX|PRO)\b", name, re.I))
    return GPUDevice(int(index), name, round(total / 1024, 2), round(free / 1024, 2), "rocm",
                     round((total - free) / 1024, 2), shared_memory=shared)


def probe_rocm_device(binary: Path) -> GPUDevice | None:
    """Reject CPU-only or ambiguous HIP startup even when --version succeeds."""
    try:
        result = subprocess.run([str(binary), "--list-devices"], capture_output=True, text=True,
                                errors="replace", timeout=15, cwd=binary.parent,
                                env=native_subprocess_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return _parse_rocm_device(result.stdout + "\n" + result.stderr) if result.returncode == 0 else None


def _detect_ram_gb(*, measured_only: bool = False) -> tuple[float, float]:
    """Return zeroes for unavailable telemetry when planning estimates are inappropriate."""
    system = platform.system()
    if system == "Windows":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            total = stat.ullTotalPhys / (1024**3)
            avail = stat.ullAvailPhys / (1024**3)
            return round(total, 1), round(avail, 1)

    elif system == "Linux":
        meminfo = Path("/proc/meminfo")
        if meminfo.exists():
            data: dict[str, int] = {}
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    data[parts[0].rstrip(":")] = int(parts[1])
            total = data.get("MemTotal", 0) / (1024**2)
            if measured_only and "MemAvailable" not in data:
                return 0.0, 0.0
            avail = data.get("MemAvailable", data.get("MemFree", 0)) / (1024**2)
            if total > 0:
                return round(total, 1), round(avail, 1)

    elif system == "Darwin" and not measured_only:
        out = _run_quiet(["sysctl", "-n", "hw.memsize"])
        if out and out.isdigit():
            total = int(out) / (1024**3)
            return round(total, 1), round(total * 0.7, 1)

    return (0.0, 0.0) if measured_only else (16.0, 10.0)


def _detect_gpus() -> list[GPUDevice]:
    devices: list[GPUDevice] = []

    # 1. NVIDIA via nvidia-smi (supports multi-GPU + live used/free VRAM + GPU utilization)
    nv = _run_quiet(
        [
            "nvidia-smi",
            "--query-gpu=index,name,memory.total,memory.free,memory.used,utilization.gpu",
            "--format=csv,noheader,nounits",
        ]
    )
    if nv:
        for line in nv.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 4:
                try:
                    idx = int(parts[0])
                    name = parts[1]
                    total_gb = round(float(parts[2]) / 1024.0, 2)
                    free_gb = round(float(parts[3]) / 1024.0, 2)
                    used_gb = round(float(parts[4]) / 1024.0, 2) if len(parts) >= 5 else round(max(0.0, total_gb - free_gb), 2)
                    util_pct = int(float(parts[5])) if len(parts) >= 6 and parts[5].replace(".", "", 1).isdigit() else None
                    devices.append(GPUDevice(idx, name, round(total_gb, 1), round(free_gb, 2), "cuda", used_gb, util_pct))
                except ValueError:
                    pass
        if devices:
            return devices

    # 2. Apple Silicon unified memory
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        total_ram, avail_ram = _detect_ram_gb()
        unified = round(total_ram * 0.75, 1)
        return [GPUDevice(0, "Apple Silicon (Metal Unified)", unified, round(avail_ram * 0.75, 1), "metal")]

    # 3. Windows CIM fallback (AMD / Intel / discrete GPUs, cached once per session)
    if platform.system() == "Windows":
        cim_gpus = list(_detect_windows_cim_gpus())
        if cim_gpus:
            return cim_gpus

    if platform.system() == "Linux":
        return _linux_gpus(_run_quiet(["vulkaninfo"]) or "")
    return []


def _linux_gpus(report: str, drm: Path = Path("/sys/class/drm")) -> list[GPUDevice]:
    """Prefer Vulkan's device-local heaps. Minimal installations may only expose DRM."""
    devices = []
    for block in re.split(r"(?m)^GPU\d+:\s*$", report)[1:]:
        name = re.search(r"deviceName\s*=\s*(.+)", block)
        kind = re.search(r"deviceType\s*=\s*PHYSICAL_DEVICE_TYPE_(INTEGRATED|DISCRETE)_GPU", block)
        if not name or not kind or not re.search(r"vendorID\s*=\s*0x(1002|8086)\b", block, re.I):
            continue
        shared = kind[1] == "INTEGRATED"
        sizes = []
        for heap in re.split(r"memoryHeaps\[\d+\]:", block)[1:]:
            heap = heap.split("memoryTypes:")[0]
            size = re.search(r"size\s*=\s*(\d+)", heap)
            if size and "DEVICE_LOCAL" in heap:
                sizes.append(int(size[1]) / 2**30)
        total = round(max(sizes, default=0), 2)
        devices.append(GPUDevice(len(devices), name[1].strip(), total, round(total * .85, 2),
                                 "vulkan", shared_memory=shared))
    if not devices:
        for card in sorted(drm.glob("card[0-9]*")):
            if not card.name[4:].isdigit():
                continue
            device = card / "device"
            try:
                vendor = {"0x1002": "AMD", "0x8086": "Intel"}[(device / "vendor").read_text().strip().lower()]
                pci_id = (device / "device").read_text().strip()
            except (KeyError, OSError, UnicodeError):
                continue
            try:
                total = max(0, int((device / "mem_info_vram_total").read_text())) / 2**30
            except (ValueError, OSError, OverflowError):
                total = 0
            try:
                free = max(0, total - max(0, int((device / "mem_info_vram_used").read_text())) / 2**30)
            except (ValueError, OSError, OverflowError):
                free = total * .85
            devices.append(GPUDevice(len(devices), f"{vendor} GPU ({pci_id})", round(total, 2),
                                     round(free, 2), "vulkan"))
    # Do not pool an integrated adapter's shared heap with a discrete card.
    return [g for g in devices if not g.shared_memory] or devices[:1]


# Win32_VideoController.AdapterRAM is a 32-bit field, so Windows reports any card with
# 4 GiB or more as just under 4 GiB. The display driver's registry key stores the real
# 64-bit size in HardwareInformation.qwMemorySize. Integrated GPUs report a small dedicated
# size there and their shared memory in AdapterRAM, so the larger value is used.
_WINDOWS_GPU_QUERY = (
    "Get-CimInstance Win32_VideoController | ForEach-Object { \"CIM|$($_.Name)|$($_.AdapterRAM)\" }; "
    "Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Class\\{4d36e968-e325-11ce-bfc1-08002be10318}\\0*' "
    "-ErrorAction SilentlyContinue | ForEach-Object { \"REG|$($_.DriverDesc)|$($_.'HardwareInformation.qwMemorySize')\" }"
)


def _parse_windows_gpus(output: str) -> tuple[GPUDevice, ...]:
    """Combine CIM adapter names with registry memory sizes, keeping the larger size per adapter."""
    registry: dict[str, int] = {}
    adapters: list[tuple[str, int]] = []
    for line in output.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            continue
        kind, name, raw = parts[0], parts[1].strip(), parts[2].strip()
        try:
            size = int(raw)
        except ValueError:
            size = 0
        if kind == "REG" and name and size > 0:
            registry[name.lower()] = max(size, registry.get(name.lower(), 0))
        elif kind == "CIM" and name:
            adapters.append((name, size))
    found: list[GPUDevice] = []
    for name, adapter_ram in adapters:
        size = max(registry.get(name.lower(), 0), adapter_ram)
        if size <= 0:
            continue
        ram_gb = round(size / (1024**3), 1)
        backend = "cuda" if "nvidia" in name.lower() else "vulkan"
        found.append(GPUDevice(len(found), name, ram_gb, round(ram_gb * 0.85, 1), backend))
    return tuple(found)


@functools.lru_cache(maxsize=1)
def _detect_windows_cim_gpus() -> tuple[GPUDevice, ...]:
    out = _run_quiet(["powershell", "-NoProfile", "-Command", _WINDOWS_GPU_QUERY], timeout=8.0)
    return _parse_windows_gpus(out or "")


def _find_llama_server() -> str | None:
    local_bin = vulcaris_home() / 'bin'
    for candidate in ("llama-server.exe", "llama-server"):
        p = local_bin / candidate
        if p.is_file():
            return str(p)
    return shutil.which("llama-server") or shutil.which("llama-server.exe")


def _parse_windows_cpu_info(output: str) -> tuple[str | None, int | None]:
    """Parse `Name|NumberOfCores` lines from Win32_Processor."""
    cpu_name: str | None = None
    total_cores = 0
    for line in output.splitlines():
        parts = line.strip().split("|")
        if not parts:
            continue
        name = parts[0].strip()
        if name and cpu_name is None:
            cpu_name = name
        if len(parts) >= 2:
            try:
                cores = int(parts[1].strip())
                if cores > 0:
                    total_cores += cores
            except ValueError:
                pass
    return cpu_name, (total_cores if total_cores > 0 else None)


def _parse_linux_physical_cores(cpuinfo_text: str) -> int | None:
    """Count unique physical cores from Linux /proc/cpuinfo."""
    pairs: set[tuple[str, str]] = set()
    cores_per_socket: dict[str, int] = {}
    phys_id: str | None = None
    core_id: str | None = None
    cpu_cores: int | None = None

    def flush() -> None:
        nonlocal phys_id, core_id, cpu_cores
        if phys_id is not None and core_id is not None:
            pairs.add((phys_id, core_id))
        if phys_id is not None and cpu_cores is not None and cpu_cores > 0:
            cores_per_socket[phys_id] = max(cores_per_socket.get(phys_id, 0), cpu_cores)
        phys_id = None
        core_id = None
        cpu_cores = None

    for raw in cpuinfo_text.splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        low = key.lower()
        if low == "physical id":
            phys_id = value
        elif low == "core id":
            core_id = value
        elif low == "cpu cores":
            try:
                cpu_cores = int(value)
            except ValueError:
                pass
    flush()
    if pairs:
        return len(pairs)
    if cores_per_socket:
        return sum(cores_per_socket.values())
    return None


@functools.lru_cache(maxsize=1)
def _detect_windows_cpu_info() -> tuple[str | None, int | None]:
    out = _run_quiet(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            'Get-CimInstance Win32_Processor | ForEach-Object { "$($_.Name)|$($_.NumberOfCores)" }',
        ],
        timeout=4.0,
    )
    return _parse_windows_cpu_info(out or "")


@functools.lru_cache(maxsize=1)
def _detect_cpu_name() -> str:
    if platform.system() == "Windows":
        name, _ = _detect_windows_cpu_info()
        if name:
            return name
    return platform.processor() or platform.machine() or "Unknown CPU"


@functools.lru_cache(maxsize=1)
def _detect_physical_cores(logical_cores: int) -> int:
    system = platform.system()
    detected: int | None = None
    if system == "Windows":
        _, detected = _detect_windows_cpu_info()
    elif system == "Darwin":
        out = _run_quiet(["sysctl", "-n", "hw.physicalcpu"], timeout=3.0)
        if out and out.isdigit():
            detected = int(out)
    elif system == "Linux":
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.is_file():
            try:
                detected = _parse_linux_physical_cores(cpuinfo.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                detected = None
    if detected and detected > 0:
        return min(detected, logical_cores) if logical_cores > 0 else detected
    return max(1, logical_cores // 2) if logical_cores >= 4 else max(1, logical_cores)


def detect_hardware(storage_path: str | Path | None = None) -> HardwareProfile:
    """Inspect local CPU, RAM, GPU(s), SSD free space, and llama-server availability."""
    target_path = Path(storage_path) if storage_path else Path.home()
    try:
        disk_usage = shutil.disk_usage(target_path)
        disk_free_gb = round(disk_usage.free / (1024**3), 1)
    except OSError:
        disk_free_gb = 0.0

    ram_total, ram_avail = _detect_ram_gb()
    gpus = _detect_gpus()
    if gpus:
        total_vram = round(sum(g.vram_total_gb for g in gpus), 1)
        gpu_name = gpus[0].name if len(gpus) == 1 else f"{len(gpus)}x {gpus[0].name}"
        gpu_backend = gpus[0].backend
    else:
        total_vram = 0.0
        gpu_name = "No dedicated GPU detected (CPU mode)"
        gpu_backend = "cpu"

    logical_cores = os.cpu_count() or 4
    return HardwareProfile(
        os_name=f"{platform.system()} {platform.release()}",
        cpu_name=_detect_cpu_name(),
        cpu_cores=logical_cores,
        cpu_physical_cores=_detect_physical_cores(logical_cores),
        ram_total_gb=ram_total,
        ram_available_gb=ram_avail,
        gpu_name=gpu_name,
        gpu_vram_gb=total_vram,
        gpu_backend=gpu_backend,
        disk_free_gb=disk_free_gb,
        disk_path=str(target_path),
        llama_server_path=_find_llama_server(),
        gpus=gpus,
    )


def sample_nvidia_vram_gib(metric: str) -> float | None:
    """Sample one NVIDIA VRAM metric across detected devices."""
    try:
        res = subprocess.run(
            ["nvidia-smi", f"--query-gpu=memory.{metric}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and res.stdout.strip():
            vals = [float(line.strip()) for line in res.stdout.strip().splitlines() if line.strip()]
            if vals:
                return round(sum(vals) / 1024.0, 2)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None
