#!/usr/bin/env python
import os
import subprocess
import sys


def main() -> int:
    subprocess.check_call([sys.executable, 'manage.py', 'migrate', '--noinput'])
    subprocess.check_call([sys.executable, 'manage.py', 'seed_batax'])
    if os.getenv('ENABLE_DEVELOPMENT_COUPONS', '').lower() in {'1', 'true', 'yes', 'on'}:
        subprocess.check_call([sys.executable, 'manage.py', 'seed_batax', '--development'])
    if os.getenv('ENABLE_BATAX100_COUPON', '').lower() in {'1', 'true', 'yes', 'on'}:
        subprocess.check_call([sys.executable, 'manage.py', 'seed_batax', '--production-coupon'])
    subprocess.check_call([sys.executable, 'manage.py', 'collectstatic', '--noinput'])
    os.execvp(sys.argv[1], sys.argv[1:])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
