import asyncio
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ConversationHandler, CallbackQueryHandler
from telegram import ReplyKeyboardRemove

# Import from modules
from Secrets import BOT, OWNER_IDS, GENERATE_AMOUNT, GENERATE_CREDITS
from GlobalVariables import STRIPE_CHARGE_ACCOUNT_LOCK
from Commands import (
    start_command, help_command, credits_command, profile_command,
    add_pk_domain_command, set_braintree_settings_command,
    generate_redeem_start, get_redeem_amount, get_redeem_credits,
    cancel_generation, nocredit_command, premium_command, end_premium_command
)
from MessageHandlers import handle_message
from FileUploadHandler import handle_file_upload
from Callbacks import check_braintree_callback, check_stripe_charge_callback, file_gateway_callback, message_gateway_callback
from DebugCommands import (
    debug_braintree_command, debug_stripe_charge_accounts_command,
    debug_stripe_charge_response_command
)
from Helpers import post_init
from ErrorHandler import handle_error


def main():
    """
    Main function to run the bot.
    """
    # Initialize the account lock
    global STRIPE_CHARGE_ACCOUNT_LOCK
    STRIPE_CHARGE_ACCOUNT_LOCK = asyncio.Lock()
    
    application = Application.builder().token(BOT).post_init(post_init).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("credit",
                           generate_redeem_start,
                           filters=filters.User(OWNER_IDS))
        ],
        states={
            GENERATE_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND,
                               get_redeem_amount)
            ],
            GENERATE_CREDITS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND,
                               get_redeem_credits)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_generation)],
    )

    application.add_handler(conv_handler)

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("removekeyboard", lambda update, context: update.message.reply_text("Keyboard removed", reply_markup=ReplyKeyboardRemove())))
    application.add_handler(
        CommandHandler("nocredit",
                       nocredit_command,
                       filters=filters.User(OWNER_IDS)))
    
    application.add_handler(
        CommandHandler("premium",
                       premium_command,
                       filters=filters.User(OWNER_IDS)))
    
    application.add_handler(
        CommandHandler("end",
                       end_premium_command,
                       filters=filters.User(OWNER_IDS)))
    
    application.add_handler(
        CommandHandler("add",
                       add_pk_domain_command,
                       filters=filters.User(OWNER_IDS)))
                       
    application.add_handler(
        CommandHandler("b",
                       set_braintree_settings_command,
                       filters=filters.User(OWNER_IDS)))

    application.add_handler(
        CommandHandler("debugbraintree",
                       debug_braintree_command,
                       filters=filters.User(OWNER_IDS)))

    application.add_handler(
        CommandHandler("debugstripecharge",
                       debug_stripe_charge_accounts_command,
                       filters=filters.User(OWNER_IDS)))

    application.add_handler(
        CommandHandler("debugstriperesponse",
                       debug_stripe_charge_response_command,
                       filters=filters.User(OWNER_IDS)))

    application.add_handler(CallbackQueryHandler(check_braintree_callback, pattern='^check_braintree_'))
    application.add_handler(CallbackQueryHandler(check_stripe_charge_callback, pattern='^check_stripe_charge_'))
    application.add_handler(CallbackQueryHandler(file_gateway_callback, pattern='^file_gateway_'))
    application.add_handler(CallbackQueryHandler(message_gateway_callback, pattern='^message_gateway_'))

    # Add file upload handler
    application.add_handler(MessageHandler(filters.Document.ALL, handle_file_upload))

    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Add error handler
    application.add_error_handler(handle_error)

    print("\033[1;92m Bot Activated \033[0m")
    application.run_polling(poll_interval=3)


if __name__ == "__main__":
    main()