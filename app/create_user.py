import argparse
import getpass
import warnings

from argon2 import PasswordHasher
from sqlalchemy.exc import IntegrityError

from app.db import sessions
from app.models import User


def main():
    parser = argparse.ArgumentParser(description="Создать пользователя CountMeIn")
    parser.add_argument("username")
    parser.add_argument("display_name")
    args = parser.parse_args()
    username, name = args.username.strip(), args.display_name.strip()
    if not username or not name:
        parser.error("Логин и имя обязательны")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Пароль: ")
        if not password or password != getpass.getpass("Повторите пароль: "):
            parser.error("Пароль пуст или пароли не совпадают")
    try:
        with sessions().begin() as db:
            db.add(User(username=username, display_name=name,
                        password_hash=PasswordHasher().hash(password)))
    except IntegrityError as exc:
        if exc.orig.sqlstate == "23505":
            parser.error("Этот логин уже занят")
        raise
    print("Пользователь создан")


if __name__ == "__main__":
    main()
