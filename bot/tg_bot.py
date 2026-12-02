import logging
import os
import paramiko
import re
import psycopg2
from psycopg2 import Error

from dotenv import load_dotenv

from telegram import Update, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, ConversationHandler, CallbackQueryHandler

load_dotenv()

TOKEN = os.getenv('TOKEN')

# Логирование
logging.basicConfig(
    filename='logfile.txt', format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)

logger = logging.getLogger(__name__)

def SSHconnection(command):
    host = os.getenv('RM_HOST')
    port = int(os.getenv('RM_PORT'))
    username = os.getenv('RM_USER')
    password = os.getenv('RM_PASSWORD')

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=host, username=username, password=password, port=port)
    stdin, stdout, stderr = client.exec_command(f'{command}')
    data = stdout.read() + stderr.read()
    client.close()
    data = str(data).replace('\\n', '\n').replace('\\t', '\t')[2:-1]
    return data

def DBconnection():
    connection = None
    username = os.getenv('DB_USER')
    port = int(os.getenv('DB_PORT'))
    host = os.getenv('DB_HOST')
    password = os.getenv('DB_PASSWORD')
    database = os.getenv('DB_NAME')

    try:
        connection = psycopg2.connect(user=username,
                                    password=password,
                                    host=host,
                                    port=port, 
                                    database=database)
        logging.info("Подключение успешно выполнено")
        return connection
    except (Exception, Error) as error:
        logging.error("Ошибка при работе с PostgreSQL: %s", error)
        # data = "Ошибка при подключении к БД"
        return False

        
def getEmails(update: Update, context):
    connection = DBconnection()
    command = "SELECT * FROM info_email;"
    result = DBselect(connection, command)
    result_text = 'Таблица info_email:\n' + result
    connection.close()
    update.message.reply_text(result_text)

def getPhoneNumbers(update: Update, context):
    connection = DBconnection()
    command = "SELECT * FROM info_phonenumber;"
    result = DBselect(connection, command)
    result_text = 'Таблица info_phonenumber:\n' + result
    connection.close()
    update.message.reply_text(result_text)

def getReplLogs(update: Update, context):
    command = "tail -n 50 /var/log/postgresql/postgresql-15-main.log | grep -E 'replication|START_REPLICATION|IDENTIFY_SYSTEM|BASE_BACKUP'"
    try:
        result = SSHconnection(command)

        if not result.strip():
            update.message.reply_text("Записи о репликации не найдены")
            return

        chunks = [result[i:i+4000] for i in range(0, len(result), 4000)]

        for chunk in chunks:
            update.message.reply_text(chunk)

    except Exception as error:
        logger.exception("Ошибка получения логов репликации")
        update.message.reply_text(f"Ошибка получения логов: {error}")

def DBselect(connection, command):
    if not connection:
        return False

    cursor = None
    try:
        cursor = connection.cursor()
        cursor.execute(command)
        data = cursor.fetchall()
        formatted_data = ""
        # Форматирование
        for cnt in data:
            formatted_data += f'{cnt[0]}. {cnt[1]}\n'
        logging.info("Команда успешно выполнена")
    except (Exception, Error) as error:
        logging.error("Ошибка при работе с PostgreSQL: %s", error)
        formatted_data = "Ошибка!"
    finally:
        if cursor is not None:
            cursor.close()
            logging.info("Соединение с PostgreSQL закрыто")
    return formatted_data

def DBinsert(connection, command, data):
    if not connection:
        return False

    cursor = None
    try:
        cursor = connection.cursor()
        
        # execute(query, vars=None); Защищаемся от SQLi
        cursor.execute(command, (data,))
        connection.commit()
        logging.info("Команда успешно выполнена")
        data = True
    except (Exception, Error) as error:
        logging.error("Ошибка при работе с PostgreSQL: %s", error)
        data = False
    finally:
        if cursor is not None:
            cursor.close()
            logging.info("Соединение с PostgreSQL закрыто")
    return data

def findEmailCommand(update: Update, context):
    update.message.reply_text('Введите текст: ')

    return 'email_check_data'

def emailCheckData(update: Update, context):
    user_input = update.message.text

    # С помощью регулярок находим почту в тексте
    emailRegex = re.compile(r'[0-9a-z][0-9a-z.]+@[a-z]+\.[a-z]+')
    email = emailRegex.findall(user_input)

    # Проверка на ошибки
    if len(email) < 1:
        update.message.reply_text('В тексте нету почты')
        return ConversationHandler.END
    
    # Разбираем регулярку и делаем текст читабельнее
    str_email = 'Почта(ы): \n'
    for i in range(len(email)):
        str_email += f'{i+1}. {email[i]}\n'

    # В начало вывода добавляем вводный текст
    text_to_send = "Ваши данные: \n"
    text_to_send += str_email
    update.message.reply_text(text_to_send)

    # Запоминаем почту(ы) для конкретного пользователя (для дальнейшего перенаправления в другие состояния)
    context.user_data['found_email'] = email

    # Создаем кнопки
    keyboard = [
        [InlineKeyboardButton("Да", callback_data='yes'), InlineKeyboardButton("Нет", callback_data='no')]
    ]

    # Нажатие кнопки
    reply_markup = InlineKeyboardMarkup(keyboard)
    update.message.reply_text("Записать почту в базу данных?", reply_markup=reply_markup)

    return 'email_waiting_confirm'

def emailRecordData(update: Update, context):
    # Проверка нажатой кнопки
    query = update.callback_query
    query.answer()

    if query.data == 'yes':
        # Достаем почту(ы) из предыдущего события
        email_to_insert = context.user_data.get('found_email')
        
        formatting_resultEmailTable = ""

        # Подключение к БД
        connection = DBconnection()

        # Добавление информации в соответствующую таблицу
        # Добавление почты в таблицу
        command = "INSERT INTO info_email(email) VALUES (%s) ON CONFLICT DO NOTHING;"
        for email in email_to_insert:
            result = DBinsert(connection, command, email)

            # Проверка на ошибки
            if result == False:
                query.message.reply_text('Ошибка! Не удалось записать почту в базу данных!!!')
                connection.close()
                return ConversationHandler.END

        # Вывод всей таблицы
        command = "SELECT * FROM info_email;"
        resultEmailTable = DBselect(connection, command)

        # Форматирование
        resultText = 'Обновленная таблица info_email: \n' + resultEmailTable

        # Закрытие подключения
        connection.close()

        query.edit_message_text(resultText)

    else:
        query.edit_message_text("Запись отклонена")
        
    return ConversationHandler.END

def findPhoneNumberCommand(update: Update, context):
    update.message.reply_text('Введите текст: ')

    return 'phone_check_data'

def phoneCheckData(update: Update, context):
    user_input = update.message.text

    # С помощью регулярок находим телефон в тексте
    phoneNumRegex = re.compile(
        r'(8\d{10}|'
        r'8\(\d{3}\)\d{7}|'
        r'8 \d{3} \d{3} \d{2} \d{2}|'
        r'8 \(\d{3}\) \d{3} \d{2} \d{2}|'
        r'8 \(\d{3}\) \d{3}-\d{2}-\d{2}|'
        r'8-\(\d{3}\)-\d{3}-\d{2}-\d{2}|'
        r'8-\d{3}-\d{3}-\d{2}-\d{2}|'
        r'\+7\d{10}|'
        r'\+7\(\d{3}\)\d{7}|'
        r'\+7 \d{3} \d{3} \d{2} \d{2}|'
        r'\+7 \(\d{3}\) \d{3} \d{2} \d{2}|'
        r'\+7 \(\d{3}\) \d{3}-\d{2}-\d{2}|'
        r'\+7-\(\d{3}\)-\d{3}-\d{2}-\d{2}|'
        r'\+7-\d{3}-\d{3}-\d{2}-\d{2})'
    )

    # Ищем номера телефонов
    phone = phoneNumRegex.findall(user_input)
    if len(phone) < 1:
        phone = False

    # Проверка на ошибки
    if phone == False:
        update.message.reply_text('В тексте нету номера телефона')
        return ConversationHandler.END
    
    # Разбираем регулярку и делаем текст читабельнее
    str_phone = 'Номера телефонов: \n'
    for i in range(len(phone)):
        str_phone += f'{i+1}. {phone[i]}\n'

    # В начало вывода добавляем вводный текст
    text_to_send = "Ваши данные: \n"
    text_to_send += str_phone
    update.message.reply_text(text_to_send)

    # Запоминаем н.телефона(ов) для конкретного пользователя (для дальнейшего перенаправления в другие состояния)
    context.user_data['found_phone'] = phone

    # Создаем кнопки
    keyboard = [
        [InlineKeyboardButton("Да", callback_data='yes'), InlineKeyboardButton("Нет", callback_data='no')]
    ]

    # Нажатие кнопки
    reply_markup = InlineKeyboardMarkup(keyboard)
    update.message.reply_text("Записать номер телефона в базу данных?", reply_markup=reply_markup)

    return 'phone_waiting_confirm'

def phoneRecordData(update: Update, context):
    # Проверка нажатой кнопки
    query = update.callback_query
    query.answer()

    if query.data == 'yes':
        # Достаем номер из предыдущего события
        phone_to_insert = context.user_data.get('found_phone')
        
        formatting_resultPhoneTable = ""

        # Подключение к БД
        connection = DBconnection()

        # Добавление информации в соответствующую таблицу
        # Добавление номера в таблицу
        command = "INSERT INTO info_phonenumber(phonenumber) VALUES (%s) ON CONFLICT DO NOTHING;"
        for phone in phone_to_insert:
            result = DBinsert(connection, command, phone)

            # Проверка на ошибки
            if result == False:
                query.message.reply_text('Ошибка! Не удалось записать почту в базу данных!!!')
                connection.close()
                return ConversationHandler.END

        # Вывод всей таблицы
        command = "SELECT * FROM info_phonenumber;"
        resultPhoneTable = DBselect(connection, command)

        # Форматирование
        resultText = 'Обновленная таблица info_phonenumber: \n' + resultPhoneTable

        # Закрытие подключения
        connection.close()

        query.edit_message_text(resultText)

    else:
        query.edit_message_text("Запись отклонена")
        
    return ConversationHandler.END


def main():

    updater = Updater(TOKEN, use_context=True)

    # Получаем диспетчер для регистрации обработчиков
    dp = updater.dispatcher

    # Смотрим логи репликации на SLAVE сервер
    dp.add_handler(CommandHandler("get_repl_logs", getReplLogs))

    # Вывод почт
    dp.add_handler(CommandHandler("get_emails", getEmails))

    # Вывод телефонов
    dp.add_handler(CommandHandler("get_phone_numbers", getPhoneNumbers))

    # Поиск почты; Предложение записать в базу данных
    convHandlerFindEmail = ConversationHandler(
        entry_points=[CommandHandler('find_email', findEmailCommand)],
        states={
            'email_check_data': [MessageHandler(Filters.text & ~Filters.command, emailCheckData)],
            'email_waiting_confirm': [CallbackQueryHandler(emailRecordData)],
        },
        fallbacks=[]
    )
    # Поиск телефона; Предложение записать в базу данных
    convHandlerFindPhoneNumber = ConversationHandler(
        entry_points=[CommandHandler('find_phone_number', findPhoneNumberCommand)],
        states={
            'phone_check_data': [MessageHandler(Filters.text & ~Filters.command, phoneCheckData)],
            'phone_waiting_confirm': [CallbackQueryHandler(phoneRecordData)],
        },
        fallbacks=[]
    )    

    dp.add_handler(convHandlerFindEmail)
    dp.add_handler(convHandlerFindPhoneNumber)

	# Запускаем бота
    updater.start_polling()

	# Останавливаем бота при нажатии Ctrl+C
    updater.idle()

if __name__ == '__main__':
   main()
