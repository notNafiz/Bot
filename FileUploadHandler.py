import os
import tempfile
import traceback
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ContextTypes
from telegram.error import Forbidden
from Secrets import OWNER_IDS
import GlobalVariables
from SupabaseClient import get_user_credits_from_supabase, create_user_credits_in_supabase, update_user_credits_in_supabase
from Utils import extract_cards_from_text, safe_edit_message, safe_send_reply
# Import processing functions from FileProcessors
from FileProcessors import process_stripe_cards_from_file, process_braintree_cards_from_file, process_stripe_charge_cards_from_file
from StripeAuth import check_card_stripe
from BraintreeAuth import check_card_braintree
from StripeCharged import check_card_stripe_charge
import asyncio
import aiohttp
import secrets
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

async def handle_file_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles file uploads and processes cards from the file.
    """
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    
    if not update.message or not update.message.document:
        return
    
    document = update.message.document
    
    # Check file size (max 10MB)
    if document.file_size > 10 * 1024 * 1024:
        try:
            await update.message.reply_text(
                "<b>❌ File too large. Please upload a file smaller than 10MB.</b>",
                parse_mode='HTML'
            )
        except Forbidden:
            pass
        return
    
    # Check file type (only allow .txt files)
    if not document.file_name.lower().endswith('.txt'):
        try:
            await update.message.reply_text(
                "<b>❌ Please upload a .txt file only.</b>",
                parse_mode='HTML'
            )
        except Forbidden:
            pass
        return
    
    try:
        # Send processing message
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        processing_message = await update.message.reply_text(
            "<b>Analyzing Cards🤫 Please wait</b>",
            parse_mode='HTML'
        )
        
        # Download the file
        file = await context.bot.get_file(document.file_id)
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w+b', delete=False, suffix='.txt') as temp_file:
            temp_file_path = temp_file.name
        
        try:
            # Download file content
            file_content = await file.download_as_bytearray()
            
            # Write to temporary file
            with open(temp_file_path, 'wb') as f:
                f.write(file_content)
            
            # Read file content
            with open(temp_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                file_text = f.read()
            
            # Extract cards from file
            stripe_cards, braintree_cards = extract_cards_from_text(file_text)
            
            # For file uploads, ALL cards should be checked with Stripe Auth first
            # The dot method is only for individual card checks
            all_cards = stripe_cards + braintree_cards
            
            # Count before removing duplicates
            original_total_count = len(all_cards)
            
            # Remove duplicates while preserving order
            all_cards = list(dict.fromkeys(all_cards))
            
            total_cards = len(all_cards)
            duplicates_removed = original_total_count - total_cards
            
            # Check if user is already processing cards (only for multiple cards)
            if total_cards > 1 and user_id in GlobalVariables.ACTIVE_USERS:
                await processing_message.edit_text(
                    "<b>❌ You already have a card check in progress</b>\n\n"
                    "<b>Please wait for the current check to complete</b>\n"
                    "<b>before starting a new one.</b>",
                    parse_mode='HTML'
                )
                return
            
            # Mark user as active AFTER the concurrency check
            GlobalVariables.ACTIVE_USERS[user_id] = True
            
            # Limit to prevent abuse (max 1000 cards per file)
            if total_cards > 1000:
                await processing_message.edit_text(
                    f"<b>❌ Too many cards in file</b>\n\n"
                    f"<b>Found {total_cards} cards, but maximum allowed is 1000.</b>\n"
                    f"<b>Please split your file into smaller chunks.</b>",
                    parse_mode='HTML'
                )
                return
            
            if total_cards == 0:
                await processing_message.edit_text(
                    "<b>❌ No valid card formats found in the uploaded file.</b>\n\n"
                    "<b>Please ensure your file contains cards in the format:</b>\n"
                    "<code>CARD_NUMBER|MM|YY|CVC</code>\n"
                    "<b>or</b>\n"
                    "<code>CARD_NUMBER/MM/YYYY/CVC</code>\n\n"
                    "<b>All cards will be checked with Stripe Auth first.</b>",
                    parse_mode='HTML'
                )
                return
            
            # Check credits
            current_credits = await get_user_credits_from_supabase(user_id)
            is_owner = user_id in OWNER_IDS
            
            if not is_owner and current_credits < total_cards:
                await processing_message.edit_text(
                    f"<b>❌ Insufficient credits</b>\n\n"
                    f"<b>You need {total_cards} credits but have {current_credits} credits.</b>\n"
                    f"<b>Please add more credits to continue.</b>",
                    parse_mode='HTML'
                )
                return
            
            # Store cards in context for gateway selection
            context.user_data['file_cards'] = all_cards
            context.user_data['file_user_id'] = user_id
            context.user_data['file_chat_id'] = chat_id
            context.user_data['file_current_credits'] = current_credits
            context.user_data['file_is_owner'] = is_owner
            context.user_data['file_original_message'] = update.message
            
            # Ask user to select gateway
            if total_cards == 1:
                # For single card, proceed directly with Stripe Auth
                await processing_message.edit_text(
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Auth</b>",
                    parse_mode='HTML'
                )
                await process_stripe_cards_from_file(context, all_cards, user_id, chat_id, current_credits, is_owner, processing_message, update.message)
            else:
                # For multiple cards, show gateway selection
                inline_keyboard = [
                    [
                        InlineKeyboardButton("Stripe Auth 🟢", callback_data=f"file_gateway_stripe_{secrets.token_urlsafe(8)}"),
                        InlineKeyboardButton("Braintree Auth 🟩", callback_data=f"file_gateway_braintree_{secrets.token_urlsafe(8)}")
                    ],
                    [
                        InlineKeyboardButton("Premium Stripe Charge 💥", callback_data=f"file_gateway_stripe_charge_{secrets.token_urlsafe(8)}")
                    ]
                ]
                reply_markup = InlineKeyboardMarkup(inline_keyboard)
                
                await processing_message.edit_text(
                    f"<b>📋Cards Checked : {total_cards}</b>\n"
                    f"<b>How you want to check these cards ?</b>",
                    parse_mode='HTML',
                    reply_markup=reply_markup
                )
            
        finally:
            # Clean up temporary file
            try:
                os.unlink(temp_file_path)
            except:
                pass
            
            # Remove user from active users
            if user_id in GlobalVariables.ACTIVE_USERS:
                del GlobalVariables.ACTIVE_USERS[user_id]
                
    except Exception as e:
        print(f"Error processing uploaded file: {e}")
        traceback.print_exc()
        try:
            await processing_message.edit_text(
                "<b>❌ Error processing the uploaded file. Please try again.</b>",
                parse_mode='HTML'
            )
        except Forbidden:
            pass
        finally:
            # Remove user from active users
            if user_id in GlobalVariables.ACTIVE_USERS:
                del GlobalVariables.ACTIVE_USERS[user_id]


# Processing functions moved to FileProcessors.py 