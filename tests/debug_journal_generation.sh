#!/bin/bash
mkdir -p /build/tests/debug_logs
python3 /build/tests/generate_logs.py > /build/tests/debug_logs/logs.json

echo "--- JSON Content ---"
# cat /build/tests/debug_logs/logs.json

echo "--- Trying Export Format ---"
cat <<EOF > /build/tests/debug_logs/test.export
MESSAGE=Test Message
PRIORITY=6
SYSLOG_IDENTIFIER=test-gen

MESSAGE=Second Message
PRIORITY=4
SYSLOG_IDENTIFIER=test-gen

EOF

echo "--- Converting to Journal ---"
/usr/lib/systemd/systemd-journal-remote --split-mode=none -o /build/tests/debug_logs/system.journal /build/tests/debug_logs/test.export

echo "--- Journal Information ---"
# Check if key exists
if [ -f /build/tests/debug_logs/system.journal ]; then
    ls -l /build/tests/debug_logs/system.journal
    journalctl --file /build/tests/debug_logs/system.journal -n 10
else
    echo "Journal file not created."
fi
