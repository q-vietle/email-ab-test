"""Download the Hillstrom e-mail experiment and check that it is the expected file.

The original link on minethatdata.com serves the same file as Kaggle and GitHub copies.
Two GitHub copies at fixed commits are used here because they need no login.
"""
import hashlib
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data" / "raw" / "hillstrom.csv"
SHA256 = "6bc722432a50a7e42747cd60f4213c0d7c038b01ede7fc00e490366d9cd984b9"  # of the text with LF line ends, no trailing newline
URLS = [
    "https://raw.githubusercontent.com/nadhifspaer/uplift-modeling-hillstrom/"
    "46684c68a361c8718dc52e3940fb2d5fe150bf1d/data/hillstrom_email_data.csv",
    "https://raw.githubusercontent.com/kietxuan/hillstrom-email-uplift/dbbaa8bb2a29e7807e3829ddf3bae1dfb0e0b66e/"
    "data/raw/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv",
]


def normalised(raw: bytes) -> bytes:
    return raw.replace(b"\r\n", b"\n").rstrip()


def main() -> None:
    for url in URLS:
        try:
            data = normalised(urlopen(url, timeout=60).read())
        except OSError as error:
            print("could not read", url, error)
            continue
        if hashlib.sha256(data).hexdigest() != SHA256:
            print("unexpected content at", url)
            continue
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_bytes(data + b"\n")
        print("saved", TARGET)
        return
    raise SystemExit("No source returned the expected file.")


if __name__ == "__main__":
    main()
