# Global variables for bot settings
DOMAIN = None
PK = None
BRAINTREE_DOMAIN = None
WORDPRESS_COOKIES = {}

# Global storage for Braintree sessions
BRAINTREE_SESSIONS = {}

# Global storage for Stripe Charge sessions
STRIPE_CHARGE_SESSIONS = {}

# Global storage for Stripe Charge account management
STRIPE_CHARGE_AVAILABLE_ACCOUNTS = []  # List of available accounts with cards_used < 3
STRIPE_CHARGE_ACCOUNT_LOCK = None  # Lock for thread-safe account management (will be initialized in main)

# Global storage for user concurrency control
ACTIVE_USERS = {}  # Track users currently processing cards to prevent multiple checks 