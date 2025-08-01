from telegram import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove

# Main keyboard for the bot
main_keyboard = [
    [KeyboardButton("Profile"), KeyboardButton("Help")]
]

reply_markup = ReplyKeyboardMarkup(main_keyboard,
                                   resize_keyboard=True,
                                   one_time_keyboard=False) 