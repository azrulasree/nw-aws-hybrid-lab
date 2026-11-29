"""netcheck: pre/post-change network checks for the hybrid lab.

    python -m netcheck pre  --inventory ../ansible/inventory.yml --out-dir ../reports/CHG-1
    <make the change>
    python -m netcheck post --inventory ../ansible/inventory.yml --out-dir ../reports/CHG-1

`post` diffs against `pre` and exits non-zero if anything regressed, so it can gate an
Ansible run (see ansible/playbooks/change.yml).
"""
__version__ = "1.0.0"
