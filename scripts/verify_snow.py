#!/usr/bin/env python3
"""
ServiceNow Developer Instance — Connectivity Verification.

Checks:
  1. Required environment variables are set
  2. GET /api/now/table/sys_user?sysparm_limit=1 succeeds (auth + connectivity)

Usage:
    export SNOW_INSTANCE=https://devXXXXX.service-now.com
    export SNOW_USER=admin
    export SNOW_PASSWORD=your_password
    python3 scripts/verify_snow.py
"""

import os
import sys

# Allow running from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    print("ServiceNow Developer Instance — Connectivity Check")
    print("=" * 55)

    # Load .env via config module (populates os.environ)
    import python.config  # noqa: F401 — side effect: loads .env

    # 1. Check environment variables
    instance = os.environ.get("SNOW_INSTANCE", "")
    user = os.environ.get("SNOW_USER", "")
    password = os.environ.get("SNOW_PASSWORD", "")

    ok = True
    for name, val in [("SNOW_INSTANCE", instance),
                      ("SNOW_USER", user),
                      ("SNOW_PASSWORD", password)]:
        if not val or val in ("https://dev12345.service-now.com", "changeme"):
            print(f"  [FAIL] {name} is not set (or still has placeholder value)")
            ok = False
        else:
            display = val if name != "SNOW_PASSWORD" else "****"
            print(f"  [ OK ] {name} = {display}")

    if not ok:
        print("\nAction required:")
        print("  export SNOW_INSTANCE=https://devXXXXX.service-now.com")
        print("  export SNOW_USER=admin")
        print("  export SNOW_PASSWORD=<your_password>")
        print("\nSign up at: https://developer.servicenow.com")
        sys.exit(1)

    # 2. Test connectivity
    print("\nTesting API connectivity...")
    try:
        from python.servicenow_client import ServiceNowClient
        client = ServiceNowClient(instance=instance, user=user, password=password)
        result = client.verify_connection()
        if result["success"]:
            print(f"  [ OK ] Connected to {instance}")
            print(f"  [ OK ] Authenticated as: {result.get('user', user)}")
            print(f"\nServiceNow instance is ready for procurement demo.")
        else:
            print(f"  [FAIL] {result.get('error', 'Unknown error')}")
            print(f"\nTroubleshooting:")
            print(f"  - Verify your instance URL: {instance}")
            print(f"  - Check username/password")
            print(f"  - Ensure your PDI is awake (developer.servicenow.com → Manage → Wake)")
            sys.exit(1)
    except ImportError:
        print("  [FAIL] 'requests' library not installed — run: pip install requests")
        sys.exit(1)
    except Exception as e:
        print(f"  [FAIL] {e}")
        print(f"\nTroubleshooting:")
        print(f"  - Is your instance URL correct? {instance}")
        print(f"  - Is the instance awake? (PDIs hibernate after inactivity)")
        print(f"  - Check network connectivity")
        sys.exit(1)


if __name__ == "__main__":
    main()
