"""Generate binary PNG and multi-size ICO files from the shared text asset."""
from __future__ import annotations

import argparse
from pathlib import Path

from icon_assets import build_icon_files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("build-assets"))
    args = parser.parse_args()
    png_path, ico_path = build_icon_files(args.output_dir)
    print(f"Generated {png_path} and {ico_path}")


if __name__ == "__main__":
    main()
