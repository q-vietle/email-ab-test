"""Fetch the browsing data (OTTO recsys dataset, train split, byte prefix).

The OTTO dataset is real, anonymised click / cart / order data from otto.de
(4 weeks starting 2022-08-01, Europe/Berlin), released by OTTO under CC BY 4.0.
The official download is on Kaggle and needs an account. This script reads a
byte prefix of a public Hugging Face mirror of the official train archive
instead, pinned to one commit, and checks the SHA-256 of the bytes it gets.

Only the first PREFIX_BYTES of the archive are downloaded. The archive is a
zip file with one deflate member, so a prefix can be inflated as a stream
(see otto_journey.py). The prefix holds the users whose first event is earliest.

The raw file is not committed (see .gitignore). data/SOURCES.md records the
URL, licence, retrieval date and SHA-256.

Usage:  python src/fetch_otto.py [--force]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

MIRROR_COMMIT = "f76af96fbcd24ee3bc18c3d9191a33e3f445376e"
URL = (
    "https://huggingface.co/datasets/hazemessam/otto-recsys/resolve/"
    f"{MIRROR_COMMIT}/train.jsonl"
)
PREFIX_BYTES = 448 * 1024 * 1024  # 469,762,048 bytes of a 2,000,011,295-byte archive
OUT_FILE = RAW_DIR / "otto_train_zip_prefix_448MiB.bin"
META_FILE = RAW_DIR / "otto_train_zip_prefix_448MiB.meta.json"
# SHA-256 of the prefix as first retrieved on 2026-12-20 (see data/SOURCES.md).
EXPECTED_SHA256 = "c8a731c07d6a1aabd7f3eda9865e13b4cf851aee220a3729430a891c6b3194ad"
USER_AGENT = "Mozilla/5.0 (compatible; generic-data-fetch/1.0)"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        URL,
        headers={"User-Agent": USER_AGENT, "Range": f"bytes=0-{PREFIX_BYTES - 1}"},
    )
    tmp = OUT_FILE.with_suffix(".part")
    n = 0
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
        if resp.status != 206:
            raise RuntimeError(f"expected HTTP 206 (partial content), got {resp.status}")
        while True:
            block = resp.read(1 << 20)
            if not block:
                break
            out.write(block)
            n += len(block)
    if n != PREFIX_BYTES:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"expected {PREFIX_BYTES} bytes, got {n}")
    tmp.replace(OUT_FILE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="download again even if the file exists")
    args = ap.parse_args()

    if OUT_FILE.exists() and not args.force:
        print(f"[fetch] {OUT_FILE.relative_to(ROOT)} already present, not downloading again")
    else:
        print(f"[fetch] downloading first {PREFIX_BYTES:,} bytes of the OTTO train archive")
        download()
        META_FILE.write_text(
            json.dumps(
                {
                    "url": URL,
                    "byte_range": f"0-{PREFIX_BYTES - 1}",
                    "bytes": PREFIX_BYTES,
                    "retrieved_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    digest = sha256_of(OUT_FILE)
    print(f"[fetch] sha256 = {digest}")
    if EXPECTED_SHA256 != "TO_BE_FILLED" and digest != EXPECTED_SHA256:
        print(
            "[fetch] ERROR: SHA-256 differs from the value recorded in data/SOURCES.md. "
            "The mirror may have changed. The analysis is not run on unverified bytes.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
