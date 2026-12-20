"""Run one offline security check against a local export."""
import argparse
import csv
from email.errors import MessageError
import json
from pathlib import Path

from .mail_triage import detect as mail
from .sign_in_watch import detect as logins
from .file_burst import detect as files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="name", required=True)
    for name, module, threshold, seconds, example in [
        ("mail", mail, None, None, "sample.eml"),
        ("signins", logins, 5, 600, "sample.csv"),
        ("files", files, 8, 60, "sample.csv"),
    ]:
        command = commands.add_parser(name)
        command.add_argument("path", nargs="?", type=Path)
        command.set_defaults(scan=module.scan, example=Path(module.__file__).with_name(example))
        if threshold:
            command.add_argument("--threshold", type=int, default=threshold)
            command.add_argument("--seconds", type=int, default=seconds)
        command.add_argument("--fail-on-alert", action="store_true")
    args = parser.parse_args(argv)
    params = {} if args.name == "mail" else {"threshold": args.threshold, "seconds": args.seconds}
    try:
        alerts = args.scan(args.path or args.example, **params)
    except (OSError, ValueError, OverflowError, csv.Error, MessageError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps({"tool": args.name, "sample": args.path is None, "settings": params,
                      "alerts": alerts}, indent=2))
    return int(args.fail_on_alert and bool(alerts))


if __name__ == "__main__":
    raise SystemExit(main())
