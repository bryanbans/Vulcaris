"""Opt-in Windows desktop updates. Only signed stable installers can run."""
import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.parse import urlsplit

from vulcaris import __version__
from vulcaris.airlock import AIRLOCK
from vulcaris.storage import vulcaris_home

PUBLIC = "BgIAAACkAABSU0ExAAwAAAEAAQD544PKPb3BNbV8/FgmM7DV9RFOlvciB1Dm52LFjExCJegcY0UMOqrNDa8BQ/6h0ov/moa8zm0yzZcVw4mCAecNs4V+DCXAsSw/QETt+ZcF4lPOllFx4TKFzqYPeXBW6LHMig7fmRYorNKlgCk25/My+y1xhknzm3BLFfkSoVEgpoinky9n5UlhHOus7cIcnq9Q/4WGcXav/I8BWOHjPk6l2tf88pb5gmfR+vJM5OMcSqTu5AUrntFsTqT/bq9cnMzZuiU8stULlADMoH4SCIG/wyleVnn8xPvPFyejeNij+nYThU7y1tg7KPUcdX3kIDcnErF21/HV3zcgc3fPwnQUjsJnpIihrdEUy3jQw62ciXPFnpyxQCDvBILfOVxekz21dny5jtSLT8PVHbsrKa/6e+nD7mZMeDspdfDcpJhO0/SdWqL1QogeDIrh91AYbu8llnXboG4y2GgflAKl2V6GbhenK6cNwANGfdal8FWrff0YSADOnO9ZKnr17oK8Vto="
REPO = "bryanbans/Vulcaris"
LATEST = "https://api.github.com/repositories/1487263258/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases/latest"
SUMS = "windows-SHA256SUMS.txt"
# The installer ID, unattended switch and cached paths must survive upgrades.
REGISTRY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\BenchLM.Windows.x64_is1"


def verify(data, signature):
    """CryptoAPI PUBLICKEYBLOB, RSA-3072 PKCS#1 SHA-256. CAPI expects little endian."""
    if len(signature) != 384:
        raise ValueError("Invalid signature length")
    api = ctypes.WinDLL("advapi32")
    provider, key, digest = (ctypes.c_void_p() for _ in range(3))
    blob = base64.b64decode(PUBLIC)
    try:
        if not (api.CryptAcquireContextW(ctypes.byref(provider), None, None, 24, 0xf0000000)
                and api.CryptImportKey(provider, blob, len(blob), None, 0, ctypes.byref(key))
                and api.CryptCreateHash(provider, 0x800c, None, 0, ctypes.byref(digest))
                and api.CryptHashData(digest, data, len(data), 0)
                and api.CryptVerifySignatureW(digest, signature[::-1], len(signature), key, None, 0)):
            raise ValueError("Invalid update signature")
    finally:
        if digest.value:
            api.CryptDestroyHash(digest)
        if key.value:
            api.CryptDestroyKey(key)
        if provider.value:
            api.CryptReleaseContext(provider, 0)


def installed():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY) as entry:
            root = Path(winreg.QueryValueEx(entry, "InstallLocation")[0])
            version = winreg.QueryValueEx(entry, "DisplayVersion")[0]
        return version == __version__ and Path(sys.executable) == root / "versions" / version / "Vulcaris.exe"
    except OSError:
        return False


def candidate(info):
    tag = info.get("tag_name")
    if (info.get("draft") is not False or info.get("prerelease") is not False
            or not isinstance(tag, str) or not re.fullmatch(r"v(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}", tag, re.ASCII)):
        raise ValueError("Expected a stable version")
    if tuple(map(int, tag[1:].split("."))) > tuple(map(int, __version__.split("."))):
        return tag


class SignatureError(ValueError):
    pass


class MissingInstaller(ValueError):
    pass


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        rename = (req.full_url == f"https://api.github.com/repos/{REPO}/releases/latest"
                  and code in (301, 308) and newurl == LATEST)
        asset = (urlsplit(req.full_url).netloc == "github.com" and target.scheme == "https"
                 and target.netloc == "release-assets.githubusercontent.com")
        if AIRLOCK.locked or not (rename or asset):
            raise ValueError("Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit, output=None):
    if AIRLOCK.locked:
        raise ValueError("Offline")
    data = bytearray()
    with build_opener(Redirect).open(url, timeout=25) as response:
        while block := response.read(256 * 1024):
            limit -= len(block)
            if AIRLOCK.locked or limit < 0:
                raise ValueError("Download interrupted")
            if output is None:
                data.extend(block)
            else:
                output.write(block)
    return bytes(data)


def validate(folder, tag, sums, signature):
    try:
        verify(sums, signature)
    except ValueError as exc:
        raise SignatureError("Invalid update signature") from exc
    name = f"Vulcaris-{tag[1:]}-windows-x64-setup.exe"
    matches = [line[:64] for line in sums.decode("ascii").splitlines()
               if re.fullmatch("[a-f0-9]{64}  " + re.escape(name), line)]
    if len(matches) != 1:
        raise MissingInstaller("Missing signed installer checksum")
    return folder / name, matches[0]


def check_file(path, expected):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError("Installer changed")


class Updates:
    def __init__(self):
        self.lock = threading.Lock()
        self.auto = False
        self.busy = False
        self.pending = None
        self.cancelled = False
        self.blocked = None
        self.message = "Check GitHub for a newer release."

    def start(self):
        if not installed():
            return
        home = vulcaris_home()
        self.auto = (home / "automatic-updates").is_file()
        record = home / "last-update.txt"
        if record.is_file():
            try:
                tag, digest = record.read_text("ascii").split()
                if not re.fullmatch(r"v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", tag):
                    raise ValueError("Invalid update record")
                path = home / "updates" / f"Vulcaris-{tag[1:]}-windows-x64-setup.exe"
                if not path.exists():
                    path = home / "updates" / f"BenchLM-{tag[1:]}-windows-x64-setup.exe"
                if path.is_file() and not path.is_symlink():
                    check_file(path, digest)
                    path.unlink()
                if candidate(dict(tag_name=tag, draft=False, prerelease=False)):
                    self.blocked = tag
                    self.message = "The update did not finish. Your previous version is active. Check again to retry."
                else:
                    # update_trial.confirm() removes the record once the window has loaded.
                    self.message = f"Updated to v{__version__}."
            except (OSError, ValueError):
                self.message = "Could not verify the update cache. Check again to retry."
                return
        if self.auto and not AIRLOCK.locked:
            self.request("startup")

    def request(self, action):
        if not installed():
            return {"available": False}
        with self.lock:
            if action in ("enable", "disable"):
                flag = vulcaris_home() / "automatic-updates"
                if action == "disable":
                    flag.unlink(missing_ok=True)
                    self.auto = False
                    action = "cancel"
                elif not AIRLOCK.locked:
                    flag.touch(exist_ok=True)
                    self.auto = True
                    action = "check"
            if action == "cancel":
                self.cancelled = True
                if self.pending:
                    path, expected, tag = self.pending
                    if path.is_file():
                        try:
                            check_file(path, expected)
                            path.unlink()
                        except (ValueError, OSError):
                            pass
                self.pending = None
                self.message = "Update canceled."
            if action in ("startup", "check") and not self.busy and not self.pending and not AIRLOCK.locked:
                self.cancelled = False
                if action == "check":
                    self.blocked = None
                self.busy = True
                self.message = "Checking GitHub…"
                threading.Thread(target=self._check, daemon=True).start()
            return dict(available=True, version=__version__, auto=self.auto, busy=self.busy,
                        pending=bool(self.pending), message=self.message)

    def _check(self):
        try:
            info = json.loads(fetch(LATEST, 1024*1024))
            tag = candidate(info)
            if self.blocked and (not tag or self.blocked == tag):
                self.message = "Update paused. Your previous version is active. Check again to retry."
                return
            if not tag:
                self.message = "You have the latest stable version."
                return
            # Resolve renamed repositories from the fixed repository ID, keeping the publisher fixed.
            page = info.get("html_url", f"https://github.com/{REPO}/releases/tag/{tag}")
            if not re.fullmatch(r"https://github[.]com/bryanbans/[A-Za-z0-9_-][A-Za-z0-9_.-]*/releases/tag/" +
                                re.escape(tag), page):
                raise MissingInstaller("Unexpected release page")
            base = page.rsplit("/tag/", 1)[0] + f"/download/{tag}/"
            sums = fetch(base + SUMS, 4096)
            signature = fetch(base + SUMS + ".sig", 384)
            folder = vulcaris_home() / "updates"
            folder.mkdir(exist_ok=True)
            path, expected = validate(folder, tag, sums, signature)
            self.message = f"Downloading {tag}…"
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                staged = Path(tmp) / path.name
                with staged.open("xb") as stream:
                    fetch(base + path.name, 256*1024*1024, stream)
                check_file(staged, expected)
                with self.lock:
                    if self.cancelled or AIRLOCK.locked:
                        self.message = "Update canceled."
                        return
                    if path.exists():
                        check_file(path, expected)
                    else:
                        staged.rename(path)
                    self.pending = (path, expected, tag)
                    self.message = f"{tag} verified. Close Vulcaris to install. Open it again from Start."
        except SignatureError:
            self.message = "Could not verify the update signature. Your current version stays in place."
        except (HTTPError, MissingInstaller) as exc:
            if isinstance(exc, MissingInstaller) or exc.code in (404, 410):
                self.message = f"Could not find a compatible installer. Check the latest release at {RELEASES}"
            else:
                self.message = f"GitHub returned HTTP {exc.code}. Try again later."
        except (URLError, TimeoutError, ConnectionError):
            self.message = "Could not reach GitHub. Check your connection and try again."
        except Exception:
            self.message = ("Update stopped by Offline Lock." if AIRLOCK.locked else
                            "Could not verify the update. Your current version stays in place.")
        finally:
            self.busy = False

    def finish(self):
        if self.pending and installed() and not AIRLOCK.locked:
            path, expected, tag = self.pending
            check_file(path, expected)
            (vulcaris_home() / "last-update.txt").write_text(f"{tag} {expected}", encoding="ascii")
            subprocess.Popen([str(path), "/VULCARISAUTO=yes", "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                             cwd=path.parent, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


updates = Updates()
