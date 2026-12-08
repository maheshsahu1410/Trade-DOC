from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("tradedoc.email")


def send_email(to: str, subject: str, body: str) -> None:
    """Send via SMTP when configured; always log in development."""
    if settings.app_env == "development":
        logger.info("EMAIL to=%s subject=%s\n%s", to, subject, body)

    if not settings.smtp_host:
        if settings.app_env != "development":
            logger.warning("SMTP not configured; email to %s not sent", to)
        return

    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)


def send_verification_email(to: str, token: str) -> None:
    link = f"{settings.app_public_url.rstrip('/')}/verify-email?token={token}"
    send_email(
        to,
        "Verify your TradeDoc account",
        f"Welcome to TradeDoc OCR.\n\nVerify your email:\n{link}\n\nThis link expires in {settings.email_verify_hours} hours.",
    )


def send_password_reset_email(to: str, token: str) -> None:
    link = f"{settings.app_public_url.rstrip('/')}/reset-password?token={token}"
    send_email(
        to,
        "Reset your TradeDoc password",
        f"Reset your password:\n{link}\n\nIf you did not request this, ignore this email.\nExpires in {settings.password_reset_hours} hour(s).",
    )


def send_invite_email(
    to: str,
    org_name: str,
    temp_password: str | None = None,
    verify_token: str | None = None,
) -> None:
    login = f"{settings.app_public_url.rstrip('/')}/login"
    extra = f"\nTemporary password: {temp_password}\nPlease change it after login.\n" if temp_password else "\n"
    verify_line = ""
    if verify_token:
        link = f"{settings.app_public_url.rstrip('/')}/verify-email?token={verify_token}"
        verify_line = f"\nVerify your email (required once):\n{link}\n"
    send_email(
        to,
        f"You've been invited to {org_name} on TradeDoc",
        f"You have been invited to join {org_name} on TradeDoc OCR.\n{extra}{verify_line}\nSign in: {login}\n",
    )


def send_pack_share_email(
    to: str,
    *,
    org_name: str,
    filename: str,
    share_url: str,
    record_id: str | None,
    tx_hash: str | None,
    expires_note: str,
) -> None:
    lines = [
        f"{org_name} shared an attested trade document with you on TradeDoc.",
        "",
        f"Document: {filename}",
        f"Secure share link: {share_url}",
        f"Link {expires_note}.",
        "",
        "The link lets you view attestation metadata and (if enabled) download the PDF.",
        "You can independently verify integrity on Sepolia using the hashes shown on the page.",
    ]
    if record_id:
        lines.append(f"On-chain record id: {record_id}")
    if tx_hash:
        lines.append(f"Attestation tx: {tx_hash}")
    lines.append("")
    lines.append("If you did not expect this, ignore the email.")
    send_email(to, f"Attested document shared: {filename}", "\n".join(lines))


def send_bilateral_trade_invite_email(
    to: str,
    *,
    trade_name: str,
    issuing_bank_name: str,
    issuing_bank_bic: str | None = None,
    target_bank_name: str | None = None,
    target_bank_bic: str | None = None,
    invite_url: str,
    note: str | None = None,
) -> None:
    lines = [
        f"You have received a bilateral trade presentation request on TradeDoc OCR.",
        "",
        f"Trade / LC Reference: {trade_name}",
        f"Issuing Bank: {issuing_bank_name}" + (f" (SWIFT BIC: {issuing_bank_bic})" if issuing_bank_bic else ""),
    ]
    if target_bank_name or target_bank_bic:
        lines.append(
            f"Designated Advising Bank: {target_bank_name or 'Counterparty Bank'}"
            + (f" (SWIFT BIC: {target_bank_bic})" if target_bank_bic else "")
        )
    if note:
        lines.extend(["", "Message / LC Instructions:", note])
    lines.extend([
        "",
        f"Direct Join Link: {invite_url}",
        "",
        "If your bank is already signed in to TradeDoc, you can also view and accept this invitation directly from your Trades Workbench.",
        "Security Notice: Bilateral access is cryptographically restricted to authorized bank credentials.",
    ])
    send_email(
        to,
        f"Bilateral Trade Invitation: {trade_name} from {issuing_bank_name}",
        "\n".join(lines),
    )
