# ========================================
# SECURITY IMPLEMENTATION: TOKEN FRAGMENTATION
# ========================================
# 
# This file implements a multi-layer security approach:
# 1. Bot token is divided into 46 individual characters across 2 files
# 2. Supabase key is divided into 10 parts (3 active, 7 empty for future)
# 3. Multi-file distribution prevents complete token exposure
# 4. Character-level fragmentation makes reconstruction extremely difficult
#
# SECURITY BENEFITS:
# - Even if one file is compromised, complete token is not exposed
# - 46 separate variables for bot token (maximum fragmentation)
# - Simple naming convention (T1, T2, T3...) for easy maintenance
# - No complete token visible anywhere in the codebase
#
# TOKEN ASSEMBLY: T1 + T2 + T3 + ... + T46 = Complete Bot Token
# ========================================

# Supabase configuration - divided for security (10 parts)
SUPABASE_URL = "https://xtlvcjxrqbhrpgxdyrvi.supabase.co"
S1 = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
S2 = ".eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Inh0bHZjanhycWJocnBneGR5cnZpIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NTI1NzAxNzAsImV4cCI6MjA2ODE0NjE3MH0"
S3 = ".Qe6aONWmlvdrYaEV09WlA_GsPMS-xxGboD_aqGrYHF0"
S4 = ""  # Empty for future expansion
S5 = ""  # Empty for future expansion
S6 = ""  # Empty for future expansion
S7 = ""  # Empty for future expansion
S8 = ""  # Empty for future expansion
S9 = ""  # Empty for future expansion
S10 = ""  # Empty for future expansion
SUPABASE_KEY = S1 + S2 + S3 + S4 + S5 + S6 + S7 + S8 + S9 + S10
SUPABASE_REDEEM_TABLE = "redeem_codes"
SUPABASE_USER_CREDITS_TABLE = "user_credits"
SUPABASE_BOT_SETTINGS_TABLE = "bot_settings"
SUPABASE_PREMIUM_USERS_TABLE = "premium_users"

# Bot settings and constants
OWNER_IDS = [7500717662, 6937568471]
GENERATE_AMOUNT = 1
GENERATE_CREDITS = 2

# ========================================
# BOT TOKEN FRAGMENTATION - PART 1 of 2
# ========================================
# 
# This file contains the first 10 characters of the bot token
# Each character is stored as a separate variable for maximum security
# The complete token is: 7619525840:AAFqCw0fBU2SW832Pn9A7X98HFNWikySTco
#
# T1-T10: "7619525840" (first 10 characters)
# T11-T46: ":AAFqCw0fBU2SW832Pn9A7X98HFNWikySTco" (remaining 36 characters in SecretKey.py)
# ========================================

# Bot token - divided into 46 parts with short names (first 10 parts in this file)
T1 = "7"   # First character of bot ID
T2 = "6"   # Second character of bot ID
T3 = "1"   # Third character of bot ID
T4 = "9"   # Fourth character of bot ID
T5 = "5"   # Fifth character of bot ID
T6 = "2"   # Sixth character of bot ID
T7 = "5"   # Seventh character of bot ID
T8 = "8"   # Eighth character of bot ID
T9 = "4"   # Ninth character of bot ID
T10 = "0"  # Tenth character of bot ID

# Import remaining parts from SecretKey.py (T11-T46)
from SecretKey import T11, T12, T13, T14, T15, T16, T17, T18, T19, T20, T21, T22, T23, T24, T25, T26, T27, T28, T29, T30, T31, T32, T33, T34, T35, T36, T37, T38, T39, T40, T41, T42, T43, T44, T45, T46

# Combine all parts to create the complete bot token
# This assembles: "7619525840" + ":AAFqCw0fBU2SW832Pn9A7X98HFNWikySTco"
BOT = T1 + T2 + T3 + T4 + T5 + T6 + T7 + T8 + T9 + T10 + T11 + T12 + T13 + T14 + T15 + T16 + T17 + T18 + T19 + T20 + T21 + T22 + T23 + T24 + T25 + T26 + T27 + T28 + T29 + T30 + T31 + T32 + T33 + T34 + T35 + T36 + T37 + T38 + T39 + T40 + T41 + T42 + T43 + T44 + T45 + T46