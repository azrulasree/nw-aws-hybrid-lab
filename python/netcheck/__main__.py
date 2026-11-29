"""CLI. Exit codes: 0 = OK, 1 = findings at or above --fail-on, 2 = usage / missing pre-check."""
import argparse
import json
import sys
from pathlib import Path

from . import collect, compare, inventory, report


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)


def _exit_code(findings, fail_on):
    threshold = compare.SEVERITY_ORDER[fail_on]
    return 1 if any(compare.SEVERITY_ORDER[f.severity] <= threshold for f in findings) else 0


def _print(findings, header):
    print(header)
    if not findings:
        print("  no findings")
    for f in findings:
        print(f"  [{f.severity:<8}] {f.device:<12} {f.check:<12} {f.message}")


def _verdict(findings):
    return compare.worst([f for f in findings if f.severity != compare.INFO]) or "OK"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="netcheck", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_text in [("check", "one-off health check"),
                            ("pre", "snapshot before a change"),
                            ("post", "snapshot after a change and compare with pre")]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--inventory", required=True, help="Ansible YAML inventory")
        p.add_argument("--out-dir", default="reports/latest")
    d = sub.add_parser("diff", help="compare two saved snapshots offline")
    d.add_argument("pre")
    d.add_argument("post")
    d.add_argument("--out-dir", default="reports/diff")
    for p in sub.choices.values():
        p.add_argument("--fail-on", choices=[compare.CRITICAL, compare.WARNING], default=compare.CRITICAL)

    args = ap.parse_args(argv)
    out_dir = Path(args.out_dir)

    if args.cmd == "diff":
        pre = json.loads(Path(args.pre).read_text())
        post = json.loads(Path(args.post).read_text())
    else:
        hosts = inventory.load_hosts(args.inventory)
        if not hosts:
            print("No network devices found in the inventory", file=sys.stderr)
            return 2
        snap = collect.collect(hosts)
        _write(out_dir / f"{args.cmd}.json", json.dumps(snap, indent=2))

        if args.cmd in ("check", "pre"):
            findings = compare.health(snap)
            _print(findings, f"{args.cmd}: {len(hosts)} devices, snapshot -> {out_dir / (args.cmd + '.json')}")
            _write(out_dir / f"{args.cmd}.html",
                   report.render(f"Health check ({args.cmd})", snap["taken_at"], snap, findings, _verdict(findings)))
            # A pre-check only records the baseline; it fails only if a device is unreachable
            if args.cmd == "pre":
                return 1 if any(f.check == "reachability" for f in findings) else 0
            return _exit_code(findings, args.fail_on)

        pre_path = out_dir / "pre.json"
        if not pre_path.exists():
            print(f"No pre-check found at {pre_path}; run `netcheck pre` first", file=sys.stderr)
            return 2
        pre, post = json.loads(pre_path.read_text()), snap

    findings = compare.compare(pre, post)
    _print(findings, f"post vs pre: {pre['taken_at']} -> {post['taken_at']}")
    html = report.render("Pre/post change comparison", f"{pre['taken_at']} → {post['taken_at']}",
                         post, findings, _verdict(findings), pre=pre)
    _write(out_dir / "report.html", html)
    print(f"report -> {out_dir / 'report.html'}")
    return _exit_code(findings, args.fail_on)


if __name__ == "__main__":
    sys.exit(main())
