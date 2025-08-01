from supabase import create_client, Client
import json
import traceback
from Secrets import SUPABASE_URL, SUPABASE_KEY, SUPABASE_USER_CREDITS_TABLE, SUPABASE_BOT_SETTINGS_TABLE, SUPABASE_REDEEM_TABLE, SUPABASE_PREMIUM_USERS_TABLE
from Utils import normalize_domain_url

# Initialize Supabase client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

async def load_bot_settings_from_supabase():
    """
    Loads bot settings (DOMAIN, PK, BRAINTREE_DOMAIN, WORDPRESS_COOKIES) from Supabase.
    """
    import GlobalVariables
    try:
        response = supabase.from_(SUPABASE_BOT_SETTINGS_TABLE).select(
            "setting_name, setting_value").execute()
        if response.data:
            settings = {item['setting_name']: item['setting_value'] for item in response.data}
            GlobalVariables.DOMAIN = settings.get('DOMAIN')
            GlobalVariables.PK = settings.get('PK')
            GlobalVariables.BRAINTREE_DOMAIN = settings.get('BRAINTREE_DOMAIN')
            
            cookies_str = settings.get('WORDPRESS_COOKIES', '{}')
            try:
                GlobalVariables.WORDPRESS_COOKIES = json.loads(cookies_str)
            except json.JSONDecodeError:
                print(f"WARNING: Could not parse WORDPRESS_COOKIES from Supabase: {cookies_str}. Using empty dict.")
                GlobalVariables.WORDPRESS_COOKIES = {}
            

            return True
        print("No bot settings found in Supabase.")
        return False
    except Exception as e:
        print(f"CRITICAL ERROR: Failed to load bot settings from Supabase: {e}")
        return False


async def update_bot_setting_in_supabase(setting_name: str, setting_value: str):
    """
    Updates a single bot setting in Supabase.
    """
    import GlobalVariables
    try:
        if setting_name in ['DOMAIN', 'BRAINTREE_DOMAIN']:
            setting_value = normalize_domain_url(setting_value)

        response = supabase.from_(SUPABASE_BOT_SETTINGS_TABLE).upsert({
            "setting_name": setting_name,
            "setting_value": setting_value
        }, on_conflict="setting_name").execute()
        if response.data and len(response.data) > 0:
            # Update the global variable immediately
            if setting_name == 'DOMAIN':
                GlobalVariables.DOMAIN = setting_value
            elif setting_name == 'PK':
                GlobalVariables.PK = setting_value
            elif setting_name == 'BRAINTREE_DOMAIN':
                GlobalVariables.BRAINTREE_DOMAIN = setting_value
            elif setting_name == 'WORDPRESS_COOKIES':
                try:
                    GlobalVariables.WORDPRESS_COOKIES = json.loads(setting_value)
                except json.JSONDecodeError:
                    print(f"WARNING: Could not parse WORDPRESS_COOKIES: {setting_value}")
                    return False
            return True
        return False
    except Exception as e:
        print(f"CRITICAL ERROR: Supabase update bot setting {setting_name} failed: {e}")
        return False


async def get_user_credits_from_supabase(user_id: int) -> int:
    """
    Fetches user credits from Supabase.
    """
    try:
        response = supabase.from_(SUPABASE_USER_CREDITS_TABLE).select(
            "credits").eq("user_id", user_id).execute()
        if response.data:
            return response.data[0]['credits']
        return 0
    except Exception as e:
        print(
            f"CRITICAL ERROR: Supabase fetch user {user_id} credits failed: {e}"
        )
        return 0


async def update_user_credits_in_supabase(user_id: int, new_credits: int):
    """
    Updates user credits in Supabase. Creates a new entry if user doesn't exist.
    """
    try:
        response = supabase.from_(SUPABASE_USER_CREDITS_TABLE).update({
            "credits":
            new_credits
        }).eq("user_id", user_id).execute()

        if response.data and len(response.data) > 0:
            return True
        else:
            return await create_user_credits_in_supabase(user_id, new_credits)
    except Exception as e:
        if "duplicate key value violates unique constraint" in str(e):
            return True
        print(
            f"CRITICAL ERROR: Supabase update user {user_id} credits failed: {e}"
        )
        return False


async def create_user_credits_in_supabase(user_id: int, initial_credits: int):
    """
    Creates a new user entry with initial credits in Supabase.
    """
    try:
        data = {"user_id": user_id, "credits": initial_credits}
        response = supabase.from_(SUPABASE_USER_CREDITS_TABLE).insert(
            data).execute()
        if response.data and len(response.data) > 0:
            return True
        return False
    except Exception as e:
        if "duplicate key value violates unique constraint" in str(e):
            return True
        print(
            f"CRITICAL ERROR: Supabase create user {user_id} credits failed: {e}"
        )
        return False


async def reset_all_user_credits_to_zero_in_supabase():
    """
    Resets all user credits to zero in Supabase.
    """
    try:
        response = supabase.from_(SUPABASE_USER_CREDITS_TABLE).update({
            "credits":
            0
        }).gt("credits", -1).execute()

        if hasattr(response, 'error') and response.error:
            print(
                f"CRITICAL ERROR: Supabase reset all user credits returned an explicit error: {response.error.message}"
            )
            return False

        return True
    except Exception as e:
        error_detail = f"Failed to reset all user credits in Supabase: {e}"
        print(f"CRITICAL ERROR: {error_detail}")
        traceback.print_exc()
        return False


async def load_redeem_code_from_supabase(code):
    """
    Loads redeem code credits from Supabase.
    """
    try:
        response = supabase.from_(SUPABASE_REDEEM_TABLE).select("credits").eq(
            "code", code).execute()
        if response.data:
            return response.data[0]['credits']
        return None
    except Exception as e:
        return None


async def add_redeem_code_to_supabase(code, credits):
    """
    Adds a new redeem code to Supabase.
    """
    try:
        data = {"code": code, "credits": credits}
        response = supabase.from_(SUPABASE_REDEEM_TABLE).insert(data).execute()
        if response.data and len(response.data) > 0:
            return True
        return False
    except Exception as e:
        print(f"CRITICAL ERROR: Supabase add redeem code {code} failed: {e}")
        return False


async def delete_redeem_code_from_supabase(code):
    """
    Deletes a redeem code from Supabase after it's used.
    """
    try:
        response = supabase.from_(SUPABASE_REDEEM_TABLE).delete().eq(
            "code", code).execute()
        if response.data and len(response.data) > 0:
            return True
        return False
    except Exception as e:
        print(
            f"CRITICAL ERROR: Supabase delete redeem code {code} failed: {e}")
        return False


async def add_premium_user_to_supabase(user_id: int):
    """
    Adds a user to the premium users table in Supabase.
    """
    try:
        data = {"user_id": user_id}
        response = supabase.from_(SUPABASE_PREMIUM_USERS_TABLE).insert(data).execute()
        if response.data and len(response.data) > 0:
            return True
        return False
    except Exception as e:
        if "duplicate key value violates unique constraint" in str(e):
            return True
        print(f"CRITICAL ERROR: Supabase add premium user {user_id} failed: {e}")
        return False


async def remove_premium_user_from_supabase(user_id: int):
    """
    Removes a user from the premium users table in Supabase.
    """
    try:
        response = supabase.from_(SUPABASE_PREMIUM_USERS_TABLE).delete().eq("user_id", user_id).execute()
        if response.data and len(response.data) > 0:
            return True
        return False
    except Exception as e:
        print(f"CRITICAL ERROR: Supabase remove premium user {user_id} failed: {e}")
        return False


async def is_premium_user_in_supabase(user_id: int) -> bool:
    """
    Checks if a user is a premium user in Supabase.
    """
    try:
        response = supabase.from_(SUPABASE_PREMIUM_USERS_TABLE).select("user_id").eq("user_id", user_id).execute()
        if response.data:
            return True
        return False
    except Exception as e:
        print(f"CRITICAL ERROR: Supabase check premium user {user_id} failed: {e}")
        return False


async def get_all_premium_users_from_supabase() -> list:
    """
    Gets all premium user IDs from Supabase.
    """
    try:
        response = supabase.from_(SUPABASE_PREMIUM_USERS_TABLE).select("user_id").execute()
        if response.data:
            return [user["user_id"] for user in response.data]
        return []
    except Exception as e:
        print(f"CRITICAL ERROR: Supabase get all premium users failed: {e}")
        return [] 