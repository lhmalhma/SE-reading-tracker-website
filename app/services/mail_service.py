"""Sends e-mail through any SMTP server (Gmail, Outlook, Mailtrap...).

Configure with environment variables (see config.py):
    MAIL_SERVER=smtp.gmail.com  MAIL_PORT=587  MAIL_USE_TLS=1
    MAIL_USERNAME=you@gmail.com  MAIL_PASSWORD=<app password>  MAIL_SENDER="Garden of Words <you@gmail.com>"
Without MAIL_SERVER the app runs in prototype mode and nothing is sent.
"""
import logging
import smtplib
from email.message import EmailMessage

log = logging.getLogger(__name__)


class MailService:
    def __init__(self, config):
        self.config = config

    @property
    def enabled(self):
        return bool(self.config.get("MAIL_SERVER"))

    def send(self, to, subject, text, html=None):
        """True when the server accepted the message."""
        if not self.enabled:
            return False
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.config.get("MAIL_SENDER") or self.config.get("MAIL_USERNAME")
        msg["To"] = to
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
        try:
            with smtplib.SMTP(self.config["MAIL_SERVER"], int(self.config.get("MAIL_PORT", 587)), timeout=15) as smtp:
                if self.config.get("MAIL_USE_TLS", True):
                    smtp.starttls()
                if self.config.get("MAIL_USERNAME"):
                    smtp.login(self.config["MAIL_USERNAME"], self.config.get("MAIL_PASSWORD", ""))
                smtp.send_message(msg)
            return True
        except (smtplib.SMTPException, OSError) as exc:
            log.warning("could not send e-mail to %s: %s", to, exc)
            return False

    def send_password_reset(self, user, link, minutes):
        text = (f"Hi {user.full_name},\n\nSomeone asked to reset the password of your Garden of Words account.\n"
                f"Open this link to choose a new password (valid for {minutes} minutes):\n\n{link}\n\n"
                "If it wasn't you, just ignore this e-mail - your password stays the same.\n")
        html = (f"<p>Hi {user.full_name},</p><p>Someone asked to reset the password of your "
                f"<b>Garden of Words</b> account.</p><p><a href=\"{link}\" style=\"background:#fbd25e;color:#1c3436;"
                f"padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600\">Choose a new password</a></p>"
                f"<p style=\"color:#666\">The link is valid for {minutes} minutes. If it wasn't you, ignore this e-mail.</p>")
        return self.send(user.email, "Reset your Garden of Words password", text, html)
