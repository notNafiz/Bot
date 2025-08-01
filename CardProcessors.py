import asyncio
import traceback
import time
import secrets
import aiohttp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.error import Forbidden
from Secrets import OWNER_IDS
from GlobalVariables import BRAINTREE_SESSIONS, STRIPE_CHARGE_SESSIONS
from SupabaseClient import (
    get_user_credits_from_supabase,
    update_user_credits_in_supabase,
    is_premium_user_in_supabase
)
from StripeAuth import check_card_stripe
from BraintreeAuth import check_card_braintree
from StripeCharged import check_cards_stripe_charge_sequential
from Utils import safe_edit_message, safe_send_reply

async def process_braintree_cards(update, context, braintree_card_inputs, user_id, chat_id):
    """
    Process Braintree cards asynchronously to avoid blocking
    """
    import GlobalVariables
    
    # Mark user as active (concurrency check already done in MessageHandlers.py)
    GlobalVariables.ACTIVE_USERS[user_id] = True

    try:
        # Remove duplicates while preserving order
        unique_braintree_cards = list(dict.fromkeys(braintree_card_inputs))
        total_cards = len(unique_braintree_cards)

        # Check credits first
        current_credits = await get_user_credits_from_supabase(user_id)
        is_owner = user_id in OWNER_IDS
        is_premium = await is_premium_user_in_supabase(user_id)
        
        if not is_owner and not is_premium and current_credits < total_cards:
            try:
                from Buttons import reply_markup
                await update.message.reply_text(
                    f"<b>❌ You do not have enough credits</b>\n\n"
                    f"<b>⚠️ Please add more credits to continue</b>",
                    reply_markup=reply_markup,
                    parse_mode='HTML')
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending insufficient credits message for braintree: {e}")
                traceback.print_exc()
            return
        
        # Send initial processing message
        try:
            await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
            
            if total_cards == 1:
                # For single card, show card info
                processing_message_text = (
                    f"<b>Card: <code>{unique_braintree_cards[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Braintree Auth</b>"
                )
            else:
                # For multiple cards, show counter messages
                processing_message_text = (
                    f"<b>Valid Card Found : {total_cards}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Cards Left to Check : {total_cards}</b>\n"
                    f"<b>Gateway: Braintree Auth</b>"
                )
            
            processing_message = await update.message.reply_text(
                processing_message_text, parse_mode='HTML'
            )
        except Forbidden:
            return
        except Exception as e:
            print(f"An unexpected error occurred sending processing message for braintree: {e}")
            traceback.print_exc()
            return
        
        MAX_CONCURRENT_BRAINTREE_CHECKS = 10
        approved_cards = []
        declined_cards = []
        cards_processed = 0
        
        # Record start time for actual elapsed time calculation
        start_time = time.time()
        
        # Process cards in batches
        for i in range(0, len(unique_braintree_cards), MAX_CONCURRENT_BRAINTREE_CHECKS):
            batch_cards = unique_braintree_cards[i:i + MAX_CONCURRENT_BRAINTREE_CHECKS]
            
            try:
                tasks = []
                async with aiohttp.ClientSession() as my_session:
                    for card_info in batch_cards:
                        # Add 0.5-second delay per card to avoid server errors
                        async def check_card_with_delay(session, card):
                            await asyncio.sleep(0.5)  # 0.5-second delay
                            return await check_card_braintree(session, card)
                        
                        tasks.append(check_card_with_delay(my_session, card_info))
                    
                    results = await asyncio.gather(*tasks)
                    
                    for status_type, original_card_info, reason, _, delay in results:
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
                        
                        # Update progress after each card result
                        remaining_cards = total_cards - cards_processed
                        if remaining_cards > 0:
                            if total_cards == 1:
                                # For single card, show card info
                                progress_text = (
                                    f"<b>Card: <code>{unique_braintree_cards[0]}</code></b>\n"
                                    f"<b>Status: Checking🔄</b>\n"
                                    f"<b>Gateway: Braintree Auth</b>"
                                )
                            else:
                                # For multiple cards, show counter messages
                                progress_text = (
                                    f"<b>Valid Card Found : {total_cards}</b>\n"
                                    f"<b>Status: Checking🔄</b>\n"
                                    f"<b>Cards Left to Check : {remaining_cards}</b>\n"
                                    f"<b>Gateway: Braintree Auth</b>"
                                )
                            await safe_edit_message(processing_message, progress_text)
                        
            except Exception as e:
                print(f"An unexpected error occurred during Braintree check for user {user_id}: {e}")
                traceback.print_exc()
                await safe_edit_message(processing_message, f"<b>An unexpected error occurred during Braintree check. Please try again.</b>")
                return
        
        # Calculate actual elapsed time (always calculate this)
        elapsed_time = time.time() - start_time
        
        # Initialize reply_markup to None
        reply_markup = None
        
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
                
                # Add approved cards with new lines before and after
                for card in approved_cards:
                    result_message += f"<code>{card}</code>\n"
                
                # Add Delay and Checked on lines for multiple cards
                result_message += f"<b>Delay : {elapsed_time:.2f}s</b>\n"
                result_message += f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
            
            # Store approved cards in global storage for Stripe Charge checking
            reply_markup = None
        else:
            if total_cards == 1:
                # For single card, don't show counter messages
                result_message = (
                    f"<b>Status: Declined ❌</b>\n"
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
        
        # Import and use the keyboard from Buttons.py for the main keyboard
        from Buttons import reply_markup as main_keyboard
        
        # Combine the inline keyboard (if any) with the main keyboard
        if reply_markup:
            # If there's an inline keyboard, we can't combine them, so just use the inline keyboard
            await safe_send_reply(update.message, result_message, reply_markup=reply_markup, include_persistent_keyboard=False)
        else:
            # If no inline keyboard, use the main keyboard
            await safe_send_reply(update.message, result_message, reply_markup=main_keyboard, include_persistent_keyboard=False)
    except Exception as e:
        print(f"An unexpected error occurred during Braintree check for user {user_id}: {e}")
        traceback.print_exc()
        # Only try to edit the processing message if it exists
        try:
            await safe_edit_message(processing_message, f"<b>An unexpected error occurred during Braintree check. Please try again.</b>")
        except:
            pass
    finally:
        # Remove user from active users
        if user_id in GlobalVariables.ACTIVE_USERS:
            del GlobalVariables.ACTIVE_USERS[user_id]

async def process_stripe_charge_cards(update, context, stripe_charge_card_inputs, user_id, chat_id):
    """
    Process Stripe Charge cards asynchronously to avoid blocking
    """
    import GlobalVariables
    
    # Mark user as active (concurrency check already done in MessageHandlers.py)
    GlobalVariables.ACTIVE_USERS[user_id] = True
    
    try:
        # Remove duplicates while preserving order
        unique_stripe_charge_cards = list(dict.fromkeys(stripe_charge_card_inputs))
        total_cards = len(unique_stripe_charge_cards)
    
        # Check credits first
        current_credits = await get_user_credits_from_supabase(user_id)
        is_owner = user_id in OWNER_IDS
        is_premium = await is_premium_user_in_supabase(user_id)
        
        if not is_owner and not is_premium and current_credits < total_cards:
            try:
                from Buttons import reply_markup
                await update.message.reply_text(
                    f"<b>❌ You do not have enough credits</b>\n\n"
                    f"<b>⚠️ Please add more credits to continue</b>",
                    reply_markup=reply_markup,
                    parse_mode='HTML')
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending insufficient credits message for stripe charge: {e}")
                traceback.print_exc()
            return
        
        # Send initial processing message
        try:
            await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
            
            if total_cards == 1:
                # For single card, show card info
                processing_message_text = (
                    f"<b>Card: <code>{unique_stripe_charge_cards[0]}</code></b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Gateway: Stripe Charge</b>"
                )
            else:
                # For multiple cards, show counter messages
                processing_message_text = (
                    f"<b>Valid Card Found : {total_cards}</b>\n"
                    f"<b>Status: Checking🔄</b>\n"
                    f"<b>Cards Left to Check : {total_cards}</b>\n"
                    f"<b>Gateway: Stripe Charge</b>"
                )
            
            processing_message = await update.message.reply_text(
                processing_message_text, parse_mode='HTML'
            )
        except Forbidden:
            return
        except Exception as e:
            print(f"An unexpected error occurred sending processing message for stripe charge: {e}")
            traceback.print_exc()
            return
        
        MAX_CONCURRENT_STRIPE_CHARGE_CHECKS = 10
        charged_cards = []
        declined_cards = []
        card_reasons = {}  # Store specific reasons for each card
        cards_processed = 0
        
        # Record start time for actual elapsed time calculation
        start_time = time.time()
        
        # Process cards sequentially with 1-second delays to prevent IP blocking
        for i in range(0, len(unique_stripe_charge_cards), MAX_CONCURRENT_STRIPE_CHARGE_CHECKS):
            batch_cards = unique_stripe_charge_cards[i:i + MAX_CONCURRENT_STRIPE_CHARGE_CHECKS]
            
            try:
                async with aiohttp.ClientSession() as my_session:
                    # Process cards sequentially with delays instead of concurrently
                    results = await check_cards_stripe_charge_sequential(my_session, batch_cards)
                    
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
                        
                        # Update progress after each card result
                        remaining_cards = total_cards - cards_processed
                        if remaining_cards > 0:
                            if total_cards == 1:
                                # For single card, show card info
                                progress_text = (
                                    f"<b>Card: <code>{unique_stripe_charge_cards[0]}</code></b>\n"
                                    f"<b>Status: Checking🔄</b>\n"
                                    f"<b>Gateway: Stripe Charge</b>"
                                )
                            else:
                                # For multiple cards, show counter messages
                                progress_text = (
                                    f"<b>Valid Card Found : {total_cards}</b>\n"
                                    f"<b>Status: Checking🔄</b>\n"
                                    f"<b>Cards Left to Check : {remaining_cards}</b>\n"
                                    f"<b>Gateway: Stripe Charge</b>"
                                )
                            await safe_edit_message(processing_message, progress_text)
                        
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
                
                # Add charged cards with new lines before and after
                for card in charged_cards:
                    result_message += f"<code>{card}</code>\n"
            
            # Add Delay and Checked on lines for multiple cards
            result_message += f"<b>Delay : {elapsed_time:.2f}s</b>\n"
            result_message += f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
        else:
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
        await safe_send_reply(update.message, result_message, reply_markup=reply_markup, include_persistent_keyboard=False)
    except Exception as e:
        print(f"An unexpected error occurred during Stripe Charge check for user {user_id}: {e}")
        traceback.print_exc()
        # Only try to edit the processing message if it exists
        try:
            await safe_edit_message(processing_message, f"<b>An unexpected error occurred during Stripe Charge check. Please try again.</b>")
        except:
            pass
    finally:
        # Remove user from active users
        if user_id in GlobalVariables.ACTIVE_USERS:
            del GlobalVariables.ACTIVE_USERS[user_id]

async def process_single_stripe_card(update, context, unique_stripe_cards, user_id, chat_id, current_credits, is_premium):
    """
    Process a single Stripe card
    """
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        
        # Create checking status message
        checking_status = (
            f"<b>Card: <code>{unique_stripe_cards[0]}</code></b>\n"
            f"<b>Status: Checking🔄</b>\n"
            f"<b>Gateway: Stripe Auth</b>"
        )
        
        # Record start time for actual elapsed time calculation
        import time
        start_time = time.time()
        
        processing_message = await update.message.reply_text(
            checking_status,
            parse_mode='HTML'
        )
        
        async with aiohttp.ClientSession() as my_session:
            status_type, original_card_info, reason, full_response_json, delay = await check_card_stripe(my_session, unique_stripe_cards[0])
            
            if status_type == "Approved":
                if not is_premium and current_credits > 0:
                    await update_user_credits_in_supabase(user_id, current_credits - 1)
                
                result_message = (
                    f"<b>Card: <code>{original_card_info}</code></b>\n"
                    f"<b>Status: Approved ✅</b>\n"
                    f"<b>Gateway: Stripe Auth</b>\n"
                    f"<b>Delay : {delay:.2f}s</b>\n"
                    f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
                )
            else:
                if not is_premium and current_credits > 0:
                    await update_user_credits_in_supabase(user_id, current_credits - 1)
                
                result_message = (
                    f"<b>Card: <code>{original_card_info}</code></b>\n"
                    f"<b>Status: Declined ❌</b>\n"
                    f"<b>Gateway: Stripe Auth</b>\n"
                    f"<b>Delay : {delay:.2f}s</b>\n"
                    f"<b>Checked on: <a href='https://t.me/PaymentKillerBot'>PaymentKillerBot</a></b>"
                )
            
            try:
                await processing_message.delete()
            except:
                pass
            
            # Import and use the keyboard from Buttons.py
            from Buttons import reply_markup
            await safe_send_reply(update.message, result_message, reply_markup=reply_markup)
    
    except Exception as e:
        print(f"An unexpected error occurred during single Stripe check for user {user_id}: {e}")
        traceback.print_exc() 