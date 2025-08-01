import re
import random
import string
import secrets
import asyncio
import traceback
from telegram.error import Forbidden

def normalize_domain_url(url: str) -> str:
    """
    Normalizes a domain URL to always start with 'https://' and end with '/'.
    """
    url = re.sub(r'^(http:\/\/|https:\/\/)?(www\.)?', '', url, flags=re.IGNORECASE)

    if not url.startswith('https://'):
        url = 'https://' + url

    if not url.endswith('/'):
        url += '/'
    return url


def parseX(data, start, end):
    """
    Parses a substring from data between given start and end markers.
    """
    try:
        star = data.index(start) + len(start)
        last = data.index(end, star)
        return data[star:last]
    except ValueError:
        return "None"


def generate_unique_code(length=7):
    """
    Generates a unique redeem code.
    """
    characters = string.ascii_uppercase + string.digits
    return "PK" + ''.join(random.choice(characters) for i in range(length - 2))


def extract_cards_from_text(text_content: str) -> tuple[list, list]:
    """
    Extracts card information from text content.
    Returns tuple of (stripe_cards, braintree_cards)
    """
    stripe_card_regex = r'\d{13,19}[|/]\d{1,2}[|/]\d{2,4}[|/]\d{3,4}'
    braintree_card_regex = r'^\.\s*(\d{13,19}[|/]\d{1,2}[|/]\d{2,4}[|/]\d{3,4})'
    
    # Extract all potential cards
    all_cards = re.findall(stripe_card_regex, text_content)
    
    stripe_cards = []
    braintree_cards = []
    
    # Use sets to track unique cards
    seen_stripe_cards = set()
    seen_braintree_cards = set()
    
    for card in all_cards:
        card = card.strip()
        # Validate card format
        if validate_card_format(card):
            # Check if it's a braintree card (starts with .)
            if re.match(braintree_card_regex, f".{card}"):
                if card not in seen_braintree_cards:
                    braintree_cards.append(card)
                    seen_braintree_cards.add(card)
            else:
                if card not in seen_stripe_cards:
                    stripe_cards.append(card)
                    seen_stripe_cards.add(card)
    
    return stripe_cards, braintree_cards


def validate_card_format(card: str) -> bool:
    """
    Validates if a card string is in the correct format and not expired.
    """
    try:
        parts = re.split(r'[|/]', card)
        if len(parts) != 4:
            return False
        
        card_number, month, year, cvc = parts
        
        # Validate card number (13-19 digits)
        if not re.match(r'^\d{13,19}$', card_number):
            return False
        
        # Validate month (01-12)
        if not re.match(r'^\d{1,2}$', month) or not (1 <= int(month) <= 12):
            return False
        
        # Validate year (2 or 4 digits)
        if not re.match(r'^\d{2,4}$', year):
            return False
        
        # Validate CVC (3-4 digits)
        if not re.match(r'^\d{3,4}$', cvc):
            return False
        
        # Check if card is expired
        import datetime
        current_date = datetime.datetime.now()
        
        # Normalize year to 4 digits
        if len(year) == 2:
            year = "20" + year
        
        # Create expiration date
        try:
            exp_month = int(month)
            exp_year = int(year)
            exp_date = datetime.datetime(exp_year, exp_month, 1)
            
            # Add one month to get the end of the expiration month
            if exp_month == 12:
                exp_date = datetime.datetime(exp_year + 1, 1, 1)
            else:
                exp_date = datetime.datetime(exp_year, exp_month + 1, 1)
            
            # Check if card is expired
            if current_date >= exp_date:
                return False
                
        except ValueError:
            return False
        
        return True
    except:
        return False


async def safe_edit_message(message, new_text, parse_mode='HTML', reply_markup=None):
    """
    Safely edit a message and handle the 'Message is not modified' error gracefully.
    """
    try:
        await message.edit_text(
            text=new_text,
            parse_mode=parse_mode,
            reply_markup=reply_markup
        )
    except Forbidden:
        # Handle forbidden error silently
        pass
    except Exception as e:
        if "Message is not modified" in str(e):
            # This is expected when content hasn't changed, so we ignore it
            pass
        else:
            print(f"An unexpected error occurred editing message: {e}")
            traceback.print_exc()


async def safe_send_reply(original_message, text, parse_mode='HTML', reply_markup=None, include_persistent_keyboard=True):
    """
    Safely send a reply to the original message and handle errors gracefully.
    
    Args:
        original_message: The original message to reply to
        text: The text to send
        parse_mode: The parse mode for the text (default: 'HTML')
        reply_markup: Custom reply markup (default: None)
        include_persistent_keyboard: Whether to include the persistent keyboard (default: True)
    """
    try:
        # If include_persistent_keyboard is False, don't add the persistent keyboard
        if not include_persistent_keyboard:
            final_reply_markup = reply_markup
        else:
            # If no custom reply_markup is provided, use the persistent keyboard
            if reply_markup is None:
                from Buttons import reply_markup as persistent_keyboard
                final_reply_markup = persistent_keyboard
            else:
                final_reply_markup = reply_markup
        
        await original_message.reply_text(
            text=text,
            parse_mode=parse_mode,
            reply_markup=final_reply_markup
        )
    except Forbidden:
        # Handle forbidden error silently
        pass
    except Exception as e:
        print(f"An unexpected error occurred sending reply message: {e}")
        traceback.print_exc() 