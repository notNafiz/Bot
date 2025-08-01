import asyncio
import traceback
import time
import secrets
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ContextTypes
from telegram.error import Forbidden, BadRequest
from Secrets import OWNER_IDS
from GlobalVariables import BRAINTREE_SESSIONS, STRIPE_CHARGE_SESSIONS
from SupabaseClient import get_user_credits_from_supabase, update_user_credits_in_supabase, is_premium_user_in_supabase
from BraintreeAuth import check_card_braintree
from StripeCharged import check_card_stripe_charge
from Utils import safe_edit_message, safe_send_reply
# Import processing functions from CallbackProcessors
from CallbackProcessors import process_batch_braintree_cards, process_single_braintree_card, process_batch_stripe_charge_cards

async def check_braintree_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the callback query from the "Check with Braintree" inline button.
    """
    query = update.callback_query
    await query.answer()

    callback_data = query.data
    user_id = query.from_user.id
    chat_id = query.message.chat_id

    # Check if this is a batch Braintree check
    if callback_data.startswith("check_braintree_batch_"):
        session_id = callback_data.replace("check_braintree_batch_", "")
        
        # Get cards from global storage
        global BRAINTREE_SESSIONS
        if session_id not in BRAINTREE_SESSIONS:
            await context.bot.send_message(
                chat_id=chat_id,
                text="<b>❌ Session expired or not found. Please try the file upload again.</b>",
                parse_mode='HTML'
            )
            return
        
        card_list = BRAINTREE_SESSIONS[session_id]
        
                # Process batch Braintree cards asynchronously to avoid blocking
        task = asyncio.create_task(process_batch_braintree_cards(context, session_id, card_list, user_id, chat_id, query))
        # Store the task reference to prevent garbage collection
        if not hasattr(context, '_braintree_callback_tasks'):
            context._braintree_callback_tasks = []
        context._braintree_callback_tasks.append(task)
        return
        
    else:
        # Handle single card (existing logic)
        card_info = callback_data.replace("check_braintree_", "")
        
        # Process single Braintree card asynchronously to avoid blocking
        task = asyncio.create_task(process_single_braintree_card(context, card_info, user_id, chat_id, query))
        # Store the task reference to prevent garbage collection
        if not hasattr(context, '_braintree_callback_tasks'):
            context._braintree_callback_tasks = []
        context._braintree_callback_tasks.append(task)
        return


async def check_stripe_charge_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the callback query from the "Try to Change 🔥" inline button.
    """
    query = update.callback_query
    await query.answer()

    callback_data = query.data
    user_id = query.from_user.id
    chat_id = query.message.chat_id




async def file_gateway_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles callback queries for file gateway selection.
    """
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    if not query.data.startswith('file_gateway_'):
        return
    
    # Extract gateway type from callback data
    gateway_type = query.data.replace('file_gateway_', '').split('_')[0]
    # Handle stripe_charge case
    if gateway_type == 'stripe' and 'stripe_charge' in query.data:
        gateway_type = 'stripe_charge'
    
    # Get file data from context
    if 'file_cards' not in context.user_data:
        await query.edit_message_text("<b>❌ File data not found.</b>", parse_mode='HTML')
        return
    
    cards = context.user_data['file_cards']
    chat_id = context.user_data['file_chat_id']
    current_credits = context.user_data['file_current_credits']
    is_owner = context.user_data['file_is_owner']
    original_message = context.user_data['file_original_message']
    
    # Check if user is premium
    is_premium = await is_premium_user_in_supabase(user_id)
    
    # Import processing functions
    from FileProcessors import process_stripe_cards_from_file, process_braintree_cards_from_file, process_stripe_charge_cards_from_file
    
    # Update processing message
    if gateway_type == 'stripe':
        await query.edit_message_text(
            f"<b>📋Cards Checked : {len(cards)}</b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Cards Left to Check : {len(cards)}</b>\n"
            f"<b>Gateway: Stripe Auth</b>",
            parse_mode='HTML'
        )
        await process_stripe_cards_from_file(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, query.message, original_message)
    elif gateway_type == 'braintree':
        await query.edit_message_text(
            f"<b>📋Cards Checked : {len(cards)}</b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Cards Left to Check : {len(cards)}</b>\n"
            f"<b>Gateway: Braintree Auth</b>",
            parse_mode='HTML'
        )
        await process_braintree_cards_from_file(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, query.message, original_message)
    elif gateway_type == 'stripe_charge':
        await query.edit_message_text(
            f"<b>📋Cards Checked : {len(cards)}</b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Cards Left to Check : {len(cards)}</b>\n"
            f"<b>Gateway: Stripe Charge</b>",
            parse_mode='HTML'
        )
        await process_stripe_charge_cards_from_file(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, query.message, original_message)
    
    # Clean up context data
    for key in ['file_cards', 'file_user_id', 'file_chat_id', 'file_current_credits', 'file_is_owner', 'file_original_message']:
        if key in context.user_data:
            del context.user_data[key]


async def message_gateway_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles callback queries for message gateway selection.
    """
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    if not query.data.startswith('message_gateway_'):
        return
    
    # Extract gateway type from callback data
    gateway_type = query.data.replace('message_gateway_', '').split('_')[0]
    # Handle stripe_charge case
    if gateway_type == 'stripe' and 'stripe_charge' in query.data:
        gateway_type = 'stripe_charge'
    
    # Get message data from context
    if 'message_cards' not in context.user_data:
        await query.edit_message_text("<b>❌ Message data not found.</b>", parse_mode='HTML')
        return
    
    cards = context.user_data['message_cards']
    chat_id = context.user_data['message_chat_id']
    current_credits = context.user_data['message_current_credits']
    is_owner = context.user_data['message_is_owner']
    original_message = context.user_data['message_original_message']
    
    # Check if user is premium
    is_premium = await is_premium_user_in_supabase(user_id)
    
    # Import processing functions
    from MessageProcessors import process_stripe_cards_from_message, process_braintree_cards_from_message, process_stripe_charge_cards_from_message
    
    # Update processing message and process cards
    if gateway_type == 'stripe':
        await query.edit_message_text(
            f"<b>📋Cards Checked : {len(cards)}</b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Cards Left to Check : {len(cards)}</b>\n"
            f"<b>Gateway: Stripe Auth</b>",
            parse_mode='HTML'
        )
        await process_stripe_cards_from_message(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, query.message, original_message)
    elif gateway_type == 'braintree':
        await query.edit_message_text(
            f"<b>📋Cards Checked : {len(cards)}</b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Cards Left to Check : {len(cards)}</b>\n"
            f"<b>Gateway: Braintree Auth</b>",
            parse_mode='HTML'
        )
        await process_braintree_cards_from_message(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, query.message, original_message)
    elif gateway_type == 'stripe_charge':
        await query.edit_message_text(
            f"<b>📋Cards Checked : {len(cards)}</b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Cards Left to Check : {len(cards)}</b>\n"
            f"<b>Gateway: Stripe Charge</b>",
            parse_mode='HTML'
        )
        await process_stripe_charge_cards_from_message(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, query.message, original_message)
    
    # Clean up context data
    for key in ['message_cards', 'message_user_id', 'message_chat_id', 'message_current_credits', 'message_is_owner', 'message_original_message']:
        if key in context.user_data:
            del context.user_data[key] 