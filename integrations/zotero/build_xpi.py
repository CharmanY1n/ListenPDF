import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the ListenPDF Zotero XPI.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    source = Path(__file__).resolve().parent
    manifest = (source / "manifest.json").read_bytes()
    bootstrap = (source / "bootstrap.js").read_bytes()
    metadata = json.loads(manifest)
    zotero = metadata["applications"]["zotero"]
    update_url = urlsplit(zotero.get("update_url", ""))
    if update_url.scheme != "https" or not update_url.hostname:
        parser.error("Zotero requires applications.zotero.update_url with an HTTPS address.")
    version = metadata["version"]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    destination = args.output_dir / f"ListenPDF-Zotero-{version}.xpi"
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", manifest)
        archive.writestr("bootstrap.js", bootstrap)
    print(destination.resolve())


if __name__ == "__main__":
    main()
