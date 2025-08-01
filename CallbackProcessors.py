import asyncio
import traceback
import time
import secrets
import aiohttp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ContextTypes
from telegram.error import Forbidden, BadRequest
from Secrets import OWNER_IDS
import GlobalVariables
from GlobalVariables import BRAINTREE_SESSIONS, STRIPE_CHARGE_SESSIONS
from SupabaseClient import get_user_credits_from_supabase, update_user_credits_in_supabase, is_premium_user_in_supabase
from BraintreeAuth import check_card_braintree
from StripeCharged import check_card_stripe_charge, check_cards_stripe_charge_sequential
from Utils import safe_edit_message, safe_send_reply


async def process_batch_braintree_cards(context, session_id, card_list, user_id, chat_id, query):
    """
    Processes batch Braintree cards from callback.
    """
    # Check if user is already processing cards (only for multiple cards)
    if len(card_list) > 1 and user_id in GlobalVariables.ACTIVE_USERS:
        await safe_edit_message(query.message, "<b>❌ You already have a card check in progress</b>\n\n<b>Please wait for the current check to complete</b>\n<b>before starting a new one.</b>")
        return
    
    # Mark user as active
    GlobalVariables.ACTIVE_USERS[user_id] = True
    # Send "Checking" message immediately
    try:
        if len(card_list) == 1:
            # For single card, show card info
            checking_message_text = (
                f"<b>Card: <code>{card_list[0]}</code></b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Gateway: Braintree Auth</b>"
            )
        else:
            # For multiple cards, show counter messages
            checking_message_text = (
                f"<b>Valid Card Found : {len(card_list)}</b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Gateway: Braintree Auth</b>"
            )
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        
        # Send checking status as reply to original message
        await safe_send_reply(query.message, checking_message_text)
        
        # Record start time for actual elapsed time calculation
        import time
        start_time = time.time()
        
        checking_message = await context.bot.send_message(
            chat_id=chat_id,
            text=checking_message_text,
            parse_mode='HTML'
        )
    except Forbidden:
        return
    except Exception as e:
        print(f"An unexpected error occurred sending checking message for braintree: {e}")
        traceback.print_exc()
        return
    
    # Check credits first
    current_credits = await get_user_credits_from_supabase(user_id)
    is_owner = user_id in OWNER_IDS
    is_premium = await is_premium_user_in_supabase(user_id)
    
    if not is_owner and not is_premium and current_credits < len(card_list):
        await safe_edit_message(checking_message, "<b>❌ You do not have enough credits</b>\n\n<b>⚠️ Please add more credits to continue</b>")
        return
    
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Forbidden:
        pass
    except BadRequest as e:
        if "Message is not modified" in str(e):
            # This is expected when the message already has no reply markup
            pass
        else:
            print(f"BadRequest error while editing message reply markup: {e}")
            traceback.print_exc()
        pass
    except Exception as e:
        print(f"An unexpected error occurred while editing message reply markup: {e}")
        traceback.print_exc()
        pass
    
    # Process all cards in batches of 10
    approved_cards = []
    declined_cards = []
    total_cards = len(card_list)
    cards_processed = 0
    
    # Process cards in batches of 10
    BATCH_SIZE = 10
    for batch_start in range(0, len(card_list), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(card_list))
        batch_cards = card_list[batch_start:batch_end]
        batch_number = (batch_start // BATCH_SIZE) + 1
        total_batches = (len(card_list) + BATCH_SIZE - 1) // BATCH_SIZE
        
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
            # For single card, show card info
            if len(card_list) == 1:
                progress_text = (
                    f"<b>Card: <code>{card_list[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Braintree Auth</b>"
                )
            else:
                progress_text = (
                    f"<b>Valid Card Found : {len(card_list)}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Braintree Auth</b>"
                )
        await safe_edit_message(checking_message, progress_text)
        
        # Check credits for this batch
        if not is_owner and current_credits < len(batch_cards):
            await safe_edit_message(checking_message, "<b>❌ Insufficient credits for batch processing</b>")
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
            await safe_edit_message(checking_message, f"<b>An unexpected error occurred during Braintree check. Please try again.</b>")
            return
    
    # Clean up the session
    if session_id in BRAINTREE_SESSIONS:
        del BRAINTREE_SESSIONS[session_id]
    
    # Calculate actual elapsed time
    elapsed_time = time.time() - start_time
    
    # Update the processing message with final result
    if approved_cards:
        if len(approved_cards) == 1:
            # For single card, show the specific format without extra newlines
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
                f"<b>📋Cards Checked : {len(card_list)}</b>\n"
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
        if len(card_list) == 1:
            # For single card, don't show counter messages
            result_message = (
                f"<b>Status: Declined ❌</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
        else:
            # For multiple cards, show counter messages
            result_message = (
                f"<b>📋Cards Checked : {len(card_list)}</b>\n"
                f"<b>Status: All the cards Declined ❌</b>\n"
                f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            )
    
    # Delete the checking message and send result as reply to original message
    try:
        await checking_message.delete()
    except:
        pass
    try:
        # Reply to the original callback query message
        await query.message.reply_text(
            text=result_message,
            parse_mode='HTML',
            reply_markup=reply_markup
        )
    except Forbidden:
        pass
    except Exception as e:
        print(f"An unexpected error occurred sending result message for braintree batch: {e}")
        traceback.print_exc()
    
    # Remove user from active users
    if user_id in GlobalVariables.ACTIVE_USERS:
        del GlobalVariables.ACTIVE_USERS[user_id]


async def process_single_braintree_card(context, card_info, user_id, chat_id, query):
    """
    Processes single Braintree card from callback.
    """
    # Send "Checking" message immediately
    try:
        checking_message_text = (
            f"<b>Card: <code>{card_info}</code></b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Gateway: Braintree Auth</b>"
        )
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        
        # Send checking status as reply to original message
        await safe_send_reply(query.message, checking_message_text)
        
        # Record start time for actual elapsed time calculation
        import time
        start_time = time.time()
        
        checking_message = await context.bot.send_message(
            chat_id=chat_id,
            text=checking_message_text,
            parse_mode='HTML'
        )
    except Forbidden:
        return
    except Exception as e:
        print(f"An unexpected error occurred sending checking message for braintree: {e}")
        traceback.print_exc()
        return
    
    current_credits = await get_user_credits_from_supabase(user_id)
    is_owner = user_id in OWNER_IDS
    is_premium = await is_premium_user_in_supabase(user_id)

    if not is_owner and not is_premium and current_credits < 1:
        await safe_edit_message(checking_message, "<b>❌ You do not have enough credits</b>\n\n<b>⚠️ Please add more credits to continue</b>")
        return

    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Forbidden:
        pass
    except BadRequest as e:
        if "Message is not modified" in str(e):
            # This is expected when the message already has no reply markup
            pass
        else:
            print(f"BadRequest error while editing message reply markup: {e}")
            traceback.print_exc()
        pass
    except Exception as e:
        print(f"An unexpected error occurred while editing message reply markup: {e}")
        traceback.print_exc()
        pass

    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as my_session:
        status_type, original_card_info, reason, _, delay = await check_card_braintree(my_session, card_info)
    
    result_message = ""
    reply_markup = None
    if status_type == "Approved":
        result_message = (
            f"<b>Card: <code>{original_card_info}</code></b>\n"
            f"<b>Status: Approved ✅</b>\n"
            f"<b>Gateway: Braintree Auth</b>\n"
            f"<b>Delay : {delay:.2f}s</b>\n"
            f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
        )
        
        # For single card, never show "Try to Change 🔥" button
        reply_markup = None
        
        if not is_premium and current_credits > 0:
            current_credits -= 1
            success_deduct = await update_user_credits_in_supabase(user_id, current_credits)
            if not success_deduct:
                await safe_edit_message(checking_message, "<b>Error deducting credit from database. Please contact support.</b>")
                return
                
    elif status_type == "Declined":
        result_message = (
            f"<b>Card: <code>{original_card_info}</code></b>\n"
            f"<b>Status: Declined ❌</b>\n"
            f"<b>Gateway: Braintree Auth</b>\n"
            f"<b>Delay : {delay:.2f}s</b>\n"
            f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
        )
        
        if not is_premium and current_credits > 0:
            current_credits -= 1
            success_deduct = await update_user_credits_in_supabase(user_id, current_credits)
            if not success_deduct:
                await safe_edit_message(checking_message, "<b>Error deducting credit from database. Please contact support.</b>")
                return
    
    # Delete the checking message and send result as reply to original message
    try:
        await checking_message.delete()
    except:
        pass
    try:
        # Reply to the original callback query message
        await query.message.reply_text(
            text=result_message,
            parse_mode='HTML',
            reply_markup=reply_markup
        )
    except Forbidden:
        pass
    except Exception as e:
        print(f"An unexpected error occurred sending result message for braintree single card: {e}")
        traceback.print_exc()


async def process_batch_stripe_charge_cards(context, session_id, card_list, user_id, chat_id, query):
    """
    Processes batch Stripe Charge cards from callback.
    """
    # Check if user is already processing cards (only for multiple cards)
    if len(card_list) > 1 and user_id in GlobalVariables.ACTIVE_USERS:
        await safe_edit_message(query.message, "<b>❌ You already have a card check in progress</b>\n\n<b>Please wait for the current check to complete</b>\n<b>before starting a new one.</b>")
        return
    
    # Mark user as active
    GlobalVariables.ACTIVE_USERS[user_id] = True
    # Send "Checking" message immediately
    try:
        if len(card_list) == 1:
            # For single card, show card info
            checking_message_text = (
                f"<b>Card: <code>{card_list[0]}</code></b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Gateway: Stripe Charge</b>"
            )
        else:
            # For multiple cards, show counter messages
            checking_message_text = (
                f"<b>Valid Card Found : {len(card_list)}</b>\n"
                f"<b>Status: Checking🔄</b>\n"
                f"<b>Gateway: Stripe Charge</b>"
            )
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        
        # Send checking status as reply to original message
        await safe_send_reply(query.message, checking_message_text)
        
        # Record start time for actual elapsed time calculation
        import time
        start_time = time.time()
        
        checking_message = await context.bot.send_message(
            chat_id=chat_id,
            text=checking_message_text,
            parse_mode='HTML'
        )
    except Forbidden:
        return
    except Exception as e:
        print(f"An unexpected error occurred sending checking message for stripe charge: {e}")
        traceback.print_exc()
        return
    
    current_credits = await get_user_credits_from_supabase(user_id)
    is_owner = user_id in OWNER_IDS
    is_premium = await is_premium_user_in_supabase(user_id)

    if not is_owner and not is_premium and current_credits < len(card_list):
        await safe_edit_message(checking_message, "<b>❌ You do not have enough credits</b>\n\n<b>⚠️ Please add more credits to continue</b>")
        return

    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Forbidden:
        pass
    except BadRequest as e:
        if "Message is not modified" in str(e):
            # This is expected when the message already has no reply markup
            pass
        else:
            print(f"BadRequest error while editing message reply markup: {e}")
            traceback.print_exc()
        pass
    except Exception as e:
        print(f"An unexpected error occurred while editing message reply markup: {e}")
        traceback.print_exc()
        pass

    # Process all cards in batches of 10
    charged_cards = []
    declined_cards = []
    card_reasons = {}  # Store specific reasons for each card
    total_cards = len(card_list)
    cards_processed = 0
    BATCH_SIZE = 10
    
    # Process cards in batches of 10
    for batch_start in range(0, len(card_list), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(card_list))
        batch_cards = card_list[batch_start:batch_end]
        batch_number = (batch_start // BATCH_SIZE) + 1
        total_batches = (len(card_list) + BATCH_SIZE - 1) // BATCH_SIZE
        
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
            # For single card, show card info
            if len(card_list) == 1:
                progress_text = (
                    f"<b>Card: <code>{card_list[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Charge</b>"
                )
            else:
                progress_text = (
                    f"<b>Valid Card Found : {len(card_list)}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Charge</b>"
                )
        await safe_edit_message(checking_message, progress_text)
        
        # Check credits for this batch
        if not is_owner and current_credits < len(batch_cards):
            await safe_edit_message(checking_message, "<b>❌ Insufficient credits for batch processing</b>")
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
            await safe_edit_message(checking_message, f"<b>An unexpected error occurred during Stripe Charge check. Please try again.</b>")
            return
    
    # Update the processing message with final result
    if charged_cards:
        if len(charged_cards) == 1:
            # For single card, show the specific format without extra newlines
            elapsed_time = time.time() - start_time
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
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>Status: Charged 🔥</b>\n"
                f"<b>Gateway: Stripe Charge</b>\n\n"
            )
            
            # Add charged cards
            for card in charged_cards:
                result_message += f"<code>{card}</code>\n"
            
            # Calculate actual elapsed time and add Delay and Checked on lines
            elapsed_time = time.time() - start_time
            result_message += f"<b>Delay : {elapsed_time:.2f}s</b>\n"
            result_message += f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
    else:
        # Calculate actual elapsed time for declined cards case
        elapsed_time = time.time() - start_time
        if len(declined_cards) == 1:
            # For single card, show the specific format with actual reason
            specific_reason = card_reasons.get(declined_cards[0], "Declined ❌")
            result_message = (
                f"<b>Card: <code>{declined_cards[0]}</code></b>\n"
                f"<b>Status: {specific_reason}</b>\n"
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
        await checking_message.delete()
    except:
        pass
    try:
        # Reply to the original callback query message
        await query.message.reply_text(
            text=result_message,
            parse_mode='HTML'
        )
    except Forbidden:
        pass
    except Exception as e:
        print(f"An unexpected error occurred sending result message for stripe charge: {e}")
        traceback.print_exc()
    
    # Remove user from active users
    if user_id in GlobalVariables.ACTIVE_USERS:
        del GlobalVariables.ACTIVE_USERS[user_id] 