"""Send a .torrent file by email (Gmail SMTP, stdlib only). Reads creds from env."""

from __future__ import annotations

import os
import smtplib
import sys
from email.message import EmailMessage


def main(argv=None) -> None:
    args = (argv if argv is not None else sys.argv[1:])
    if not args:
        sys.exit("usage: python3 -m mam.send_mail <file.torrent> [subject]")
    path = args[0]
    subject = args[1] if len(args) > 1 else f"MAM torrent: {os.path.basename(path)}"
    user = os.environ.get("GMAIL_USER", "")
    pwd = os.environ.get("N8N_GMAIL_APP_PASSWORD", "")
    if not user or not pwd:
        sys.exit("Missing GMAIL_USER / N8N_GMAIL_APP_PASSWORD in environment.")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = user
    msg.set_content("Adjunto el .torrent descargado de MAM (tracker privado, solo tu cuenta).")
    with open(path, "rb") as f:
        data = f.read()
    msg.add_attachment(data, maintype="application", subtype="x-bittorrent",
                       filename=os.path.basename(path))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pwd)
        s.send_message(msg)
    print(f"sent to {user}: {os.path.basename(path)} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
