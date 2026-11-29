#!/usr/bin/env python3
"""Nightly config backup: SSH to every device over the VPN, upload to versioned S3.

Runs on the monitoring EC2 host (systemd timer -> `docker compose run config-backup`).
AWS credentials come from the instance role; device credentials from SSM via .env.

Only uploads when the config really changed (volatile lines such as timestamps are ignored),
so every S3 object version is a real change and `aws s3api list-object-versions` reads as
a change history.

Env: BACKUP_BUCKET, AWS_REGION, DEVICE_USERNAME, DEVICE_PASSWORD, DEVICES_FILE
Exit code: 0 all devices backed up, 1 at least one failed (the systemd unit shows failed).
"""
import hashlib
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("config-backup")

PLATFORMS = {
    "ios_xe": {"netmiko": "cisco_xe", "command": "show running-config"},
    "vrp": {"netmiko": "huawei_vrpv8", "command": "display current-configuration"},
}

# Lines that change without anyone changing the config
VOLATILE = [
    re.compile(r"^! Last configuration change at .*$", re.M),
    re.compile(r"^! NVRAM config last updated at .*$", re.M),
    re.compile(r"^Building configuration\.\.\.$", re.M),
    re.compile(r"^Current configuration : \d+ bytes$", re.M),
    re.compile(r"^ntp clock-period \d+$", re.M),
    re.compile(r"^!Software Version .*$", re.M),
    re.compile(r"^!Last configuration was (updated|saved) at .*$", re.M),
]


def normalise(config):
    for pattern in VOLATILE:
        config = pattern.sub("", config)
    return "\n".join(line.rstrip() for line in config.strip().splitlines()) + "\n"


def fingerprint(config):
    return hashlib.sha256(normalise(config).encode()).hexdigest()


def fetch_config(device, username, password):
    from netmiko import ConnectHandler

    spec = PLATFORMS[device["platform"]]
    conn = ConnectHandler(device_type=spec["netmiko"], host=device["ip"], username=username,
                          password=password, conn_timeout=30, fast_cli=False)
    try:
        return conn.send_command(spec["command"], read_timeout=120)
    finally:
        conn.disconnect()


def upload_if_changed(s3, bucket, device, config):
    key = f"configs/{device['name']}.cfg"
    digest = fingerprint(config)
    try:
        head = s3.head_object(Bucket=bucket, Key=key)
        if head.get("Metadata", {}).get("sha256") == digest:
            log.info("%s unchanged, not uploading", device["name"])
            return False
    except s3.exceptions.ClientError as exc:
        if exc.response["Error"]["Code"] not in ("404", "NoSuchKey"):
            raise
    s3.put_object(
        Bucket=bucket, Key=key, Body=config.encode(), ContentType="text/plain",
        ServerSideEncryption="AES256",
        Metadata={"sha256": digest, "platform": device["platform"], "source": "nightly",
                  "taken-at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
    )
    log.info("%s changed, uploaded new version of s3://%s/%s", device["name"], bucket, key)
    return True


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import boto3

    bucket = os.environ["BACKUP_BUCKET"]
    s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION"))
    devices = json.loads(Path(os.environ.get("DEVICES_FILE", "/config/devices.json")).read_text())
    user, password = os.environ["DEVICE_USERNAME"], os.environ["DEVICE_PASSWORD"]

    failed = []
    for device in devices:
        try:
            upload_if_changed(s3, bucket, device, fetch_config(device, user, password))
        except Exception as exc:  # keep going, report at the end
            log.error("%s backup failed: %s", device["name"], exc)
            failed.append(device["name"])

    log.info("backup finished: %d ok, %d failed %s", len(devices) - len(failed), len(failed), failed or "")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
