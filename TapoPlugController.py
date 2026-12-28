import os

# Reduce noisy GLib/libsecret diagnostic assertions on Linux before loading GI/keyring/pystray
os.environ.setdefault("G_ENABLE_DIAGNOSTIC", "0")

try:
    import gi

    gi.require_version("GLib", "2.0")
    from gi.repository import GLib

    def _glib_log_handler(
        log_domain: str | None,
        log_level: GLib.LogLevelFlags,
        message: str,
        _user_data: object,
    ) -> None:
        if "g_object_unref: assertion 'G_IS_OBJECT (object)' failed" in message:
            return
        GLib.log_default_handler(log_domain, log_level, message, None)

    GLib.log_set_default_handler(_glib_log_handler, None)
except Exception:
    pass

import asyncio
import base64
import io
import json
import re
import socket
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import keyring
from keyring.errors import KeyringError
from PIL import Image, ImageDraw, ImageFilter
from plugp100.common.credentials import AuthCredential
from plugp100.devices.factory import DeviceConnectConfiguration, connect
from plugp100.devices.plug import TapoPlug
import pystray

try:
    from plugp100.components.energy_component import EnergyComponent
except Exception:
    EnergyComponent = None  # type: ignore[assignment,misc]

try:
    from plugp100.discovery.tapo_discovery import TapoDiscovery
except Exception:
    try:
        from plugp100 import TapoDiscovery  # type: ignore[no-redef]
    except Exception:
        TapoDiscovery = None  # type: ignore[assignment,misc]

CONFIG_PATH = Path.home() / ".config" / "tapo-plug-gui" / "config.json"
KEYRING_SERVICE = "tapo-plug-gui"
POLL_INTERVAL_SECONDS = 60
POWER_CYCLE_DELAY_SECONDS = 15
ALL_PLUGS_MIN_VISIBLE_ROWS = 4
ALL_PLUGS_ROW_HEIGHT = 28

# Folder tab geometry (uniform width & height whether selected or unselected)
FOLDER_TAB_WIDTH = 136
FOLDER_TAB_HEIGHT = 34

# Dark theme palette
BG_DARK = "#12151a"
SURFACE_DARK = "#1b2028"
ROW_ALT_DARK = "#212731"
INPUT_BG = "#232934"
BORDER_DARK = "#323a48"
FOLDER_BORDER = "#434d61"
FOLDER_INACTIVE_BG = "#161a21"
TEXT_PRIMARY = "#e6edf3"
TEXT_MUTED = "#9aa5b4"
ACCENT_BLUE = "#2f81f7"
ACCENT_BLUE_HOVER = "#1f6feb"
TAPO_BLUE = "#00a8e8"
TAPO_BLUE_DARK = "#0077a8"
SOCKET_WELL_BG = "#ffffff"
SOCKET_SLOT_BG = "#0b2533"

# Power state colors
COLOR_ON = "#2ea043"       # Green
COLOR_OFF = "#f85149"      # Red
COLOR_UNKNOWN = "#6e7681"  # Gray

# Verified IEEE OUI prefixes (6 uppercase hex digits) for TP-Link Systems Inc. / TP-Link Technologies
TPLINK_MAC_OUIS: frozenset[str] = frozenset(
    {
        "000AEB", "001478", "0019E0", "001D0F", "002127", "0023CD", "002586", "002719",
        "003192", "005F67", "040F66", "04C845", "04F9F8", "081F71", "085700", "0C4B54",
        "0C722C", "0C8063", "0C8268", "0CEF15", "1027F5", "105A95", "10FEED", "147590",
        "148692", "14CC20", "14CF92", "14D864", "14E6E4", "14EBB6", "186945", "18A6F7",
        "18D6C7", "18F22C", "1C3BF3", "1C4419", "1C61B4", "1CFA68", "1CF3A3", "202351",
        "203626", "206BE7", "20DCE6", "20E15D", "242FD0", "245A5F", "246968", "282CB2",
        "2887BA", "289104", "28EE52", "2C79BE", "306893", "30B49E", "30B5C2", "30DE4B",
        "30FC68", "3460F9", "349672", "34B126", "34BCC3", "34E894", "34F716", "388345",
        "3C06A7", "3C46D8", "3C52A1", "3C64CF", "3C6A48", "3C6AD2", "3C7895", "3C846A",
        "40169F", "403F8C", "409595", "40AE30", "40C03A", "40ED00", "446690", "44B32D",
        "480EEC", "482254", "485F08", "487D2E", "48C381", "4C10D5", "503DD1", "503EAA",
        "5091E3", "50BD5F", "50C7BF", "50D4F7", "50FA84", "547595", "54A703", "54AF97",
        "54C80F", "54D299", "54E6FC", "54EB06", "58044F", "584120", "58D812", "5C628B",
        "5C63BF", "5C899A", "5CA64F", "5CA6E6", "5CE931", "60156F", "60292B", "6032B1",
        "603A7C", "6083E7", "60A3E3", "60A4B7", "60E327", "645601", "6466B3", "646E97",
        "647002", "687724", "687FF0", "68BAE6", "68DDB7", "68FF7B", "6C4CBC", "6C5AB0",
        "6CB158", "6CE873", "704F57", "7405A5", "743989", "74DA88", "74EA3A", "74FECE",
        "782051", "7844FD", "78605B", "788CB5", "78A106", "78C05A", "7C8BCA", "7CB59B",
        "7CC2C6", "7CF17E", "803C04", "808917", "808F1D", "80AE54", "80EA07", "8416F9",
        "84B890", "84D81B", "882593", "889986", "8C210A", "8C86DD", "8C902D", "8CA6DF",
        "901F94", "909A4A", "90AE1B", "90F652", "940C6D", "94D9B3", "94EF50", "98038E",
        "98254A", "984827", "9897CC", "98BA5F", "98DAC4", "98DED0", "9C216A", "9C4782",
        "9C5322", "9CA2F4", "9CA615", "A0F3C1", "A41A3A", "A42BB0", "A8154D", "A82948",
        "A829DC", "A842A1", "A8574E", "A86E84", "AC15A2", "AC84C6", "ACA7F1", "B01921",
        "B0487A", "B04E26", "B09575", "B0958E", "B0A7B9", "B0BE76", "B0D4E6", "B45BD1",
        "B4B024", "B4C0C3", "B8F883", "B8FBB3", "BC071D", "BC4699", "BCD177", "BCD849",
        "C006C3", "C025E9", "C03A55", "C04A00", "C06118", "C076B3", "C0C9E3", "C0E42D",
        "C46E1F", "C47154", "C4E984", "CC08FB", "CC32E5", "CC3429", "CC68B6", "CCBABD",
        "D02791", "D03745", "D05D01", "D076E7", "D0C7C0", "D4016D", "D46E0E", "D4D6DF",
        "D807B6", "D80D17", "D8150D", "D84489", "D84732", "D85D4C", "D8F12E", "DC0077",
        "DC6279", "DCFE18", "E005C5", "E0280A", "E0D362", "E443CF", "E4C32A", "E4D332",
        "E4FAC4", "E848B8", "E894F6", "E8DE27", "EC086B", "EC172F", "EC26CA", "EC6073",
        "EC750C", "EC888F", "ECB931", "F0090D", "F0A731", "F0F336", "F42A7D", "F42ADC",
        "F46D2F", "F483CD", "F4848D", "F4EC38", "F4F26D", "F4F50B", "F81A67", "F86FB0",
        "F88C21", "F8C903", "F8CE21", "F8D111", "FCD733",
    }
)


def _normalize_mac(raw: str | None) -> str:
    """Format a MAC address as AA:BB:CC:DD:EE:FF if valid, else return trimmed string."""
    if not raw or not isinstance(raw, str):
        return ""
    trimmed = raw.strip()
    if trimmed in {"00:00:00:00:00:00", "00-00-00-00-00-00", "<incomplete>"}:
        return ""
    hex_only = re.sub(r"[^0-9A-Fa-f]", "", trimmed).upper()
    if len(hex_only) == 12:
        return ":".join(hex_only[i : i + 2] for i in range(0, 12, 2))
    return trimmed


def _is_tplink_mac(mac: str | None) -> bool:
    """Return True if the MAC address matches a known TP-Link OUI prefix."""
    if not mac:
        return False
    hex_only = re.sub(r"[^0-9A-Fa-f]", "", mac).upper()
    if len(hex_only) < 6:
        return False
    return hex_only[:6] in TPLINK_MAC_OUIS


def _lookup_arp_mac_map() -> dict[str, str]:
    """Read local IPv4 -> MAC mappings from the OS ARP table."""
    mac_by_ip: dict[str, str] = {}
    proc_arp = Path("/proc/net/arp")
    if proc_arp.exists():
        try:
            lines = proc_arp.read_text(encoding="utf-8", errors="ignore").splitlines()[1:]
            for line in lines:
                parts = line.split()
                if len(parts) >= 4:
                    ip = parts[0].strip()
                    mac = _normalize_mac(parts[3])
                    if ip and mac:
                        mac_by_ip[ip] = mac
            if mac_by_ip:
                return mac_by_ip
        except Exception:
            pass

    try:
        output = subprocess.check_output(
            ["arp", "-a"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        for line in output.splitlines():
            ip_match = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", line)
            mac_match = re.search(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b", line)
            if ip_match and mac_match:
                mac = _normalize_mac(mac_match.group(0))
                if mac:
                    mac_by_ip[ip_match.group(0)] = mac
    except Exception:
        pass

    return mac_by_ip


def _as_float(val: object) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val.strip())
        except ValueError:
            return None
    return None


def _extract_energy_metrics(device: TapoPlug) -> dict[str, float | None]:
    """Best-effort extraction of power (W) and energy (kWh) for Tapo energy-monitoring plugs."""
    power_mw: float | None = None
    today_wh: float | None = None
    month_wh: float | None = None

    if EnergyComponent is not None and hasattr(device, "get_component"):
        try:
            energy = device.get_component(EnergyComponent)
            if energy is not None:
                power_info = getattr(energy, "power_info", None)
                if power_info is not None:
                    power_mw = _as_float(getattr(power_info, "current_power", None))
                energy_info = getattr(energy, "energy_info", None)
                if energy_info is not None:
                    today_wh = _as_float(getattr(energy_info, "today_energy", None))
                    month_wh = _as_float(getattr(energy_info, "month_energy", None))
        except Exception:
            pass

    raw = getattr(device, "raw_state", None) or {}
    if isinstance(raw, dict):
        if power_mw is None:
            power_mw = _as_float(raw.get("current_power"))
        if today_wh is None:
            today_wh = _as_float(raw.get("today_energy"))
        if month_wh is None:
            month_wh = _as_float(raw.get("month_energy"))

    return {
        "power_w": (power_mw / 1000.0) if power_mw is not None else None,
        "today_kwh": (today_wh / 1000.0) if today_wh is not None else None,
        "month_kwh": (month_wh / 1000.0) if month_wh is not None else None,
    }


def _format_power_w(power_w: float | None) -> str:
    if power_w is None:
        return "N/A"
    if power_w >= 100:
        return f"{power_w:.0f} W"
    return f"{power_w:.1f} W"


def _format_energy_kwh(energy_kwh: float | None) -> str:
    if energy_kwh is None:
        return "N/A"
    return f"{energy_kwh:.2f} kWh"


def pil_image_to_tk_photo(img: Image.Image) -> tk.PhotoImage:
    """Convert a PIL image to tk.PhotoImage via PNG bytes without requiring PIL.ImageTk."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return tk.PhotoImage(data=encoded)


def make_folder_tab_photo(
    width: int,
    height: int,
    selected: bool,
    bg_bar_hex: str = BG_DARK,
    active_fill_hex: str = SURFACE_DARK,
    inactive_fill_hex: str = FOLDER_INACTIVE_BG,
    border_hex: str = FOLDER_BORDER,
    accent_hex: str = TAPO_BLUE,
) -> tk.PhotoImage:
    """Render an anti-aliased folder tab silhouette with uniform dimensions."""
    scale = 4
    w, h = width * scale, height * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    shoulder_dx = w * 0.115
    top_y = h * 0.10
    bot_y = h * 0.99
    top_l = shoulder_dx + w * 0.03
    top_r = w - shoulder_dx - w * 0.03

    poly = [
        (w * 0.02, bot_y),
        (top_l, top_y),
        (top_r, top_y),
        (w * 0.98, bot_y),
    ]

    fill_hex = active_fill_hex if selected else inactive_fill_hex
    fc = fill_hex.lstrip("#")
    fill_rgba = (int(fc[0:2], 16), int(fc[2:4], 16), int(fc[4:6], 16), 255)

    bc = border_hex.lstrip("#")
    border_rgba = (int(bc[0:2], 16), int(bc[2:4], 16), int(bc[4:6], 16), 255)

    draw.polygon(poly, fill=fill_rgba)

    stroke_w = max(2, round(h * 0.055))
    draw.line([poly[0], poly[1], poly[2], poly[3]], fill=border_rgba, width=stroke_w)

    if selected:
        ac = accent_hex.lstrip("#")
        accent_rgba = (int(ac[0:2], 16), int(ac[2:4], 16), int(ac[4:6], 16), 255)
        draw.line(
            [(top_l + w * 0.04, top_y + stroke_w * 0.9), (top_r - w * 0.04, top_y + stroke_w * 0.9)],
            fill=accent_rgba,
            width=max(3, round(h * 0.075)),
        )

    aa = img.resize((width, height), resample=Image.Resampling.LANCZOS)

    bgc = bg_bar_hex.lstrip("#")
    bg_rgba = (int(bgc[0:2], 16), int(bgc[2:4], 16), int(bgc[4:6], 16), 255)
    out = Image.alpha_composite(Image.new("RGBA", (width, height), bg_rgba), aa).convert("RGB")
    return pil_image_to_tk_photo(out)


def make_beveled_status_photo(color_hex: str, size: int, bg_hex: str) -> tk.PhotoImage:
    """Render an anti-aliased, slightly beveled status circle as a tk.PhotoImage."""
    scale = 4
    s = float(size * scale)
    supersampled = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(supersampled)

    c = color_hex.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)

    hi_r, hi_g, hi_b = min(255, r + 65), min(255, g + 65), min(255, b + 65)
    lo_r, lo_g, lo_b = max(0, r - 60), max(0, g - 60), max(0, b - 60)

    pad = s * 0.08
    draw.ellipse((pad, pad, s - pad, s - pad), fill=(r, g, b, 255))

    rim_pad = pad + s * 0.03
    rim_w = max(2, round(s * 0.045))
    draw.ellipse(
        (rim_pad, rim_pad - s * 0.02, s - rim_pad, s - rim_pad - s * 0.02),
        outline=(hi_r, hi_g, hi_b, 190),
        width=rim_w,
    )
    draw.ellipse(
        (rim_pad, rim_pad + s * 0.02, s - rim_pad, s - rim_pad + s * 0.02),
        outline=(lo_r, lo_g, lo_b, 200),
        width=rim_w,
    )

    sheen_layer = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    ImageDraw.Draw(sheen_layer).ellipse(
        (s * 0.22, s * 0.16, s * 0.58, s * 0.44),
        fill=(255, 255, 255, 70),
    )
    sheen_layer = sheen_layer.filter(ImageFilter.GaussianBlur(radius=s * 0.04))
    supersampled = Image.alpha_composite(supersampled, sheen_layer)

    mask = Image.new("L", (size * scale, size * scale), 0)
    ImageDraw.Draw(mask).ellipse((pad, pad, s - pad, s - pad), fill=255)
    clipped = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    clipped.paste(supersampled, (0, 0), mask)

    aa_img = clipped.resize((size, size), resample=Image.Resampling.LANCZOS)

    bg_c = bg_hex.lstrip("#")
    bg_rgb = (int(bg_c[0:2], 16), int(bg_c[2:4], 16), int(bg_c[4:6], 16), 255)
    bg_img = Image.new("RGBA", (size, size), bg_rgb)
    final_img = Image.alpha_composite(bg_img, aa_img).convert("RGB")
    return pil_image_to_tk_photo(final_img)


def make_tapo_window_icon_image(size: int = 64) -> Image.Image:
    """Generate a crisp Tapo socket icon using 4x supersampling + LANCZOS downsampling."""
    scale = 4
    s = float(size * scale)
    img = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = s * 0.04
    outer_radius = s * 0.22
    outline_w = max(1, round(s * 0.024))
    draw.rounded_rectangle(
        (pad, pad, s - pad, s - pad),
        radius=outer_radius,
        fill=TAPO_BLUE,
        outline=TAPO_BLUE_DARK,
        width=outline_w,
    )

    cx = s / 2.0

    if size <= 24:
        well_l, well_r = s * 0.20, s * 0.80
        well_t, well_b = s * 0.20, s * 0.80
        draw.rounded_rectangle(
            (well_l, well_t, well_r, well_b),
            radius=s * 0.16,
            fill=SOCKET_WELL_BG,
        )

        slot_w = s * 0.115
        slot_h = s * 0.24
        slot_t = s * 0.28
        for sx in (s * 0.34, s * 0.66):
            draw.rounded_rectangle(
                (sx - slot_w / 2.0, slot_t, sx + slot_w / 2.0, slot_t + slot_h),
                radius=slot_w / 2.0,
                fill=SOCKET_SLOT_BG,
            )

        gr = s * 0.085
        gy = s * 0.66
        draw.ellipse((cx - gr, gy - gr, cx + gr, gy + gr), fill=SOCKET_SLOT_BG)
    else:
        screw_r = s * 0.032
        for sy in (s * 0.13, s * 0.87):
            draw.ellipse(
                (cx - screw_r, sy - screw_r, cx + screw_r, sy + screw_r),
                fill="#d9f4ff",
            )

        well_l, well_r = s * 0.23, s * 0.77
        well_t, well_b = s * 0.22, s * 0.78
        draw.rounded_rectangle(
            (well_l, well_t, well_r, well_b),
            radius=s * 0.16,
            fill=SOCKET_WELL_BG,
            outline=TAPO_BLUE_DARK,
            width=max(1, round(s * 0.024)),
        )

        slot_w = s * 0.08
        slot_h = s * 0.21
        slot_t = s * 0.30
        for sx in (s * 0.35, s * 0.65):
            draw.rounded_rectangle(
                (sx - slot_w / 2.0, slot_t, sx + slot_w / 2.0, slot_t + slot_h),
                radius=slot_w / 2.0,
                fill=SOCKET_SLOT_BG,
            )

        gr = s * 0.07
        gy = s * 0.63
        draw.ellipse((cx - gr, gy - gr, cx + gr, gy + gr), fill=SOCKET_SLOT_BG)

    return img.resize((size, size), resample=Image.Resampling.LANCZOS)


def make_tray_icon_image(is_on: bool | None) -> Image.Image:
    """Generate a 64x64 Tapo socket icon with a corner power-state dot for taskbar/tray."""
    img = make_tapo_window_icon_image(64)
    draw = ImageDraw.Draw(img)

    dot_color = state_to_color(is_on)
    draw.ellipse((38, 38, 62, 62), fill=BG_DARK)
    draw.ellipse((40, 40, 60, 60), fill=dot_color)
    return img


def state_to_color(is_on: bool | None) -> str:
    if is_on is True:
        return COLOR_ON
    if is_on is False:
        return COLOR_OFF
    return COLOR_UNKNOWN


def state_to_text(is_on: bool | None) -> str:
    if is_on is True:
        return "ON"
    if is_on is False:
        return "OFF"
    return "Unknown"


def _guess_local_subnet_prefixes() -> list[str]:
    """Best-effort detection of local IPv4 /24 prefixes (comma-ready)."""
    prefixes: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            parts = local_ip.split(".")
            if len(parts) == 4:
                prefixes.append(".".join(parts[:3]))
    except Exception:
        pass
    if not prefixes:
        prefixes.append("192.168.1")
    return prefixes


class TapoPlugApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Tapo Smart Plug Controller")
        self.root.geometry("510x640")
        self.root.minsize(495, 570)
        self.root.configure(bg=BG_DARK)

        self._window_icon_photos: list[tk.PhotoImage] = []
        self._status_circle_photo: tk.PhotoImage | None = None
        self._row_circle_photos: list[tk.PhotoImage] = []
        self._tab_photo_active: tk.PhotoImage | None = None
        self._tab_photo_inactive: tk.PhotoImage | None = None
        self._apply_window_icon()

        self._plugs: list[dict[str, object]] = []
        self._discovered_devices: list[dict[str, str]] = []
        self._active_tab: str = "Control"
        self._active_ip: str = ""
        self._is_on: bool | None = None
        self._power_w: float | None = None
        self._today_kwh: float | None = None
        self._month_kwh: float | None = None
        self._hide_tray_notice: bool = False
        self._close_dialog_open: bool = False
        self._busy = False
        self._polling_all = False
        self._toggling_all = False
        self._scanning = False
        self._poll_timer_id: str | None = None
        self._poll_seconds_remaining: int = POLL_INTERVAL_SECONDS
        self._tray_icon: pystray.Icon | None = None
        self._tray_lock = threading.Lock()

        self._loop = asyncio.new_event_loop()
        self._loop_thread = threading.Thread(target=self._run_loop, daemon=True)
        self._loop_thread.start()

        self._apply_dark_theme()
        self._build_ui()
        self._load_config_on_start()
        self._start_tray_icon()
        self._schedule_next_poll()

        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

    def _apply_window_icon(self) -> None:
        try:
            sizes = (16, 24, 32, 48, 64, 128)
            photos = [pil_image_to_tk_photo(make_tapo_window_icon_image(s)) for s in sizes]
            self._window_icon_photos = photos
            self.root.iconphoto(True, *photos)
        except Exception:
            pass

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _apply_dark_theme(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", background=BG_DARK, foreground=TEXT_PRIMARY, bordercolor=BORDER_DARK)
        style.configure("TFrame", background=BG_DARK)
        style.configure("FolderPage.TFrame", background=SURFACE_DARK)
        style.configure("TLabel", background=BG_DARK, foreground=TEXT_PRIMARY)
        style.configure("Page.TLabel", background=SURFACE_DARK, foreground=TEXT_PRIMARY)
        style.configure("PageMuted.TLabel", background=SURFACE_DARK, foreground=TEXT_MUTED)
        style.configure(
            "PageState.TLabel",
            background=SURFACE_DARK,
            foreground=TEXT_PRIMARY,
            font=("Sans", 11, "bold"),
        )
        style.configure("Muted.TLabel", background=BG_DARK, foreground=TEXT_MUTED)
        style.configure("Card.TLabel", background=SURFACE_DARK, foreground=TEXT_PRIMARY)
        style.configure(
            "CardMuted.TLabel", background=SURFACE_DARK, foreground=TEXT_MUTED, font=("Sans", 9)
        )
        style.configure(
            "State.TLabel", background=BG_DARK, foreground=TEXT_PRIMARY, font=("Sans", 11, "bold")
        )

        style.configure(
            "TLabelframe",
            background=SURFACE_DARK,
            foreground=TEXT_PRIMARY,
            bordercolor=BORDER_DARK,
            lightcolor=BORDER_DARK,
            darkcolor=BORDER_DARK,
        )
        style.configure(
            "TLabelframe.Label",
            background=SURFACE_DARK,
            foreground=TEXT_PRIMARY,
            font=("Sans", 10, "bold"),
        )

        style.configure(
            "TEntry",
            fieldbackground=INPUT_BG,
            background=INPUT_BG,
            foreground=TEXT_PRIMARY,
            insertcolor=TEXT_PRIMARY,
            bordercolor=BORDER_DARK,
            lightcolor=BORDER_DARK,
            darkcolor=BORDER_DARK,
        )
        style.map(
            "TEntry",
            fieldbackground=[("disabled", "#171b22"), ("readonly", INPUT_BG)],
            foreground=[("disabled", TEXT_MUTED)],
        )

        style.configure(
            "TCombobox",
            fieldbackground=INPUT_BG,
            background=SURFACE_DARK,
            foreground=TEXT_PRIMARY,
            arrowcolor=TEXT_PRIMARY,
            insertcolor=TEXT_PRIMARY,
            bordercolor=BORDER_DARK,
            lightcolor=BORDER_DARK,
            darkcolor=BORDER_DARK,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", INPUT_BG), ("disabled", "#171b22")],
            foreground=[("readonly", TEXT_PRIMARY), ("disabled", TEXT_MUTED)],
            background=[("active", INPUT_BG), ("disabled", SURFACE_DARK)],
        )

        style.configure(
            "TButton",
            background=ROW_ALT_DARK,
            foreground=TEXT_PRIMARY,
            bordercolor=BORDER_DARK,
            lightcolor=BORDER_DARK,
            darkcolor=BORDER_DARK,
            padding=(8, 5),
        )
        style.map(
            "TButton",
            background=[
                ("active", "#2c3442"),
                ("pressed", ACCENT_BLUE_HOVER),
                ("disabled", "#161920"),
            ],
            foreground=[("disabled", "#5c6675")],
        )

        style.configure(
            "Accent.TButton",
            background=ACCENT_BLUE,
            foreground="#ffffff",
            bordercolor=ACCENT_BLUE,
            lightcolor=ACCENT_BLUE,
            darkcolor=ACCENT_BLUE_HOVER,
            padding=(10, 5),
        )
        style.map(
            "Accent.TButton",
            background=[
                ("active", ACCENT_BLUE_HOVER),
                ("pressed", ACCENT_BLUE_HOVER),
                ("disabled", "#161920"),
            ],
            foreground=[("disabled", "#5c6675")],
        )

        style.configure(
            "TCheckbutton",
            background=BG_DARK,
            foreground=TEXT_MUTED,
            indicatorcolor=INPUT_BG,
            indicatorrelief="flat",
        )
        style.map(
            "TCheckbutton",
            background=[("active", BG_DARK)],
            foreground=[("active", TEXT_PRIMARY)],
            indicatorcolor=[("selected", ACCENT_BLUE), ("active", INPUT_BG)],
        )

        style.configure(
            "PageCheckbutton.TCheckbutton",
            background=SURFACE_DARK,
            foreground=TEXT_MUTED,
            indicatorcolor=INPUT_BG,
            indicatorrelief="flat",
        )
        style.map(
            "PageCheckbutton.TCheckbutton",
            background=[("active", SURFACE_DARK)],
            foreground=[("active", TEXT_PRIMARY)],
            indicatorcolor=[("selected", ACCENT_BLUE), ("active", INPUT_BG)],
        )

        style.configure(
            "Vertical.TScrollbar",
            background=SURFACE_DARK,
            troughcolor=BG_DARK,
            bordercolor=BORDER_DARK,
            arrowcolor=TEXT_MUTED,
        )

        self.root.option_add("*TCombobox*Listbox.background", INPUT_BG)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT_PRIMARY)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_BLUE)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    def _build_ui(self) -> None:
        outer = tk.Frame(self.root, bg=BG_DARK, padx=10, pady=8)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        tab_strip = tk.Frame(outer, bg=BG_DARK, height=FOLDER_TAB_HEIGHT)
        tab_strip.grid(row=0, column=0, sticky="ew")

        self._tab_photo_active = make_folder_tab_photo(
            FOLDER_TAB_WIDTH,
            FOLDER_TAB_HEIGHT,
            selected=True,
            bg_bar_hex=BG_DARK,
            active_fill_hex=SURFACE_DARK,
            inactive_fill_hex=FOLDER_INACTIVE_BG,
            border_hex=FOLDER_BORDER,
            accent_hex=TAPO_BLUE,
        )
        self._tab_photo_inactive = make_folder_tab_photo(
            FOLDER_TAB_WIDTH,
            FOLDER_TAB_HEIGHT,
            selected=False,
            bg_bar_hex=BG_DARK,
            active_fill_hex=SURFACE_DARK,
            inactive_fill_hex=FOLDER_INACTIVE_BG,
            border_hex=FOLDER_BORDER,
            accent_hex=TAPO_BLUE,
        )

        self._tab_buttons: dict[str, tk.Label] = {}
        for idx, tab_name in enumerate(("Control", "Search")):
            lbl = tk.Label(
                tab_strip,
                text=tab_name,
                image=self._tab_photo_active if tab_name == self._active_tab else self._tab_photo_inactive,
                compound="center",
                width=FOLDER_TAB_WIDTH,
                height=FOLDER_TAB_HEIGHT,
                bg=BG_DARK,
                fg=TEXT_PRIMARY if tab_name == self._active_tab else TEXT_MUTED,
                font=("Sans", 10, "bold"),
                bd=0,
                highlightthickness=0,
                cursor="hand2",
            )
            lbl.pack(side="left", padx=(0 if idx == 0 else 4, 0))
            lbl.bind("<Button-1>", lambda _e, name=tab_name: self._select_folder_tab(name))
            self._tab_buttons[tab_name] = lbl

        folder_body = tk.Frame(
            outer,
            bg=SURFACE_DARK,
            highlightbackground=FOLDER_BORDER,
            highlightcolor=FOLDER_BORDER,
            highlightthickness=1,
            bd=0,
        )
        folder_body.grid(row=1, column=0, sticky="nsew")
        folder_body.columnconfigure(0, weight=1)
        folder_body.rowconfigure(0, weight=1)

        self.control_page = ttk.Frame(folder_body, style="FolderPage.TFrame", padding=10)
        self.search_page = ttk.Frame(folder_body, style="FolderPage.TFrame", padding=12)

        self.control_page.grid(row=0, column=0, sticky="nsew")
        self.search_page.grid(row=0, column=0, sticky="nsew")

        self._build_control_page(self.control_page)
        self._build_search_page(self.search_page)
        self._select_folder_tab(self._active_tab)

    def _select_folder_tab(self, tab_name: str) -> None:
        self._active_tab = tab_name
        for name, lbl in self._tab_buttons.items():
            is_sel = name == tab_name
            lbl.configure(
                image=self._tab_photo_active if is_sel else self._tab_photo_inactive,
                fg=TEXT_PRIMARY if is_sel else TEXT_MUTED,
            )
        if tab_name == "Control":
            self.control_page.tkraise()
        else:
            self.search_page.tkraise()

    @staticmethod
    def _place_uniform_buttons(
        parent: tk.Frame,
        buttons: list[ttk.Button],
        *,
        pad_x: int = 4,
        btn_width: int = 16,
    ) -> None:
        """Lay out buttons in a single uniform grid row with equal widths and spacing."""
        count = len(buttons)
        for col in range(count):
            parent.columnconfigure(col, weight=1, uniform="btn_row")
        for col, btn in enumerate(buttons):
            btn.configure(width=btn_width)
            left_pad = 0 if col == 0 else pad_x
            right_pad = 0 if col == count - 1 else pad_x
            btn.grid(row=0, column=col, sticky="ew", padx=(left_pad, right_pad))

    def _build_control_page(self, frame: ttk.Frame) -> None:
        pad = {"padx": 8, "pady": 4}
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(11, weight=1)

        ttk.Label(frame, text="Tapo Plug (IP):", style="Page.TLabel").grid(
            row=0, column=0, sticky="w", **pad
        )
        self.ip_var = tk.StringVar()
        self.ip_combo = ttk.Combobox(frame, textvariable=self.ip_var, width=28)
        self.ip_combo.grid(row=0, column=1, sticky="ew", **pad)
        self.ip_combo.bind("<<ComboboxSelected>>", self._on_plug_selected)
        self.ip_combo.bind("<KeyRelease>", self._on_ip_typed)

        ttk.Label(frame, text="Plug Label (opt.):", style="Page.TLabel").grid(
            row=1, column=0, sticky="w", **pad
        )
        self.label_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.label_var, width=30).grid(row=1, column=1, sticky="ew", **pad)

        plug_mgmt_row = tk.Frame(frame, bg=SURFACE_DARK)
        plug_mgmt_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 4))

        self.add_plug_btn = ttk.Button(
            plug_mgmt_row, text="Add / Update Plug", command=self._add_or_update_plug
        )
        self.remove_plug_btn = ttk.Button(
            plug_mgmt_row, text="Remove Plug", command=self._remove_plug
        )
        self._place_uniform_buttons(plug_mgmt_row, [self.add_plug_btn, self.remove_plug_btn])

        ttk.Label(frame, text="Tapo Email:", style="Page.TLabel").grid(
            row=3, column=0, sticky="w", **pad
        )
        self.email_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.email_var, width=30).grid(row=3, column=1, sticky="ew", **pad)

        ttk.Label(frame, text="Tapo Password:", style="Page.TLabel").grid(
            row=4, column=0, sticky="w", **pad
        )
        self.password_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.password_var, show="*", width=30).grid(
            row=4, column=1, sticky="ew", **pad
        )

        cfg_row = tk.Frame(frame, bg=SURFACE_DARK)
        cfg_row.grid(row=5, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 4))

        self.save_btn = ttk.Button(cfg_row, text="Save Config", command=self._save_config)
        self.reload_btn = ttk.Button(
            cfg_row, text="Reload Config", command=self._load_config_from_disk
        )
        self.poll_now_btn = ttk.Button(
            cfg_row, text="Poll All Now", command=self._trigger_poll_all
        )
        self._place_uniform_buttons(cfg_row, [self.save_btn, self.reload_btn, self.poll_now_btn])

        btn_row = tk.Frame(frame, bg=SURFACE_DARK)
        btn_row.grid(row=6, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 4))

        self.on_btn = ttk.Button(btn_row, text="Turn ON", command=lambda: self._start_action("on"))
        self.off_btn = ttk.Button(btn_row, text="Turn OFF", command=lambda: self._start_action("off"))
        self.cycle_btn = ttk.Button(
            btn_row,
            text=f"Power Cycle ({POWER_CYCLE_DELAY_SECONDS}s)",
            command=self._start_power_cycle,
        )
        self._place_uniform_buttons(btn_row, [self.on_btn, self.off_btn, self.cycle_btn])

        all_btn_row = tk.Frame(frame, bg=SURFACE_DARK)
        all_btn_row.grid(row=7, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 6))

        self.status_btn = ttk.Button(
            all_btn_row, text="Refresh Status", command=lambda: self._start_action("status")
        )
        self.all_on_btn = ttk.Button(
            all_btn_row, text="Turn All ON", command=lambda: self._trigger_toggle_all("on")
        )
        self.all_off_btn = ttk.Button(
            all_btn_row, text="Turn All OFF", command=lambda: self._trigger_toggle_all("off")
        )
        self._place_uniform_buttons(all_btn_row, [self.status_btn, self.all_on_btn, self.all_off_btn])

        self._buttons = [
            self.on_btn,
            self.off_btn,
            self.status_btn,
            self.cycle_btn,
            self.all_on_btn,
            self.all_off_btn,
            self.save_btn,
            self.reload_btn,
            self.poll_now_btn,
            self.add_plug_btn,
            self.remove_plug_btn,
        ]

        status_row = tk.Frame(frame, bg=SURFACE_DARK)
        status_row.grid(row=8, column=0, columnspan=2, pady=(4, 1))

        self._status_circle_photo = make_beveled_status_photo(COLOR_UNKNOWN, 22, SURFACE_DARK)
        self.status_badge_label = tk.Label(
            status_row,
            image=self._status_circle_photo,
            bg=SURFACE_DARK,
            bd=0,
            highlightthickness=0,
        )
        self.status_badge_label.pack(side="left", padx=(0, 8))

        self.state_var = tk.StringVar(value="Power State: Unknown")
        ttk.Label(
            status_row,
            textvariable=self.state_var,
            style="PageState.TLabel",
        ).pack(side="left")

        self.power_var = tk.StringVar(value="Power: N/A  |  Today: N/A")
        ttk.Label(
            frame,
            textvariable=self.power_var,
            style="PageMuted.TLabel",
        ).grid(row=9, column=0, columnspan=2, pady=(0, 2))

        self.msg_var = tk.StringVar(value="Select or enter a plug IP, then choose an action.")
        ttk.Label(
            frame,
            textvariable=self.msg_var,
            style="PageMuted.TLabel",
            wraplength=455,
        ).grid(row=10, column=0, columnspan=2, pady=(2, 6))

        bottom_panel = ttk.LabelFrame(
            frame, text=f"All Plugs Status (Auto-poll every {POLL_INTERVAL_SECONDS}s)", padding=8
        )
        bottom_panel.grid(row=11, column=0, columnspan=2, sticky="nsew", pady=(2, 0))
        bottom_panel.columnconfigure(0, weight=1)
        bottom_panel.rowconfigure(0, weight=1)

        default_list_height = ALL_PLUGS_MIN_VISIBLE_ROWS * ALL_PLUGS_ROW_HEIGHT
        self.all_plugs_canvas = tk.Canvas(
            bottom_panel,
            bg=ROW_ALT_DARK,
            highlightthickness=0,
            bd=0,
            height=default_list_height,
        )
        self.all_plugs_scrollbar = ttk.Scrollbar(
            bottom_panel, orient="vertical", command=self.all_plugs_canvas.yview
        )
        self.all_plugs_container = tk.Frame(self.all_plugs_canvas, bg=ROW_ALT_DARK)

        self.all_plugs_container.bind(
            "<Configure>",
            lambda _e: self.all_plugs_canvas.configure(
                scrollregion=self.all_plugs_canvas.bbox("all")
            ),
        )
        self._canvas_window_id = self.all_plugs_canvas.create_window(
            (0, 0), window=self.all_plugs_container, anchor="nw"
        )
        self.all_plugs_canvas.bind(
            "<Configure>",
            lambda e: self.all_plugs_canvas.itemconfigure(
                self._canvas_window_id, width=e.width
            ),
        )
        self.all_plugs_canvas.configure(yscrollcommand=self.all_plugs_scrollbar.set)

        self.all_plugs_canvas.grid(row=0, column=0, sticky="nsew")
        self.all_plugs_scrollbar.grid(row=0, column=1, sticky="ns")

        self.poll_info_var = tk.StringVar(value=f"Next auto-poll in {POLL_INTERVAL_SECONDS}s.")
        ttk.Label(
            frame,
            textvariable=self.poll_info_var,
            style="PageMuted.TLabel",
        ).grid(row=12, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self._rebuild_all_plugs_rows()

    def _build_search_page(self, frame: ttk.Frame) -> None:
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(5, weight=1)

        ttk.Label(
            frame,
            text="Network Device Search",
            style="PageState.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        ttk.Label(
            frame,
            text=(
                "Scans UDP discovery and can also probe /24 subnets on HTTP port 80 "
                "(comma-separate multiple prefixes, e.g. 192.168.1, 192.168.0)."
            ),
            style="PageMuted.TLabel",
            wraplength=455,
        ).grid(row=1, column=0, sticky="w", pady=(0, 8))

        controls_row = tk.Frame(frame, bg=SURFACE_DARK)
        controls_row.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        controls_row.columnconfigure(1, weight=1)

        ttk.Label(controls_row, text="Filter:", style="Page.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        self.search_filter_var = tk.StringVar()
        self.search_filter_entry = ttk.Entry(controls_row, textvariable=self.search_filter_var)
        self.search_filter_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.search_filter_entry.bind("<KeyRelease>", lambda _e: self._rebuild_search_results())

        ttk.Label(controls_row, text="Timeout (s):", style="Page.TLabel").grid(
            row=0, column=2, sticky="w", padx=(0, 4)
        )
        self.scan_timeout_var = tk.StringVar(value="6")
        self.scan_timeout_entry = ttk.Entry(controls_row, textvariable=self.scan_timeout_var, width=5)
        self.scan_timeout_entry.grid(row=0, column=3, padx=(0, 8))

        self.scan_btn = ttk.Button(
            controls_row, text="Scan Network", style="Accent.TButton", command=self._start_scan
        )
        self.scan_btn.grid(row=0, column=4)

        fallback_row = tk.Frame(frame, bg=SURFACE_DARK)
        fallback_row.grid(row=3, column=0, sticky="ew", pady=(0, 4))
        fallback_row.columnconfigure(1, weight=1)

        self.subnet_probe_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            fallback_row,
            text="Probe /24 subnet(s):",
            variable=self.subnet_probe_var,
            style="PageCheckbutton.TCheckbutton",
        ).grid(row=0, column=0, sticky="w", padx=(0, 6))

        default_prefixes = ", ".join(_guess_local_subnet_prefixes())
        self.subnet_prefix_var = tk.StringVar(value=default_prefixes)
        ttk.Entry(fallback_row, textvariable=self.subnet_prefix_var).grid(
            row=0, column=1, sticky="ew", padx=(0, 6)
        )
        ttk.Label(fallback_row, text=".1-254", style="PageMuted.TLabel").grid(row=0, column=2, sticky="w")

        vendor_row = tk.Frame(frame, bg=SURFACE_DARK)
        vendor_row.grid(row=4, column=0, sticky="ew", pady=(0, 8))

        self.tplink_only_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            vendor_row,
            text="Only TP-Link devices (filter by MAC OUI)",
            variable=self.tplink_only_var,
            style="PageCheckbutton.TCheckbutton",
            command=self._rebuild_search_results,
        ).pack(side="left")

        results_panel = ttk.LabelFrame(frame, text="Discovered Devices", padding=8)
        results_panel.grid(row=5, column=0, sticky="nsew")
        results_panel.columnconfigure(0, weight=1)
        results_panel.rowconfigure(0, weight=1)

        self.search_canvas = tk.Canvas(
            results_panel,
            bg=ROW_ALT_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.search_scrollbar = ttk.Scrollbar(
            results_panel, orient="vertical", command=self.search_canvas.yview
        )
        self.search_container = tk.Frame(self.search_canvas, bg=ROW_ALT_DARK)

        self.search_container.bind(
            "<Configure>",
            lambda _e: self.search_canvas.configure(
                scrollregion=self.search_canvas.bbox("all")
            ),
        )
        self._search_canvas_window_id = self.search_canvas.create_window(
            (0, 0), window=self.search_container, anchor="nw"
        )
        self.search_canvas.bind(
            "<Configure>",
            lambda e: self.search_canvas.itemconfigure(
                self._search_canvas_window_id, width=e.width
            ),
        )
        self.search_canvas.configure(yscrollcommand=self.search_scrollbar.set)

        self.search_canvas.grid(row=0, column=0, sticky="nsew")
        self.search_scrollbar.grid(row=0, column=1, sticky="ns")

        self.search_status_var = tk.StringVar(
            value="Click 'Scan Network' to search for Tapo devices."
        )
        ttk.Label(
            frame,
            textvariable=self.search_status_var,
            style="PageMuted.TLabel",
            wraplength=455,
        ).grid(row=6, column=0, sticky="w", pady=(8, 0))

        self._rebuild_search_results()

    def _rebuild_search_results(self) -> None:
        for child in self.search_container.winfo_children():
            child.destroy()

        query = self.search_filter_var.get().strip().lower()
        tplink_only = bool(self.tplink_only_var.get())

        filtered: list[dict[str, str]] = []
        for dev in self._discovered_devices:
            mac = dev.get("mac", "").strip()
            if tplink_only and not _is_tplink_mac(mac):
                continue
            if (
                query
                and query not in dev.get("ip", "").lower()
                and query not in mac.lower()
                and query not in dev.get("label", "").lower()
                and query not in dev.get("device_type", "").lower()
            ):
                continue
            filtered.append(dev)

        if not filtered:
            if not self._discovered_devices:
                msg = "No discovered devices yet. Run a network scan above."
            elif tplink_only:
                msg = (
                    "No TP-Link MAC addresses matched (uncheck 'Only TP-Link devices' "
                    "to show all discovered hosts)."
                )
            else:
                msg = "No matching devices for that filter."
            tk.Label(
                self.search_container,
                text=msg,
                bg=ROW_ALT_DARK,
                fg=TEXT_MUTED,
                wraplength=400,
                justify="left",
            ).pack(anchor="w", pady=4)
            return

        for idx, dev in enumerate(filtered):
            ip = dev.get("ip", "")
            mac = dev.get("mac", "").strip()
            dev_type = dev.get("device_type", "Tapo Device")
            label = dev.get("label", "")
            row_bg = ROW_ALT_DARK if idx % 2 == 0 else SURFACE_DARK

            row = tk.Frame(self.search_container, bg=row_bg, padx=8, pady=6)
            row.pack(fill="x", pady=1)

            left_col = tk.Frame(row, bg=row_bg)
            left_col.pack(side="left", fill="x", expand=True)

            title = f"{label} ({dev_type})" if label else dev_type
            tk.Label(
                left_col,
                text=title,
                bg=row_bg,
                fg=TEXT_PRIMARY,
                font=("Sans", 10, "bold"),
            ).pack(anchor="w")

            tk.Label(
                left_col,
                text=f"IP: {ip}",
                bg=row_bg,
                fg=TEXT_PRIMARY,
                font=("Sans", 9),
            ).pack(anchor="w")

            tk.Label(
                left_col,
                text=f"MAC: {mac or 'Unavailable'}",
                bg=row_bg,
                fg=TEXT_MUTED,
                font=("Sans", 9),
            ).pack(anchor="w")

            already_saved = self._find_plug_by_ip(ip) is not None
            btn_text = "Added ✓" if already_saved else "Add to Control"
            ttk.Button(
                row,
                text=btn_text,
                command=lambda d=dev: self._add_discovered_device(d),
            ).pack(side="right", padx=(8, 0))

    def _add_discovered_device(self, dev: dict[str, str]) -> None:
        ip = dev.get("ip", "").strip()
        if not ip:
            return
        name = dev.get("label", "").strip()
        existing = self._find_plug_by_ip(ip)
        if existing is not None:
            if name and not str(existing.get("name", "")).strip():
                existing["name"] = name
            self.msg_var.set(f"Selected existing plug {ip} in Control.")
        else:
            self._plugs.append(
                {
                    "name": name,
                    "ip": ip,
                    "is_on": None,
                    "power_w": None,
                    "today_kwh": None,
                    "month_kwh": None,
                }
            )
            self.msg_var.set(f"Added discovered device {ip} to Control.")

        self._refresh_dropdown_values(select_ip=ip)
        self._rebuild_search_results()
        self._select_folder_tab("Control")

    def _start_scan(self) -> None:
        if self._scanning:
            return

        try:
            timeout = float(self.scan_timeout_var.get().strip() or "6")
            timeout = max(1.0, min(timeout, 30.0))
        except ValueError:
            timeout = 6.0
            self.scan_timeout_var.set("6")

        probe_subnet = bool(self.subnet_probe_var.get())
        subnet_prefixes = [
            part.strip()
            for part in self.subnet_prefix_var.get().split(",")
            if part.strip()
        ]
        known_plugs = [
            {
                "ip": str(p.get("ip", "")).strip(),
                "label": str(p.get("name", "")).strip(),
            }
            for p in self._plugs
            if str(p.get("ip", "")).strip()
        ]

        self._scanning = True
        self.scan_btn.configure(state="disabled")
        self.search_status_var.set(f"Scanning via UDP discovery ({timeout:.0f}s)...")

        future = asyncio.run_coroutine_threadsafe(
            self._scan_network(timeout, probe_subnet, subnet_prefixes, known_plugs),
            self._loop,
        )

        def on_done(fut: asyncio.Future) -> None:
            try:
                devices, status_msg = fut.result()
                self.root.after(0, self._on_scan_done, devices, status_msg, None)
            except Exception as exc:
                self.root.after(0, self._on_scan_done, [], "", str(exc))

        future.add_done_callback(on_done)

    @staticmethod
    def _extract_discovered_item(item: object) -> dict[str, str] | None:
        ip = ""
        for attr in ("ip", "host", "address", "ip_address"):
            val = getattr(item, attr, None)
            if isinstance(val, str) and val.strip():
                ip = val.strip()
                break
        if not ip and isinstance(item, dict):
            for key in ("ip", "host", "address", "ip_address"):
                val = item.get(key)
                if isinstance(val, str) and val.strip():
                    ip = val.strip()
                    break
        if not ip:
            return None

        dev_type = ""
        for attr in ("device_type", "model", "type", "device_model"):
            val = getattr(item, attr, None)
            if isinstance(val, str) and val.strip():
                dev_type = val.strip()
                break
        if not dev_type and isinstance(item, dict):
            for key in ("device_type", "model", "type", "device_model"):
                val = item.get(key)
                if isinstance(val, str) and val.strip():
                    dev_type = val.strip()
                    break

        label = ""
        for attr in ("nickname", "name", "alias", "device_name"):
            val = getattr(item, attr, None)
            if isinstance(val, str) and val.strip():
                label = val.strip()
                break
        if not label and isinstance(item, dict):
            for key in ("nickname", "name", "alias", "device_name"):
                val = item.get(key)
                if isinstance(val, str) and val.strip():
                    label = val.strip()
                    break

        mac = ""
        for attr in ("mac", "mac_address", "device_mac", "bssid"):
            val = getattr(item, attr, None)
            if isinstance(val, str) and val.strip():
                mac = _normalize_mac(val)
                if mac:
                    break
        if not mac and isinstance(item, dict):
            for key in ("mac", "mac_address", "device_mac", "bssid"):
                val = item.get(key)
                if isinstance(val, str) and val.strip():
                    mac = _normalize_mac(val)
                    if mac:
                        break

        return {
            "ip": ip,
            "mac": mac,
            "device_type": dev_type or "Tapo Device (UDP)",
            "label": label,
        }

    async def _probe_tcp_80(self, ip: str, timeout: float = 0.45) -> str | None:
        try:
            conn = asyncio.open_connection(ip, 80)
            _reader, writer = await asyncio.wait_for(conn, timeout=timeout)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return ip
        except Exception:
            return None

    async def _probe_subnet_prefix(self, prefix: str) -> list[dict[str, str]]:
        octets = prefix.strip().split(".")
        if len(octets) != 3 or not all(o.isdigit() and 0 <= int(o) <= 255 for o in octets):
            return []
        base = ".".join(str(int(o)) for o in octets)
        tasks = [self._probe_tcp_80(f"{base}.{i}", timeout=0.45) for i in range(1, 255)]
        hits = await asyncio.gather(*tasks)
        return [
            {
                "ip": ip,
                "mac": "",
                "device_type": "LAN Host (Port 80 open)",
                "label": "",
            }
            for ip in hits
            if ip
        ]

    async def _scan_network(
        self,
        timeout: float,
        probe_subnet: bool,
        subnet_prefixes: list[str],
        known_plugs: list[dict[str, str]],
    ) -> tuple[list[dict[str, str]], str]:
        results: list[dict[str, str]] = []
        seen_ips: set[str] = set()
        udp_count = 0
        udp_note = "UDP discovery unavailable"

        if TapoDiscovery is not None and hasattr(TapoDiscovery, "scan"):
            try:
                found = await TapoDiscovery.scan(timeout=timeout)
                for item in found or []:
                    parsed = self._extract_discovered_item(item)
                    if parsed and parsed["ip"] not in seen_ips:
                        seen_ips.add(parsed["ip"])
                        results.append(parsed)
                        udp_count += 1
                udp_note = f"UDP found {udp_count}"
            except Exception as exc:
                udp_note = f"UDP error ({exc})"

        probe_added = 0
        if probe_subnet and subnet_prefixes:
            for prefix in subnet_prefixes:
                probed = await self._probe_subnet_prefix(prefix)
                for dev in probed:
                    if dev["ip"] not in seen_ips:
                        seen_ips.add(dev["ip"])
                        results.append(dev)
                        probe_added += 1

        for plug in known_plugs:
            ip = plug["ip"]
            if ip and ip not in seen_ips and await self._probe_tcp_80(ip, timeout=0.5):
                seen_ips.add(ip)
                results.append(
                    {
                        "ip": ip,
                        "mac": "",
                        "device_type": "Saved Plug (Port 80 open)",
                        "label": plug["label"],
                    }
                )
                probe_added += 1

        arp_map = await asyncio.to_thread(_lookup_arp_mac_map)
        for dev in results:
            if not dev.get("mac") and dev.get("ip") in arp_map:
                dev["mac"] = arp_map[dev["ip"]]

        if probe_subnet:
            status = (
                f"{udp_note}; subnet probe ({', '.join(subnet_prefixes) or 'none'}) "
                f"added {probe_added} more (total {len(results)})."
            )
        else:
            status = f"{udp_note} device(s)."

        return results, status

    def _on_scan_done(
        self,
        devices: list[dict[str, str]],
        status_msg: str,
        error_text: str | None,
    ) -> None:
        self._scanning = False
        self.scan_btn.configure(state="normal")

        if error_text:
            self.search_status_var.set(f"Scan error: {error_text}")
            return

        self._discovered_devices = devices
        self._rebuild_search_results()
        self.search_status_var.set(status_msg or f"Found {len(devices)} device(s).")

    @staticmethod
    def _load_password_from_keyring(email: str) -> str | None:
        if not email:
            return None
        try:
            secret = keyring.get_password(KEYRING_SERVICE, email)
            return secret if secret is not None else None
        except (KeyringError, Exception):
            return None

    @staticmethod
    def _save_password_to_keyring(email: str, password: str) -> bool:
        if not email or not password:
            return False
        try:
            keyring.set_password(KEYRING_SERVICE, email, password)
            return True
        except (KeyringError, Exception):
            return False

    def _collect_all_target_ips(self) -> list[str]:
        ips = [
            str(p.get("ip", "")).strip()
            for p in self._plugs
            if str(p.get("ip", "")).strip()
        ]
        current_ip = self._extract_ip_from_text(self.ip_var.get())
        if current_ip and current_ip not in ips:
            ips.append(current_ip)
        return ips

    def _rebuild_all_plugs_rows(self) -> None:
        for child in self.all_plugs_container.winfo_children():
            child.destroy()
        self._row_circle_photos.clear()

        if not self._plugs:
            tk.Label(
                self.all_plugs_container,
                text="No plugs in list. Add a plug above or use the Search tab.",
                bg=ROW_ALT_DARK,
                fg=TEXT_MUTED,
            ).pack(anchor="w", pady=2)
            return

        for idx, plug in enumerate(self._plugs):
            ip = str(plug.get("ip", "")).strip()
            name = str(plug.get("name", "")).strip()
            raw_state = plug.get("is_on")
            is_on = raw_state if isinstance(raw_state, bool) else None
            power_w = _as_float(plug.get("power_w"))
            row_bg = ROW_ALT_DARK if idx % 2 == 0 else SURFACE_DARK

            row = tk.Frame(self.all_plugs_container, bg=row_bg, padx=6, pady=3)
            row.pack(fill="x", pady=1)

            dot_photo = make_beveled_status_photo(state_to_color(is_on), 16, row_bg)
            self._row_circle_photos.append(dot_photo)
            tk.Label(
                row,
                image=dot_photo,
                bg=row_bg,
                bd=0,
                highlightthickness=0,
            ).pack(side="left", padx=(0, 8))

            label_text = f"{name} ({ip})" if name else ip
            tk.Label(
                row,
                text=f"{label_text}: {state_to_text(is_on)}",
                bg=row_bg,
                fg=TEXT_PRIMARY,
            ).pack(side="left")

            if power_w is not None:
                tk.Label(
                    row,
                    text=_format_power_w(power_w),
                    bg=row_bg,
                    fg=TAPO_BLUE,
                    font=("Sans", 9, "bold"),
                ).pack(side="right", padx=(8, 2))
            else:
                tk.Label(
                    row,
                    text="—",
                    bg=row_bg,
                    fg=TEXT_MUTED,
                    font=("Sans", 9),
                ).pack(side="right", padx=(8, 2))

    @staticmethod
    def _format_plug_choice(plug: dict[str, object]) -> str:
        ip = str(plug.get("ip", "")).strip()
        name = str(plug.get("name", "")).strip()
        return f"{name} ({ip})" if name else ip

    @staticmethod
    def _extract_ip_from_text(text: str) -> str:
        cleaned = text.strip()
        if cleaned.endswith(")") and "(" in cleaned:
            candidate = cleaned.rsplit("(", 1)[-1][:-1].strip()
            if candidate:
                return candidate
        return cleaned

    def _find_plug_by_ip(self, ip: str) -> dict[str, object] | None:
        target = ip.strip()
        for plug in self._plugs:
            if str(plug.get("ip", "")).strip() == target:
                return plug
        return None

    def _apply_plug_metrics_to_active(self, plug: dict[str, object] | None) -> None:
        if plug is None:
            self._is_on = None
            self._power_w = None
            self._today_kwh = None
            self._month_kwh = None
            return
        state = plug.get("is_on")
        self._is_on = state if isinstance(state, bool) else None
        self._power_w = _as_float(plug.get("power_w"))
        self._today_kwh = _as_float(plug.get("today_kwh"))
        self._month_kwh = _as_float(plug.get("month_kwh"))

    def _store_status_on_plug(self, ip: str, status: dict[str, object]) -> None:
        matched = self._find_plug_by_ip(ip)
        if matched is None:
            return
        matched["is_on"] = status.get("is_on")
        matched["power_w"] = status.get("power_w")
        matched["today_kwh"] = status.get("today_kwh")
        matched["month_kwh"] = status.get("month_kwh")

    def _refresh_dropdown_values(self, select_ip: str | None = None) -> None:
        values = [self._format_plug_choice(p) for p in self._plugs]
        self.ip_combo["values"] = values

        target_ip = (select_ip if select_ip is not None else self.ip_var.get()).strip()
        if not target_ip and self._plugs:
            target_ip = str(self._plugs[0].get("ip", "")).strip()

        matched = self._find_plug_by_ip(target_ip)
        if matched is not None:
            self.ip_var.set(self._format_plug_choice(matched))
            self.label_var.set(str(matched.get("name", "")))
            self._apply_plug_metrics_to_active(matched)
        else:
            if target_ip:
                self.ip_var.set(target_ip)
            self._apply_plug_metrics_to_active(None)

        self._update_state_label()
        self._rebuild_all_plugs_rows()
        self._sync_tray_state()

    def _on_plug_selected(self, _event: tk.Event | None = None) -> None:
        ip = self._extract_ip_from_text(self.ip_var.get())
        matched = self._find_plug_by_ip(ip)
        if matched is not None:
            self.label_var.set(str(matched.get("name", "")))
            self._apply_plug_metrics_to_active(matched)
            self.msg_var.set(f"Selected plug: {self._format_plug_choice(matched)}")
        else:
            self._apply_plug_metrics_to_active(None)
        self._update_state_label()
        self._sync_tray_state()

    def _on_ip_typed(self, _event: tk.Event | None = None) -> None:
        ip = self._extract_ip_from_text(self.ip_var.get())
        matched = self._find_plug_by_ip(ip)
        self._apply_plug_metrics_to_active(matched)
        self._update_state_label()
        self._sync_tray_state()

    def _add_or_update_plug(self) -> None:
        ip = self._extract_ip_from_text(self.ip_var.get())
        name = self.label_var.get().strip()
        if not ip:
            messagebox.showwarning("Missing IP", "Enter or select a device IP address first.")
            return

        existing = self._find_plug_by_ip(ip)
        if existing is not None:
            existing["name"] = name
            self.msg_var.set(f"Updated plug entry for {ip}.")
        else:
            self._plugs.append(
                {
                    "name": name,
                    "ip": ip,
                    "is_on": None,
                    "power_w": None,
                    "today_kwh": None,
                    "month_kwh": None,
                }
            )
            self.msg_var.set(f"Added plug {ip} to dropdown.")

        self._refresh_dropdown_values(select_ip=ip)
        self._rebuild_search_results()

    def _remove_plug(self) -> None:
        ip = self._extract_ip_from_text(self.ip_var.get())
        existing = self._find_plug_by_ip(ip)
        if existing is None:
            messagebox.showinfo("Not in List", f"No saved plug with IP '{ip}' in the dropdown.")
            return

        self._plugs = [p for p in self._plugs if str(p.get("ip", "")).strip() != ip]
        next_ip = str(self._plugs[0].get("ip", "")) if self._plugs else ""
        if not next_ip:
            self.ip_var.set("")
            self.label_var.set("")
        self._refresh_dropdown_values(select_ip=next_ip)
        self._rebuild_search_results()
        self.msg_var.set(f"Removed plug {ip} from list.")

    def _update_state_label(self) -> None:
        ip = self._extract_ip_from_text(self.ip_var.get())
        suffix = f" ({ip})" if ip else ""
        self.state_var.set(f"Power State{suffix}: {state_to_text(self._is_on)}")
        self._status_circle_photo = make_beveled_status_photo(
            state_to_color(self._is_on), 22, SURFACE_DARK
        )
        self.status_badge_label.configure(image=self._status_circle_photo)

        if self._power_w is None and self._today_kwh is None and self._month_kwh is None:
            self.power_var.set("Power: N/A (energy monitoring unavailable)")
        else:
            parts = [f"Power: {_format_power_w(self._power_w)}"]
            if self._today_kwh is not None:
                parts.append(f"Today: {_format_energy_kwh(self._today_kwh)}")
            if self._month_kwh is not None:
                parts.append(f"Month: {_format_energy_kwh(self._month_kwh)}")
            self.power_var.set("  |  ".join(parts))

    def _tray_plug_label(self, plug: dict[str, object]) -> str:
        ip = str(plug.get("ip", "")).strip()
        name = str(plug.get("name", "")).strip()
        raw_state = plug.get("is_on")
        is_on = raw_state if isinstance(raw_state, bool) else None
        power_w = _as_float(plug.get("power_w"))
        base = f"{name} ({ip})" if name else ip
        power_suffix = f" · {_format_power_w(power_w)}" if power_w is not None else ""
        return f"{base} — {state_to_text(is_on)}{power_suffix}"

    def _select_and_run_plug_action(self, ip: str, action: str) -> None:
        matched = self._find_plug_by_ip(ip)
        if matched is not None:
            self.ip_var.set(self._format_plug_choice(matched))
            self.label_var.set(str(matched.get("name", "")))
            self._apply_plug_metrics_to_active(matched)
        else:
            self.ip_var.set(ip)
            self._apply_plug_metrics_to_active(None)
        self._update_state_label()
        self._sync_tray_state()
        if action == "cycle":
            self._start_power_cycle()
        else:
            self._start_action(action)

    def _select_plug_from_tray(self, ip: str) -> None:
        matched = self._find_plug_by_ip(ip)
        if matched is not None:
            self.ip_var.set(self._format_plug_choice(matched))
            self.label_var.set(str(matched.get("name", "")))
            self._apply_plug_metrics_to_active(matched)
            self.msg_var.set(f"Selected plug: {self._format_plug_choice(matched)}")
        else:
            self.ip_var.set(ip)
            self._apply_plug_metrics_to_active(None)
        self._update_state_label()
        self._sync_tray_state()

    def _plug_at_slot(self, idx: int) -> dict[str, object] | None:
        if 0 <= idx < len(self._plugs):
            return self._plugs[idx]
        return None

    def _plug_ip_at_slot(self, idx: int) -> str:
        plug = self._plug_at_slot(idx)
        return str(plug.get("ip", "")).strip() if plug else ""

    def _plug_state_at_slot(self, idx: int) -> bool | None:
        plug = self._plug_at_slot(idx)
        if not plug:
            return None
        raw = plug.get("is_on")
        return raw if isinstance(raw, bool) else None

    def _make_select_plug_action(self, idx: int):
        def _action(_icon, _item) -> None:
            self.root.after(0, self._select_plug_from_tray, self._plug_ip_at_slot(idx))

        return _action

    def _make_plug_action(self, idx: int, action: str):
        def _action(_icon, _item) -> None:
            self.root.after(0, self._select_and_run_plug_action, self._plug_ip_at_slot(idx), action)

        return _action

    def _build_plugs_submenu(self, max_slots: int = 16) -> pystray.Menu:
        slot_items: list[pystray.MenuItem] = [
            pystray.MenuItem(
                "No saved plugs",
                None,
                enabled=False,
                visible=lambda _item: len(self._plugs) == 0,
            )
        ]

        for idx in range(max_slots):
            submenu = pystray.Menu(
                pystray.MenuItem(
                    "Select Active Plug",
                    self._make_select_plug_action(idx),
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(
                    "Turn ON",
                    self._make_plug_action(idx, "on"),
                    enabled=lambda _item, i=idx: (
                        not self._busy
                        and not self._toggling_all
                        and self._plug_state_at_slot(i) is not True
                    ),
                ),
                pystray.MenuItem(
                    "Turn OFF",
                    self._make_plug_action(idx, "off"),
                    enabled=lambda _item, i=idx: (
                        not self._busy
                        and not self._toggling_all
                        and self._plug_state_at_slot(i) is not False
                    ),
                ),
                pystray.MenuItem(
                    "Refresh Status",
                    self._make_plug_action(idx, "status"),
                    enabled=lambda _item, i=idx: not self._busy and not self._toggling_all,
                ),
                pystray.MenuItem(
                    f"Power Cycle ({POWER_CYCLE_DELAY_SECONDS}s)",
                    self._make_plug_action(idx, "cycle"),
                    enabled=lambda _item, i=idx: (
                        not self._busy and not self._toggling_all and not self._polling_all
                    ),
                ),
            )
            slot_items.append(
                pystray.MenuItem(
                    lambda _item, i=idx: (
                        self._tray_plug_label(plug)
                        if (plug := self._plug_at_slot(i)) is not None
                        else ""
                    ),
                    submenu,
                    visible=lambda _item, i=idx: self._plug_at_slot(i) is not None,
                )
            )

        return pystray.Menu(*slot_items)

    def _build_tray_menu(self) -> pystray.Menu:
        active_plug_menu = pystray.Menu(
            pystray.MenuItem(
                "Turn ON",
                lambda icon, item: self.root.after(0, self._start_action, "on"),
                enabled=lambda item: not self._busy and not self._toggling_all and self._is_on is not True,
            ),
            pystray.MenuItem(
                "Turn OFF",
                lambda icon, item: self.root.after(0, self._start_action, "off"),
                enabled=lambda item: not self._busy and not self._toggling_all and self._is_on is not False,
            ),
            pystray.MenuItem(
                "Refresh Status",
                lambda icon, item: self.root.after(0, self._start_action, "status"),
                enabled=lambda item: not self._busy and not self._toggling_all,
            ),
            pystray.MenuItem(
                f"Power Cycle ({POWER_CYCLE_DELAY_SECONDS}s)",
                lambda icon, item: self.root.after(0, self._start_power_cycle),
                enabled=lambda item: not self._busy and not self._toggling_all and not self._polling_all,
            ),
        )

        all_plugs_menu = pystray.Menu(
            pystray.MenuItem(
                "Turn All ON",
                lambda icon, item: self.root.after(0, self._trigger_toggle_all, "on"),
                enabled=lambda item: not self._busy and not self._toggling_all,
            ),
            pystray.MenuItem(
                "Turn All OFF",
                lambda icon, item: self.root.after(0, self._trigger_toggle_all, "off"),
                enabled=lambda item: not self._busy and not self._toggling_all,
            ),
            pystray.MenuItem(
                "Poll All Plugs Now",
                lambda icon, item: self.root.after(0, self._trigger_poll_all),
                enabled=lambda item: not self._busy and not self._polling_all and not self._toggling_all,
            ),
        )

        window_menu = pystray.Menu(
            pystray.MenuItem(
                "Show Control Tab",
                lambda icon, item: self.root.after(0, self._open_window_tab, "Control"),
            ),
            pystray.MenuItem(
                "Show Search Tab",
                lambda icon, item: self.root.after(0, self._open_window_tab, "Search"),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Hide to Tray",
                lambda icon, item: self.root.after(0, self.root.withdraw),
            ),
        )

        return pystray.Menu(
            pystray.MenuItem(
                lambda _: self._tray_status_line(),
                None,
                enabled=False,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Active Plug", active_plug_menu),
            pystray.MenuItem("Plugs", self._build_plugs_submenu()),
            pystray.MenuItem("All Plugs", all_plugs_menu),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Window", window_menu),
            pystray.MenuItem(
                "Quit",
                lambda icon, item: self.root.after(0, self.quit_app),
            ),
        )

    def _open_window_tab(self, tab_name: str) -> None:
        self._select_folder_tab(tab_name)
        self.show_window()

    def _start_tray_icon(self) -> None:
        menu = self._build_tray_menu()

        # pystray's GTK backend calls signal.signal(SIGINT, SIG_DFL) inside _run(),
        # which raises ValueError on Python 3.14 when run() is invoked off the main thread.
        try:
            import signal as _signal
            import pystray._util.gtk as _pystray_gtk

            orig_signal = _signal.signal

            def _safe_signal(signum, handler):
                if threading.current_thread() is not threading.main_thread():
                    return _signal.SIG_DFL
                return orig_signal(signum, handler)

            if not getattr(_pystray_gtk, "_signal_guarded", False):
                _pystray_gtk.signal = type(
                    "SignalProxy",
                    (),
                    {
                        "signal": staticmethod(_safe_signal),
                        "SIGINT": _signal.SIGINT,
                        "SIG_DFL": _signal.SIG_DFL,
                    },
                )
                _pystray_gtk._signal_guarded = True
        except Exception:
            pass

        with self._tray_lock:
            self._tray_icon = pystray.Icon(
                "tapo_plug_controller",
                icon=make_tray_icon_image(self._is_on),
                title="Tapo Smart Plug Controller",
                menu=menu,
            )
            tray = self._tray_icon

        def _run_tray() -> None:
            try:
                tray.run()
            except ValueError as exc:
                if "signal only works in main thread" not in str(exc):
                    raise

        tray_thread = threading.Thread(target=_run_tray, daemon=True)
        tray_thread.start()

    def _tray_status_line(self) -> str:
        ip = self._extract_ip_from_text(self.ip_var.get()) or "No IP"
        power_suffix = f" · {_format_power_w(self._power_w)}" if self._power_w is not None else ""
        return f"{ip}: {state_to_text(self._is_on)}{power_suffix}"

    def _sync_tray_state(self) -> None:
        with self._tray_lock:
            if self._tray_icon is None:
                return
            try:
                new_icon = make_tray_icon_image(self._is_on)
                ip = self._extract_ip_from_text(self.ip_var.get())
                state_label = state_to_text(self._is_on)
                power_suffix = f" · {_format_power_w(self._power_w)}" if self._power_w is not None else ""
                self._tray_icon.title = (
                    f"Tapo Plug {f'[{ip}] ' if ip else ''}({state_label}{power_suffix})"
                )
                self._tray_icon.icon = new_icon
                self._tray_icon.update_menu()
            except Exception:
                pass

    def _show_tray_close_dialog(self) -> None:
        if self._close_dialog_open:
            return
        self._close_dialog_open = True

        dialog = tk.Toplevel(self.root)
        dialog.title("Still Running in Tray")
        dialog.configure(bg=BG_DARK)
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        if self._window_icon_photos:
            try:
                dialog.iconphoto(False, *self._window_icon_photos)
            except Exception:
                pass

        container = ttk.Frame(dialog, padding=16)
        container.pack(fill="both", expand=True)

        header = ttk.Frame(container)
        header.pack(fill="x", pady=(0, 10))

        tray_badge = make_beveled_status_photo(TAPO_BLUE, 24, BG_DARK)
        badge_lbl = tk.Label(header, image=tray_badge, bg=BG_DARK, bd=0, highlightthickness=0)
        badge_lbl.image = tray_badge
        badge_lbl.pack(side="left", padx=(0, 10))

        ttk.Label(
            header,
            text="Tapo Smart Plug Controller is still running",
            style="State.TLabel",
            wraplength=310,
        ).pack(side="left", fill="x", expand=True)

        ttk.Label(
            container,
            text=(
                "Closing this window hides it to the system tray / taskbar so background "
                "polling and quick toggles keep working. Right-click the tray icon and choose "
                "Quit to exit completely."
            ),
            style="Muted.TLabel",
            wraplength=350,
        ).pack(anchor="w", pady=(0, 12))

        dont_show_var = tk.BooleanVar(value=self._hide_tray_notice)
        ttk.Checkbutton(
            container,
            text="Don't show this message again",
            variable=dont_show_var,
        ).pack(anchor="w", pady=(0, 14))

        btn_row = ttk.Frame(container)
        btn_row.pack(fill="x")

        def finish_and_hide() -> None:
            self._hide_tray_notice = bool(dont_show_var.get())
            self._persist_tray_notice_pref()
            self._close_dialog_open = False
            dialog.destroy()
            self.root.withdraw()

        def finish_and_quit() -> None:
            self._hide_tray_notice = bool(dont_show_var.get())
            self._persist_tray_notice_pref()
            self._close_dialog_open = False
            dialog.destroy()
            self.quit_app()

        dialog.protocol("WM_DELETE_WINDOW", finish_and_hide)

        ttk.Button(btn_row, text="Quit App", command=finish_and_quit).pack(side="right", padx=(6, 0))
        ttk.Button(btn_row, text="Minimize to Tray", style="Accent.TButton", command=finish_and_hide).pack(
            side="right"
        )

        self.root.update_idletasks()
        dialog.update_idletasks()
        dw = dialog.winfo_reqwidth()
        dh = dialog.winfo_reqheight()
        rx = self.root.winfo_rootx()
        ry = self.root.winfo_rooty()
        rw = self.root.winfo_width()
        rh = self.root.winfo_height()
        x = rx + max(0, (rw - dw) // 2)
        y = ry + max(0, (rh - dh) // 2)
        dialog.geometry(f"+{x}+{y}")

        self.root.wait_window(dialog)

    def _persist_tray_notice_pref(self) -> None:
        if not CONFIG_PATH.exists():
            return
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            data["hide_tray_notice"] = self._hide_tray_notice
            fd = os.open(CONFIG_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide_window(self) -> None:
        if not self._hide_tray_notice:
            self._show_tray_close_dialog()
            return
        self.root.withdraw()

    def quit_app(self) -> None:
        if self._poll_timer_id is not None:
            try:
                self.root.after_cancel(self._poll_timer_id)
            except Exception:
                pass
            self._poll_timer_id = None

        with self._tray_lock:
            tray = self._tray_icon
            self._tray_icon = None

        if tray is not None:
            try:
                tray.stop()
            except Exception:
                pass

        if self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

        try:
            self.root.destroy()
        except Exception:
            pass

    def _schedule_next_poll(self) -> None:
        if self._poll_timer_id is not None:
            try:
                self.root.after_cancel(self._poll_timer_id)
            except Exception:
                pass
        self._poll_seconds_remaining = POLL_INTERVAL_SECONDS
        self._update_poll_countdown_label()
        self._poll_timer_id = self.root.after(1000, self._on_poll_countdown_tick)

    def _update_poll_countdown_label(self) -> None:
        if self._polling_all:
            return
        self.poll_info_var.set(f"Next auto-poll in {self._poll_seconds_remaining}s.")

    def _on_poll_countdown_tick(self) -> None:
        self._poll_timer_id = None
        self._poll_seconds_remaining -= 1
        if self._poll_seconds_remaining <= 0:
            self._trigger_poll_all(background_only=True)
            self._schedule_next_poll()
            return

        self._update_poll_countdown_label()
        self._poll_timer_id = self.root.after(1000, self._on_poll_countdown_tick)

    def _trigger_toggle_all(self, action: str) -> None:
        if self._busy or self._toggling_all or self._polling_all:
            return

        email = self.email_var.get().strip()
        password = self.password_var.get()
        ips = self._collect_all_target_ips()

        if not ips or not email or not password:
            self.show_window()
            messagebox.showwarning(
                "Missing Info",
                "Add at least one plug IP and enter your Tapo email and password.",
            )
            return

        self._toggling_all = True
        self._set_controls_enabled(False)
        word = "ON" if action == "on" else "OFF"
        self.msg_var.set(f"Turning all {len(ips)} plug(s) {word}...")

        future = asyncio.run_coroutine_threadsafe(
            self._toggle_all_plugs(ips, email, password, action), self._loop
        )

        def on_done(fut: asyncio.Future) -> None:
            try:
                results, errors = fut.result()
                self.root.after(0, self._on_toggle_all_done, action, results, errors)
            except Exception as exc:
                self.root.after(0, self._on_toggle_all_done, action, {}, {ip: str(exc) for ip in ips})

        future.add_done_callback(on_done)

    async def _toggle_all_plugs(
        self, ips: list[str], email: str, password: str, action: str
    ) -> tuple[dict[str, dict[str, object]], dict[str, str]]:
        creds = AuthCredential(email, password)
        outcomes: dict[str, dict[str, object]] = {}
        errors: dict[str, str] = {}
        for ip in ips:
            config = DeviceConnectConfiguration(host=ip, credentials=creds)
            try:
                status = await self._perform_action(config, action)
                outcomes[ip] = status
            except Exception as exc:
                errors[ip] = str(exc)
        return outcomes, errors

    def _on_toggle_all_done(
        self,
        action: str,
        results: dict[str, dict[str, object]],
        errors: dict[str, str],
    ) -> None:
        self._toggling_all = False
        self._set_controls_enabled(True)

        for ip, status in results.items():
            self._store_status_on_plug(ip, status)

        current_ip = self._extract_ip_from_text(self.ip_var.get())
        if current_ip in results:
            self._apply_plug_metrics_to_active(self._find_plug_by_ip(current_ip) or results[current_ip])
            self._update_state_label()

        self._rebuild_all_plugs_rows()
        self._sync_tray_state()

        word = "ON" if action == "on" else "OFF"
        if errors:
            err_summary = "; ".join(f"{ip}: {msg}" for ip, msg in errors.items())
            self.msg_var.set(
                f"Turned {len(results)} plug(s) {word}; {len(errors)} failed ({err_summary})."
            )
            self.show_window()
            messagebox.showerror(
                "Partial Error",
                f"Turned {len(results)} plug(s) {word}, but {len(errors)} failed:\n{err_summary}",
            )
        else:
            self.msg_var.set(f"Turned all {len(results)} plug(s) {word}.")

    def _trigger_poll_all(self, background_only: bool = False) -> None:
        if self._polling_all or self._toggling_all:
            return

        email = self.email_var.get().strip()
        password = self.password_var.get()
        ips = self._collect_all_target_ips()

        if not ips or not email or not password:
            if not background_only:
                self.show_window()
                messagebox.showwarning(
                    "Missing Info",
                    "Add at least one plug IP and enter your Tapo email and password to poll all plugs.",
                )
            return

        self._polling_all = True
        self.poll_now_btn.configure(state="disabled")
        self.all_on_btn.configure(state="disabled")
        self.all_off_btn.configure(state="disabled")
        self.poll_info_var.set(f"Polling {len(ips)} plug(s)...")

        future = asyncio.run_coroutine_threadsafe(
            self._poll_all_plugs(ips, email, password), self._loop
        )

        def on_done(fut: asyncio.Future) -> None:
            try:
                results = fut.result()
                self.root.after(0, self._on_poll_all_done, results, None)
            except Exception as exc:
                self.root.after(0, self._on_poll_all_done, {}, str(exc))

        future.add_done_callback(on_done)

        if not background_only:
            self._schedule_next_poll()

    async def _poll_all_plugs(
        self, ips: list[str], email: str, password: str
    ) -> dict[str, dict[str, object]]:
        creds = AuthCredential(email, password)
        outcomes: dict[str, dict[str, object]] = {}
        for ip in ips:
            config = DeviceConnectConfiguration(host=ip, credentials=creds)
            try:
                status = await self._perform_action(config, "status")
                outcomes[ip] = status
            except Exception:
                outcomes[ip] = {
                    "is_on": None,
                    "power_w": None,
                    "today_kwh": None,
                    "month_kwh": None,
                }
        return outcomes

    def _on_poll_all_done(
        self, results: dict[str, dict[str, object]], error_text: str | None
    ) -> None:
        self._polling_all = False
        if not self._busy and not self._toggling_all:
            self.poll_now_btn.configure(state="normal")
            self.all_on_btn.configure(state="normal")
            self.all_off_btn.configure(state="normal")

        for ip, status in results.items():
            self._store_status_on_plug(ip, status)

        current_ip = self._extract_ip_from_text(self.ip_var.get())
        if current_ip in results:
            self._apply_plug_metrics_to_active(self._find_plug_by_ip(current_ip) or results[current_ip])
            self._update_state_label()
            self._sync_tray_state()

        self._rebuild_all_plugs_rows()

        if error_text:
            self.poll_info_var.set(f"Last poll error: {error_text}")
        else:
            self._poll_seconds_remaining = POLL_INTERVAL_SECONDS
            self.poll_info_var.set(
                f"Polled {len(results)} plug(s); next in {self._poll_seconds_remaining}s."
            )

    def _load_config_on_start(self) -> None:
        if CONFIG_PATH.exists():
            self._load_config_from_disk(silent=True)

    def _load_config_from_disk(self, silent: bool = False) -> None:
        if not CONFIG_PATH.exists():
            if not silent:
                messagebox.showinfo("No Config Found", f"No saved config at:\n{CONFIG_PATH}")
            return

        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            self._hide_tray_notice = bool(data.get("hide_tray_notice", False))
            email = str(data.get("email", "")).strip()
            self.email_var.set(email)

            stored_pw = self._load_password_from_keyring(email)
            self.password_var.set(stored_pw or "")

            loaded_plugs: list[dict[str, object]] = []
            raw_plugs = data.get("plugs")
            if isinstance(raw_plugs, list):
                for item in raw_plugs:
                    if isinstance(item, dict) and str(item.get("ip", "")).strip():
                        raw_state = item.get("is_on")
                        loaded_plugs.append(
                            {
                                "name": str(item.get("name", "")).strip(),
                                "ip": str(item.get("ip", "")).strip(),
                                "is_on": raw_state if isinstance(raw_state, bool) else None,
                                "power_w": _as_float(item.get("power_w")),
                                "today_kwh": _as_float(item.get("today_kwh")),
                                "month_kwh": _as_float(item.get("month_kwh")),
                            }
                        )

            legacy_ip = str(data.get("ip", "")).strip()
            if legacy_ip and not any(str(p.get("ip")) == legacy_ip for p in loaded_plugs):
                loaded_plugs.insert(
                    0,
                    {
                        "name": "",
                        "ip": legacy_ip,
                        "is_on": None,
                        "power_w": None,
                        "today_kwh": None,
                        "month_kwh": None,
                    },
                )

            self._plugs = loaded_plugs
            selected_ip = str(data.get("selected_ip", "")).strip() or legacy_ip
            self._refresh_dropdown_values(select_ip=selected_ip)
            self._rebuild_search_results()
            self.msg_var.set(f"Loaded config from {CONFIG_PATH}")
        except Exception as exc:
            self.msg_var.set(f"Failed to load config: {exc}")
            if not silent:
                messagebox.showerror("Config Error", f"Could not load config:\n{exc}")

    def _save_config(self) -> None:
        current_ip = self._extract_ip_from_text(self.ip_var.get())
        current_name = self.label_var.get().strip()
        email = self.email_var.get().strip()
        password = self.password_var.get()

        if current_ip:
            existing = self._find_plug_by_ip(current_ip)
            if existing is not None:
                if current_name:
                    existing["name"] = current_name
            else:
                self._plugs.append(
                    {
                        "name": current_name,
                        "ip": current_ip,
                        "is_on": self._is_on,
                        "power_w": self._power_w,
                        "today_kwh": self._today_kwh,
                        "month_kwh": self._month_kwh,
                    }
                )

        keyring_saved = False
        if email and password:
            keyring_saved = self._save_password_to_keyring(email, password)

        serializable_plugs = [
            {
                "name": str(p.get("name", "")).strip(),
                "ip": str(p.get("ip", "")).strip(),
                "is_on": p.get("is_on") if isinstance(p.get("is_on"), bool) else None,
                "power_w": _as_float(p.get("power_w")),
                "today_kwh": _as_float(p.get("today_kwh")),
                "month_kwh": _as_float(p.get("month_kwh")),
            }
            for p in self._plugs
            if str(p.get("ip", "")).strip()
        ]

        payload = {
            "selected_ip": current_ip,
            "ip": current_ip,
            "plugs": serializable_plugs,
            "email": email,
            "hide_tray_notice": self._hide_tray_notice,
        }
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(CONFIG_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self._refresh_dropdown_values(select_ip=current_ip)
            if keyring_saved:
                self.msg_var.set(f"Saved config to {CONFIG_PATH} (password in OS keyring)")
            else:
                self.msg_var.set(
                    f"Saved config to {CONFIG_PATH} (password kept in memory only; keyring unavailable)"
                )
        except Exception as exc:
            self.msg_var.set(f"Failed to save config: {exc}")
            messagebox.showerror("Config Error", f"Could not save config:\n{exc}")

    def _set_controls_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for btn in self._buttons:
            btn.configure(state=state)
        self.ip_combo.configure(state="normal" if enabled else "disabled")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._set_controls_enabled(not busy)
        if busy:
            self.msg_var.set("Communicating with plug...")
        self._sync_tray_state()

    def _get_config(self) -> DeviceConnectConfiguration | None:
        host = self._extract_ip_from_text(self.ip_var.get())
        email = self.email_var.get().strip()
        password = self.password_var.get()

        if not host or not email or not password:
            self.show_window()
            messagebox.showwarning("Missing Fields", "Please enter IP address, email, and password.")
            return None

        return DeviceConnectConfiguration(
            host=host,
            credentials=AuthCredential(email, password),
        )

    def _start_action(self, action: str) -> None:
        config = self._get_config()
        if config is None:
            return

        target_ip = config.host
        self._active_ip = target_ip
        self._set_busy(True)
        future = asyncio.run_coroutine_threadsafe(self._perform_action(config, action), self._loop)

        def on_done(fut: asyncio.Future) -> None:
            try:
                status = fut.result()
                self.root.after(0, self._on_success, action, target_ip, status)
            except Exception as exc:
                self.root.after(0, self._on_error, str(exc))

        future.add_done_callback(on_done)

    async def _perform_action(
        self, config: DeviceConnectConfiguration, action: str
    ) -> dict[str, object]:
        device = await connect(config)
        if device is None:
            raise ConnectionError(
                f"Failed to connect to {config.host}. Verify the IP address, "
                "Tapo credentials, and that the plug is reachable on the local network."
            )

        try:
            if not isinstance(device, TapoPlug):
                raise TypeError(f"Expected a TapoPlug, got {type(device).__name__}")

            await device.update()

            if action == "on":
                await device.turn_on()
                await device.update()
            elif action == "off":
                await device.turn_off()
                await device.update()

            raw = device.raw_state or {}
            is_on = bool(raw["device_on"]) if "device_on" in raw else None
            energy = _extract_energy_metrics(device)
            return {
                "is_on": is_on,
                "power_w": energy["power_w"],
                "today_kwh": energy["today_kwh"],
                "month_kwh": energy["month_kwh"],
            }
        finally:
            client = getattr(device, "client", None)
            if client is not None and hasattr(client, "close"):
                await client.close()

    def _start_power_cycle(self) -> None:
        if self._busy or self._toggling_all or self._polling_all:
            return

        config = self._get_config()
        if config is None:
            return

        target_ip = config.host
        self._active_ip = target_ip
        self._set_busy(True)
        self.msg_var.set(f"Power cycling {target_ip}: turning OFF...")

        future = asyncio.run_coroutine_threadsafe(
            self._power_cycle_plug(config, target_ip, POWER_CYCLE_DELAY_SECONDS),
            self._loop,
        )

        def on_done(fut: asyncio.Future) -> None:
            try:
                status = fut.result()
                self.root.after(0, self._on_success, "cycle", target_ip, status)
            except Exception as exc:
                self.root.after(0, self._on_error, str(exc))

        future.add_done_callback(on_done)

    async def _close_device_client(self, device: object | None) -> None:
        if device is None:
            return
        client = getattr(device, "client", None)
        if client is not None and hasattr(client, "close"):
            try:
                await client.close()
            except Exception:
                pass

    async def _power_cycle_plug(
        self, config: DeviceConnectConfiguration, target_ip: str, delay_seconds: int
    ) -> dict[str, object]:
        device = await connect(config)
        if device is None:
            raise ConnectionError(
                f"Failed to connect to {config.host}. Verify the IP address, "
                "Tapo credentials, and that the plug is reachable on the local network."
            )

        try:
            if not isinstance(device, TapoPlug):
                raise TypeError(f"Expected a TapoPlug, got {type(device).__name__}")

            await device.update()
            await device.turn_off()
            await device.update()

            raw_off = device.raw_state or {}
            off_state = bool(raw_off["device_on"]) if "device_on" in raw_off else False
            off_energy = _extract_energy_metrics(device)
            self.root.after(
                0,
                self._update_mid_cycle_state,
                target_ip,
                {
                    "is_on": off_state,
                    "power_w": off_energy["power_w"],
                    "today_kwh": off_energy["today_kwh"],
                    "month_kwh": off_energy["month_kwh"],
                },
            )
        finally:
            await self._close_device_client(device)

        for remaining in range(delay_seconds, 0, -1):
            self.root.after(
                0,
                self.msg_var.set,
                f"Plug {target_ip} is OFF. Turning back ON in {remaining}s...",
            )
            await asyncio.sleep(1)

        device = await connect(config)
        if device is None:
            raise ConnectionError(
                f"Failed to reconnect to {config.host} after {delay_seconds}s power-cycle delay."
            )

        try:
            if not isinstance(device, TapoPlug):
                raise TypeError(f"Expected a TapoPlug, got {type(device).__name__}")

            await device.update()
            await device.turn_on()
            await device.update()

            raw_on = device.raw_state or {}
            on_state = bool(raw_on["device_on"]) if "device_on" in raw_on else None
            on_energy = _extract_energy_metrics(device)
            return {
                "is_on": on_state,
                "power_w": on_energy["power_w"],
                "today_kwh": on_energy["today_kwh"],
                "month_kwh": on_energy["month_kwh"],
            }
        finally:
            await self._close_device_client(device)

    def _update_mid_cycle_state(self, target_ip: str, status: dict[str, object]) -> None:
        self._store_status_on_plug(target_ip, status)
        if self._extract_ip_from_text(self.ip_var.get()) == target_ip:
            self._apply_plug_metrics_to_active(status)
        self._update_state_label()
        self._rebuild_all_plugs_rows()
        self._sync_tray_state()

    def _on_success(self, action: str, target_ip: str, status: dict[str, object]) -> None:
        self._store_status_on_plug(target_ip, status)

        current_ip = self._extract_ip_from_text(self.ip_var.get())
        if current_ip == target_ip:
            self._apply_plug_metrics_to_active(status)

        self._set_busy(False)
        self._update_state_label()
        self._rebuild_all_plugs_rows()

        verb_map = {
            "on": f"Turned plug {target_ip} ON.",
            "off": f"Turned plug {target_ip} OFF.",
            "status": f"Refreshed status for {target_ip}.",
            "cycle": f"Power cycled plug {target_ip} (back ON after {POWER_CYCLE_DELAY_SECONDS}s).",
        }
        self.msg_var.set(verb_map.get(action, "Done."))
        self._sync_tray_state()

    def _on_error(self, error_text: str) -> None:
        self._set_busy(False)
        self.msg_var.set(f"Error: {error_text}")
        self.show_window()
        messagebox.showerror("Tapo Error", error_text)


def main() -> None:
    root = tk.Tk(className="TapoPlugController")
    app = TapoPlugApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()