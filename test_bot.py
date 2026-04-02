
import logging
import asyncio
import time
import random
import json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, Bot
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters, CallbackQueryHandler
from .config import TEST_BOT_TOKEN
from .database import (
    get_candidate_by_telegram_id, update_candidate_status, 
    start_test_session, update_session_state, get_session_by_candidate_id,
    save_answer, save_results, get_candidate_answers
)
from .strings import get_string
from .questions import GRAMMAR_QUESTIONS, WRITING_PROMPTS, SPEAKING_TASKS
from .anti_cheat import check_speed, check_total_grammar_speed

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename='topexpert/logs/test.log'
)
logger = logging.getLogger(__name__)

# Constants for states
STATE_COLLECT_NAME = "COLLECT_NAME"
STATE_COLLECT_PHONE = "COLLECT_PHONE"
STATE_COLLECT_TARGET = "COLLECT_TARGET"
STATE_READY_TO_START = "READY_TO_START"
STATE_GRAMMAR = "GRAMMAR"
STATE_WRITING = "WRITING"
STATE_SPEAKING = "SPEAKING"
STATE_PROCESSING = "PROCESSING"
STATE_COMPLETED = "COMPLETED"

async def check_access(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    username = update.effective_user.username
    candidate = get_candidate_by_telegram_id(user_id, username)
    
    if not candidate:
        user_id_display = update.effective_user.id
        username_display = f"@{update.effective_user.username}" if update.effective_user.username else "(username не установлен)"
        no_access_msg = (
            f"❌ У вас нет доступа к тесту.\n\n"
            f"📋 Сообщите эти данные менеджеру TopExpert, чтобы получить доступ:\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 Ваш Telegram ID: <code>{user_id_display}</code>\n"
            f"👤 Ваш Username: {username_display}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"После того как менеджер выдаст доступ, нажмите /start ещё раз. 🚀"
        )
        await update.message.reply_text(no_access_msg, parse_mode='HTML')
        return None
    
    if candidate['status'] == 'completed':
        await update.message.reply_text(get_string('already_completed'))
        return None
    
    if candidate['status'] == 'blocked':
        await update.message.reply_text(get_string('access_suspended'))
        return None
        
    return candidate

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    candidate = await check_access(update, context)
    if not candidate:
        return

    context.user_data['lang'] = 'ru'
    await update.message.reply_text(get_string('welcome_test', 'ru'))
    context.user_data['state'] = STATE_COLLECT_NAME

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    data = query.data
    lang = context.user_data.get('lang', 'ru')
    
    if data == 'start_speaking':
        await start_speaking_module(update, context)
        return

    if data.startswith('target_'):
        target = data.split('_')[-1]
        context.user_data['target_score'] = target
        lang = context.user_data.get('lang', 'en')
        
        # Move to ready to start
        keyboard = [[InlineKeyboardButton(get_string('start_test', lang), callback_data='start_test_now')]]
        await query.edit_message_text(get_string('ready_to_start', lang), reply_markup=InlineKeyboardMarkup(keyboard))
        context.user_data['state'] = STATE_READY_TO_START
        return

    if data == 'start_test_now':
        # Initialize test session
        candidate = get_candidate_by_telegram_id(user_id, update.effective_user.username)
        session_id = start_test_session(candidate['id'])
        context.user_data['session_id'] = session_id
        
        # Select 10 random grammar questions
        questions = random.sample(GRAMMAR_QUESTIONS, 10)
        context.user_data['grammar_questions'] = [q['id'] for q in questions]
        context.user_data['current_q_idx'] = 0
        context.user_data['correct_answers'] = 0
        context.user_data['grammar_start_time'] = time.time()
        
        await start_grammar_module(query, context)
        return

    if data.startswith('ans_'):
        # Grammar answer
        q_id, answer = data.split('_')[1], data.split('_')[2]
        await handle_grammar_answer(query, context, q_id, answer)
        return

async def start_grammar_module(query: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.get('lang', 'en')
    idx = context.user_data.get('current_q_idx', 0)
    q_ids = context.user_data.get('grammar_questions', [])
    
    if idx >= len(q_ids):
        await finish_grammar_module(query, context)
        return

    q_id = q_ids[idx]
    question = next(q for q in GRAMMAR_QUESTIONS if q['id'] == q_id)
    
    # Shuffle options
    options = question['options'][:]
    random.shuffle(options)
    
    keyboard = []
    for opt in options:
        keyboard.append([InlineKeyboardButton(opt, callback_data=f"ans_{q_id}_{opt}")])
    
    text = get_string('part1_grammar', lang, current=idx+1)
    text += f"\n\n{question['text']}"
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    context.user_data['q_start_time'] = time.time()
    
    # Timer logic could be added here (asyncio.create_task)

async def handle_grammar_answer(query: Update, context: ContextTypes.DEFAULT_TYPE, q_id, answer):
    user_id = query.from_user.id
    candidate = get_candidate_by_telegram_id(user_id, query.from_user.username)
    
    # Calculate time spent
    time_spent = time.time() - context.user_data.get('q_start_time', time.time())
    
    # Check if correct
    question = next(q for q in GRAMMAR_QUESTIONS if q['id'] == q_id)
    is_correct = 1 if answer == question['correct'] else 0
    if is_correct:
        context.user_data['correct_answers'] = context.user_data.get('correct_answers', 0) + 1
    
    # Save to DB
    save_answer(candidate['id'], q_id, 'mcq', answer_text=answer, is_correct=is_correct, time_spent_seconds=int(time_spent))
    
    # Next question
    context.user_data['current_q_idx'] = context.user_data.get('current_q_idx', 0) + 1
    await start_grammar_module(query, context)

async def finish_grammar_module(query: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.get('lang', 'en')
    correct = context.user_data.get('correct_answers', 0)
    
    await query.edit_message_text(get_string('grammar_complete', lang, correct=correct))
    await asyncio.sleep(2)
    
    # Start Writing
    await start_writing_module(query, context)

async def writing_timer_warning(context: ContextTypes.DEFAULT_TYPE):
    chat_id = context.job.chat_id
    await context.bot.send_message(chat_id=chat_id, text="⏰ У вас осталось 5 минут на завершение эссе! Пожалуйста, проверьте текст и готовьтесь отправить его.")

async def start_writing_module(query: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.get('lang', 'en')
    prompt = random.choice(WRITING_PROMPTS)
    context.user_data['writing_prompt'] = prompt
    context.user_data['state'] = STATE_WRITING
    
    text = get_string('part2_writing', lang, prompt=prompt)
    await query.message.reply_text(text)
    
    chat_id = query.message.chat.id
    if context.job_queue:
        context.job_queue.run_once(writing_timer_warning, 900, chat_id=chat_id, name=f"{chat_id}_writing_timer")

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    candidate = get_candidate_by_telegram_id(user_id, update.effective_user.username)
    if not candidate: return

    state = context.user_data.get('state')
    lang = context.user_data.get('lang', 'en')

    if state == STATE_COLLECT_NAME:
        context.user_data['full_name'] = update.message.text
        context.user_data['state'] = STATE_COLLECT_PHONE
        await update.message.reply_text(get_string('collect_phone', lang))
    
    elif state == STATE_COLLECT_PHONE:
        context.user_data['phone'] = update.message.text
        context.user_data['state'] = STATE_COLLECT_TARGET
        
        keyboard = [
            [InlineKeyboardButton("5.0", callback_data='target_5.0'), InlineKeyboardButton("5.5", callback_data='target_5.5')],
            [InlineKeyboardButton("6.0", callback_data='target_6.0'), InlineKeyboardButton("6.5", callback_data='target_6.5')],
            [InlineKeyboardButton("7.0", callback_data='target_7.0'), InlineKeyboardButton("7.5+", callback_data='target_7.5+')]
        ]
        await update.message.reply_text(get_string('collect_target', lang), reply_markup=InlineKeyboardMarkup(keyboard))

    elif state == STATE_WRITING:
        text = update.message.text
        word_count = len(text.split())
        
        if word_count < 100:
            await update.message.reply_text(get_string('writing_too_short', lang, count=word_count))
            return
        if word_count > 250:
            await update.message.reply_text(get_string('writing_too_long', lang, count=word_count))
            return
            
        # Save writing
        save_answer(candidate['id'], 'writing_task', 'writing', answer_text=text)
        
        if context.job_queue:
            for job in context.job_queue.get_jobs_by_name(f"{update.effective_chat.id}_writing_timer"):
                job.schedule_removal()
        
        keyboard = [[InlineKeyboardButton(get_string('ready_speaking', lang), callback_data='start_speaking')]]
        await update.message.reply_text(get_string('writing_received', lang), reply_markup=InlineKeyboardMarkup(keyboard))

async def start_speaking_module(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.get('lang', 'en')
    tasks = random.sample(SPEAKING_TASKS, 3)
    context.user_data['speaking_tasks'] = tasks
    context.user_data['current_s_idx'] = 0
    context.user_data['state'] = STATE_SPEAKING
    
    await context.bot.send_message(chat_id=update.effective_chat.id, text=get_string('part3_speaking', lang))
    await send_speaking_task(update, context)

async def send_speaking_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.get('lang', 'en')
    idx = context.user_data.get('current_s_idx', 0)
    tasks = context.user_data.get('speaking_tasks', [])
    
    if idx >= len(tasks):
        await finish_test(update, context)
        return

    prompt = tasks[idx]
    msg = get_string('speaking_task', lang, current=idx+1, prompt=prompt)
    await context.bot.send_message(chat_id=update.effective_chat.id, text=msg)

async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    candidate = get_candidate_by_telegram_id(user_id, update.effective_user.username)
    if not candidate: return

    state = context.user_data.get('state')
    lang = context.user_data.get('lang', 'en')

    if state == STATE_SPEAKING:
        voice = update.message.voice
        if voice.duration < 15:
            await update.message.reply_text(get_string('voice_too_short', lang))
            return
            
        file_id = voice.file_id
        idx = context.user_data.get('current_s_idx', 0)
        tasks = context.user_data.get('speaking_tasks', [])
        
        # Save voice
        save_answer(candidate['id'], f'speaking_task_{idx+1}', 'speaking', audio_file_id=file_id)
        
        context.user_data['current_s_idx'] = idx + 1
        await send_speaking_task(update, context)

from .gemini_eval import evaluate_writing, evaluate_speaking
from .sheets import export_to_sheets
from .config import ADMIN_BOT_TOKEN

async def finish_test(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.get('lang', 'en')
    user_id = update.effective_user.id
    candidate = get_candidate_by_telegram_id(user_id, update.effective_user.username)
    
    await update.message.reply_text(get_string('speaking_complete', lang))
    
    # Mark as processing
    context.user_data['state'] = STATE_PROCESSING
    
    # 1. Fetch Grammar Results
    answers = get_candidate_answers(candidate['id'])
    grammar_correct = sum(1 for a in answers if a['question_type'] == 'mcq' and a['is_correct'] == 1)
    grammar_score = round((grammar_correct / 10) * 9, 1)
    
    # 2. Evaluate Writing
    writing_ans = next((a for a in answers if a['question_type'] == 'writing'), None)
    writing_eval = await evaluate_writing(writing_ans['answer_text']) if writing_ans else {"band_score": 0}
    
    # 3. Evaluate Speaking
    speaking_answers = [a for a in answers if a['question_type'] == 'speaking']
    speaking_scores = []
    speaking_feedbacks = []
    
    tasks = context.user_data.get('speaking_tasks', ["Speaking task"] * 3)
    
    for idx, sa in enumerate(speaking_answers):
        task_prompt = tasks[idx] if idx < len(tasks) else "Speaking task"
        try:
            file = await context.bot.get_file(sa['audio_file_id'])
            audio_bytes = await file.download_as_bytearray()
            s_eval = await evaluate_speaking(task_prompt, audio_bytes)
        except Exception as e:
            logger.error(f"Failed to download audio or evaluate: {e}")
            s_eval = await evaluate_speaking(task_prompt, None)
            
        speaking_scores.append(s_eval.get('overall_score', 0))
        speaking_feedbacks.append(s_eval)
    
    speaking_avg = round(sum(speaking_scores) / len(speaking_scores), 1) if speaking_scores else 0
    
    # 4. Calculate Overall Band
    # Round to nearest 0.5
    raw_overall = (grammar_score * 0.25) + (writing_eval['band_score'] * 0.40) + (speaking_avg * 0.35)
    overall_band = round(raw_overall * 2) / 2
    
    # 5. Save Results
    save_results(
        candidate['id'], 
        overall_band, 
        grammar_score, 
        writing_eval['band_score'], 
        speaking_avg, 
        writing_eval.get('errors', []), 
        speaking_feedbacks, 
        writing_eval.get('feedback', ''), 
        writing_eval.get('authenticity', 'natural'), 
        0 # suspicious_speed
    )
    
    # 6. Update Status
    update_candidate_status(candidate['id'], 'completed')
    
    # 7. Prepare and send results message
    errors_list = writing_eval.get('errors', [])
    top_errors_items = []
    for e in errors_list[:3]:
        if isinstance(e, dict) and 'original' in e and 'corrected' in e:
            top_errors_items.append(f"• {e['original']} ➡️ {e['corrected']}")
    top_errors = "\n".join(top_errors_items) if top_errors_items else "✅ Серьезных ошибок нет!"
    
    results_msg = get_string('results_header', lang) + "\n\n"
    results_msg += "━━━━━━━━━━━━━━━━━━━━\n"
    results_msg += get_string('predicted_band', lang, band=overall_band) + "\n"
    results_msg += "━━━━━━━━━━━━━━━━━━━━\n\n"
    results_msg += get_string('grammar_score', lang, score=grammar_score) + "\n"
    results_msg += get_string('writing_score', lang, score=writing_eval['band_score']) + "\n"
    results_msg += get_string('speaking_score', lang, score=speaking_avg) + "\n\n"
    results_msg += "━━━━━━━━━━━━━━━━━━━━\n"
    results_msg += get_string('ai_feedback', lang, feedback=writing_eval.get('feedback', '')) + "\n\n"
    results_msg += get_string('top_mistakes', lang, mistakes=top_errors) + "\n\n"
    results_msg += "━━━━━━━━━━━━━━━━━━━━\n"
    results_msg += get_string('footer', lang)
    
    await update.message.reply_text(results_msg)
    
    # 8. Notify Admin Bot
    try:
        admin_bot = Bot(token=ADMIN_BOT_TOKEN)
        admin_id = candidate['access_granted_by']
        await admin_bot.send_message(
            chat_id=admin_id,
            text=f"✅ Candidate {candidate['name']} has completed the test.\nOverall Band: {overall_band}"
        )
    except Exception as e:
        logger.error(f"Failed to notify admin: {e}")
    
    # 9. Export to Sheets
    export_data = [{
        "Date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "Name": candidate['name'],
        "Phone": candidate['phone'],
        "Target": candidate['target_score'],
        "Overall Band": overall_band,
        "Grammar": grammar_score,
        "Writing": writing_eval['band_score'],
        "Speaking": speaking_avg,
        "Writing Text": writing_ans['answer_text'] if writing_ans else "",
        "Authenticity": writing_eval.get('authenticity', 'natural'),
        "Manager": candidate['access_granted_by']
    }]
    export_to_sheets(export_data)
    
    context.user_data['state'] = STATE_COMPLETED

def main():
    application = ApplicationBuilder().token(TEST_BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    application.add_handler(MessageHandler(filters.VOICE, voice_handler))
    
    print("Test Bot started...")
    application.run_polling()

if __name__ == '__main__':
    main()
