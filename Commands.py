import traceback
from telegram import Update, ReplyKeyboardRemove
from telegram.constants import ChatAction
from telegram.ext import ContextTypes, ConversationHandler
from telegram.error import Forbidden
from Secrets import OWNER_IDS, GENERATE_AMOUNT, GENERATE_CREDITS
from SupabaseClient import (
    get_user_credits_from_supabase, 
    create_user_credits_in_supabase,
    update_user_credits_in_supabase,
    reset_all_user_credits_to_zero_in_supabase,
    load_redeem_code_from_supabase,
    delete_redeem_code_from_supabase,
    add_redeem_code_to_supabase,
    update_bot_setting_in_supabase,
    add_premium_user_to_supabase,
    remove_premium_user_from_supabase,
    is_premium_user_in_supabase,
    get_all_premium_users_from_supabase
)
from Utils import normalize_domain_url, generate_unique_code
from GlobalVariables import DOMAIN, PK, BRAINTREE_DOMAIN, WORDPRESS_COOKIES
from SupabaseClient import load_bot_settings_from_supabase
import json

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the /start command.
    """
    user_id = update.effective_user.id
    user_name = update.effective_user.first_name if update.effective_user.first_name else "there"

    try:
        from SupabaseClient import supabase, SUPABASE_USER_CREDITS_TABLE
        response = supabase.from_(SUPABASE_USER_CREDITS_TABLE).select(
            "user_id").eq("user_id", user_id).execute()
        user_exists_in_db = bool(
            response.data)
    except Exception as e:
        print(
            f"CRITICAL ERROR: Supabase error checking user existence for {user_id}: {e}. Assuming user does not exist."
        )
        traceback.print_exc()
        user_exists_in_db = False

    if not user_exists_in_db:
        success_create = await create_user_credits_in_supabase(user_id, 0)
        if not success_create:
            print(
                f"CRITICAL ERROR: Failed to CREATE user {user_id} during start_command."
            )
            pass

    import GlobalVariables
    if not GlobalVariables.DOMAIN or not GlobalVariables.PK or not GlobalVariables.BRAINTREE_DOMAIN or not GlobalVariables.WORDPRESS_COOKIES:
        await load_bot_settings_from_supabase()

    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    
    # Import and use the keyboard from Buttons.py
    from Buttons import reply_markup
    await update.message.reply_text(
        f"<b>Hello {user_name}! Welcome to the Payment-Killer Bot. Let's check a card.</b>",
        reply_markup=reply_markup,
        parse_mode='HTML')
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the /help command, providing usage instructions.
    """
    help_text = (
        "<b>How to use PaymentKillerBot:</b>\n\n"
        "<b>💳 1. Checking Cards:</b>\n"
        "<b>Send card details in the format:</b>\n"
        "<b><code>CARD_NUMBER|MM|YY|CVC</code></b>\n"
        "<b>or</b>\n"
        "<b><code>CARD_NUMBER/MM/YYYY/CVC</code></b>\n\n"
        "<b>Example:</b>\n"
        "<code>44242424242424242|03|33|333</code>\n\n"
        "<b>You can send multiple cards by placing each on a new line for batch processing.</b>\n\n"
        "<b>📁 File Upload:</b>\n"
        "<b>Upload a .txt file containing card details (one per line).</b>\n"
        "<b>Maximum 1000 cards per file.</b>\n\n"
        "<b>🔧 Gateway Options:</b>\n"
        "<b>• Stripe Auth (default): Send cards normally</b>\n"
        "<b>• Braintree Auth: Start with a dot</b>\n"
        "<b>  (e.g.: <code>.44242424242424242|03|33|333</code>)</b>\n"
        "<b>• Stripe Charge: Start with a comma</b>\n"
        "<b>  (e.g.: <code>,44242424242424242|03|33|333</code>)</b>\n\n"
        "<b>⚡ Processing:</b>\n"
        "<b>• Cards are processed in batches of 10 for efficiency</b>\n"
        "<b>• Only one check per user at a time to prevent overload</b>\n"
        "<b>• Maximum 1000 cards per message or file</b>\n\n"
        "<b>💰 2. Redeeming Credits:</b>\n"
        "<b>To redeem a credit code, simply send the code directly in the chat.</b>\n"
        "<b>All valid redeem codes start with <code>PK</code>.</b>\n\n"
        "<b>👤 3. Your Profile:</b>\n"
        "<b>Tap the 'Profile' button to view your current credit balance</b>\n"
        "<b>and Telegram account information.</b>\n\n"
        "<b>⚙️ Important Notes:</b>\n"
        "<b>• Ensure your card details are always in the correct format</b>\n"
        "<b>  for accurate checks</b>\n"
        "<b>• Premium users have unlimited credits</b>\n"
        "<b>• For any support, contact with @notnafiz</b>\n"

    )
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    
    await update.message.reply_text(help_text, parse_mode='HTML')


async def credits_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the /credits command, showing user's current credits.
    """
    user_id = update.effective_user.id
    credits = await get_user_credits_from_supabase(user_id)
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    await update.message.reply_text(
        f"<b>You currently have {credits} credit(s).</b>",
        parse_mode='HTML')


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the /profile command, showing user's profile details and credits.
    """
    user = update.effective_user
    user_id = user.id
    credits = await get_user_credits_from_supabase(user_id)
    is_premium = await is_premium_user_in_supabase(user_id)

    full_name = f"{user.first_name}"
    if user.last_name:
        full_name += f" {user.last_name}"

    if user:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        
        # Determine user status and credits display
        if is_premium:
            user_status = "Premium"
            credits_display = "Unlimited"
        else:
            user_status = "Normal"
            credits_display = str(credits)
        
        await update.message.reply_text(
            f"<b>👤 Your Profile Details:</b>\n\n"
            f"<b>Name: {full_name}</b>\n"
            f"<b>Telegram ID: <code>{user.id}</code></b>\n"
            f"<b>Username: {f'@{user.username}' if user.username else 'N/A'}</b>\n"
            f"<b>User status: {user_status}</b>\n"
            f"<b>Current Credits: {credits_display}</b>",
            parse_mode='HTML')
    else:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>Could not retrieve your profile information. Please try again.</b>",
            parse_mode='HTML')


async def add_pk_domain_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Owner command to set PK key and Stripe Auth domain.
    Usage: /add <PK_KEY> <DOMAIN_URL>
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    args = context.args
    if len(args) != 2:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>Usage: <code>/add &lt;PK_KEY&gt; &lt;DOMAIN_URL&gt;</code></b>",
            parse_mode='HTML')
        return

    new_pk = args[0]
    raw_new_domain = args[1]
    
    new_domain = normalize_domain_url(raw_new_domain)

    pk_success = await update_bot_setting_in_supabase("PK", new_pk)
    domain_success = await update_bot_setting_in_supabase("DOMAIN", new_domain)

    if pk_success and domain_success:
        global PK, DOMAIN
        PK = new_pk
        DOMAIN = new_domain
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>✅ PK and DOMAIN updated successfully.</b>\n\n"
            f"<b>PK: <code>{new_pk}</code></b>\n"
            f"<b>DOMAIN: <code>{new_domain}</code></b>",
            parse_mode='HTML')
    else:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>❌ Failed to update PK or DOMAIN. Please check logs.</b>",
            parse_mode='HTML')


async def set_braintree_settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Owner command to set Braintree domain and WordPress cookies.
    Usage: /b <BRAINTREE_DOMAIN_URL> <WORDPRESS_COOKIES_JSON_STRING>
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    args = context.args
    if len(args) < 2:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>Usage: <code>/b &lt;BRAINTREE_DOMAIN_URL&gt; &lt;WORDWORDPRESS_COOKIES_JSON_STRING&gt;</code></b>\n"
            "<b>Example: <code>/b https://BraintreeAuthSite.com {\"wordpress_logged_in_cff3e162862800f5d3dcc78ab5c0a8bc\": \"ysushshd|...\"}</code></b>",
            parse_mode='HTML'
        )
        return

    raw_braintree_domain = args[0]
    cookies_json_str = " ".join(args[1:])

    new_braintree_domain = normalize_domain_url(raw_braintree_domain)
    
    try:
        new_wordpress_cookies = json.loads(cookies_json_str)
        if not isinstance(new_wordpress_cookies, dict):
            raise ValueError("Cookies must be a JSON object.")
    except json.JSONDecodeError:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>❌ Invalid JSON string for cookies. Please provide a valid JSON object.</b>",
            parse_mode='HTML'
        )
        return
    except ValueError as e:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>❌ Invalid cookie format: {e}. Cookies must be a JSON object.</b>",
            parse_mode='HTML'
        )
        return

    braintree_domain_success = await update_bot_setting_in_supabase("BRAINTREE_DOMAIN", new_braintree_domain)
    cookies_success = await update_bot_setting_in_supabase("WORDPRESS_COOKIES", json.dumps(new_wordpress_cookies))

    if braintree_domain_success and cookies_success:
        global BRAINTREE_DOMAIN, WORDPRESS_COOKIES
        BRAINTREE_DOMAIN = new_braintree_domain
        WORDPRESS_COOKIES = new_wordpress_cookies
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>✅ Braintree Domain and WordPress Cookies updated successfully.</b>\n\n"
            f"<b>Braintree Domain: <code>{new_braintree_domain}</code></b>\n"
            f"<b>Cookies: <code>{json.dumps(new_wordpress_cookies)}</code></b>",
            parse_mode='HTML'
        )
    else:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>❌ Failed to update Braintree Domain or WordPress Cookies. Please check logs.</b>",
            parse_mode='HTML')


async def generate_redeem_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Starts the conversation for generating redeem codes (owner only).
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return ConversationHandler.END

    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    await update.message.reply_text(f"<b>How many codes to generate?</b>",
                                    parse_mode='HTML')
    return GENERATE_AMOUNT


async def get_redeem_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Gets the amount of redeem codes to generate.
    """
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    try:
        num_codes = int(update.message.text.strip())
        if num_codes <= 0:
            await update.message.reply_text(
                "<b>Please enter a positive number. How many codes to generate?</b>",
                parse_mode='HTML')
            return GENERATE_AMOUNT
        context.user_data['num_codes_to_generate'] = num_codes
        await update.message.reply_text(f"<b>Credits per code?</b>",
                                        parse_mode='HTML')
        return GENERATE_CREDITS
    except ValueError:
        await update.message.reply_text(
            "<b>Invalid input. Please enter a number for the amount of codes.</b>",
            parse_mode='HTML')
        return ConversationHandler.END


async def get_redeem_credits(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Gets the number of credits per redeem code and generates them.
    """
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    try:
        credits_per_code = int(update.message.text.strip())
        if credits_per_code <= 0:
            await update.message.reply_text(
                "<b>Please enter a positive number. How many credits will each code contain?</b>",
                parse_mode='HTML')
            return GENERATE_CREDITS

        num_codes = context.user_data['num_codes_to_generate']

        generated_codes_list = []

        for _ in range(num_codes):
            unique_code = generate_unique_code(length=7)
            success = await add_redeem_code_to_supabase(
                unique_code, credits_per_code)
            if success:
                generated_codes_list.append(f"<code>{unique_code}</code>")
            else:
                generated_codes_list.append(
                    f"<b>Failed to generate and save code for <code>{unique_code}</code></b>")

        final_message = f"<b>Here are your generated redeem codes:</b>\n" + "\n".join(
            generated_codes_list)

        try:
            await update.message.reply_text(final_message,
                                            parse_mode='HTML')
        except Forbidden:
            pass
            pass
        except Exception as e:
            print(
                f"ERROR: Failed to send generated redeem codes message. Raw message: {final_message}. Error: {e}"
            )
            traceback.print_exc()
            await update.message.reply_text(
                "<b>An error occurred while sending the codes. Please check console for details.</b>",
                parse_mode='HTML')

        context.user_data.clear()
        return ConversationHandler.END
    except ValueError:
        await update.message.reply_text(
            "<b>Invalid input. Please enter a number for the credits per code.</b>",
            parse_mode='HTML')
        return ConversationHandler.END


async def cancel_generation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Cancels the redeem code generation process.
    """
    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    await update.message.reply_text(
        "<b>Redeem code generation cancelled.</b>",
        parse_mode='HTML')
    context.user_data.clear()
    return ConversationHandler.END


async def nocredit_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Owner command to reset all user credits to zero.
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                       action=ChatAction.TYPING)
    success = await reset_all_user_credits_to_zero_in_supabase()
    if success:
        message_text = "<b>✅ All user credits have been reset to zero!</b>"
        await update.message.reply_text(f"{message_text}",
                                        parse_mode='HTML')
    else:
        print(
            "CRITICAL ERROR: Failed to reset all user credits. Check console for details."
        )
        await update.message.reply_text(
            "<b>Failed to reset all user credits. Please check console for errors or verify Supabase RLS policy.</b>",
            parse_mode='HTML')


async def premium_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Owner command to add a user as premium or list all premium users.
    Usage: /premium <USER_ID> or /premium list
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    args = context.args
    if len(args) == 0:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>Usage: <code>/premium &lt;USER_ID&gt;</code> or <code>/premium list</code></b>",
            parse_mode='HTML')
        return

    # Check if it's a list command
    if len(args) == 1 and args[0].lower() == "list":
        # Get all premium users
        premium_users = await get_all_premium_users_from_supabase()
        
        if not premium_users:
            await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                               action=ChatAction.TYPING)
            await update.message.reply_text(
                "<b>📋 Premium Users List:</b>\n\n<b>No premium users found.</b>",
                parse_mode='HTML')
            return

        # Format the list
        user_list = "\n".join([f"• <code>{user_id}</code>" for user_id in premium_users])
        
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>📋 Premium Users List:</b>\n\n"
            f"<b>Total Premium Users: {len(premium_users)}</b>\n\n"
            f"{user_list}",
            parse_mode='HTML')
        return

    # Handle adding a user as premium
    if len(args) != 1:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>Usage: <code>/premium &lt;USER_ID&gt;</code> or <code>/premium list</code></b>",
            parse_mode='HTML')
        return

    try:
        target_user_id = int(args[0])
    except ValueError:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>❌ Invalid user ID. Please provide a valid number.</b>",
            parse_mode='HTML')
        return

    # Check if user is already premium
    is_already_premium = await is_premium_user_in_supabase(target_user_id)
    if is_already_premium:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>❌ User <code>{target_user_id}</code> is already a premium user.</b>",
            parse_mode='HTML')
        return

    # Add user as premium
    success = await add_premium_user_to_supabase(target_user_id)
    if success:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>✅ User <code>{target_user_id}</code> has been added as a premium user!</b>",
            parse_mode='HTML')
    else:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>❌ Failed to add user <code>{target_user_id}</code> as premium. Please check logs.</b>",
            parse_mode='HTML')


async def end_premium_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Owner command to remove premium status from a user.
    Usage: /end <USER_ID>
    """
    user_id = update.effective_user.id
    if user_id not in OWNER_IDS:
        await update.message.reply_text("I didn't understand that command.")
        return

    args = context.args
    if len(args) != 1:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>Usage: <code>/end &lt;USER_ID&gt;</code></b>",
            parse_mode='HTML')
        return

    try:
        target_user_id = int(args[0])
    except ValueError:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            "<b>❌ Invalid user ID. Please provide a valid number.</b>",
            parse_mode='HTML')
        return

    # Check if user is premium
    is_premium = await is_premium_user_in_supabase(target_user_id)
    if not is_premium:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>❌ User <code>{target_user_id}</code> is not a premium user.</b>",
            parse_mode='HTML')
        return

    # Remove premium status
    success = await remove_premium_user_from_supabase(target_user_id)
    if success:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>✅ User <code>{target_user_id}</code> premium status has been removed!</b>",
            parse_mode='HTML')
    else:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action=ChatAction.TYPING)
        await update.message.reply_text(
            f"<b>❌ Failed to remove premium status from user <code>{target_user_id}</code>. Please check logs.</b>",
            parse_mode='HTML') 