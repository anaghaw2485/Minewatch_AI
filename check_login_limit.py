"""Check on the deployed API that made-up addresses cannot get round the login limit.

    python check_login_limit.py https://minewatch-api.onrender.com

It sends 11 wrong logins for a random name that does not exist, so it locks out no
real account. Each one claims a different address in the usual headers. The 11th
must be refused (429). Run it after every change of host or of
MINEWATCH_CLIENT_IP_HEADER.
"""
import secrets
import sys

import requests

ATTEMPTS = 11
# One at a time: Render refuses any request that carries CF-Connecting-IP.
FORGED = (
    ("X-Forwarded-For",), ("True-Client-IP",), ("X-Real-IP",),
    ("X-Vercel-Forwarded-For",), ("CF-Connecting-IP",),
)


def attempt(url, headers, name, number):
    return requests.post(
        f"{url}/auth/login", json={"username": name, "password": "not-a-password"},
        headers={header: f"203.0.113.{number + 1}" for header in headers}, timeout=90,
    ).status_code


def main():
    if len(sys.argv) != 2 or not sys.argv[1].startswith("http"):
        sys.exit(__doc__)
    url = sys.argv[1].rstrip("/")
    failed = False
    for headers in ((), *FORGED):
        name = f"limit_check_{secrets.token_hex(6)}"
        codes = [attempt(url, headers, name, number) for number in range(ATTEMPTS)]
        # 403: the host itself refuses the forged header.
        safe = codes[-1] == 429 or set(codes) == {403}
        failed |= not safe
        print(f"{'ok    ' if safe else 'FAILED'}  {' + '.join(headers) or 'no forged header'}: {codes}")
    sys.exit("The login limit can be bypassed." if failed else 0)


if __name__ == "__main__":
    main()
