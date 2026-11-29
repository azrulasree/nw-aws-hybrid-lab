"""pytest monitoring/backup  -- no AWS or devices needed."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("backup_configs", Path(__file__).with_name("backup_configs.py"))
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)

IOS_A = """Building configuration...

Current configuration : 4120 bytes
!
! Last configuration change at 10:01:22 MYT Fri Nov 29 2026 by admin
!
version 17.9
hostname edge-csr1
ntp clock-period 17179738
"""
IOS_B = IOS_A.replace("10:01:22", "23:59:01").replace("4120", "4133").replace("17179738", "17179801")


def test_volatile_lines_do_not_change_fingerprint():
    assert backup.fingerprint(IOS_A) == backup.fingerprint(IOS_B)


def test_real_change_changes_fingerprint():
    assert backup.fingerprint(IOS_A) != backup.fingerprint(IOS_A.replace("edge-csr1", "edge-csr2"))
