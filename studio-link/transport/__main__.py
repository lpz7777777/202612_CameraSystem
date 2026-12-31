"""Machine-readable enumeration only. Device instance IDs can contain serials."""
import argparse
import json
import sys
from . import WpdError, enumerate_devices

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("--backend", choices=["wpd", "wia"], default="wpd")
args = cli.parse_args()
try:
    print(json.dumps({"backend": args.backend, "devices": enumerate_devices(backend=args.backend)}))
except WpdError as exc:
    print(json.dumps({"backend": args.backend, "error": str(exc)}))
    sys.exit(1)
