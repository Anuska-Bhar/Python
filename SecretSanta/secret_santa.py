from dotenv import load_dotenv
import os
import smtplib
import ssl
import logging
import argparse
import sys
from pathlib import Path
from datetime import datetime
from config import load_participants_config, ConfigError
from matching import assign_secret_santas, load_history, save_history, MatchingError
from mailer import build_message, send_with_retry
from logging_setup import configure_logging

parent = Path(__file__).resolve().parent

# Load .env BEFORE argparse, so SENDER_EMAIL/DRY_RUN from .env are visible as CLI defaults.
_env_path_guess = parent / ".env"
if not _env_path_guess.exists() and (parent / "secret_santa.env").exists():
    _env_path_guess = parent / "secret_santa.env"
load_dotenv(dotenv_path=_env_path_guess)

parser = argparse.ArgumentParser(description="Send Secret Santa emails or preview them (dry-run).")
parser.add_argument("-n", "--dry-run", action="store_true", help="Print emails instead of sending them")
parser.add_argument("--env-file", help="Path to .env file (overrides default names)")
parser.add_argument("--sender", default=None, help="Sender email (default: SENDER_EMAIL env)")
parser.add_argument("-c", "--confirm", action="store_true", help="Confirm interactively before sending")
parser.add_argument("--test-connect", action="store_true", help="Test SMTP login only, send nothing")
parser.add_argument("--debug-smtp", action="store_true", help="Print raw SMTP protocol conversation")
parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducible shuffles")
parser.add_argument("--lookback-years", type=int, default=2, help="Years of history to avoid repeating")
parser.add_argument("--config", default=str(parent / "participants.json"), help="Path to participants.json")
args = parser.parse_args()

configure_logging(parent / "secret_santa.log", verbose=False)
log = logging.getLogger("secret_santa.main")

DRY_RUN = args.dry_run or os.getenv("DRY_RUN", "false").lower() in ("1", "true", "yes")

env_path = Path(args.env_file) if args.env_file else _env_path_guess
if args.env_file:
    load_dotenv(dotenv_path=env_path, override=True)  # explicit --env-file wins over whatever was pre-loaded
log.debug("env_path=%s exists=%s", env_path, env_path.exists())

sender = args.sender or os.getenv("SENDER_EMAIL")
if not sender:
    log.error("No sender email set. Pass --sender or set SENDER_EMAIL in .env")
    sys.exit(1)

# --test-connect only needs SMTP creds, so it short-circuits before config/matching are touched.
if args.test_connect:
    pwd = os.getenv("password")
    if not pwd:
        log.error("'password' not set in environment.")
        sys.exit(1)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as server:
            if args.debug_smtp:
                server.set_debuglevel(1)
            server.login(sender, pwd)
        log.info("SMTP connect: OK (login succeeded)")
        sys.exit(0)
    except Exception as e:
        log.error("SMTP connection error: %s", e)
        sys.exit(1)

try:
    config = load_participants_config(Path(args.config))
except ConfigError as e:
    log.error("Config error: %s", e)
    sys.exit(1)

participants = config["participants"]
history = load_history(parent / "history.json")
try:
    assignments = assign_secret_santas(participants, history=history,
                                        lookback_years=args.lookback_years, seed=args.seed)
except MatchingError as e:
    log.error("Matching error: %s", e)
    sys.exit(1)

if args.confirm and not DRY_RUN:
    try:
        reply = input(f"About to send {len(assignments)} emails. Type 'yes' to proceed: ").strip().lower()
    except EOFError:
        log.error("No input available. Cancelling send.")
        sys.exit(1)
    if reply not in ("yes", "y", "si", "s"):
        log.info("Cancelled by user. No emails were sent.")
        sys.exit(0)

password = os.getenv("password")
if not DRY_RUN and not password:
    log.error("No 'password' set in environment. Required for sending (not needed for --dry-run).")
    sys.exit(1)

wishlist_by_email = {p["email"]: p.get("wishlist") for p in participants}
successes, failures = 0, []

for a in assignments:
    msg = build_message(sender, a["giver_email"], a["giver"], a["receiver"],
                         wishlist_by_email.get(a["receiver_email"]), config.get("budget"), config.get("reveal_date"))
    if DRY_RUN:
        log.info("DRY RUN -> %s assigned %s", a["giver_email"], a["receiver"])
        print(msg.get_body(preferencelist=("plain",)).get_content())
        successes += 1
        continue
    result = send_with_retry(sender, password, msg, debug_smtp=args.debug_smtp)
    if result.ok:
        log.info("Sent to %s", result.receiver_email)
        successes += 1
    else:
        log.error("FAILED to send to %s: %s", result.receiver_email, result.error)
        failures.append(result.receiver_email)

# History only updates on a fully successful real run — a partial failure must not
# corrupt next year's repeat-prevention by recording assignments nobody received.
if not DRY_RUN and not failures:
    save_history(parent / "history.json", history,
                 {"date": datetime.now().strftime("%Y-%m-%d"), "assignments": assignments})

log.info("Summary: %d succeeded, %d failed", successes, len(failures))
sys.exit(1 if failures else 0)