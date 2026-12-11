"""Fetch the public datasets used in this repo into data/.

Add an entry to SOURCES for each dataset: a local file name, the URL it
comes from, and its license. Only public or synthetic data belongs here.
"""

from pathlib import Path
from urllib.request import urlretrieve

DATA_DIR = Path(__file__).resolve().parent

# file name -> (url, license)
SOURCES: dict[str, tuple[str, str]] = {
    # "example.csv": ("https://example.org/example.csv", "CC BY 4.0"),
}


def main() -> None:
    if not SOURCES:
        print("No data sources listed yet.")
        return
    for name, (url, license_) in SOURCES.items():
        target = DATA_DIR / name
        if target.exists():
            print(f"skip  {name} (already downloaded)")
            continue
        print(f"fetch {name} from {url} ({license_})")
        urlretrieve(url, target)


if __name__ == "__main__":
    main()
