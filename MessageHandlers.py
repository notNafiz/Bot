import asyncio
import traceback
import time
import secrets
import re
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ContextTypes
from telegram.error import Forbidden
from Secrets import OWNER_IDS
from GlobalVariables import DOMAIN, PK, BRAINTREE_DOMAIN, WORDPRESS_COOKIES, BRAINTREE_SESSIONS, STRIPE_CHARGE_SESSIONS
from SupabaseClient import (
    get_user_credits_from_supabase, 
    create_user_credits_in_supabase,
    update_user_credits_in_supabase,
    load_redeem_code_from_supabase,
    delete_redeem_code_from_supabase,
    load_bot_settings_from_supabase,
    is_premium_user_in_supabase
)
from StripeAuth import check_card_stripe
from BraintreeAuth import check_card_braintree
from StripeCharged import check_card_stripe_charge, check_cards_stripe_charge_sequential
from Utils import safe_edit_message, safe_send_reply

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles incoming text messages, checking for card details or redeem codes.
    """
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if not update.message or not update.message.text:
        return

    user_input = update.message.text.strip()

    if user_input == "Profile":
        from Commands import profile_command
        await profile_command(update, context)
        return
    elif user_input == "Help":
        from Commands import help_command
        await help_command(update, context)
        return

    import GlobalVariables
    if not GlobalVariables.DOMAIN or not GlobalVariables.PK or not GlobalVariables.BRAINTREE_DOMAIN or not GlobalVariables.WORDPRESS_COOKIES:
        await load_bot_settings_from_supabase()
        if not GlobalVariables.DOMAIN or not GlobalVariables.PK or not GlobalVariables.BRAINTREE_DOMAIN or not GlobalVariables.WORDPRESS_COOKIES:
            if user_id in OWNER_IDS:
                try:
                    await update.message.reply_text(
                        "<b>Bot settings (PK/DOMAIN/BRAINTREE_DOMAIN/WORDPRESS_COOKIES) are not loaded. Please contact an admin.</b>",
                        parse_mode='HTML')
                except Forbidden:
            
                    pass
                except Exception as e:
                    print(f"An unexpected error occurred while sending bot settings error message: {e}")
                    traceback.print_exc()
                return
            else:
                try:
                    await update.message.reply_text(
                        "<b>❌ Server error, Please contact the owner</b>",
                        parse_mode='HTML')
                except Forbidden:
            
                    pass
                except Exception as e:
                    print(f"An unexpected error occurred while sending generic server error message: {e}")
                    traceback.print_exc()
                return

    braintree_card_regex = r'^\.\s*(\d{13,19}[|/]\d{1,2}[|/]\d{2,4}[|/]\d{3,4})'
    stripe_charge_card_regex = r'^,\s*(\d{13,19}[|/]\d{1,2}[|/]\d{2,4}[|/]\d{3,4})'
    stripe_card_regex = r'\d{13,19}[|/]\d{1,2}[|/]\d{2,4}[|/]\d{3,4}'
    
    braintree_card_inputs = re.findall(braintree_card_regex, user_input)
    stripe_charge_card_inputs = re.findall(stripe_charge_card_regex, user_input)
    stripe_card_inputs = re.findall(stripe_card_regex, user_input)
    
    # Check card limits for all types
    total_cards_found = len(braintree_card_inputs) + len(stripe_charge_card_inputs) + len(stripe_card_inputs)
    if total_cards_found > 1000:
        try:
            await update.message.reply_text(
                f"<b>❌ Too many cards in message</b>\n\n"
                f"<b>Found {total_cards_found} cards, but maximum allowed is 1000.</b>\n"
                f"<b>Please split your cards into smaller messages.</b>",
                parse_mode='HTML'
            )
        except Forbidden:
    
            pass
        except Exception as e:
            print(f"An unexpected error occurred sending card limit error message: {e}")
            traceback.print_exc()
        return
    
    if braintree_card_inputs:
        # Check if user is already processing cards (only for multiple cards)
        if len(braintree_card_inputs) > 1 and user_id in GlobalVariables.ACTIVE_USERS:
            try:
                await update.message.reply_text(
                    "<b>❌ You already have a card check in progress</b>\n\n"
                    "<b>Please wait for the current check to complete</b>\n"
                    "<b>before starting a new one.</b>",
                    parse_mode='HTML'
                )
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending concurrency error message: {e}")
                traceback.print_exc()
            return
        
        # Import and use card processor
        from CardProcessors import process_braintree_cards
        await process_braintree_cards(update, context, braintree_card_inputs, user_id, chat_id)
        return

    elif stripe_charge_card_inputs:
        # Check if user is already processing cards (only for multiple cards)
        if len(stripe_charge_card_inputs) > 1 and user_id in GlobalVariables.ACTIVE_USERS:
            try:
                await update.message.reply_text(
                    "<b>❌ You already have a card check in progress</b>\n\n"
                    "<b>Please wait for the current check to complete</b>\n"
                    "<b>before starting a new one.</b>",
                    parse_mode='HTML'
                )
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending concurrency error message: {e}")
                traceback.print_exc()
            return
        
        # Import and use card processor
        from CardProcessors import process_stripe_charge_cards
        await process_stripe_charge_cards(update, context, stripe_charge_card_inputs, user_id, chat_id)
        return

    elif stripe_card_inputs:
        # Remove duplicates while preserving order
        unique_stripe_cards = list(dict.fromkeys(stripe_card_inputs))
        total_cards = len(unique_stripe_cards)
        
        # Check credits first
        current_credits = await get_user_credits_from_supabase(user_id)
        user_exists_check_response = None
        try:
            from SupabaseClient import supabase, SUPABASE_USER_CREDITS_TABLE
            user_exists_check_response = supabase.from_(
                SUPABASE_USER_CREDITS_TABLE).select("user_id").eq(
                        "user_id", user_id).execute()
            if not user_exists_check_response.data:
                await create_user_credits_in_supabase(user_id, 0)
                current_credits = 0
        except:
            pass

        is_owner = user_id in OWNER_IDS
        is_premium = await is_premium_user_in_supabase(user_id)

        if not is_owner and not is_premium and current_credits < total_cards:
            try:
                await update.message.reply_text(
                    f"<b>❌ You do not have enough credits</b>\n\n"
                    f"<b>⚠️ Please add more credits to continue</b>",
                    parse_mode='HTML')
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending insufficient credits message for stripe: {e}")
                traceback.print_exc()
            return
        
        # Store cards in context for gateway selection
        context.user_data['message_cards'] = unique_stripe_cards
        context.user_data['message_user_id'] = user_id
        context.user_data['message_chat_id'] = chat_id
        context.user_data['message_current_credits'] = current_credits
        context.user_data['message_is_owner'] = is_owner
        context.user_data['message_original_message'] = update.message
        
        # Ask user to select gateway
        if total_cards == 1:
            # For single card, proceed directly with Stripe Auth
            from CardProcessors import process_single_stripe_card
            await process_single_stripe_card(update, context, unique_stripe_cards, user_id, chat_id, current_credits, is_premium)
            return
        else:
            # For multiple cards, show gateway selection
            inline_keyboard = [
                [
                    InlineKeyboardButton("Stripe Auth 🟢", callback_data=f"message_gateway_stripe_{secrets.token_urlsafe(8)}"),
                    InlineKeyboardButton("Braintree Auth 🟩", callback_data=f"message_gateway_braintree_{secrets.token_urlsafe(8)}")
                ],
                [
                    InlineKeyboardButton("Premium Stripe Charge 💥", callback_data=f"message_gateway_stripe_charge_{secrets.token_urlsafe(8)}")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(inline_keyboard)
            
            await update.message.reply_text(
                f"<b>📋Cards Checked : {total_cards}</b>\n"
                f"<b>How you want to check these cards ?</b>",
                parse_mode='HTML',
                reply_markup=reply_markup
            )
            return

    redeem_match = re.fullmatch(r"PK[0-9A-Z]{5}", user_input)
    if redeem_match:
        code = user_input
        try:
            await context.bot.send_chat_action(chat_id=chat_id,
                                            action=ChatAction.TYPING)
        except Forbidden:
            pass

        credits_to_add = await load_redeem_code_from_supabase(code)

        if credits_to_add is not None:
            current_credits = await get_user_credits_from_supabase(user_id)

            success_update_or_create = await update_user_credits_in_supabase(
                user_id, current_credits + credits_to_add)

            if not success_update_or_create:
                try:
                    await update.message.reply_text(
                        f"<b>❌ Error updating user credits in database. Please contact support.</b>",
                        parse_mode='HTML')
                except Forbidden:
                    pass
                except Exception as e:
                    print(f"An unexpected error occurred sending credit update error message for redeem code: {e}")
                    traceback.print_exc()
                return

            updated_credits = current_credits + credits_to_add

            delete_success = await delete_redeem_code_from_supabase(code)
            if not delete_success:
                pass

            credits_added_word = "credit" if credits_to_add == 1 else "credits"
            current_credits_word = "credit" if updated_credits == 1 else "credits"

            final_display_message = (
                f"<b>🎉 Successfully redeemed {credits_to_add} {credits_added_word}!</b>\n"
                f"<b>You now have {updated_credits} {current_credits_word}.</b>"
            )

            try:
                await update.message.reply_text(f"{final_display_message}",
                                                parse_mode='HTML')
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending redeem success message: {e}")
                traceback.print_exc()

        else:
            try:
                await update.message.reply_text(
                    f"<b>❌ Invalid or already used redeem code.</b>",
                    parse_mode='HTML')
            except Forbidden:
                pass
            except Exception as e:
                print(f"An unexpected error occurred sending invalid redeem code message: {e}")
                traceback.print_exc()
        return

    try:
        await update.message.reply_text("<b>I didn't understand that command.</b>",
                                        parse_mode='HTML')
    except Forbidden:
        pass
    except Exception as e:
        print(f"An unexpected error occurred sending unrecognized command message: {e}")
        traceback.print_exc() 