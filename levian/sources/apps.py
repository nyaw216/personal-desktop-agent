"""App dan game yang benar-benar terpasang. UI dan AI hanya menyebut id; lokasi exe selalu diambil dari sini."""

from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass
from pathlib import Path

from levian.contracts import Entry

_SKIP = re.compile(r"uninstall|\bhelp\b|readme|documentation|release notes|support center|website|\bmanual\b|copot", re.IGNORECASE)
_SHARED = tuple(os.path.normcase(p) for p in (r"C:\Windows",))
# Nama panggilan umum. Kunci: potongan nama resmi, huruf kecil.
_NICK = {
    "google chrome": ("chrome", "crome", "browser"), "microsoft edge": ("edge",), "visual studio code": ("vscode", "vs code", "code"),
    "antigravity ide": ("antigravity ide",), "antigravity": ("anti gravity",), "discord": ("dc", "disc"), "spotify": ("spoti", "musik", "lagu"),
    "whatsapp": ("wa",), "powerpoint": ("ppt",), "zoom workplace": ("zoom",), "docker desktop": ("docker",), "calculator": ("kalkulator",),
    "file explorer": ("explorer",), "diskpulse": ("disk pulse",), "framecraft": ("frame craft",), "microsoft teams": ("teams",),
    "obs studio": ("obs",), "vlc media player": ("vlc",),
}


@dataclass(frozen=True)
class App:
    id: str
    """AppUserModelID, dipakai Windows untuk membuka app dari Start."""
    name: str
    exe: str = ""
    folder: str = ""

    def owns(self, exe: str) -> bool:
        """`exe` sudah huruf kecil. App dengan folder sendiri memiliki semua proses di dalamnya."""
        if self.folder and not self.folder.startswith(_SHARED):
            return exe.startswith(self.folder + os.sep)
        return bool(self.exe) and exe == self.exe


def installed() -> dict[str, App]:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        found: dict[str, App] = {}
        for item in win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder").Items():
            name, key = item.Name, item.Path
            target = item.ExtendedProperty("System.Link.TargetParsingPath") or ""
            package = item.ExtendedProperty("System.AppUserModel.PackageInstallPath") or ""
            if _SKIP.search(name) or "://" in key or (not package and not target.lower().endswith(".exe")):
                continue
            folder = package or os.path.dirname(target)
            if not package and os.path.basename(folder).lower() in ("bin", "application"):
                folder = folder if len(Path(folder).parts) < 5 else os.path.dirname(folder)
            found[key] = App(key, name, os.path.normcase(target), os.path.normcase(folder).rstrip("\\"))
        return found
    finally:
        pythoncom.CoUninitialize()


def entries(apps: dict[str, App], extra: dict[str, list[str]]) -> list[Entry]:
    personal = {k.lower(): tuple(v) for k, v in extra.items() if isinstance(v, list)}
    return [Entry(a.id, a.name, (*_NICK.get(a.name.lower(), ()), *personal.get(a.name.lower(), ()))) for a in apps.values()]


def games() -> dict[str, App]:
    """Game Steam yang selesai terpasang. id: appid."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        listing = (steam / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}
    found = {}
    for library in {Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', listing)}:
        for manifest in (library / "steamapps").glob("appmanifest_*.acf"):
            info = dict(re.findall(r'"(appid|name|StateFlags|installdir)"\s+"([^"]*)"', manifest.read_text(encoding="utf-8", errors="ignore")))
            if info.get("appid", "").isdigit() and int(info.get("StateFlags", 0)) & 4 and info["appid"] not in ("228980", "431960"):
                folder = library / "steamapps/common" / info.get("installdir", "")
                found[info["appid"]] = App(info["appid"], info["name"], "", os.path.normcase(str(folder)))
    return found


def game_entries(found: dict[str, App]) -> list[Entry]:
    result = []
    for game in found.values():
        plain = re.sub(r"[^\w ]+", " ", game.name.lower())
        words = plain.split()
        short = {"".join(w[0] for w in words[:-1]) + words[-1], words[-1], plain.strip()} if len(words) > 2 else {plain.strip()}
        if plain.startswith("monster hunter"):
            short |= {"mh " + words[-1], "monhun " + words[-1]}
        result.append(Entry(game.id, game.name, tuple(sorted(short))))
    return result
