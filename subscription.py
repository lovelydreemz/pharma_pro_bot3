# ==========================================================
# subscription.py — MESSAGE LIMIT & MANUAL SUBSCRIPTION FLOW
# ==========================================================

from database import (
    update_user_messages,
    set_user_premium,
    add_pending_payment,
    list_pending_payments,
)

# ----------------------------------------------------------
# CONSTANTS (AUTHORITATIVE)
# ----------------------------------------------------------
FREE_MESSAGE_LIMIT = 50   # EXACT lifetime free messages
PLAN_NAME = "Pharma Pro Premium (6 Months)"
PLAN_AMOUNT = 200


# ----------------------------------------------------------
# CAN USER ASK?
# ----------------------------------------------------------
def can_user_ask(user_row):
    """
    Determines whether the user can send a query.
    Enforces EXACT lifetime free message limit.
    """

    if not user_row:
        return False, "User not found."

    # Premium users: unlimited access
    if user_row["is_premium"]:
        return True, None

    remaining = user_row["free_messages"]

    # HARD BLOCK after 50 messages (lifetime)
    if remaining <= 0:
        return (
            False,
            "🚫 Your free limit (50 lifetime messages) is exhausted.\n\n"
            "💳 Please upgrade to *Pharma Pro Premium* to continue.",
        )

    return True, None


# ----------------------------------------------------------
# CONSUME MESSAGE
# ----------------------------------------------------------
def consume_message(user_row):
    """
    Deducts exactly ONE free message.
    No effect for premium users.
    """

    if not user_row:
        return

    if user_row["is_premium"]:
        return

    update_user_messages(user_row["id"], -1)


# ----------------------------------------------------------
# SUBSCRIPTION STATUS TEXT
# ----------------------------------------------------------
def subscription_status_text(user_row):
    """
    Returns formatted subscription status for the user.
    """

    if not user_row:
        return "User not found."

    if user_row["is_premium"]:
        return (
            "✅ *Pharma Pro Premium*\n\n"
            "• Unlimited regulatory documents\n"
            "• CAPA / Deviation / Change Control\n"
            "• Inspection-grade outputs\n"
            "• Priority processing\n\n"
            "*Status:* Active"
        )

    remaining = max(0, user_row["free_messages"])

    return (
        "🆓 *Free Plan*\n\n"
        f"• Free messages used: *{FREE_MESSAGE_LIMIT - remaining} / {FREE_MESSAGE_LIMIT}*\n"
        "• Limited access\n\n"
        "💳 Upgrade to *Pharma Pro Premium* for unlimited access."
    )


# ----------------------------------------------------------
# CREATE SUBSCRIPTION REQUEST (MANUAL APPROVAL)
# ----------------------------------------------------------
def create_subscription_request(user_row, screenshot_file_id=None):
    """
    Creates a pending payment entry.
    Prevents duplicate pending requests.
    Returns status dict for bot/admin handling.
    """

    if not user_row:
        return {
            "ok": False,
            "reason": "user_not_found",
        }

    # 🔒 Prevent duplicate pending requests
    pending = list_pending_payments()
    for p in pending:
        if p["user_id"] == user_row["id"]:
            return {
                "ok": False,
                "reason": "already_pending",
            }

    add_pending_payment(
        user_id=user_row["id"],
        plan_name=PLAN_NAME,
        amount=PLAN_AMOUNT,
        screenshot_file_id=screenshot_file_id,
    )

    return {
        "ok": True,
        "plan": PLAN_NAME,
        "amount": PLAN_AMOUNT,
        "user_id": user_row["id"],
    }


# ----------------------------------------------------------
# ACTIVATE PREMIUM (ADMIN ONLY)
# ----------------------------------------------------------
def activate_premium_for_user(chat_id):
    """
    Called ONLY after admin approves payment.
    """
    set_user_premium(chat_id, True)
