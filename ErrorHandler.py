import traceback
from telegram import Update
from telegram.ext import ContextTypes
from Secrets import OWNER_IDS

async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    """
    Centralized error handler that shows sensitive errors only to owners.
    """
    # Get the error from context
    error = context.error
    
    # Get user_id if update is available
    user_id = None
    if update and hasattr(update, 'effective_user') and update.effective_user:
        user_id = update.effective_user.id
    
    # Log the full error for debugging
    print(f"Error occurred: {error}")
    traceback.print_exc()
    
    # Determine what message to show to the user
    if user_id in OWNER_IDS:
        # Show detailed error to owners
        error_message = f"❌ <b>Error:</b> {str(error)}\n\n<b>Full traceback logged to console.</b>"
    else:
        # Show generic message to regular users
        error_message = "❌ Server Error. Please try again later."
    
    # Send the appropriate message
    try:
        if update and hasattr(update, 'message') and update.message:
            await update.message.reply_text(error_message, parse_mode='HTML')
        elif update and hasattr(update, 'callback_query') and update.callback_query:
            await update.callback_query.answer(error_message, show_alert=True)
    except Exception as e:
        # If we can't send the error message, just log it
        print(f"Failed to send error message: {e}")


async def safe_execute(func, *args, **kwargs):
    """
    Safely execute a function and handle errors appropriately.
    """
    try:
        return await func(*args, **kwargs)
    except Exception as e:
        # Extract update and context from args if available
        update = None
        context = None
        
        for arg in args:
            if hasattr(arg, 'effective_user') and hasattr(arg, 'message'):
                update = arg
            elif hasattr(arg, 'bot'):
                context = arg
        
        if update and context:
            await handle_error(update, context)
        else:
            # If we can't get update/context, just log the error
            print(f"Error in safe_execute: {e}")
            traceback.print_exc()
        
        return None 