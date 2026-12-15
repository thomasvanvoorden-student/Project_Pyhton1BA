"""OS-muisbesturing via Linux /dev/uinput (werkt op Wayland, X11, tabbladen en games)."""

from __future__ import annotations

import fcntl
import os
import re
import struct
import subprocess
from pathlib import Path
from typing import Protocol

# Linux input event types & codes (uit <linux/input-event-codes.h>)
EV_SYN = 0x00
EV_KEY = 0x01
EV_REL = 0x02
EV_ABS = 0x03

SYN_REPORT = 0x00

BTN_LEFT = 0x110
BTN_RIGHT = 0x111

REL_X = 0x00
REL_Y = 0x01

ABS_X = 0x00
ABS_Y = 0x01

INPUT_PROP_DIRECT = 0x01

# Linux uinput constants (uit <linux/uinput.h>)
_UINPUT_IOCTL_BASE = ord("U")
_UINPUT_MAX_NAME_SIZE = 80
_BUS_USB = 0x03

# _IOC encoding voor x86_64/arm64 Linux
_IOC_NONE = 0
_IOC_WRITE = 1


def _ioc(direction: int, ioc_type: int, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (ioc_type << 8) | nr


def _io(ioc_type: int, nr: int) -> int:
    return _ioc(_IOC_NONE, ioc_type, nr, 0)


def _iow(ioc_type: int, nr: int, size: int) -> int:
    return _ioc(_IOC_WRITE, ioc_type, nr, size)


_STRUCT_INPUT_EVENT = struct.Struct("llHHi")  # timeval(sec, usec), type, code, value
_STRUCT_UINPUT_SETUP = struct.Struct(f"HHHH{_UINPUT_MAX_NAME_SIZE}sI")
_STRUCT_UINPUT_ABS_SETUP = struct.Struct("Hxxiiiiii")  # code, pad(2), value, min, max, fuzz, flat, res

UI_DEV_CREATE = _io(_UINPUT_IOCTL_BASE, 1)
UI_DEV_DESTROY = _io(_UINPUT_IOCTL_BASE, 2)
UI_DEV_SETUP = _iow(_UINPUT_IOCTL_BASE, 3, _STRUCT_UINPUT_SETUP.size)
UI_ABS_SETUP = _iow(_UINPUT_IOCTL_BASE, 4, _STRUCT_UINPUT_ABS_SETUP.size)
UI_SET_EVBIT = _iow(_UINPUT_IOCTL_BASE, 100, 4)
UI_SET_KEYBIT = _iow(_UINPUT_IOCTL_BASE, 101, 4)
UI_SET_RELBIT = _iow(_UINPUT_IOCTL_BASE, 102, 4)
UI_SET_ABSBIT = _iow(_UINPUT_IOCTL_BASE, 103, 4)
UI_SET_PROPBIT = _iow(_UINPUT_IOCTL_BASE, 110, 4)


def _detect_resolution_sysfs(drm_root: Path = Path("/sys/class/drm")) -> tuple[int, int] | None:
    """Lees de schermresolutie in pure Python uit Linux sysfs (/sys/class/drm)."""
    if not drm_root.is_dir():
        return None
    for modes_file in sorted(drm_root.glob("*/modes")):
        try:
            first_line = modes_file.read_text(encoding="utf-8").splitlines()[0].strip()
        except (OSError, IndexError):
            continue
        match = re.fullmatch(r"(\d+)x(\d+)", first_line)
        if match:
            w, h = int(match.group(1)), int(match.group(2))
            if w > 0 and h > 0:
                return w, h
    return None


def detect_screen_resolution(default: tuple[int, int] = (1920, 1080)) -> tuple[int, int]:
    """Detecteer de huidige schermresolutie (pure Python sysfs, met xrandr fallback)."""
    sysfs_res = _detect_resolution_sysfs()
    if sysfs_res is not None:
        return sysfs_res

    try:
        output = subprocess.check_output(
            ["xrandr", "--current"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        )
    except (OSError, subprocess.SubprocessError):
        return default

    match = re.search(r"current\s+(\d+)\s*x\s*(\d+)", output)
    if match:
        w, h = int(match.group(1)), int(match.group(2))
        if w > 0 and h > 0:
            return w, h
    return default


class MouseBackend(Protocol):
    """Interface voor een OS-muisbackend (echt of gemockt voor tests)."""

    def move_abs(self, x: int, y: int) -> None:
        ...

    def move_rel(self, dx: int, dy: int) -> None:
        ...

    def set_left_button(self, pressed: bool) -> None:
        ...

    def close(self) -> None:
        ...


def uinput_permission_help() -> str:
    """Geef duidelijke instructies als /dev/uinput geen schrijfrechten heeft."""
    return (
        "Geen schrijftoegang tot /dev/uinput.\n"
        "Op Ubuntu/Wayland is /dev/uinput standaard alleen voor root toegankelijk.\n\n"
        "Eenmalige installatie (aanbevolen, daarna werkt het zonder sudo):\n"
        "  sudo usermod -aG input $USER\n"
        "  echo 'KERNEL==\"uinput\", GROUP=\"input\", MODE=\"0660\"' | "
        "sudo tee /etc/udev/rules.d/99-uinput.rules\n"
        "  sudo udevadm control --reload-rules && sudo udevadm trigger\n"
        "  # Log daarna eenmaal uit en weer in (of herstart).\n\n"
        "Of test direct tijdelijk met:\n"
        "  sudo .venv/bin/python mouse_control.py"
    )


class UInputMouse:
    """Virtuele kernel-muis via Linux /dev/uinput (zonder externe C-dependencies)."""

    def __init__(
        self,
        screen_width: int,
        screen_height: int,
        device_name: str = "HandGrab Virtual Mouse",
        uinput_path: str = "/dev/uinput",
    ) -> None:
        if screen_width <= 0 or screen_height <= 0:
            raise ValueError("screen_width en screen_height moeten groter dan 0 zijn.")

        self.screen_width = screen_width
        self.screen_height = screen_height
        self._fd: int | None = None
        self._left_pressed = False

        try:
            fd = os.open(uinput_path, os.O_WRONLY | os.O_NONBLOCK)
        except PermissionError as exc:
            raise RuntimeError(uinput_permission_help()) from exc
        except OSError as exc:
            raise RuntimeError(
                f"Kon {uinput_path} niet openen ({exc}). "
                "Controleer of de kernelmodule 'uinput' geladen is (sudo modprobe uinput)."
            ) from exc

        self._fd = fd
        try:
            self._setup_device(fd, device_name)
        except OSError as exc:
            self.close()
            raise RuntimeError(f"Kon virtueel uinput-apparaat niet configureren: {exc}") from exc

    def _setup_device(self, fd: int, device_name: str) -> None:
        # Ondersteun knoppen, relatieve beweging (games) en absolute positie (desktop/tabbladen)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(fd, UI_SET_KEYBIT, BTN_LEFT)
        fcntl.ioctl(fd, UI_SET_KEYBIT, BTN_RIGHT)

        fcntl.ioctl(fd, UI_SET_EVBIT, EV_REL)
        fcntl.ioctl(fd, UI_SET_RELBIT, REL_X)
        fcntl.ioctl(fd, UI_SET_RELBIT, REL_Y)

        fcntl.ioctl(fd, UI_SET_EVBIT, EV_ABS)
        fcntl.ioctl(fd, UI_SET_ABSBIT, ABS_X)
        fcntl.ioctl(fd, UI_SET_ABSBIT, ABS_Y)
        fcntl.ioctl(fd, UI_SET_PROPBIT, INPUT_PROP_DIRECT)

        abs_x = _STRUCT_UINPUT_ABS_SETUP.pack(ABS_X, 0, 0, self.screen_width - 1, 0, 0, 0)
        abs_y = _STRUCT_UINPUT_ABS_SETUP.pack(ABS_Y, 0, 0, self.screen_height - 1, 0, 0, 0)
        fcntl.ioctl(fd, UI_ABS_SETUP, abs_x)
        fcntl.ioctl(fd, UI_ABS_SETUP, abs_y)

        encoded_name = device_name.encode("utf-8")[: _UINPUT_MAX_NAME_SIZE - 1]
        setup_pkt = _STRUCT_UINPUT_SETUP.pack(_BUS_USB, 0x1234, 0x5678, 1, encoded_name, 0)
        fcntl.ioctl(fd, UI_DEV_SETUP, setup_pkt)
        fcntl.ioctl(fd, UI_DEV_CREATE)

    def _emit_events(self, events: list[tuple[int, int, int]]) -> None:
        if self._fd is None:
            return
        payload = bytearray()
        for ev_type, code, value in events:
            payload.extend(_STRUCT_INPUT_EVENT.pack(0, 0, ev_type, code, int(value)))
        payload.extend(_STRUCT_INPUT_EVENT.pack(0, 0, EV_SYN, SYN_REPORT, 0))
        os.write(self._fd, bytes(payload))

    def move_abs(self, x: int, y: int) -> None:
        """Verplaats de OS-cursor naar absolute schermcoördinaten (x, y)."""
        cx = max(0, min(self.screen_width - 1, int(x)))
        cy = max(0, min(self.screen_height - 1, int(y)))
        self._emit_events([(EV_ABS, ABS_X, cx), (EV_ABS, ABS_Y, cy)])

    def move_rel(self, dx: int, dy: int) -> None:
        """Verplaats de OS-cursor relatief (dx, dy), ideaal voor 3D-games."""
        events: list[tuple[int, int, int]] = []
        if dx != 0:
            events.append((EV_REL, REL_X, int(dx)))
        if dy != 0:
            events.append((EV_REL, REL_Y, int(dy)))
        if events:
            self._emit_events(events)

    def set_left_button(self, pressed: bool) -> None:
        """Druk de linkermuisknop in of laat deze los (alleen bij statuswijziging)."""
        if pressed == self._left_pressed:
            return
        self._left_pressed = pressed
        self._emit_events([(EV_KEY, BTN_LEFT, 1 if pressed else 0)])

    def close(self) -> None:
        """Laat knoppen veilig los en vernietig het virtuele apparaat."""
        if self._fd is None:
            return
        try:
            if self._left_pressed:
                self.set_left_button(False)
        except OSError:
            pass
        try:
            fcntl.ioctl(self._fd, UI_DEV_DESTROY)
        except OSError:
            pass
        try:
            os.close(self._fd)
        finally:
            self._fd = None

    def __enter__(self) -> UInputMouse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
