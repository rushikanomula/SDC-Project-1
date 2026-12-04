#!/bin/bash
set -u
set -o pipefail
cd "$(dirname "$0")" || exit 1
umask 077
log="mysql-verification.txt"
verify_desk() {
    local python_bin
    if [[ -x .venv/bin/python ]]; then
        python_bin=.venv/bin/python
    else
        command -v python3 >/dev/null || { echo "Install Python 3 before running the check."; return 1; }
        python3 -m venv .venv || return 1
        python_bin=.venv/bin/python
    fi
    echo "Reversal Desk native MySQL verification"
    date
    "$python_bin" --version
    "$python_bin" -m pip install --disable-pip-version-check -r requirements.txt || return 1
    "$python_bin" -u checks/verify_workflow.py
}
verify_desk 2>&1 | tee "$log"
result=$?
if [[ "$result" -eq 0 ]]; then
    echo "Verification passed. Results are in $PWD/$log"
else
    echo "Verification did not complete. Details are in $PWD/$log"
fi
exit "$result"
