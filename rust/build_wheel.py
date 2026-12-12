"""Build one Linux wheel with the Python interface and Cargo's native library.

Run from the repository root with uv and wheel. The portable wheel can
still be built with uv build, on any machine without a Rust toolchain.
"""

import json
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from tempfile import TemporaryDirectory

from wheel.wheelfile import WheelFile


def dependency_notices(packages):
    """Collect the original notices for the dependencies in the locked build."""
    notices = []
    for package in sorted(packages, key=lambda p: (p["name"], p["version"])):
        if package["source"] is None:
            continue
        root = Path(package["manifest_path"]).parent
        name = f"{package['name']} {package['version']}"
        if "MIT" not in package["license"]:
            raise ValueError(f"Review license for {name}")
        files = sorted(root.glob("LICENSE-MIT*")) or [root / "LICENSE"]
        files += sorted(root.glob("LICENSE-UNICODE*"))
        notices.append(name)
        notices.extend(path.read_text(encoding="utf-8").strip() for path in files)
    return "\n\n".join(notices) + "\n"


def build(directory: Path):
    """Use the portable build as the single source of package contents and metadata."""
    subprocess.run(["uv", "build", "--wheel", "--out-dir", directory], check=True)
    [portable] = directory.glob("panformal-*-py3-none-any.whl")
    tree = directory / "unpacked"
    with WheelFile(portable) as archive:
        archive.extractall(tree)

    subprocess.run(["cargo", "build", "--release", "--locked", "--lib"], check=True)
    info = json.loads(
        subprocess.check_output(["cargo", "metadata", "--format-version=1", "--locked"])
    )
    package = tree / "panformal"
    shutil.copy2(Path(info["target_directory"]) / "release/libpanformal.so", package)
    (package / "RUST-LICENSES.txt").write_text(
        dependency_notices(info["packages"]), encoding="utf-8"
    )

    # ctypes uses a C ABI independent of the CPython minor version.
    platform = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    tag = f"py3-none-{platform}"
    [metadata] = tree.glob("*.dist-info/WHEEL")
    metadata.write_text(
        f"Wheel-Version: 1.0\nGenerator: panformal\nRoot-Is-Purelib: false\nTag: {tag}\n",
        encoding="ascii",
    )
    output = Path("dist") / portable.name.replace("py3-none-any", tag)
    output.parent.mkdir(exist_ok=True)
    # WheelFile rebuilds RECORD including hashes for the added files.
    with WheelFile(output, "w") as wheel:
        wheel.write_files(str(tree))
    print(output)


if __name__ == "__main__":
    if sys.platform != "linux":
        raise SystemExit("The bundled wheel currently targets Linux.")
    with TemporaryDirectory() as tmp:
        build(Path(tmp))
