import uuid
import time
import sys
import os

# Generate a consistent boot ID for grouping
boot_id = uuid.uuid4().hex
current_uid = str(os.getuid())

messages = [
    {
        "MESSAGE": "Test Important Message",
        "PRIORITY": "3",
        "_TRANSPORT": "journal",
        "_UID": current_uid,
        "SYSLOG_IDENTIFIER": "gnome-logs-test"
    },
    {
        "MESSAGE": "Test Application Message",
        "PRIORITY": "6",
        "_TRANSPORT": "journal",
        "_UID": current_uid,
        "SYSLOG_IDENTIFIER": "gnome-logs-test"
    },
    {
        "MESSAGE": "Test System Message",
        "PRIORITY": "6",
        "_TRANSPORT": "kernel",
        "SYSLOG_IDENTIFIER": "kernel"
    },
    {
        "MESSAGE": "Test Hardware Message",
        "PRIORITY": "6",
        "_TRANSPORT": "kernel",
        "_KERNEL_DEVICE": "+pci:0000:00:02.0",
        "SYSLOG_IDENTIFIER": "kernel"
    },
    {
        "MESSAGE": "Test Security Message",
        "PRIORITY": "6",
        "_AUDIT_SESSION": "1",
        "_TRANSPORT": "journal",
        "SYSLOG_IDENTIFIER": "audit"
    }
]

for msg_data in messages:
    print(f"__REALTIME_TIMESTAMP={int(time.time() * 1000000)}")
    print(f"_BOOT_ID={boot_id}")
    for key, value in msg_data.items():
        print(f"{key}={value}")
    print("") # Entry separator

