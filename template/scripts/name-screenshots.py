"""Renames exported test attachments to the names given in the tests, and removes everything else."""
import json
import pathlib
import re
import sys

folder = pathlib.Path(sys.argv[1])
manifest = folder / "manifest.json"
keep = set()
for test in json.loads(manifest.read_text()):
    for item in test["attachments"]:
        source = folder / item["exportedFileName"]
        match = re.match(r"((?:readme-)?\d+-[a-z-]+)", item["suggestedHumanReadableName"])
        if match and source.suffix == ".png" and source.exists():
            keep.add(source.rename(folder / f"{match.group(1).rstrip('-')}.png").name)
for file in folder.iterdir():
    if file.name not in keep:
        file.unlink()
print("Screenshots:", ", ".join(sorted(keep)))
