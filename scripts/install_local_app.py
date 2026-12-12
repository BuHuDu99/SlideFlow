"""Install a verified local build after the installed app has exited."""

from __future__ import annotations

import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


BUNDLE_ID = "com.buihuuduc.slideflow"
APPLICATION = Path("/Applications/SlideFlow.app")


def bundle_id(app: Path) -> str | None:
    with (app / "Contents" / "Info.plist").open("rb") as info:
        return plistlib.load(info).get("CFBundleIdentifier")


def verify_bundle(app: Path) -> None:
    if bundle_id(app) != BUNDLE_ID:
        raise ValueError("Đây không phải gói ứng dụng SlideFlow.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=True)


def require_stopped(app: Path) -> None:
    executable = str(app / "Contents" / "MacOS" / "SlideFlow")
    commands = subprocess.check_output(["/bin/ps", "-axo", "comm="], text=True)
    if any(line.strip() == executable for line in commands.splitlines()):
        raise RuntimeError("Hãy hoàn tất tác vụ rồi thoát hẳn SlideFlow bằng ⌘Q trước khi cài.")


def install_app(source: Path, destination: Path = APPLICATION) -> None:
    verify_bundle(source)
    require_stopped(destination)
    if destination.is_symlink() or (destination.exists() and bundle_id(destination) != BUNDLE_ID):
        raise ValueError("Vị trí cài đặt đang chứa một ứng dụng khác.")

    temporary = Path(tempfile.mkdtemp(prefix=".slideflow-install-", dir=destination.parent))
    staged = temporary / "SlideFlow.app"
    backup = temporary / "Previous.app"
    verified = False
    try:
        subprocess.run(["/usr/bin/ditto", str(source), str(staged)], check=True)
        verify_bundle(staged)
        require_stopped(destination)
        try:
            if destination.exists():
                destination.rename(backup)
            staged.rename(destination)
            verify_bundle(destination)
            verified = True
        except BaseException:
            if not staged.exists() and destination.exists():
                destination.rename(staged)
            if backup.exists() and not destination.exists():
                backup.rename(destination)
            raise
    finally:
        if backup.exists() and not verified:
            print(f"Bản SlideFlow trước nằm tại {backup}", file=sys.stderr)
        else:
            shutil.rmtree(temporary)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Cách dùng: install_local_app.py đường_dẫn/SlideFlow.app")
    try:
        install_app(Path(sys.argv[1]))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None
    print(f"Đã cài {APPLICATION}")


if __name__ == "__main__":
    main()
