"""Finds the simulator used for tests, or picks the newest iPhone and iOS to create one."""
import json
import re
import sys

data = json.load(sys.stdin)

if sys.argv[1] == "--new":
    def version(runtime):
        return [int(n) for n in runtime["version"].split(".")]

    runtime = max((r for r in data["runtimes"] if r["platform"] == "iOS" and r["isAvailable"]), key=version)
    supported = {d["identifier"] for d in runtime["supportedDeviceTypes"]}
    phones = [
        d for d in data["devicetypes"]
        if d["identifier"] in supported and re.fullmatch(r"iPhone \d+ Pro", d["name"])
    ]
    phone = max(phones, key=lambda d: int(re.search(r"\d+", d["name"]).group()))
    print(phone["identifier"], runtime["identifier"])
else:
    print(next((d["udid"] for group in data["devices"].values() for d in group if d["name"] == sys.argv[1]), ""))
