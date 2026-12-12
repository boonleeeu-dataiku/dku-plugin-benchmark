"""Print LAYER_C_OUT/results.json as Markdown for the workflow's job summary."""
import json
import os
import sys

path = os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("LAYER_C_OUT", "."), "results.json")
if not os.path.exists(path):
    print("No Layer C results recorded.")
    sys.exit(0)
with open(path) as f:
    data = json.load(f)


def show(v):
    if isinstance(v, float):
        return "%.4g" % v
    if isinstance(v, list):
        return "[%s]" % ", ".join(show(x) for x in v[:40]) + (" ..." if len(v) > 40 else "")
    if isinstance(v, tuple):
        return "(%s)" % ", ".join(show(x) for x in v)
    return str(v)


print("## Layer C measurements\n")
for section, values in sorted(data.items()):
    print("**%s**\n" % section)
    print("| | |\n|---|---|")
    for k, v in sorted(values.items()):
        print("| %s | %s |" % (k, show(v)))
    print()
