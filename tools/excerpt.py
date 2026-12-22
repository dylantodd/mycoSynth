"""Extract or check the included excerpt against a local copy of the Zenodo ZIP."""
import argparse
import csv
import hashlib
import io
import math
from pathlib import Path
from zipfile import ZipFile

ARCHIVE_SHA256 = "8e9906c9a57d76d05a95f5f4655471582ccb8e25ea163ec6543b82858609f894"
BUNDLED = Path(__file__).resolve().parents[1] / "data" / "split-gill.csv"
START, STOP = 11550, 11790  # data rows numbered from zero, header excluded


def extract(path):
    archive = path.read_bytes()
    if hashlib.sha256(archive).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Expected the original Schizophyllum commune.txt.zip from Zenodo 5790768")
    result = io.StringIO()
    writer = csv.writer(result, lineterminator="\n")
    writer.writerow(["time_s", "signal_mV"])
    with ZipFile(io.BytesIO(archive)) as z, z.open("Schizophyllum commune.txt") as member:
        rows = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig"), delimiter="\t")
        if next(rows)[0] != "Differential 1 - 2 Ave. (mV)":
            raise ValueError("Unexpected source channel or units")
        for index in range(STOP):
            row = next(rows)
            if index >= START:
                if not math.isfinite(float(row[0])):
                    raise ValueError(f"Missing value at source row {index}")
                # Nominal seconds from the documented 1 Hz rate. Keep exact text.
                writer.writerow([index, row[0]])
    return result.getvalue().encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, help="Write a new CSV instead of checking the bundled one")
    args = parser.parse_args()
    data = extract(args.archive)
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(data)
    elif data != BUNDLED.read_bytes():
        parser.error("Bundled data differs from the original archive excerpt")
    print(f"Verified archive and {STOP - START} samples, channel 1-2, nominal 1 Hz.")
