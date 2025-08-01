import traceback
from telegram.error import Forbidden


async def post_init(application):
    """
    Called after the application is initialized, loads bot settings.
    """
    from SupabaseClient import load_bot_settings_from_supabase
    import GlobalVariables
    
    await load_bot_settings_from_supabase()
    if not GlobalVariables.DOMAIN or not GlobalVariables.PK or not GlobalVariables.BRAINTREE_DOMAIN or not GlobalVariables.WORDPRESS_COOKIES:
        print("WARNING: PK, DOMAIN, BRAINTREE_DOMAIN, or WORDPRESS_COOKIES could not be loaded at startup. Bot may not function correctly.")
        print("Please ensure 'bot_settings' table exists and has 'PK', 'DOMAIN', 'BRAINTREE_DOMAIN', and 'WORDPRESS_COOKIES' entries, and RLS allows 'anon' role to read.")
    else:
        print("\033[1;94m Bot is running... \033[0m") 