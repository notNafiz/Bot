import asyncio
import traceback
import time
import secrets
import aiohttp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ContextTypes
from telegram.error import Forbidden
from Secrets import OWNER_IDS
from GlobalVariables import BRAINTREE_SESSIONS, STRIPE_CHARGE_SESSIONS
from SupabaseClient import get_user_credits_from_supabase, update_user_credits_in_supabase, is_premium_user_in_supabase
from StripeAuth import check_card_stripe
from BraintreeAuth import check_card_braintree
from StripeCharged import check_card_stripe_charge, check_cards_stripe_charge_sequential
from Utils import safe_edit_message, safe_send_reply


async def process_stripe_cards_from_message(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, processing_message, original_message):
    """
    Processes Stripe cards from message gateway selection in batches of 10.
    """
    BATCH_SIZE = 10
    approved_cards = []
    declined_cards = []
    total_cards = len(cards)
    cards_processed = 0
    
    # Send typing action
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    except Exception as e:
        pass
    
    # Process cards in batches of 10
    for batch_start in range(0, len(cards), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(cards))
        batch_cards = cards[batch_start:batch_end]
        batch_number = (batch_start // BATCH_SIZE) + 1
        total_batches = (len(cards) + BATCH_SIZE - 1) // BATCH_SIZE
        
        # Update progress message for current batch
        if total_batches > 1:
            progress_text = (
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Batch: {batch_number}/{total_batches}</b>\n"
                f"<b>Cards in Current Batch: {len(batch_cards)}</b>\n"
                f"<b>Gateway: Stripe Auth</b>"
            )
        else:
            # For single card, include the card information
            if len(cards) == 1:
                progress_text = (
                    f"<b>Card: <code>{cards[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Auth</b>"
                )
            else:
                # For multiple cards, show counter messages
                progress_text = (
                    f"<b>Valid Card Found : {len(cards)}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Auth</b>"
                )
        await safe_edit_message(processing_message, progress_text)
        
        # Record start time for actual elapsed time calculation (only for the final batch)
        if batch_start == 0:
            import time
            start_time = time.time()
        
        # Check credits for this batch
        if not is_owner and not is_premium and current_credits < len(batch_cards):
            await safe_edit_message(processing_message, "<b>❌ Insufficient credits for batch processing</b>")
            return
        
        # Process current batch
        try:
            tasks = []
            async with aiohttp.ClientSession() as my_session:
                for card_info in batch_cards:
                    tasks.append(check_card_stripe(my_session, card_info))
                
                results = await asyncio.gather(*tasks)

                for status_type, original_card_info, reason, full_response_json, delay in results:
                    cards_processed += 1
                    
                    if status_type == "Approved":
                        approved_cards.append(original_card_info)
                        if not is_premium and current_credits > 0:
                            current_credits -= 1
                            await update_user_credits_in_supabase(user_id, current_credits)
                    
                    elif status_type == "Declined":
                        declined_cards.append(original_card_info)
                        if not is_premium and current_credits > 0:
                            current_credits -= 1
                            await update_user_credits_in_supabase(user_id, current_credits)
                    
        except Exception as e:
            print(f"An unexpected error occurred during Stripe check for user {user_id}: {e}")
            traceback.print_exc()
            await safe_edit_message(processing_message, f"<b>An unexpected error occurred during Stripe check. Please try again.</b>")
            return
    
    # Calculate actual elapsed time
    elapsed_time = time.time() - start_time
    
    # Update the processing message with final result
    if approved_cards:
        if total_cards == 1:
            # For single card, show the specific format
            unique_approved_cards = list(dict.fromkeys(approved_cards))  # Remove duplicates while preserving order
            result_message = (
                f"<b>Card: <code>{unique_approved_cards[0]}</code></b>\n"
                f"<b>Status: Approved ✅</b>\n"
                f"<b>Gateway: Stripe Auth</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {len(approved_cards)}</b>\n"
                f"<b>Status: Approved ✅</b>\n"
                f"<b>Gateway: Stripe Auth</b>\n\n"
            )
            
            # Add approved cards with a single Braintree button
            unique_approved_cards = list(dict.fromkeys(approved_cards))  # Remove duplicates while preserving order
            for card in unique_approved_cards:
                result_message += f"<code>{card}</code>\n"
            
            # Add extra newline after last card
            result_message += "\n"
        
        # Store approved cards in global storage for Braintree checking
        if unique_approved_cards:
            # Create a unique session ID for this batch
            session_id = secrets.token_urlsafe(8)
            # Store cards in global storage
            global BRAINTREE_SESSIONS
            BRAINTREE_SESSIONS[session_id] = unique_approved_cards
            
            # Add single button to check all cards with Braintree
            inline_keyboard = [[
                InlineKeyboardButton("Check with Braintree", callback_data=f"check_braintree_batch_{session_id}")
            ]]
            reply_markup = InlineKeyboardMarkup(inline_keyboard)
        else:
            reply_markup = None
        
        result_message += f"<b>Delay : {elapsed_time:.2f}s</b>\n"
        result_message += f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
        
        # Delete the processing message and send result as reply to original message
        try:
            await processing_message.delete()
        except:
            pass
        await safe_send_reply(original_message, result_message, reply_markup=reply_markup, include_persistent_keyboard=False)
    else:
        if total_cards == 1:
            # For single card, show card info
            result_message = (
                f"<b>Card: <code>{cards[0]}</code></b>\n"
                f"<b>Status: Declined ❌</b>\n"
                f"<b>Gateway: Stripe Auth</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: All the cards Declined ❌</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        
        # Delete the processing message and send result as reply to original message
        try:
            await processing_message.delete()
        except:
            pass
        # Import and use the keyboard from Buttons.py
        from Buttons import reply_markup
        await safe_send_reply(original_message, result_message, reply_markup=reply_markup, include_persistent_keyboard=False)


async def process_braintree_cards_from_message(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, processing_message, original_message):
    """
    Processes Braintree cards from message gateway selection in batches of 10.
    """
    BATCH_SIZE = 10
    approved_cards = []
    declined_cards = []
    total_cards = len(cards)
    cards_processed = 0
    
    # Send typing action
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    except Exception as e:
        pass
    
    # Process cards in batches of 10
    for batch_start in range(0, len(cards), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(cards))
        batch_cards = cards[batch_start:batch_end]
        batch_number = (batch_start // BATCH_SIZE) + 1
        total_batches = (len(cards) + BATCH_SIZE - 1) // BATCH_SIZE
        
        # Update progress message for current batch
        if total_batches > 1:
            progress_text = (
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Batch: {batch_number}/{total_batches}</b>\n"
                f"<b>Cards in Current Batch: {len(batch_cards)}</b>\n"
                f"<b>Gateway: Braintree Auth</b>"
            )
        else:
            # For single card, include the card information
            if len(cards) == 1:
                progress_text = (
                    f"<b>Card: <code>{cards[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Braintree Auth</b>"
                )
            else:
                # For multiple cards, show counter messages
                progress_text = (
                    f"<b>Valid Card Found : {len(cards)}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Braintree Auth</b>"
                )
        await safe_edit_message(processing_message, progress_text)
        
        # Record start time for actual elapsed time calculation (only for the final batch)
        if batch_start == 0:
            import time
            start_time = time.time()
        
        # Check credits for this batch
        if not is_owner and not is_premium and current_credits < len(batch_cards):
            await safe_edit_message(processing_message, "<b>❌ Insufficient credits for batch processing</b>")
            return
        
        # Process current batch sequentially to avoid race conditions
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            async with aiohttp.ClientSession(timeout=timeout) as my_session:
                # Process cards sequentially with delays to prevent race conditions
                for card_info in batch_cards:
                    # Add 1-second delay between cards to avoid race conditions
                    await asyncio.sleep(1.0)
                    
                    status_type, original_card_info, reason, _, delay = await check_card_braintree(my_session, card_info)
                    cards_processed += 1
                    
                    if status_type == "Approved":
                        approved_cards.append(original_card_info)
                        if not is_premium and current_credits > 0:
                            current_credits -= 1
                            await update_user_credits_in_supabase(user_id, current_credits)
                    
                    elif status_type == "Declined":
                        declined_cards.append(original_card_info)
                        if not is_premium and current_credits > 0:
                            current_credits -= 1
                            await update_user_credits_in_supabase(user_id, current_credits)
                    
        except Exception as e:
            print(f"An unexpected error occurred during Braintree check for user {user_id}: {e}")
            traceback.print_exc()
            await safe_edit_message(processing_message, f"<b>An unexpected error occurred during Braintree check. Please try again.</b>")
            return
    
    # Calculate actual elapsed time
    elapsed_time = time.time() - start_time
    
    # Update the processing message with final result
    if approved_cards:
        if total_cards == 1:
            # For single card, show the specific format
            result_message = (
                f"<b>Card: <code>{approved_cards[0]}</code></b>\n"
                f"<b>Status: Approved ✅</b>\n"
                f"<b>Gateway: Braintree Auth</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {len(approved_cards)}</b>\n"
                f"<b>Status: Approved ✅</b>\n"
                f"<b>Gateway: Braintree Auth</b>\n\n"
            )
            
            # Add approved cards
            for card in approved_cards:
                result_message += f"<code>{card}</code>\n"
            
            # Add extra newline after last card
            result_message += "\n"
            
            # Add Delay and Checked on lines for multiple cards
            result_message += f"<b>Delay : {elapsed_time:.2f}s</b>\n"
            result_message += f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
        
        # Store approved cards in global storage for Stripe Charge checking
        reply_markup = None
    else:
        if total_cards == 1:
            # For single card, show card info
            result_message = (
                f"<b>Card: <code>{cards[0]}</code></b>\n"
                f"<b>Status: Declined ❌</b>\n"
                f"<b>Gateway: Braintree Auth</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: All the cards Declined ❌</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        reply_markup = None
    
    # Delete the processing message and send result as reply to original message
    try:
        await processing_message.delete()
    except:
        pass
    await safe_send_reply(original_message, result_message, reply_markup=reply_markup, include_persistent_keyboard=False)


async def process_stripe_charge_cards_from_message(context, cards, user_id, chat_id, current_credits, is_owner, is_premium, processing_message, original_message):
    """
    Processes Stripe Charge cards from message gateway selection in batches of 10.
    """
    BATCH_SIZE = 10
    charged_cards = []
    declined_cards = []
    card_reasons = {}  # Store specific reasons for each card
    total_cards = len(cards)
    cards_processed = 0
    
    # Send typing action
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    except Exception as e:
        pass
    
    # Process cards in batches of 10
    for batch_start in range(0, len(cards), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(cards))
        batch_cards = cards[batch_start:batch_end]
        batch_number = (batch_start // BATCH_SIZE) + 1
        total_batches = (len(cards) + BATCH_SIZE - 1) // BATCH_SIZE
        
        # Update progress message for current batch
        if total_batches > 1:
            progress_text = (
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Batch: {batch_number}/{total_batches}</b>\n"
                f"<b>Cards in Current Batch: {len(batch_cards)}</b>\n"
                f"<b>Gateway: Stripe Charge</b>"
            )
        else:
            # For single card, include the card information
            if len(cards) == 1:
                progress_text = (
                    f"<b>Card: <code>{cards[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Charge</b>"
                )
            else:
                # For multiple cards, show counter messages
                progress_text = (
                    f"<b>Valid Card Found : {len(cards)}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Charge</b>"
                )
        await safe_edit_message(processing_message, progress_text)
        
        # Record start time for actual elapsed time calculation (only for the final batch)
        if batch_start == 0:
            import time
            start_time = time.time()
        
        # Check credits for this batch
        if not is_owner and not is_premium and current_credits < len(batch_cards):
            await safe_edit_message(processing_message, "<b>❌ Insufficient credits for batch processing</b>")
            return
        
        # Process current batch sequentially with 1-second delays to prevent IP blocking
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            async with aiohttp.ClientSession(timeout=timeout) as my_session:
                # Process cards sequentially with delays instead of concurrently
                
                # Add timeout handling for sequential Stripe Charge
                async def check_stripe_sequential_with_timeout(session, cards):
                    try:
                        return await asyncio.wait_for(check_cards_stripe_charge_sequential(session, cards), timeout=25 * len(cards))
                    except asyncio.TimeoutError:
                        # Return timeout results for all cards
                        return [("Declined", card, "<b>Gateway Died (Timeout)</b>", None, 25.0) for card in cards]
                
                results = await check_stripe_sequential_with_timeout(my_session, batch_cards)
                
                for status_type, original_card_info, reason, server_response, delay in results:
                    cards_processed += 1
                    
                    if status_type == "Charged":
                        charged_cards.append(original_card_info)
                        card_reasons[original_card_info] = reason
                        if not is_premium and current_credits > 0:
                            current_credits -= 1
                            await update_user_credits_in_supabase(user_id, current_credits)
                    
                    elif status_type == "Declined":
                        declined_cards.append(original_card_info)
                        card_reasons[original_card_info] = reason
                        if not is_premium and current_credits > 0:
                            current_credits -= 1
                            await update_user_credits_in_supabase(user_id, current_credits)
            
        except Exception as e:
            print(f"An unexpected error occurred during Stripe Charge check for user {user_id}: {e}")
            traceback.print_exc()
            await safe_edit_message(processing_message, f"<b>An unexpected error occurred during Stripe Charge check. Please try again.</b>")
            return
    
    # Calculate actual elapsed time
    elapsed_time = time.time() - start_time
    
    # Update the processing message with final result
    if charged_cards:
        if total_cards == 1:
            # For single card, show the specific format
            result_message = (
                f"<b>Card: <code>{charged_cards[0]}</code></b>\n"
                f"<b>Status: Charged 🔥</b>\n"
                f"<b>Gateway: Stripe Charge</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {len(charged_cards)}</b>\n"
                f"<b>Status: Charged 🔥</b>\n"
                f"<b>Gateway: Stripe Charge</b>\n\n"
            )
            
            # Add charged cards
            for card in charged_cards:
                result_message += f"<code>{card}</code>\n"
            
            # Add extra newline after last card
            result_message += "\n"
        
        result_message += f"<b>Delay : {elapsed_time:.2f}s</b>\n"
        result_message += f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
    else:
        # Calculate actual elapsed time for declined cards case
        if total_cards == 1:
            # For single card, show the specific format
            result_message = (
                f"<b>Card: <code>{declined_cards[0]}</code></b>\n"
                f"<b>Status: Declined ❌</b>\n"
                f"<b>Gateway: Stripe Charge</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: All the cards Declined ❌</b>\n"
                f"<b>Gateway: Stripe Charge</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
    
    # Delete the processing message and send result as reply to original message
    try:
        await processing_message.delete()
    except:
        pass
    # Import and use the keyboard from Buttons.py
    from Buttons import reply_markup
    await safe_send_reply(original_message, result_message, reply_markup=reply_markup, include_persistent_keyboard=False) 