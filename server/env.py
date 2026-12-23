"""Doc bien moi truong tu .env (thu muc server/) hoac bien moi truong he thong.

Thu tu uu tien: os.environ -> .env canh file nay. Khong bao gio in gia tri khoa.
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
FILES = [os.path.join(BASE, ".env")]


def env(name, default=""):
    if name in os.environ:
        return os.environ[name]
    for f in FILES:
        try:
            for line in open(f):
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == name:
                    return v.strip().strip('"').strip("'")
        except FileNotFoundError:
            pass
    return default
