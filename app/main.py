from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ApplicationBuilder, CallbackQueryHandler, ContextTypes, CommandHandler, ConversationHandler, filters, MessageHandler, MessageReactionHandler
from PIL import Image
import math
import json
import logging
import os
from boto3 import client

ACCESS_KEY = os.getenv('ACCESS_KEY')
SECRET_KEY = os.getenv('SECRET_KEY')
BOT_TOKEN = os.getenv('BOT_TOKEN')

HROAR_ID = os.getenv('HROAR_ID')



logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
)


s3 = client(
    's3',
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await context.bot.send_message(chat_id=HROAR_ID, text="New user logged")
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=(
            "Use /pixelate to send a pixelated image to hroar, along with an optional task to receive the original version"
            "\n"
            "Use /tasks to see current pending tasks for hroar"
            "\n"
            "Use /delete to delete all data you have provided, including pending and completed tasks and images"
        )
    )

PIXELATE = 1
PHOTO = 2
TASK = 3

img_json = 'app/images.json'
bucket = 'pxl-storage'
# s3.upload_file(img_json, bucket, img_json)
# s3.download_file(bucket, 'files/images/58147194_1_orig.jpg', 'images/58147194_1_orig123.jpg')

def open_img_json() -> dict:
    s3.download_file(bucket, img_json, img_json)
    with open(img_json, 'r+') as f:
        image_dict = json.load(f)
    return image_dict

def save_img_json(image_dict: dict) -> None:
    with open(img_json, 'w') as f:
        json.dump(image_dict, f, indent=2)
    s3.upload_file(img_json, bucket, img_json)


async def pixelate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="Send an image to be pixelated for hroar...",
    )
    return PHOTO

async def photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    user_id = str(user.id)
    if update.message.photo:
        photo_file = await update.message.photo[-1].get_file()
    else:
        photo_file = await update.message.document.get_file()

    image_dict = open_img_json()
    if user_id not in image_dict:
        image_dict[user_id] = {}
    user_dict = image_dict[user_id]
    new_entry_num = str(len(user_dict.keys()) + 1)
    orig_path = f"images/{user_id}_{new_entry_num}_orig.jpg"
    pxl_path = f"images/{user_id}_{new_entry_num}_pxl.jpg"
    user_dict[new_entry_num] = {
        'image_orig': orig_path,
        'image_pxl': pxl_path,
        'task': None,
        'response': None,
        'completed': None,
    }
    save_img_json(image_dict)

    await photo_file.download_to_drive(orig_path)
    s3.upload_file(orig_path, bucket, orig_path)
    print("Photo from %s: %s", user.first_name, orig_path)
    # im = Image.open(orig_path)
    # w, h = im.size
    # im_rgb = im.convert('RGB')
    # pxl_factor = 0.02
    # im_small = im_rgb.resize((math.ceil(w*pxl_factor), math.ceil(h*pxl_factor)), resample=Image.Resampling.BILINEAR)
    # im_pxl = im_small.resize((w, h), Image.Resampling.NEAREST)
    # im_pxl.save(pxl_path)

    # await context.bot.send_photo(
    #     chat_id=user_id,
    #     photo=open(pxl_path, 'rb'),
    # )

    context.user_data['pxl_factor'] = 0.04
    await photo_pixelate(update, context)

async def photo_pixelate(update: Update, context: ContextTypes.DEFAULT_TYPE, increase_pxl: bool = None) -> int:
    user = update.effective_user
    user_id = str(user.id)

    image_dict = open_img_json()
    user_dict = image_dict[user_id]
    entry_num = str(len(user_dict.keys()))
    orig_path = user_dict[entry_num]['image_orig']
    pxl_path = user_dict[entry_num]['image_pxl']

    pxl_factor = context.user_data.get('pxl_factor', 0.04)
    if increase_pxl is True:
        pxl_factor = pxl_factor / 2
    elif increase_pxl is False:
        pxl_factor = pxl_factor * 2
    context.user_data['pxl_factor'] = pxl_factor

    s3.download_file(bucket, orig_path, orig_path)
    im = Image.open(orig_path)
    w, h = im.size
    im_rgb = im.convert('RGB')
    im_small = im_rgb.resize((math.ceil(w*pxl_factor), math.ceil(h*pxl_factor)), resample=Image.Resampling.BILINEAR)
    im_pxl = im_small.resize((w, h), Image.Resampling.NEAREST)
    im_pxl.save(pxl_path)
    s3.upload_file(pxl_path, bucket, pxl_path)

    reply_options = InlineKeyboardMarkup([
        [InlineKeyboardButton('Heavier', callback_data='pxl_heavier')],
        [InlineKeyboardButton('Lighter', callback_data='pxl_lighter')],
        [InlineKeyboardButton('Done', callback_data='pxl_set')],
    ])

    await context.bot.send_photo(
        chat_id=user_id,
        photo=open(pxl_path, 'rb'),
        caption='Heavier pixelation?',
        reply_markup=reply_options,
    )

async def task(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    user_id = str(user.id)
    task = update.message.text
    print(f"Task provided: {task}")

    image_dict = open_img_json()
    user_dict = image_dict[user_id]
    entry_num = str(len(user_dict.keys()))
    user_dict[entry_num]['task'] = task
    save_img_json(image_dict)

    pxl_path = user_dict[entry_num]['image_pxl']
    s3.download_file(bucket, pxl_path, pxl_path)
    await context.bot.send_photo(
        chat_id=HROAR_ID,
        photo=open(pxl_path, 'rb'),
        caption=f'{user_id}_{entry_num}: {task}',
    )

    await update.message.reply_text(
        "Thanks, that's been pixelated and sent to hroar now, along with your required task"
    )
    return end_conversation()

async def skip_task(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    print("User %s did not send a task", user.first_name)
    user_id = str(user.id)

    image_dict = open_img_json()
    user_dict = image_dict[user_id]
    entry_num = str(len(user_dict.keys()))

    pxl_path = user_dict[entry_num]['image_pxl']
    s3.download_file(bucket, pxl_path, pxl_path)
    await context.bot.send_photo(
        chat_id=HROAR_ID,
        photo=open(pxl_path, 'rb'),
        caption=f'{user_id}_{entry_num}',
    )

    await update.message.reply_text(
        "Thanks, that's been pixelated and sent to hroar now"
    )
    return end_conversation()


def end_conversation():
    for f in os.listdir('images'):
        os.remove(os.path.join('images', f))
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancels and ends the conversation."""
    user = update.message.from_user
    print("User %s canceled the conversation.", user.first_name)
    await update.message.reply_text(
        "Bye! I hope we can talk again some day."
    )
    return end_conversation()

async def other(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancels and ends the conversation."""
    print(update.message)
    print(update.message.__dir__())
    user = update.message.from_user
    print("User %s cancelled the conversation.", user.first_name)
    await update.message.reply_text(
        "failed oops"
    )
    return end_conversation()


async def task_response(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    if str(user.id) == HROAR_ID:
        caption = update.message.reply_to_message.caption
        image_details, task = caption.split(':', maxsplit=1)
        user_id, entry_num = image_details.split('_', maxsplit=1)

        await context.bot.send_message(HROAR_ID, "Good boy")

        try:
            if update.message.photo:
                file = await update.message.photo[-1].get_file()
                response_path = f"images/{user_id}_{entry_num}_resp.jpg"
            elif update.message.video:
                file = await update.message.video.get_file()
                response_path = f"images/{user_id}_{entry_num}_resp.mp4"
            else:
                file = await update.message.document.get_file()
                response_path = f"images/{user_id}_{entry_num}_resp.jpg"
            await file.download_to_drive(response_path)
            s3.upload_file(response_path, bucket, response_path)
        except:
            file = None
            response_path = "forwarded"

        image_dict = open_img_json()
        user_dict = image_dict[user_id]
        user_dict[entry_num]['response'] = response_path
        save_img_json(image_dict)

        reply_options = InlineKeyboardMarkup([
            [InlineKeyboardButton('Confirm', callback_data='confirm')],
            [InlineKeyboardButton('Reject', callback_data='reject')],
        ])

        task_affirmation = f'Task {entry_num}: {task}\n\nHas this task been completed?'

        if not file:
            await context.bot.forward_message(
                user_id,
                HROAR_ID,
                update.message.id,
                disable_notification=True,
            )
            await context.bot.send_message(
                user_id,
                task_affirmation,
                reply_markup=reply_options,
            )
        elif response_path.endswith('.mp4'):
            await context.bot.send_video(
                user_id,
                video=open(response_path, 'rb'),
                caption=task_affirmation,
                reply_markup=reply_options,
            )
        else:
            await context.bot.send_photo(
                user_id,
                photo=open(response_path, 'rb'),
                caption=task_affirmation,
                reply_markup=reply_options,
            )

async def react_response(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message_reaction.user
    if str(user.id) == HROAR_ID:
        reaction = update.message_reaction.new_reaction
        message = await context.bot.forward_message(
            HROAR_ID,
            HROAR_ID,
            update.message_reaction.message_id,
            disable_notification=True,
        )
        try:
            caption = message.caption
            image_details = caption.split(':', maxsplit=1)[0]
            user_id, entry_num = image_details.split('_', maxsplit=1)
            reaction_response = f'hroar reacted with {reaction[0].emoji}'
            await context.bot.copy_message(
                user_id,
                HROAR_ID,
                update.message_reaction.message_id,
                caption=reaction_response,
                disable_notification=True,
            )
        finally:
            await context.bot.delete_message(HROAR_ID, message.id)

async def affirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    user_id = str(user.id)
    query = update.callback_query
    await query.answer()

    if query.data == 'confirm':
        if query.message.caption:
            task_num, task = query.message.caption.split(':', maxsplit=1)
            _task, entry_num = task_num.split(' ', maxsplit=1)
            new_caption = query.message.caption.replace('Has this task been completed?', 'This task was completed.')
        else:
            task_num, task = query.message.text.split(':', maxsplit=1)
            _task, entry_num = task_num.split(' ', maxsplit=1)
            new_caption = query.message.text.replace('Has this task been completed?', 'This task was completed.')

        image_dict = open_img_json()
        user_dict = image_dict[user_id]
        user_dict[entry_num]['completed'] = True
        save_img_json(image_dict)

        orig_path = user_dict[entry_num]['image_orig']
        s3.download_file(bucket, orig_path, orig_path)
        await context.bot.send_photo(
            chat_id=HROAR_ID,
            photo=open(orig_path, 'rb'),
            caption=f'{user_id}_{entry_num}: Completed, enjoy your reward puppy',
        )

        if query.message.caption:
            await query.edit_message_caption(new_caption)
        else:
            await query.edit_message_text(new_caption)

    elif query.data == 'reject':
        if query.message.caption:
            task_num, task = query.message.caption.split(':', maxsplit=1)
            _task, entry_num = task_num.split(' ', maxsplit=1)
            new_caption = query.message.caption.replace('Has this task been completed?', 'This task was failed.')
        else:
            task_num, task = query.message.text.split(':', maxsplit=1)
            _task, entry_num = task_num.split(' ', maxsplit=1)
            new_caption = query.message.text.replace('Has this task been completed?', 'This task was failed.')

        image_dict = open_img_json()
        user_dict = image_dict[user_id]
        user_dict[entry_num]['completed'] = False
        save_img_json(image_dict)

        pxl_path = user_dict[entry_num]['image_pxl']
        s3.download_file(bucket, pxl_path, pxl_path)
        await context.bot.send_photo(
            chat_id=HROAR_ID,
            photo=open(pxl_path, 'rb'),
            caption=f'{user_id}_{entry_num}: {task}\n\nFailed, try again puppy',
        )

        if query.message.caption:
            await query.edit_message_caption(new_caption)
        else:
            await query.edit_message_text(new_caption)

    elif query.data == 'delete_yes':
        await delete_yes(update, context)
        await query.edit_message_text('Deletion completed')
    elif query.data == 'delete_no':
        await delete_no(update, context)
        await query.edit_message_text('Deletion aborted')
    elif query.data == 'pxl_set':
        await query.edit_message_caption('')
        await context.bot.send_message(
            user_id,
            "And now provide details of the task required to un-pixelate the picture, "
            "or send /skip if you never want hroar to see the original"
        )
        return TASK
    elif query.data == 'pxl_heavier':
        await photo_pixelate(update, context, increase_pxl=True)
    elif query.data == 'pxl_lighter':
        await photo_pixelate(update, context, increase_pxl=False)


async def delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    user_id = str(user.id)
    reply_options = InlineKeyboardMarkup([
        [InlineKeyboardButton('Yes', callback_data='delete_yes')],
        [InlineKeyboardButton('No', callback_data='delete_no')],
    ])
    await context.bot.send_message(
        user_id,
        text='Are you sure you want to delete all tasks and images in pixel4hroar storage?',
        reply_markup=reply_options,
    )

async def delete_yes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    user_id = str(user.id)
    print(f"Deleting task data for {user.username}")

    image_dict = open_img_json()
    user_dict = image_dict[user_id]
    for x in user_dict:
        try:
            s3.delete_object(Bucket=bucket, Key=user_dict[x]['image_orig'])
            s3.delete_object(Bucket=bucket, Key=user_dict[x]['image_pxl'])
            s3.delete_object(Bucket=bucket, Key=user_dict[x]['response'])
        except Exception as e:
            print(e)
            pass
    image_dict.pop(user_id)
    save_img_json(image_dict)

    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="All photos and task data have been removed from pixel4hroar storage. Please note, some data may still be retained by telegram servers.",
    )

async def delete_no(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="No data deleted.",
    )


async def task_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    user_id = str(user.id)

    image_dict = open_img_json()
    if user_id not in image_dict:
        await context.bot.send_message(
        user_id,
        text='hroar has no tasks from you',
    )
    else:
        user_dict = image_dict[user_id]
        count = 0
        for x in user_dict:
            if (not user_dict[x]['completed']) and (user_dict[x]['task']):
                count += 1
                orig_path = user_dict[x]['image_orig']
                s3.download_file(bucket, orig_path, orig_path)
                await context.bot.send_photo(
                    user_id,
                    photo=open(orig_path, 'rb'),
                    caption=user_dict[x]['task'],
                )
        await context.bot.send_message(
            user_id,
            text=f'hroar has {count} incomplete tasks from you',
        )


if __name__ == '__main__':
    application = ApplicationBuilder().token(BOT_TOKEN).build()

    start_handler = CommandHandler('start', start)
    affirmation_handler = CallbackQueryHandler(affirmation)
    upload_handler = ConversationHandler(
        entry_points=[CommandHandler('pixelate', pixelate)],
        states={
            PHOTO: [MessageHandler(filters.PHOTO | filters.Document.IMAGE | filters.Document.JPG, photo), affirmation_handler],
            TASK: [CommandHandler('skip', skip_task), MessageHandler(filters.TEXT, task)],
        },
        fallbacks=[CommandHandler('cancel', cancel), MessageHandler(~filters.COMMAND, other)],
    )
    response_handler = MessageHandler(
        filters.REPLY
        & (
            filters.PHOTO
            | filters.VIDEO
            | filters.Document.IMAGE
            | filters.Document.JPG
            | filters.Document.VIDEO
            | filters.Document.MP4
        ),
        task_response,
    )
    react_handler = MessageReactionHandler(react_response)
    delete_handler = CommandHandler('delete', delete)
    tasks_handler = CommandHandler('tasks', task_list)

    application.add_handler(start_handler)
    application.add_handler(delete_handler)
    application.add_handler(tasks_handler)
    application.add_handler(upload_handler)
    application.add_handler(response_handler)
    application.add_handler(react_handler)
    application.add_handler(affirmation_handler)
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)
