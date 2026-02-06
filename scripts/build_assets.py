#!/usr/bin/env python3
"""
Asset minification script for the Verifiable Procurement Demo.

Minifies CSS and JavaScript files for production deployment.

Usage:
    python scripts/build_assets.py
    python scripts/build_assets.py --output-dir dist/static

Requirements:
    pip install cssmin jsmin
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def minify_css(input_path: Path, output_path: Path) -> int:
    """Minify a CSS file.

    Args:
        input_path: Path to source CSS file.
        output_path: Path to write minified CSS.

    Returns:
        Bytes saved by minification.
    """
    try:
        import cssmin
    except ImportError:
        print("Warning: cssmin not installed, copying CSS without minification")
        shutil.copy(input_path, output_path)
        return 0

    with open(input_path, "r", encoding="utf-8") as f:
        css_content = f.read()

    original_size = len(css_content.encode("utf-8"))
    minified = cssmin.cssmin(css_content)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(minified)

    minified_size = len(minified.encode("utf-8"))
    return original_size - minified_size


def minify_js(input_path: Path, output_path: Path) -> int:
    """Minify a JavaScript file.

    Args:
        input_path: Path to source JS file.
        output_path: Path to write minified JS.

    Returns:
        Bytes saved by minification.
    """
    try:
        import jsmin
    except ImportError:
        print("Warning: jsmin not installed, copying JS without minification")
        shutil.copy(input_path, output_path)
        return 0

    with open(input_path, "r", encoding="utf-8") as f:
        js_content = f.read()

    original_size = len(js_content.encode("utf-8"))
    minified = jsmin.jsmin(js_content)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(minified)

    minified_size = len(minified.encode("utf-8"))
    return original_size - minified_size


def main():
    parser = argparse.ArgumentParser(
        description="Minify CSS and JavaScript assets for production"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "web" / "static" / "dist",
        help="Output directory for minified files",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=PROJECT_ROOT / "web" / "static",
        help="Source directory containing CSS and JS files",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print detailed information",
    )
    args = parser.parse_args()

    source_dir = args.source_dir
    output_dir = args.output_dir

    # Create output directories
    (output_dir / "css").mkdir(parents=True, exist_ok=True)
    (output_dir / "js").mkdir(parents=True, exist_ok=True)

    total_saved = 0
    files_processed = 0

    # Process CSS files
    css_dir = source_dir / "css"
    if css_dir.exists():
        for css_file in css_dir.glob("*.css"):
            if css_file.name.endswith(".min.css"):
                continue  # Skip already minified
            output_path = output_dir / "css" / css_file.name.replace(".css", ".min.css")
            saved = minify_css(css_file, output_path)
            total_saved += saved
            files_processed += 1
            if args.verbose:
                print(f"  {css_file.name} -> {output_path.name} (saved {saved:,} bytes)")

    # Process JS files
    js_dir = source_dir / "js"
    if js_dir.exists():
        for js_file in js_dir.glob("*.js"):
            if js_file.name.endswith(".min.js"):
                continue  # Skip already minified
            output_path = output_dir / "js" / js_file.name.replace(".js", ".min.js")
            saved = minify_js(js_file, output_path)
            total_saved += saved
            files_processed += 1
            if args.verbose:
                print(f"  {js_file.name} -> {output_path.name} (saved {saved:,} bytes)")

    print(f"Processed {files_processed} files, saved {total_saved:,} bytes total")
    print(f"Output directory: {output_dir}")


if __name__ == "__main__":
    main()
