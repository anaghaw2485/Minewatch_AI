"""Manage MineWatch AI accounts.

    python manage_users.py add NAME            can change data
    python manage_users.py add NAME --analyst  runs analyses, sees only its own
    python manage_users.py add NAME --viewer   sees sites and Sentinel-2 results only
    python manage_users.py password NAME       set a new password
    python manage_users.py remove NAME
    python manage_users.py list
"""
import argparse
import sqlite3
import sys
from getpass import getpass

from dotenv import load_dotenv

load_dotenv()  # before database.py reads MINEWATCH_DB_PATH

import auth
from database import initialize_database


def ask_password():
    password = getpass(f"Password (at least {auth.MIN_PASSWORD_LENGTH} characters): ")
    if getpass("Repeat password: ") != password:
        sys.exit("The passwords do not match.")
    return password


def main():
    parser = argparse.ArgumentParser(description="Manage MineWatch AI accounts.")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="create an account")
    add.add_argument("name")
    add.add_argument("--viewer", action="store_true", help="sees sites and Sentinel-2 results, runs nothing")
    add.add_argument("--analyst", action="store_true", help="runs analyses, sees only its own")
    for command, text in (("password", "set a new password"), ("remove", "delete an account")):
        commands.add_parser(command, help=text).add_argument("name")
    commands.add_parser("list", help="show all accounts")
    args = parser.parse_args()

    initialize_database()
    auth.initialize_auth()

    if args.command == "list":
        for user in auth.list_users():
            print(f"{user['username']}  ({user['role']})")
        return
    try:
        if args.command == "add":
            role = auth.VIEWER if args.viewer else auth.ANALYST if args.analyst else auth.ADMIN
            auth.add_user(args.name, ask_password(), role)
            found = True
        elif args.command == "password":
            found = auth.set_password(args.name, ask_password())
        else:
            found = auth.remove_user(args.name)
    except (sqlite3.IntegrityError, auth.AccountExists):
        sys.exit(f"The account '{args.name}' already exists.")
    except ValueError as error:
        sys.exit(str(error))
    print("Done." if found else f"There is no account named '{args.name}'.")


if __name__ == "__main__":
    main()
