
import logging
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Bot
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters, CallbackQueryHandler
from .config import ADMIN_BOT_TOKEN, TEST_BOT_TOKEN, FIRST_ADMIN_TELEGRAM_ID
from .database import init_db, is_admin, add_admin, remove_admin, add_candidate, get_all_candidates, get_all_results
from .strings import get_string
from .sheets import export_to_sheets

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename='topexpert/logs/admin.log'
)
logger = logging.getLogger(__name__)

# State management for flows
G_USERNAME, G_NAME, G_NOTES = range(3)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # Auto-add first admin if specified in config
    if FIRST_ADMIN_TELEGRAM_ID and user_id == FIRST_ADMIN_TELEGRAM_ID:
        add_admin(user_id, update.effective_user.full_name)

    if not is_admin(user_id):
        await update.message.reply_text(get_string('access_denied'))
        return

    # Language selection or default to English
    lang = context.user_data.get('lang', 'en')
    
    keyboard = [
        [InlineKeyboardButton(get_string('grant_access', lang), callback_data='grant_access')],
        [InlineKeyboardButton(get_string('view_candidates', lang), callback_data='view_candidates')],
        [InlineKeyboardButton(get_string('view_results', lang), callback_data='view_results')],
        [InlineKeyboardButton(get_string('export_sheets', lang), callback_data='export_sheets')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(get_string('welcome_admin', lang), reply_markup=reply_markup)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await query.edit_message_text(get_string('access_denied'))
        return

    data = query.data
    lang = context.user_data.get('lang', 'en')

    if data.startswith('set_lang_'):
        return

    if data == 'grant_access':
        await query.edit_message_text(get_string('enter_username', lang))
        context.user_data['flow'] = 'grant_access'
        context.user_data['step'] = G_USERNAME
    
    elif data == 'view_candidates':
        candidates = get_all_candidates()
        if not candidates:
            await query.edit_message_text("No candidates found.")
            return
        
        text = "📋 Candidates List:\n\n"
        for c in candidates:
            text += f"• {c['name']} (@{c['telegram_id']}) - Status: {c['status']}\n"
        
        # Back button
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data='main_menu')]]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == 'view_results':
        results = get_all_results()
        if not results:
            await query.edit_message_text("No results found.")
            return
        
        text = "📊 Test Results:\n\n"
        for r in results:
            text += f"• {r['name']}: Band {r['overall_band']} (G:{r['grammar_score']}, W:{r['writing_score']}, S:{r['speaking_score']})\n"
        
        # Back button
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data='main_menu')]]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == 'export_sheets':
        # Prepare data for export
        results = get_all_results()
        # In a real app, you'd fetch more detailed data including answers
        # For MVP, we'll export what we have
        export_data = []
        for r in results:
            export_data.append({
                "Date": r['created_at'],
                "Name": r['name'],
                "Overall Band": r['overall_band'],
                "Grammar": r['grammar_score'],
                "Writing": r['writing_score'],
                "Speaking": r['speaking_score']
            })
        
        success = export_to_sheets(export_data)
        if success:
            await query.edit_message_text(f"✅ Exported to Google Sheets.")
        else:
            await query.edit_message_text("❌ Export failed. Check logs.")

    elif data == 'main_menu':
        keyboard = [
            [InlineKeyboardButton(get_string('grant_access', lang), callback_data='grant_access')],
            [InlineKeyboardButton(get_string('view_candidates', lang), callback_data='view_candidates')],
            [InlineKeyboardButton(get_string('view_results', lang), callback_data='view_results')],
            [InlineKeyboardButton(get_string('export_sheets', lang), callback_data='export_sheets')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(get_string('welcome_admin', lang), reply_markup=reply_markup)

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        return

    flow = context.user_data.get('flow')
    step = context.user_data.get('step')
    lang = context.user_data.get('lang', 'en')

    if flow == 'grant_access':
        if step == G_USERNAME:
            username_or_id = update.message.text
            
            # Allow both numeric IDs and @usernames
            target_id = username_or_id.strip()
            
            context.user_data['target_id'] = target_id
            context.user_data['step'] = G_NAME
            await update.message.reply_text(get_string('enter_name', lang))
        
        elif step == G_NAME:
            candidate_name = update.message.text
            target_id = context.user_data['target_id']
            
            # Add to database
            # We don't have phone/target_score yet, will be collected by test bot
            add_candidate(target_id, candidate_name, None, None, user_id)
            
            # Notify Test Bot
            try:
                test_bot = Bot(token=TEST_BOT_TOKEN)
                await test_bot.send_message(
                    chat_id=target_id,
                    text=get_string('test_bot_notification', lang)
                )
                await update.message.reply_text(get_string('access_granted_notified', lang))
            except Exception as e:
                logger.error(f"Failed to notify candidate {target_id}: {e}")
                await update.message.reply_text(f"✅ Access granted in DB, but failed to notify candidate (Bot blocked or ID wrong).")
            
            # Reset flow
            context.user_data['flow'] = None
            context.user_data['step'] = None

async def add_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /add_admin [telegram_id]")
        return
    
    new_admin_id = int(context.args[0])
    if add_admin(new_admin_id):
        await update.message.reply_text(f"Admin {new_admin_id} added.")
    else:
        await update.message.reply_text("Admin already exists.")

async def remove_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /remove_admin [telegram_id]")
        return
    
    admin_id = int(context.args[0])
    if remove_admin(admin_id):
        await update.message.reply_text(f"Admin {admin_id} removed.")
    else:
        await update.message.reply_text("Admin not found.")

def main():
    init_db()
    application = ApplicationBuilder().token(ADMIN_BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("add_admin", add_admin_cmd))
    application.add_handler(CommandHandler("remove_admin", remove_admin_cmd))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    print("Admin Bot started...")
    application.run_polling()

if __name__ == '__main__':
    main()
