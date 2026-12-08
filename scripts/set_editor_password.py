"""Меняет пароль редактора (или создаёт его, если логина нет).

    python scripts/set_editor_password.py --login editor --generate
    python scripts/set_editor_password.py --login editor --password "новый-пароль"
"""
from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import EditorUser  # noqa: E402
from app.security import hash_password  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--login", default="editor")
parser.add_argument("--password")
parser.add_argument("--generate", action="store_true")
parser.add_argument("--role", default="admin", choices=["editor", "admin"])
args = parser.parse_args()

password = args.password
if args.generate or not password:
    password = "Campus-" + secrets.token_urlsafe(9)
if len(password) < 8:
    raise SystemExit("пароль короче 8 символов")

with SessionLocal() as db:
    user = db.scalar(select(EditorUser).where(EditorUser.login == args.login))
    if user is None:
        user = EditorUser(login=args.login, password_hash=hash_password(password), role=args.role)
        db.add(user)
        action = "создан"
    else:
        user.password_hash = hash_password(password)
        user.active = True
        action = "обновлён"
    db.commit()

print(f"редактор {action}: {args.login}")
print(f"пароль: {password}")
