"""App dan game yang benar-benar terpasang. UI dan AI hanya menyebut id; lokasi exe selalu diambil dari sini."""

from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass, replace
from pathlib import Path

from levian.contracts import Entry

_SKIP = re.compile(r"uninstall|\bhelp\b|readme|documentation|release notes|support center|website|\bmanual\b|copot", re.IGNORECASE)
_SHARED = tuple(os.path.normcase(p) for p in (r"C:\Windows",))
# Nama panggilan umum. Kunci: potongan nama resmi, huruf kecil.
_NICK = {
    "google chrome": ("chrome", "crome"), "microsoft edge": ("edge",), "visual studio code": ("vscode", "vs code", "code"),
    "antigravity ide": ("antigravity ide",), "antigravity": ("anti gravity",), "discord": ("dc", "disc"), "spotify": ("spoti", "musik", "lagu"),
    "whatsapp": ("wa",), "powerpoint": ("ppt",), "zoom workplace": ("zoom",), "docker desktop": ("docker",), "calculator": ("kalkulator",),
    "file explorer": ("explorer", "windows explorer", "jendela folder"), "microsoft teams": ("teams",),
    "obs studio": ("obs",), "vlc media player": ("vlc",), "telegram desktop": ("tele",), "opera gx browser": ("opera",), "google drive": ("gdrive",),
    "command prompt": ("cmd",), "windows powershell": ("powershell",), "task manager": ("taskmgr",), "microsoft powertoys": ("powertoys",),
}

_MAKER = re.compile(r"^(?:adobe|microsoft|google|autodesk|jetbrains|mozilla|apache|corel|oracle|cisco|wondershare|blackmagic design|ibm)\s+(?=\S)", re.I)
_LETTERS = re.compile(r"(?!PDF\b)([A-Z]{3,6})\s+\S")
_EDITION = re.compile(r"\(.*?\)|\b(?:v?\d+(?:\.\d+)+|20\d\d|x64|x86|64-bit|32-bit|(?:community|professional|enterprise|ultimate|free|home|student)(?: edition)?)\b", re.I)

EXPLORER = "Microsoft.Windows.Explorer"
_SETTINGS = {
    "quiethours": ("Setelan Jangan Ganggu", ("mode jangan ganggu", "do not disturb", "dnd", "focus assist")), "notifications": ("Setelan Notifikasi", ("pengaturan notifikasi",)),
    "network-wifi": ("Setelan Wi-Fi", ("setelan wifi", "pengaturan wifi", "setting wifi")), "bluetooth": ("Setelan Bluetooth", ("pengaturan bluetooth", "setting bluetooth")),
    "display": ("Setelan Layar", ("kecerahan layar", "brightness", "resolusi layar")), "sound": ("Setelan Suara", ("pengaturan suara", "setting audio")),
    "powersleep": ("Setelan Daya", ("pengaturan baterai", "setting baterai")), "appsfeatures": ("Daftar App Terpasang", ("uninstall app", "copot app")),
    "windowsupdate": ("Windows Update", ("update windows",)),
    "storagesense": ("Setelan Penyimpanan", ("storage", "penyimpanan", "disk")), "printers": ("Setelan Printer", ("printer",)), "mousetouchpad": ("Setelan Touchpad", ("touchpad",)),
    "mousepointer": ("Setelan Mouse", ("mouse", "kursor")), "typing": ("Setelan Keyboard", ("keyboard",)), "nightlight": ("Setelan Cahaya Malam", ("night light", "cahaya malam", "mode malam")),
    "personalization-background": ("Setelan Wallpaper", ("wallpaper", "latar belakang")), "colors": ("Setelan Warna", ("dark mode", "mode gelap", "tema")), "taskbar": ("Setelan Taskbar", ("taskbar",)),
    "defaultapps": ("Setelan App Bawaan", ("default app", "app bawaan")), "startupapps": ("Setelan App Startup", ("startup", "app startup")), "dateandtime": ("Setelan Tanggal dan Jam", ("jam", "tanggal", "waktu")),
    "regionlanguage": ("Setelan Bahasa", ("bahasa",)), "network-vpn": ("Setelan VPN", ("vpn",)), "network-mobilehotspot": ("Setelan Hotspot", ("hotspot",)), "network-airplanemode": ("Setelan Mode Pesawat", ("mode pesawat",)),
    "privacy-microphone": ("Setelan Izin Mikrofon", ("mikrofon", "mic")), "privacy-webcam": ("Setelan Izin Kamera", ("kamera", "webcam")), "about": ("Setelan Tentang Laptop", ("spesifikasi", "about")),
}
_BY_TOPIC = frozenset(list(_SETTINGS)[list(_SETTINGS).index("storagesense"):])
"""Sebutannya kata sehari-hari ("jam", "mouse"), jadi hanya dikenali bila didahului "setelan" atau "pengaturan"."""
"""Halaman Setelan Windows. Levian tidak mengubah isinya, hanya membukakan halamannya."""


@dataclass(frozen=True)
class App:
    id: str
    """AppUserModelID, dipakai Windows untuk membuka app dari Start."""
    name: str
    exe: str = ""
    folder: str = ""
    others: frozenset[str] = frozenset()
    """Exe milik app lain di folder yang sama: Word dan Excel tinggal serumah, tetapi "tutup Word" tidak boleh menutup Excel."""

    def owns(self, exe: str) -> bool:
        """`exe` sudah huruf kecil. App dengan folder sendiri memiliki semua proses di dalamnya, kecuali yang jelas milik app lain."""
        if exe in self.others:
            return False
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
        return apart(found | windows_pages())
    finally:
        pythoncom.CoUninitialize()


def windows_pages() -> dict[str, App]:
    pages = {f"ms-settings:{page}": App(f"ms-settings:{page}", name) for page, (name, _) in _SETTINGS.items()}
    return {EXPLORER: App(EXPLORER, "File Explorer", r"c:\windows\explorer.exe"), **pages}


def apart(apps: dict[str, App]) -> dict[str, App]:
    exes = {a.exe for a in apps.values() if a.exe}
    return {k: replace(a, others=frozenset(e for e in exes if e != a.exe and e.startswith(a.folder + os.sep))) if a.folder and a.exe else a for k, a in apps.items()}


def entries(apps: dict[str, App], extra: dict[str, list[str]]) -> list[Entry]:
    personal = {k.lower(): tuple(v) for k, v in extra.items() if isinstance(v, list)}
    pages = {name.lower(): tuple(f"{said} {n}" for n in nick for said in ("setelan", "pengaturan", "setting", "settings")) if page in _BY_TOPIC else nick for page, (name, nick) in _SETTINGS.items()}
    return [Entry(a.id, a.name, tuple(dict.fromkeys((*_NICK.get(a.name.lower(), ()), *pages.get(a.name.lower(), ()), *personal.get(a.name.lower(), ()), *_shorter(a.name))))) for a in apps.values()]


def _shorter(name: str) -> list[str]:
    """Sebutan sehari-hari: tanpa nama pembuat dan versinya ("Adobe Photoshop 2025" → "photoshop"), dan nama yang tersambung dipisah ("PowerToys" → "power toys")."""
    plain = _EDITION.sub(" ", name)
    bare = " ".join(_MAKER.sub("", " ".join(plain.split())).split()).strip(" -.")
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    letters = m[1] if (m := _LETTERS.match(bare)) else ""  # "IBM SPSS Statistics" disebut "spss"
    return [s.lower() for s in (bare, split, letters) if s.lower() != name.lower() and len(s) > 2 and not s.isdigit()]


def default_browser(apps: dict[str, App]) -> App | None:
    """Browser bawaan Windows milik user."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as key:
            kind = winreg.QueryValueEx(key, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{kind}\shell\open\command") as key:
            command = winreg.QueryValueEx(key, "")[0]
    except OSError:
        return None
    exe = os.path.normcase(command.split('"')[1] if command.startswith('"') else command.split(" ")[0])
    return next((a for a in apps.values() if a.exe == exe), None)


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
