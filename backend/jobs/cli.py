"""Explicit private bucket initialization; does not initialize users or change existing credentials."""

import argparse

from backend.sources.storage import ObjectStorage, StorageUnavailable
from shared.common.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init-storage"])
    parser.parse_args()
    try:
        ObjectStorage(get_settings()).initialize()
    except StorageUnavailable:
        parser.exit(1, "Storage initialization failed. Verify endpoint and credentials; no secrets printed.\n")
    print("Private document bucket exists. No public bucket policy or anonymous access was enabled.")


if __name__ == "__main__":
    main()
