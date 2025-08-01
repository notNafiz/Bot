import json
import traceback
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ContextTypes
from Secrets import OWNER_IDS
from GlobalVariables import STRIPE_CHARGE_AVAILABLE_ACCOUNTS, BRAINTREE_DOMAIN, WORDPRESS_COOKIES
from SupabaseClient import load_bot_settings_from_supabase

async def debug_braintree_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Debug command to check Braintree settings (owner only).
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
    
    # Reload settings from database
    await load_bot_settings_from_supabase()
    
    debug_info = f"<b>🔍 Braintree Settings Debug:</b>\n\n"
    debug_info += f"<b>BRAINTREE_DOMAIN:</b> <code>{BRAINTREE_DOMAIN or 'NOT SET'}</code>\n"
    debug_info += f"<b>WORDPRESS_COOKIES:</b> <code>{json.dumps(WORDPRESS_COOKIES) if WORDPRESS_COOKIES else 'NOT SET'}</code>\n\n"
    
    if BRAINTREE_DOMAIN and WORDPRESS_COOKIES:
        debug_info += f"<b>✅ Settings appear to be configured.</b>\n"
        debug_info += f"<b>Try testing with a card to see detailed error messages.</b>"
    else:
        debug_info += f"<b>❌ Settings are missing. Use /b command to configure.</b>\n"
        debug_info += f"<b>Example: /b https://yourdomain.com {{\"cookie_name\": \"cookie_value\"}}</b>"
    
    await update.message.reply_text(debug_info, parse_mode='HTML')


async def debug_stripe_charge_accounts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Debug command to check Stripe Charge account pool status.
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
    
    global STRIPE_CHARGE_AVAILABLE_ACCOUNTS
    
    try:
        account_count = len(STRIPE_CHARGE_AVAILABLE_ACCOUNTS)
        account_details = []
        
        for i, account in enumerate(STRIPE_CHARGE_AVAILABLE_ACCOUNTS, 1):
            account_details.append(
                f"{i}. {account['f']} {account['l']} ({account['e']}) - Used: {account['cards_used']}/3"
            )
        
        if account_count == 0:
            message = "📊 <b>Stripe Charge Account Pool Status</b>\n\n❌ No accounts available in pool"
        else:
            message = f"📊 <b>Stripe Charge Account Pool Status</b>\n\n✅ {account_count} account(s) available:\n\n"
            message += "\n".join(account_details)
        
        await update.message.reply_text(message, parse_mode='HTML')
        
    except Exception as e:
        await update.message.reply_text(f"❌ Error checking account pool: {str(e)}")


async def debug_stripe_charge_response_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Debug command to toggle server response debugging for Stripe Charge gateway.
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
    
    # Get the current state from context
    current_state = context.user_data.get('stripe_charge_debug', False)
    new_state = not current_state
    context.user_data['stripe_charge_debug'] = new_state
    
    if new_state:
        message = "🔍 <b>Stripe Charge Server Response Debugging</b>\n\n✅ <b>ENABLED</b>\n\nServer responses will now be displayed in the console for debugging purposes."
    else:
        message = "🔍 <b>Stripe Charge Server Response Debugging</b>\n\n❌ <b>DISABLED</b>\n\nServer responses will no longer be displayed in the console."
    
    await update.message.reply_text(message, parse_mode='HTML') 