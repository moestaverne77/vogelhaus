"""Erzeugt einen Kennwort-Hash fuer config.json (web.password_hash / web.viewer_password_hash):   venv/bin/python -m vogelhaus.passwd"""
import getpass
import sys

from werkzeug.security import generate_password_hash


def main():
    pw = getpass.getpass("Kennwort: ")
    if len(pw) < 10:
        print("Hinweis: fuer den Betrieb am Internet sollte das Kennwort mindestens 12 Zeichen lang sein.", file=sys.stderr)
    if pw != getpass.getpass("Wiederholen: "):
        sys.exit("Eingaben verschieden.")
    print(generate_password_hash(pw))


if __name__ == "__main__":
    main()
